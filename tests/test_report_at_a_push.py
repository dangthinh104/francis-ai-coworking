"""Spec 059 (the report at a push): the hook of the kit in a project that passes the gate, and pushes to a remote beside it."""
import os
import re
import subprocess
import time

import pytest

from test_a_fix_quotes import KIT, a_sentence_with, between, read
from test_change_report import N, P, T, API, WEB, TOOL, MARK, answers, full, report, write
from test_full_run import SCRIPTS  # noqa: F401 (puts the scripts on the path)
from test_gate_hook import SHELLS, ZERO, bad_spec, by_each_shell, cache, h, h_bare, h_filled, head, hook, k, make_path  # noqa: F401 (fixtures)
from test_kit_gate import commit, git

KEYS = f'''    reads:
      - {{test: {API}, paths: [api]}}
      - {{test: {WEB}, paths: [web]}}
      - {{test: {TOOL}, paths: [tool]}}
'''
REF = 'refs/notes/francis-kit/full-run'


def push_line(repo, ref='refs/heads/topic', sha=None):
    return f'{ref} {sha or head(repo)} {ref} {ZERO}\n'


@pytest.fixture
def shop(h, tmp_path):  # noqa: F811
    """`H` with three entries and what each reads, `main` at its remote, and a branch in which `web/` changed."""
    write(tmp_path, 'bin/mark', MARK)
    (tmp_path / 'bin' / 'mark').chmod(0o755)
    for name in ('api/a', 'web/w', 'tool/t'):
        write(h, name)
    entries(h, KEYS)
    commit(h)
    remote = tmp_path / 'remote.git'
    git(tmp_path, 'init', '-q', '--bare', str(remote))
    git(h, 'branch', '-M', 'main')
    git(h, 'remote', 'add', 'origin', remote.as_posix())
    git(h, 'push', '-q', 'origin', 'main')
    git(h, 'checkout', '-q', '-b', 'topic')
    write(h, 'web/w', 'changed\n')
    commit(h)
    return h


def entries(repo, keys):
    """Three entries in place of those of `P`, and the keys after them."""
    path = repo / '.claude' / 'kit.yml'
    text = path.read_text(encoding='utf-8')
    new, n = re.subn(r'(?m)^    test:.*\n(?:      .*\n)*', f'    test: [{API}, {WEB}, {TOOL}]\n{keys}', text)
    assert n == 1, text
    write(repo, '.claude/kit.yml', new)
    for flow in (repo / '.github' / 'workflows').glob('*.yml'):
        write(repo, f'.github/workflows/{flow.name}', re.sub(
            r'(?m)^( *)- run: .*$', lambda m: '\n'.join(f'{m[1]}- run: {e}' for e in (API, WEB, TOOL)), flow.read_text(encoding='utf-8'), count=1))


@pytest.fixture
def path(tmp_path):
    return make_path(tmp_path / 'path')


def pushed(repo, path, line, shell=SHELLS[0], **env):
    """The hook as git starts it, with its two streams apart."""
    return hook(shell, repo, path, stdin=line, args=('origin', 'where'), env=env)


@by_each_shell
def test_sc001_a_push_of_a_branch_prints_the_answers(shell, shop, path):
    """059/FR-001, 059/FR-002, 059/FR-005"""
    r = pushed(shop, path, push_line(shop), shell)
    assert r.code == 0 and answers(r.err) == [N, T, N], r
    assert r.lines[-1] == f'kit-gate: pushed refs/heads/topic at {head(shop)}' and 'change-report' not in r.out, r
    assert not [line for line in r.err.splitlines() if line.startswith('kit-gate:')]
    assert r.err.splitlines() == report(shop, '--short', '--offline').splitlines()
    git(shop, 'checkout', '-q', 'main')
    full(shop, name='demo', do='web')
    git(shop, 'checkout', '-q', 'topic')
    write(shop, 'web/w')
    commit(shop)
    r = pushed(shop, path, push_line(shop), shell)
    assert answers(r.err) == [P, T, P] and '(it failed on the same files, 20' in r.err, r


def test_sc001_a_real_push_shows_the_report_and_reaches_the_remote(shop, tmp_path):
    """059/FR-001"""
    git(shop, 'config', 'core.hooksPath', '.githooks')
    r = subprocess.run(['git', 'push', 'origin', 'topic'], cwd=shop, capture_output=True, text=True, encoding='utf-8',
                       env={**{k: v for k, v in os.environ.items() if not k.startswith('GIT_')}, 'PATH': make_path(tmp_path / 'p') + os.pathsep + os.environ['PATH']})
    said = r.stdout + r.stderr
    assert r.returncode == 0 and answers(said) == [N, T, N], said
    assert git(tmp_path / 'remote.git', 'rev-parse', 'topic').strip() == head(shop)
    assert said.index('kit-gate: pushed refs/heads/topic') < said.index('change-report: HEAD')


def scripts(repo):
    return cache(repo) / 'plugins' / 'francis-kit' / 'skills' / 'kit-init' / 'scripts'


