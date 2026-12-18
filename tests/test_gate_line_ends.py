"""Spec 049: a change only of line ends is not an uncommitted change."""
import io
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from test_kit_gate import REPO, gate, git, make_p, stamp

SUFFIX = ', with uncommitted changes'


@pytest.fixture
def p(tmp_path):
    """008's `P` and a text file committed with LF line ends: the scaffold writes the platform's own."""
    p = make_p(tmp_path / 'p')
    (p / 'notes.txt').write_bytes(b'one\ntwo\nthree\n')
    (p / 'other.txt').write_bytes(b'four\n')
    git(p, 'add', 'notes.txt', 'other.txt')
    git(p, 'commit', '-q', '-m', 'notes')
    return p


def ends(p):
    r = gate(p)
    assert r.code == 0, r.lines
    return r.verdict


def crlf(path):
    path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))


def test_sc001_a_file_rewritten_with_crlf_is_not_an_uncommitted_change(p):
    """049/FR-001, 049/SC-001."""
    crlf(p / 'notes.txt')
    assert git(p, 'status', '--porcelain') == ' M notes.txt\n'
    assert ends(p) == 'kit-gate: passed: ' + stamp(p)


def test_sc002_a_word_changed_too_is(p):
    """049/FR-001, 049/SC-002."""
    crlf(p / 'notes.txt')
    (p / 'notes.txt').write_bytes((p / 'notes.txt').read_bytes().replace(b'\r\n', b' word\r\n', 1))
    assert ends(p).endswith(SUFFIX)


def test_sc003_with_another_change_it_is(p):
    """049/SC-003."""
    crlf(p / 'notes.txt')
    (p / 'note.txt').write_text('x\n', encoding='utf-8')
    assert ends(p).endswith(SUFFIX)
    (p / 'note.txt').unlink()
    (p / 'other.txt').unlink()
    assert ends(p).endswith(SUFFIX)


def test_sc004_crlf_committed_and_lf_written(p):
    """049/FR-001, 049/SC-004."""
    crlf(p / 'notes.txt')
    git(p, 'commit', '-q', '-am', 'crlf')
    (p / 'notes.txt').write_bytes((p / 'notes.txt').read_bytes().replace(b'\r\n', b'\n'))
    assert git(p, 'status', '--porcelain') == ' M notes.txt\n'
    assert ends(p) == 'kit-gate: passed: ' + stamp(p)


def test_sc005_staged_it_is(p):
    """049/SC-005: a check that reads the index can judge it otherwise than the commit."""
    crlf(p / 'notes.txt')
    git(p, 'add', 'notes.txt')
    assert ends(p).endswith(SUFFIX)


def failing_diff_git(folder):
    """A `git` first on PATH that exits 128 when its subcommand begins with `diff` and runs the real git otherwise."""
    folder.mkdir()
    real = shutil.which('git')
    main = ('import subprocess, sys\n'
            'args, i = sys.argv[1:], 0\n'
            'while i < len(args) and args[i].startswith("-"):\n'
            '    i += 2 if args[i] in ("-c", "-C") else 1\n'
            'if i < len(args) and args[i].startswith("diff"):\n'
            '    sys.exit(128)\n'
            f'sys.exit(subprocess.call([{real!r}] + args))\n')
    if sys.platform != 'win32':
        shim = folder / 'git'
        shim.write_text(f'#!{sys.executable}\n' + main, encoding='utf-8')
        shim.chmod(0o755)
    else:       # subprocess finds only an .exe: pip's script launcher runs the script zipped behind it
        from pip._vendor import distlib
        arm = platform.machine().lower() in ('arm64', 'aarch64')
        launcher = (Path(distlib.__file__).parent / ('t64-arm.exe' if arm else 't64.exe')).read_bytes()
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, 'w') as z:
            z.writestr('__main__.py', main)
        (folder / 'git.exe').write_bytes(launcher + f'#!"{sys.executable}"\r\n'.encode() + packed.getvalue())
    return dict(os.environ, PATH=str(folder) + os.pathsep + os.environ.get('PATH', ''))


