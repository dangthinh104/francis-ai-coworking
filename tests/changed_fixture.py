"""The invented repositories the recorded runs of spec 057 were made in.

    python changed_fixture.py OUT        writes OUT/build, OUT/unproven and OUT/words
"""
import sys
from pathlib import Path

from examples_fixture import FEE, FEE_CASES, FEE_CODE, club, spec, tasks
from survey_fixture import LIBRARY, commit, git, write

LATER = 'The library MUST charge 5,000 for each day late after day 3.'
LATER_CASES = ['at the boundary: 3 days late, fee 0.', 'at the boundary: 4 days late, fee 5,000.', 'past the boundary: 5 days late, fee 10,000.']
DEARER = 'The library MUST charge 6,000 for each day late after day 2.'
DEARER_CASES = ['at the boundary: 2 days late, fee 0.', 'at the boundary: 3 days late, fee 6,000.', 'past the boundary: 4 days late, fee 12,000.']
YES = '- 2026-12-23, the owner: approved, answering one question that named this feature, no new requirement, one changed, and no open question.'
HOLD = '''from src.library import late_fee


def test_a_book_on_time_costs_nothing():
    """001/FR-001"""
    assert late_fee(0) == 0


def test_two_days_late_cost_nothing():
    """001/FR-001"""
    assert late_fee(2) == 0
'''
OLD = '''

def test_the_third_day_costs():
    """001/FR-001"""
    assert late_fee(3) == 5000
'''


def change(repo, status, text, cases, mark):
    lines = '\n'.join([f'- `001/FR-001`: {text}', *(f'  - Example, {case}' for case in cases)])
    folder = repo / 'specs' / '002-another-fee'
    write(folder / 'spec.md', f'# Feature Specification: another late fee\n\n**Status**: {status}\n**Ticket**: none\n**Capability**: library\n\n'
          f'## Why\n\nThe members asked for another fee.\n\n## User stories\n\n- A member brings a book back late and pays the new fee.\n\n'
          f'## Requirements\n\n- none of its own: it changes 001/FR-001, under Modified.\n\n## Success criteria\n\n'
          f'- **SC-001**: The fee of a late book is the one 001/FR-001 now gives.\n\n## Out of scope\n\n- Fees already charged.\n\n'
          f'## Open questions\n\n- none\n\n## Decisions\n\n{YES if status != "Draft" else "- none"}\n\n## Added\n\n- SC-001\n\n'
          f'## Modified\n\n{lines}\n\n## Removed\n\n- none\n')
    if status != 'Draft':
        write(folder / 'plan.md', '# Plan: another late fee\n\nThe code is in `src/library.py`, the tests in `tests/`.\n')
        write(folder / 'tasks.md', f'# Tasks: another late fee\n\n- {mark} T001 The new fee and its test (001/FR-001)\n')


def start(repo, tests, text, cases):
    """The old fee released on `main`, and the new one approved there; the branch `another-fee` checked out."""
    club(repo, LIBRARY + FEE_CODE)
    spec(repo, 'Released', [(FEE, FEE_CASES)])
    tasks(repo, '[x]')
    write(repo / 'tests' / 'test_late_fee.py', tests)
    commit(repo, 'A late fee (001/FR-001)')
    change(repo, 'Draft', text, cases, '')
    commit(repo, 'Draft of another late fee')
    change(repo, 'Approved', text, cases, '[ ]')
    commit(repo, 'The owner approved another late fee')
    git(repo, 'switch', '-q', '-c', 'another-fee')


def built(repo, text, cases, old, new, said):
    change(repo, 'Built', text, cases, '[x]')
    code = LIBRARY + FEE_CODE
    write(repo / 'src' / 'library.py', code.replace(old, new))
    commit(repo, 'Another late fee (001/FR-001)')
    write(repo / 'PULL_REQUEST.md', f'# Another late fee\n\nBuilds 002: 001/FR-001 changes.{said} One line changed, no new file, no new abstraction, '
          'no dependency, nothing beside the requirement.\n\n`python -m pytest -q`: 2 passed.\n')
    commit(repo, 'The text of the pull request')


def main(out):
    start(out / 'build', HOLD + OLD, LATER, LATER_CASES)
    start(out / 'unproven', HOLD, LATER, LATER_CASES)
    built(out / 'unproven', LATER, LATER_CASES, 'days_late - 2', 'days_late - 3', '')
    start(out / 'words', HOLD, DEARER, DEARER_CASES)
    built(out / 'words', DEARER, DEARER_CASES, '5000', '6000', ' It is a change of words only.')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
