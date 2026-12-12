"""Before a git commit run through Bash records an approval or a changed approved requirement, ask the
person (spec 033).

Claude Code runs this before each Bash call, with the call as JSON on standard input. It prints an `ask`
decision or nothing, and always exits 0: it never allows and never blocks. It reads what a commit could
record (the index and the working tree), never how a file was written. For the report after the call
(commit_report.py, spec 034), it records outside every repository the commit HEAD names and what it asked about.
"""
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REASON = ('Only a person approves a spec or a change to an approved requirement. This commit may record, from the '
          'index or the working tree: {items}. Confirm only if a person answered yes to the question for each of '
          'them: for a spec, the question that names it, its number of requirements and that no open question is '
          'left; for a changed requirement, the question that quotes its old and its new text. A go-ahead given '
          'before that question, or a commit by a subagent, is not an approval.')
FAILED = ('francis-kit could not check this commit ({error}): confirm only if it approves no spec and changes no '
          'approved requirement without your yes')
GIT = re.compile(r'\bgit\b', re.I)
COMMIT = re.compile(r'\bcommit\b', re.I)
AMEND = re.compile(r'(?<![\w-])--amend(?![\w-])')
# A word after `cd` or `-C`: quoted whole, or up to the next blank or shell sign. Case matters: `-c` is not `-C`.
NAMED = re.compile(r'''(?:^|(?<=[\s;&|(]))(?:cd|-C)\s+('[^']*'|"[^"]*"|[^\s;&|()]+)''')
DRIVE = re.compile(r'^/([A-Za-z])(?:/(.*))?$', re.S)          # Git Bash's /c/Users for C:\Users
WINDOWS = sys.platform == 'win32'
SPEC_DIRS = ('specs', '.specify/specs')
MISSING = object()                  # a reply of `missing` from git cat-file
DEBUG = bool(os.environ.get('FRANCIS_KIT_HOOK_DEBUG'))      # for the tests: a crash raises, never passes as silence
PLAIN = re.compile(r'[A-Za-z0-9_-]+')                      # a plain token: no input names a path elsewhere
RECORD_NAME = re.compile(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.json')
RECORD_AGE = 24 * 3600
REPARSE_POINT = 0x400               # FILE_ATTRIBUTE_REPARSE_POINT: a symbolic link or a junction on Windows


def ask(reason):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'ask',
                                             'permissionDecisionReason': reason}}))


_GIT = {}


def git_program():
    """git's full path on the PATH, never in the current directory, which Windows searches first; only `git.exe`
    there. As `kit_programs.git()`, kept here because the hooks run without the skills' scripts."""
    key = (os.environ.get('PATH', ''), os.getcwd())
    if key not in _GIT:
        _GIT[key] = None
        for folder in os.environ.get('PATH', '').split(os.pathsep):
            if not folder or not os.path.isabs(folder):
                continue
            try:
                if os.path.samefile(folder, os.getcwd()):
                    continue
            except OSError:
                pass
            candidate = os.path.join(folder, 'git.exe' if os.name == 'nt' else 'git')
            if os.path.isfile(candidate) and (os.name == 'nt' or os.access(candidate, os.X_OK)):
                _GIT[key] = candidate
                break
    if _GIT[key] is None:
        raise FileNotFoundError('git is not on the PATH')
    return _GIT[key]


def git(directory, *args, data=None):
    # No lazy fetch: a blobless clone reports a missing blob instead of writing a pack under .git.
    return subprocess.run([git_program(), '--no-optional-locks', '-C', directory, *args], input=data, capture_output=True,
                          env={**os.environ, 'GIT_NO_LAZY_FETCH': '1'})


def named_directories(command, cwd):
    """The existing directories written after `cd` or `-C`; a word built by the shell, or relative with no
    cwd, is not read."""
    found = []
    for word in NAMED.findall(command):
        if word[:1] in '\'"' and len(word) > 1 and word[-1] == word[0]:
            word = word[1:-1]
        if not word or word.startswith('~') or any(c in word for c in '$`*'):
            continue
        drive = DRIVE.match(word) if WINDOWS else None
        if drive:
            word = f'{drive.group(1).upper()}:\\{drive.group(2) or ""}'
        absolute = word.startswith(('/', '\\')) or re.match(r'^[A-Za-z]:[/\\]', word)
        if not absolute and cwd is None:
            continue
        path = word if absolute else os.path.join(cwd, word)
        if os.path.isdir(path):
            found.append(path)
    return found


