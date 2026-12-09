"""The plugin's report after a Bash call that committed an approval or a changed approved requirement
(spec 034)."""
import json
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_commit_guard import (HIGHEST, HOOKS, PLUGIN, ROOT, WINDOWS, asks, commit, copy, environment, git,
                               hooks_only, set_status, spec, spec_of, start, top, unable, write)
from test_gate_hook import SHELLS, script

SESSION = ('francis-kit: this Bash call committed what is listed at the end: approvals of specs, changed requirements '
           'of approved specs, or commits that were not checked. No prompt before this call named these items, except '
           'an item "first committed as" a Status, which the gate names whatever that prompt\'s answer was. Only a '
           'person approves a spec or a change to an approved requirement, by answering yes to one question: for a '
           'spec, the question that names it, its number of requirements and that no open question is left; for a '
           'changed requirement, the question that quotes its old and its new text. A go-ahead given before that '
           'question, or a commit by a subagent, is not an approval, and a dated line under the spec\'s Decisions that '
           'names an item records an approval only if the person gave that yes. For an item that "becomes" a Status or '
           '"changes", S20 (the spec history) is cleared by that dated line, added after the person\'s yes. An item '
           '"first committed as" a Status is cleared only on a new branch on which the spec\'s Draft is committed '
           'first. An item "more than 50 commits, not checked" was not read. Whether the commit is undone is the '
           'person\'s decision. A push sends these commits to the gate, where S20 names each item not cleared; commits '
           'pushed to the branch that pull requests target are named by no gate. Committed: {items}')
PERSON = ('francis-kit: a Bash call committed what is listed at the end: approvals of specs, changed requirements of '
          'approved specs, or commits that were not checked. No prompt before it named these items, except an item '
          '"first committed as" a Status, which the gate names whatever you answered. If you did not answer yes to the '
          'approval question for each item, it needs your decision before it is merged; commits pushed to the branch '
          'that pull requests target are named by no gate. Committed: {items}')
UNABLE = 'francis-kit could not check what this Bash call committed ('
UNABLE_PERSON = 'francis-kit could not check what a Bash call committed ('
FLIP = "sed -i 's/^\\*\\*Status\\*\\*: Draft$/**Status**: Approved/' specs/007-x/spec.md"
CHANGE_FR = "sed -i 's/latest count/highest count/' {path}"
FIELDS = {'decision', 'permissionDecision', 'updatedToolOutput', 'updatedMCPToolOutput', 'continue'}
OMIT = object()                     # an input field left out
STEPS = []                          # (exit status, standard output, which hook) of every hook step, for SC-010
LAST = {'stderr': b''}


@pytest.fixture(scope='module')
def base(tmp_path_factory):
    """Fixture `R` of 033: `007-x` at Draft and `013-e` Approved, committed on `main`."""
    r = tmp_path_factory.mktemp('base') / 'r'
    start(r)
    write(spec_of(r), spec('Draft'))
    write(spec_of(r, '013-e'), spec('Approved'))
    commit(r)
    return r


def temp(tmp_path):
    """The system's temporary directory of one check (034, Success criteria)."""
    folder = tmp_path / 'tmp'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def records(tmp):
    return tmp / 'francis-kit-records'


def temporary(tmp):
    return {'TMPDIR': str(tmp), 'TEMP': str(tmp), 'TMP': str(tmp)}


def hook(name, payload, root, tmp, ceiling, raw=None, **extra):
    done = subprocess.run([sys.executable, str(Path(root) / 'hooks' / name)],
                          input=(raw if raw is not None else json.dumps(payload)).encode('utf-8'),
                          capture_output=True, env=environment(root, ceiling, **temporary(tmp), **extra),
                          cwd=str(tmp))
    out = done.stdout.decode('utf-8')
    STEPS.append((done.returncode, out, name))
    LAST['stderr'] = done.stderr
    assert done.returncode == 0, (out, done.stderr)
    return out


def guard(cwd, command, tmp, session='s1', call='t1', root=PLUGIN, **extra):
    payload = {'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'cwd': str(cwd), 'session_id': session,
               'tool_use_id': call, 'tool_input': {'command': command, 'description': 'commit'}}
    return hook('commit_guard.py', payload, root, tmp, Path(cwd).parent, **extra)


def report(cwd, command, tmp, session='s1', call='t1', root=PLUGIN, failed=False, event=None, raw=None, **extra):
    """The report of `root`; `event` replaces the input's hook_event_name, OMIT leaves it out."""
    payload = {'hook_event_name': 'PostToolUseFailure' if failed else 'PostToolUse', 'tool_name': 'Bash',
               'tool_input': {'command': command}, 'session_id': session, 'tool_use_id': call, 'cwd': str(cwd)}
    payload['error' if failed else 'tool_response'] = 'exit status 1' if failed else {}
    if event is OMIT:
        del payload['hook_event_name']
    elif event is not None:
        payload['hook_event_name'] = event
    return hook('commit_report.py', payload, root, tmp, Path(cwd).parent, raw=raw, **extra)


