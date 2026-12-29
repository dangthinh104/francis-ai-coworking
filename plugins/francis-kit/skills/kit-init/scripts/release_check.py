#!/usr/bin/env python3
"""Say what the records of full runs hold for a commit, before it is released (053).

    release_check.py [--repo DIR] COMMIT

The records are fetched from `origin`, or read in this repository where there is no remote. For each project with
`full_run: true` in the manifest of COMMIT one line gives `passed`, `failed`, `no record` or `could not read`,
and the lines below it show the records of the same content (full_run.py writes them).

An open line of `proof` in the project's `docs/OWED.md`, as COMMIT holds it, a closed one that does not say under
`closed` what closed it, or a text that is not in the form of the
list holds the release (056) and is named.

Exit status: 0 at least one project is on, each that is on is `passed` and no line holds the release; 1 otherwise; 2 when the commit or its
manifest cannot be read.
"""
import argparse
import posixpath
import sys
from pathlib import Path

sys.dont_write_bytecode = True                  # no __pycache__ in a kit checked out inside the project
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_owed  # noqa: E402
import kit_records  # noqa: E402
import kit_spec  # noqa: E402


def read_records(repo, tree):
    """(the records of the tree, why they could not be read or None)."""
    try:
        with kit_records.shared(repo) as ref:
            records, bad = kit_records.records_of(repo, ref, tree)
    except kit_records.Failed as exc:
        return [], ' / '.join(l for l in str(exc).splitlines() if l.strip())       # one line for each project
    return records, f'{bad} line(s) of the note on tree {tree} are not a record' if bad else None


def answer(records, problem):
    """(the answer for one project, the records to show) from its records, newest first."""
    if problem:
        return f'could not read: {problem}', []
    good = [r for r in records if kit_records.passed(r)]
    bad = [r for r in records if not kit_records.passed(r)]
    return 'passed' if good else 'failed' if bad else 'no record', good[:1] + bad


def holding(repo, commit, project):
    """[(the name of the list, a line of it that holds the release)], as the commit holds it. A list whose name differs in
    case is read too: on Windows and macOS the doctor finds it under either name."""
    path = posixpath.normpath(posixpath.join(str(project.get('root')).replace('\\', '/'), kit_owed.FILE))
    names = kit_records.git(repo, 'ls-tree', '-r', '-z', '--name-only', '--full-tree', commit).split('\0')
    found = []
    for name in (n for n in names if n.lower() == path.lower()):
        text = kit_records.git(repo, 'cat-file', 'blob', f'{commit}:{name}').encode('utf-8', 'surrogateescape')
        found += [(name[-len(kit_owed.FILE):], line) for line in kit_owed.lines_of(kit_spec.decode(text)) if line.holds()]
    return found


def check(folder, name):
    repo = kit_records.top_of(folder)
    commit, tree = kit_records.commit_and_tree(repo, name)
    projects = kit_records.projects_on(repo, commit)
    print(f'release-check: commit {commit}, tree {tree}')
    if not projects:
        print('release-check: no project has `full_run: true` in the manifest of this commit')
        return 1
    records, problem = read_records(repo, tree)
    said, held = [], False
    for project in projects:
        words, shown = answer([r for r in records if r['project'] == project.get('name')], problem)
        said.append(words)
        print(f"{project.get('name')}: {words}")
        for record in shown:
            print('\n'.join(kit_records.described(record)))
        for name, line in holding(repo, commit, project):
            held = True
            lacks = ['closed'] if line.kind and line.closed else [] if line.kind else line.lacks(False)
            print(f'  holds the release: {line.named(name)}' + (f"; lacks {', '.join(lacks)}" if lacks else ''))
    return 0 if all(words == 'passed' for words in said) and not held else 1


def main(argv=None):
    """A crash is never a verdict: it exits 2."""
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        return _main(argv)
    except Exception as exc:
        said = exc if isinstance(exc, (kit_records.Failed, OSError)) else f'{type(exc).__name__}: {exc}'
        print(f'release-check: cannot check: {said}', file=sys.stderr)
        return 2


def _main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--repo', type=Path, default=Path('.'), help='a directory of the repository (default: .)')
    ap.add_argument('commit', help='the commit to release, or any name git reads as one')
    args = ap.parse_args(argv)
    return check(args.repo, args.commit)


if __name__ == '__main__':
    sys.exit(main())
