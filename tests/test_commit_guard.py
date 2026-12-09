"""The plugin's second hook asks the person before a commit records an approval or a changed approved
requirement (spec 033)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / 'plugins' / 'francis-kit'
HOOKS = PLUGIN / 'hooks'
WINDOWS = sys.platform == 'win32'
REASON = ('Only a person approves a spec or a change to an approved requirement. This commit may record, from the '
          'index or the working tree: {items}. Confirm only if a person answered yes to the question for each of '
          'them: for a spec, the question that names it, its number of requirements and that no open question is '
          'left; for a changed requirement, the question that quotes its old and its new text. A go-ahead given '
          'before that question, or a commit by a subagent, is not an approval.')
UNABLE = 'francis-kit could not check this commit ('
FR_001 = 'The system MUST keep the latest count.'
HIGHEST = 'The system MUST keep the highest count.'
SC_001 = 'A count of 40 is shown as 40.'
HEREDOC = 'git commit -am "$(cat <<\'EOF\'\nfix(hooks): don\'t "x"\nEOF\n)"'
RUNS = []                           # (exit status, standard output) of every check, for SC-014
LAST = {'stderr': b''}              # standard error of the latest check


def spec(status, fr=FR_001, sc=SC_001, below='', why='A count is kept.', decisions=('- none',),
         added=('- FR-001', '- SC-001')):
    """A spec whose FR-001 and SC-001 are declared before `## Added` lists them."""
    return (f'# Feature Specification: a count\n\n**Status**: {status}\n**Ticket**: none\n\n## Why\n\n{why}\n\n'
            f'## Requirements\n\n- **FR-001**: {fr}\n{below}\n## Success criteria\n\n- **SC-001**: {sc}\n\n'
            '## Decisions\n\n' + ''.join(f'{d}\n' for d in decisions)
            + '\n## Added\n\n' + ''.join(f'{a}\n' for a in added))


def git(repo, *args, ok=True):
    done = subprocess.run(['git', *args], cwd=repo, capture_output=True, text=True, encoding='utf-8')
    assert done.returncode == 0 or not ok, done.stdout + done.stderr
    return done.stdout


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))


def start(repo):
    repo.mkdir(parents=True)
    git(repo, 'init', '-q', '-b', 'main')
    for key, value in (('user.email', 'p@example.invalid'), ('user.name', 'p'), ('core.autocrlf', 'false'),
                       ('commit.gpgsign', 'false')):
        git(repo, 'config', key, value)


def commit(repo, message='change'):
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', message)


@pytest.fixture(scope='module')
def base(tmp_path_factory):
    """Fixture `R`, made once: `007-x` at Draft and `013-e` Approved, committed on `main`."""
    r = tmp_path_factory.mktemp('base') / 'r'
    start(r)
    write(spec_of(r), spec('Draft'))
    write(spec_of(r, '013-e'), spec('Approved'))
    commit(r)
    return r


def copy(base, where, name='r'):
    """A copy of R at `where/name`, in a directory no repository holds."""
    where.mkdir(parents=True, exist_ok=True)
    shutil.copytree(base, where / name)
    return where / name


def spec_of(r, feature='007-x', root='specs'):
    return r / root / feature / 'spec.md'


def set_status(path, status):
    text = path.read_bytes().decode('utf-8')
    path.write_bytes(re.sub(r'^\*\*Status\*\*: \S+$', f'**Status**: {status}', text, flags=re.M).encode('utf-8'))


def flip(r, feature='007-x'):
    set_status(spec_of(r, feature), 'Approved')


def top(repo):
    return git(repo, 'rev-parse', '--show-toplevel').strip()


def environment(root, ceiling, **extra):
    env = {k: v for k, v in os.environ.items()
           if k not in ('CLAUDE_PLUGIN_ROOT', 'GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE')}
    env['CLAUDE_PLUGIN_ROOT'] = str(root)
    env['FRANCIS_KIT_HOOK_DEBUG'] = '1'      # a crash fails the check instead of passing as silence
    env['GIT_CEILING_DIRECTORIES'] = str(ceiling)
    env.update(extra)
    return env


def guard(cwd, command, root=PLUGIN, tool='Bash', raw=None, at=None, fields=None, **extra):
    """The commit guard of `root`, fed `command` with the input's cwd `cwd` (None: no cwd), run in `at`.

    `at` defaults to a directory outside every fixture; `extra` goes to the environment.
    """
    payload = {'hook_event_name': 'PreToolUse', 'tool_name': tool,
               'tool_input': fields if fields is not None else {'command': command, 'description': 'commit'}}
    if cwd is not None:
        payload['cwd'] = str(cwd)
    ceiling = (Path(cwd) if cwd is not None else Path(at or tempfile.gettempdir())).parent
    done = subprocess.run([sys.executable, str(Path(root) / 'hooks' / 'commit_guard.py')],
                          input=(raw if raw is not None else json.dumps(payload)).encode('utf-8'),
                          capture_output=True, env=environment(root, ceiling, **extra),
                          cwd=at or tempfile.gettempdir())
    out = done.stdout.decode('utf-8')
    RUNS.append((done.returncode, out))
    LAST['stderr'] = done.stderr
    assert done.returncode == 0 and '"allow"' not in out and '"deny"' not in out, (out, done.stderr)
    return out


def asks(out, *groups):
    """`groups`: (repository, items) in the order the reason names them."""
    items = '; '.join(f'{top(repo)}: {named}' for repo, named in groups)
    assert json.loads(out) == {'hookSpecificOutput': {
        'hookEventName': 'PreToolUse', 'permissionDecision': 'ask',
        'permissionDecisionReason': REASON.format(items=items)}}, out


def unable(out):
    decision = json.loads(out)['hookSpecificOutput']
    assert decision['hookEventName'] == 'PreToolUse' and decision['permissionDecision'] == 'ask', decision
    assert decision['permissionDecisionReason'].startswith(UNABLE), decision


def silent(out):
    assert out == '' and LAST['stderr'] == b'', (out, LAST['stderr'])


def nowhere(where):
    """A directory that no repository holds."""
    folder = where / 'nowhere'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def test_sc_001_a_flip_asks_from_cwd_and_from_a_named_directory(base, tmp_path):
    r = copy(base, tmp_path)
    flip(r)
    flipped = (r, '007-x becomes Approved')
    for command in ('git add -A && git commit -m x', 'git commit -am x', 'cd /tmp || exit; git commit -am x',
                    HEREDOC):
        asks(guard(r, command), flipped)
    git(r, 'add', 'specs/007-x/spec.md')
    asks(guard(r, 'git commit -m x'), flipped)
    posix = r.as_posix()
    for command in (f"git -C '{posix}' commit -m x", f"cd '{posix}' && git commit -m x",
                    f'cd "{posix}" && git commit -am x', f"(cd '{posix}' && git commit -am x)"):
        asks(guard(r.parent, command), flipped)
    asks(guard(None, f"git -C '{posix}' commit -am x"), flipped)


def test_sc_002_what_a_named_directory_is(base, tmp_path):
    r = copy(base, tmp_path)
    flip(r)
    if WINDOWS:
        drive, rest = r.as_posix().split(':', 1)
        asks(guard(r.parent, f'cd /{drive.lower()}{rest} && git commit -am x'), (r, '007-x becomes Approved'))
    outside = nowhere(tmp_path)
    for command in ('cd "$R" && git commit -am x', 'cd ~/r && git commit -am x',
                    "git -C 'no-such-dir' commit -am x"):
        silent(guard(outside, command, R=str(r)))
    # Run inside R: with no cwd in the input, the process's own directory is not judged either.
    silent(guard(None, 'git commit -am x', at=r))


def test_sc_003_several_repositories(base, tmp_path):
    r = copy(base, tmp_path)
    r2 = copy(base, tmp_path, 'r2')
    flip(r)
    write(spec_of(r2, '013-e'), spec('Approved', fr=HIGHEST))
    groups = sorted([(r, '007-x becomes Approved'), (r2, '013-e/FR-001 changes')], key=lambda g: top(g[0]))
    asks(guard(r, f"git -C '{r2.as_posix()}' commit -am x && git commit -am y"), *groups)
    asks(guard(r, f"cd '{r.as_posix()}' && git commit -am x"), (r, '007-x becomes Approved'))
    git(r2, 'checkout', '-q', '--', '.')
    asks(guard(r, f"git -C '{r2.as_posix()}' commit -am x"), (r, '007-x becomes Approved'))


def test_sc_004_the_index_the_working_tree_and_the_base(base, tmp_path):
    r = copy(base, tmp_path, 'untracked')
    write(spec_of(r, '008-y'), spec('Approved'))
    asks(guard(r, 'git add . && git commit -m x'), (r, '008-y becomes Approved'))

    r = copy(base, tmp_path, 'built')
    set_status(spec_of(r), 'Built')
    asks(guard(r, 'git commit -am x'), (r, '007-x becomes Built'))

    r = copy(base, tmp_path, 'both')
    flip(r)
    git(r, 'add', '-A')
    set_status(spec_of(r), 'Built')
    asks(guard(r, 'git commit -m x'), (r, '007-x becomes Approved'))

    r = copy(base, tmp_path, 'removed')
    git(r, 'rm', '-q', '--cached', 'specs/007-x/spec.md')
    flip(r)
    asks(guard(r, 'git commit -m x'), (r, '007-x becomes Approved'))

    r = copy(base, tmp_path, 'deleted')
    flip(r)
    git(r, 'add', '-A')
    spec_of(r).unlink()
    asks(guard(r, 'git commit -m x'), (r, '007-x becomes Approved'))

    r = copy(base, tmp_path, 'amend')
    flip(r)
    commit(r)
    asks(guard(r, 'git commit --amend --no-edit'), (r, '007-x becomes Approved'))
    silent(guard(r, 'git commit --allow-empty -m y'))

    fresh = tmp_path / 'fresh'
    start(fresh)
    write(spec_of(fresh, '001-a'), spec('Approved'))
    asks(guard(fresh, 'git add -A && git commit -m x'), (fresh, '001-a becomes Approved'))
    commit(fresh)
    asks(guard(fresh, 'git commit --amend --no-edit'), (fresh, '001-a becomes Approved'))
    draft = tmp_path / 'draft'
    start(draft)
    write(spec_of(draft, '001-a'), spec('Draft'))
    commit(draft)
    silent(guard(draft, 'git commit --amend --no-edit'))


def test_sc_005_a_linked_worktree_is_a_repository_of_its_own(base, tmp_path):
    r = copy(base, tmp_path)
    w = tmp_path / 'w'
    git(r, 'worktree', 'add', '-q', '-b', 'w', str(w))
    flip(w)
    asks(guard(w, 'git commit -am x'), (w, '007-x becomes Approved'))
    silent(guard(r, 'git commit -am x'))


def test_sc_006_directories_and_numbers(base, tmp_path):
    def renamed(name, old, new):
        r = copy(base, tmp_path, name)
        (r / 'specs' / old).rename(r / 'specs' / new)
        return r

    commit_all = 'git add -A && git commit -m x'
    silent(guard(renamed('draft', '007-x', '007-z'), commit_all))
    r = renamed('flipped', '007-x', '007-z')
    flip(r, '007-z')
    asks(guard(r, commit_all), (r, '007-z becomes Approved'))
    r = renamed('approved', '013-e', '013-f')
    asks(guard(r, commit_all), (r, '013-f becomes Approved'))

    r = copy(base, tmp_path, 'beside')
    write(spec_of(r, '007-z'), spec('Draft'))
    silent(guard(r, commit_all))

    r = copy(base, tmp_path, 'twice')
    write(spec_of(r, '013-f'), spec('Approved'))
    commit(r)
    for feature in ('013-e', '013-f'):
        write(spec_of(r, feature), spec('Approved', fr=HIGHEST))
    asks(guard(r, commit_all), (r, '013-e/FR-001 changes, 013-f/FR-001 changes'))


def test_sc_007_a_changed_approved_requirement_asks(base, tmp_path):
    r = copy(base, tmp_path)
    approved = spec_of(r, '013-e')
    cases = [
        (spec('Approved', fr=HIGHEST), '013-e/FR-001 changes'),
        (spec('Approved', sc='A count of 41 is shown as 41.'), '013-e/SC-001 changes'),
        (spec('Approved', below='  The count is a whole number.\n'), '013-e/FR-001 changes'),
        (spec('Built', fr=HIGHEST), '013-e/FR-001 changes'),
        (spec('Approved', fr=HIGHEST,
              decisions=('- none', '- 2026-12-07: 013/FR-001 changed, approved by the owner.')), '013-e/FR-001 changes'),
        (spec('Approved', added=('- FR-001', '- SC-001', '- FR-002')), '013-e/FR-002 changes'),
    ]
    for text, named in cases:
        write(approved, text)
        asks(guard(r, 'git commit -am x'), (r, named))
        git(r, 'checkout', '-q', '--', '.')
    write(approved, spec('Approved', sc='A count of 41 is shown as 41.',
                         below='- **FR-010**: The system MUST log the count.\n'
                               '- **FR-A01**: The system MUST round the count.\n'
                               '- **FR-002**: The system MUST show the count.\n'))
    flip(r)
    asks(guard(r, 'git commit -am x'), (r, '007-x becomes Approved, 013-e/FR-002 changes, 013-e/FR-010 changes, '
                                           '013-e/FR-A01 changes, 013-e/SC-001 changes'))


def test_sc_008_what_changes_nothing_to_confirm(base, tmp_path):
    r = copy(base, tmp_path)
    for path, text in ((spec_of(r, '013-e'), spec('Approved', why='A count is kept, and shown.')),
                       (spec_of(r), spec('Draft', fr=HIGHEST)),
                       (spec_of(r, '013-e'), spec('Closed', fr=HIGHEST))):
        write(path, text)
        silent(guard(r, 'git commit -am x'))
        git(r, 'checkout', '-q', '--', '.')


def conflicted(base, tmp_path, name):
    """R with `side`, which changes FR-001 of 013-e and a.txt, and `main`, which changes a.txt otherwise."""
    r = copy(base, tmp_path, name)
    write(r / 'a.txt', 'one\n')
    commit(r)
    git(r, 'checkout', '-q', '-b', 'side')
    write(spec_of(r, '013-e'), spec('Approved', fr=HIGHEST))
    write(r / 'a.txt', 'side\n')
    commit(r)
    git(r, 'checkout', '-q', 'main')
    write(r / 'a.txt', 'main\n')
    commit(r)
    return r


def resolve(r):
    write(r / 'a.txt', 'both\n')
    git(r, 'add', 'a.txt')


def test_sc_009_a_merge_in_progress(base, tmp_path):
    r = conflicted(base, tmp_path, 'merge')
    git(r, 'merge', 'side', ok=False)
    resolve(r)
    silent(guard(r, 'git commit -m x'))
    write(spec_of(r, '013-e'), spec('Approved', fr='The system MUST keep the lowest count.'))
    asks(guard(r, 'git commit -am x'), (r, '013-e/FR-001 changes'))

    r = conflicted(base, tmp_path, 'pick')
    git(r, 'cherry-pick', 'side', ok=False)
    resolve(r)
    asks(guard(r, 'git commit -m x'), (r, '013-e/FR-001 changes'))


def test_sc_010_the_project_roots(base, tmp_path):
    r = copy(base, tmp_path, 'plain')
    flip(r)
    asks(guard(r, 'git commit -am x'), (r, '007-x becomes Approved'))

    r = copy(base, tmp_path, 'listed')
    write(r / '.claude' / 'kit.yml', 'projects:\n  - name: a\n    root: app\n')
    write(spec_of(r, '010-a', 'app/specs'), spec('Draft'))
    commit(r)
    flip(r)
    silent(guard(r, 'git commit -am x'))
    git(r, 'checkout', '-q', '--', '.')
    set_status(spec_of(r, '010-a', 'app/specs'), 'Approved')
    asks(guard(r, 'git commit -am x'), (r, '010-a becomes Approved'))

    # 033/FR-003: within a feature directory, items follow the path of the project root, `.` before `app`.
    r = copy(base, tmp_path, 'nested')
    write(r / '.claude' / 'kit.yml', 'projects:\n  - name: top\n    root: .\n  - name: a\n    root: app\n')
    write(spec_of(r, '007-x', 'app/specs'), spec('Draft'))
    commit(r)
    flip(r)
    set_status(spec_of(r, '007-x', 'app/specs'), 'Built')
    asks(guard(r, 'git commit -am x'), (r, '007-x becomes Approved, 007-x becomes Built'))

    r = copy(base, tmp_path, 'empty')
    write(r / '.claude' / 'kit.yml', 'projects: []\n')
    commit(r)
    flip(r)
    asks(guard(r, 'git commit -am x'), (r, '007-x becomes Approved'))


def both_change(base, tmp_path, name, feature, main_text, side_text):
    """R where `main` and `side` each change `feature`'s spec, and `git merge side` stops on that conflict."""
    r = copy(base, tmp_path, name)
    git(r, 'checkout', '-q', '-b', 'side')
    write(spec_of(r, feature), side_text)
    commit(r)
    git(r, 'checkout', '-q', 'main')
    write(spec_of(r, feature), main_text)
    commit(r)
    git(r, 'merge', 'side', ok=False)
    assert 'UU specs/' in git(r, 'status', '--porcelain'), git(r, 'status', '--porcelain')
    return r


