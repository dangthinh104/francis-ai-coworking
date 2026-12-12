"""Git is run by its full path, found on the PATH and never in the current directory.

Windows starts a program named without a path from the current directory first, unless
`NoDefaultCurrentDirectoryInExePath` is set (Claude Code sets it; a person's terminal and CI do not), so a
`git.exe` committed at a project's root would run where a kit script runs there.
"""
import ast
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / 'plugins' / 'francis-kit'
PROGRAMS = PLUGIN / 'skills' / 'kit-init' / 'scripts' / 'kit_programs.py'
MAP_CHECK = PLUGIN / 'skills' / 'map-project' / 'scripts' / 'map_check.py'
CALLS = {'run', 'Popen', 'check_output', 'check_call', 'call'}
windows = pytest.mark.skipif(os.name != 'nt', reason='the current directory is searched first on Windows only')


def load():
    spec = importlib.util.spec_from_file_location('kit_programs_test', PROGRAMS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bare_programs(text):
    """Line and name of each call that starts a program by a literal name with no directory in it."""
    tree, found = ast.parse(text), []
    own = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and node.args):
            continue
        if isinstance(node.func, ast.Name) and node.func.id in own:     # the script's own run(), not subprocess's
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '')
        first = node.args[0]
        if isinstance(first, (ast.List, ast.Tuple)) and first.elts:
            first = first.elts[0]
        if (name in CALLS and isinstance(first, ast.Constant) and isinstance(first.value, str)
                and not {'/', '\\'} & set(first.value)):
            found.append((node.lineno, first.value))
    return found


def test_no_script_of_the_kit_starts_any_program_by_its_bare_name():
    assert bare_programs("subprocess.run(['taskkill', '/T'])") == [(1, 'taskkill')]
    assert bare_programs("subprocess.run(['git', 'log'])") == [(1, 'git')]
    assert bare_programs("subprocess.run([sys.executable, 'x.py'])") == []
    bare = [f'{path.relative_to(ROOT).as_posix()}:{line} {name}' for path in sorted(PLUGIN.rglob('*.py'))
            for line, name in bare_programs(path.read_text(encoding='utf-8'))]
    assert bare == []


def test_git_is_found_by_its_full_path():
    found = load().git()
    assert os.path.isabs(found) and Path(found).is_file(), found
    assert subprocess.run([found, '--version'], capture_output=True, text=True,
                          encoding='utf-8').stdout.startswith('git version')


def test_a_missing_git_raises_file_not_found(monkeypatch):
    monkeypatch.setenv('PATH', '')
    with pytest.raises(FileNotFoundError):
        load().git()


def test_the_current_directory_and_relative_entries_are_skipped(tmp_path, monkeypatch):
    real = Path(load().git()).parent
    fake = tmp_path / ('git.exe' if os.name == 'nt' else 'git')
    fake.write_bytes(b'')
    fake.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('PATH', os.pathsep.join(['', '.', str(tmp_path), str(real)]))
    assert Path(load().git()).parent == real


@windows
def test_on_windows_only_an_exe_is_taken_for_git(tmp_path, monkeypatch):
    """A `git.cmd` would run through cmd.exe, which reads `^` and `%` in the arguments (`pattern + '^{}'`)."""
    real = Path(load().git()).parent
    (tmp_path / 'git.cmd').write_bytes(b'@echo shim\r\n')
    (tmp_path / 'git.bat').write_bytes(b'@echo shim\r\n')
    monkeypatch.setenv('PATH', os.pathsep.join([str(tmp_path), str(real)]))
    assert Path(load().git()).parent == real


@windows
def test_a_git_exe_in_the_current_directory_is_not_run(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    env = {k: v for k, v in os.environ.items() if k.lower() != 'nodefaultcurrentdirectoryinexepath'}
    git = load().git()

    def run_git(*args):
        return subprocess.run([git, '-C', str(repo), *args], check=True, env=env, capture_output=True,
                              text=True, encoding='utf-8').stdout.strip()
    run_git('init', '-q')
    run_git('config', 'user.email', 't@example.com')
    run_git('config', 'user.name', 't')
    (repo / 'main.py').write_text('a = 1\n', encoding='utf-8')
    run_git('add', '-A')
    run_git('commit', '-qm', 'init')
    (repo / 'ARCH.md').write_text(f'<!-- kit:map revision={run_git("rev-parse", "HEAD")} -->\nSee `main.py:1`.\n',
                                  encoding='utf-8')

    def check(cwd):
        return subprocess.run([sys.executable, str(MAP_CHECK), str(repo), 'ARCH.md'], cwd=cwd, env=env,
                              capture_output=True, text=True, encoding='utf-8', errors='replace')

    clean = tmp_path / 'clean'
    clean.mkdir()
    planted = tmp_path / 'planted'
    planted.mkdir()
    shutil.copyfile(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'hostname.exe',
                    planted / 'git.exe')
    expected = check(clean)
    assert expected.returncode == 0, expected.stdout + expected.stderr
    got = check(planted)
    assert (got.returncode, got.stdout) == (expected.returncode, expected.stdout), got.stdout + got.stderr


def test_the_hooks_find_git_as_the_scripts_do(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('commit_guard_lookup', PLUGIN / 'hooks' / 'commit_guard.py')
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    real = Path(load().git()).parent
    for name in ('git.exe', 'git.cmd', 'git'):
        (tmp_path / name).write_bytes(b'')
        (tmp_path / name).chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('PATH', os.pathsep.join(['', '.', str(tmp_path), str(real)]))
    assert Path(hook.git_program()).parent == real == Path(load().git()).parent
    monkeypatch.setenv('PATH', '')
    with pytest.raises(FileNotFoundError):
        hook.git_program()
