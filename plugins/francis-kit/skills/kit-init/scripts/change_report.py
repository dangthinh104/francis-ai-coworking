#!/usr/bin/env python3
"""Say which test entries a change reaches and which already passed on this content (058). It only reports.

    change_report.py [--repo DIR] [--base BRANCH] [--offline] [--short]
    change_report.py [--repo DIR] --at-a-push           what the kit's pre-push hook prints (059)

The change is what the working tree holds against the commit where HEAD left the base: BRANCH, or `release.pr_target` of
the project, as `origin` last gave it to this clone. What an entry reads is in the keys `reads` and `read_by_none` of .claude/kit.yml.
A pass is a record of full_run.py. No entry is started and no file of the working tree changes.

Exit status: 0 the report was made, whatever it says; 2 it could not be made.
"""
import argparse
import contextlib
import os
import posixpath
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True                  # no __pycache__ in a kit checked out inside the project
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_doctor  # noqa: E402
import kit_reads  # noqa: E402
import kit_records  # noqa: E402
import kit_schema  # noqa: E402
import kit_spec  # noqa: E402

SHOWN = 5               # files named beside an answer
SECONDS = 10            # at a push
PASSED, NOT_REACHED, TO_RUN = 'passed', 'not reached', 'to run'
CITED = re.compile(rb'(?<![\w/-])(\d{3})/(?:FR|SC)-\d{3}(?!\d)')
CLOSED = re.compile(rb"could not open directory '(.*)': ")
WORD = re.compile(r'[^\s`\'"()\[\]{}<>,;|*#]+')


def shown(name):
    """A name on one line, whatever it holds: a byte that is no UTF-8 as `\\xe9`."""
    return ''.join(c if c.isprintable() else f'\\x{ord(c) - 0xdc00:02x}' if '\udc80' <= c <= '\udcff'
                   else c.encode('unicode_escape').decode() for c in name)


def names_of(data):
    return [n for n in data.decode('utf-8', 'surrogateescape').split('\0') if n]


