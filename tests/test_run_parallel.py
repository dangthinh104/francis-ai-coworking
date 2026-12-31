"""The runner of the suite in parts: a test that is lost, run twice or red must never read as a pass."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import run_parallel

GREEN = 'import pytest\n\n\n@pytest.mark.parametrize("n", range(5))\ndef test_n(n):\n    assert n >= 0\n'


@pytest.fixture
def suite(tmp_path):
    """A repository of its own with the runner and one small test file."""
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'run_parallel.py').write_bytes(Path(run_parallel.__file__).read_bytes())
    (tmp_path / 'tests' / 'test_a.py').write_text(GREEN, encoding='utf-8')
    return tmp_path


def ran(suite, *args):
    done = subprocess.run([sys.executable, 'tests/run_parallel.py', '--jobs', '2', *args], cwd=suite, capture_output=True)
    return done.returncode, done.stdout.decode('utf-8', 'replace')


def test_the_parts_of_a_file_hold_every_test_once():
    nodes = [f'tests/test_a.py::t{i}' for i in range(50)]
    parts = run_parallel.cut({'test_a.py': nodes}, {n: 7.0 for n in nodes})
    held = [n for _, _, first, last in parts for n in nodes[first:last]]
    assert len(parts) > 1 and sorted(held) == sorted(nodes)


def test_a_green_suite_passes_and_says_how_many_ran(suite):
    code, said = ran(suite)
    assert code == 0 and 'passed: 5 passed, 0 failed, 0 skipped, 0 without one result, of 5' in said, said


def test_a_red_test_fails_the_run_and_is_named(suite):
    (suite / 'tests' / 'test_b.py').write_text('def test_red():\n    assert False\n', encoding='utf-8')
    code, said = ran(suite)
    assert code == 1 and 'FAILED tests/test_b.py::test_red' in said, said


def test_a_part_that_dies_fails_the_run_and_the_tests_it_lost_are_named(suite):
    (suite / 'tests' / 'test_b.py').write_text('import os\n\n\ndef test_dies():\n    os._exit(0)\n', encoding='utf-8')
    code, said = ran(suite)
    assert code == 1 and '0 results, not 1: tests/test_b.py::test_dies' in said, said


def test_a_file_that_cannot_be_imported_is_not_a_pass(suite):
    (suite / 'tests' / 'test_b.py').write_text('import nothing_of_this_name\n', encoding='utf-8')
    assert ran(suite)[0] == 2


def test_a_suite_that_skips_more_than_it_runs_is_not_a_pass(suite):
    (suite / 'tests' / 'test_b.py').write_text(
        'import pytest\n\n\n@pytest.mark.parametrize("n", range(9))\ndef test_n(n):\n    pytest.skip("no")\n', encoding='utf-8')
    code, said = ran(suite)
    assert code == 1 and 'proves almost nothing' in said, said


def test_an_error_in_the_teardown_is_a_failure(tmp_path):
    part = run_parallel.Part(tmp_path / 'out.json')
    for when, outcome in (('setup', 'passed'), ('call', 'passed'), ('teardown', 'failed')):
        part.pytest_runtest_logreport(type('R', (), {'nodeid': 'a', 'duration': 1, 'outcome': outcome, 'when': when}))
    part.pytest_sessionfinish()
    assert json.loads((tmp_path / 'out.json').read_text(encoding='utf-8'))['ended'] == {'a': [3, 'failed', 1]}


def test_two_parts_do_not_see_each_others_temporary_files(suite):
    body = ('import tempfile\nimport time\nfrom pathlib import Path\n\n\ndef test_alone():\n'
            '    Path(tempfile.gettempdir(), "left-{0}").write_text("", encoding="utf-8")\n    time.sleep(2)\n'
            '    assert [p.name for p in Path(tempfile.gettempdir()).glob("left-*")] == ["left-{0}"]\n')
    for name in 'bc':
        (suite / 'tests' / f'test_{name}.py').write_text(body.format(name), encoding='utf-8')
    code, said = ran(suite)
    assert code == 0, said


@pytest.mark.skipif(os.name == 'nt' or os.geteuid() == 0, reason='Windows has no such mode, and root may open everything')
def test_a_folder_a_test_left_closed_does_not_fail_the_run(suite):
    (suite / 'tests' / 'test_b.py').write_text(
        'def test_closed(tmp_path):\n    (tmp_path / "closed").mkdir()\n    (tmp_path / "closed" / "a.txt").write_text("a")\n'
        '    (tmp_path / "closed").chmod(0)\n', encoding='utf-8')
    code, said = ran(suite)
    assert code == 0 and 'passed: 6 passed, 0 failed' in said, said


@pytest.mark.skipif(os.name != 'nt', reason='only the bash of git on Windows shares /tmp between processes')
def test_the_temporary_folder_of_a_part_stays_until_the_run_ends(suite):
    body = ('import os, pathlib\n\n\ndef test_it():\n    seen = pathlib.Path(__file__).parent / "seen.txt"\n'
            '    before = seen.read_text(encoding="utf-8").split("|")[:-1] if seen.exists() else []\n'
            '    seen.write_text("".join(p + "|" for p in [*before, os.environ["TEMP"]]), encoding="utf-8")\n'
            '    assert all(os.path.isdir(p) for p in before), before\n')
    for name in 'bc':
        (suite / 'tests' / f'test_{name}.py').write_text(body, encoding='utf-8')
    code, said = ran(suite, '--jobs', '1')
    assert code == 0, said
    [first, second] = (suite / 'tests' / 'seen.txt').read_text(encoding='utf-8').split('|')[:-1]
    assert first != second and not os.path.exists(first) and not os.path.exists(second)
