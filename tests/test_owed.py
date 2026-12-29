"""Spec 056 (a list of what is owed), in the fixture of 053."""
import datetime
import random
import re
import subprocess
import sys
import time

import pytest

from test_a_fix_quotes import CHANGELOG, STANDARD, a_sentence_with, between, read
from test_full_run import SCRIPTS, check, commit, entry_of, fixture, git, repository, run  # noqa: F401 (a fixture)

import kit_owed  # noqa: E402 (test_full_run puts the scripts on the path)

DAY = datetime.date.today()
BEFORE, AFTER = (str(DAY + datetime.timedelta(days=n)) for n in (-1, 1))


def line(kind, owed, due=None, **parts):
    parts = {'why': 'no time', 'who': 'Ann', 'written': '2026-01-02', 'closes': 'it is done', 'due': due, **parts}
    return f'- {kind}: {owed}\n' + ''.join(f'  - {k}: {v}\n' for k, v in parts.items() if v) + '\n'


RUN, PROOF = line('run', 'the full run of the fix'), line('proof', 'the test of the double fee')
CLOSED = line('proof', 'the test of the double fee', closed='2026-01-03, tests/test_fee.py')
LIST = ('# Owed\n\n' + RUN + PROOF + line('work', 'the proper fix', AFTER) + line('work', 'the other place', BEFORE)
        + line('work', 'the page for staff', AFTER, who='') + '## Closed\n\n' + line('proof', 'the test of the first fee', closed='2026-01-03, the test is in'))


def doctor(repo):
    r = subprocess.run([sys.executable, str(SCRIPTS / 'kit_doctor.py'), '--repo', str(repo), '--all'],
                       capture_output=True, text=True, encoding='utf-8')
    return r.returncode, r.stdout.splitlines()


def owed(lines):
    """The line of S23 and those below it."""
    at = next(i for i, l in enumerate(lines) if l.split()[1:2] == ['S23'])
    end = next(i for i, l in enumerate(lines[at + 1:], at + 1) if not l.startswith('         '))
    return [l.strip() for l in lines[at:end]]


def lists(repo, text, where='docs/OWED.md'):
    return commit(repo, **{where.replace('/', '__'): text})


def test_sc002_the_doctor_shows_what_is_owed(fixture):
    """056/FR-006"""
    code, before = doctor(fixture)
    lists(fixture, LIST)
    code_after, after = doctor(fixture)
    head, *shown = owed(after)
    assert head.startswith('OWED  S23 (what is owed)') and 'never count as a gap' in head
    assert [re.sub(r'^(LAPSED )?docs/OWED.md:\d+ ', r'\1', s) for s in shown] == [
        f'LAPSED work: the other place (due {BEFORE})', 'run: the full run of the fix', 'proof: the test of the double fee',
        f'work: the proper fix (due {AFTER})', f'work: the page for staff (due {AFTER}); lacks who']
    assert 'docs/OWED.md:3 run' in shown[1]
    gaps = [re.search(r'(\d+) gap', l)[1] for l in (before[-1], after[-1])]
    assert code_after == code and gaps[0] == gaps[1]
    note = [int((re.search(r'(\d+) notes?', l) or [0, 0])[1]) for l in (before[-1], after[-1])]
    assert note[1] == note[0] + 1


def test_sc005_without_a_list_nothing_is_said(fixture):
    """056/FR-006"""
    assert not any('S23' in l for l in doctor(fixture)[1])
    assert run(fixture)[0] == 0
    code, out = check(fixture)
    assert code == 0 and 'holds' not in out


def test_a_list_with_nothing_open_passes(fixture):
    """056/FR-006"""
    lists(fixture, '# Owed\n\n## Closed\n\n' + CLOSED)
    assert '  PASS S23 (what is owed)' in doctor(fixture)[1]


def test_sc003_and_sc004_proof_holds_the_release_until_it_is_closed(fixture):
    """053/FR-009 as 056 has it"""
    lists(fixture, LIST)
    assert run(fixture)[0] == 0
    code, out = check(fixture)
    assert code == 1 and 'shop: passed' in out
    assert [l.strip() for l in out.splitlines() if 'holds the release' in l] == [
        f"holds the release: docs/OWED.md:{LIST[:LIST.index('- proof')].count(chr(10)) + 1} proof: the test of the double fee"]
    first = git(fixture, 'rev-parse', 'HEAD')
    lists(fixture, LIST.replace(PROOF, '', 1) + CLOSED)
    assert 'no record' in check(fixture)[1] and run(fixture)[0] == 0
    code, out = check(fixture)
    assert code == 0 and 'holds' not in out
    assert check(fixture, first)[0] == 1                      # the list of the commit asked about, not the one on disk


