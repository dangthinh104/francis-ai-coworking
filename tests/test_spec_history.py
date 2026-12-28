"""Spec 030: S20, the spec history (FR-001 to FR-012)."""
import io
import os
import platform
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

from test_kit_gate import REPO, commit, git, make_p, write
from test_standard import DOCTOR, SCRIPTS, run

DATED = '- Approved by the owner on 2999-01-01.'
NOWHERE = 'https://example.invalid/p.git'     # never fetched
FR_001 = 'The system MUST keep the latest count.'
HIGHEST = 'The system MUST keep the highest count.'
SC_001 = 'A count of 40 is shown as 40.'
COUNT = re.compile(r', (\d+) notes?$')


def spec(status='Draft', fr=FR_001, sc=SC_001, below='', why='A count is kept.', decisions=(), added=None):
    """A spec of the kit's shape. `status` None writes no Status line."""
    head = f'**Status**: {status}\n' if status else ''
    added = ['- FR-001', '- SC-001'] if added is None else added
    return (f'# Feature Specification: a count\n\n{head}**Ticket**: none\n**Capability**: counts\n\n'
            f'## Why\n\n{why}\n\n## Requirements\n\n- **FR-001**: {fr}\n{below}\n'
            f'## Success criteria\n\n- **SC-001**: {sc}\n\n## Decisions\n\n'
            + ''.join(f'{d}\n' for d in decisions) + '\n## Added\n\n' + ''.join(f'{a}\n' for a in added))


@pytest.fixture(scope='module')
def base(tmp_path_factory):
    """The commit `B` of fixture `F`, made once: a project that passes, on `main`, with no spec."""
    repo = make_p(tmp_path_factory.mktemp('base') / 'p')
    git(repo, 'branch', '-M', 'main')
    return repo


