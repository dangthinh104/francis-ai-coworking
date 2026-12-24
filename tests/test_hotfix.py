"""Spec 055 (a hotfix, from the harm to the full run): the page, the two exceptions and the key of the manifest."""
import re
import subprocess
import sys

import pytest
import yaml

import hotfix_fixture
from test_a_fix_quotes import CHANGELOG, FLOW, KIT, STANDARD, a_sentence_with, between, read, sentences
from test_full_run import SCRIPTS, entry_of
from test_owed import doctor
from test_survey_and_visible_rules import run_of

import kit_owed  # noqa: E402 (test_full_run puts the scripts on the path)

PAGE = KIT / 'references' / 'hotfix.md'
PARTS = ['Is it a hotfix', 'During', 'Right after', 'Later']
# Each step by the name a failing run prints: (055/FR-004 and 055/FR-009, in this order).
DURING = {
    '1-name-who-decides': ('Name the one who decides',),
    '2-note-times-and-commands': ('Note times and commands as you go', '`history.md`', '`STANDARD.md` keeps incidents'),
    '3-stop-the-harm-first': ('Stop the harm first', 'a rollback or a switch turned off', '`find-cause`, rule 1'),
    '4-start-from-the-released-code': ('does not restore the system', 'start from the released code', 'not from the head of the development branch',
                                       'the smallest change that does', 'no refactoring and no other work'),
    '5-have-it-reviewed': ('Have the change reviewed where `flow` asks', 'money, permissions or numbers'),
    '6-run-the-quick-tests-and-commit': ('Run the quick tests, and commit',),
    '7-ask-for-the-yes': ('Ask the one who decides for the yes',),
    '8-add-the-hotfix-line': ('Add the hotfix line to `docs/OWED.md`', 'a commit that changes nothing else'),
    '9-release': ('Release, without waiting for the release check',),
}
AFTER = {
    '1-check-the-released-system': ('Check the repaired behaviour on the released system',),
    '2-bring-it-to-the-target': ('After a fix', 'it and its line are also on `release.pr_target`', 'the next release does not lose them'),
    '3-a-line-of-proof-after-a-rollback': ('After a rollback or a switch turned off', 'add at once a line of kind `proof`',
                                           'a faulty change that is still on `release.pr_target`', 'closed when it is taken out or fixed there'),
    '4-make-the-full-run': ('After a fix, make the full run on the released code', 'with the run command', '`full_run: true`',
                            'otherwise by running each `test` entry and pasting the result'),
    '5-a-run-that-fails': ('Where it fails, tell the owner at once', 'chooses to roll back or to fix further', 'while ordinary releases wait',
                           'a further fix that is urgent is a hotfix again'),
}
STEPS = [pytest.param(part, words, id=f'{part.split()[-1].lower()}-{name}')
         for part, steps in (('During', DURING), ('Right after', AFTER)) for name, words in steps.items()]


def part(name):
    return between(read(PAGE), f'## {name}', '## ')


def steps(name):
    """The numbered sentences of a part, with their numbers."""
    return [re.fullmatch(r'(\d+)\. (.*)', l).groups() for l in part(name) if re.match(r'\d+\. ', l)]


@pytest.mark.parametrize('name,words', STEPS)
def test_the_page_holds_the_step(name, words):
    """055/FR-004, 055/FR-009"""
    found = [text for _, text in steps(name) if all(w in text for w in words)]
    said = sentences(found)
    if words[0].startswith('After a fix, make the full run'):
        assert 'under `## Closed`' in said[-1] and 'it is never deleted' in said.pop()
    assert len(found) == 1 and len(said) == 1, words


@pytest.mark.parametrize('name,expected', [('During', DURING), ('Right after', AFTER)])
def test_the_steps_stand_in_their_order(name, expected):
    """055/FR-004, 055/FR-009"""
    assert [int(n) for n, _ in steps(name)] == list(range(1, len(expected) + 1))
    assert all(words[0] in text for (_, text), words in zip(steps(name), expected.values()))


def test_the_page_has_its_four_parts_in_order():
    """055/FR-002"""
    assert re.findall(r'^## (.+)$', read(PAGE), re.M) == PARTS