@pytest.mark.parametrize('text', [
    '- run: a\n', '- work: a\n', '- Work: a\n', '* work: a\n', '- work: the word proof: is no kind here\n',
    '- work: a\n\n  more of it\n', '- work: a\n  more of it\n', '## Closed\n\n### 2026\n\n- proof: a\n  - closed: b\n',
    '- work: a\n\n## Closed\n\n- proof: b\n  - Closed: c\n', '## Closed\n\n- proof: a\n  - closed: it said\n    12 passed\n',
    # lists and wrapped texts below a part
    '- run: a\n  - why: b\n  - tests:\n    - tests/test_fee.py\n    - tests/test_split.py\n',
    '- work: a\n  - why:\n    - long\n    - two owners\n      2. deeper\n  - who: Ben\n',
    '- run: a\n  - closes: the record shows that the full\n    run - of this commit or a later one - passed\n',
    '- run: a\n  - tests:\n    - run: npm test\n  - why: b\n  - who: Ann\n',
    '- work: a\n  - closes: the full\n    run: later\n    proof of it is the log\n  - who: Ann\n',
    '- run: a\n  - yes (owner): Ann\n  - 2 tests: passed\n  - tests: `a:b`\n'])
def test_a_list_in_the_form_holds_no_release_without_a_proof(text):
    """056/FR-008, 053/FR-009 as 056 has it"""
    assert not [l.named() for l in kit_owed.lines_of('# Owed\n\n' + text) if l.holds()]


@pytest.mark.parametrize('text', [
    '- proof: a\n', '- Proof: a\n', '- **proof**: a\n', '* [x] proof: a\n', '1. proof: a\n', '- the test of the fee\n', '- prof: a\n',
    'the test of the fee\n', '- work: a\nand more of it\n', '- work: a\n\nproof of the fee\n', '<!-- - proof: a -->\n', '-\u00a0proof: a\n',
    '## Closed\n\n- proof: a\n\n## Later\n\n- proof: b\n', '## Closed soon\n\n- proof: a\n', '- work: a\n - the test of the fee\n',
    # under another line
    '- work: a\n  - why: b\n - proof: c\n', '- work: a\n\n  - proof: b\n', '- work: a\n    - proof: c\n', '- work: a\n\t- proof: c\n',
    '- work: a\n  - why: b\nproof: y\n', '- work: a\n  - why: b\n  - proof - y\n', '- work: a\n  - proof -> y\n', '- work: a\n  - proof: y\n',
    '- work: a\n  - **proof** the double fee is gone\n', '- work: a\n  - proof -> y: z\n', '- work: a\n  - proof\uff1ay\n', '- work: a\n  -\u00a0proof: y\n',
    '- work: a\n  - why: b\n    > proof: c\n', '- work: a\n  - why: b\n    - [x] proof: c\n', '- work: a\n  - \u200bproof: c\n', '- work: a\n  1. the test\n',
    '- work: a\n  - the test of the fee\n', '### Next\n\n    - why: b\n', '- work: a\n\n### Next\n\n  - why: b\n',
    '- work: a\n more\n', '- work: a\n  - proofs: b\n', '- work: a\n  - : b\n',
    # a heading only a person sees ends what is closed
    '## Closed <!--\n\n- proof: a\n', '## Closed\n\n- run: a\n\n## Open <!-- new ones here -->\n\n- proof: b\n',
    '## Closed\n\n- run: a\n\n ## Open\n\n- proof: b\n', '## Closed\n\n- run: a\n\nStill open\n----------\n\n- proof: b\n',
    '## Closed\n\n- run: a\n\n  ## Open\n\n- proof: b\n', '## Closed\n\n- run: a\n\n   Still open\n   ---\n\n- proof: b\n',
    '## Closed\n\n- run: a\n\n<h2>Open</h2>\n\n- proof: b\n'])
def test_what_may_be_owed_as_a_proof_holds(text):
    """056/FR-008, 053/FR-009 as 056 has it: what is not in the form is not passed over."""
    assert [l for l in kit_owed.lines_of('# Owed\n\n' + text) if l.holds()]


@pytest.mark.parametrize('kind,parts,lacks', [
    ('run', {}, []), ('proof', {'why': ''}, ['why']), ('proof', {'closes': '', 'who': ''}, ['who', 'closes']),
    ('proof', {'written': '2026-02-30'}, ['written']), ('work', {}, ['due']), ('work', {'due': 'soon'}, ['due']),
    ('work', {'due': '2026-02-03'}, []), ('later', {}, ['the form of a line or a part (STANDARD.md, "What is owed")'])])