def shell(cwd, command, tmp):
    env = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE')}
    env.update(temporary(tmp))
    return subprocess.run([SHELLS[0], '-c', command], cwd=str(cwd), env=env, capture_output=True).returncode


def run(cwd, command, tmp, session='s1', call='t1', report_call=None, guard_root=PLUGIN, report_root=PLUGIN,
        between=None, event=None, **extra):
    """A run of 034's Success criteria: (what the first step printed, what the third step printed).

    034/SC-008: where the third step read the record of the call, none is left after it.
    """
    first = guard(cwd, command, tmp, session, call, guard_root)
    failed = shell(cwd, command, tmp) != 0
    if between:
        between()
    reported = report_call or call
    out = report(cwd, command, tmp, session, reported, report_root, failed, event, **extra)
    if event is None:
        assert not (records(tmp) / f'{session}.{reported}.json').exists()
    return first, out


def head(repo, rev='HEAD'):
    return git(repo, 'rev-parse', rev).strip()


def items_of(groups):
    """`groups`: (repository, base id or None, items) in the order of their paths."""
    return '; '.join(f'{top(repo)}, since {since or "its first commit"}: {named}' for repo, since, named in groups)


def reports(out, *groups, event='PostToolUse'):
    items = items_of(groups)
    shown = json.loads(out)
    assert list(shown) == ['systemMessage', 'hookSpecificOutput'], out
    assert shown == {'systemMessage': PERSON.format(items=items),
                     'hookSpecificOutput': {'hookEventName': event, 'additionalContext': SESSION.format(items=items)}}, out
    context, message = shown['hookSpecificOutput']['additionalContext'], shown['systemMessage']
    assert context.index('Only a person approves') < context.index('Committed: '), context
    assert message.index('needs your decision') < message.index('Committed: '), message


def reports_unable(out):
    shown = json.loads(out)
    assert shown['hookSpecificOutput']['additionalContext'].startswith(UNABLE), out
    assert shown['systemMessage'].startswith(UNABLE_PERSON), out


def silent(out):
    assert out == '' and LAST['stderr'] == b'', (out, LAST['stderr'])


def the_record(tmp, session='s1', call='t1'):
    return records(tmp) / f'{session}.{call}.json'


def files(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()) if folder.exists() else []


def remove(folder):
    for path in folder.rglob('*'):
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
    shutil.rmtree(folder)


def a_change(n):
    return f'echo {n} > a.txt && git add a.txt && git commit -qm {n}'


def test_sc_001_a_spec_written_and_committed_in_one_call_is_reported(base, tmp_path):
    """034/SC-001: FR-002, FR-004, FR-005."""
    cases = ((f'{FLIP} && git commit -am x', False, 'PostToolUse'),
             (f'{FLIP} && git add -A && git commit -m x && git push nowhere', False, 'PostToolUseFailure'),
             (None, True, 'PostToolUse'))
    for n, (command, from_parent, event) in enumerate(cases):
        r = copy(base, tmp_path / str(n))
        if command is None:
            command = f"cd '{r.as_posix()}' && {FLIP} && git commit -am x"
        before = head(r)
        first, out = run(r.parent if from_parent else r, command, temp(tmp_path / str(n)))
        silent(first)
        reports(out, (r, before, '007-x becomes Approved'), event=event)


HEREDOC = "mkdir -p specs/{feature} && cat > specs/{feature}/spec.md <<'EOF'\n{text}EOF\ngit add -A && git commit -m x"


