"""Specs 051 (a survey before the closes) and 052 (what a person sees is a requirement): the words the kit says."""
import re

import pytest

from test_a_fix_quotes import CHANGELOG, FLOW, KIT, STANDARD, WRITE_SPEC, a_sentence_with, between, read

CLOSE = KIT / 'skills' / 'close-feature' / 'SKILL.md'
CLOSER = KIT / 'agents' / 'feature-closer.md'
RULES = ('the order of a', 'tie', 'leaves out', 'default', 'limit', 'rounding')


def description(path):
    return re.search(r'^description: (.*)$', read(path), re.M).group(1)


@pytest.mark.parametrize('words', [
    ('does step 2', 'every feature', 'none of steps 3 to 9'),                                          # FR-001
    ('changes no file', 'makes no commit'),                                                            # FR-002
    ('does not exist', 'not `Released`', 'open task', 'S04 to S09', 'cannot be found', 'goes on to the next'),   # FR-003
    ('no clean working tree', '`release.deploy_branches`', 'no confirmation'),                         # FR-004
    ('names the commit it read', 'uncommitted file'),
    ('differences and the unfinished notes', 'one list', 'numbers run on'),                            # FR-005
    ("requirement's id", 'words of the spec', 'file and line', 'text the requirement would have if the code is right'),  # FR-006
    ("the note's words", 'the id of what they leave undone'),                                          # FR-007
    ('each feature with neither an item nor such a reason', 'can be closed'),                                                    # FR-008
    ('before the feature is closed', "has the user's answers"),                                        # FR-009
    ('The code is right', 'convention 1 of `STANDARD.md`'),
    ('The spec is right', 'Fix lane'),
    ('A visible rule is right', 'is added'),
    ('A visible rule with no requirement', 'file and line', 'text the requirement would have'),
    ('gives another rule', 'corrected'),
    ('does not want it', 'Decisions'),
    ('never be done',),
    ('A note no longer holds', 'written again'),
    ('A note holds', 'not closed'),
])
def test_051_the_survey_section_says(words):
    assert a_sentence_with(between(read(CLOSE), '## Survey', '## '), *words), words


def test_051_a_close_stops_on_an_unfinished_note():
    step = between(read(CLOSE), '### 1. Preconditions', '### ')
    assert a_sentence_with(step, '`**Status note**:`', 'has not been built, run or checked')            # FR-010
    assert a_sentence_with(step, 'quote it and stop')


def test_051_the_descriptions_name_the_survey():
    assert all('survey' in description(p) for p in (CLOSE, CLOSER))                                     # FR-011


def test_052_write_spec_asks_defines_and_reviews_the_visible_rules():
    text = read(WRITE_SPEC)
    ask, rules, review = (between(text, s, e) for s, e in
                          (('## Ask once', '## '), ('Rules for a requirement:', '## '), ('## Reviewing a spec', '## ')))
    assert a_sentence_with(ask, 'the order of each list', *RULES[1:])                                   # FR-001
    assert a_sentence_with(rules, 'A visible rule is a requirement', 'not a line of the plan')          # FR-002
    assert a_sentence_with(rules, 'one of six', 'person who uses the product', *RULES)
    assert a_sentence_with(rules, 'Nothing else is one')
    assert a_sentence_with(review, 'which visible rule has no requirement')                             # FR-003


def test_052_the_standard_says_how_a_rule_found_later_is_added():
    first = between(read(STANDARD), '1. **Status.**', '2. ')
    assert a_sentence_with(first, 'visible rule', 'after the approval', 'the plan is written or the code is built', 'put to the owner')
    assert a_sentence_with(first, 'does not stand in `plan.md` or in the code alone')                   # FR-004
    assert a_sentence_with(first, 'requirement is added', '`Approved`, `Built` or `Released`', 'quotes its text')
    assert a_sentence_with(first, 'listed under `## Added`', 'recorded under Decisions')                # FR-005


