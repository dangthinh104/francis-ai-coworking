"""Spec 050: a cited line that grew is `changed`, not `lost`."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from test_cite_refs import cite_refs, git, run, verdicts, write_diagram  # noqa: F401
from test_cite_refs import repo  # noqa: F401  (the fixture)

REPO = Path(__file__).resolve().parent.parent
BEFORE = ['# 1', '# 2', '# 3', '# 4', '# 5', '# 6', '# 7', '',
          'def report(day, shop):',
          "    command = 'report {day} {shop}';",
          '    return run(command)',
          '', '# 13', '# 14']
OLD = "command = 'report {day} {shop}';"
NEW = "command = 'report {day} {shop} {--format=}';"


def source(repo, lines, commit=True):
    (repo / 'app' / 'report.py').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if commit:
        git(repo, 'add', '-A')
        git(repo, 'commit', '-qm', 'report')


@pytest.fixture
def r(repo):
    source(repo, BEFORE)
    return repo


def cite(r, **more):
    write_diagram(r, [dict({'path': 'app/report.py', 'line': 10, 'label': 'the command'}, **more)])


def grown(text, at=10):
    lines = list(BEFORE)
    lines[at - 1] = text
    return lines


def findings(r):
    verdicts(r)
    return cite_refs.collect(sorted((r / 'docs').glob('*.json')))


def citation(r):
    data = json.loads((r / 'docs' / 'map.refs.json').read_text(encoding='utf-8'))
    return data['nodes'][0]['sources'][0], data['meta']['repository']['revision']


def test_sc001_text_put_in_before_the_end(r, capsys):
    """050/FR-001, FR-004, FR-005, FR-006, FR-007, SC-001."""
    cite(r)
    source(r, grown('    ' + NEW))
    [f] = findings(r)
    assert (f.verdict, f.new_line, f.detail) == ('changed', 10, f'10 -> 10: {OLD} -> {NEW}')
    capsys.readouterr()
    run(r, '--report')
    out = capsys.readouterr().out
    assert '-- changed (1)' in out and f'10 -> 10: {OLD} -> {NEW}' in out, out
    assert run(r, '--check') == 1
    capsys.readouterr()
    assert run(r, '--fix') == 0
    printed = [l for l in capsys.readouterr().out.splitlines() if l.strip().startswith('changed ')]
    assert len(printed) == 1 and 'app/report.py:10 -> 10' in printed[0] and OLD in printed[0] \
        and NEW in printed[0] and 'the command' in printed[0], printed
    c, pin = citation(r)
    assert c['line'] == 10 and pin == git(r, 'rev-parse', 'HEAD')
    assert run(r, '--check') == 0


def test_sc002_it_moved_too(r):
    """050/FR-006, SC-002."""
    cite(r, end_line=11)
    source(r, ['# a', '# b'] + grown('    ' + NEW))
    [f] = findings(r)
    assert (f.verdict, f.new_line) == ('changed', 12)
    assert run(r, '--fix') == 0
    c, _ = citation(r)
    assert (c['line'], c['end_line']) == (12, 13)


@pytest.mark.parametrize('text', ["    command = 'report {day} {shop}'; # daily",
                                  "    # command = 'report {day} {shop}';",
                                  "    command = 'report {days} {shop}';"])
def test_sc003_at_the_end_at_the_start_or_a_word_made_longer(r, text):
    """050/FR-001, SC-003."""
    cite(r)
    source(r, grown(text))
    assert verdicts(r) == ['changed']


def test_sc004_grown_in_two_places(r):
    """050/FR-003, SC-004."""
    cite(r)
    after = grown('    ' + NEW)
    source(r, after + after[7:12])
    [f] = findings(r)
    assert f.verdict == 'ambiguous' and '[10, 17]' in f.detail, f.detail
    before = (r / 'docs' / 'map.refs.json').read_bytes()
    assert run(r, '--fix') == 1
    assert (r / 'docs' / 'map.refs.json').read_bytes() == before


@pytest.mark.parametrize('text', ["    command = 'report {week} {shop}';", "    command = 'report {day}';"])
def test_sc005_a_word_replaced_or_text_taken_out_is_lost(r, text):
    """050/SC-005."""
    cite(r)
    source(r, grown(text))
    assert verdicts(r) == ['lost']


def test_sc006_deleted_and_written_again_elsewhere_is_lost(r):
    """050/SC-006."""
    cite(r)
    rest = BEFORE[:8] + BEFORE[11:]
    source(r, rest + ['# 20'] * 15 + ['x = 1', "# command = 'report {day} {shop}';", 'y = 2'])
    assert verdicts(r) == ['lost']


def test_sc007_an_end_past_the_file(r):
    """050/FR-002, SC-007."""
    cite(r, end_line=11)
    source(r, ['# a', '# b'] + grown('    ' + NEW)[:10])
    [f] = findings(r)
    assert f.verdict == 'past eof', f.detail


def test_a_lost_line_with_no_neighbour_left_stays_lost(r):
    """050, Out of scope: a grown line whose two neighbours changed too."""
    cite(r)
    lines = grown('    ' + NEW)
    lines[8], lines[10] = 'def report(day, shop, fmt):', '    return run(command, fmt)'
    source(r, lines)
    assert verdicts(r) == ['lost']


@pytest.mark.private
def test_sc009_the_texts():
    """050/FR-008, FR-010, FR-011, SC-009."""
    skill = (REPO / 'plugins' / 'francis-kit' / 'skills' / 'map-project' / 'SKILL.md').read_text(encoding='utf-8')
    verify = skill[skill.index('## Verify'):skill.index('## Refresh')]
    refresh = skill[skill.index('## Refresh'):]
    refresh = refresh[:refresh.index('\n## ', 3)] if '\n## ' in refresh[3:] else refresh
    assert any('`changed`' in l and '--check' in l for l in verify.splitlines())
    assert any('`changed`' in l and '--fix' in l for l in refresh.splitlines())
    business = (REPO / 'plugins' / 'francis-kit' / 'skills' / 'business-doc' / 'SKILL.md').read_text(encoding='utf-8')
    assert '`changed`' in business
    log = (REPO / 'CHANGELOG.md').read_text(encoding='utf-8')
    section = log[log.index('## Unreleased'):log.index('\n## 0.27.0')]   # down to 0.27.0, the last release without it
    assert any(all(w in l for w in ('`changed`', '`lost`', '--fix', 'nothing red')) for l in section.splitlines())


def test_one_old_neighbour_is_enough_above_or_below(r):
    """050, Terms: beside the old neighbour, the line just above or the line just below."""
    cite(r)
    lines = grown('    ' + NEW)
    lines[8] = 'def report(day, shop, fmt):'          # only the line below is the old one
    source(r, lines)
    assert verdicts(r) == ['changed']
    lines = grown('    ' + NEW)
    lines[10] = '    return run(command, fmt)'       # only the line above
    source(r, lines)
    assert verdicts(r) == ['changed']


def test_a_blank_neighbour_is_no_neighbour(repo):
    """050, Terms: the neighbour's text is not blank."""
    source(repo, ['# 1', '', "command = 'report {day} {shop}';", '', '# 5'])
    write_diagram(repo, [{'path': 'app/report.py', 'line': 3}])
    source(repo, ['# 1', '', NEW, '', '# 5'])
    assert verdicts(repo) == ['lost']


def test_the_first_line_grown_beside_the_line_below(repo):
    """050, Terms: at line 1 only the line below can be the old neighbour."""
    source(repo, [OLD, 'return run(command)', '# 3'])
    write_diagram(repo, [{'path': 'app/report.py', 'line': 1}])
    source(repo, [NEW, 'return run(command)', '# 3'])
    assert verdicts(repo) == ['changed']


def test_the_refresh_counts_changed_as_broken():
    """050/FR-009, without the render SC-008 needs."""
    done = subprocess.run([sys.executable, '-c', 'import refresh; print(refresh.BROKEN)'], capture_output=True,
                          text=True, encoding='utf-8', cwd=REPO / 'plugins' / 'francis-kit' / 'skills' / 'business-doc' / 'scripts')
    assert done.returncode == 0 and "'changed'" in done.stdout, done.stdout + done.stderr
