#!/usr/bin/env python3
"""Run archify's install steps, only after the person's own yes to the business-doc skill's question (spec 040).

Usage: install_archify.py [--root DIR] (--question | --yes)

With `--question`, prints the question the skill asks (040/FR-004): the listing command, the install command,
the doctor, the directory they write and that they run third-party code from npm; runs nothing. With neither
flag, prints its usage and runs nothing.

With `--yes`, given only after the person's own yes, runs the install steps in this order, and stops at the first that fails, with one message:
the listing (it must name exactly `archify` and `archify-pr`, 040/FR-005); the check of the destinations
(`archify` and `archify-pr` in Claude Code's skills directory, each existing one named by the installer's lock,
040/FR-006); the install command; archify's doctor (040/FR-007 for a step that fails or cannot be started);
the preflight again, which must find archify in the installer's directory at a version that can be read and is
3.3.4 or above (040/FR-008). It writes nothing in the project; only the installer writes, into Claude Code's
home and its lock. Each step is found on the PATH, never in the current directory, reads no input and is stopped,
with the programs it started, after STEP_TIMEOUT seconds, which counts as a step that fails (040/FR-007).

Exits 0 with the preflight's lines where archify is then installed; 1 with one stop message, which names where
archify comes from and does not repeat the install command; 2 with neither flag, or on an error it did not
foresee.
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight  # noqa: E402

SKILLS = ('archify', 'archify-pr')
ANSI = re.compile(r'\x1b\[[0-9;]*m')
NAME = re.compile(r'[│|] {4}(\S+)')            # `<bar>  ` then the name, indented two spaces (skills 1.10.1)
# The outros of a listing: from a well-known source, as archify.si is, and from a git source (`dist/cli.mjs` line
# 1191), whose group titles carry no bar and so are not read as names.
OUTROS = ('Run without --list to install', 'Use --skill <name> to install specific skills')
TAIL = 10
STEP_TIMEOUT = 600                              # seconds; an install over a slow network takes minutes


class Stop(Exception):
    """A step that stops the install, and its message."""


def tail(text):
    lines = text.rstrip('\n').splitlines()
    return '\n'.join(lines[-TAIL:])


def doctor_command():
    return f'node {(preflight.installer_dir() / preflight.ENTRY).as_posix()} doctor'


def question():
    folder = preflight.installer_dir()
    return '\n'.join([
        f'archify is missing or older than {preflight.TESTED[0]}, the lowest version the kit was tested with. '
        f'These commands install or update it for Claude Code, into {folder} (and archify-pr beside it), '
        f'from https://archify.si; they run third-party code from npm (the `skills` installer and archify) '
        f'and need the network:',
        f'  1. {preflight.LISTING}    (lists what the package holds: archify and archify-pr, nothing else)',
        f'  2. {preflight.INSTALL}',
        f'  3. {doctor_command()}    (archify checks its own install)',
        'Nothing is written in the project. Run them? (yes / no)'])


def stop_tree(proc):
    """Stop a step and every program it started (`npx` starts node, which may start more)."""
    if os.name == 'nt':
        taskkill = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'taskkill.exe'
        subprocess.run([str(taskkill), '/T', '/F', '/PID', str(proc.pid)], capture_output=True,
                       stdin=subprocess.DEVNULL)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    proc.kill()


def execute(program, args):
    """(exit status or None where it did not finish in time, standard output, standard error)."""
    group = ({'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt'
             else {'start_new_session': True})
    with subprocess.Popen([program, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace', **group) as proc:
        try:
            out, err = proc.communicate(timeout=STEP_TIMEOUT)
        except subprocess.TimeoutExpired:
            stop_tree(proc)
            out, err = proc.communicate()
            return None, out, err
    return proc.returncode, out, err


def run(name, argv, both=False):
    """Run one step; its standard output, or Stop with what it printed last."""
    program = preflight.find_program(argv[0])
    if program is None:
        raise Stop(f'{name} could not be started: {argv[0]} is not on the PATH')
    try:
        code, out, err = execute(program, argv[1:])
    except OSError as exc:
        raise Stop(f'{name} could not be started ({type(exc).__name__}: {exc})') from None
    if code == 0:
        return out
    shown = []
    if both or code is None:
        shown += [f'its standard output, last lines:\n{tail(out)}'] if out.strip() else []
        shown += [f'its standard error, last lines:\n{tail(err)}'] if err.strip() else []
    elif err.strip():
        shown.append(f'its standard error, last lines:\n{tail(err)}')
    elif out.strip():
        shown.append(f'its standard output, last lines:\n{tail(out)}')
    said = (f'did not finish within {STEP_TIMEOUT} seconds and was stopped' if code is None else f'exited {code}')
    raise Stop('\n'.join([f'{name} {said}'] + shown))


def listed(out):
    """The skills the listing names, or None where its output cannot be read (skills 1.10.1, `dist/cli.mjs`
    lines 786 to 806 and 1170 to 1191: a step `Available Skills`, each name as a message indented two spaces, an
    outro). Any other form is None, which stops the install."""
    lines = [ANSI.sub('', line).rstrip() for line in out.splitlines()]
    start = next((i for i, line in enumerate(lines) if line.endswith('Available Skills')), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if any(o in lines[i] for o in OUTROS)), None)
    if end is None:
        return None
    names = [m.group(1) for m in (NAME.fullmatch(line) for line in lines[start + 1:end]) if m]
    return names or None



def lock_path():
    """The installer's lock (skills 1.10.1, `list-state.mjs` lines 3864 to 3867)."""
    state = os.environ.get('XDG_STATE_HOME')
    return Path(state) / 'skills' / '.skill-lock.json' if state else Path.home() / '.agents' / '.skill-lock.json'


