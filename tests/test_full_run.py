"""Spec 053 (a record of the full run), in throwaway repositories whose remote is a bare one beside them."""
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import yaml

from test_a_fix_quotes import CHANGELOG, FLOW, KIT, STANDARD, a_sentence_with, between, read
from test_s19_working_directory import by_project, doctor, gap, passes, project, step, stock

SCRIPTS = KIT / 'skills' / 'kit-init' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import full_run  # noqa: E402
import kit_records  # noqa: E402
import release_check  # noqa: E402

REF = 'refs/notes/francis-kit/full-run'
PYTHON = f'"{Path(sys.executable).as_posix()}"'
FIRST, SECOND = f'{PYTHON} one.py', 'git --version'
# The first entry: says that it ran, then does what the test asks of it.
ONE = '''import os, subprocess, sys, time
with open(os.environ['RAN'], 'a') as log:
    log.write('one\\n')
do = os.environ.get('DO', '')
if do == 'commit':
    subprocess.run(['git', 'commit', '-q', '--allow-empty', '-m', 'during'], check=True)
elif do in ('README', 'new.txt'):
    open(do, 'a').write('more\\n')
elif do == 'sleep':
    time.sleep(60)
sys.exit(do == 'fail')
'''


def git(repo, *args):
    return subprocess.run(['git', *args], cwd=repo, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()


def entry_of(name, root='.', on=True, test=(FIRST, SECOND)):
    return {'name': name, 'root': root, 'interface': False, 'test': list(test), 'tracker': {'type': 'none'},
            'release': {'pr_target': 'main', 'deploy_branches': []}, **({} if on is None else {'full_run': on})}


def clone(remote, to):
    subprocess.run(['git', 'clone', '-q', '-c', 'core.autocrlf=false', '-c', 'user.name=Ann', '-c',
                    'user.email=ann@example.invalid', '-c', 'commit.gpgsign=false', str(remote), str(to)],
                   check=True, capture_output=True)
    return to


def commit(repo, **files):
    for name, text in files.items():
        (repo / name.replace('__', '/')).parent.mkdir(parents=True, exist_ok=True)
        (repo / name.replace('__', '/')).write_bytes(text.encode('utf-8'))
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '--allow-empty', '-m', 'work')
    return git(repo, 'rev-parse', 'HEAD')


@pytest.fixture
def fixture(tmp_path):
    """The repository of the success criteria: a remote, no CI file, one project that is on with two entries."""
    return repository(tmp_path, [entry_of('shop')])


def repository(tmp_path, projects):
    remote = tmp_path / 'remote.git'
    subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(remote)], check=True)
    repo = clone(remote, tmp_path / 'repo')
    git(repo, 'checkout', '-q', '-B', 'main')
    for p in projects:
        (repo / p['root']).mkdir(exist_ok=True)
        (repo / p['root'] / 'one.py').write_bytes(ONE.encode())
    (repo / '.claude').mkdir()
    (repo / '.claude' / 'kit.yml').write_text(yaml.safe_dump({'version': 2, 'projects': projects}), encoding='utf-8')
    commit(repo, README='shop\n')
    git(repo, 'push', '-q', 'origin', 'main')
    return repo


def environment(repo, do='', **more):
    clean = {k: v for k, v in os.environ.items() if k not in ('GITHUB_RUN_ID', 'CI_JOB_URL', 'BUILD_URL')}
    return {**clean, 'RAN': str(repo.parent / 'ran.txt'), 'DO': do, 'PYTHONIOENCODING': 'utf-8', **more}


def start(script, repo, *args, do='', **more):
    r = subprocess.run([sys.executable, str(SCRIPTS / script), '--repo', str(repo), *args], capture_output=True,
                       text=True, encoding='utf-8', env=environment(repo, do, **more), timeout=300)
    return r.returncode, r.stdout + r.stderr


def run(repo, *args, name='shop', do='', **more):
    return start('full_run.py', repo, '--project', name, *args, do=do, **more)


def check(repo, name='HEAD'):
    return start('release_check.py', repo, name)


def ran(repo):
    log = repo.parent / 'ran.txt'
    return len(log.read_text(encoding='utf-8').split()) if log.is_file() else 0


def records(repo, ref=REF, name='HEAD'):
    """The records on the tree of a commit, [] where there is no note."""
    r = subprocess.run(['git', 'notes', f'--ref={ref}', 'show', name + '^{tree}'], cwd=repo, capture_output=True, text=True,
                       encoding='utf-8')
    return [json.loads(line) for line in r.stdout.splitlines() if line]


