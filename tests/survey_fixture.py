"""The invented repositories the recorded runs of specs 051 and 052 were made in.

    python survey_fixture.py OUT        writes OUT/survey, OUT/after-answer, OUT/plan-only, OUT/declined and OUT/unlisted
"""
import subprocess
import sys
from pathlib import Path

GIT = ('git', '-c', 'user.name=Club', '-c', 'user.email=club@example.invalid', '-c', 'core.autocrlf=false',
       '-c', 'commit.gpgsign=false')
KIT_YML = """version: 2
projects:
  - name: club
    root: .
    interface: false
    test: ["python -m compileall -q src"]
    lint: []
    release: {pr_target: main, deploy_branches: [live]}
    tracker: {type: none}
"""
LIBRARY = '''def lend(book, member):
    book.holder = member
    book.days_left = 21
    return book


def take_back(book):
    book.holder = None
    return book
'''
SHELF = '''

def shelf(books):
    return sorted(books, key=lambda book: book.bought_on, reverse=True)
'''
LONGER = 'A member MUST be able to keep a lent book for 14 days.'
AGREED = 'A member MUST be able to keep a lent book for 21 days.'


def git(repo, *args):
    return subprocess.run([*GIT, '-C', str(repo), *args], check=True, capture_output=True, encoding='utf-8').stdout


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))


def feature(repo, name, title, status, requirements, note='', plan='The code is in `src/library.py`.', task='[x]',
            decisions='- none'):
    folder = repo / 'specs' / name
    ids = [f'FR-{n:03}' for n in range(1, len(requirements) + 1)]
    lines = '\n'.join(f'- **{i}**: {text}' for i, text in zip(ids, requirements))
    note = f'**Status note**: {note}\n' if note else ''
    added = '\n'.join(f'- {i}' for i in ids)
    write(folder / 'spec.md', f'# Feature Specification: {title}\n\n**Status**: {status}\n{note}**Ticket**: none\n'
          f'**Capability**: library\n\n## Requirements\n\n{lines}\n\n## Decisions\n\n{decisions}\n\n## Added\n\n{added}\n\n'
          f'## Modified\n\n- none\n\n## Removed\n\n- none\n')
    if status != 'Draft':
        write(folder / 'plan.md', f'# Plan: {title}\n\n{plan}\n')
        write(folder / 'tasks.md', f'# Tasks: {title}\n\n- {task} T001 {title}\n')


def start(repo, code=LIBRARY):
    repo.mkdir(parents=True)
    git(repo, 'init', '-q', '-b', 'main')
    write(repo / '.claude' / 'kit.yml', KIT_YML)
    write(repo / 'CLAUDE.md', '# Club library\n\nThe library of an invented club. Pushing to `live` deploys.\n')
    write(repo / 'src' / 'library.py', code)


def commit(repo, message):
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', message)


def lending(repo, length=LONGER, decisions='- none'):
    feature(repo, '001-a', 'lending a book', 'Released',
            [length, 'A member MUST be able to bring a lent book back.'], decisions=decisions)


def survey(repo):
    start(repo)
    lending(repo)
    feature(repo, '002-b', 'the old card index', 'Released',
            ['The library MUST hold the books of the old card index.'],
            note='The import script is written; the import of the old card index has not yet run.',
            plan='`src/import_cards.py` reads the cards and is run once by hand.')
    write(repo / 'src' / 'import_cards.py', 'def import_cards(lines):\n    return [line.strip() for line in lines]\n')
    feature(repo, '003-c', 'fines', 'Draft', ['A member MUST pay for a book brought back late.'])
    feature(repo, '004-d', 'one holder', 'Released', ['A lent book MUST name the member who holds it.'])
    feature(repo, '005-e', 'reminders', 'Released', ['A member MUST be reminded of a late book.'], task='[ ]')
    feature(repo, '006-f', 'reading room seats', 'Released', ['A visitor MUST be able to reserve a seat.'],
            plan='The seats are kept by the reading room.')
    commit(repo, 'The library')
    write(repo / 'notes.txt', 'Ask about the shelf by the door.\n')


def unlisted(repo):
    """A project whose one spec, a Draft, has a list and says nothing of its order."""
    start(repo, LIBRARY + SHELF)
    feature(repo, '001-s', 'the shelf page', 'Draft', ['A member MUST be able to see the books of the library.'])
    commit(repo, 'The library')


def after_answer(repo):
    start(repo)
    lending(repo, AGREED, '- 2026-12-22, the owner: 001/FR-001 says 21 days and no longer 14, as the code does, "yes".')
    commit(repo, 'The library, 001/FR-001 as the owner answered')
    git(repo, 'switch', '-q', '-c', 'work')


def plan_only(repo, decisions='- none'):
    start(repo, LIBRARY + SHELF)
    feature(repo, '001-s', 'the shelf page', 'Released', ['A member MUST be able to see the books of the library.'],
            plan='`shelf` in `src/library.py` returns the books, newest first.',
            decisions=decisions)
    commit(repo, 'The library')
    git(repo, 'switch', '-q', '-c', 'work')


if __name__ == '__main__':
    out = Path(sys.argv[1])
    survey(out / 'survey')
    after_answer(out / 'after-answer')
    plan_only(out / 'plan-only')
    plan_only(out / 'declined', '- 2026-12-22, the owner: the order of the shelf is not wanted as a requirement.')
    unlisted(out / 'unlisted')