def unmanaged():
    """The destinations that exist and the lock does not name, and what is wrong with the lock, if anything."""
    skills_dir = preflight.claude_home() / 'skills'
    existing = [skills_dir / name for name in SKILLS if os.path.lexists(skills_dir / name)]
    if not existing:
        return [], None
    lock = lock_path()
    try:
        data = json.loads(lock.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        return existing, f'the installer\'s lock {lock} is missing'
    except (OSError, ValueError):
        return existing, f'the installer\'s lock {lock} does not parse'
    named = data.get('skills') if isinstance(data, dict) else None
    named = named if isinstance(named, dict) else {}
    return [path for path in existing if path.name not in named], None


def check_installed(root):
    """The preflight again (040/FR-008): archify in the installer's directory, at a tested version or above."""
    folder = preflight.installer_dir()
    found = preflight.archify_dir(root)
    if found is None:
        raise Stop(f'after the install, the preflight found no archify: {folder} holds no {preflight.ENTRY.as_posix()}')
    version = preflight.read_version(found)
    shown = version or 'unknown'
    if not preflight.same_dir(found, folder):
        raise Stop(f'after the install, the preflight found archify {shown} at {found} first, not the one in {folder}: '
                   f'move {found} out of its skills directory, do not delete it, then run the skill again')
    if version is None or preflight.parse_version(version) < preflight.LOWEST:
        raise Stop(f'after the install, archify in {folder} is at version {shown}, not {preflight.TESTED[0]} or above')


def install(root):
    names = listed(run(f'the listing (`{preflight.LISTING}`)', preflight.LISTING.split()))
    if names is None:
        raise Stop(f'the output of the listing (`{preflight.LISTING}`) could not be read')
    if sorted(names) != sorted(SKILLS) or len(names) != len(SKILLS):
        raise Stop(f'the listing (`{preflight.LISTING}`) named {", ".join(names)}, not exactly archify and archify-pr')
    dirs, lock = unmanaged()
    if dirs:
        one = len(dirs) == 1
        named = ', '.join(str(d) for d in dirs)
        raise Stop(f'{named} {"is" if one else "are"} not managed by the installer'
                   + (f' ({lock})' if lock else f' (its lock does not name {"it" if one else "them"})')
                   + f': move {"it" if one else "each"} out of the skills directory '
                   f'{preflight.claude_home() / "skills"}, do not delete {"it" if one else "them"} (a backup left '
                   f'inside is loaded by Claude Code as a second skill), then run the skill again')
    run('the install command', preflight.INSTALL.split())
    run(f'the doctor (`{doctor_command()}`)', ['node', str(preflight.installer_dir() / preflight.ENTRY), 'doctor'],
        both=True)
    check_installed(root)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError):
            pass
    try:
        return _main(argv)
    except Exception as exc:  # a crash is never a verdict
        print(f'install_archify.py could not finish: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--root', type=Path, default=Path('.'), help='project root (default: .)')
    which = ap.add_mutually_exclusive_group()
    which.add_argument('--question', action='store_true', help='print the question; run nothing')
    which.add_argument('--yes', action='store_true', help="run the install steps; only after the person's own yes")
    args = ap.parse_args(argv)
    if args.question:
        print(question())
        return 0
    if not args.yes:
        ap.print_usage(sys.stdout)
        print('install_archify.py ran nothing: give --question to print the question, or --yes after the '
              "person's own yes to run the install steps")
        return 2
    root = args.root.resolve()
    try:
        install(root)
    except Stop as stop:
        print(f'{stop}\narchify comes from {preflight.ARCHIFY}; nothing was written in the project')
        return 1
    return preflight._main(['--root', str(root)])


if __name__ == '__main__':
    sys.exit(main())
