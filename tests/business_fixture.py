"""The repositories of spec 036, built from the files stored under tests/fixtures/036.

A page records the commit it is pinned at, and its HTML the hash of that text, so the commits a
page is pinned at (`P`, `P_C`, `R`) are built from stored bytes with fixed names and dates: the
same id on every machine, checked against `commits.json`. What changes with the kit version (the
scaffold, the gate, the map) comes in a commit after them, which no page is pinned at.

Not a test module. Run as a script, it builds the repositories in a directory for the session
that records the skill's runs: `python tests/business_fixture.py DIR`.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / '036'
PAGES = FIXTURES / 'pages'
RUNS = FIXTURES / 'runs'
ORIGIN = 'https://example.invalid/club.git'
COMMITS = json.loads((FIXTURES / 'commits.json').read_text(encoding='utf-8'))
LATER = FIXTURES.parent / '039'                     # the fixtures of spec 039
LATER_PAGES = LATER / 'pages'
LATER_COMMITS = json.loads((LATER / 'commits.json').read_text(encoding='utf-8'))


def git(repo, *args, env=None):
    done = subprocess.run(['git', '-c', 'core.hooksPath=.no-hooks', *args], cwd=repo, capture_output=True,
                          text=True, encoding='utf-8', env=env)
    assert done.returncode == 0, f'git {" ".join(args)}: {done.stdout}{done.stderr}'
    return done.stdout


def start(repo):
    repo.mkdir(parents=True)
    git(repo, 'init', '-q', '--template=', '--object-format=sha1')
    for key, value in (('user.email', 'club@example.invalid'), ('user.name', 'club'), ('core.autocrlf', 'false'),
                       ('commit.gpgsign', 'false'), ('tag.gpgsign', 'false')):
        git(repo, 'config', key, value)
    git(repo, 'remote', 'add', 'origin', ORIGIN)


def put(tree, repo):
    """Copy a stored tree into the repository, byte for byte."""
    for path in sorted(p for p in tree.rglob('*') if p.is_file()):
        target = repo / path.relative_to(tree)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())


def commit(repo, message, date):
    """A commit whose id depends only on its tree, its parent, the message and the date."""
    env = {**os.environ, 'GIT_AUTHOR_NAME': 'club', 'GIT_AUTHOR_EMAIL': 'club@example.invalid',
           'GIT_COMMITTER_NAME': 'club', 'GIT_COMMITTER_EMAIL': 'club@example.invalid',
           'GIT_AUTHOR_DATE': date, 'GIT_COMMITTER_DATE': date}
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '--allow-empty', '-m', message, env=env)
    return git(repo, 'rev-parse', 'HEAD').strip()


def pinned(repo, name, made, recorded=COMMITS):
    assert made == recorded[name], f'{name} is {made}, recorded {recorded[name]}: a stored file changed'
    return made


def build_p(repo):
    """Commit `P`: the code and the specs of the club."""
    start(repo)
    put(FIXTURES / 'P', repo)
    return pinned(repo, 'P', commit(repo, 'P', '2026-12-10T09:00:00+00:00'))


def build_c(repo):
    """Commit `P_C`: `P` whose living spec gives named states to four objects (fixture `C`)."""
    start(repo)
    put(FIXTURES / 'P', repo)
    put(FIXTURES / 'C', repo)
    return pinned(repo, 'P_C', commit(repo, 'P_C', '2026-12-10T09:00:00+00:00'))


def build_r(repo):
    """Commit `R` after `P`: the pages of `B`, `notes.txt`, and one more requirement in force."""
    build_p(repo)
    put(PAGES / 'B', repo / 'docs' / 'business')
    put(FIXTURES / 'R', repo)
    return pinned(repo, 'R', commit(repo, 'R', '2026-12-10T10:00:00+00:00'))


def add_kit(repo, pin):
    """What makes the gate pass: the scaffold, filled in, a CI workflow, the map pinned at `pin`, the index."""
    from test_standard import SCAFFOLD, SCRIPTS, ci, fill, run
    assert run(SCAFFOLD, '--repo', repo, '--profile', 'python', '--name', 'club').returncode == 0
    fill(repo, deviations=False)
    ci(repo)
    (repo / 'docs' / 'diagrams').mkdir(parents=True, exist_ok=True)
    (repo / 'docs' / 'ARCHITECTURE.md').write_text(
        f'<!-- kit:map revision={pin} -->\n# map\n\nWhat the club is: `README.md`.\n', encoding='utf-8')
    (repo / 'docs' / 'diagrams' / 'map.refs.json').write_text(
        json.dumps({'meta': {'repository': {'revision': pin}}, 'sources': [{'path': 'README.md', 'line': 3}]}),
        encoding='utf-8')
    assert run(SCRIPTS / 'spec_index.py', '--root', repo).returncode == 0


def build_b(repo, pages=PAGES / 'B', kit=True, after=build_p):
    """Fixture `B`: `P`, then `D` (the pages pinned at `P`, and the kit's files), then `Q` (README.md only)."""
    pin = after(repo)
    business = repo / 'docs' / 'business'
    if business.exists():
        shutil.rmtree(business)
    put(pages, business)
    if kit:
        add_kit(repo, pin)
    commit(repo, 'D', '2026-12-10T11:00:00+00:00')
    with (repo / 'README.md').open('a', encoding='utf-8', newline='\n') as readme:
        readme.write('\nEach member has a name of two letters at least.\n')
    commit(repo, 'Q', '2026-12-10T12:00:00+00:00')
    return pin


def build_events(repo):
    """Commit `P_D`: `P` with a second capability, `events` (spec 039's fixture `D`)."""
    start(repo)
    put(FIXTURES / 'P', repo)
    put(LATER / 'D', repo)
    return pinned(repo, 'P_D', commit(repo, 'P', '2026-12-10T09:00:00+00:00'), LATER_COMMITS)


def build_d(repo, pages=LATER_PAGES / 'D', kit=True):
    """Spec 039's fixture `D`: `P_D`, then its pages and the kit's files, then `Q`."""
    return build_b(repo, pages=pages, kit=kit, after=build_events)


def build_closing(repo):
    """Spec 039's fixture `E`, on the branch `work`: `P`, the pages of `B` and a stored copy of the kit's
    files, `Q`, then feature `008-n` Released, its code `leave` and `docs/business/notes.txt`. The kit's
    files are stored, not scaffolded, so that every commit, and each recorded close after them, keeps its id."""
    build_p(repo)
    git(repo, 'branch', '-q', '-m', 'work')
    put(PAGES / 'B', repo / 'docs' / 'business')
    put(LATER / 'kit', repo)
    commit(repo, 'D', '2026-12-10T11:00:00+00:00')
    with (repo / 'README.md').open('a', encoding='utf-8', newline='\n') as readme:
        readme.write('\nEach member has a name of two letters at least.\n')
    commit(repo, 'Q', '2026-12-10T12:00:00+00:00')
    put(LATER / 'E', repo)
    return pinned(repo, 'E', commit(repo, 'E', '2026-12-10T13:00:00+00:00'), LATER_COMMITS)


def replay(repo, name, commits=None):
    """The commits of a recorded close (`closes/<name>/commits.json`), each with its files, its message
    and its date, checked against the id it had when it was made."""
    folder = LATER / 'closes' / name
    for entry in commits or json.loads((folder / 'commits.json').read_text(encoding='utf-8')):
        for gone in entry.get('deleted', []):
            (repo / gone).unlink()
        if (folder / entry['files']).is_dir():
            put(folder / entry['files'], repo)
        made = commit(repo, entry['message'], entry['date'])
        assert made == entry['id'], f'{name}/{entry["files"]} is {made}, recorded {entry["id"]}'
    return git(repo, 'rev-parse', 'HEAD').strip()


if __name__ == '__main__':
    out = Path(sys.argv[1])
    build_p(out / 'B')
    build_c(out / 'C')
    build_r(out / 'R')
    if len(sys.argv) > 2:
        build_events(out / 'D')
        build_closing(out / 'E')