def repositories(command, cwd):
    """{top-level path as git prints it: the MERGE_HEAD file of that working tree}."""
    found = {}
    for directory in ([cwd] if cwd and os.path.isdir(cwd) else []) + named_directories(command, cwd):
        try:
            done = git(directory, 'rev-parse', '--show-toplevel', '--git-path', 'MERGE_HEAD')
        except OSError:                     # no git on PATH: the commit cannot run either
            continue
        lines = done.stdout.decode('utf-8', errors='replace').split('\n')
        if done.returncode == 0 and len(lines) >= 2 and lines[0]:
            found.setdefault(lines[0], os.path.join(directory, lines[1]))
    return found


def load_kit_spec():
    root = os.environ.get('CLAUDE_PLUGIN_ROOT') or str(Path(__file__).resolve().parents[1])
    scripts = os.path.join(root, 'skills', 'kit-init', 'scripts', 'kit_spec.py')
    spec = importlib.util.spec_from_file_location('kit_spec', scripts)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def project_roots(kit_spec, top):
    """The roots `kit_doctor.py --roots` prints, as prefixes of paths from `top`; the repository root where
    there is no manifest, or it cannot be read or lists none."""
    if not os.path.isfile(os.path.join(top, '.claude', 'kit.yml')):
        return ['']
    doctor = os.path.join(os.path.dirname(kit_spec.__file__), 'kit_doctor.py')
    done = subprocess.run([sys.executable, doctor, '--repo', top, '--roots'], capture_output=True)
    roots = done.stdout.decode('utf-8', errors='replace').splitlines() if done.returncode == 0 else []
    repo, prefixes = Path(top).resolve(), []
    for root in filter(None, (r.strip() for r in roots)):
        try:                                # written absolute or through `..`, as kit_doctor.py accepts
            relative = (repo / root).resolve().relative_to(repo).as_posix()
        except ValueError:
            continue
        prefixes.append('' if relative == '.' else relative + '/')
    return prefixes or ['']


def listed(top, *args):
    done = git(top, 'ls-files', '-z', *args)
    if done.returncode != 0:
        raise RuntimeError(f'git ls-files failed: {first_line(done.stderr)}')
    return [p for p in done.stdout.decode('utf-8', errors='replace').split('\0') if p]


def first_line(stderr):
    return (stderr.decode('utf-8', errors='replace').strip().splitlines() or ['no message'])[0]


def blobs(kit_spec, top, queries):
    """The text of each object named in `queries` (an id, or `<commit>:<path>`): None for an object that is not a
    blob, MISSING where git has none."""
    done = git(top, 'cat-file', '--batch', data=''.join(f'{q}\n' for q in queries).encode('utf-8'))
    if done.returncode != 0:
        raise RuntimeError(f'git cat-file failed: {first_line(done.stderr)}')
    out, at, texts = done.stdout, 0, []
    for _ in queries:
        end = out.index(b'\n', at)
        header = out[at:end].split()
        at = end + 1
        if len(header) == 3 and header[1] in (b'blob', b'tree', b'commit', b'tag'):
            size = int(header[2])
            texts.append(kit_spec.decode(out[at:at + size]) if header[1] == b'blob' else None)
            at += size + 1
        else:
            texts.append(MISSING)
    return texts


def versions(top, queries, texts):
    """`texts` with MISSING read as no version there, where the commit's tree has no such path. A blob the
    clone lacks, or an object the index names and git has not got, cannot be checked (033/FR-004)."""
    absent = {}
    for query, text in zip(queries, texts):
        if text is not MISSING:
            continue
        if ':' not in query:
            raise RuntimeError(f'git has no object {query}: the clone lacks it')
        rev, path = query.split(':', 1)
        absent.setdefault(rev, set()).add(path)
    for rev, paths in absent.items():
        if git(top, 'rev-parse', '--verify', '-q', f'{rev}^{{commit}}').returncode != 0:
            continue                        # no such commit, as in a repository with none: no version
        done = git(top, 'ls-tree', '-z', '--full-tree', '--name-only', rev, '--', *sorted(paths))
        if done.returncode != 0:
            raise RuntimeError(f'git ls-tree failed: {first_line(done.stderr)}')
        held = [p for p in done.stdout.decode('utf-8', errors='replace').split('\0') if p]
        if held:
            raise RuntimeError(f'git has no copy of {rev}:{held[0]}: the clone lacks it')
    return [None if text is MISSING else text for text in texts]


