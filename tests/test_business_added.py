"""Spec 039, SC-014: 036's Term "A finding of a page" as modified, a requirement added since the page was written."""
import pytest

import business_fixture as bf
from test_business_doc import (INDEX, MEMBERS, b, b_template, check, edit, living, save,  # noqa: F401
                               unparseable)
from test_business_doctor import copy, counts, doctor, removed
from test_kit_gate import gate

NEW = '- **001/FR-004**: The secretary MUST greet each new member by email once it is accepted. (specs/001-a)\n'


def add_requirement(repo):
    edit(living(repo), lambda t: t + NEW)


def test_sc014_a_requirement_a_close_added_is_a_finding_of_the_index_page(b, tmp_path):
    without = doctor(removed(copy(b, tmp_path, 'none')))
    add_requirement(b)
    save(b)
    r = check(b)
    assert r.code == 1 and r.findings() == [(INDEX, 'requirement added')], r.out + r.err
    assert '001/FR-004' in r.out
    found = doctor(b)
    lines = found.stdout.splitlines()
    at = next(i for i, l in enumerate(lines) if l.strip().startswith('STALE S21 (the business document)'))
    assert f'{INDEX}: requirement added: ' in lines[at + 1] and '001/FR-004' in lines[at + 1], found.stdout
    p, g, d, s, n = counts(without)
    assert found.returncode == without.returncode and counts(found) == (p, g, d, s - 1, n + 1)
    verdict = gate(b)
    assert verdict.code == 0 and verdict.verdict.startswith('kit-gate: passed: '), '\n'.join(verdict.lines)


def test_sc014_the_same_line_not_committed_is_no_finding(b):
    add_requirement(b)
    r = check(b)
    assert r.code == 0 and r.findings() == [], r.out + r.err


def test_sc014_an_unreadable_page_does_not_hide_it(b):
    add_requirement(b)
    edit(b / MEMBERS, unparseable)
    save(b)
    r = check(b)
    assert r.code == 2 and r.unread() == [MEMBERS] and r.findings() == [(INDEX, 'requirement added')], r.out
    assert '001/FR-004' in r.out


def test_sc014_a_released_feature_not_yet_closed_is_no_finding(b):
    spec = b / 'specs' / '010-p' / 'spec.md'
    spec.parent.mkdir(parents=True)
    spec.write_text('# Feature Specification: a fee\n\n**Status**: Released\n**Ticket**: none\n'
                    '**Capability**: members\n\n## Requirements\n\n- **FR-001**: A member MUST pay a fee once a year.\n',
                    encoding='utf-8')
    save(b)
    r = check(b)
    assert r.code == 0 and r.findings() == [], r.out + r.err


def test_sc014_a_requirement_in_a_living_spec_at_the_pin_that_no_page_cites_is_no_finding(b):
    at_pin = bf.git(b, 'show', f'{bf.COMMITS["P"]}:specs/_living/members/spec.md')
    assert '001/FR-002' in at_pin
    assert '001/FR-002' not in (b / MEMBERS).read_text(encoding='utf-8')
    r = check(b)
    assert r.code == 0 and r.findings() == [], r.out


@pytest.mark.parametrize('rewritten', [False, True])
def test_sc014_a_removed_or_rewritten_declaration_adds_nothing(b, rewritten):
    text = living(b).read_text(encoding='utf-8')
    old = text.splitlines()[-1]
    new = (old.replace('Removed by specs/008-z', 'Removed by specs/009-q') if rewritten
           else '- **001/FR-009**: Removed by specs/009-q (was specs/001-a)')
    edit(living(b), lambda t: t.replace(old, new) if rewritten else t + new + '\n')
    save(b)
    r = check(b)
    assert r.code == 0 and r.findings() == [], r.out


def test_review_a_project_root_whose_name_starts_with_a_dot(tmp_path):
    import importlib.util
    from test_business_refresh import SCRIPTS
    spec = importlib.util.spec_from_file_location('business_check', SCRIPTS / 'business_check.py')
    check_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check_module)
    repo = tmp_path / 'r'
    bf.start(repo)
    root = repo / '.tools' / 'app'
    (root / 'specs' / '_living' / 'members').mkdir(parents=True)
    (root / 'specs' / '_living' / 'members' / 'spec.md').write_text(
        '# Living spec: members\n\n## Requirements\n\n- **001/FR-001**: A visitor MUST be able to join. (specs/001-a)\n',
        encoding='utf-8')
    bf.commit(repo, 'one', '2026-12-10T09:00:00+00:00')
    assert check_module.living_ids_at(root.resolve(), 'HEAD') == {'001/FR-001'}