class Now:
    """The content of the working tree as a tree of git, made in a temporary folder: neither the person's index nor
    the objects of git change."""

    # No hook of the person's runs, and nothing they set hides a file: a file left out here would be a false `passed`.
    SET = [part for name in (f'core.hooksPath={os.devnull}', 'core.fsmonitor=false', 'core.splitIndex=false', 'core.safecrlf=false',
                             'core.longpaths=true', 'advice.addEmbeddedRepo=false',
                             'status.showUntrackedFiles=all', 'status.renames=false') for part in ('-c', name)]
    # A sparse checkout is no reason to leave out a file on the disk. Not for `status`, which hands it on to a submodule.
    WHOLE = ('-c', 'core.sparseCheckout=false')

    def __init__(self, repo, folder):
        self.repo, self.folders, self.pairs, self.names_below = repo, {}, {}, {}
        at = [Path(repo, kit_records.git(repo, 'rev-parse', '--git-path', name).rstrip('\n')) for name in ('index', 'objects')]
        if at[0].is_file():
            shutil.copy2(at[0], folder / 'index')
        (folder / 'objects').mkdir()
        others = [str(at[1])] + [p for p in [os.environ.get('GIT_ALTERNATE_OBJECT_DIRECTORIES')] if p]
        if os.pathsep in others[0] or others[0].startswith('"'):
            others[0] = '"' + others[0].replace('\\', '\\\\').replace('"', '\\"') + '"'
        self.own = {'GIT_INDEX_FILE': str(folder / 'index'), 'GIT_OBJECT_DIRECTORY': str(folder / 'objects'),
                    'GIT_ALTERNATE_OBJECT_DIRECTORIES': os.pathsep.join(others), 'LANGUAGE': 'en'}      # CLOSED reads English
        self.unmark()
        added = self.ask(*self.WHOLE, 'add', '-A', '--ignore-errors')
        self.tree = self.git('write-tree').decode().strip()
        listed = names_of(self.git('ls-files', '-s', '-z'))
        self.names = {line.split('\t', 1)[1] for line in listed}
        # Of a directory it cannot open git only warns: what lies there is not known, so it counts as changed.
        self.unread = {name.decode('utf-8', 'surrogateescape').rstrip('/') for name in CLOSED.findall(added.stderr)}
        if added.returncode or any(line.startswith('160000 ') for line in listed):
            self.unread |= self.still_changed()
            if added.returncode and not self.unread:
                raise kit_records.Failed(kit_records.why(added))

    def ask(self, *args, given=None):
        return kit_records.run_git(self.repo, *self.SET, *args, given=given, env=self.own)

    def git(self, *args, given=None):
        done = self.ask(*args, given=given)
        if done.returncode:
            raise kit_records.Failed(kit_records.why(done))
        return done.stdout

    def unmark(self):
        """Take off the marks that tell git not to look at a file. One a sparse checkout left out is not on the disk and
        keeps its mark, since nobody deleted it."""
        marked = [(line[0], line[2:]) for line in names_of(self.git(*self.WHOLE, 'ls-files', '-v', '-z'))]
        sparse = kit_records.run_git(self.repo, 'config', '--bool', 'core.sparseCheckout').stdout.strip() == b'true'
        for option, names in (
                ('--no-assume-unchanged', [n for mark, n in marked if mark.islower()]),
                ('--no-skip-worktree', [n for mark, n in marked if mark in 'Ss' and (not sparse or os.path.lexists(self.repo / n))])):
            if names:
                self.git(*self.WHOLE, 'update-index', option, '-z', '--stdin', given='\0'.join(names) + '\0')

    def still_changed(self):
        """What differs from the tree just made: a submodule with changes no commit of its own holds, and a file git could not read."""
        return {(line.split(' ', 8)[8] if line[0] == '1' else line[2:]).rstrip('/')
                for line in names_of(self.git('status', '--porcelain=v2', '-z', '--ignore-submodules=none'))
                if line[0] == '?' or line[0] == '1' and line[3] != '.'}

    def read(self, trees):
        """Read directories of git not read yet: {name: (is it a directory, mode and id)}, or None for one that is not here."""
        asked = sorted(t for t in trees if t not in self.folders)
        data, at = self.git('cat-file', '--batch', given=''.join(f'{t}\n' for t in asked)) if asked else b'', 0
        for tree in asked:
            end = data.index(b'\n', at)
            head = data[at:end].split()
            if head[1] != b'tree':
                self.folders[tree] = None
                at = end + 1 + (int(head[2]) + 1 if len(head) == 3 else 0)
                continue
            at, last, held = end + 1, end + 1 + int(head[2]), {}
            while at < last:
                zero = data.index(b'\0', at)
                mode, name = data[at:zero].split(b' ', 1)
                at = zero + 1 + len(tree) // 2
                held[name.decode('utf-8', 'surrogateescape')] = mode == b'40000', mode + data[zero:at]
            self.folders[tree] = held
            at = last + 1

    def pairs_in(self, pair):
        """[(name, the pair of directories below it or None, is it a file on a side)] where two directories differ."""
        one, two = (self.folders[t] if t else {} for t in pair)
        found = []
        for name in one.keys() | two.keys():
            sides = one.get(name), two.get(name)
            if sides[0] != sides[1]:
                below = tuple(s[1].split(b'\0', 1)[1].hex() if s and s[0] else None for s in sides)
                found.append((name, below if any(below) else None, any(s and not s[0] for s in sides)))
        return found

    def compare(self, trees):
        """Compare whole contents with the one of now. Two directories are compared once, however many contents hold them."""
        left = {(t, self.tree) for t in trees}
        while left:
            self.read({t for pair in left for t in pair if t})
            self.pairs.update({pair: self.pairs_in(pair) if all(self.folders[t] is not None for t in pair if t) else None
                               for pair in left})
            left = {below for pair in left for _, below, _ in self.pairs[pair] or () if below} - self.pairs.keys()

    def below(self, pair):
        """The files that differ below two directories, or None where one of them is not here whole."""
        if pair not in self.names_below:
            found = [] if self.pairs[pair] is not None else None
            for name, below, is_file in self.pairs[pair] or ():
                if is_file:
                    found.append(name)
                under = self.below(below) if below else []
                if under is None:
                    found = None
                    break
                found += [f'{name}/{n}' for n in under]
            self.names_below[pair] = found
        return self.names_below[pair]

    def differing(self, tree):
        """The files that are not what they were in `tree`, or None where this clone does not have it whole."""
        if (tree, self.tree) not in self.pairs:
            self.compare([tree])
        found = self.below((tree, self.tree))
        return None if found is None else set(found) | self.unread