def test_sc001_a_run_is_recorded_and_a_fresh_clone_reads_it(fixture, tmp_path):
    """053/FR-002, 053/FR-003, 053/FR-004, 053/FR-007, 053/FR-008, 053/FR-009"""
    before = git(fixture, 'rev-parse', 'HEAD', 'HEAD^{tree}'), git(fixture, 'status', '--porcelain')
    code, out = run(fixture, GITHUB_RUN_ID='7', GITHUB_SERVER_URL='https://ci.invalid', GITHUB_REPOSITORY='o/shop')
    assert code == 0, out
    assert (git(fixture, 'rev-parse', 'HEAD', 'HEAD^{tree}'), git(fixture, 'status', '--porcelain')) == before
    fresh = clone(tmp_path / 'remote.git', tmp_path / 'fresh')
    code, out = check(fresh)
    assert code == 0 and 'shop: passed' in out, out
    [record] = records(fixture)
    commit_id, tree = before[0].split()
    assert (record['project'], record['commit'], record['tree']) == ('shop', commit_id, tree)
    assert [(e['entry'], e['exit']) for e in record['entries']] == [(FIRST, 0), (SECOND, 0)]
    assert record['entries'][0]['version'] == 'Python ' + sys.version.split()[0]
    assert record['entries'][1]['version'] == git(fixture, '--version')
    assert record['writer'] == 'Ann <ann@example.invalid>' and record['ci_run'] == 'https://ci.invalid/o/shop/actions/runs/7'
    assert record['seconds'] >= 0 and record['time'].endswith('Z') and record['system']
    for part in (commit_id, record['time'], 'took 0:0', record['system'], record['writer'], record['entries'][0]['version']):
        assert part in out, part
    assert git(fresh, 'for-each-ref', 'refs/notes') == '' == git(fixture, 'for-each-ref', 'refs/notes/francis-kit-tmp')


def test_sc002_a_merge_with_the_same_tree_has_the_record(fixture):
    """053/FR-006, 053/FR-007"""
    git(fixture, 'checkout', '-q', '-b', 'work')
    commit(fixture, a='a\n')
    assert run(fixture)[0] == 0
    git(fixture, 'checkout', '-q', 'main')
    git(fixture, 'merge', '-q', '--no-ff', '-m', 'merge', 'work')
    assert git(fixture, 'rev-parse', 'HEAD') != git(fixture, 'rev-parse', 'work')
    assert check(fixture)[0] == 0
    count = ran(fixture)
    code, out = run(fixture)
    assert (code, ran(fixture)) == (0, count) and 'nothing is run' in out and git(fixture, 'rev-parse', 'work') in out
    assert run(fixture, '--again')[0] == 0 and ran(fixture) == count + 1
    git(fixture, 'reset', '-q', '--hard', 'origin/main')
    commit(fixture, b='b\n')
    git(fixture, 'merge', '-q', '--no-ff', '-m', 'merge', 'work')
    code, out = check(fixture)
    assert code == 1 and 'shop: no record' in out


@pytest.mark.parametrize('name', ['README', 'new.txt'])
def test_sc003_a_tree_with_a_change_starts_no_entry(fixture, name):
    """053/FR-005"""
    (fixture / name).write_bytes(b'changed\n')
    code, out = run(fixture)
    assert code == 1 and 'no record' in out and name in out
    assert ran(fixture) == 0 and records(fixture) == []


@pytest.mark.parametrize('do,said', [('commit', 'HEAD moved'), ('README', 'README'), ('new.txt', 'new.txt')])
def test_sc003_a_change_during_the_run_leaves_no_record(fixture, do, said):
    """053/FR-005"""
    first = git(fixture, 'rev-parse', 'HEAD')
    code, out = run(fixture, do=do)
    assert code == 1 and 'no record' in out and said in out
    assert ran(fixture) == 1 and records(fixture, name=first) == []


def test_an_ignored_file_is_no_change(fixture):
    """053/FR-005"""
    commit(fixture, **{'.gitignore': 'new.txt\n'})
    assert run(fixture, do='new.txt')[0] == 0


