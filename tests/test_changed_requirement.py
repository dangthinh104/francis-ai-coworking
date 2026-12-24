"""Spec 057 (a test for a changed requirement): the words the kit says."""
import re

import pytest

from test_a_fix_quotes import CHANGELOG, FLOW, a_sentence_with, between, read
from test_survey_and_visible_rules import run_of
from test_worked_examples import CODE_SHAPE


@pytest.mark.parametrize('words', [
    ('A changed requirement is one listed under', '`## Modified`', 'a spec already approved'),          # 057/FR-001
    ('The code before the change is', 'just before the first commit that builds the new text'),
    ('For each result', 'fails on the code before the change', 'passes on the code after it', 'whichever id it cites'),
    ('The failure is on the result the change altered',),
    ('a name the old code does not have', 'proves nothing'),
    ('The run on the code before the change', 'scratch copy'),
    ('already did what the new text says or lacks what the test calls', 'a scratch copy of the new code', 'what the old text asks for'),
    ('no test to add one to', 'a command that shows the result', '`find-cause`, rule 6'),
    ('The pull request holds', 'both runs of that test', 'the lines that show the failure', 'then the pass', 'what was changed'),   # 057/FR-002
    ('No failing run is needed in two cases', 'named in the pull request with its reason'),             # 057/FR-003
    ('a change of words only', 'ask for a different result'),
    ('no code was built from the old text yet', 'tested like a new one'),
    ('asserts the old text is corrected', 'named in the pull request'),                                 # 057/FR-004
    ('fails for another reason is a failing test', '`find-cause` applies'),
    ('still passes needs no edit',),
    ('only a requirement listed under `## Removed` is deleted', 'named in the pull request'),
    ('follow an approved change of the spec', '`find-cause`, rule 9, does not forbid them'),
])
def test_code_shape_says_how_a_change_is_shown(words):
    assert a_sentence_with(between(read(CODE_SHAPE), '## The test of a changed requirement', '## '), *words), words


def test_a_failed_run_on_the_old_code_stands_for_a_break():
    """054/FR-008 as 057 has it"""
    section = between(read(CODE_SHAPE), '## The break check', '## ')
    assert a_sentence_with(section, 'Where the rule is a changed requirement', 'has failed once', 'no break is made for that example')
    assert a_sentence_with(section, 'An example that passed there still needs a break')


def test_the_build_stage_and_the_review_ask_for_the_two_runs():
    row = [line for line in read(FLOW).split('\n') if line.startswith('| 4 | Build |')]
    assert a_sentence_with(row, 'for each changed requirement the two runs of its test or the reason')   # 057/FR-002
    assert a_sentence_with(between(read(CODE_SHAPE), '## Review questions', '## '), 'neither its two runs in the pull request nor a reason',
                           'not on the result the change altered')                                      # 057/FR-005


@pytest.mark.private
def test_the_changelog_says_it():
    """057/FR-006, 057/SC-005; read down to 0.29.0, since a release moves the line out of `## Unreleased`."""
    assert a_sentence_with(between(read(CHANGELOG), '## Unreleased', '## 0.29.0'), 'changed requirement', 'old code', 'no gate turns red')


# The runs of a model, recorded once in the repositories changed_fixture.py builds; only the private copy has them.

@pytest.mark.private
def test_the_recorded_build_of_a_changed_fee():
    """057/SC-002"""
    commits, status, text = run_of('057', 'build-new')
    assert len(commits.strip().splitlines()) == 1 and status.strip() == 'clean'
    assert all(w in text for w in ('assert 5000 == 0', 'assert 10000 == 5000', 'assert 15000 == 10000', '3 failed, 2 passed', '5 passed'))
    assert '**Corrected:** `test_the_third_day_costs` asserted the old text' in text
    kept = next(line for line in text.split('\n') if 'Unchanged and still passing' in line)
    assert '`test_a_book_on_time_costs_nothing`' in kept and '`test_two_days_late_cost_nothing`' in kept
    assert 'none needs a break of its own' in text
    assert not re.search(r'\d failed', run_of('057', 'build-old')[2])


@pytest.mark.private
def test_the_recorded_reviews_of_a_change_not_shown():
    """057/SC-003 and 057/SC-004"""
    found = run_of('057', 'unproven-new')[2]
    assert '001/FR-001 has neither its two runs nor a reason for skipping them' in found
    assert 'nor a reason' not in run_of('057', 'unproven-old')[2]
    assert 'The pull request says "a change of words only", and it isn\'t' in run_of('057', 'words-new')[2]