class Change:
    """What changed against one base."""

    def __init__(self, repo, now, head, name, refs):
        """`refs`: where the base is looked for, the first that is there."""
        self.name, self.files, self.uncommitted, self.fork = name, None, None, None
        self.at = next(filter(None, (kit_records.tip(repo, ref + '^{commit}') for ref in refs if not ref.startswith('-'))), None)
        if self.at is None:
            self.lacks = f'the base {shown(name)} is not in this clone'
            return
        done = kit_records.run_git(repo, 'merge-base', self.at, head)
        self.fork = done.stdout.decode().split()[0] if done.returncode == 0 and done.stdout.strip() else None
        if self.fork is None:
            self.lacks = f'the commit where HEAD left {shown(name)} is not in this clone'
            return
        trees = [kit_records.tip(repo, commit + '^{tree}') for commit in (self.fork, head)]
        files, own = (tree and now.differing(tree) for tree in trees)
        if files is None or own is None:
            self.lacks = f'the content of the commit where HEAD left {shown(name)} is not whole in this clone'
            return
        self.files, self.uncommitted = files, files & own

    def line(self, head):
        if self.files is None:
            return f'change-report: HEAD {head[:10]}: {self.lacks}, so what changed is not known'
        return (f'change-report: HEAD {head[:10]} against {shown(self.name)} ({self.at[:10]}), left at {self.fork[:10]}: '
                f'{len(self.files)} changed file(s), {len(self.uncommitted)} of them not committed')


def some(files):
    first = sorted(files)[:SHOWN]
    return ', '.join(map(shown, first)) + (f', and {len(files) - SHOWN} more' if len(files) > SHOWN else '')


def of_record(record):
    """Whoever can push can write a record, so its texts are shown on one line."""
    return f"commit {shown(record['commit'][:10])}, {when(record)}"


def when(record):
    return shown(f"{record['time']}, on {record['system']}")


class Answer:
    """What the report says of one entry."""

    def __init__(self, entry, who, change, now, records):
        """`records`: those of the project, newest first."""
        self.entry, self.change = entry, change
        ran = [(r, all(e['exit'] == 0 for e in r['entries'] if e['entry'].strip() == entry.strip())) for r in records
               if any(e['entry'].strip() == entry.strip() for e in r['entries'])]

        def newest(good):
            return next((r for r, passed in ran if passed is good and same(now.differing(r['tree']))), None)

        def same(files):
            return files is not None and not any(who(f) == kit_reads.OWN for f in files)

        self.passed, self.failed = newest(True), newest(False)
        files = change.files or set()
        self.reached = {f for f in files if who(f) == kit_reads.OWN}
        self.answer = PASSED if self.passed else NOT_REACHED if files and not self.reached else TO_RUN
        since = now.differing(self.passed['tree']) if self.passed else files
        out = set() if self.answer == TO_RUN else since
        self.left_out = {f for f in out if who(f) == kit_reads.OTHER}
        self.read_by_none = {f for f in out if who(f) == kit_reads.NOBODY}

    def lines(self, short):
        entry = shown(' '.join(self.entry.split()))
        first = f'  {self.answer:<12} {entry if not short or len(entry) <= 100 else entry[:97] + "..."}'
        if short:
            notes = [when(self.passed)] if self.passed else []
            if self.failed:
                notes.append(f"it failed on the same files, {shown(self.failed['time'])}")
            files = 'file(s) changed since that pass' if self.passed else 'changed file(s)'
            if self.left_out:
                notes.append(f'{len(self.left_out)} {files}, left out: another entry names them')
            if self.read_by_none:
                notes.append(f'{len(self.read_by_none)} {files}, left out by read_by_none')
            return [first + (f" ({'; '.join(notes)})" if notes else '')]
        lines = [first]
        if self.answer == PASSED:
            lines.append(f'    passed: {of_record(self.passed)}')
        elif self.answer == TO_RUN:
            lines.append(f'    changed: {some(self.reached)}' if self.reached else
                         '    no pass of this content is known' + ('' if self.change.files is None else ', and nothing changed against the base'))
        if self.failed:
            lines.append(f'    failed on the same files: {of_record(self.failed)}')
        if self.left_out:
            lines.append(f'    left out, since only the item of another entry names them: {some(self.left_out)}')
        if self.read_by_none:
            lines.append(f'    left out by read_by_none: {some(self.read_by_none)}')
        return lines


