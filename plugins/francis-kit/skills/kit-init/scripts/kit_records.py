"""The records of full runs (053): git notes on the tree, on a ref of the kit's own, shared through `origin`.

Shared by the run command (full_run.py), the release check (release_check.py) and the report on a change
(change_report.py). A note holds one record a
line, as JSON. The ref only grows: it is merged line by line and pushed without force.
"""
import contextlib
import datetime
import getpass
import json
import os
import random
import re
import subprocess
import tempfile
import time
import urllib.parse
import uuid
from pathlib import Path

import kit_programs
import kit_schema

FOLDER = 'refs/notes/francis-kit'
REF = f'{FOLDER}/full-run'
SCRATCH = 'refs/notes/francis-kit-tmp'
TRIES = 8
FETCH_SECONDS = 120
SHARING = 'FRANCIS_KIT_SHARING'     # `<ref>@<git directory, quoted>`: a ref that is there while the push that shares a record goes on
TEXTS = ('project', 'tree', 'commit', 'system', 'time', 'writer')
# A push the remote refused where it named no hook and no rule: another push may hold the ref for a moment. The words
# for that differ from one git to the next, so those of a refusal that stays are looked for. The line is the one of
# `push --porcelain`, the form git keeps for programs.
HELD = re.compile(rf'^!\t\S+:{re.escape(REF)}\t\[remote rejected\] \((?!.*(?:declined|den(?:y|ied)|prohibited))', re.M | re.I)
# The user and the password in an address. A password may hold a `/`, so a name with a port and an `@` goes too.
SECRET = re.compile(r'://(?:[^\s:/@]*:\S{0,200}|[^/@\s]+)@')


class Failed(Exception):
    """git did not do what was asked, with what it said."""


def run_git(repo, *args, given=None, env=None, together=False):
    """git, ended. `together` puts what it prints as an error among the rest, and does not wait for
    a program a hook left running, as a pipe would."""
    if together:
        with tempfile.TemporaryFile() as said:
            code = subprocess.run([kit_programs.git(), *args], cwd=repo, stdin=subprocess.DEVNULL, stdout=said,
                                  stderr=subprocess.STDOUT, env={**os.environ, **(env or {})}).returncode
            said.seek(0)
            return subprocess.CompletedProcess(args, code, said.read(), b'')
    return subprocess.run([kit_programs.git(), *args], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env={**os.environ, **env} if env else None,
                          **({'stdin': subprocess.DEVNULL} if given is None else {'input': given.encode('utf-8', 'surrogateescape')}))


def why(done):
    """The reason in what git said, without the credential a remote's address may hold."""
    said = [line.strip() for line in done.stderr.decode('utf-8', 'replace').splitlines() if line.strip()]
    line = next((l for l in said if l.startswith(('fatal:', 'error:', '!'))), said[0] if said else f'git exited {done.returncode}')
    return SECRET.sub('://', line)


def told(done):
    """All that git and a hook said, without a credential."""
    said = done.stdout.decode('utf-8', 'replace').strip()
    return SECRET.sub('://', said) or f'git exited {done.returncode}'


def git(repo, *args, given=None, env=None):
    """The standard output of git as text, or Failed."""
    done = run_git(repo, *args, given=given, env=env)
    if done.returncode:
        raise Failed(why(done))
    return done.stdout.decode('utf-8', 'surrogateescape')


def top_of(folder):
    return Path(git(folder, 'rev-parse', '--show-toplevel').rstrip('\n')).resolve()


def commit_and_tree(repo, name):
    """(the commit `name` stands for, its tree), or Failed."""
    commit = git(repo, 'rev-parse', '--verify', name + '^{commit}').strip()
    return commit, git(repo, 'rev-parse', '--verify', commit + '^{tree}').strip()


def projects_at(repo, commit):
    """The projects in the manifest the commit holds, or Failed. A record names its project, so two of one name
    would share it."""
    data, problem = kit_schema.manifest_at(repo, commit)
    if problem:
        raise Failed(problem)
    names = [p.get('name') for p in kit_schema.projects_of(data)]
    twice = next((n for n in names if names.count(n) > 1), None)
    if twice is not None:
        raise Failed(f'the manifest has two projects named {twice!r}, which S01 (the manifest) reports')
    return kit_schema.projects_of(data)


def projects_on(repo, commit):
    """Those with `full_run: true`, which the release check asks about."""
    return [p for p in projects_at(repo, commit) if p.get('full_run') is True]


def is_sharing(repo):
    """True in a hook of the push that shares a record, also where the hook asks for another repository. A variable that names no such
    push is Failed: to go on could start a hook that starts this for ever, and to pass would skip the tests. The ref is
    looked for by its whole name, since `rev-parse` takes other texts for one."""
    if not os.environ.get(SHARING):
        return False
    name, _, folder = os.environ[SHARING].partition('@')
    folder = urllib.parse.unquote(folder, errors='surrogateescape')
    if name.startswith(f'{SCRATCH}/') and folder \
            and run_git(repo, f'--git-dir={folder}', 'show-ref', '--verify', '-q', name).returncode == 0:
        return True
    raise Failed(f'{SHARING} is set and no push that shares a record goes on: take it away')