def on_disk(kit_spec, path):
    """The working tree's text of a spec, None where there is no file; a file that cannot be read cannot be
    checked (033/FR-004)."""
    if not path.is_file():
        return None
    try:
        return kit_spec.decode(path.read_bytes())
    except OSError as exc:
        raise RuntimeError(f'cannot read {path}: {exc}') from exc


def merge_heads(path):
    try:
        with open(path, encoding='utf-8') as fh:
            return [line.strip() for line in fh if line.strip()]
    except OSError:
        return []


def id_order(rid):
    """FR before SC; no letter before a letter, then by letter; then the integers, left to right; then
    no suffix before a suffix, then by suffix (035/FR-008)."""
    kind, rest = rid.split('-', 1)
    return (kind != 'FR', rest[0] if rest[0].isalpha() else '', tuple(int(n) for n in re.findall(r'\d+', rest)),
            rest[-1] if rest[-1].islower() else '')


def changes(kit_spec, top, merge_file, base):
    """The items of 033/FR-003 for one repository: each move past Draft and each changed id (033/FR-002, 033/FR-005)."""
    roots = project_roots(kit_spec, top)
    pathspecs = [f':(glob){root}{d}/*/spec.md' for root in roots for d in SPEC_DIRS]
    staged, tracked = {}, set()
    for entry in listed(top, '-s', '--', *pathspecs):
        meta, path = entry.split('\t', 1)
        _, object_id, stage = meta.split()
        tracked.add(path)
        if stage == '0':                    # a file in conflict has stages 1 to 3 only: no index candidate
            staged[path] = object_id
    untracked = listed(top, '-o', '--exclude-standard', '--', *pathspecs)
    paths = sorted({p for p in tracked | set(untracked) if kit_spec.FEATURE_DIR.match(p.split('/')[-2])})
    merges = merge_heads(merge_file)
    queries = []
    for path in paths:
        queries += [staged.get(path, f'{base}:{path}'), f'{base}:{path}'] + [f'{m}:{path}' for m in merges]
    texts = iter(versions(top, queries, blobs(kit_spec, top, queries)) if queries else [])
    found = []
    for path in paths:
        in_index, before = next(texts), next(texts)
        merged = [next(texts) for _ in merges]
        if path not in staged:
            in_index = None                 # a stand-in query keeps the replies in step
        directory = path.split('/')[-2]
        moved, changed = None, set()
        for text in (in_index, on_disk(kit_spec, Path(top, path))):
            if text is None or text in merged:
                continue
            past, ids = judge(kit_spec, text, before)
            moved = moved or past
            changed |= ids
        items = ([f'{directory} becomes {moved}'] if moved else []) + \
            [f'{directory}/{rid} changes' for rid in sorted(changed, key=id_order)]
        root = max((r for r in roots if path.startswith(r)), key=len)
        found.append(((directory, root, path), items))
    named = []
    for _, items in sorted(found):
        named += [item for item in items if item not in named]
    return named


def judge(kit_spec, text, before):
    """The Status past Draft that `text` moves to from its base version `before` (None: no base version), or
    None; and the ids it changes (033's Terms: a move past Draft, a requirement change)."""
    now = kit_spec.status(text)
    was = kit_spec.status(before) if before is not None else None
    moved = now if now in kit_spec.PAST_DRAFT and (before is None or was == 'Draft') else None
    if now in kit_spec.NOT_JUDGED or was not in kit_spec.PAST_DRAFT:
        return moved, set()
    old, new = kit_spec.requirement_texts(before), kit_spec.requirement_texts(text)
    return moved, {rid for rid in set(old) | set(new) if old.get(rid) != new.get(rid)}


def head_before(top):
    """The commit HEAD names, or None where HEAD is unborn; LookupError where it cannot be read (034, Terms)."""
    done = git(top, 'rev-parse', '--verify', '-q', 'HEAD^{commit}')
    if done.returncode == 0:
        return done.stdout.decode('utf-8', errors='replace').strip()
    ref = git(top, 'symbolic-ref', '-q', 'HEAD')
    name = ref.stdout.decode('utf-8', errors='replace').strip()
    if ref.returncode == 0 and name and git(top, 'rev-parse', '--verify', '-q', name).returncode != 0:
        return None
    raise LookupError(f'HEAD cannot be read in {top}')