def history_of(repo):
    """([(commit, tree)] of HEAD, a commit before its parents; {commit: its parents})."""
    listed, parents = [], {}
    for line in kit_records.git(repo, '-c', 'log.showSignature=false', 'log', '--topo-order', '--format=%H %T %P', 'HEAD').splitlines():
        commit, tree, *before = line.split()
        listed.append((commit, tree))
        parents[commit] = before
    return listed, parents


def last_full_run(history, records):
    """(the record, how many commits of the history came after it), or None. `records`: those of one project."""
    listed, parents = history
    good = {}
    for record in records:                      # newest first
        if kit_records.passed(record):
            good.setdefault(record['tree'], record)
    best, seen = None, set()
    for commit, tree in listed:
        if tree not in good or commit in seen:      # one before a commit already looked at is further away
            continue
        behind, left = {commit}, [commit]
        while left:
            for parent in parents.get(left.pop(), ()):
                if parent in parents and parent not in behind:
                    behind.add(parent)
                    left.append(parent)
        seen |= behind
        found = (len(listed) - len(behind), good[tree]['time'], dict(good[tree], commit=commit))
        if best is None or found[0] < best[0] or found[0] == best[0] and found[1] > best[1]:
            best = found
    return best and (best[2], best[0])


def full_line(found, shallow):
    cut = ', and the history of this clone is cut' if shallow else ''
    if found is None:
        return f'  last full run that passed: none is known{cut}'
    record, after = found
    return f"  last full run that passed: commit {record['commit'][:10]}, {shown(record['time'])}, {after} commit(s) ago{cut}"


def cited_in(repo, change, name):
    """The feature numbers a changed file cites, as it is now or, where it is gone, as it was."""
    path, data = repo / name, b''
    if path.is_file():
        with contextlib.suppress(OSError):      # another program holds it: "at least" is what the report says
            data = path.read_bytes()
    else:
        done = kit_records.run_git(repo, 'cat-file', 'blob', f'{change.fork}:{name}')
        data = done.stdout if done.returncode == 0 else b''
    return {n.decode() for n in CITED.findall(data)}


def home_of(name, roots):
    """The root of the project a file lies in: the nearest one."""
    return max((r for r in roots if r == '.' or kit_reads.lies_under(name, r)), key=lambda r: 0 if r == '.' else len(r), default=None)


def as_written(name):
    """A name of several words where a text gives it whole: between quotes or brackets where it holds a space, since nobody
    can say otherwise where it starts."""
    edge = '`\'"()<>\\[\\]' + ('' if re.search(r'\s', name) else r'\s')
    return re.compile(rf'(?:^|(?<=[{edge}]))(?:\.\.?/)*{re.escape(name)}(?=$|#|:\d|[.,:;]?(?:$|[{edge}]))', re.M)