def tip(repo, ref):
    done = run_git(repo, 'rev-parse', '--verify', '-q', ref)
    return None if done.returncode else done.stdout.decode('ascii').strip()


def has_remote(repo):
    return run_git(repo, 'config', '--get', 'remote.origin.url').returncode == 0


@contextlib.contextmanager
def scratch(repo):
    """A folder of refs for one use, removed after it."""
    folder = f'{SCRATCH}/{uuid.uuid4().hex}'
    try:
        yield folder
    finally:
        for ref in run_git(repo, 'for-each-ref', '--format=%(refname)', folder).stdout.decode('utf-8').split():
            run_git(repo, 'update-ref', '-d', ref)


def _stop(process):
    """Stop a git that has not ended. On Windows with all it started: `Git\\cmd\\git.exe` only starts the git that works."""
    if process.poll() is None and os.name == 'nt':
        subprocess.run([str(Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'System32' / 'taskkill.exe'),
                        '/T', '/F', '/PID', str(process.pid)], stdin=subprocess.DEVNULL, capture_output=True)
    if process.poll() is None:
        process.kill()
    process.wait()


def fetch(repo, folder):
    """Fetch the records of the remote into `folder` and give their ref there, which the remote may not have yet.
    A pattern fetches nothing without failing; the empty `--refmap` keeps a person's own refspec from writing
    the remote's ref over the local one."""
    version = re.search(r'(\d+)\.(\d+)', git(repo, 'version'))
    # FETCH_HEAD stays the person's, no housekeeping starts, and a partial clone gets the records whole. An older git
    # does not know the options.
    apart = ['--no-write-fetch-head', '--no-filter'] if tuple(map(int, version.groups())) >= (2, 29) else []
    command = [kit_programs.git(), '-c', 'maintenance.auto=false', '-c', 'gc.auto=0', 'fetch', '-q', '--no-tags',
               *apart, '--no-recurse-submodules', '--refmap=', 'origin',
               f'{FOLDER}/*:{folder}/*']
    with tempfile.TemporaryFile() as said:      # a pipe would wait for what git started, after git was stopped
        process = subprocess.Popen(command, cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=said)
        try:
            code = process.wait(FETCH_SECONDS)
        except subprocess.TimeoutExpired:
            raise Failed(f'`origin` did not answer within {FETCH_SECONDS} seconds')
        finally:
            _stop(process)
        said.seek(0)
        if code:
            raise Failed(told(subprocess.CompletedProcess(command, code, said.read(), b'')))
    return f'{folder}/full-run'


@contextlib.contextmanager
def shared(repo):
    """The ref whose records count: the remote's as fetched now, or the local one where there is no remote."""
    if has_remote(repo):
        with scratch(repo) as folder:
            yield fetch(repo, folder)
    else:
        yield REF


def writer(repo):
    """(name, email) of who runs this. A CI job has often no identity in git, without which git writes no note."""
    done = run_git(repo, 'var', 'GIT_COMMITTER_IDENT')
    found = re.match(r'(.+) <(.*)> ', done.stdout.decode('utf-8', 'replace')) if done.returncode == 0 else None
    return found.groups() if found else (os.environ.get('GITHUB_ACTOR') or getpass.getuser(), 'francis-kit@localhost')


def _change(repo, edit):
    """Move the local ref by `edit(ref)`, made on a copy, so that another writer's change in between is not lost."""
    name, email = writer(repo)
    env = {f'GIT_{who}_{what}': value for who in ('AUTHOR', 'COMMITTER')
           for what, value in (('NAME', name), ('EMAIL', email))}
    for _ in range(TRIES):
        with scratch(repo) as folder:
            copy, old = f'{folder}/copy', tip(repo, REF)
            if old:
                git(repo, 'update-ref', copy, old)
            edit(copy, env)
            done = run_git(repo, 'update-ref', REF, tip(repo, copy), old or '')
        if done.returncode == 0:
            return
        time.sleep(random.random() / 5)
    raise Failed(why(done))


def add(repo, record):
    line = json.dumps(record, sort_keys=True)
    _change(repo, lambda ref, env: git(repo, 'notes', f'--ref={ref}', 'append', '-F', '-', record['tree'],
                                       given=line + '\n', env=env))


def pull(repo):
    """Merge the records of the remote into the local ref; the remote's tip, or None where it has none."""
    with scratch(repo) as folder:
        theirs = fetch(repo, folder)
        found = tip(repo, theirs)
        if found:
            _change(repo, lambda ref, env: git(repo, 'notes', f'--ref={ref}', 'merge', '-q', '-s', 'cat_sort_uniq',
                                               theirs, env=env))
        return found