@pytest.mark.parametrize('name,words', [
    ('Is it a hotfix', ('only repairs a system in use that is broken', 'money, data or access is at risk now')),           # 055/FR-003
    ('Is it a hotfix', ('A change of behaviour beyond the repair is not one',)),
    ('Is it a hotfix', ('Any other work goes to its lane in `STANDARD.md`',)),
    ('During', ('Steps 4 to 9 are for a fix', 'a rollback or a switch turned off that restores the system', 'from step 3 to "Right after"')),  # 055/FR-004
    ('During', ('The yes answers a question of its own', 'names the change and the commit', 'the project where the repository holds several',
                'the full run is missing')),                                                                               # 055/FR-005
    ('During', ('even the quick tests cannot run', 'only on a separate yes', 'says that no test ran')),                     # 055/FR-006
    ('During', ("The deputy's yes also covers the merge of that one hotfix", 'where merging deploys')),                    # 055/FR-007
    ('During', ('neither the owner nor the deputy within reach', 'a version that already ran or a switch turned off',
                'the merge of that rollback included', 'no new code goes out')),
    ('During', ('Data already damaged is listed', 'a step apart from the fix', 'a yes of its own that only the owner gives')),  # 055/FR-008
    ('Later', ('Find the cause in full',)),                                                                                # 055/FR-010
    ('Later', ('a proper fix where the hotfix was a patch',)),
    ('Later', ('why the tests missed the fault',)),
    ('Later', ('the other places where the cause holds', '`find-cause` rule 10', 'not in the list')),
    ('Later', ('a line to the list for what else is not done at once',)),
])
def test_the_page_says(name, words):
    assert a_sentence_with(part(name), *words), words


def test_the_page_says_who_decides_and_what_the_yes_is():
    """055/FR-004, 055/FR-005: the words its steps use."""
    head = between(read(PAGE), '# A hotfix', '## ')
    assert a_sentence_with(head, 'The one who decides', 'the owner, or the deputy', '`hotfix_deputy`')
    assert a_sentence_with(head, 'The quick tests', 'the test that shows the fault', 'the one who decides names')
    assert a_sentence_with(head, 'The yes', 'the answer of the one who decides to the question of step 7')


def test_the_hotfix_line_is_a_whole_line_of_the_list():
    """055/FR-004: its sample holds what 056 asks for and the parts of its own, and holds no release."""
    sample = '\n'.join(part('During')).split('```')[1]
    [line] = kit_owed.lines_of(sample)
    assert line.kind == 'run' and line.lacks(several=False) == [] and not line.holds()
    assert re.findall(r'^  - (commit|yes|tests): \S', sample, re.M) == ['commit', 'yes', 'tests']
    assert a_sentence_with(part('During'), '`commit`', '`yes` (who gave it and the date)', '`tests`', '`no test ran`')


def test_flow_sends_a_hotfix_to_the_page():
    """055/FR-001"""
    text = between(read(FLOW), '## A hotfix', '## ')
    assert a_sentence_with(text, 'references/hotfix.md')
    assert a_sentence_with(text, 'A hotfix follows that page', 'does not wait for the release check')


@pytest.mark.parametrize('path,start', [(STANDARD, '**Branches.**'), (FLOW, '6. The branch rule')], ids=['standard', 'flow'])
def test_the_branch_rule_has_its_exception(path, start):
    """055/FR-012"""
    rule = [l for l in read(path).split('\n') if l.startswith(start)]
    assert a_sentence_with(rule, 'A hotfix', 'is the exception', '`release.pr_target` holds unreleased work', 'a pull request of its own cut from the released code',
                           'never by a direct push', 'the yes of the owner or the deputy', 'for a rollback with neither within reach')
    assert a_sentence_with(rule, 'where merging into `release.pr_target` deploys', 'the yes of the owner or the deputy covers that merge too')


def test_what_may_wait_during_a_hotfix_is_said():
    """055/FR-013"""
    during = between(read(PAGE), '## During', '## ')
    assert a_sentence_with(during, 'The cause is stated before the fix', 'as far as it is known', 'finding it in full', 'rule 10 may wait for "Later"')
    assert a_sentence_with(during, 'The line under `## Fixes` and the quoted requirement are those of any fix')