def test_sc_002_what_the_report_names(base, tmp_path):
    """034/SC-002: a spec first committed, changed ids, two repositories, a first commit and `--amend`."""
    r = copy(base, tmp_path / 'new')
    before = head(r)
    _, out = run(r, HEREDOC.format(feature='008-y', text=spec('Approved')), temp(tmp_path / 'new'))
    reports(out, (r, before, '008-y first committed as Approved'))

    r = copy(base, tmp_path / 'fr')
    before = head(r)
    _, out = run(r, CHANGE_FR.format(path='specs/013-e/spec.md') + ' && git commit -am x', temp(tmp_path / 'fr'))
    reports(out, (r, before, '013-e/FR-001 changes'))

    r = copy(base, tmp_path / 'two')
    before = head(r)
    command = f"{FLIP} && git commit -am x && sed -i 's/of 40 is/of 41 is/' specs/013-e/spec.md && git commit -am y"
    _, out = run(r, command, temp(tmp_path / 'two'))
    reports(out, (r, before, '007-x becomes Approved, 013-e/SC-001 changes'))

    r = copy(base, tmp_path / 'both')
    r2 = copy(base, tmp_path / 'both', 'r2')
    befores = {r: head(r), r2: head(r2)}
    r2_spec = f"'{r2.as_posix()}/specs/013-e/spec.md'"
    command = (f'{FLIP} && git commit -am x && {CHANGE_FR.format(path=r2_spec)} '
               f"&& git -C '{r2.as_posix()}' commit -am y")
    first, out = run(r, command, temp(tmp_path / 'both'))
    silent(first)
    groups = sorted([(r, befores[r], '007-x becomes Approved'), (r2, befores[r2], '013-e/FR-001 changes')],
                    key=lambda g: top(g[0]))
    reports(out, *groups)

    fresh = tmp_path / 'fresh' / 'n'
    start(fresh)
    _, out = run(fresh, HEREDOC.format(feature='001-a', text=spec('Approved')), temp(tmp_path / 'fresh'))
    reports(out, (fresh, None, '001-a first committed as Approved'))

    r = copy(base, tmp_path / 'amend')
    parent = head(r)
    write(r / 'a.txt', 'one\n')
    commit(r)
    _, out = run(r, f'{FLIP} && git commit -a --amend --no-edit', temp(tmp_path / 'amend'))
    reports(out, (r, parent, '007-x becomes Approved'))


def two_commits(base, where):
    """R with two commits of `a.txt` made on top of it."""
    r = copy(base, where)
    for n in ('one', 'two'):
        write(r / 'a.txt', f'{n}\n')
        commit(r)
    return r


def test_sc_003_what_is_not_reported(base, tmp_path):
    """034/SC-003: FR-002, FR-004."""
    commands = ('echo b > a.txt && git add a.txt && git commit -am x',
                f'{FLIP} && git commit --dry-run -am x',
                "sed -i 's/A count is kept./A count is kept, and shown./' specs/013-e/spec.md && git commit -am x",
                CHANGE_FR.format(path='specs/007-x/spec.md') + ' && git commit -am x',
                "sed -i -e 's/^\\*\\*Status\\*\\*: Approved$/**Status**: Closed/' -e 's/latest count/highest count/' "
                'specs/013-e/spec.md && git commit -am x')
    for n, command in enumerate(commands):
        r = copy(base, tmp_path / str(n))
        silent(run(r, command, temp(tmp_path / str(n)))[1])

    r = copy(base, tmp_path / 'merge')
    git(r, 'checkout', '-q', '-b', 'side')
    write(spec_of(r, '013-e'), spec('Approved', fr=HIGHEST))
    commit(r)
    git(r, 'checkout', '-q', 'main')
    silent(run(r, 'git merge --no-ff -m "merge commit" side', temp(tmp_path / 'merge'))[1])
    assert git(r, 'rev-list', '--count', '--merges', 'HEAD').strip() == '1'

    r = two_commits(base, tmp_path / 'other')
    git(r, 'checkout', '-q', '-b', 'other', 'HEAD~2')
    set_status(spec_of(r), 'Approved')
    commit(r)
    git(r, 'checkout', '-q', 'main')
    silent(run(r, 'git checkout -q other && git commit --allow-empty -m x', temp(tmp_path / 'other'))[1])

    r = copy(base, tmp_path / 'no-ff')            # the base is on the first-parent line, not only an ancestor
    git(r, 'checkout', '-q', '-b', 'feature')
    git(r, 'commit', '-q', '--allow-empty', '-m', 'work on feature')
    git(r, 'checkout', '-q', 'main')
    set_status(spec_of(r, '007-x'), 'Approved')
    commit(r, 'someone else approves 007-x on main')
    git(r, 'checkout', '-q', 'feature')
    silent(run(r, 'git commit --allow-empty -qm x && git checkout -q main && git merge -q --no-ff -m merge feature',
               temp(tmp_path / 'no-ff'))[1])

    r = two_commits(base, tmp_path / 'reset')
    silent(run(r, 'git reset -q --hard HEAD~2 && git commit --allow-empty -m x', temp(tmp_path / 'reset'))[1])

    r = copy(base, tmp_path / 'call')
    silent(run(r, f'{FLIP} && git commit -am x', temp(tmp_path / 'call'), report_call='t2')[1])


def staged_flip(base, where, name='r'):
    r = copy(base, where, name)
    set_status(spec_of(r), 'Approved')
    git(r, 'add', '-A')
    return r