def share(repo):
    """Bring the local records to the remote, or Failed. Another writer may be first, or
    hold the ref: a push refused for that, or by the remote for a reason HELD does not know, is tried again after a merge. The project's pre-push hook runs as on any push, and may refuse it."""
    done, here = None, urllib.parse.quote(git(repo, 'rev-parse', '--absolute-git-dir').rstrip('\n'), safe='', errors='surrogateescape')     # sh on Windows rewrites a path
    for _ in range(TRIES):
        try:
            theirs, ours = pull(repo), tip(repo, REF)
        except Failed as exc:
            raise Failed(f'{told(done)}\n{exc}') if done else exc
        if ours == theirs:
            return
        with scratch(repo) as folder:
            git(repo, 'update-ref', f'{folder}/sharing', ours)
            done = run_git(repo, '-c', 'color.transport=false', 'push', '-q', '--porcelain', '--no-follow-tags',
                           '--recurse-submodules=no', 'origin', f'{ours}:{REF}',
                           env={SHARING: f'{folder}/sharing@{here}', 'LANGUAGE': 'en'}, together=True)     # HELD reads English
        if done.returncode == 0:
            return
        if not HELD.search(done.stdout.decode('utf-8', 'replace')):
            with scratch(repo) as folder:
                try:
                    now = tip(repo, fetch(repo, folder))
                except Failed as exc:
                    raise Failed(f'{told(done)}\n{exc}')
                if now == theirs:           # no other writer was first: a hook or the host refused it
                    raise Failed(told(done))
        time.sleep(random.random())
    raise Failed(told(done))


def parsed(line, tree):
    """The record of one line, or ValueError."""
    record = json.loads(line)
    if not isinstance(record, dict) or not all(isinstance(record.get(k), str) for k in TEXTS) or record['tree'] != tree:
        raise ValueError('not a record of this tree')
    entries = record.get('entries')
    if not (isinstance(entries, list) and entries and type(record.get('seconds')) is int and 0 <= record['seconds'] < 10 ** 9
            and isinstance(record.get('ci_run'), (str, type(None)))
            and all(isinstance(e, dict) and isinstance(e.get('entry'), str) and isinstance(e.get('version'), str)
                    and type(e.get('exit')) is int for e in entries)):
        raise ValueError('not a whole record')
    return record


def records_of(repo, ref, tree):
    """(the records of the tree, newest first; how many lines of its note are no record), or Failed."""
    if tip(repo, ref) is None:
        return [], 0
    notes = dict(reversed(line.split()) for line in git(repo, 'notes', f'--ref={ref}', 'list').splitlines())
    found, bad = [], 0
    for line in git(repo, 'cat-file', 'blob', notes[tree]).split('\n') if tree in notes else []:
        if line.strip():
            try:
                found.append(parsed(line, tree))
            except (ValueError, RecursionError):
                bad += 1
    return sorted(found, key=lambda r: r['time'], reverse=True), bad


def every_record(repo, ref):
    """{tree: its records} of the whole ref, or Failed. A line that is no record is left out, and so is a note this
    clone does not hold."""
    if tip(repo, ref) is None:
        return {}
    notes = [line.split() for line in git(repo, 'notes', f'--ref={ref}', 'list').splitlines()]
    def read():
        return run_git(repo, 'cat-file', '--batch', given=''.join(f'{blob}\n' for blob, _ in notes))
    done = read()
    if done.returncode:         # a note that cannot be fetched does not cost the others: git stops at it
        here = set(git(repo, 'cat-file', '--batch-all-objects', '--unordered', '--batch-check=%(objectname)').split())
        notes = [note for note in notes if note[0] in here]
        done = read()
    if done.returncode:
        raise Failed(why(done))
    found, at = {}, 0
    for _, tree in notes:
        end = done.stdout.index(b'\n', at)
        if done.stdout[at:end].endswith(b' missing'):
            at = end + 1
            continue
        size = int(done.stdout[at:end].split()[2])
        for line in done.stdout[end + 1:end + 1 + size].decode('utf-8', 'surrogateescape').split('\n'):
            if line.strip():
                with contextlib.suppress(ValueError, RecursionError):
                    found.setdefault(tree, []).append(parsed(line, tree))
        at = end + size + 2
    return found


def passed(record):
    return all(e['exit'] == 0 for e in record['entries'])


def described(record):
    """The lines that show a record."""
    lines = [f"  {'passed' if passed(record) else 'failed'}: commit {record['commit']}, {record['time']}, "
             f"took {datetime.timedelta(seconds=record['seconds'])}, on {record['system']}, by {record['writer']}"]
    lines += [f"    exit {e['exit']}: {e['entry']} ({e['version']})" for e in record['entries']]
    return lines + ([f"    CI run: {record['ci_run']}"] if record.get('ci_run') else [])