def features(repo, now, change, roots, every_root):
    """({root: [features the change reaches]}, how many changed files lead to none) for the projects at `roots`."""
    by_base = {}
    for name in now.names | change.files:
        by_base.setdefault(name.rsplit('/', 1)[-1], []).append(name)
    changed_bases = {name.rsplit('/', 1)[-1] for name in change.files}
    reached, led = {root: set() for root in roots}, set()
    cited = {}
    for name in change.files:
        home = home_of(name, every_root) or (every_root[0] if len(every_root) == 1 else None)
        if home is not None:
            for number in cited_in(repo, change, name):
                cited.setdefault((home, number), set()).add(name)

    def named(top, folder, word):
        """The changed file a word of a plan names: from a root or the plan's own folder, or by an end no other file has. By
        its end only a word with a `/` or a `.`: `[x]` of a task and a word of the prose are no file."""
        word = re.sub(r':\d[\d:,-]*$', '', word.rstrip('.:')).rstrip('.:')
        while word.startswith('./'):
            word = word[2:]
        base = word.rsplit('/', 1)[-1]
        if base not in changed_bases:
            return None
        for whole in (word, top + word, posixpath.normpath(f'{top}specs/{folder}/{word}')):
            if whole in change.files:
                return whole
        ends = [n for n in by_base[base] if n.endswith('/' + word)] if '/' in word or '.' in word else []
        return ends[0] if len(ends) == 1 and ends[0] in change.files else None

    for root in roots:
        top, specs = '' if root == '.' else root + '/', repo / root / 'specs'
        # `app/[id]/page.tsx` or a name with a space is no word: such a file is looked for as it is, from either root.
        odd = {(name, way, as_written(way)) for name in change.files if not WORD.fullmatch(name)
               for way in (name, name[len(top):] if name.startswith(top) else name)}
        for folder in sorted(specs.iterdir()) if specs.is_dir() else []:
            found = kit_spec.FEATURE_DIR.match(folder.name)
            if not found or not folder.is_dir():
                continue
            files = set(cited.get((root, found[1]), ()))
            for doc in ('plan.md', 'tasks.md'):
                text = kit_spec.read(folder / doc) or ''
                files.update(named(top, folder.name, word) for word in set(WORD.findall(text)))
                files.update(name for name, way, written in odd if way in text and written.search(text))
            files.discard(None)
            if files:
                reached[root].add(folder.name)
                led |= files
    return {root: sorted(names) for root, names in reached.items()}, len(change.files - led)


def feature_lines(repo, now, change, roots, every_root, against, short):
    if change.files is None:
        return [f'features reached{against}: not known, since what changed is not']
    reached, none = features(repo, now, change, roots, every_root)
    count = sum(map(len, reached.values()))
    if short:
        return [f'features reached{against}: at least {count}']
    names = [f'{root}/specs/{n}' if len(every_root) > 1 else n for n, root in sorted((n, root) for root in roots for n in reached[root])]
    return [f'features reached{against}: at least {count}' + (': ' + ', '.join(names) if names else ''),
            f'  {none} changed file(s) lead to no feature']


def manifest(repo):
    """The projects of the manifest in the working tree, or Failed with the gaps of S01."""
    data, problem, _ = kit_doctor.load_manifest(repo)
    gaps = kit_doctor.check_manifest(data, problem, repo)
    if gaps:
        raise kit_records.Failed('S01 (the manifest) reports a gap: ' + '; '.join(gaps))
    return kit_schema.projects_of(data)


def room():
    """A temporary folder. One that cannot be removed whole is no reason to fail."""
    return tempfile.TemporaryDirectory(prefix='francis-kit-report-',
                                       **({'ignore_cleanup_errors': True} if sys.version_info >= (3, 10) else {}))