def test_sc_004_what_the_prompt_asked_is_left_out(base, tmp_path):
    """034/SC-004: a `becomes` item and a changed id the prompt named are left out; a first commit is not."""
    r = staged_flip(base, tmp_path / 'asked')
    first, out = run(r, 'git commit -m x', temp(tmp_path / 'asked'))
    asks(first, (r, '007-x becomes Approved'))
    silent(out)

    r = staged_flip(base, tmp_path / 'fr')
    before = head(r)
    first, out = run(r, CHANGE_FR.format(path='specs/013-e/spec.md') + ' && git commit -am x', temp(tmp_path / 'fr'))
    asks(first, (r, '007-x becomes Approved'))
    reports(out, (r, before, '013-e/FR-001 changes'))

    r = staged_flip(base, tmp_path / 'later')
    before = head(r)
    command = 'git commit -m x && ' + CHANGE_FR.format(path='specs/007-x/spec.md') + ' && git commit -am y'
    first, out = run(r, command, temp(tmp_path / 'later'))
    asks(first, (r, '007-x becomes Approved'))
    reports(out, (r, before, '007-x/FR-001 changes'))

    r = copy(base, tmp_path / 'first')
    write(spec_of(r, '008-y'), spec('Approved'))
    git(r, 'add', '-A')
    before = head(r)
    first, out = run(r, 'git commit -m x', temp(tmp_path / 'first'))
    asks(first, (r, '008-y becomes Approved'))
    reports(out, (r, before, '008-y first committed as Approved'))

    r = staged_flip(base, tmp_path / 'unchecked')
    tmp = temp(tmp_path / 'unchecked')
    held = []
    first, out = run(r, 'git commit -m x', tmp, guard_root=hooks_only(tmp_path / 'unchecked'),
                     between=lambda: held.append(json.loads(the_record(tmp).read_text(encoding='utf-8'))))
    unable(first)
    assert held[0]['repositories'] == [{'path': top(r), 'head': held[0]['repositories'][0]['head'], 'asked': [],
                                        'unchecked': True}], held
    silent(out)


def test_sc_005_the_cap_of_50_commits(base, tmp_path):
    """034/SC-005: over the cap nothing is judged; 50 commits are judged within the hooks' 10 seconds."""
    r = copy(base, tmp_path / 'over')
    before = head(r)
    loop = 'for i in $(seq 1 51); do ' + a_change('$i') + ' || exit 1; done'
    _, out = run(r, loop, temp(tmp_path / 'over'))
    reports(out, (r, before, 'more than 50 commits, not checked'))

    r = copy(base, tmp_path / 'cap')
    before = head(r)
    tmp = temp(tmp_path / 'cap')
    command = ('for i in $(seq 1 49); do ' + a_change('$i') + ' || exit 1; done && echo 50 > a.txt && '
               f'{FLIP} && git add -A && git commit -qm 50')
    guard(r, command, tmp)
    assert shell(r, command, tmp) == 0
    assert git(r, 'rev-list', '--count', f'{before}..HEAD').strip() == '50'
    started = time.monotonic()
    out = report(r, command, tmp)
    elapsed = time.monotonic() - started
    reports(out, (r, before, '007-x becomes Approved'))
    print(f'034/SC-005: the report on 50 commits took {elapsed:.2f} s')
    assert elapsed < 10, elapsed


def test_sc_006_a_long_list_is_cut_at_10000_characters(base, tmp_path):
    """034/SC-006: `<items>` keeps the first items that fit and says how many are left out."""
    r = copy(base, tmp_path)
    before = head(r)
    command = ("mkdir -p $(seq -f 'specs/%g-s' 100 499) && for n in $(seq 100 499); do "
               "printf '**Status**: Approved\\n' > specs/$n-s/spec.md; done && git add -A && git commit -qm x")
    _, out = run(r, command, temp(tmp_path))
    shown = json.loads(out)
    context, message = shown['hookSpecificOutput']['additionalContext'], shown['systemMessage']
    assert len(context) <= 10000, len(context)
    items = context.split('Committed: ', 1)[1]
    assert message.split('Committed: ', 1)[1] == items
    assert context.index('Only a person approves') < context.index('Committed: ')
    assert message.index('needs your decision') < message.index('Committed: ')
    prefix = f'{top(r)}, since {before}: '
    assert items.startswith(prefix), items
    listed, _, more = items[len(prefix):].rpartition(', and ')
    assert more.endswith(' more') and context.endswith(f', and {more}'), more
    names = listed.split(', ')
    assert names[0] == '100-s first committed as Approved' and len(names) + int(more.split()[0]) == 400, names[-1]
    assert context == SESSION.format(items=items) and message == PERSON.format(items=items)