@pytest.fixture
def f(base, tmp_path):
    """Fixture `F`: a remote `origin`, `refs/remotes/origin/main` at `B`, and `HEAD` on a branch `work` from it."""
    repo = tmp_path / 'f'
    shutil.copytree(base, repo)
    git(repo, 'remote', 'add', 'origin', NOWHERE)
    git(repo, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    git(repo, 'checkout', '-q', '-b', 'work')
    return repo


def put(repo, files):
    """One commit: each path gets its text, or is deleted where the text is None. Returns the short commit."""
    for path, text in files.items():
        if text is None:
            (repo / path).unlink()
        else:
            write(repo / path, text)
    return commit(repo)[:7]


def doctor(repo, env=None):
    return subprocess.run([sys.executable, str(DOCTOR), '--repo', str(repo)], capture_output=True, text=True,
                          encoding='utf-8', env=env)


def s20(result):
    """The S20 lines of a run of one project: there is always one."""
    found = [l.strip() for l in result.stdout.splitlines() if l.split()[1:2] == ['S20']]
    assert found, result.stdout + result.stderr
    return found


def named(result):
    return [l for l in s20(result) if l.startswith('GAP')]


def passes(result):
    assert s20(result) == ['PASS S20 (the spec history)'], result.stdout


A = 'specs/010-a/spec.md'
B_ = 'specs/011-b/spec.md'
E = 'specs/013-e/spec.md'
F_ = 'specs/014-f/spec.md'


# FR-001, FR-002 and FR-005: what is judged, and first committed past Draft

def test_sc001_a_spec_first_committed_approved_is_named(f):
    """030/FR-001, 030/FR-002, 030/FR-005, 030/SC-001."""
    c = put(f, {A: spec('Approved', decisions=[DATED]), 'app.txt': 'code\n'})
    r = doctor(f)
    assert named(r) == [f'GAP  S20 first committed past Draft: 010-a ({c}, Approved)'], r.stdout
    assert r.returncode == 1


def test_sc002_a_draft_then_an_approval_with_a_dated_line_is_not_named(f):
    """030/FR-002, 030/FR-012, 030/SC-002."""
    put(f, {B_: spec()})
    put(f, {B_: spec('Approved', decisions=[DATED])})
    r = doctor(f)
    passes(r)
    assert r.returncode == 0, r.stdout


def test_sc002_an_approval_with_no_line_under_decisions_is_named(f):
    """030/FR-012, 030/SC-002."""
    put(f, {B_: spec()})
    c = put(f, {B_: spec('Approved')})
    assert named(doctor(f)) == [f'GAP  S20 approved with no dated line under Decisions: 011-b ({c})']


@pytest.mark.parametrize('old, new', [('specs/012-c/spec.md', 'specs/012-d/spec.md'),
                                      ('.specify/specs/012-c/spec.md', 'specs/012-c/spec.md')])
def test_sc003_a_renamed_or_moved_feature_stays_one(f, old, new):
    """030/FR-002, 030/SC-003: a feature is its number."""
    put(f, {old: spec()})
    put(f, {old: None, new: spec('Approved', decisions=[DATED])})
    passes(doctor(f))


def test_sc003_a_rename_that_approves_with_no_dated_line_is_named(f):
    """030/FR-012, 030/SC-003: the parent version of a renamed file is the one at the old path."""
    put(f, {'specs/012-c/spec.md': spec()})
    c = put(f, {'specs/012-c/spec.md': None, 'specs/012-d/spec.md': spec('Approved')})
    assert named(doctor(f)) == [f'GAP  S20 approved with no dated line under Decisions: 012-d ({c})']


def test_sc003_a_rename_that_changes_an_approved_requirement_is_named(f):
    """030/FR-003, 030/SC-003."""
    put(f, {'specs/012-c/spec.md': spec()})
    put(f, {'specs/012-c/spec.md': spec('Approved', decisions=[DATED])})
    c = put(f, {'specs/012-c/spec.md': None, 'specs/012-d/spec.md': spec('Approved', fr=HIGHEST, decisions=[DATED])})
    assert named(doctor(f)) == [f'GAP  S20 approved requirement changed with no dated line under Decisions: '
                                f'012/FR-001 ({c})']


def test_sc004_every_parent_of_a_merge_is_read(f):
    """030/FR-002, 030/SC-004."""
    git(f, 'checkout', '-q', '-b', 'side', 'main')
    put(f, {B_: spec()})
    put(f, {B_: spec('Approved', decisions=[DATED])})
    git(f, 'checkout', '-q', 'work')
    put(f, {'app.txt': 'code\n'})
    git(f, 'merge', '-q', '--no-ff', '-m', 'merge side', 'side')
    assert '+**Status**: Approved' in git(f, 'diff', 'HEAD^1', 'HEAD', '--', B_)
    passes(doctor(f))


@pytest.mark.parametrize('status', [None, 'Closed', 'Superseded', 'Dropped'])
def test_sc005_a_first_version_with_no_status_or_an_ended_one_is_not_named(f, status):
    """030/FR-002, 030/SC-005."""
    put(f, {A: spec(status)})
    assert named(doctor(f)) == []


def test_sc005_released_to_closed_with_a_changed_requirement_is_not_named(f):
    """030/FR-003, 030/SC-005."""
    git(f, 'checkout', '-q', 'main')
    put(f, {E: spec('Released', decisions=[DATED]), 'specs/013-e/plan.md': '# plan\n',
            'specs/013-e/tasks.md': '- [x] T001 done\n'})
    git(f, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    git(f, 'checkout', '-q', '-B', 'work')
    put(f, {E: spec('Closed', fr='The system MUST keep the highest count.', decisions=[DATED])})
    assert named(doctor(f)) == []


def test_sc006_a_merged_commit_is_never_judged_and_s20_takes_no_deviation(f):
    """030/FR-001, 030/FR-005, 030/SC-006."""
    git(f, 'checkout', '-q', 'main')
    put(f, {A: spec('Approved'), 'app.txt': 'code\n'})
    git(f, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    git(f, 'checkout', '-q', '-B', 'work')
    r = doctor(f)
    assert named(r) == [], r.stdout
    manifest = f / '.claude' / 'kit.yml'
    data = yaml.safe_load(manifest.read_text(encoding='utf-8'))
    data['projects'][0]['deviations'] = [{'rule': 'S20', 'reason': 'r', 'fix': 'f'}]
    manifest.write_text(yaml.safe_dump(data), encoding='utf-8')
    r = doctor(f)
    s01 = [l.strip() for l in r.stdout.splitlines() if l.split()[1:2] == ['S01']]
    assert s01 and s01[0].startswith('GAP') and 'deviation' in s01[0] and 'needs' in s01[0], r.stdout
    assert 'S20' not in s01[0].split('one of', 1)[1], s01
    assert not [l for l in s20(r) if l.startswith('DEBT')], r.stdout


# FR-003, FR-004 and FR-012: an approved requirement changed, and each approval

def approved_013(repo):
    put(repo, {E: spec()})
    put(repo, {E: spec('Approved', decisions=[DATED])})


@pytest.mark.parametrize('change, id_', [({'fr': 'The system MUST keep the highest count.'}, 'FR-001'),
                                         ({'sc': 'A count of 40 is shown as 41.'}, 'SC-001')])
def test_sc007_an_approved_requirement_changed_with_no_line_is_named(f, change, id_):
    """030/FR-003, 030/SC-007."""
    approved_013(f)
    c = put(f, {E: spec('Approved', decisions=[DATED], **change)})
    assert named(doctor(f)) == [f'GAP  S20 approved requirement changed with no dated line under Decisions: '
                                f'013/{id_} ({c})']



def test_sc008_an_added_line_with_no_date_does_not_clear(f):
    """030/FR-003, 030/SC-008."""
    approved_013(f)
    c = put(f, {E: spec('Approved', fr=HIGHEST, decisions=[DATED, '- FR-001 now keeps the highest count.'])})
    assert named(doctor(f)) == [f'GAP  S20 approved requirement changed with no dated line under Decisions: '
                                f'013/FR-001 ({c})']


def test_sc008_a_later_dated_line_that_names_no_id_does_not_clear(f):
    """030/FR-003, 030/SC-008."""
    approved_013(f)
    c = put(f, {E: spec('Approved', fr=HIGHEST, decisions=[DATED])})
    put(f, {E: spec('Approved', fr=HIGHEST, decisions=[DATED, '- 2999-01-02: the owner agreed.'])})
    assert named(doctor(f)) == [f'GAP  S20 approved requirement changed with no dated line under Decisions: '
                                f'013/FR-001 ({c})']


@pytest.mark.parametrize('line', ['- 1999-01-01: FR-001 keeps the highest count (owner).',
                                  '- 2999-01-02: `013/FR-001` keeps the highest count (owner).',
                                  '- 3999-12-31: FR-001 keeps the highest count (owner).'])
def test_sc008_a_later_dated_line_that_names_the_id_clears_whatever_its_date(f, line):
    """030/FR-003, 030/SC-008: the date is not compared with the commit's."""
    approved_013(f)
    put(f, {E: spec('Approved', fr=HIGHEST, decisions=[DATED])})
    put(f, {E: spec('Approved', fr=HIGHEST, decisions=[DATED, line])})
    passes(doctor(f))


def test_sc008_a_line_in_another_specs_decisions_does_not_clear(f):
    """030/FR-003, 030/SC-008: only the spec's own Decisions count."""
    put(f, {F_: spec('Draft')})
    put(f, {F_: spec('Approved', decisions=[DATED])})
    approved_013(f)
    c = put(f, {E: spec('Approved', fr=HIGHEST, decisions=[DATED])})
    put(f, {F_: spec('Approved', decisions=[DATED, '- 2999-01-02: 013/FR-001 keeps the highest count.'])})
    assert named(doctor(f)) == [f'GAP  S20 approved requirement changed with no dated line under Decisions: '
                                f'013/FR-001 ({c})']


@pytest.mark.parametrize('line', ['- 2999-01-02: 014/FR-001 keeps the highest count.',
                                  '- 2999-01-02: FR-0011 keeps the highest count.',
                                  '- 2999-01-02: FR-001.1 keeps the highest count.',
                                  '- 2999-02-30: FR-001 keeps the highest count.'])
def test_sc008_a_line_that_names_another_id_or_an_invalid_date_does_not_clear(f, line):
    """030/FR-003, 030/SC-008: an id is named whole, with no other number; a date is a calendar date."""
    approved_013(f)
    c = put(f, {E: spec('Approved', fr=HIGHEST, decisions=[DATED, line])})
    assert named(doctor(f)) == [f'GAP  S20 approved requirement changed with no dated line under Decisions: '
                                f'013/FR-001 ({c})']


def test_sc009_an_indented_line_below_a_requirement_is_its_text(f):
    """030/FR-003, 030/SC-009."""
    put(f, {E: spec(below='  It is kept per day.\n')})
    put(f, {E: spec('Approved', below='  It is kept per day.\n', decisions=[DATED])})
    c = put(f, {E: spec('Approved', below='  It is kept per hour.\n', decisions=[DATED])})
    assert named(doctor(f)) == [f'GAP  S20 approved requirement changed with no dated line under Decisions: '
                                f'013/FR-001 ({c})']


def test_a_changed_example_of_an_approved_spec_is_named(f):
    """054/FR-002, 054/SC-007: true before this feature too; the form of an example relies on it."""
    late = '  - Example, at the boundary: 3 days late, fee {}.\n'
    put(f, {E: spec(below=late.format('5,000'))})
    put(f, {E: spec('Approved', below=late.format('5,000'), decisions=[DATED])})
    c = put(f, {E: spec('Approved', below=late.format('6,000'), decisions=[DATED])})
    assert named(doctor(f)) == [f'GAP  S20 approved requirement changed with no dated line under Decisions: 013/FR-001 ({c})']


@pytest.mark.parametrize('change', [{'why': 'A count is kept, and shown.'},
                                    {'added': ['- FR-001', '- SC-001', '- FR-001']}])
def test_sc009_a_line_of_why_or_of_added_is_no_requirement(f, change):
    """030/FR-003, 030/SC-009."""
    approved_013(f)
    put(f, {E: spec('Approved', decisions=[DATED], **change)})
    passes(doctor(f))


def back_to_draft_014(repo, decisions):
    put(repo, {F_: spec()})
    put(repo, {F_: spec('Approved', decisions=[DATED])})
    put(repo, {F_: spec('Draft', decisions=[DATED])})
    put(repo, {F_: spec('Draft', fr=HIGHEST, decisions=[DATED])})
    return put(repo, {F_: spec('Approved', fr=HIGHEST, decisions=[DATED] + decisions)})


def test_sc010_each_move_past_draft_needs_its_own_dated_line(f):
    """030/FR-004, 030/FR-012, 030/SC-010."""
    c = back_to_draft_014(f, [])
    assert named(doctor(f)) == [f'GAP  S20 approved with no dated line under Decisions: 014-f ({c})']


def test_sc010_a_second_approval_with_a_dated_line_is_not_named(f):
    """030/FR-004, 030/FR-012, 030/SC-010."""
    back_to_draft_014(f, ['- Approved again by the owner on 2999-01-03.'])
    passes(doctor(f))


# FR-006 to FR-008: what cannot be judged, where, and the cost

def notes(result):
    line = next(l for l in result.stdout.splitlines() if l.startswith('summary:'))
    m = COUNT.search(line)
    return int(m.group(1)) if m else 0


def without_s20(repo):
    """The same run with S20 left out: the doctor in a process whose S20 judges nothing."""
    code = (f'import sys; sys.path.insert(0, {str(SCRIPTS)!r}); import kit_doctor\n'
            f'kit_doctor.judge_history = lambda *a, **k: None\n'
            f'sys.exit(kit_doctor.main(["--repo", {str(repo)!r}]))\n')
    return subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, encoding='utf-8')


def skips_with(result, repo, *words):
    lines = s20(result)
    assert len(lines) == 1 and lines[0].startswith('SKIP S20 (the spec history): '), lines
    assert all(w in lines[0] for w in words), lines
    assert notes(result) == notes(without_s20(repo)), result.stdout + result.stderr
    return lines[0]


def test_sc011_a_shallow_clone_is_skipped(f, tmp_path):
    """030/FR-006, 030/SC-011."""
    put(f, {A: spec('Approved'), 'app.txt': 'code\n'})
    clone = tmp_path / 'shallow'
    git(tmp_path, 'clone', '-q', '--depth', '1', '--branch', 'work', f.as_uri(), str(clone))
    assert git(clone, 'rev-parse', '--is-shallow-repository').strip() == 'true'
    line = skips_with(doctor(clone), clone, 'shallow', 'git fetch --unshallow')
    assert line == ('SKIP S20 (the spec history): this is a shallow clone, so the history cannot be read: '
                    'run git fetch --unshallow')


def test_a_history_git_cannot_read_is_skipped_not_a_crash(f):
    """030/FR-006: `git log` fails after `rev-parse` and `rev-list` did; the doctor skips S20, it does not exit 2."""
    put(f, {A: spec('Approved'), 'app.txt': 'code\n'})
    git(f, 'config', 'log.date', 'bogus')
    result = doctor(f)
    assert result.returncode != 2, result.stdout + result.stderr
    line = skips_with(result, f, 'git log cannot read the spec history', 'run git fsck')
    assert line.endswith('fatal: unknown date format bogus: run git fsck'), line


def test_sc011_no_base_names_the_fetch(f):
    """030/FR-006, 030/SC-011."""
    git(f, 'update-ref', '-d', 'refs/remotes/origin/main')
    line = skips_with(doctor(f), f, 'git fetch origin main')
    assert line == 'SKIP S20 (the spec history): no origin/main to judge against: run git fetch origin main'


def test_sc011_the_fetch_names_the_remote_of_the_upstream(f):
    """030/FR-006, 030/SC-011."""
    git(f, 'update-ref', '-d', 'refs/remotes/origin/main')
    git(f, 'remote', 'add', 'up', NOWHERE)
    git(f, 'config', 'branch.work.remote', 'up')
    git(f, 'config', 'branch.work.merge', 'refs/heads/work')
    skips_with(doctor(f), f, 'no up/main to judge against', 'git fetch up main')


def test_sc011_no_pr_target_is_skipped(f):
    """030/FR-006, 030/SC-011."""
    manifest = f / '.claude' / 'kit.yml'
    data = yaml.safe_load(manifest.read_text(encoding='utf-8'))
    del data['projects'][0]['release']['pr_target']
    manifest.write_text(yaml.safe_dump(data), encoding='utf-8')
    line = skips_with(doctor(f), f, 'which S01 (the manifest) reports')
    assert line == ('SKIP S20 (the spec history): no release.pr_target to judge against, '
                    'which S01 (the manifest) reports')


def test_sc011_no_git_is_skipped(f, tmp_path):
    """030/FR-006."""
    plain = tmp_path / 'plain'
    shutil.copytree(f, plain, ignore=shutil.ignore_patterns('.git'))
    skips_with(doctor(plain), plain, 'no git repository holds this project')


def test_sc012_nothing_to_judge_yet(f):
    """030/FR-007, 030/SC-012."""
    assert s20(doctor(f)) == ['SKIP S20 (the spec history): nothing to judge yet']
    put(f, {'app.txt': 'code\n'})
    assert s20(doctor(f)) == ['SKIP S20 (the spec history): nothing to judge yet']


def counting_git(folder):
    """A `git` first on PATH that counts its starts in `folder/count` and runs the real git."""
    folder.mkdir()
    real, count = shutil.which('git'), folder / 'count'
    if sys.platform != 'win32':
        shim = folder / 'git'
        shim.write_text(f'#!/bin/sh\necho x >> "{count}"\nexec "{real}" "$@"\n', encoding='utf-8')
        shim.chmod(0o755)
    else:       # subprocess finds only an .exe: pip's script launcher runs the counter zipped behind it
        from pip._vendor import distlib
        arm = platform.machine().lower() in ('arm64', 'aarch64')
        launcher = (Path(distlib.__file__).parent / ('t64-arm.exe' if arm else 't64.exe')).read_bytes()
        main = (f'import subprocess, sys\nopen({str(count)!r}, "a").write("x")\n'
                f'sys.exit(subprocess.call([{real!r}] + sys.argv[1:]))\n')
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, 'w') as z:
            z.writestr('__main__.py', main)
        (folder / 'git.exe').write_bytes(launcher + f'#!"{sys.executable}"\r\n'.encode() + packed.getvalue())
    return dict(os.environ, PATH=str(folder) + os.pathsep + os.environ.get('PATH', '')), count


def fast_commits(repo, paths):
    """One commit per path on `work`, each writing that spec at Draft, through one git fast-import."""
    tip = git(repo, 'rev-parse', 'HEAD').strip()
    stream = []
    for i, path in enumerate(paths):
        text = spec(why=f'Step {i}.').encode('utf-8')
        message = f'step {i}'.encode('utf-8')
        stream += [b'commit refs/heads/work', b'committer p <p@example.invalid> 1700000000 +0000',
                   b'data %d' % len(message), message] + ([b'from ' + tip.encode()] if i == 0 else []) \
            + [b'M 100644 inline ' + path.encode(), b'data %d' % len(text), text, b'']
    subprocess.run(['git', 'fast-import', '--quiet'], cwd=repo, input=b'\n'.join(stream) + b'\n', check=True)
    git(repo, 'reset', '-q', '--hard', 'work')


def test_sc013_the_git_starts_do_not_grow_with_commits_or_features(f, tmp_path):
    """030/FR-008, 030/SC-013."""
    env, count = counting_git(tmp_path / 'bin')
    final = [f'specs/{n:03d}-x/spec.md' for n in range(100, 130)]
    shapes = {'3 in 1': ['specs/100-x/spec.md'] * 3, '300 in 1': ['specs/100-x/spec.md'] * 300,
              '300 in 30': final * 10}
    starts = {}
    for name, paths in shapes.items():
        repo = tmp_path / name.replace(' ', '-')
        shutil.copytree(f, repo)
        fast_commits(repo, paths)
        for path in final:      # the other files of the copies are the same
            write(repo / path, spec(why='Step 299.'))
        commit(repo)
        if count.exists():
            count.unlink()
        r = doctor(repo, env)
        assert s20(r) == ['PASS S20 (the spec history)'], r.stdout + r.stderr
        starts[name] = count.read_text(encoding='utf-8').count('x')
    assert len(set(starts.values())) == 1 and starts['3 in 1'] > 0, starts


def test_sc014_each_project_of_a_monorepo_has_its_own_line(tmp_path):
    """030/FR-001, 030/FR-006, 030/SC-014."""
    repo = tmp_path / 'm'
    project = {'interface': False, 'test': ['python -m pytest -q'], 'tracker': {'type': 'none'},
               'release': {'pr_target': 'main', 'deploy_branches': []}}
    data = {'version': 2, 'projects': [dict(project, name=n, root=n) for n in ('api', 'web')]}
    write(repo / '.claude' / 'kit.yml', yaml.safe_dump(data))
    for n in ('api', 'web'):
        write(repo / n / 'README.md', n + '\n')
    git(tmp_path, 'init', '-q', str(repo))
    for key, value in (('user.email', 'p@example.invalid'), ('user.name', 'p'), ('core.autocrlf', 'false'),
                       ('commit.gpgsign', 'false')):
        git(repo, 'config', key, value)
    commit(repo)
    git(repo, 'branch', '-M', 'main')
    git(repo, 'remote', 'add', 'origin', NOWHERE)
    git(repo, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    git(repo, 'checkout', '-q', '-b', 'work')
    c = put(repo, {'api/' + A: spec('Approved', decisions=[DATED]), 'web/' + A: spec()})
    out = doctor(repo).stdout
    api, web = out.split('project web', 1)
    api = api.split('project api', 1)[1]
    assert [l.strip() for l in api.splitlines() if 'S20' in l] == [
        f'GAP  S20 first committed past Draft: 010-a ({c}, Approved)'], out
    assert [l.strip() for l in web.splitlines() if 'S20' in l] == ['PASS S20 (the spec history)'], out


# What does not change

@pytest.mark.private
def test_sc015_the_gate_templates_and_check_names_do_not_change():
    """030/SC-015; of the hook all but the lines 059 put in, which print a report and refuse nothing."""
    common = 'plugins/francis-kit/skills/kit-init/templates/common'
    assert git(REPO, 'diff', '7092604', '--', f'{common}/kit-gate.yml') == ''
    hook = (REPO / common / 'pre-push').read_text(encoding='utf-8')
    start = hook.index('# What the change reaches, for the reader alone')
    hook = hook[:start] + hook[hook.index('refuse "$status"\n', start):]
    for new, old in (('pushed=\nbranch=\n', 'pushed=\n'),
                     ("""      '' | *[!0]*)
        pushed="$pushed $remote $sha"
        case $remote in refs/heads/*) branch=yes ;; esac
        ;;
""", """      '' | *[!0]*) pushed="$pushed $remote $sha" ;;
""")):
        assert hook.count(new) == 1
        hook = hook.replace(new, old)
    assert hook.strip() == git(REPO, 'show', f'7092604:{common}/pre-push').strip()
    sys.path.insert(0, str(SCRIPTS))
    import kit_gate
    assert kit_gate.NAMES == ('doctor', 'roots', 'map', 'citations', 'lint', 'refs', 'index')


@pytest.mark.private
def test_sc016_the_note_sources_of_check_verdicts_do_not_change():
    """030/SC-016: S20 prints no note, so 029's list of note sources stays."""
    def note(text):
        return [line for line in text.splitlines() if line.startswith('- **A note**')]
    before = note(git(REPO, 'show', '7092604:specs/_living/check-verdicts/spec.md'))
    now = note((REPO / 'specs/_living/check-verdicts/spec.md').read_text(encoding='utf-8'))
    assert len(before) == 1 and now == before, now


def test_s20_is_said_in_words_in_the_standard():
    """030/FR-009, 030/FR-010."""
    standard = (SCRIPTS.parent.parent.parent / 'STANDARD.md').read_text(encoding='utf-8')
    rows = [l for l in standard.splitlines() if l.startswith('| S20 |')]
    assert len(rows) == 1, rows
    row = rows[0]
    for words in ('release.pr_target', 'shallow', 'first committed', 'Decisions'):
        assert words in row, (words, row)
    paragraph = [l for l in standard.splitlines() if l.startswith('Where a project cannot conform yet')]
    assert len(paragraph) == 1 and 'S01 and S20 cannot be a deviation' in paragraph[0], paragraph
    s01 = next(l for l in standard.splitlines() if l.startswith('| S01 |'))
    assert 'S20' in s01, s01


@pytest.mark.private
def test_the_changelog_holds_the_line():
    """030/FR-011."""
    text = (REPO / 'CHANGELOG.md').read_text(encoding='utf-8')
    unreleased = text[text.index('## Unreleased'):text.index('\n## 0.19.0')]
    assert [l for l in unreleased.splitlines()
            if 'S20' in l and 'release.pr_target' in l and 'dated line' in l and 'gate template' in l], unreleased


# The plan's review list: what a history may hold

def write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def crlf(text):
    return text.replace('\n', '\r\n').encode('utf-8')


def test_line_ends_alone_change_no_requirement(f):
    """030/FR-003: a version is read as `kit_spec.read` reads a file."""
    put(f, {E: spec()})
    write_bytes(f / E, spec('Approved', decisions=[DATED]).encode('utf-8'))
    commit(f)
    write_bytes(f / E, crlf(spec('Approved', decisions=[DATED])))
    commit(f)
    passes(doctor(f))


def test_a_crlf_spec_first_committed_approved_is_named(f):
    """030/FR-002."""
    write_bytes(f / A, crlf(spec('Approved')))
    c = commit(f)[:7]
    assert named(doctor(f)) == [f'GAP  S20 first committed past Draft: 010-a ({c}, Approved)']


def test_a_spec_that_is_not_utf8_is_still_read(f):
    """030/FR-002."""
    write_bytes(f / A, spec('Approved', why='Caf\xe9 counts.').encode('latin-1'))
    c = commit(f)[:7]
    assert named(doctor(f)) == [f'GAP  S20 first committed past Draft: 010-a ({c}, Approved)']


def test_one_number_held_twice_in_one_commit_is_read(f):
    """030/FR-002: a feature is its number; S04 reports the number used twice."""
    c = put(f, {'specs/015-a/spec.md': spec('Approved'), 'specs/015-b/spec.md': spec('Approved')})
    r = doctor(f)
    assert named(r) == [f'GAP  S20 first committed past Draft: 015-a ({c}, Approved)'], r.stdout


def test_a_base_on_two_remotes_leaves_out_what_either_holds(f):
    """030/FR-001: the judged commits are reachable from HEAD and from no base."""
    git(f, 'remote', 'add', 'up', NOWHERE)
    put(f, {A: spec('Approved')})
    git(f, 'update-ref', 'refs/remotes/up/main', 'HEAD')
    c = put(f, {B_: spec('Approved')})
    assert named(doctor(f)) == [f'GAP  S20 first committed past Draft: 011-b ({c}, Approved)']


def test_a_pr_target_that_holds_a_slash(f):
    """030/FR-001, 030/FR-006."""
    manifest = f / '.claude' / 'kit.yml'
    data = yaml.safe_load(manifest.read_text(encoding='utf-8'))
    data['projects'][0]['release']['pr_target'] = 'release/main'
    manifest.write_text(yaml.safe_dump(data), encoding='utf-8')
    c = put(f, {A: spec('Approved')})
    assert s20(doctor(f)) == ['SKIP S20 (the spec history): no origin/release/main to judge against: '
                              'run git fetch origin release/main']
    git(f, 'update-ref', 'refs/remotes/origin/release/main', 'main')
    assert named(doctor(f)) == [f'GAP  S20 first committed past Draft: 010-a ({c}, Approved)']


def test_a_remote_whose_name_holds_a_slash_is_a_base(f):
    """030/FR-001: a base is on any remote."""
    git(f, 'update-ref', '-d', 'refs/remotes/origin/main')
    git(f, 'remote', 'add', 'team/up', NOWHERE)
    git(f, 'update-ref', 'refs/remotes/team/up/main', 'main')
    c = put(f, {A: spec('Approved')})
    assert named(doctor(f)) == [f'GAP  S20 first committed past Draft: 010-a ({c}, Approved)']


def test_a_branch_of_origin_that_ends_in_the_target_is_no_base(f):
    """030/FR-001, 030/FR-006: `origin/feature/main` is a branch of origin, not `origin/main`."""
    c = put(f, {A: spec('Approved')})
    git(f, 'update-ref', 'refs/remotes/origin/feature/main', 'HEAD')
    assert named(doctor(f)) == [f'GAP  S20 first committed past Draft: 010-a ({c}, Approved)']
    git(f, 'update-ref', '-d', 'refs/remotes/origin/main')
    assert s20(doctor(f)) == ['SKIP S20 (the spec history): no origin/main to judge against: '
                              'run git fetch origin main']


def test_the_fetch_names_origin_where_the_upstream_remote_is_not_configured(f):
    """030/FR-006: the command names a remote it can fetch from."""
    git(f, 'update-ref', '-d', 'refs/remotes/origin/main')
    git(f, 'config', 'branch.work.remote', 'gone')
    assert s20(doctor(f)) == ['SKIP S20 (the spec history): no origin/main to judge against: '
                              'run git fetch origin main']


def test_a_blob_missing_from_the_clone_skips_the_rule(f):
    """030/FR-006: a blob a partial clone could not fetch is never read as a pass or a crash."""
    put(f, {A: spec('Approved')})
    blob = git(f, 'rev-parse', 'HEAD:' + A).strip()
    loose = f / '.git' / 'objects' / blob[:2] / blob[2:]
    loose.chmod(0o644)          # git writes objects read-only, which Windows will not delete
    loose.unlink()
    r = doctor(f)
    assert r.returncode != 2, r.stderr
    line = s20(r)
    assert len(line) == 1 and line[0].startswith('SKIP S20 (the spec history): ') and 'missing' in line[0], line
    assert notes(r) == notes(without_s20(f)), r.stdout
