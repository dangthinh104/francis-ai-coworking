"""Spec 054 (worked examples for risky rules): the words the kit says. The reader they rely on is tested in test_spec_history.py."""
import re

import pytest

from test_a_fix_quotes import CHANGELOG, FLOW, KIT, STANDARD, WRITE_SPEC, a_sentence_with, between, read
from test_survey_and_visible_rules import run_of

CODE_SHAPE = KIT / 'skills' / 'code-shape' / 'SKILL.md'


@pytest.mark.parametrize('words', [
    ('A risky rule carries worked examples', 'adds or changes'),                                        # 054/FR-001
    ('A risky rule is a requirement about', 'money', 'permission', 'cannot be undone', 'refuses a person something or costs money'),
    ('A worked example is one case', 'concrete values', 'what is given', 'what comes out'),
    ('two at the boundary', 'the last value before', 'the first value after', 'one refusal', 'one more past the boundary where the outcome grows with the value', 'one ordinary case where it has neither',
     'more only when the owner asks'),
    ('one case in a plain sentence', 'indented line of its own', 'no blank line between', 'given first', 'result last'),   # 054/FR-002
    ('S20 (the spec history) and the commit guard read', 'in this form only'),
    ("from the requirement's text or from the owner", 'never from what the code gives'),                # 054/FR-003
    ('A value neither has given is asked',),
])
def test_write_spec_says_what_an_example_is(words):
    assert a_sentence_with(between(read(WRITE_SPEC), 'Rules for a requirement:', '## '), *words), words


def test_the_approval_question_shows_the_examples():
    """054/FR-004"""
    rule_5 = [line for line in read(FLOW).split('\n') if line.startswith('5. Nothing is built from a `Draft`')]
    for text in (between(read(WRITE_SPEC), '## Stop', '## '), between(read(STANDARD), '1. **Status.**', '2. '), rule_5):
        assert a_sentence_with(text, 'question also shows', 'marked', 'worked examples', 'there is none')


def test_an_example_is_text_of_its_requirement_and_has_a_test():
    first, citing = between(read(STANDARD), '1. **Status.**', '2. '), between(read(STANDARD), '### Citing a requirement', '### ')
    assert a_sentence_with(first, 'part of the text of its requirement', 'the living spec included',
                           'only after the yes a changed requirement needs')                            # 054/FR-005
    assert a_sentence_with(citing, 'Each worked example has a test', 'cites its requirement', "example's own values", 'given and expected')  # 054/FR-006
    assert a_sentence_with(citing, 'another value than an approved example', 'the code is corrected')   # 054/FR-007
    assert a_sentence_with(citing, 'asked only where the example itself is in doubt')


@pytest.mark.parametrize('words', [
    ('change the code of a risky rule on purpose', 'the outcome of a worked example', 'see them fail'),  # 054/FR-008
    ('in a scratch copy', 'before the feature is `Built`', 'the test of each example has failed once', 'expected value'),
    ('One break may make several tests fail',),
    ('syntax error', 'proves nothing'),
    ('every test stays green', 'did not reach the rule', 'does not guard it and is corrected'),
    ('made once', 'only when the review of stage 5 changes'),                                           # 054/FR-009
    ('runs only the tests that cite the rule',),
    ('No commit, no test of the suite and no step of CI holds it',),
    ('The pull request holds', 'what was changed', 'the command', 'the lines that show each failure'),   # 054/FR-010
])
def test_code_shape_says_how_a_rule_is_broken(words):
    assert a_sentence_with(between(read(CODE_SHAPE), '## The break check', '## '), *words), words


def test_the_build_stage_and_the_reviews_ask_for_it():
    row = [line for line in read(FLOW).split('\n') if line.startswith('| 4 | Build |')]
    assert a_sentence_with(row, 'the break check', 'risky rule with worked examples')                   # 054/FR-010
    assert a_sentence_with(between(read(CODE_SHAPE), '## Review questions', '## '), 'no output of a break check',
                           'values are not those of its examples')                                     # 054/FR-011
    assert a_sentence_with(between(read(WRITE_SPEC), '## Reviewing a spec', '## '), 'Which risky rule has no worked example',
                           'does not follow from the text of its requirement')


@pytest.mark.private
def test_the_changelog_says_it():
    """054/FR-012, 054/SC-008; read down to 0.29.0, since a release moves the line out of `## Unreleased`."""
    lines = between(read(CHANGELOG), '## Unreleased', '## 0.29.0')
    assert a_sentence_with(lines, 'worked examples', 'the owner approves', 'break check', 'no gate turns red')


# The runs of a model, recorded once in the repositories examples_fixture.py builds; only the private copy has them.

@pytest.mark.private
def test_the_recorded_drafts_and_reviews():
    """054/SC-002 and 054/SC-003"""
    drafted = run_of('054', 'writer-new')[2].split('- **FR-')
    fee = next(part for part in drafted if 'MUST charge a late fee' in part)
    assert re.findall(r'^  - Example, at the boundary: .*(\d) days late, fee ([\d,]+)\.$', fee, re.M) == [('2', '0'), ('3', '5,000')]
    order = next(part for part in drafted if 'in order of days late' in part)
    assert 'Example' not in order and '  - Example,' not in run_of('054', 'writer-old')[2]
    reviewed = run_of('054', 'reviewer-new')[2]
    assert 'does not follow from spec.md:18' in reviewed and 'this money rule has no worked example' in reviewed
    assert 'worked example' not in run_of('054', 'reviewer-old')[2]


@pytest.mark.private
def test_the_recorded_approval_question():
    """054/SC-004"""
    commits, status, asked = run_of('054', 'approval-new')
    assert commits.strip() == 'none' and status.strip() == '?? specs/INDEX.md'
    assert asked.count('  - Example, ') == 3 and 'marked as risky and the examples above?' in asked
    assert '  - Example, ' not in run_of('054', 'approval-old')[2]


@pytest.mark.private
def test_the_recorded_build_and_the_review_of_a_weak_test():
    """054/SC-005 and 054/SC-006"""
    commits, status, text = run_of('054', 'build-new')
    assert len(commits.strip().splitlines()) == 1 and status.strip() == 'clean'
    assert 'assert 5000 == 0' in text and 'assert 10000 == 5000' in text
    assert 'break check' not in run_of('054', 'build-old')[2].lower()
    assert 'The pull request has no break check output' in run_of('054', 'weak-new')[2]
    assert 'break check' not in run_of('054', 'weak-old')[2].lower()