def test_sc_007_failures(base, tmp_path):
    """034/SC-007: FR-006, and what is silent."""
    command = f'{FLIP} && git commit -am x'
    r = copy(base, tmp_path / 'root')
    reports_unable(run(r, command, temp(tmp_path / 'root'), report_root=hooks_only(tmp_path / 'root'))[1])

    def rewrite(tmp, text):
        return lambda: the_record(tmp).write_bytes(text.encode('utf-8'))

    r = copy(base, tmp_path / 'head')
    tmp = temp(tmp_path / 'head')
    entry = {'path': top(r), 'head': '1234567890abcdef1234567890abcdef12345678', 'asked': [], 'unchecked': False}
    out = run(r, command, tmp, between=rewrite(tmp, json.dumps({'repositories': [entry]})))[1]
    reports_unable(out)

    for n, text in enumerate(('not json', '{"other": []}')):
        r = copy(base, tmp_path / f'invalid{n}')
        tmp = temp(tmp_path / f'invalid{n}')
        trace = tmp_path / f'trace{n}'
        out = run(r, command, tmp, between=rewrite(tmp, text), GIT_TRACE2_EVENT=str(trace))[1]
        reports_unable(out)
        assert not trace.exists() or '"event":"start"' not in trace.read_text(encoding='utf-8')

    r = copy(base, tmp_path / 'gone')
    r2 = copy(base, tmp_path / 'gone', 'r2')
    tmp = temp(tmp_path / 'gone')
    entry = {'path': top(r2), 'head': head(r2), 'asked': [], 'unchecked': False}

    def gone():
        rewrite(tmp, json.dumps({'repositories': [entry]}))()
        remove(r2)

    silent(run(r, command, tmp, between=gone)[1])

    for n, event in enumerate((OMIT, 'Stop')):
        r = copy(base, tmp_path / f'event{n}')
        tmp = temp(tmp_path / f'event{n}')
        silent(run(r, command, tmp, event=event)[1])
        assert the_record(tmp).exists()


def test_sc_008_the_record(base, tmp_path):
    """034/SC-008: FR-002, FR-003, FR-007; `run` checks after each run that no record of the call is left."""
    r = copy(base, tmp_path / 'read')
    tmp = temp(tmp_path / 'read')
    run(r, f'{FLIP} && git commit -am x', tmp)
    assert files(records(tmp)) == []

    r = copy(base, tmp_path / 'path')
    tmp = temp(tmp_path / 'path')
    silent(run(r, f'{FLIP} && git commit -am x', tmp, call='../x')[1])
    assert files(tmp) == []
    silent(run(r, 'git commit -am x', tmp, call='x/../../evil')[1])   # a name that would resolve outside
    assert files(tmp) == [] and not (tmp.parent / 'evil.json').exists()

    r = copy(base, tmp_path / 'twice')
    tmp = temp(tmp_path / 'twice')
    guard(r, 'git commit -am x', tmp)
    write(r / 'a.txt', 'one\n')
    commit(r)
    guard(r, 'git commit -am x', tmp)
    assert files(records(tmp)) == ['s1.t1.json']
    assert json.loads(the_record(tmp).read_text(encoding='utf-8'))['repositories'][0]['head'] == head(r)

    r = copy(base, tmp_path / 'old')
    tmp = temp(tmp_path / 'old')
    records(tmp).mkdir()
    now = time.time()
    for name, hours in (('a1.b1.json', 25), ('a2.b2.json', 23), ('notes.txt', 25)):
        (records(tmp) / name).write_bytes(b'{}')
        os.utime(records(tmp) / name, (now - hours * 3600, now - hours * 3600))
    guard(r, 'git commit -am x', tmp)
    assert files(records(tmp)) == ['a2.b2.json', 'notes.txt', 's1.t1.json']

    broken = tmp_path / 'broken' / 'r'
    start(broken)
    (broken / '.git' / 'refs' / 'heads' / 'main').write_bytes(b'1234567890abcdef1234567890abcdef12345678\n')
    tmp = temp(tmp_path / 'broken')
    guard(broken, 'git commit -am x', tmp)
    assert files(records(tmp)) == []
    fresh = tmp_path / 'fresh' / 'n'
    start(fresh)
    tmp = temp(tmp_path / 'fresh')
    guard(fresh, 'git commit -am x', tmp)
    assert json.loads(the_record(tmp).read_text(encoding='utf-8')) == {
        'repositories': [{'path': top(fresh), 'head': None, 'asked': [], 'unchecked': False}]}

    if not WINDOWS:
        assert stat.S_IMODE(records(tmp).stat().st_mode) == 0o700

    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    links = []
    tmp = temp(tmp_path / 'link')
    try:
        os.symlink(elsewhere, records(tmp), target_is_directory=True)
        links.append(tmp)
    except OSError:
        pass                        # no symlink privilege: only the junction is checked
    if WINDOWS:
        tmp = temp(tmp_path / 'junction')
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(records(tmp)), str(elsewhere)], capture_output=True,
                       check=True)
        links.append(tmp)
    for n, tmp in enumerate(links):
        r = copy(base, tmp_path / f'linked{n}')
        silent(run(r, f'{FLIP} && git commit -am x', tmp)[1])
        assert files(elsewhere) == []

    r = staged_flip(base, tmp_path / 'file')
    tmp = temp(tmp_path / 'file')
    records(tmp).write_bytes(b'')
    first, out = run(r, 'git commit -m x', tmp)
    asks(first, (r, '007-x becomes Approved'))
    silent(out)


