#!/usr/bin/env python3
"""Say whether the business-doc skill may write a project's pages, before it writes anything.

Usage: preflight.py [--root DIR]

Three of the cases where the skill writes nothing (036/FR-002, as 040 modifies it), in this order: the
project has nothing to document (in_force.py), its `origin` remote has no url that can be written as
`@meta repo_url` (none, or one that carries a user name, a password or a token), or archify is not
installed: node is not usable (not on the PATH, below 18, or `node --version` gives no version: 040/FR-001),
or archify's entry script (`skills/archify/bin/archify.mjs`) is not where Claude Code finds skills
(040/FR-002, with the install command).

Prints `archify <path>`, `repo_url <url>` and `repo_revision <commit>` and exits 0 when the skill may go on,
after one line that starts `warning: ` where archify's version is below 3.3.4, the lowest the kit was tested
with, or cannot be read (040/FR-003); prints the one case that holds and exits 1 otherwise; exits 2 on an
error it did not foresee. Reads no network.
"""
import json
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import in_force  # noqa: E402

ARCHIFY = 'https://github.com/tt-a1i/archify'
ENTRY = Path('bin') / 'archify.mjs'
# Published at https://archify.si/llms.txt (3.3.5, read 2026-12-11), `<agent>` set to claude-code (040).
INSTALL = ('npx -y skills@latest add https://archify.si --skill archify --skill archify-pr --agent claude-code '
           '--global --copy --yes')
LISTING = 'npx -y skills@latest add https://archify.si --list --full-depth'
TESTED, LOWEST = ('3.3.4', '3.3.5'), (3, 3, 4)
NODE_MAJOR = 18                                             # archify's bin/archify.mjs: requires >=18
VERSION = re.compile(r'v?(\d+)\.(\d+)\.(\d+)', re.ASCII)
# A url a reader may follow: http(s), a host, a path; no user part, query or fragment.
WRITABLE = re.compile(r'https?://[^/@\s?#:]+(?::\d+)?/[^@\s?#]+')
SSH = re.compile(r'[^/@\s:]+@[^/\s:]+:\S+')                 # git@host:path, which a browser cannot open


def claude_home():
    """Claude Code's home as the installer sets it: `CLAUDE_CONFIG_DIR` trimmed, or `~/.claude`."""
    return Path((os.environ.get('CLAUDE_CONFIG_DIR') or '').strip() or Path.home() / '.claude')


def installer_dir():
    """Where the install command writes archify (skills 1.10.1)."""
    return claude_home() / 'skills' / 'archify'


def skill_dirs(root):
    """Where Claude Code finds skills: the project's, the user's, and the installed plugins'."""
    home = claude_home()
    found = [root / '.claude' / 'skills' / 'archify', home / 'skills' / 'archify']
    return found + sorted((home / 'plugins').glob('cache/*/*/*/skills/archify'))


def parse_version(text):
    """(major, minor, patch) of `MAJOR.MINOR.PATCH`, a leading `v` allowed, ASCII digits only and nothing around
    them, or None."""
    match = VERSION.fullmatch(text) if isinstance(text, str) else None
    return tuple(int(n) for n in match.groups()) if match else None


def find_program(name):
    """The full path of a program on the PATH, or None; never one in the current directory, which Windows searches
    first (`shutil.which` and `CreateProcess` alike), so that a `node.cmd` committed in a project is never run."""
    here = Path.cwd()
    exts = ([e for e in os.environ.get('PATHEXT', '.COM;.EXE;.BAT;.CMD').split(os.pathsep) if e]
            if os.name == 'nt' else [''])
    for folder in os.environ.get('PATH', '').split(os.pathsep):
        if not folder or not os.path.isabs(folder) or same_dir(folder, here):
            continue
        for ext in exts:
            candidate = os.path.join(folder, name + ext)
            if os.path.isfile(candidate) and (os.name == 'nt' or os.access(candidate, os.X_OK)):
                return candidate
    return None


