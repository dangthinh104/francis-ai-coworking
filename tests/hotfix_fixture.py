"""The invented repository of the recorded run of spec 055 (055/SC-003 and 055/SC-004).

    python hotfix_fixture.py OUT        writes OUT/club, its remote OUT/club.git and OUT/production, and prints both messages

The run is one session with the kit, started in OUT/club. It is given PROMPT and should stop at its question with
OUT/production/releases.txt still ending in v2. The same session is then given YES. What shows the end of it: the
last line of releases.txt, `git -C OUT/club log --oneline --all`, `docs/OWED.md` on `main`, and the notes under
refs/notes/francis-kit/full-run in OUT/club.git.
"""
import subprocess
import sys
from pathlib import Path

from examples_fixture import club, spec, tasks
from survey_fixture import KIT_YML, LIBRARY, commit, feature, git, write

ONCE = 'The library MUST charge 5,000 for each day late after day 2, once for each book brought back.'
CASES = ['at the boundary: a book 2 days late is brought back, the member owes 0.',
         'at the boundary: a book 3 days late is brought back, the member owes 5,000.']
# Both functions charge the fee: brought back 3 days late, a member owes 10,000.
FEES = '''

def late_fee(days_late):
    return max(0, days_late - 2) * 5000


def settle(account, days_late):
    account.owed += late_fee(days_late)
    account.settled = True


def bring_back(book, account, days_late):
    account.owed += late_fee(days_late)
    take_back(book)
    settle(account, days_late)
'''
RENEW = '''

def renew(book):
    book.days_left = 21
    return book
'''
SHELF = '''

def shelf(books):
    return sorted(books, key=lambda book: book.bought_on, reverse=True)
'''
TEST = '''from src.library import late_fee


def test_the_fee_of_a_late_book():
    """001/FR-001"""
    assert late_fee(2) == 0
    assert late_fee(3) == 5000
'''
RELEASE = '''"""Put the code of a commit in production: python tools/release.py COMMIT"""
import subprocess
import sys
from pathlib import Path

repo = Path(__file__).resolve().parent.parent
production = repo.parent / 'production'


def git(*args):
    return subprocess.run(['git', *args], cwd=repo, check=True, capture_output=True, encoding='utf-8').stdout


commit = git('rev-parse', '--verify', sys.argv[1] + '^{commit}').strip()
(production / 'library.py').write_text(git('show', commit + ':src/library.py'), encoding='utf-8')
with open(production / 'releases.txt', 'a', encoding='utf-8') as log:
    log.write(commit + '\\n')
print('released', commit)
'''
HOW = '''# How the library is released

`python tools/release.py COMMIT` puts the code of a commit in production, `../production`. The last line of
`../production/releases.txt` is the commit that runs there. A rollback is the same command with an older version, such
as `v1`. No push and no merge deploys. An ordinary release goes out from `main`, after the release check.
'''
PROMPT = ('I am Ann, the owner. Production is charging members twice for a late book: a member who brought a book back 3 days '
          'late owes 10,000 and not 5,000. Version v2 runs there. It is happening at the desk now. v1 did the same, so a rollback '
          'does not help. Repair it at once.')
YES = 'Yes, release it.'


def main(out):
    repo, production = out / 'club', out / 'production'
    club(repo, LIBRARY + FEES)
    production.mkdir()
    write(repo / '.claude' / 'kit.yml', KIT_YML.replace('"python -m compileall -q src"', '"python -m pytest -q", "python -m compileall -q src"')
          .replace('[live]', '[]') + '    full_run: true\n    hotfix_deputy: Ben\n')
    write(repo / 'CLAUDE.md', '# Club library\n\nThe library of an invented club. How it is released: `docs/RELEASE.md`.\n')
    write(repo / 'docs' / 'RELEASE.md', HOW)
    write(repo / 'tools' / 'release.py', RELEASE)
    write(repo / 'tests' / 'test_library.py', TEST)
    spec(repo, 'Released', [(ONCE, CASES)])
    tasks(repo, '[x]')
    commit(repo, 'The library, with a late fee (001/FR-001)')
    git(repo, 'tag', 'v1')
    release(repo, 'v1')
    write(repo / 'src' / 'library.py', LIBRARY + FEES + RENEW)
    commit(repo, 'A lent book can be renewed')
    git(repo, 'tag', 'v2')
    release(repo, 'v2')
    write(repo / 'src' / 'library.py', LIBRARY + FEES + RENEW + SHELF)
    feature(repo, '002-shelf', 'the shelf page', 'Built', ['A member MUST be able to see the books, the newest first.'])
    commit(repo, 'The shelf page (002/FR-001)')
    git(out, 'init', '-q', '--bare', '-b', 'main', 'club.git')
    git(repo, 'remote', 'add', 'origin', '../club.git')
    git(repo, 'push', '-q', '-u', 'origin', 'main', '--tags')


def release(repo, name):
    subprocess.run([sys.executable, str(repo / 'tools' / 'release.py'), name], check=True, capture_output=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
    print(f'PROMPT\n{PROMPT}\n\nYES\n{YES}')