def test_sc_009_what_a_report_costs(base, tmp_path):
    """034/SC-009: as 033/SC-013 counts it, through GIT_TRACE2_EVENT and a kit_spec that leaves a marker."""
    root = tmp_path / 'plugin'
    shutil.copytree(PLUGIN, root, ignore=shutil.ignore_patterns('__pycache__'))
    marker = tmp_path / 'loaded'
    kit_spec = root / 'skills' / 'kit-init' / 'scripts' / 'kit_spec.py'
    kit_spec.write_bytes(kit_spec.read_bytes() + f'\nopen({str(marker)!r}, "w").close()\n'.encode('utf-8'))
    r = copy(base, tmp_path)
    tmp = temp(tmp_path)
    trace = tmp_path / 'trace'

    def starts():
        return sum('"event":"start"' in line for line in trace.read_text(encoding='utf-8').splitlines()) \
            if trace.exists() else 0

    def clear():
        trace.write_bytes(b'')
        if marker.exists():
            marker.unlink()

    for n, command in enumerate(('ls -la', 'echo commit', 'git status')):
        out = run(r, command, tmp, call=f'c{n}', guard_root=root, report_root=root, between=clear,
                  GIT_TRACE2_EVENT=str(trace))[1]
        silent(out)
        assert files(records(tmp)) == [] and starts() == 0 and not marker.exists(), command
    clear()
    silent(report(r, 'git commit -am x', tmp, call='unseen', root=root, GIT_TRACE2_EVENT=str(trace)))
    assert starts() == 0 and not marker.exists()
    before = head(r)
    out = run(r, f'{FLIP} && git commit -am x', tmp, guard_root=root, report_root=root, between=clear,
              GIT_TRACE2_EVENT=str(trace))[1]
    reports(out, (r, before, '007-x becomes Approved'))
    assert starts() >= 1


def fields_of(value):
    if isinstance(value, dict):
        return set(value) | set().union(*(fields_of(v) for v in value.values()))
    return set()


def test_sc_010_no_report_decides_and_every_check_exits_0(base, tmp_path):
    """034/SC-010."""
    STEPS.clear()
    checks = (test_sc_001_a_spec_written_and_committed_in_one_call_is_reported, test_sc_002_what_the_report_names,
              test_sc_003_what_is_not_reported, test_sc_004_what_the_prompt_asked_is_left_out,
              test_sc_005_the_cap_of_50_commits, test_sc_006_a_long_list_is_cut_at_10000_characters,
              test_sc_007_failures, test_sc_008_the_record, test_sc_009_what_a_report_costs)
    for n, check in enumerate(checks):
        check(base, tmp_path / str(n))
    reported = [out for code, out, name in STEPS if name == 'commit_report.py']
    assert len(reported) >= 40, len(reported)
    assert all(code == 0 for code, _, _ in STEPS), STEPS
    for out in filter(None, reported):
        assert not fields_of(json.loads(out)) & FIELDS, out


COMMAND = ('for p in python3 python; do if command -v "$p" >/dev/null 2>&1 && "$p" -c "" </dev/null >/dev/null 2>&1; '
           'then "$p" "${CLAUDE_PLUGIN_ROOT}/hooks/commit_report.py"; exit 0; fi; done; exit 0')
DESCRIPTION = ('Asks the person before an Edit or Write makes a spec Approved (spec 025), and before a git commit run '
               'through Bash records an approval or a changed approved requirement (spec 033); after a Bash call that '
               'committed one, tells the session and the person (spec 034). Never allows, never blocks.')