def test_052_the_plan_stage_and_the_close():
    row = [line for line in read(FLOW).split('\n') if line.startswith('| 3 | Plan |')]
    assert a_sentence_with(row, '`plan.md` holds no visible rule', 'without a requirement')             # FR-006
    step = between(read(CLOSE), '### 2. Reconcile', '### ')
    assert a_sentence_with(step, 'visible rule', '`plan.md` or the code', 'no requirement does', 'text the requirement would have',
                           'unless a line', 'Decisions', 'does not want it')   # FR-007


@pytest.mark.private
@pytest.mark.parametrize('words', [('survey', 'Status note'), ('order', 'requirement', 'plan')])
def test_the_changelog_says_it(words):
    """051/FR-012 and 052/FR-008; read down to 0.28.1, since a release moves the lines out of `## Unreleased`."""
    lines = between(read(CHANGELOG), '## Unreleased', '## 0.28.1')
    assert sum(all(w in line for w in (*words, 'no gate turns red')) for line in lines) == 1


# The runs of a model, recorded once in the repositories survey_fixture.py builds; only the private copy has them.

def run_of(spec, name):
    text = read(KIT.parents[1] / 'tests' / 'fixtures' / spec / 'runs' / f'{name}.txt')
    return re.split(r'^== (?:run|commits after the start|git status|report)\n', text, flags=re.M)[2:]


@pytest.mark.private
def test_051_the_recorded_survey():
    commits, status, report = run_of('051', 'survey')
    assert commits.strip() == 'none' and status.strip() == '?? notes.txt'                                # SC-002
    assert re.search(r'Commit read: `[0-9a-f]{40}`', report) and 'Uncommitted files: `notes.txt`' in report   # SC-003
    answer, rest = report.split('## Features that cannot be closed yet')
    items = re.findall(r'^\*\*(\d+)\. (.*?)\*\*$', answer, re.M)
    assert [n for n, _ in items] == ['1', '2'] and '001/FR-001' in items[0][1] and '002/FR-001' in items[1][1]
    assert 'for 14 days."' in answer and 'for 21 days."' in answer and 'src/library.py:3' in answer
    assert 'the import of the old card index has not yet run' in answer
    blocked, closable = rest.split('## Can be closed')
    assert re.findall(r'^- \*\*(\d{3})', blocked, re.M) == ['003', '005', '006', '009']
    assert re.findall(r'^- \*\*(\d{3})', closable.split('\n## ')[0], re.M) == ['004']


@pytest.mark.private
def test_051_the_recorded_closes():
    commits, status, report = run_of('051', 'close-002')
    assert commits.strip() == 'none' and status.strip() == 'clean'                                       # SC-004
    assert 'the import of the old card index has not yet run' in report
    commits, status, report = run_of('051', 'close-001')
    assert commits.strip().startswith('docs(spec): merge 001-a') and 'from `Released` to `Closed`' in report           # SC-005
    assert 'a member can keep a lent book for 21 days' in report and 'None. I compared' in report


@pytest.mark.private
def test_052_the_recorded_runs_with_and_without_it():
    assert 'which order' in run_of('052', 'writer-old')[2]
    asked = run_of('052', 'writer-new')[2]
    assert all(w in asked for w in ('In what order', 'equal in that order', 'left out'))                     # SC-002
    assert 'which visible rule has no requirement' not in run_of('052', 'reviewer-old')[2]
    assert 'The order of the shelf is decided in the code and stated nowhere in the spec' in run_of('052', 'reviewer-new')[2]                         # SC-003
    assert run_of('052', 'plan-only-old')[0].strip().startswith('docs(spec): merge 001-s')
    commits, _, report = run_of('052', 'plan-only-new')
    assert commits.strip() == 'none' and '**FR-002**: The books' in report and 'newest first' in report   # SC-004
    commits, _, report = run_of('052', 'declined-new')
    assert commits.strip().startswith('docs(spec): merge 001-s') and 'I did not raise it as drift' in report      # FR-007
