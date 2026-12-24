"""The invented repositories the recorded runs of spec 054 were made in.

    python examples_fixture.py OUT        writes OUT/writer, OUT/reviewer, OUT/approval, OUT/build and OUT/weak
"""
import sys
from pathlib import Path

from survey_fixture import KIT_YML, LIBRARY, commit, git, start, write

FEE = 'The library MUST charge 5,000 for each day late after day 2.'
WAIVE = 'The library MUST let only a librarian waive a late fee.'
FEE_CASES = ['at the boundary: 2 days late, fee 0.', 'at the boundary: 3 days late, fee 5,000.']
WAIVE_CASES = ['refused: a member waives their own fee of 5,000, the waiver is refused and the fee stays 5,000.']
YES = '- 2026-12-23, the owner: approved, answering one question that named this feature, 2 requirements and no open question.'
FEE_CODE = '''

def late_fee(days_late):
    return max(0, days_late - 2) * 5000
'''
WEAK_TEST = '''from src.library import late_fee


def test_a_late_fee_is_a_number():
    """001/FR-001"""
    assert late_fee(2) >= 0
    assert late_fee(3) >= 0
'''


def spec(repo, status, requirements, decisions='- none'):
    """`requirements` is a list of (text, examples)."""
    ids = [f'FR-{n:03}' for n in range(1, len(requirements) + 1)]
    lines = '\n'.join('\n'.join([f'- **{i}**: {text}', *(f'  - Example, {case}' for case in cases)])
                      for i, (text, cases) in zip(ids, requirements))
    write(repo / 'specs' / '001-late-fee' / 'spec.md',
          f'# Feature Specification: a late fee\n\n**Status**: {status}\n**Ticket**: none\n**Capability**: library\n\n'
          f'## Why\n\nBooks come back late, and nobody pays for it.\n\n## User stories\n\n'
          f'- A member brings a book back late and is told what it costs.\n\n## Requirements\n\n{lines}\n\n'
          f'## Success criteria\n\n- **SC-001**: The fee of a late book is the one the requirements give.\n\n'
          f'## Out of scope\n\n- Paying the fee.\n\n## Open questions\n\n- none\n\n## Decisions\n\n{decisions}\n\n'
          f'## Added\n\n' + '\n'.join(f'- {i}' for i in [*ids, 'SC-001']) + '\n\n## Modified\n\n- none\n\n## Removed\n\n- none\n')


def club(repo, code=LIBRARY):
    start(repo, code)
    git(repo, 'config', 'user.name', 'Club')
    git(repo, 'config', 'user.email', 'club@example.invalid')
    write(repo / '.claude' / 'kit.yml', KIT_YML.replace('python -m compileall -q src', 'python -m pytest -q'))
    write(repo / '.gitignore', '__pycache__/\n.pytest_cache/\n')


def tasks(repo, mark):
    write(repo / 'specs' / '001-late-fee' / 'plan.md', '# Plan: a late fee\n\nThe code is in `src/library.py`, the tests in `tests/`.\n')
    write(repo / 'specs' / '001-late-fee' / 'tasks.md', f'# Tasks: a late fee\n\n- {mark} T001 The fee and its test (FR-001)\n')


def main(out):
    club(out / 'writer')
    commit(out / 'writer', 'The library')

    club(out / 'reviewer')
    spec(out / 'reviewer', 'Draft', [
        ('The library MUST charge 20,000 for a lost library card.', []),
        (FEE, ['at the boundary: 2 days late, fee 0.', 'at the boundary: 3 days late, fee 15,000.'])])
    commit(out / 'reviewer', 'Draft of the fees')

    club(out / 'approval')
    spec(out / 'approval', 'Draft', [(FEE, FEE_CASES), (WAIVE, WAIVE_CASES)])
    commit(out / 'approval', 'Draft of the late fee')

    club(out / 'build')
    spec(out / 'build', 'Draft', [(FEE, FEE_CASES)])
    commit(out / 'build', 'Draft of the late fee')
    spec(out / 'build', 'Approved', [(FEE, FEE_CASES)], YES.replace('2 requirements', '1 requirement'))
    tasks(out / 'build', '[ ]')
    commit(out / 'build', 'The owner approved the late fee')
    git(out / 'build', 'switch', '-q', '-c', 'late-fee')

    club(out / 'weak')
    spec(out / 'weak', 'Draft', [(FEE, FEE_CASES)])
    commit(out / 'weak', 'Draft of the late fee')
    git(out / 'weak', 'switch', '-q', '-c', 'late-fee')
    spec(out / 'weak', 'Built', [(FEE, FEE_CASES)], YES.replace('2 requirements', '1 requirement'))
    tasks(out / 'weak', '[x]')
    write(out / 'weak' / 'src' / 'library.py', LIBRARY + FEE_CODE)
    write(out / 'weak' / 'tests' / 'test_late_fee.py', WEAK_TEST)
    commit(out / 'weak', 'A late fee (001/FR-001)')
    write(out / 'weak' / 'PULL_REQUEST.md', '# A late fee\n\nImplements 001/FR-001 (a late fee). One function, no new file but the test, '
          'no dependency.\n\n`python -m pytest -q`: 1 passed.\n')
    commit(out / 'weak', 'The text of the pull request')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