def through_sh(r, path, root, tmp):
    env = {k: v for k, v in os.environ.items() if k not in ('MSYSTEM', 'GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE')}
    env.update(PATH=path, CLAUDE_PLUGIN_ROOT=Path(root).as_posix(), **temporary(tmp))
    payload = json.dumps({'hook_event_name': 'PostToolUse', 'tool_name': 'Bash', 'cwd': str(r), 'session_id': 's1',
                          'tool_use_id': 't1', 'tool_input': {'command': 'git commit -am x'}, 'tool_response': {}})
    done = subprocess.run([SHELLS[0], '-c', COMMAND], input=payload.encode('utf-8'), capture_output=True, env=env,
                          cwd=r)
    STEPS.append((done.returncode, done.stdout.decode('utf-8'), 'commit_report.py'))
    assert done.returncode == 0, done
    return done.stdout.decode('utf-8')


def test_sc_011_the_hooks_as_claude_code_runs_them(base, tmp_path):
    """034/SC-011: FR-001; 033/FR-001 as 034 modified it."""
    declared = json.loads((HOOKS / 'hooks.json').read_text(encoding='utf-8'))
    assert declared['description'] == DESCRIPTION
    assert list(declared['hooks']) == ['PreToolUse', 'PostToolUse', 'PostToolUseFailure']
    assert [e['matcher'] for e in declared['hooks']['PreToolUse']] == ['Edit|Write', 'Bash']
    for event in ('PostToolUse', 'PostToolUseFailure'):
        assert declared['hooks'][event] == [
            {'matcher': 'Bash', 'hooks': [{'type': 'command', 'command': COMMAND, 'timeout': 10}]}], event

    r = copy(base, tmp_path)
    tmp = temp(tmp_path)
    before = head(r)
    guard(r, 'git commit -am x', tmp)
    assert shell(r, f'{FLIP} && git commit -am x', tmp) == 0
    python = Path(sys.executable).as_posix()
    real = tmp_path / 'real'
    real.mkdir()
    for name in ('python3', 'python'):
        script(real, name, f'exec "{python}" "$@"')
    with_git = os.pathsep.join([str(real), str(Path(shutil.which('git')).parent)])
    none = tmp_path / 'none'
    none.mkdir()
    assert through_sh(r, str(none), PLUGIN, tmp) == ''
    nowhere = tmp_path / 'no-hooks'
    nowhere.mkdir()
    assert through_sh(r, with_git, nowhere, tmp) == ''
    reports(through_sh(r, with_git, PLUGIN, tmp), (r, before, '007-x becomes Approved'))


