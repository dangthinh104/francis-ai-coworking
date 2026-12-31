#!/usr/bin/env python3
"""Run every test entry of a project, and record it on the tree (053). The release check asks about a project with
`full_run: true`; the record of any other serves the report of change_report.py (058).

    full_run.py [--repo DIR] --project NAME [--again]

Each entry runs with `sh` from the project's root, those after a failed one too. The record is a git note on the
tree of HEAD, shared through `origin` where there is one. A tree that already has a record that passed is not run
again without --again. No record is written where git shows a change before or after the run, where HEAD moved or
where the run was stopped. No entry is started where S01 reports a gap in the manifest.

Exit status: 0 every entry passed, now or in the record named, and the record is shared; 1 an entry failed, no
record was written or it could not be shared; 2 nothing could be started.
"""
import argparse
import datetime
import os
import platform
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True                  # no __pycache__ in a kit checked out inside the project
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_doctor  # noqa: E402
import kit_programs  # noqa: E402
import kit_records  # noqa: E402
import kit_schema  # noqa: E402

VERSION_SECONDS = 30
NOT_READ = 'not read'


def say(line):
    print(line, flush=True)             # an entry writes to the same output


def stop(*_):
    raise KeyboardInterrupt


def changes(repo):
    """What git shows as changed, or untracked and not ignored: its short lines, whatever a submodule is set to hide."""
    return kit_records.git(repo, '--no-optional-locks', 'status', '--porcelain', '--untracked-files=normal',
                           '--ignore-submodules=none').splitlines()


def version_command(entry):
    """The entry cut down to asking its first program for its version, or None. A `cd` is not that program."""
    asked = []
    for words, _ in kit_doctor.shell_commands(entry):
        lead = next((i for i, w in enumerate(words) if not kit_doctor.ASSIGNMENT.match(w)), len(words))
        if words[lead:] and words[lead] != 'cd':
            program = words[lead]
            if '/' in program:          # a script of the project may ignore the option and run the tests
                asked.append(f'! git ls-files --error-unmatch -- {program} >/dev/null 2>&1')
            asked.append(' '.join(words[:lead + 1] + ['version' if program == 'go' else '--version']))
            return ' && '.join(asked)
        asked.append(' '.join(words))
    return None


def version_of(shell, entry, root):
    command = version_command(entry)
    if command is None:
        return NOT_READ
    with tempfile.TemporaryFile() as out:       # a pipe would wait for what the program itself left running
        try:
            code = subprocess.run([shell, '-c', command], cwd=root, stdin=subprocess.DEVNULL, stdout=out,
                                  stderr=subprocess.DEVNULL, timeout=VERSION_SECONDS).returncode
        except subprocess.TimeoutExpired:
            return NOT_READ
        out.seek(0)
        lines = [l.strip() for l in out.read(10_000).decode('utf-8', 'replace').splitlines() if l.strip()]
    return lines[0][:200] if code == 0 and lines else NOT_READ


def ci_run():
    env = os.environ
    if env.get('GITHUB_RUN_ID'):
        return f"{env.get('GITHUB_SERVER_URL')}/{env.get('GITHUB_REPOSITORY')}/actions/runs/{env['GITHUB_RUN_ID']}"
    return env.get('CI_JOB_URL') or env.get('BUILD_URL')        # GitLab, Jenkins


def run_entries(project, entries, root, commit, tree, writer):
    """Run every entry and give the record of it."""
    shell = kit_programs.sh()
    versions = [version_of(shell, entry, root) for entry in entries]
    at, clock, ran = datetime.datetime.now(datetime.timezone.utc), time.monotonic(), []
    for entry, version in zip(entries, versions):
        say(f'full-run: {project}: {entry}')
        code = subprocess.run([shell, '-c', entry], cwd=root, stdin=subprocess.DEVNULL).returncode
        say(f'full-run: exit {code}: {entry}')
        ran.append({'entry': entry, 'exit': code, 'version': version})
    return {'project': project, 'tree': tree, 'commit': commit, 'entries': ran,
            'seconds': round(time.monotonic() - clock), 'system': platform.platform(),
            'time': at.strftime('%Y-%m-%dT%H:%M:%SZ'), 'writer': '{} <{}>'.format(*writer), 'ci_run': ci_run()}


