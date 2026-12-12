"""Spec 039, SC-007 to SC-010 and SC-013: the close writes the business document again in a third commit.

The closes were made by the building session doing the steps of this branch's close-feature skill by
hand on fixture E, the pages derived by a scripted writer from fixture B's recorded pages, each commit
with the fixture's fixed name and date; the feature-closer agent was not started.
Their commits are kept under tests/fixtures/039/closes/<case>/ (the files each commit leaves, its message,
date and id, and the close report), and replayed here: the ids match only where every byte does."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import business_fixture as bf
from archify_fakes import business_env
from business_fixture import LATER, git
from test_business_doc import INDEX, MEMBERS, CITED, change_first_line, check, insert_above, items, skill_files
from test_business_doctor import doctor, s21

KIT = Path(__file__).resolve().parent.parent / 'plugins' / 'francis-kit'
CLOSE_SKILL = KIT / 'skills' / 'close-feature' / 'SKILL.md'
CLOSER = KIT / 'agents' / 'feature-closer.md'
CLOSES = LATER / 'closes'
REFRESH = KIT / 'skills' / 'business-doc' / 'scripts' / 'refresh.py'
TODAY = ('docs(spec): ', 'chore(comments): ')
BROKEN = ('lost', 'file gone', 'past eof', 'ambiguous', 'weak anchor')


@pytest.fixture(scope='session')
def e_template(tmp_path_factory):
    repo = tmp_path_factory.mktemp('e') / 'E'
    bf.build_closing(repo)
    return repo


@pytest.fixture
def e(e_template, tmp_path):
    repo = tmp_path / 'E'
    shutil.copytree(e_template, repo)
    return repo


def recorded(case):
    return json.loads((CLOSES / case / 'commits.json').read_text(encoding='utf-8'))


def report(case):
    return (CLOSES / case / 'report.txt').read_text(encoding='utf-8')


def business(repo):
    folder = repo / 'docs' / 'business'
    return {p.relative_to(repo).as_posix(): p.read_bytes() for p in sorted(folder.rglob('*')) if p.is_file()} \
        if folder.is_dir() else {}


def log(repo, since):
    """[(id, subject, [files])] of the commits after `since`, oldest first."""
    out = []
    for line in git(repo, 'log', '--reverse', '--format=%H %s', f'{since}..HEAD').splitlines():
        sha, subject = line.split(' ', 1)
        touched = git(repo, 'show', '--format=', '--name-only', sha).split()
        out.append((sha, subject, touched))
    return out


def made_today(commits):
    """The commits close-feature makes today: one or two, its living spec and its comment pass."""
    assert 1 <= len(commits) <= 2 and all(s.startswith(TODAY) for _, s, _ in commits), commits
    assert commits[0][1].startswith(TODAY[0])
    assert not any(f.startswith('docs/') for _, _, touched in commits for f in touched), commits


def page_pins(repo):
    found = {}
    for path in (repo / 'docs' / 'business').glob('*.archify.md'):
        found[path.name] = re.search(r' repo_revision=(\S+)', path.read_text(encoding='utf-8')).group(1)
    for path in (repo / 'docs' / 'business').glob('*.json'):
        rev = json.loads(path.read_text(encoding='utf-8')).get('meta', {}).get('repository', {}).get('revision')
        if rev:
            found[path.name] = rev
    return found


def only_skill_files(repo, touched):
    folder = repo / 'docs' / 'business'
    allowed = {p.relative_to(repo).as_posix() for p in skill_files(folder)}
    assert touched and all(f.startswith('docs/business/') and (f in allowed or not (repo / f).exists())
                           and re.search(r'\.(archify\.md|json|html)$', f) for f in touched), touched


def closed(repo):
    spec = (repo / 'specs' / '008-n' / 'spec.md').read_text(encoding='utf-8')
    living = (repo / 'specs' / '_living' / 'members' / 'spec.md').read_text(encoding='utf-8')
    assert '**Status**: Closed' in spec and '**008/FR-001**' in living


def step_citing(repo, requirement, code=None):
    page = repo / MEMBERS
    titles = {m.group(1): m.group(2) for m in re.finditer(r'^@source (\S+) title="([^"]*)"', page.read_text(
        encoding='utf-8'), re.M)}
    rows = []
    for kind, cells in items(page):
        cited = CITED.findall(' '.join(cells))
        if any(titles.get(c, '').startswith(requirement) for c in cited) and (code is None or code in cited):
            rows.append((kind, cells))
    return rows


def commit_alone(repo, change, message):
    change(repo)
    return bf.commit(repo, message, '2026-12-10T13:30:00+00:00')


# SC-007

def test_sc007_the_close_adds_its_commits_and_one_more_that_writes_the_document_again(e):
    notes = (e / 'docs' / 'business' / 'notes.txt').read_bytes()
    remotes = git(e, 'for-each-ref', 'refs/remotes')
    base = git(e, 'rev-parse', 'HEAD').strip()
    last = bf.replay(e, 'refreshed')
    commits = log(e, base)
    made_today(commits[:-1])
    only_skill_files(e, commits[-1][2])
    closed(e)
    (leave,) = [s for s, a in sources_of(e).items() if a.get('path') == 'src/members.py' and 'leave' in s]
    rows = step_citing(e, '008/FR-001', leave)
    assert rows and rows[0][0] == 'step', rows
    close_last = commits[-2][0]
    assert set(page_pins(e).values()) == {close_last}
    assert (e / 'docs' / 'business' / 'notes.txt').read_bytes() == notes
    assert git(e, 'for-each-ref', 'refs/remotes') == remotes
    r = check(e)
    assert r.code == 0, r.out + r.err
    text = report('refreshed')
    assert re.search(r'^7\. The business document: refreshed\b', text, re.M) and last in text
    assert any(l.lstrip('- ').startswith('added') and rows[0][1][0] in l for l in text.splitlines()), text


def sources_of(repo):
    return {m.group(1): dict(re.findall(r'(\w+)=("[^"]*"|\S+)', m.group(2)))
            for m in re.finditer(r'^@source (\S+)(.*)$', (repo / MEMBERS).read_text(encoding='utf-8'), re.M)}


def test_sc007_with_the_lost_change_the_close_writes_no_broken_citation(e):
    commit_alone(e, change_first_line, 'lost change')
    base = git(e, 'rev-parse', 'HEAD').strip()
    bf.replay(e, 'lost')
    commits = log(e, base)
    made_today(commits[:-1])
    only_skill_files(e, commits[-1][2])
    r = check(e)
    assert not {kind for _, kind in r.findings()} & set(BROKEN) and r.code in (0, 1), r.out + r.err


# SC-008

def test_sc008_without_docs_business_the_close_is_as_today(e):
    commit_alone(e, lambda r: shutil.rmtree(r / 'docs' / 'business'), 'no business document')
    base = git(e, 'rev-parse', 'HEAD').strip()
    docs = sorted(p.relative_to(e).as_posix() for p in (e / 'docs').rglob('*'))
    bf.replay(e, 'no-docs')
    made_today(log(e, base))
    closed(e)
    assert sorted(p.relative_to(e).as_posix() for p in (e / 'docs').rglob('*')) == docs


# SC-009

@pytest.mark.parametrize('case,words', [
    ('no-archify', 'archify is not installed'),
    ('render-fails', 'archify failed to render'),
    ('no-origin', 'no `origin` url'),
])
def test_sc009_where_the_document_cannot_be_written_the_feature_still_closes(e, case, words):
    if case == 'no-origin':
        git(e, 'remote', 'remove', 'origin')
    before = business(e)
    base = git(e, 'rev-parse', 'HEAD').strip()
    bf.replay(e, case)
    made_today(log(e, base))
    closed(e)
    assert business(e) == before
    text = report(case)
    assert re.search(r'^7\. The business document: not refreshed\b', text, re.M) and words in text, text


def test_sc009_after_a_close_without_archify_the_doctor_is_stale_until_the_skill_runs(e):
    bf.replay(e, 'no-archify')
    r = check(e)
    assert r.code == 1 and r.findings() == [(INDEX, 'requirement added')] and '008/FR-001' in r.out, r.out
    found = doctor(e)
    lines = found.stdout.splitlines()
    at = next(i for i, l in enumerate(lines) if l.strip().startswith('STALE S21'))
    assert '008/FR-001' in lines[at + 1], found.stdout
    bf.replay(e, 'no-archify-then-skill')
    assert s21(doctor(e)) == ['PASS S21 (the business document)']


def test_sc004_after_that_close_the_refresh_names_the_requirement_and_changes_nothing(e):
    from test_business_refresh import archify_found
    if not archify_found():
        pytest.skip('the refresh renders: node and archify are needed')
    bf.replay(e, 'no-archify')
    insert_above(e)
    bf.commit(e, 'moved change', '2026-12-10T15:00:00+00:00')
    before = business(e)
    done = subprocess.run([sys.executable, str(REFRESH), '--root', '.'], cwd=e, capture_output=True, text=True, env=business_env(),
                          encoding='utf-8')
    assert done.returncode == 1 and '008/FR-001' in done.stdout and 'business-doc skill' in done.stdout, done.stdout
    assert business(e) == before and git(e, 'status', '--porcelain', 'docs/business') == ''


# SC-010

def test_sc010_two_closes_on_parallel_branches(e):
    folder = CLOSES / 'parallel'
    plan = json.loads((folder / 'commits.json').read_text(encoding='utf-8'))
    bf.replay(e, 'parallel', plan['before'])
    start = git(e, 'rev-parse', 'HEAD').strip()
    git(e, 'branch', 'main')
    git(e, 'checkout', '-q', '-b', 'X')
    bf.replay(e, 'parallel', plan['X'])
    git(e, 'checkout', '-q', 'main')
    git(e, 'merge', '-q', '--ff-only', 'X')
    git(e, 'checkout', '-q', '-b', 'Y', start)
    bf.replay(e, 'parallel', plan['Y'])
    merging = subprocess.run(['git', 'merge', '--no-edit', 'main'], cwd=e, capture_output=True, text=True,
                             encoding='utf-8')
    assert merging.returncode != 0
    conflicted = git(e, 'diff', '--name-only', '--diff-filter=U').split()
    assert any(f.startswith('docs/business/') for f in conflicted), conflicted
    for path in conflicted:
        if path.startswith('docs/business/'):
            git(e, 'checkout', '--theirs', '--', path)
    merge = bf.replay(e, 'parallel', plan['merge'])
    assert len(git(e, 'rev-list', '--parents', '-n', '1', merge).split()) == 3
    bf.replay(e, 'parallel', plan['after'])
    (after,) = log(e, merge)
    only_skill_files(e, after[2])
    assert set(page_pins(e).values()) == {merge}
    assert step_citing(e, '008/FR-001') and step_citing(e, '009/FR-001')
    r = check(e)
    assert r.code == 0, r.out + r.err


# SC-013: what the kit says

def test_sc013_close_feature_names_the_third_commit_and_the_files_the_skill_writes():
    text = CLOSE_SKILL.read_text(encoding='utf-8')
    assert 'docs/business/' in text and 'third commit' in text
    assert 'It changes Markdown and comments only.' not in text
    assert re.search(r'Markdown and comments only[^.\n]*docs/business/', text) or \
        'Markdown and comments only' not in text
    assert 'target' in text and 'merge' in text and 'never by merging two versions of a page by hand' in text


def test_sc013_the_feature_closer_may_commit_the_skill_files_and_still_never_pushes():
    text = CLOSER.read_text(encoding='utf-8')
    (limit,) = [l for l in text.splitlines() if l.startswith('- Edit only Markdown files and comment lines')]
    assert 'docs/business/' in limit and 'third commit' in limit, limit
    assert 'Never push, merge, or open a pull request.' in text