def test_what_a_line_lacks(kind, parts, lacks):
    """056/FR-002, 056/FR-003"""
    [found] = kit_owed.lines_of(line(kind, 'the thing', **parts))
    assert found.lacks(several=False) == lacks
    assert found.lacks(several=True) == (lacks if kind == 'later' else sorted(
        {*lacks, 'project'}, key=['why', 'who', 'written', 'closes', 'project', 'due'].index))


def test_a_closed_line_that_lacks_a_part_is_shown_and_has_not_lapsed():
    """056/FR-006"""
    lines = kit_owed.lines_of('## Closed\n\n' + line('work', 'a', BEFORE, who='', closed='c') + line('work', 'b', BEFORE, closed='c'))
    assert kit_owed.shown(lines, False, DAY) == ['closed, docs/OWED.md:3 work: a; lacks who']


def test_a_line_due_today_has_not_lapsed():
    """056/FR-006"""
    [found] = kit_owed.lines_of(line('work', 'a', str(DAY)))
    assert not found.lapsed(DAY) and found.lapsed(DAY + datetime.timedelta(days=1))


def test_a_part_of_several_text_lines_and_one_the_kit_does_not_read():
    """056/FR-002: the parts 055 adds are passed over."""
    [found] = kit_owed.lines_of('- run: the full run\n  of the fix\n  - commit: abc\n    more\n  - why: the harm\n    went on\n  - who: Ann\n')
    assert found.owed == 'the full run of the fix' and found.fields == {'commit': 'abc more', 'why': 'the harm went on', 'who': 'Ann'}
    assert found.lacks(several=False) == ['written', 'closes']


def test_each_project_has_a_list_of_its_own(tmp_path):
    """056/FR-001, 056/FR-002, 053/FR-009 as 056 has it"""
    repo = repository(tmp_path, [entry_of('shop', 'shop'), entry_of('desk', 'desk')])
    lists(repo, '# Owed\n\n' + PROOF, 'desk/docs/OWED.md')
    assert owed(doctor(repo)[1])[1].endswith('; lacks project')
    assert run(repo)[0] == run(repo, name='desk')[0] == 0
    code, out = check(repo)
    assert code == 1 and out.index('shop: passed') < out.index('desk: passed') < out.index('holds the release')
    assert out.count('holds the release') == 1


@pytest.mark.parametrize('words', [
    ('A line starts at the left edge', '`- run: text`', '`- proof: text`', '`- work: text`'),                          # 056/FR-008
    ('A part of it stands below it as `- name: text`', 'two or three blanks'),
    ('A text that goes on', 'two blanks or more', 'four or more where it is itself a list'),
    ('A heading starts with `#` at the left edge', 'holds no comment'),
    ('Any other text is not in the form', 'under `## Closed` too', 'a sentence at the left edge', 'a heading indented by one to three blanks', 'an underlined one that is indented by less than four', 'a comment', 'a code block', 'an indented text that opens with `proof:`', 'a part whose name opens with `proof`'),
    ('under the project\'s root', 'one file for each project', 'made when its first line is needed'),                 # 056/FR-001
    ('A line holds its kind', 'where the repository holds several', 'what is owed', 'why` it was left', 'who` does it',
     'the day it was written', 'what closes it'),
    ('A line under `## Closed` also holds `closed`', 'what closed it'),                                                                     # 056/FR-002
    ('`run` is the full run of a hotfix that went out before it',),
    ('`proof` is what the next ordinary release must not go out without', 'does not exist yet', 'the removal or repair of a faulty change'),
    ('`work` is anything else put off',),
    ('the release check exits 0 only when no line of `proof` is open', 'none under `## Closed` lacks its `closed`', 'none whose kind cannot be read', 'open or closed'),               # 053/FR-009
    ('A line of `work` also holds', 'a date to be done by', 'set by the owner', '7 days after the day the line was written',
     'where the owner said none'),                                                                                    # 056/FR-003
    ('never deleted', 'with what closed it', '`proof` or `work` in the change that closes it',
     'a line of `run` in the next change after the run that passed'),                                                 # 056/FR-004
    ('A line of `run` is closed by a full run that passed', 'later code that holds the fix', 'the next ordinary release is one'),  # 056/FR-005
    ('only adds lines to the list waits for no release check', 'a new line of `proof` would hold the change'),
    ('While a full run and its release go on it waits like any other change', 'unless it belongs to a hotfix'),          # 056/FR-007
])
def test_sc001_the_standard_says_it(words):
    assert a_sentence_with(between(read(STANDARD), '## What is owed', '## Rules'), *words), words