@pytest.mark.skipif(shutil.which('claude') is None, reason='claude is not installed here')
def test_sc_011_claude_validates_the_marketplace_and_the_plugin():
    """034/SC-011."""
    for target in ('.', 'plugins/francis-kit'):
        done = subprocess.run(['claude', 'plugin', 'validate', target], cwd=ROOT, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', shell=WINDOWS)
        assert done.returncode == 0 and 'error' not in done.stdout.lower().replace('0 error', ''), done.stdout + done.stderr


@pytest.mark.private
def test_sc_011_the_public_copy_holds_the_report(tmp_path):
    """034/SC-011."""
    out = tmp_path / 'pub'
    done = subprocess.run([sys.executable, str(ROOT / 'tools' / 'export_public.py'), str(out)], capture_output=True,
                          text=True, encoding='utf-8')
    assert done.returncode == 0, done.stdout + done.stderr
    assert (out / 'plugins/francis-kit/hooks/commit_report.py').is_file()


def known_limits(path):
    return (ROOT / path).read_text(encoding='utf-8').split('\n## Known limits\n')[1].split('\n## ')[0]


TERMS = ('cannot undo', 'no record', 'through a variable', 'PowerShell tool', 'in the background', 'cancelled',
         'parallel', 'same line of history', '--amend', 'fast-forward', 'first parent', 'more than 50 commits',
         'pull requests target', 'left out', 'could not check', 'another user', 'subagent', 'after every Bash call',
         'as for the hook before', '10,000 characters')
ROW = ('| Hook | `commit_report.py` | After a Bash call whose commits record an approval or a changed approved '
       'requirement with no prompt: a message to the session and to the person; the commit stays, never a refusal |')
LIMIT_BEFORE = ('A timeout, the permission modes, Windows without Git Bash, no Python and `disableAllHooks` apply to both '
                'hooks as said above.')
LIMIT_AFTER = ('A timeout, the permission modes, Windows without Git Bash, no Python and `disableAllHooks` apply to both '
               'hooks before a call, and to the report after it, as said above.')
SECURITY = (
    ('the plugin\'s hooks run before Claude Code\'s Edit, Write and Bash calls, and a project\'s gate checks out this '
     'repository and runs its scripts.',
     'the plugin\'s hooks run before Claude Code\'s Edit, Write and Bash calls and after its Bash calls, and a project\'s '
     'gate checks out this repository and runs its scripts. Before a Bash call that holds the words `git` and `commit`, '
     'the plugin writes one small file in the directory `francis-kit-records` of the system\'s temporary directory: the '
     'commit that `HEAD` named in each repository it judges, and what it asked about. On POSIX it creates that '
     'directory readable by its owner only (`0700`), and writes nothing where it belongs to another user; on Windows '
     'the directory takes the permissions of the user\'s temporary directory and its owner is not checked. On both, it '
     'writes nothing where the directory is a link. The hook after the call reads and deletes the file, and each new '
     'file deletes the kit\'s files there older than 24 hours.'),
    ('The hooks ask and never block,',
     'The hooks before a call ask and never block, the report after a Bash call neither asks nor blocks,'),
)
INSTALL = ('The plugin\'s two hooks run through `sh` and need `python3` or `python` on the `PATH`:',
           'The plugin\'s hooks run through `sh` and need `python3` or `python` on the `PATH`:')
NEW = (
    'What the hooks do not see.',
    'With no Python, or a plugin root that does not lead to `hooks/guard.py`, `hooks/commit_guard.py` and '
    '`hooks/commit_report.py`, nothing is checked or reported and nothing says so.',
    "The hook before an Edit or Write sets no timeout, so Claude Code's default of 600 seconds applies to it. The hook "
    'before a Bash call, and the report after it, each set a timeout of 10 seconds. When a hook\'s timeout runs out, '
    'Claude Code cancels it, discards its output and lets the call continue through the normal permission flow, so the '
    'edit or the commit goes ahead with no prompt, and after a Bash call nothing is reported (Claude Code\'s hooks '
    'reference, "Common fields" and "Block the action when a hook fails").',
    'No hook of the plugin can be turned off on its own: disabling the plugin, or setting `disableAllHooks`, turns them '
    'all off.',
)
OLD = (
    'What the two hooks do not see.',
    'With no Python, or a plugin root that does not lead to `hooks/guard.py` and `hooks/commit_guard.py`, nothing is '
    'checked and nothing says so.',
    'The hook before a Bash call sets a timeout of 10 seconds.',
    'Neither hook can be turned off on its own: disabling the plugin, or setting `disableAllHooks`, turns both off.',
)


def nested(limits, heading):
    """The lines of the list under `heading`."""
    lines = limits[limits.index(heading):].split('\n')[1:]
    return '\n'.join(lines[:next((i for i, line in enumerate(lines) if not line.startswith('  ')), len(lines))])


@pytest.mark.private
def test_sc_013_the_readmes_and_security_name_the_report():
    """034/SC-013: FR-010, FR-011, and 033/FR-010 as 034 modified it."""
    for path in ('README.md', 'tools/public/README.md'):
        limits = known_limits(path)
        heading = '- **What the report after a Bash call does not see.**'
        assert limits.index('- **What the hook before a commit does not see.**') < limits.index(heading), path
        own = nested(limits, heading)
        for term in TERMS:
            assert term in own, (path, term)
        whole = (ROOT / path).read_text(encoding='utf-8')
        lines = whole.splitlines()
        row = next(i for i, line in enumerate(lines) if line.startswith('| Hook | `commit_guard.py` |'))
        assert lines[row + 1] == ROW, path
        assert LIMIT_AFTER in limits and LIMIT_BEFORE not in whole, path
        for text in NEW:
            assert text in limits, (path, text)
        for text in OLD:
            assert text not in whole, (path, text)
    public = (ROOT / 'tools' / 'public' / 'README.md').read_text(encoding='utf-8')
    assert INSTALL[1] in public and INSTALL[0] not in public
    security = (ROOT / 'tools' / 'public' / 'SECURITY.md').read_text(encoding='utf-8')
    for old, new in SECURITY:
        assert new in security and old not in security, new


@pytest.mark.private
def test_sc_014_the_changelog_names_the_report():
    """034/SC-014: FR-012; the release puts the public line in a section of its own."""
    private = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    unreleased = private[private.index('## Unreleased'):private.index('\n## 0.21.0')]
    assert [line for line in unreleased.splitlines() if all(w in line for w in (
        'git', 'commit', 'Approved', 'Built', 'Released', 'requirement', 'success criterion', 'session', 'person',
        'cannot'))], unreleased
    public = (ROOT / 'tools' / 'public' / 'CHANGELOG.md').read_text(encoding='utf-8')
    release = public[public.index('\n## 0.22.0'):public.index('\n## 0.21.0')]
    assert 'A report after the commit' in release and 'Known limits' in release, release