def test_a_spec_in_conflict_is_judged_from_the_working_tree(base, tmp_path):
    """033/FR-002, 033/FR-005: a conflicted spec has no index candidate, and its working-tree file is still one."""
    r = both_change(base, tmp_path, 'changed', '013-e', spec('Approved', fr='The system MUST keep the first count.'),
                    spec('Approved', fr=HIGHEST))
    write(spec_of(r, '013-e'), spec('Approved', fr='The system MUST keep the lowest count.'))
    asks(guard(r, 'git commit -am x'), (r, '013-e/FR-001 changes'))

    r = both_change(base, tmp_path, 'flipped', '007-x', spec('Draft', why='A count is kept by main.'),
                    spec('Approved', why='A count is kept by side.'))
    write(spec_of(r), spec('Approved', why='A count is kept by both.'))
    asks(guard(r, 'git commit -am x'), (r, '007-x becomes Approved'))


def test_a_root_written_absolute_or_through_dotdot_is_read_from_the_repository(base, tmp_path):
    """Terms, "The project roots": kit_doctor.py accepts both forms, so both name `app`."""
    for name, root in (('absolute', lambda r: (r / 'app').as_posix()), ('dotdot', lambda r: f'../{r.name}/app')):
        r = copy(base, tmp_path, name)
        write(r / '.claude' / 'kit.yml', f"projects:\n  - name: a\n    root: '{root(r)}'\n")
        write(spec_of(r, '010-a', 'app/specs'), spec('Draft'))
        commit(r)
        flip(r)
        silent(guard(r, 'git commit -am x'))
        git(r, 'checkout', '-q', '--', '.')
        set_status(spec_of(r, '010-a', 'app/specs'), 'Approved')
        asks(guard(r, 'git commit -am x'), (r, '010-a becomes Approved'))