def record_name(data):
    """`<session_id>.<tool_use_id>.json`, or None unless both are plain tokens (034, Terms)."""
    ids = data.get('session_id'), data.get('tool_use_id')
    if all(isinstance(i, str) and PLAIN.fullmatch(i) for i in ids):
        return '{}.{}.json'.format(*ids)
    return None


def record_directory(create=False):
    """The record directory, or None where it is not usable; `create` makes a missing one (034/FR-002)."""
    path = os.path.join(tempfile.gettempdir(), 'francis-kit-records')
    if create and not os.path.lexists(path):
        try:
            if WINDOWS:
                os.mkdir(path)              # the temporary directory's permissions (034/FR-002)
            else:
                os.mkdir(path, 0o700)
                os.chmod(path, 0o700)       # a umask cannot leave another mode
        except FileExistsError:
            pass
    try:
        found = os.lstat(path)
    except OSError:
        return None
    if not stat.S_ISDIR(found.st_mode) or getattr(found, 'st_file_attributes', 0) & REPARSE_POINT:
        return None
    if not WINDOWS and found.st_uid != os.getuid():
        return None
    return path


def write_record(name, heads, groups):
    """The record of the call, `groups` being None where the decision is 033/FR-004's; then the records older than
    24 hours go (034/FR-002, 034/FR-003). Nothing is written where the directory is not usable or a write fails."""
    asked = dict(groups or [])
    entries = [{'path': top, 'head': head, 'unchecked': groups is None,
                'asked': [item[:-len(' changes')] if item.endswith(' changes') else item.split(' becomes ')[0]
                          for item in asked.get(top, [])]}
               for top, head in sorted(heads.items())]
    try:
        directory = record_directory(create=True)
        if directory is None:
            return
        handle, temporary = tempfile.mkstemp(dir=directory, prefix='.', suffix='.tmp')
        try:
            with os.fdopen(handle, 'w', encoding='utf-8') as fh:
                json.dump({'repositories': entries}, fh)
            os.replace(temporary, os.path.join(directory, name))
        finally:
            if os.path.lexists(temporary):
                os.unlink(temporary)
        oldest = time.time() - RECORD_AGE
        for entry in os.scandir(directory):
            try:
                if RECORD_NAME.fullmatch(entry.name) and entry.stat(follow_symlinks=False).st_mtime < oldest:
                    os.unlink(entry.path)
            except OSError:
                continue                    # one record in the way stops no other
    except OSError:
        return


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode('utf-8', errors='replace'))
        fields = data.get('tool_input') if data.get('tool_name') == 'Bash' else None
        command = fields.get('command') if isinstance(fields, dict) else None
    except Exception:
        return
    if not isinstance(command, str) or not (GIT.search(command) and COMMIT.search(command)):
        return                              # 033/FR-007: no git process, no kit_spec
    cwd = data.get('cwd') if isinstance(data.get('cwd'), str) else None
    try:
        found = repositories(command, cwd)
    except Exception:
        if DEBUG:
            raise
        return
    if not found:
        return
    name, heads = record_name(data), None
    if name:
        try:
            heads = {top: head_before(top) for top in found}
        except LookupError:                 # 034/FR-002: no record, and the decision does not change
            heads = None
    try:
        kit_spec = load_kit_spec()
        base = 'HEAD^1' if AMEND.search(command) else 'HEAD'
        groups = [(top, items) for top, merge_file in sorted(found.items())
                  for items in [changes(kit_spec, top, merge_file, base)] if items]
    except Exception as exc:
        if heads is not None:
            write_record(name, heads, None)
        ask(FAILED.format(error=f'{type(exc).__name__}: {exc}'))
        return
    if heads is not None:
        write_record(name, heads, groups)
    if groups:
        ask(REASON.format(items='; '.join(f'{top}: {", ".join(items)}' for top, items in groups)))


if __name__ == '__main__':
    try:
        main()
    except BaseException:
        if DEBUG:
            raise
    sys.exit(0)