def test_sc003_a_stopped_run_leaves_no_record(fixture):
    """053/FR-005"""
    windows = os.name == 'nt'
    process = subprocess.Popen([sys.executable, str(SCRIPTS / 'full_run.py'), '--repo', str(fixture), '--project', 'shop'],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=environment(fixture, 'sleep'),
                               **({'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if windows else {'start_new_session': True}))
    end = time.monotonic() + 40
    while not ran(fixture) and time.monotonic() < end:
        time.sleep(0.1)
    if windows:
        process.send_signal(signal.CTRL_BREAK_EVENT)
    else:
        os.killpg(process.pid, signal.SIGTERM)
    out = process.communicate(timeout=40)[0].decode('utf-8', 'replace')
    assert process.returncode == 1 and 'no record: the run was stopped' in out, out
    assert ran(fixture) == 1 and records(fixture) == []


def test_sc004_a_failed_entry_does_not_stop_the_next_and_a_later_pass_shows_it(fixture):
    """053/FR-002, 053/FR-003, 053/FR-008"""
    assert run(fixture, do='fail')[0] == 1
    [record] = records(fixture)
    assert [e['exit'] for e in record['entries']] == [1, 0]
    code, out = check(fixture)
    assert code == 1 and 'shop: failed' in out and f'exit 1: {FIRST}' in out
    assert run(fixture)[0] == 0 and ran(fixture) == 2          # a record that failed does not stand in the way
    code, out = check(fixture)
    assert code == 0 and 'shop: passed' in out and f'exit 1: {FIRST}' in out and len(records(fixture)) == 2


def test_sc005_two_clones_share_and_neither_is_lost(fixture, tmp_path):
    """053/FR-004: both start at once, each with a record the other has not seen."""
    other = clone(tmp_path / 'remote.git', tmp_path / 'other')
    git(other, 'config', 'user.name', 'Bob')
    both = [subprocess.Popen([sys.executable, str(SCRIPTS / 'full_run.py'), '--repo', str(r), '--project', 'shop', '--again'],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=environment(r)) for r in (fixture, other)]
    said = [p.communicate(timeout=120)[0].decode('utf-8', 'replace') for p in both]
    assert [p.returncode for p in both] == [0, 0], said
    assert {r['writer'].split()[0] for r in records(tmp_path / 'remote.git')} == {'Ann', 'Bob'}


def a_record(repo, writer):
    commit_id, tree = kit_records.commit_and_tree(repo, 'HEAD')
    return {'project': 'shop', 'tree': tree, 'commit': commit_id, 'entries': [{'entry': 'x', 'exit': 0, 'version': 'x 1'}],
            'seconds': 1, 'system': 's', 'time': '2026-01-01T00:00:00Z', 'writer': writer, 'ci_run': None}


def test_a_push_that_comes_second_merges_and_tries_again(fixture, tmp_path, monkeypatch):
    """053/FR-004: the other writer is first in between the fetch and the push, each time but the last."""
    other = clone(tmp_path / 'remote.git', tmp_path / 'other')
    real, before = kit_records.run_git, ['Bob', 'Cid']

    def slow(repo, *args, **more):
        if 'push' in args and repo == fixture and before:
            kit_records.add(other, a_record(other, before.pop()))
            kit_records.share(other)
        return real(repo, *args, **more)

    monkeypatch.setattr(kit_records, 'run_git', slow)
    kit_records.add(fixture, a_record(fixture, 'Ann'))
    kit_records.share(fixture)
    assert {r['writer'] for r in records(tmp_path / 'remote.git')} == {'Ann', 'Bob', 'Cid'}


def test_another_run_in_the_same_clone_loses_nothing(fixture, monkeypatch):
    """053/FR-004: another writer moves the local ref while this one makes its note."""
    real, before = kit_records.run_git, ['Bob']

    def slow(repo, *args, **more):
        if args[:2] == ('update-ref', REF) and before:
            kit_records.add(repo, a_record(repo, before.pop()))
        return real(repo, *args, **more)

    monkeypatch.setattr(kit_records, 'run_git', slow)
    kit_records.add(fixture, a_record(fixture, 'Ann'))
    assert {r['writer'] for r in records(fixture)} == {'Ann', 'Bob'}


def test_sc006_a_remote_out_of_reach(fixture):
    """053/FR-004, 053/FR-006, 053/FR-007: said, kept here, and shared by the same command once it answers."""
    address = git(fixture, 'remote', 'get-url', 'origin')
    git(fixture, 'remote', 'set-url', 'origin', str(fixture.parent / 'gone.git'))
    code, out = run(fixture)
    assert code == 1 and 'could NOT be shared' in out and len(records(fixture)) == 1
    code, out = check(fixture)
    assert code == 1 and 'shop: could not read: ' in out and 'gone.git' in out and 'passed' not in out
    git(fixture, 'remote', 'set-url', 'origin', address)
    code, out = check(fixture)
    assert code == 1 and 'shop: no record' in out             # what was not shared is not on the remote
    assert run(fixture)[0] == 0 and ran(fixture) == 1 and check(fixture)[0] == 0


def test_without_a_remote_the_records_stay_here(fixture):
    """053/FR-004, 053/FR-007"""
    git(fixture, 'remote', 'remove', 'origin')
    code, out = run(fixture)
    assert code == 0 and 'no remote' in out and check(fixture)[0] == 0


def test_a_line_that_is_no_record_is_said(fixture):
    """053/FR-007: the answer is no longer known, whatever stands beside the line."""
    assert run(fixture)[0] == 0
    git(fixture, 'notes', f'--ref={REF}', 'append', '-m', '{"project": "shop"}', 'HEAD^{tree}')
    git(fixture, 'push', '-q', 'origin', REF)
    code, out = check(fixture)
    assert code == 1 and 'shop: could not read: 1 line' in out


def test_sc007_two_projects_and_one_without_a_record(tmp_path):
    """053/FR-007, 053/FR-009; each entry runs from its project's root."""
    repo = repository(tmp_path, [entry_of('shop', 'shop'), entry_of('desk', 'desk'), entry_of('old', 'old', on=None)])
    assert run(repo)[0] == 0
    code, out = check(repo)
    assert code == 1 and 'shop: passed' in out and 'desk: no record' in out and 'old' not in out
    assert run(repo, name='desk')[0] == 0
    code, out = check(repo)
    assert code == 0 and 'desk: passed' in out
    assert run(repo, name='old')[0] == 0 and ran(repo) == 3          # recorded (058), and not asked about
    code, out = check(repo)
    assert code == 0 and 'old' not in out
    code, out = run(repo, name='none')
    assert code == 2 and "no project 'none'" in out and ran(repo) == 3


def test_no_project_is_on(tmp_path):
    """053/FR-009"""
    repo = repository(tmp_path, [entry_of('shop', on=False)])
    code, out = check(repo)
    assert code == 1 and 'no project' in out


def test_the_manifest_of_the_commit_is_read(fixture):
    """053/FR-007: not the one on disk."""
    assert run(fixture)[0] == 0
    first = git(fixture, 'rev-parse', 'HEAD')
    commit(fixture, **{'.claude__kit.yml': yaml.safe_dump({'version': 2, 'projects': [entry_of('shop', on=False)]})})
    assert check(fixture, first)[0] == 0 and check(fixture)[0] == 1
    assert check(fixture, 'nowhere')[0] == 2


def pre_push(repo, folder, script):
    folder.mkdir()
    (folder / 'pre-push').write_bytes(f'#!/bin/sh\n{script}\n'.encode())
    (folder / 'pre-push').chmod(0o755)
    git(repo, 'config', 'core.hooksPath', str(folder))


def test_a_hook_that_refuses_the_push_is_not_skipped(fixture, tmp_path):
    """053/FR-004"""
    pre_push(fixture, tmp_path / 'hooks', 'exit 1')
    code, out = run(fixture)
    assert code == 1 and 'could NOT be shared' in out
    assert records(fixture) and not records(tmp_path / 'remote.git')


@pytest.mark.parametrize('do', ['', 'fail'])
def test_a_hook_that_starts_a_full_run_does_not_start_itself_again(fixture, tmp_path, do):
    """053/FR-004: the entries run once."""
    pre_push(fixture, tmp_path / 'hooks', f'{PYTHON} "{(SCRIPTS / "full_run.py").as_posix()}" --project shop --again')
    assert run(fixture, do=do)[0] == (1 if do else 0)
    assert (tmp_path / 'ran.txt').read_text(encoding='utf-8').split() == ['one'] and records(tmp_path / 'remote.git')


def test_a_job_with_no_identity_in_git_writes_its_record(fixture):
    """053/FR-003"""
    for key in ('user.name', 'user.email'):
        git(fixture, 'config', '--unset', key)
    git(fixture, 'config', 'user.useConfigOnly', 'true')
    code, out = run(fixture, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1', GITHUB_ACTOR='robot')
    assert code == 0, out
    assert records(fixture)[0]['writer'].startswith('robot <')


@pytest.mark.parametrize('entry,asked', [
    ('CI=1 pytest -q', 'CI=1 pytest --version'),
    ('cd "my api" && npm ci && npm test', 'cd "my api" && npm --version'),
    ('go test ./...', 'go version'),
    ('./test.sh -q', '! git ls-files --error-unmatch -- ./test.sh >/dev/null 2>&1 && ./test.sh --version'),
    ('cd api', None),
])
def test_what_a_program_is_asked_for_its_version(entry, asked):
    """053/FR-003"""
    assert full_run.version_command(entry) == asked


def test_a_version_no_program_gives_is_not_read(tmp_path):
    """053/FR-003; a script of the project is not started to ask it."""
    script = 'sh_test.sh'
    repo = repository(tmp_path, [entry_of('shop', test=(f'./{script}', 'no-such-program', 'true'))])
    (repo / script).write_bytes(b'#!/bin/sh\necho "$@" >> "$RAN"\necho 1.2\n')
    git(repo, 'add', '-A')
    git(repo, 'update-index', '--chmod=+x', script)
    (repo / script).chmod(0o755)
    git(repo, 'commit', '-q', '-m', 'script')
    assert run(repo)[0] == 1
    assert [e['version'] for e in records(repo)[0]['entries'][:2]] == ['not read', 'not read']
    assert [e['exit'] for e in records(repo)[0]['entries']] == [0, 127, 0]
    assert '--version' not in (repo.parent / 'ran.txt').read_text(encoding='utf-8')


# The doctor.

BARE = 'python3 "$KIT/skills/kit-init/scripts/full_run.py" --project stock'
RUN = BARE + ' --again'


def ci(tmp_path, *steps, on=True, **more):
    p = {**project(root='py_app', test=('pytest -q', 'cd x && npm test')), **({} if on is None else {'full_run': on})}
    return stock(tmp_path, projects=[p], jobs={'all': {'runs-on': 'x', 'steps': list(steps)}}, **more)


@pytest.mark.parametrize('value,said', [(True, False), (False, False), (None, False), ('yes', True), (1, True)])
def test_s01_takes_true_or_false(tmp_path, value, said):
    """053/FR-001"""
    out = doctor(ci(tmp_path, step(RUN), on=value))
    assert ('full_run must be true or false' in out) == said and 'unknown keys' not in out


def test_sc009_a_project_that_is_off_is_judged_as_one_without_the_key(tmp_path):
    """053/FR-001"""
    absent, off = (doctor(ci(tmp_path / name, step('make test'), on=on)) for name, on in (('absent', None), ('off', False)))
    assert absent == off and 'full_run' not in absent


def test_sc008_the_run_command_counts_for_every_entry(tmp_path):
    """004/FR-002, 053/FR-012"""
    assert passes(doctor(ci(tmp_path / 'on', step(RUN))))
    for name, value in (('off', False), ('absent', None)):
        out = gap(doctor(ci(tmp_path / name, step(RUN), on=value)))
        assert "'pytest -q'" in out and "'cd x && npm test'" in out


@pytest.mark.parametrize('steps', [
    step(RUN, 'go-app'), step(RUN, '${{ env.HERE }}'), step('CI=1 ' + RUN), step('pip install pyyaml && ' + RUN),
    step(BARE.replace('--project', '--again --project')), step(BARE + ' "--again"'), step(BARE + '\n' + RUN),
    step('python ../kit/skills/kit-init/scripts/full_run.py --repo . --project "stock" --again')])
def test_where_the_step_runs_is_not_asked(tmp_path, steps):
    """004/FR-002"""
    assert passes(doctor(ci(tmp_path, steps)))


@pytest.mark.parametrize('steps,said', [
    (step(RUN + ' || true'), 'not judged'), (step(RUN + ' && echo ok'), 'followed by'),
    (step(RUN, **{'continue-on-error': True}), 'under `continue-on-error`'), (step(RUN, **{'if': False}), 'under `if: false`'),
    (step(RUN, shell='pwsh'), 'not judged'), (step(BARE), 'without `--again`'), (step(RUN.replace('stock', 'other')), ''), (step(RUN + ' --help'), ''),
    (step('echo ' + RUN), ''), (step(RUN.replace('full_run', 'release_check')), '')])
def test_a_step_that_throws_the_run_away_does_not_count(tmp_path, steps, said):
    """004/FR-002"""
    out = gap(doctor(ci(tmp_path, steps)))
    assert "'pytest -q'" in out and said in out


def test_a_workflow_not_on_pull_requests_does_not_count(tmp_path):
    """004/FR-002"""
    assert gap(doctor(ci(tmp_path, step(RUN), top={'on': 'push'})))


def test_the_run_of_one_project_says_nothing_of_another(tmp_path):
    """004/FR-002"""
    both = [{**project(name, root, ('pytest -q',)), 'full_run': True} for name, root in (('stock', 'py_app'), ('web', 'go-app'))]
    out = doctor(stock(tmp_path, projects=both, jobs={'all': {'runs-on': 'x', 'steps': [step(RUN)]}}))
    assert by_project(out) == {'stock': 'PASS', 'web': 'GAP'}


# The texts (053/SC-010).

def test_the_text_of_the_run_command():
    """053/FR-010"""
    text = read(KIT / 'references' / 'full-run.md').split('\n')
    assert a_sentence_with(text, 'evidence and not a signature', 'whoever can push', 'can write one')
    assert a_sentence_with(text, 'CI job needs `contents: write` to share')


def test_the_release_stage_asks_the_release_check():
    """053/FR-011"""
    row = [line for line in read(FLOW).split('\n') if line.startswith('| 6 | Release |')]
    assert a_sentence_with(row, '`full_run: true`', 'asks the release check', 'before the release', 'only on exit 0')
    assert a_sentence_with(row, 'Where merging deploys', 'the head of the branch after the target is merged into it')
    assert a_sentence_with(row, 'From the start of that full run to the release', 'nothing else is merged into the target but a hotfix',
                           'goes first', 'the full run starts again')
    assert a_sentence_with(row, 'without `full_run: true` nothing changes')


def test_the_rows_name_the_key_and_the_step():
    """053/FR-012"""
    rows = between(read(STANDARD), '## Rules', '## ')
    s01, s19 = ([r for r in rows if r.startswith(f'| {name} |')] for name in ('S01', 'S19'))
    assert a_sentence_with(s01, '`full_run`', '`true` or `false`', 'a project without it is off')
    assert a_sentence_with(s19, '`full_run: true`', 'full_run.py --project <name> --again', 'counts for every entry of that project')
    assert a_sentence_with(s19, 'Without `--again` it does not count')


def test_the_page_says_why_a_run_in_ci_is_made_again():
    """061/FR-002"""
    text = read(KIT / 'references' / 'full-run.md')
    part = between(text, '## In CI', '## ')
    assert any(l.strip().startswith('- run:') and l.endswith('full_run.py --project <name> --again') for l in part)
    assert a_sentence_with(part, 'Without `--again`', 'starts no test', 'whoever can push can have written that record')
    assert a_sentence_with(part, 'S19 does not count a step without it')
    assert a_sentence_with(part, 'still answers `passed`', 'only where that run could share its record')
    assert a_sentence_with(text.split('\n'), 'no closed one without its part `closed`')


@pytest.mark.private
def test_the_changelog_says_what_turns_red():
    """061/FR-003"""
    assert a_sentence_with(between(read(CHANGELOG), '## Unreleased', '## 0.31.0'), 'S19 turns red', 'adding `--again` clears the gap')


def by_hand(repo, **changed):
    """A record nobody ran an entry for, on the tree of HEAD."""
    head, tree = git(repo, 'rev-parse', 'HEAD', 'HEAD^{tree}').split()
    record = {'project': 'shop', 'tree': tree, 'commit': head, 'seconds': 1, 'system': 's', 'time': '2026-01-01T00:00:00Z', 'writer': 'w',
              'ci_run': None, 'entries': [{'entry': e, 'exit': 0, 'version': 'v'} for e in (FIRST, SECOND)], **changed}
    kit_records.add(repo, {k: v for k, v in record.items() if v != 'absent'})
    git(repo, 'push', '-q', 'origin', REF)


def test_061_sc001_a_record_written_by_hand_does_not_stand_in_for_a_run_made_again(fixture):
    """061/FR-002"""
    by_hand(fixture)
    assert run(fixture, do='fail')[0] == 0 and ran(fixture) == 0
    code, out = run(fixture, '--again', do='fail')
    assert code == 1 and ran(fixture) == 1 and f'exit 0: {SECOND}' in out


@pytest.mark.parametrize('change,said', [
    ({'test': [FIRST, 'false || true']}, 'false || true'), ({'later': 1}, 'unknown keys: later'),
    ({'full_run': False, 'later': 1, 'interface': 'no'}, 'interface must be'), (None, 'desk: full_run must be')])
def test_061_sc003_a_manifest_with_a_gap_starts_no_entry(tmp_path, change, said):
    """061/FR-001"""
    projects = [{**entry_of('shop'), **(change or {})}]
    repo = repository(tmp_path, projects + ([] if change else [{**entry_of('desk', 'desk'), 'full_run': 'true'}]))
    code, out = run(repo)
    assert code == 2 and said in out and 'S01' in out and ('unknown keys: later' in out) == ('later' in (change or {})) and not ran(repo) and not records(repo)
    by_hand(repo)
    code, out = run(repo)
    assert code == 0 and 'nothing is run' in out
    assert run(repo, '--again')[0] == 2 and not ran(repo)


@pytest.mark.parametrize('value', ['1', 'refs/notes/francis-kit-tmp/x/sharing@{git}', 'refs/heads/main@{git}',
                                   'refs/notes/francis-kit-tmp/x-1-g{head}@{git}', 'refs/notes/francis-kit-tmp/x-1-g{head}'])
def test_the_variable_of_the_push_set_by_hand_is_an_error(fixture, value):
    """053/FR-002: git's `rev-parse` takes the last two for a commit."""
    value = value.format(git=(fixture / '.git').as_posix(), head=git(fixture, 'rev-parse', 'HEAD'))
    code, out = run(fixture, FRANCIS_KIT_SHARING=value)
    assert code == 2 and 'FRANCIS_KIT_SHARING is set' in out and ran(fixture) == 0


def test_a_record_without_the_address_of_a_ci_run_is_read(fixture):
    """053/FR-003, 053/FR-007"""
    by_hand(fixture, ci_run='absent')
    code, out = check(fixture)
    assert code == 0 and 'shop: passed' in out
    assert run(fixture)[0] == 0


@pytest.mark.parametrize('seconds', [10 ** 15, -1])
def test_a_record_with_a_duration_nobody_can_print_is_no_record(fixture, seconds):
    """053/FR-007"""
    by_hand(fixture, seconds=seconds)
    code, out = check(fixture)
    assert code == 1 and 'shop: could not read' in out


@pytest.mark.parametrize('to', ['', '>&2'])
def test_a_push_that_a_hook_refuses_is_made_once(fixture, tmp_path, to):
    """053/FR-004: a refusal of the project's own hook is not tried again, and what the hook said is shown, wherever it said it."""
    counted = (tmp_path / 'pushes.txt').as_posix()
    pre_push(fixture, tmp_path / 'hooks', f'echo one >> "{counted}"; echo the suite is red {to}; exit 1')
    code, out = run(fixture)
    assert code == 1 and 'the suite is red' in out
    assert Path(counted).read_text(encoding='utf-8').split() == ['one']


def test_a_changed_submodule_that_is_set_to_be_hidden_stops_the_run(fixture, tmp_path):
    """053/FR-005"""
    library = clone(tmp_path / 'remote.git', tmp_path / 'library')
    git(fixture, '-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', library.as_posix(), 'lib')
    git(fixture, 'config', '-f', '.gitmodules', 'submodule.lib.ignore', 'all')
    commit(fixture)
    (fixture / 'lib' / 'README').write_text('edited', encoding='utf-8')
    code, out = run(fixture)
    assert code == 1 and 'nothing was started' in out and not records(fixture)


def test_two_projects_of_one_name_are_not_judged(tmp_path):
    """053/FR-007: a record names its project."""
    repo = repository(tmp_path, [entry_of('shop'), entry_of('shop', root='api')])
    for code, out in (run(repo), check(repo)):
        assert code == 2 and "two projects named 'shop'" in out


def test_a_remote_that_does_not_answer_could_not_be_read(fixture, monkeypatch):
    """053/FR-007"""
    monkeypatch.setattr(kit_records, 'FETCH_SECONDS', 1)
    git(fixture, 'config', 'protocol.ext.allow', 'always')
    git(fixture, 'config', 'remote.origin.url', 'ext::sleep 20')
    began = time.monotonic()
    with pytest.raises(kit_records.Failed, match='did not answer within 1 seconds'):
        kit_records.pull(fixture)
    assert time.monotonic() - began < 15


def test_a_push_refused_while_another_one_holds_the_ref_is_tried_again(fixture, tmp_path, monkeypatch):
    """053/FR-004: the other writer is not first yet, so the records of the remote still look the same."""
    monkeypatch.setattr(kit_records.random, 'random', lambda: 0.7)      # eight short pauses are over before the 3 seconds are
    remote, held = tmp_path / 'remote.git', tmp_path / 'held.txt'
    hook = remote / 'hooks' / 'reference-transaction'
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(f'''#!/bin/sh
[ "$1" = prepared ] && grep -q francis-kit/full-run && [ ! -e "{held.as_posix()}" ] || exit 0
: > "{held.as_posix()}"
sleep 3
'''.encode())
    hook.chmod(0o755)
    other = clone(remote, tmp_path / 'other')
    git(fixture, 'config', 'color.transport', 'always')         # neither the colours nor the columns of git matter
    git(fixture, 'config', 'core.abbrev', '12')
    kit_records.add(fixture, a_record(fixture, 'Ann'))
    kit_records.add(other, a_record(other, 'Bob'))
    first = threading.Thread(target=kit_records.share, args=(other,))
    first.start()
    until = time.monotonic() + 60
    while not held.exists() and time.monotonic() < until:
        time.sleep(0.02)
    kit_records.share(fixture)
    first.join()
    assert held.exists() and {r['writer'] for r in records(remote)} == {'Ann', 'Bob'}


@pytest.mark.skipif(os.name != 'nt', reason='the git that only starts another is one of Windows')
def test_a_git_that_does_not_end_is_stopped_with_what_it_started(fixture, tmp_path, monkeypatch):
    """053/FR-007: found from PowerShell, git is `Git\\cmd\\git.exe`, which starts the git that works."""
    starter = next((p / 'cmd' / 'git.exe' for p in Path(kit_records.kit_programs.git()).resolve().parents
                    if (p / 'cmd' / 'git.exe').is_file()), None)
    if starter is None:
        pytest.skip('this git has no `cmd` directory')
    kit_records.add(fixture, a_record(fixture, 'Ann'))
    kit_records.share(fixture)
    late = tmp_path / 'late.sh'
    late.write_bytes(f'#!/bin/sh\nsleep 4\nexec git-upload-pack "{(tmp_path / "remote.git").as_posix()}"\n'.encode())
    git(fixture, 'config', 'protocol.ext.allow', 'always')
    git(fixture, 'config', 'remote.origin.url', f'ext::sh {late.as_posix()}')
    monkeypatch.setattr(kit_records, 'FETCH_SECONDS', 1)
    monkeypatch.setattr(kit_records.kit_programs, 'git', lambda: str(starter))
    with pytest.raises(kit_records.Failed, match='did not answer within 1 seconds'):
        kit_records.pull(fixture)
    time.sleep(6)
    assert 'francis-kit-tmp' not in git(fixture, 'for-each-ref', '--format=%(refname)')


def test_all_that_a_hook_said_is_shown(fixture, tmp_path):
    """053/FR-004: the reason may stand before a long output."""
    pre_push(fixture, tmp_path / 'hooks', 'echo the fee is wrong >&2; for i in 1 2 3 4 5 6 7 8 9 10 11 12; do echo line $i; done; exit 1')
    code, out = run(fixture)
    assert code == 1 and 'the fee is wrong' in out and 'line 1\n' in out and 'line 12\n' in out


@pytest.mark.parametrize('reason,held', [
    ('failed to update ref', True), ('failed to update refs', True), ("cannot lock ref 'refs/notes/x': is at 1 but expected 2", True),
    ('reference already exists', True), ('pre-receive hook declined', False), ('hook declined', False),
    ('push declined due to repository rule violations', False), ('deny updating a hidden ref', False), ('permission denied', False)])
def test_which_refusal_of_the_remote_is_tried_again(reason, held):
    """053/FR-004: each git has words of its own for a ref another push holds."""
    said = f'To /srv/x.git\n!\t1a2b3c:{kit_records.REF}\t[remote rejected] ({reason})\nerror: failed to push some refs\n'
    assert bool(kit_records.HELD.search(said)) == held
    assert not kit_records.HELD.search(said.replace(kit_records.REF, 'main'))        # what a hook printed of a push of its own


def test_a_push_does_not_wait_for_what_a_hook_left_running(fixture, tmp_path):
    """053/FR-004; HELD reads English, whatever the language of the person"""
    pre_push(fixture, tmp_path / 'hooks', 'echo "language $LANGUAGE"; sleep 40 & exit 1')
    kit_records.add(fixture, a_record(fixture, 'Ann'))
    began = time.monotonic()
    with pytest.raises(kit_records.Failed, match='language en'):
        kit_records.share(fixture)
    assert time.monotonic() - began < 30


@pytest.mark.parametrize('address', ['http://bob:p@ssw0rd@h/x', 'http://bob:ssw0/rd@h/x', 'https://ssw0rd@h/x', 'https://bob:ssw0rd@h/x'])
def test_no_credential_is_shown(address):
    """053/FR-004"""
    said = kit_records.told(subprocess.CompletedProcess([], 1, f'refused by {address} at 12:30'.encode(), b''))
    assert 'ssw0' not in said and said.endswith('://h/x at 12:30')


def test_a_fetch_that_fails_says_all_of_its_reason(fixture, tmp_path):
    """053/FR-004, 053/FR-007: the line that helps is not always the one git ends with."""
    ssh = tmp_path / 'ssh.sh'
    ssh.write_bytes(b'#!/bin/sh\necho "Permission denied (publickey)." >&2\nexit 255\n')
    git(fixture, 'config', 'core.sshCommand', f'sh "{ssh.as_posix()}"')
    git(fixture, 'config', 'remote.origin.url', 'git@example.invalid:o/shop.git')
    with pytest.raises(kit_records.Failed, match='publickey'):
        kit_records.pull(fixture)


def test_what_a_hook_said_is_kept_where_the_remote_is_gone_after_it(fixture, tmp_path):
    """053/FR-004"""
    pre_push(fixture, tmp_path / 'hooks', 'echo the suite is red; git config remote.origin.url nowhere; exit 1')
    kit_records.add(fixture, a_record(fixture, 'Ann'))
    with pytest.raises(kit_records.Failed) as failed:
        kit_records.share(fixture)
    assert 'the suite is red' in str(failed.value) and 'nowhere' in str(failed.value)


def test_a_refusal_is_kept_where_the_next_try_finds_no_remote(fixture, monkeypatch):
    """053/FR-004"""
    kit_records.add(fixture, a_record(fixture, 'Ann'))
    real, pulls = kit_records.pull, []

    def once(repo):
        pulls.append(repo)
        if len(pulls) > 1:
            raise kit_records.Failed('the remote is gone')
        return real(repo)
    monkeypatch.setattr(kit_records, 'pull', once)
    said = f'!\t1a:{kit_records.REF}\t[remote rejected] (failed to update ref)'
    git_of = kit_records.run_git
    monkeypatch.setattr(kit_records, 'run_git', lambda repo, *args, **more: subprocess.CompletedProcess(args, 1, said.encode(), b'')
                        if 'push' in args else git_of(repo, *args, **more))
    with pytest.raises(kit_records.Failed, match='(?s)failed to update ref.*the remote is gone'):
        kit_records.share(fixture)


def test_a_remote_out_of_reach_takes_one_line_of_the_answer(fixture, monkeypatch):
    """053/FR-007: a line of its own would read as the answer of another project."""
    def gone(repo):
        raise kit_records.Failed('denied\n\nother: passed')
    monkeypatch.setattr(release_check.kit_records, 'shared', gone)
    assert release_check.read_records(fixture, 'x') == ([], 'denied / other: passed')


def test_a_hook_that_runs_the_suite_in_a_clone_of_its_own_starts_nothing_there(fixture, tmp_path):
    """053/FR-002"""
    script, other, said = (p.as_posix() for p in (SCRIPTS / 'full_run.py', tmp_path / 'other', tmp_path / 'said.txt'))
    pre_push(fixture, tmp_path / 'hooks', f'(git clone -q . "{other}" && {PYTHON} "{script}" --repo "{other}" --project shop --again) > "{said}" 2>&1')
    code, out = run(fixture)
    assert code == 0 and ran(fixture) == 1, out
    assert 'this is the push that shares a record' in (tmp_path / 'said.txt').read_text(encoding='utf-8')
