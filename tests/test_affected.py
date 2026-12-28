"""The trial report of what a change reaches (tools/affected.py), in a small repository with a record written by hand."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / 'tools'
pytestmark = pytest.mark.private        # tools/ is not in the public copy
if TOOLS.joinpath('affected.py').is_file():
    sys.path.insert(0, str(TOOLS))
    import affected


def test_a_comment_or_a_moved_line_changes_no_unit():
    assert affected.units(b'def a():\n    return 1\n') == affected.units(b'# said\n\n\ndef a():\n    return 1  # one\n')


def test_a_body_changes_its_own_unit_alone():
    was, now = affected.units(b'def a():\n    return 1\ndef b():\n    return 1\n'), affected.units(b'def a():\n    return 2\ndef b():\n    return 1\n')
    assert {k for k in was if was[k] != now[k]} == {'a'}


@pytest.mark.parametrize('now', [b'X = 2\ndef a(n=1):\n    return n\n', b'X = 1\ndef a(n=2):\n    return n\n',
                                 b'X = 1\n@staticmethod\ndef a(n=1):\n    return n\n'])
def test_what_runs_at_the_import_changes_the_module(now):
    was = affected.units(b'X = 1\ndef a(n=1):\n    return n\n')
    assert was['<module>'] != affected.units(now)['<module>']


@pytest.fixture
def repo(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(['git', '-c', 'user.name=k', '-c', 'user.email=k@example.invalid', *args], cwd=tmp_path, check=True, capture_output=True)
    for name, text in {'code.py': 'def a():\n    return 1\n\n\ndef b():\n    return 1\n', 'page.md': 'one\n',
                       'tests/test_a.py': '"""001/FR-001"""\n', 'tests/test_b.py': '"""002/FR-001"""\n',
                       'specs/001-first/spec.md': '', 'specs/002-second/spec.md': ''}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf-8')
    git('init', '-q', '-b', 'dev')
    git('add', '-A')
    git('commit', '-q', '-m', 'one')
    git('checkout', '-q', '-b', 'work')
    monkeypatch.setattr(affected, 'REPO', tmp_path)
    monkeypatch.setattr(affected, 'last_full_run', lambda record: 'Last full run')
    now = affected.Content()
    uses = {'test_a.py': ['tests/test_a.py', 'code.py::a', 'code.py::<module>'], 'test_b.py': ['tests/test_b.py', 'code.py::b', 'page.md']}
    record = {'full': [], 'tests': {t: [{'env': affected.environment(), 'at': '', 'seconds': 10, 'used': {k: now.hash(k) for k in ks}}]
                                    for t, ks in uses.items()}}
    affected.store().parent.mkdir()
    affected.store().write_text(json.dumps(record), encoding='utf-8')
    return tmp_path


def said(capsys, *args):
    sys.argv = ['affected.py', *args]
    assert affected.main() == 0
    return capsys.readouterr().out


def test_an_uncommitted_change_reaches_the_test_that_ran_the_function(repo, capsys, monkeypatch):
    monkeypatch.setattr(sys, 'argv', [])
    (repo / 'code.py').write_text('def a():\n    return 2\n\n\ndef b():\n    return 1\n', encoding='utf-8')
    out = said(capsys, '--base', 'dev', '--list')
    assert '1 feature(s), 1 of 2 test files' in out and '001-first' in out and 'test_a.py: code.py::a' in out, out


def test_a_content_that_passed_before_could_be_left_out(repo, capsys, monkeypatch):
    monkeypatch.setattr(sys, 'argv', [])
    (repo / 'page.md').write_text('two\n', encoding='utf-8')
    assert 'to run: 1,' in said(capsys, '--base', 'dev')
    record = affected.load()
    entry = record['tests']['test_b.py'][0]
    record['tests']['test_b.py'].append({**entry, 'used': {k: affected.Content().hash(k) for k in entry['used']}})
    affected.store().write_text(json.dumps(record), encoding='utf-8')
    out = said(capsys, '--base', 'dev')
    assert 'already passed with this content: 1' in out and 'to run: 0,' in out, out


def test_another_environment_is_no_pass(repo, capsys, monkeypatch):
    monkeypatch.setattr(sys, 'argv', [])
    monkeypatch.setattr(affected, 'environment', lambda: 'another')
    assert 'to run: 2,' in said(capsys, '--base', 'dev')


def test_a_test_file_never_recorded_is_to_run(repo, capsys, monkeypatch):
    monkeypatch.setattr(sys, 'argv', [])
    (repo / 'tests' / 'test_new.py').write_text('', encoding='utf-8')
    assert 'test_new.py: never recorded' in said(capsys, '--base', 'dev', '--list')


def test_before_a_change_the_features_a_file_reaches(repo, capsys, monkeypatch):
    monkeypatch.setattr(sys, 'argv', [])
    out = said(capsys, '--files', str(repo / 'page.md'))
    assert '1 feature(s): 002-second' in out and '1 test file(s), 10 s of 20 s' in out, out


def test_a_full_run_counts_only_for_the_history_that_holds_it(repo, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(affected, 'REPO', repo)
    monkeypatch.setattr(sys, 'path', [str(TOOLS.parent / affected.SCRIPTS), *sys.path])
    head = affected.git('rev-parse', 'HEAD').strip()
    assert 'none is known' in affected.last_full_run({'full': [{'commit': '0' * 40, 'at': '2026-01-01T00:00:00Z'}]})
    said = affected.last_full_run({'full': [{'commit': head, 'at': '2026-01-01T00:00:00Z'}]})
    assert head[:7] in said and '0 commit(s) ago: this very commit' in said


def test_a_feature_is_named_by_a_requirement_a_test_name_or_the_first_lines(repo):
    for number in ('003', '004', '005', '006'):
        (repo / 'specs' / f'{number}-x').mkdir()
    (repo / 'tests' / 'test_c.py').write_text('"""Specs 003 and 004: a page (FR-005)."""\n\n\ndef test_006_sc001():\n    """001/SC-001"""\n',
                                              encoding='utf-8')
    assert sorted(affected.features(['test_c.py'])) == ['001', '003', '004', '006']