def no_record(reason, lines=()):
    say(f'full-run: no record: {reason}')
    for line in list(lines)[:20]:
        say(f'  {line}')
    return 1


def share(repo):
    """Share the records and say how it went: the exit status."""
    if not kit_records.has_remote(repo):
        say('full-run: there is no remote `origin`: the record stays in this repository')
        return 0
    try:
        kit_records.share(repo)
    except kit_records.Failed as exc:
        say(f'full-run: the record is in this repository and could NOT be shared through `origin`:\n{exc}\n'
            'full-run: run the command again without --again to share it: nothing is run a second time where it passed')
        return 1
    say('full-run: the record is shared through `origin`')
    return 0


def full_run(folder, name, again):
    repo = kit_records.top_of(folder)
    if kit_records.is_sharing(repo):            # a pre-push hook that starts a full run would start itself for ever
        say('full-run: nothing is run: this is the push that shares a record')
        return 0
    shown = changes(repo)
    if shown:
        return no_record('nothing was started, since git shows changes the commit does not hold:', shown)
    commit, tree = kit_records.commit_and_tree(repo, 'HEAD')
    project = next((p for p in kit_records.projects_at(repo, commit) if p.get('name') == name), None)
    if project is None:
        raise kit_records.Failed(f'the manifest of {commit} has no project {name!r}')
    entries, root = project.get('test'), repo / str(project.get('root'))
    if not (isinstance(entries, list) and entries and all(isinstance(e, str) and e.strip() for e in entries)
            and root.is_dir()):
        raise kit_records.Failed(f'{name} has no root or no list of `test` entries to run, which S01 (the manifest) reports')

    if kit_records.has_remote(repo):
        try:
            kit_records.pull(repo)
        except kit_records.Failed as exc:
            say(f'full-run: the records of `origin` could not be read ({exc}): only those of this repository are known')
    done = next((r for r in kit_records.records_of(repo, kit_records.REF, tree)[0]
                 if r['project'] == name and kit_records.passed(r)), None)
    if done and not again:
        say(f'full-run: {name}: nothing is run: tree {tree} has a record that passed (--again runs it all the same)')
        say('\n'.join(kit_records.described(done)))
        return share(repo)

    gaps = kit_doctor.check_manifest(*kit_schema.manifest_at(repo, commit), repo)
    if gaps:
        raise kit_records.Failed('no entry is started, since S01 (the manifest) reports: ' + '; '.join(gaps))
    try:
        record = run_entries(name, entries, root, commit, tree, kit_records.writer(repo))
        shown = changes(repo)
        moved = kit_records.commit_and_tree(repo, 'HEAD')[0] != commit
    except KeyboardInterrupt:
        return no_record('the run was stopped')
    if moved:
        return no_record(f'HEAD moved from {commit} during the run')
    if shown:
        return no_record('git shows changes made during the run:', shown)
    try:
        kit_records.add(repo, record)
    except kit_records.Failed as exc:
        return no_record(f'git could not write it: {exc}')
    say(f'full-run: {name}: recorded on tree {tree}')
    say('\n'.join(kit_records.described(record)))
    return max(share(repo), 0 if kit_records.passed(record) else 1)


def main(argv=None):
    """A crash is never a verdict: it exits 2."""
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        return _main(argv)
    except KeyboardInterrupt:
        say('full-run: stopped before the end: run the same command again')
        return 1
    except Exception as exc:
        said = exc if isinstance(exc, (kit_records.Failed, OSError)) else f'{type(exc).__name__}: {exc}'
        print(f'full-run: cannot run: {said}', file=sys.stderr)
        return 2


def _main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    ap.add_argument('--repo', type=Path, default=Path('.'), help='a directory of the repository (default: .)')
    ap.add_argument('--project', required=True, help='its name in .claude/kit.yml')
    ap.add_argument('--again', action='store_true', help='run also where the tree has a record that passed')
    args = ap.parse_args(argv)
    for name in ('SIGTERM', 'SIGHUP', 'SIGBREAK'):      # as Ctrl-C: SIGHUP is not on Windows, SIGBREAK only there
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    return full_run(args.repo, args.project, args.again)


if __name__ == '__main__':
    sys.exit(main())