def test_the_standard_names_the_list_and_the_rule():
    """056/FR-001, 056/FR-006"""
    assert re.search(r'^docs/OWED\.md  +\S', '\n'.join(between(read(STANDARD), '## Layout', '## ')), re.M)
    [row] = [l for l in between(read(STANDARD), '## Rules', '## ') if l.startswith('| S23 |')]
    assert 'never counts as a gap' in row and '`due` has passed first' in row


def test_the_sample_of_the_standard_is_read_as_it_says():
    """056/FR-002, 056/FR-003"""
    sample = '\n'.join(between(read(STANDARD), '## What is owed', '## Rules')).split('```')[1]
    found = kit_owed.lines_of(sample)
    assert [(l.kind, l.lacks(False)) for l in found] == [('proof', []), ('work', []), ('proof', [])]
    assert [l.closed for l in found] == [False, False, True]


@pytest.mark.private
def test_the_changelog_says_what_is_owed():
    """056/FR-001"""
    assert a_sentence_with(between(read(CHANGELOG), '## Unreleased', '## 0.29.0'), '`docs/OWED.md`', 'S23', 'no gate turns red')


def test_the_parts_of_a_hotfix_line_are_no_lines_of_their_own():
    """055/FR-009, 056/FR-005: a line of `run` holds nothing."""
    text = '# Owed\n\n- run: the full run\n  - why: b\n  - commit: 1a2b3c4\n  - yes: Ann, 2026-12-23\n  - tests: no test ran\n'
    assert [line.kind for line in kit_owed.lines_of(text)] == ['run']


@pytest.mark.parametrize('text', [
    '- work: a\n```\n## Closed\n```\n\n- proof: b\n',
    '- work: a\n  - why: c\n    ```\n## Closed\n    ```\n- proof: b\n',
    '- work: a\n\n```\n## Closed\n```\n\n- proof: b\n',
    '- work: a\n  ```\n  <!-- c\n  ```\n\n- proof: b\n\n<!-- d -->\n',
    '- work: a `<!--` nobody closed\n- proof: b\n- work: the `-->` that was meant\n',
    '- work: a\n  - why:\n    - ```\n      log\n      ```\n- proof: b\n- work: c\n  ```\n  x\n  ```\n',
    '- work: a\n  - why: b\n    ```\n- proof: b\n\n## Closed\n\n- work: c\n  ```\n  x\n  ```\n',
    '- work: a\n<!-- what we saw:\n```\nTypeError\n-->\n- proof: b\n- work: c\n  ```\n  x\n  ```\n',
    '- work: a <!-- the ` key --> in `x`\n- proof: b\n- work: c <!-- later -->\n',
])
def test_a_code_block_or_a_comment_hides_no_release(text):
    """056/FR-008, 053/FR-009 as 056 has it: the first of them that is open holds, so nothing after it can be missed."""
    lines = kit_owed.lines_of('# Owed\n\n' + text)
    proof = next(l for l in lines if (l.kind, l.owed) == ('proof', 'b'))
    assert proof.holds() or any(l.holds() and l.kind is None and l.at < proof.at for l in lines)


def test_a_text_not_in_the_form_is_named_and_takes_no_part_of_another_line():
    """056/FR-008, 056/FR-006"""
    lines = kit_owed.lines_of('- work: a\n  - who: Ann\n- prof: b\n  - who: Ben\n- run: c\nand more\n  - who: Cy\n')
    assert [(l.at, l.kind, l.fields.get('who')) for l in lines] == [
        (1, 'work', 'Ann'), (3, None, 'Ben'), (5, 'run', 'Cy'), (6, None, None)]
    leaning = kit_owed.lines_of('- work: a\n - work: b\n   - who: Ben\n')
    assert [(l.at, l.kind, l.fields.get('who')) for l in leaning] == [(1, 'work', None), (2, None, 'Ben')]
    [deep] = kit_owed.lines_of('- work: a\n    - who: Ann\n')
    assert not deep.fields and deep.owed == 'a - who: Ann'
    assert 'docs/OWED.md:6 and more; lacks the form of a line or a part (STANDARD.md, "What is owed")' in kit_owed.shown(lines, False, DAY)


