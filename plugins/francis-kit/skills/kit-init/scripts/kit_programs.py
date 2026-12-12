"""Find a program on the PATH by its full path, never in the current directory.

Windows starts a program named without a path from the current directory first (`CreateProcess` and
`shutil.which` alike), unless `NoDefaultCurrentDirectoryInExePath` is set, so a `git.exe` or `node.cmd`
committed in a project would run where a kit script runs in it. The kit's scripts look
up git, node and npx here; `taskkill` is started from System32.
"""
import os
from pathlib import Path

_GIT = {}


def same_dir(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def find_program(name, exts=None):
    """The full path of `name` on the PATH, or None. The current directory, `.`, empty and relative entries are
    skipped. On Windows `exts` are the extensions tried, the PATHEXT list by default."""
    here = Path.cwd()
    if os.name != 'nt':
        exts = ['']
    elif exts is None:
        exts = [e for e in os.environ.get('PATHEXT', '.COM;.EXE;.BAT;.CMD').split(os.pathsep) if e]
    for folder in os.environ.get('PATH', '').split(os.pathsep):
        if not folder or not os.path.isabs(folder) or same_dir(folder, here):
            continue
        for ext in exts:
            candidate = os.path.join(folder, name + ext)
            if os.path.isfile(candidate) and (os.name == 'nt' or os.access(candidate, os.X_OK)):
                return candidate
    return None


def git():
    """The full path of git, or FileNotFoundError, as starting a missing program raises. Only `git.exe` on
    Windows: a `git.cmd` would run through cmd.exe, which reads `^` and `%` in the arguments."""
    key = (os.environ.get('PATH', ''), str(Path.cwd()))
    if key not in _GIT:
        _GIT[key] = find_program('git', ['.exe'])
    if _GIT[key] is None:
        raise FileNotFoundError('git is not on the PATH')
    return _GIT[key]