def git_version():
    return tuple(int(n) for n in re.findall(r'\d+', git(ROOT, '--version'))[:2])


@pytest.mark.skipif(git_version() < (2, 44), reason='git before 2.44 has no GIT_NO_LAZY_FETCH')
def test_a_partial_clone_fetches_nothing(base, tmp_path):
    """Terms: nothing is written under the git directory, so a blob a blobless clone lacks is not fetched;
    FR-004: the base it cannot read is not taken for no base."""
    source = copy(base, tmp_path, 'source')
    flip(source)
    commit(source)
    git(source, 'config', 'uploadpack.allowFilter', 'true')
    clone = tmp_path / 'clone'
    git(tmp_path, 'clone', '-q', '--filter=blob:none', source.as_uri(), str(clone))
    before = listing(clone / '.git')
    out = guard(clone, 'git commit --amend --no-edit')
    unable(out)
    assert 'the clone lacks it' in out, out
    assert listing(clone / '.git') == before
    silent(guard(clone, 'git commit -m x'))        # HEAD's blobs were checked out, so HEAD is read


def unreadable(path):
    """Deny reading `path`; returns the call that gives it back."""
    if WINDOWS:
        user = os.environ.get('USERNAME', '')
        subprocess.run(['icacls', str(path), '/deny', f'{user}:(RD)'], capture_output=True, check=True)
        return lambda: subprocess.run(['icacls', str(path), '/remove:d', user], capture_output=True, check=True)
    path.chmod(0)
    return lambda: path.chmod(0o644)