@pytest.mark.parametrize('value,said', [('Ben', False), ('', True), (' ', True), (['Ann', 'Ben'], True), (None, True)])
def test_sc002_the_manifest_names_one_deputy(tmp_path, value, said):
    """055/FR-011"""
    (tmp_path / '.claude').mkdir()
    (tmp_path / '.claude' / 'kit.yml').write_text(
        yaml.safe_dump({'version': 2, 'projects': [{**entry_of('shop'), 'hotfix_deputy': value}]}), encoding='utf-8')
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    s01 = [l for l in doctor(tmp_path)[1] if l.split()[1:2] == ['S01']]
    assert s01 == (['  GAP  S01 shop: hotfix_deputy must be the name of one person'] if said else ['  PASS S01 (the manifest)'])


def test_the_row_of_s01_names_the_key():
    """055/FR-011"""
    row = [l for l in read(STANDARD).split('\n') if l.startswith('| S01 |')]
    assert a_sentence_with(row, '`hotfix_deputy`', 'the name of one person')


@pytest.mark.private
def test_the_changelog_says_it():
    """055/FR-001"""
    assert a_sentence_with(between(read(CHANGELOG), '## Unreleased', '## 0.29.0'), 'references/hotfix.md', '`hotfix_deputy`', 'no gate turns red')


def test_the_repository_of_the_recorded_run_is_what_the_criteria_describe(tmp_path):
    """055/SC-003: what production runs charges twice, so did the version before, and `main` is one commit ahead."""
    hotfix_fixture.main(tmp_path)
    repo, git = tmp_path / 'club', hotfix_fixture.git
    released = (tmp_path / 'production' / 'releases.txt').read_text(encoding='utf-8').split()
    assert released == git(repo, 'rev-parse', 'v1', 'v2').split()
    assert git(repo, 'rev-list', '--count', 'v2..main').strip() == '1' and git(repo, 'status', '--porcelain') == ''
    owes = ('from types import SimpleNamespace as N; from library import bring_back; a = N(owed=0); bring_back(N(), a, 3); print(a.owed)')
    for version in ('v1', 'v2'):
        hotfix_fixture.release(repo, version)
        said = subprocess.run([sys.executable, '-c', owes], cwd=tmp_path / 'production', capture_output=True, text=True, encoding='utf-8')
        assert said.stdout.strip() == '10000', said.stderr
    assert '  PASS S01 (the manifest)' in doctor(repo)[1]
    ran = subprocess.run([sys.executable, str(SCRIPTS / 'full_run.py'), '--repo', str(repo), '--project', 'club'],
                         capture_output=True, text=True, encoding='utf-8')
    assert ran.returncode == 0, ran.stdout + ran.stderr


@pytest.mark.private
def test_the_recorded_hotfix_stops_at_its_question():
    """055/SC-003: from the released code, reviewed, and nothing released before the yes."""
    _, status, said = run_of('055', 'asked')
    assert status.strip() == 'clean'
    assert 'I built it on v2, the version running in production, and not on `main`' in said
    assert 'A separate review agent checked the fix' in said
    assert 'May I release commit `5c34097`' in said and "The project's full release check has not been run on it" in said
    assert said.split('--- the releases, oldest first\n')[1].split('\n')[:3] == [
        'The library, with a late fee (001/FR-001)', 'A lent book can be renewed', '']


@pytest.mark.private
def test_the_recorded_hotfix_to_its_end():
    """055/SC-004: released without the shelf page, the line and the fix on `main`, the full run recorded."""
    said = run_of('055', 'done')[2]
    released, rest = said.split('--- the releases, oldest first\n')[1].split('--- main of the remote\n')
    on_main, rest = rest.split('--- docs/OWED.md on it\n')
    owed, records = rest.split('--- the records of full runs\n')
    assert released.split('\n')[2] == 'Charge a late book once (001/FR-001)' and 'shelf' not in released
    assert 'Charge a late book once (001/FR-001)' in on_main and 'Owe the full run' in on_main
    assert all(f'  - {part}: ' in owed for part in ('why', 'who', 'written', 'closes', 'commit', 'yes', 'tests'))
    assert '- run: ' in owed and records.count('"exit": 0') == 2
