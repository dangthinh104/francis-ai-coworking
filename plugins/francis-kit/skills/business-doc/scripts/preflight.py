#!/usr/bin/env python3
"""Say whether the business-doc skill may write a project's pages, before it writes anything.

Usage: preflight.py [--root DIR]

Three of the cases where the skill writes nothing (036/FR-002), in this order: the project has
nothing to document (in_force.py), its `origin` remote has no url that can be written as
`@meta repo_url` (none, or one that carries a user name, a password or a token), or archify is
not installed (no `skills/archify/bin/archify.mjs` where Claude Code finds skills, or no node).

Prints `archify <path>`, `repo_url <url>` and `repo_revision <commit>` and exits 0 when the skill
may go on; prints the one case that holds and exits 1 otherwise; exits 2 on an error it did not foresee.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import in_force  # noqa: E402

ARCHIFY = 'https://github.com/tt-a1i/archify'
ENTRY = Path('bin') / 'archify.mjs'
# A url a reader may follow: http(s), a host, a path; no user part, query or fragment.
WRITABLE = re.compile(r'https?://[^/@\s?#:]+(?::\d+)?/[^@\s?#]+')
SSH = re.compile(r'[^/@\s:]+@[^/\s:]+:\S+')                 # git@host:path, which a browser cannot open


def skill_dirs(root):
    """Where Claude Code finds skills: the project's, the user's, and the installed plugins'."""
    home = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude')
    found = [root / '.claude' / 'skills' / 'archify', home / 'skills' / 'archify']
    return found + sorted((home / 'plugins').glob('cache/*/*/*/skills/archify'))


def archify_dir(root):
    """The archify directory whose entry script is there, or None."""
    return next((d for d in skill_dirs(root) if (d / ENTRY).is_file()), None)


def archify_missing(root):
    """What of archify cannot be found, each part said: node, and archify's entry script."""
    missing = [] if shutil.which('node') else ['node is not on the PATH']
    if archify_dir(root) is None:
        missing.append(f"archify's entry script (skills/archify/{ENTRY.as_posix()}) is not found where Claude Code "
                       f"finds skills")
    return missing


def find_archify(root):
    """The archify directory to use, or None."""
    return None if archify_missing(root) else archify_dir(root)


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
    archify = find_archify(root)
    if archify is None:
        print(f'archify is not installed (or node is not on the PATH): install it as a skill from {ARCHIFY}; '
              f'nothing was written')
        return 1
    print(f'archify {archify}')
    print(f'repo_url {url}')
    print(f'repo_revision {git(root, "rev-parse", "HEAD")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