def test_a_spec_that_cannot_be_read_is_not_silent(base, tmp_path):
    """FR-004: a working-tree spec that exists but cannot be opened asks that it could not be checked."""
    r = copy(base, tmp_path)
    flip(r)
    give_back = unreadable(spec_of(r))
    try:
        try:
            spec_of(r).read_bytes()
            pytest.skip('this account reads the file anyway (root, or no ACL support)')
        except OSError:
            pass
        out = guard(r, 'git commit -m x')
    finally:
        give_back()
    unable(out)
    assert 'cannot read' in out, out


def hooks_only(where):
    root = where / 'hooks-only'
    shutil.copytree(HOOKS, root / 'hooks')
    return root


def test_sc_011_the_trigger_and_silence(base, tmp_path):
    r = copy(base, tmp_path)
    for command in ('git commit -m x', 'echo "git commit"'):
        silent(guard(r, command))
    flip(r)
    for command in ('git status', 'git add -A', 'echo commit', 'git cherry-pick side'):
        silent(guard(r, command))
    asks(guard(r, 'git log --grep commit'), (r, '007-x becomes Approved'))
    outside = nowhere(tmp_path)
    silent(guard(outside, 'git commit -am x'))
    silent(guard(outside, 'git commit -am x', root=hooks_only(tmp_path)))
    no_git = tmp_path / 'no-git'
    no_git.mkdir()
    (no_git / 'python').write_bytes(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "$@"\n'.encode('utf-8'))
    silent(guard(r, 'git commit -am x', PATH=str(no_git)))
    for command in ('GIT commit -am x', 'Git Commit -am x'):
        asks(guard(r, command), (r, '007-x becomes Approved'))
    silent(guard(r, 'git commit -am x', tool='Edit'))
    silent(guard(r, None, fields={'description': 'commit'}))
    silent(guard(r, None, raw='not json'))


def test_sc_012_a_failure_asks_and_says_so(base, tmp_path):
    r = copy(base, tmp_path)
    flip(r)
    unable(guard(r, 'git commit -am x', root=hooks_only(tmp_path)))
    (r / '.git' / 'index').write_bytes(b'not an index at all, only bytes')
    unable(guard(r, 'git commit -am x'))


def listing(git_dir):
    return sorted((p.relative_to(git_dir).as_posix(), p.stat().st_size) for p in git_dir.rglob('*') if p.is_file())


def test_sc_013_what_a_check_costs_and_leaves(base, tmp_path):
    r = copy(base, tmp_path)
    flip(r)
    root = tmp_path / 'plugin'
    shutil.copytree(PLUGIN, root)
    marker = tmp_path / 'loaded'
    kit_spec = root / 'skills' / 'kit-init' / 'scripts' / 'kit_spec.py'
    kit_spec.write_bytes(kit_spec.read_bytes() + f'\nopen({str(marker)!r}, "w").close()\n'.encode('utf-8'))

    def starts(command):
        trace = tmp_path / 'trace'
        trace.write_bytes(b'')
        out = guard(r, command, root=root, GIT_TRACE2_EVENT=str(trace))
        return out, sum('"event":"start"' in line for line in trace.read_text(encoding='utf-8').splitlines())

    for command in ('ls -la', 'npm test', 'echo commit', 'git status'):
        out, started = starts(command)
        silent(out)
        assert started == 0 and not marker.exists(), (command, started)
    index, before = (r / '.git' / 'index').read_bytes(), listing(r / '.git')
    out, started = starts('git commit -am x')
    asks(out, (r, '007-x becomes Approved'))
    assert started >= 1 and marker.exists(), started
    assert (r / '.git' / 'index').read_bytes() == index and listing(r / '.git') == before


def test_sc_014_no_check_allows_or_denies_and_every_check_exits_0(base, tmp_path):
    RUNS.clear()
    checks = (test_sc_001_a_flip_asks_from_cwd_and_from_a_named_directory, test_sc_002_what_a_named_directory_is,
              test_sc_003_several_repositories, test_sc_004_the_index_the_working_tree_and_the_base,
              test_sc_005_a_linked_worktree_is_a_repository_of_its_own, test_sc_006_directories_and_numbers,
              test_sc_007_a_changed_approved_requirement_asks, test_sc_008_what_changes_nothing_to_confirm,
              test_sc_009_a_merge_in_progress, test_sc_010_the_project_roots, test_sc_011_the_trigger_and_silence,
              test_sc_012_a_failure_asks_and_says_so, test_sc_013_what_a_check_costs_and_leaves)
    for n, check in enumerate(checks):
        check(base, tmp_path / str(n))
    assert len(RUNS) >= 70, len(RUNS)
    assert all(code == 0 and '"allow"' not in out and '"deny"' not in out for code, out in RUNS), RUNS
    source = (HOOKS / 'commit_guard.py').read_text(encoding='utf-8')
    for word in ("'allow'", '"allow"', "'deny'", '"deny"'):
        assert word not in source, word


def known_limits(path):
    return (ROOT / path).read_text(encoding='utf-8').split('\n## Known limits\n')[1].split('\n## ')[0]


NEW = (                             # 033/FR-010 as 034 modified it: the "New" and "Kept" texts
    'What the hooks do not see.',
    'With no Python, or a plugin root that does not lead to `hooks/guard.py`, `hooks/commit_guard.py` and '
    '`hooks/commit_report.py`, nothing is checked or reported and nothing says so.',
    'A spec written through Bash or PowerShell (`sed`, `echo >`, `Set-Content`) is not seen when it is written, nor '
    'one written by NotebookEdit. A second hook raises a permission prompt before a Bash call that holds the words '
    '`git` and `commit`, when the index or the working tree of the repository of the current directory, or of one '
    'the call names after `cd` or `-C`, holds a spec that becomes Approved, Built or Released, or a changed '
    'requirement or success criterion of a spec that already is; that prompt too is a confirmation, not the '
    'approval.',
    "The hook before an Edit or Write sets no timeout, so Claude Code's default of 600 seconds applies to it. The "
    "hook before a Bash call, and the report after it, each set a timeout of 10 seconds. When a hook's timeout runs "
    'out, Claude Code cancels it, discards its output and lets the call continue through the normal permission flow, '
    "so the edit or the commit goes ahead with no prompt, and after a Bash call nothing is reported (Claude Code's "
    'hooks reference, "Common fields" and "Block the action when a hook fails").',
    "On Windows without Git Bash, what happens to the hooks' commands is unverified.",
    'No hook of the plugin can be turned off on its own: disabling the plugin, or setting `disableAllHooks`, turns '
    'them all off.',
)
OLD = (                             # the "Old" texts of 033/FR-010 as 034 modified it
    'What the two hooks do not see.',
    'With no Python, or a plugin root that does not lead to `hooks/guard.py` and `hooks/commit_guard.py`, nothing '
    'is checked and nothing says so.',
    "The hook before an Edit or Write sets no timeout, so Claude Code's default of 600 seconds applies to it. The "
    "hook before a Bash call sets a timeout of 10 seconds. When a hook's timeout runs out, Claude Code cancels it, "
    'discards its output and lets the call continue through the normal permission flow, so the edit or the commit '
    "goes ahead with no prompt (Claude Code's hooks reference, \"Common fields\" and \"Block the action when a hook "
    'fails").',
    'Neither hook can be turned off on its own: disabling the plugin, or setting `disableAllHooks`, turns both off.',
)
BEFORE = (
    'What the hook does not see.',
    'With no Python, or a plugin root that does not lead to `hooks/guard.py`, nothing is checked and nothing says so.',
    'A spec written through Bash or PowerShell (`sed`, `echo >`, `Set-Content`) is not seen, nor one written by '
    'NotebookEdit.',
    "It sets no timeout, and what Claude Code's default timeout does to it is unverified.",
    "On Windows without Git Bash, what happens to the hook's command is unverified.",
    'The hook cannot be turned off on its own: disabling the plugin, or setting `disableAllHooks`, turns it off.',
)
TERMS = ('without the plugin', 'same Bash call', 'through a variable', 'GIT_DIR', 'PowerShell tool', 'git ci',
         'git rebase', 'unstaged', 'second prompt', 'earlier cd', 'manifest cannot be read', 'renamed',
         'two Status lines', 'deleted spec', 'either hook', 'who answers the prompt', 'every Bash call', 'both hooks')


@pytest.mark.private
def test_sc_018_both_readmes_name_what_the_hooks_do_not_see():
    """033/SC-018 as 034 modified it."""
    for path in ('README.md', 'tools/public/README.md'):
        limits = known_limits(path)
        for text in NEW:
            assert text in limits, (path, text)
        for text in OLD + BEFORE:
            assert text not in limits, (path, text)
        for term in TERMS:
            assert term in limits, (path, term)


@pytest.mark.private
def test_sc_019_both_changelogs_name_the_commit_hook():
    private = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    start = private.index('## Unreleased')
    public = (ROOT / 'tools' / 'public' / 'CHANGELOG.md').read_text(encoding='utf-8')
    first = public.index('\n## 0.21.0') + 1                                   # 033's release
    ends = (private.index('\n## 0.20.1', start), public.index('\n## ', first))   # the line moves under its release
    for text, at, end in ((private, start, ends[0]), (public, first, ends[1])):
        section = text[at:end]
        assert [l for l in section.splitlines() if all(w in l for w in (
            'git', 'commit', 'Approved', 'Built', 'Released', 'requirement', 'success criterion',
            'not how the file was written'))], section