def test_lists_made_at_random_hold_what_is_open():
    """056/FR-008, 053/FR-009 as 056 has it: in the form exactly the open proofs hold; with a stray text among them no
    list passes, whether what is owed is open or not."""
    rng = random.Random(3)
    below = ['- tests/a.py', 'run - of this', '- run: npm test', 'more', '  2. deeper', 'work: words', '## not a heading']
    stray = ['```', '    ```', '<!--', '-->', '  <!-- `', 'a `<!--` b', '  - ~~~', 'words', '  - words', '> ## Closed', '## Open <!-- -->', ' ## Open', '---']
    for _ in range(4000):
        out, closed, want = ['# Owed', ''], False, []
        for _ in range(rng.randint(1, 7)):
            if rng.random() < .15:
                closed = rng.random() < .6
                out += ['## Closed' if closed else '## Later', '']
                continue
            kind = rng.choice(['run', 'proof', 'work'])
            out.append(f'- {kind}: thing')
            said = closed and rng.random() < .5
            want += [len(out)] * (kind == 'proof' and not said)
            out += ['  - closed: the day'] * said
            for part in rng.sample(['why', 'who', 'due', 'commit', 'yes (owner)', 'tests'], rng.randint(0, 4)):
                out.append(f'  - {part}: ' + rng.choice(['v', '', 'run - later', 'see work: b']))
                out += ['    ' + rng.choice(below) for _ in range(rng.randint(0, 2))]
            out += [''] * (rng.random() < .7)
        assert [l.at for l in kit_owed.lines_of('\n'.join(out)) if l.holds()] == want, out
        for _ in range(rng.randint(1, 3)):
            out.insert(rng.randint(2, len(out)), rng.choice(stray))
        assert any(l.holds() and l.kind is None for l in kit_owed.lines_of('\n'.join(out))), out


def test_a_list_under_a_part_belongs_to_the_part():
    """056/FR-002, 056/FR-006: the parts after it are still those of the line."""
    [found] = kit_owed.lines_of(line('work', 'split it', why='@').replace('- why: @', '- why:\n    - it is long\n    - it has two owners'))
    assert found.lacks(several=False) == ['due'] and 'two owners' in found.fields['why'] and found.owed == 'split it'


def test_a_hotfix_line_that_lists_its_tests_holds_no_release(fixture):
    """056/FR-005, 053/FR-009 as 056 has it"""
    lists(fixture, '# Owed\n\n' + line('run', 'the full run of the hotfix') + '  - tests:\n    - tests/test_fee.py\n    - tests/test_split.py\n')
    assert run(fixture)[0] == 0
    code, out = check(fixture)
    assert code == 0 and 'holds' not in out


def test_a_list_whose_name_differs_in_case_is_read(fixture):
    """053/FR-009 as 056 has it: the doctor finds it where the disk knows no case."""
    lists(fixture, '# Owed\n\n' + PROOF, 'docs/Owed.md')
    assert run(fixture)[0] == 0
    code, out = check(fixture)
    assert code == 1 and 'holds the release: docs/Owed.md:3 proof' in out


def test_a_very_long_text_is_read_at_once():
    began = time.monotonic()
    kit_owed.lines_of('- work: a\n  -' + ' ' * 40_000 + 'x\n' + '*' * 100_000 + '\n' + '[x]' * 50_000)
    assert time.monotonic() - began < 3


@pytest.mark.parametrize('empty', ['', '  - closed:\n'])
def test_061_sc004_a_closed_proof_that_does_not_say_what_closed_it_holds_the_release(fixture, empty):
    """053/FR-009, 056/FR-002 and 056/FR-006 as 061 has them; SC-005: a line of another kind holds nothing."""
    others = ''.join(line(kind, f'some {kind}', due=AFTER) for kind in ('run', 'work'))
    lists(fixture, '# Owed\n\n## Closed\n\n' + PROOF.rstrip('\n') + '\n' + empty + '\n' + others)
    assert run(fixture)[0] == 0
    code, out = check(fixture)
    assert code == 1 and [l.strip() for l in out.splitlines() if 'holds the release' in l] == [
        'holds the release: docs/OWED.md:5 proof: the test of the double fee; lacks closed']
    status, after = doctor(fixture)
    assert [re.sub(r'docs/OWED.md:\d+ ', '', s) for s in owed(after)[1:]] == [
        'closed, proof: the test of the double fee; lacks closed', 'closed, run: some run; lacks closed', 'closed, work: some work; lacks closed']
    lists(fixture, '# Owed\n\n## Closed\n\n' + CLOSED + others)
    assert run(fixture)[0] == 0
    code, out = check(fixture)
    assert code == 0 and 'holds' not in out
    assert doctor(fixture)[0] == status and not any('double fee' in l for l in doctor(fixture)[1])