def test_sc006_where_git_cannot_tell_it_is(p, tmp_path):
    """049/FR-002, 049/SC-006."""
    env = failing_diff_git(tmp_path / 'bin')
    shim = shutil.which('git', path=env['PATH'])     # Windows looks a bare name up in this process's PATH
    assert subprocess.run([shim, '-c', 'x.y=1', 'diff', '--quiet'], cwd=p).returncode == 128
    assert subprocess.run([shim, 'status', '--porcelain'], cwd=p).returncode == 0
    crlf(p / 'notes.txt')
    r = gate(p, env=env)
    assert r.verdict.endswith(SUFFIX), r.lines


def test_sc007_a_text_conversion_hides_no_edit(p):
    """049/SC-007."""
    crlf(p / 'notes.txt')
    (p / 'notes.txt').write_bytes((p / 'notes.txt').read_bytes().replace(b'\r\n', b' word\r\n', 1))
    info = p / '.git' / 'info'
    info.mkdir(exist_ok=True)
    (info / 'attributes').write_text('notes.txt diff=same\n', encoding='utf-8')
    git(p, 'config', 'diff.same.textconv', 'echo same; :')      # `:` takes the file name git adds
    assert subprocess.run(['git', 'diff', '--quiet', '--ignore-cr-at-eol', '--', 'notes.txt'],
                          cwd=p).returncode == 0      # the driver alone would hide the word
    assert ends(p).endswith(SUFFIX)


@pytest.mark.parametrize('with_crlf', [True, False])
def test_sc008_a_change_of_mode_is(p, with_crlf):
    """049/SC-008: the mode is set through the index and committed, so the working tree differs on every system."""
    git(p, 'config', 'core.fileMode', 'true')
    git(p, 'update-index', '--chmod=+x', 'notes.txt')
    git(p, 'commit', '-q', '-m', 'executable')
    if sys.platform != 'win32':
        (p / 'notes.txt').chmod(0o644)
    if with_crlf:
        crlf(p / 'notes.txt')
    assert git(p, 'status', '--porcelain') == ' M notes.txt\n'
    assert ends(p).endswith(SUFFIX)


@pytest.mark.parametrize('after', [b'one\ntwo\nthree', b'one\r\ntwo\r\nthree', b'one\ntwo\nthree\n\n',
                                   b'one\ntwo \nthree\n', b'one\ntwo\tthree\n'])
def test_a_last_line_feed_or_white_space_is_an_edit(p, after):
    """049/FR-001 and Out of scope: only a carriage return before a line feed is left out."""
    (p / 'notes.txt').write_bytes(after)
    assert ends(p).endswith(SUFFIX)


def test_a_name_with_a_space_in_a_directory_and_an_external_diff(p):
    """049/FR-001: the path is read as a name; a `diff.external` command is not run."""
    odd = p / 'sub dir' / '[a] é.txt'
    odd.parent.mkdir()
    odd.write_bytes(b'x\ny\n')
    git(p, 'add', '-A')
    git(p, 'commit', '-q', '-m', 'odd')
    crlf(odd)
    git(p, 'config', 'diff.external', 'false')
    assert ends(p) == 'kit-gate: passed: ' + stamp(p)
    odd.write_bytes(b'x\r\nz\r\n')
    assert ends(p).endswith(SUFFIX)


@pytest.mark.private
def test_sc009_the_changelog():
    """049/FR-003, 049/SC-009: under `## Unreleased`, or under the release that moved it there."""
    log = (REPO / 'CHANGELOG.md').read_text(encoding='utf-8')
    section = log[log.index('## Unreleased'):log.index('\n## 0.27.0')]   # down to 0.27.0, the last release without it
    assert any(all(w in l for w in ('line ends', 'with uncommitted changes', 'nothing red')) for l in section.splitlines())