def node_problem():
    """Why node is not usable, or None: not on the PATH, no version, or below 18 (040/FR-001)."""
    node = find_program('node')
    if node is None:
        return 'node is not on the PATH'
    try:
        done = subprocess.run([node, '--version'], capture_output=True, text=True, encoding='utf-8',
                              errors='replace', timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        return f'`node --version` could not be run ({type(exc).__name__})'
    printed = done.stdout.strip()
    version = parse_version(printed) if done.returncode == 0 else None
    if version is None:
        said = f'printed {printed!r}' if printed else 'printed nothing'
        return f'`node --version` {said} and exited {done.returncode}, which gives no version'
    if version[0] < NODE_MAJOR:
        return f'node is {printed}, below {NODE_MAJOR}'
    return None


def entry_missing():
    return f"archify's entry script (skills/archify/{ENTRY.as_posix()}) is not found where Claude Code finds skills"


def archify_problem(root):
    """The message of archify not installed (040/FR-001, FR-002), or None where node is usable and archify
    found."""
    node = node_problem()
    found = archify_dir(root)
    if node:
        also = f', and {entry_missing()}' if found is None else ''
        return (f'archify is not installed: node is not usable: {node}; archify needs node {NODE_MAJOR} or above{also}; archify comes from '
                f'{ARCHIFY}; nothing was written')
    if found is None:
        return (f'archify is not installed: {entry_missing()}; it comes from {ARCHIFY}; install it with '
                f'`{INSTALL}`, which runs third-party code from npm; nothing was written')
    return None


def read_version(folder):
    """archify's version, from `package.json`, else `skill-release.json`, as a string; or None (unknown)."""
    for name in ('package.json', 'skill-release.json'):
        try:
            data = json.loads((folder / name).read_text(encoding='utf-8-sig'))
        except OSError:
            continue
        except ValueError:
            return None
        if isinstance(data, dict) and 'version' in data:
            value = data['version']
            return value if parse_version(value) else None
    return None


def same_dir(a, b):
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def version_warning(folder):
    """The warning line of an archify below the lowest tested version or of unknown version, or None."""
    version = read_version(folder)
    if version is not None and parse_version(version) >= LOWEST:
        return None
    shown = version if version is not None else 'unknown'
    elsewhere = '' if same_dir(folder, installer_dir()) else f', which installs into {installer_dir()} instead'
    why = 'below' if version is not None else 'not known to be at or above'
    return (f'warning: archify {shown} at {folder} is {why} {TESTED[0]}, the lowest version the kit was tested with '
            f'({" and ".join(TESTED)}); update it with `{INSTALL}`{elsewhere}')


def archify_dir(root):
    """The archify directory whose entry script is there, or None."""
    return next((d for d in skill_dirs(root) if (d / ENTRY).is_file()), None)


def find_archify(root):
    """The archify directory to use, or None."""
    return None if archify_problem(root) else archify_dir(root)


def git(root, *args):
    done = subprocess.run(['git', *args], cwd=root, capture_output=True, text=True, encoding='utf-8')
    return done.stdout.strip() if done.returncode == 0 else None


def origin_refused(url):
    """Why an `origin` url cannot be written as `@meta repo_url`, or None when it can."""
    if url and WRITABLE.fullmatch(url):
        return None
    if url and SSH.fullmatch(url):
        return ('the `origin` url is an ssh address (user@host:path), which a reader cannot open: set an https '
                'origin, as `git remote set-url origin https://<host>/<path>`; nothing was written')
    return ('no `origin` url that can be written as @meta repo_url: the repository has no origin remote, or '
            'its url carries a user name, a password or a token; nothing was written')


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError):
            pass
    try:
        return _main(argv)
    except Exception as exc:  # a crash is never a verdict
        print(f'preflight.py could not finish: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--root', type=Path, default=Path('.'), help='project root (default: .)')
    root = ap.parse_args(argv).root.resolve()
    if in_force.nothing_to_document(root):
        print('nothing to document: the project has no living spec and no Released feature; nothing was written')
        return 1
    url = git(root, 'remote', 'get-url', 'origin')
    refused = origin_refused(url)
    if refused:
        print(refused)
        return 1
    problem = archify_problem(root)
    if problem:
        print(problem)
        return 1
    archify = archify_dir(root)
    warning = version_warning(archify)
    if warning:
        print(warning)
    print(f'archify {archify}')
    print(f'repo_url {url}')
    print(f'repo_revision {git(root, "rev-parse", "HEAD")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