def test_sc002_a_report_that_breaks_or_takes_too_long_refuses_nothing(shop, path, tmp_path):
    """059/FR-003, 059/FR-004"""
    name = scripts(shop) / 'change_report.py'
    whole = name.read_text(encoding='utf-8')
    before = pushed(shop, path, push_line(shop)).out
    name.write_text('import nothing_of_this_name\n', encoding='utf-8')
    r = pushed(shop, path, push_line(shop))
    assert r.code == 0 and r.out == before and 'ModuleNotFoundError' in r.err, r
    name.write_text(whole.replace("\nif __name__ ==", "\n\ndef history_of(repo):\n    raise ValueError('kit-gate: broken\\nkit-gate: two')\n\n\nif __name__ =="), encoding='utf-8')
    r = pushed(shop, path, push_line(shop))
    assert r.code == 0 and r.out == before and r.err.startswith('change-report: no report: ValueError: kit-gate: broken\\nkit-gate: two'), r
    beat = tmp_path / 'beat'
    child = f"import time\nwhile True:\n    open({str(beat)!r}, 'a').write('x')\n    time.sleep(0.2)"
    name.write_text(whole.replace("\nif __name__ ==", f"\n\ndef history_of(repo):\n    subprocess.run([sys.executable, '-c', {child!r}])\n\n\nif __name__ =="), encoding='utf-8')
    room = tmp_path / 'temporary'
    room.mkdir()
    at = time.monotonic()
    r = pushed(shop, path, push_line(shop), TMPDIR=str(room), TEMP=str(room), TMP=str(room))
    assert r.code == 0 and r.out == before and time.monotonic() - at < 40, r
    assert r.err.splitlines() == ['change-report: not finished within 10 seconds: nothing is said of what this push reaches'], r
    assert not list(room.glob('francis-kit-report-*'))
    size = beat.stat().st_size
    time.sleep(1)
    assert size and beat.stat().st_size == size, 'a program the report started is still there'


def test_sc003_no_report_where_none_is_asked_for(shop, path):
    """059/FR-001"""
    tag, notes = push_line(shop, 'refs/tags/v1'), push_line(shop, REF)
    gone = f'(delete) {ZERO} refs/heads/old {head(shop)}\n'
    for line in (tag, notes, gone, tag + gone, ''):
        r = pushed(shop, path, line)
        assert r.code == 0 and r.err == '', (line, r)
    assert answers(pushed(shop, path, tag + push_line(shop)).err) == [N, T, N]
    bad_spec(shop)
    r = pushed(shop, path, push_line(shop))
    assert r.code == 1 and 'change-report' not in r.out + r.err, r


def test_sc003_without_the_keys_nothing_is_printed(shop, path):
    """059/FR-001, 059/SC-004"""
    text = (shop / '.claude' / 'kit.yml').read_text(encoding='utf-8')
    with_keys = pushed(shop, path, push_line(shop))
    assert KEYS in text and with_keys.err
    write(shop, '.claude/kit.yml', text.replace(KEYS, ''))
    r = pushed(shop, path, push_line(shop))
    assert r.code == 0 and r.err == '' and r.lines[:-3] == with_keys.lines[:-3], r


def test_sc005_the_report_uses_no_network(shop, path, tmp_path):
    """059/FR-005"""
    git(shop, 'remote', 'set-url', 'origin', (tmp_path / 'nowhere').as_posix())
    log = tmp_path / 'trace'
    r = pushed(shop, path, push_line(shop), GIT_TRACE=str(log))
    assert answers(r.err) == [N, T, N] and 'could not be read' not in r.err, r
    trace = log.read_text(encoding='utf-8', errors='replace')
    assert 'merge-base' in trace and not re.search(r'\bgit(?:\.exe)? (?:fetch|ls-remote|fetch-pack|clone|pull)\b', trace)


# The texts (059/SC-006).

@pytest.mark.private
def test_the_readme_and_the_changelog_say_it():
    """059/FR-006: neither is exported as it stands."""
    root = KIT.parents[1]
    text = between(read(root / 'README.md'), '### The gate as a git hook', '## ')
    assert a_sentence_with(text, 'On a push of a branch', 'on standard error', 'the short form of the report')
    assert a_sentence_with(text, 'speaks of the files in the working tree and not of the commits pushed')
    assert a_sentence_with(text, 'It refuses nothing')
    assert a_sentence_with(text, 'the time and the system of the pass', 'the time of a failure on the same files',
                           'left out because another entry names them or by `read_by_none`')       # 060/SC-007
    assert a_sentence_with(text, 'the number of features the change reaches', 'no reason to leave a test out')      # 059/FR-006 as 061 changes the form
    lines = [line for line in read(root / 'CHANGELOG.md').split('\n') if 'the short form of that report' in line]
    assert len(lines) == 1 and 'writes its gate again to get it' in lines[0] and 'whose gate is the workflow does not' in lines[0]