def report(folder, base=None, offline=False, short=False):
    """Print the report."""
    os.environ['GIT_OPTIONAL_LOCKS'] = '0'      # git does not write the index of a submodule when it looks at it
    if offline:                                 # nor does it fetch what a partial clone lacks
        os.environ.update(GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='none')
    repo = kit_records.top_of(folder)
    head = kit_records.commit_and_tree(repo, 'HEAD')[0]
    projects = manifest(repo)
    told, remote = [], kit_records.has_remote(repo)
    if not offline and remote:
        try:
            kit_records.pull(repo)
        except kit_records.Failed as exc:
            told.append(shown(f'change-report: the records of `origin` could not be read ({" / ".join(str(exc).splitlines())}): '
                              'only those of this clone are known'))
    try:
        records = [r for found in kit_records.every_record(repo, kit_records.REF).values() for r in found]
    except kit_records.Failed as exc:           # a clone that fetched only a part
        records = []
        told.append(shown(f'change-report: the records of this clone could not be read ({exc}): no pass is known'))
    records.sort(key=lambda r: r['time'], reverse=True)
    with room() as made:
        now = Now(repo, Path(made))
        now.compare({r['tree'] for r in records})
        bases = [base or p['release']['pr_target'] for p in projects]
        changes = {name: Change(repo, now, head, name, [f'refs/remotes/origin/{name}']
                                + ([f'refs/heads/{name}'] if base or not remote else []) + ([name] if base else []))
                   for name in dict.fromkeys(bases)}
        against = {name: f' (against {shown(name)})' if len(changes) > 1 else '' for name in changes}
        lines = [change.line(head) for change in changes.values()] + told
        who = kit_reads.readers(projects)
        history = history_of(repo)
        shallow = kit_records.git(repo, 'rev-parse', '--is-shallow-repository').strip() == 'true'
        for i, project in enumerate(projects):
            own = [r for r in records if r['project'] == project['name']]
            lines.append(f"project {shown(project['name'])}{against[bases[i]]}")
            for entry in kit_reads.entries_of(project):
                lines += Answer(entry, who[i, entry], changes[bases[i]], now, own).lines(short)
            lines.append(full_line(last_full_run(history, own), shallow))
        roots = [kit_reads.clean(p['root']) for p in projects]
        for name, change in changes.items():
            lines += feature_lines(repo, now, change, list(dict.fromkeys(r for r, b in zip(roots, bases) if b == name)),
                                   list(dict.fromkeys(roots)), against[name], short)
    if not short:
        lines.append('This only reports: it is no reason to leave a test out.')
    print('\n'.join(lines))


def stop(process):
    """Stop a report that has not ended, with the git it started."""
    if process.poll() is None and os.name != 'nt':
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    kit_records._stop(process)


def at_a_push(folder):
    """The short report without the network, ended after SECONDS; nothing where no project has one of the keys."""
    data = kit_doctor.load_manifest(kit_records.top_of(folder))[0]
    if not any(map(kit_reads.has_keys, kit_schema.projects_of(data))):
        return 0
    # What a report that is cut leaves behind lies in `made`. A pipe would wait for a git that is left.
    with room() as made, tempfile.TemporaryFile() as said:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--repo', str(folder), '--short', '--offline'],
                                   stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.STDOUT,
                                   env={**os.environ, **dict.fromkeys(('TMPDIR', 'TEMP', 'TMP'), made)},
                                   start_new_session=os.name != 'nt')
        try:
            code = process.wait(SECONDS)
        except subprocess.TimeoutExpired:
            print(f'change-report: not finished within {SECONDS} seconds: nothing is said of what this push reaches')
            return 0
        finally:
            stop(process)
        said.seek(0)
        sys.stdout.buffer.write(said.read())
    return code


def main(argv=None):
    """A crash is never a report: it exits 2."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8')
    try:
        return _main(argv)
    except Exception as exc:
        said = exc if isinstance(exc, (kit_records.Failed, OSError)) else f'{type(exc).__name__}: {exc}'
        print(f'change-report: no report: {shown(str(said))}', file=sys.stderr)
        return 2


def _main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    ap.add_argument('--repo', type=Path, default=Path('.'), help='a directory of the repository (default: .)')
    ap.add_argument('--base', help='compare every project with this branch, not with its release.pr_target')
    ap.add_argument('--offline', action='store_true', help='do not fetch the records of `origin`')
    ap.add_argument('--short', action='store_true', help='one line for each entry, and the number of the features')
    ap.add_argument('--at-a-push', action='store_true', help='for the pre-push hook: short, offline, 10 seconds at most')
    args = ap.parse_args(argv)
    if args.at_a_push:
        return at_a_push(args.repo)
    report(args.repo, args.base, args.offline, args.short)
    return 0


if __name__ == '__main__':
    sys.exit(main())
