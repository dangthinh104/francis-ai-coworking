"""Spec 058 (what a change reaches), in throwaway repositories whose remote is a bare one beside them."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest
import yaml

from test_a_fix_quotes import KIT, STANDARD, a_sentence_with, between, read
from test_full_run import SCRIPTS, clone, commit, environment, git, records

import change_report  # noqa: E402 (test_full_run puts the scripts on the path)
import kit_doctor  # noqa: E402
import kit_records  # noqa: E402

API, WEB, TOOL = (f'mark {n}' for n in ('api', 'web', 'tool'))
READS = [{'test': API, 'paths': ['api']}, {'test': WEB, 'paths': ['web/']}, {'test': TOOL, 'paths': ['./tool']}]
P, N, T = 'passed', 'not reached', 'to run'
# The program every entry starts: it leaves its mark, and fails where the test asks for it.
MARK = '''#!/bin/sh
[ "$1" = --version ] && echo 'mark 1' && exit 0
echo "$1" >> "$RAN"
[ "$DO" != "$1" ]
'''


def project(name='shop', root='.', test=(API, WEB, TOOL), target='main', **keys):
    return {'name': name, 'root': root, 'interface': False, 'test': list(test), 'tracker': {'type': 'none'},
            'release': {'pr_target': target, 'deploy_branches': []}, **keys}


def write(repo, name, text='x\n'):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_bytes(text.encode('utf-8'))


def manifest(repo, *projects):
    write(repo, '.claude/kit.yml', yaml.safe_dump({'version': 2, 'projects': list(projects)}))


def make(tmp_path, *projects, files=('api/a.txt', 'api/b.txt', 'web/w.txt', 'tool/t.txt', 'docs/d.md')):
    """The repository of the success criteria, on a branch `topic` that left `main` with nothing changed."""
    remote = tmp_path / 'remote.git'
    subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(remote)], check=True)
    (tmp_path / 'bin').mkdir()
    write(tmp_path, 'bin/mark', MARK)
    (tmp_path / 'bin' / 'mark').chmod(0o755)
    repo = clone(remote, tmp_path / 'repo')
    git(repo, 'checkout', '-q', '-B', 'main')
    for name in files:
        write(repo, name)
    manifest(repo, *(projects or [project(reads=READS, read_by_none=['docs'])]))
    commit(repo)
    git(repo, 'push', '-q', 'origin', 'main')
    git(repo, 'checkout', '-q', '-b', 'topic')
    return repo


@pytest.fixture
def repo(tmp_path):
    return make(tmp_path)


def full(repo, name='shop', do=''):
    """A full run, with the program of the entries on the PATH."""
    env = environment(repo, do)
    env['PATH'] = str(repo.parent / 'bin') + os.pathsep + env['PATH']
    r = subprocess.run([sys.executable, str(SCRIPTS / 'full_run.py'), '--repo', str(repo), '--project', name],
                       capture_output=True, text=True, encoding='utf-8', env=env)
    assert r.returncode == (1 if do else 0), r.stdout + r.stderr


def report(repo, *args, code=0, **env):
    """The output. The PATH holds no program of an entry, so an answer that needed one would fail (SC-006)."""
    r = subprocess.run([sys.executable, str(SCRIPTS / 'change_report.py'), '--repo', str(repo), *args], capture_output=True,
                       text=True, encoding='utf-8', env=environment(repo, **env))
    assert r.returncode == code, r.stdout + r.stderr
    return r.stdout + r.stderr


def answers(out):
    """The answer of each entry, in the order of the manifest."""
    return re.findall(r'^  (passed|not reached|to run) +mark ', out, re.M)


def beside(out, entry, nth=0):
    """The lines beside the answer of an entry."""
    lines = out.splitlines()
    at = [i for i, line in enumerate(lines) if re.fullmatch(rf'  (?:passed|not reached|to run) +{entry}', line)][nth]
    end = next(i for i in range(at + 1, len(lines)) if not lines[i].startswith('    '))
    return [line.strip() for line in lines[at + 1:end]]


def test_sc001_the_three_answers(repo):
    """058/FR-001, 058/FR-004, 058/FR-005, 058/FR-006, 058/FR-009"""
    out = report(repo)
    assert answers(out) == [T, T, T] and '0 changed file(s), 0 of them not committed' in out
    base = git(repo, 'rev-parse', 'main')
    head = commit(repo, web__w='changed\n')
    out = report(repo)
    assert answers(out) == [N, T, N]
    assert out.splitlines()[0] == (f'change-report: HEAD {head[:10]} against main ({base[:10]}), left at {base[:10]}: '
                                   '1 changed file(s), 0 of them not committed')
    assert beside(out, WEB) == ['changed: web/w']
    git(repo, 'checkout', '-q', 'main')
    full(repo)
    git(repo, 'checkout', '-q', 'topic')
    out = report(repo)
    assert answers(out) == [P, T, P]
    record, = records(repo, name='main')
    assert beside(out, API) == [f"passed: commit {base[:10]}, {record['time']}, on {record['system']}",
                                'left out, since only the item of another entry names them: web/w']


def test_sc002_a_file_nobody_names_reaches_every_entry(tmp_path):
    """058/FR-003"""
    repo = make(tmp_path, project(reads=READS, read_by_none=['docs', '.claude']))
    full(repo)
    write(repo, 'new.txt')
    out = report(repo)
    assert answers(out) == [T, T, T] and '1 changed file(s), 1 of them not committed' in out
    (repo / 'new.txt').unlink()
    assert answers(report(repo)) == [P, P, P]
    write(repo, '.claude/kit.yml', read(repo / '.claude' / 'kit.yml') + '# a word\n')
    assert answers(report(repo)) == [T, T, T]
    git(repo, 'checkout', '-q', '.')
    write(repo, 'docs/d.md', 'changed\n')
    assert answers(report(repo)) == [P, P, P]
    git(repo, 'update-ref', '-d', 'refs/notes/francis-kit/full-run')
    assert answers(report(repo, '--offline')) == [N, N, N]
    named = [{'test': API, 'paths': ['api', 'docs/d.md']}, *READS[1:]]
    git(repo, 'checkout', '-q', 'main', '--', '.')
    manifest(repo, project(reads=named, read_by_none=['docs', '.claude']))
    commit(repo)
    git(repo, 'push', '-q', 'origin', 'topic:main')
    write(repo, 'docs/d.md', 'changed\n')
    assert answers(report(repo, '--offline')) == [T, N, N]


def edit(repo):
    write(repo, 'api/a.txt', 'changed\n')


def new(repo):
    write(repo, 'api/new.txt')


def gone(repo):
    (repo / 'api' / 'a.txt').unlink()


def moved(repo):
    (repo / 'api' / 'a.txt').rename(repo / 'docs' / 'a.txt')


@pytest.mark.parametrize('change', [edit, new, gone, moved])
def test_sc003_every_kind_of_change_is_seen(repo, change):
    """058/FR-003, 058/FR-004"""
    full(repo)
    change(repo)
    assert answers(report(repo)) == [T, P, P]
    commit(repo)
    assert answers(report(repo)) == [T, P, P]
    git(repo, 'reset', '-q', '--hard', 'main')
    assert answers(report(repo)) == [P, P, P]


def test_sc003_the_longest_path_decides(tmp_path):
    """058/FR-003"""
    repo = make(tmp_path, project(reads=READS, read_by_none=['docs', 'api/notes']), files=('api/a', 'api/notes/n', 'web/w', 'tool/t', 'docs/d'))
    full(repo)
    write(repo, 'api/notes/n', 'changed\n')
    assert answers(report(repo)) == [P, P, P]
    write(repo, 'api/notes2', 'changed\n')
    assert answers(report(repo)) == [T, P, P]


def test_sc003_a_change_inside_a_submodule(repo, tmp_path):
    """058/FR-003"""
    inner = tmp_path / 'inner'
    subprocess.run(['git', 'init', '-q', '-b', 'main', str(inner)], check=True)
    for key, value in (('user.name', 'Ann'), ('user.email', 'ann@example.invalid')):
        git(inner, 'config', key, value)
    commit(inner, inside='x\n')
    git(repo, '-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', inner.as_posix(), 'api/sub')
    commit(repo)
    full(repo)
    assert answers(report(repo)) == [P, P, P]
    index = repo / '.git' / 'modules' / 'api' / 'sub' / 'index'
    os.utime(repo / 'api' / 'sub' / 'inside', (1, 1))
    before = index.read_bytes()
    assert answers(report(repo)) == [P, P, P] and index.read_bytes() == before
    write(repo, 'api/sub/inside', 'changed\n')
    out = report(repo)
    assert answers(out) == [T, P, P] and beside(out, API)[0].endswith('api/sub')
    git(repo / 'api' / 'sub', 'checkout', '-q', '.')
    assert answers(report(repo)) == [P, P, P]
    git(repo, 'config', 'status.showUntrackedFiles', 'no')          # as a person may have it for every repository
    git(repo / 'api' / 'sub', 'config', 'status.showUntrackedFiles', 'no')
    write(repo, 'api/sub/more')
    assert answers(report(repo)) == [T, P, P]
    git(repo, 'rm', '-q', '--cached', 'api/sub')
    assert answers(report(repo)) == [T, P, P], 'what is in the folder counts, not what the index says of it'
    git(repo / 'api' / 'sub', 'clean', '-q', '-f')
    assert answers(report(repo)) == [P, P, P]


def test_a_sparse_checkout_inside_a_submodule(repo, tmp_path):
    """058/FR-003: a file outside its cone that is on the disk with other content."""
    inner = tmp_path / 'inner'
    subprocess.run(['git', 'init', '-q', '-b', 'main', str(inner)], check=True)
    for key, value in (('user.name', 'Ann'), ('user.email', 'ann@example.invalid')):
        git(inner, 'config', key, value)
    commit(inner, in__x='x\n', out__y='y\n')
    git(repo, '-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', inner.as_posix(), 'api/sub')
    commit(repo)
    full(repo)
    git(repo / 'api' / 'sub', 'sparse-checkout', 'set', '--cone', 'in')
    assert answers(report(repo)) == [P, P, P]
    write(repo, 'api/sub/out/y', 'changed\n')
    assert answers(report(repo)) == [T, P, P]


@pytest.mark.parametrize('mark', ['--skip-worktree', '--assume-unchanged'])
@pytest.mark.parametrize('change', [edit, gone])
def test_a_file_git_was_told_not_to_look_at_is_read(repo, mark, change):
    """058/FR-003"""
    full(repo)
    git(repo, 'update-index', mark, 'api/a.txt')
    assert answers(report(repo)) == [P, P, P]
    change(repo)
    assert git(repo, 'status', '--porcelain') == '' and answers(report(repo)) == [T, P, P]


def test_a_sparse_checkout(repo):
    """058/FR-003: what was left out is as it was, and what is on the disk is read."""
    full(repo)
    git(repo, 'sparse-checkout', 'set', '--cone', 'web', '.claude')
    assert not (repo / 'api').exists() and answers(report(repo)) == [P, P, P]
    write(repo, 'api/new.txt')
    assert answers(report(repo)) == [T, P, P]
    (repo / 'api' / 'new.txt').unlink()
    write(repo, 'api/a.txt', 'changed\n')
    write(repo, 'web/w.txt', 'changed\n')
    assert answers(report(repo)) == [T, T, P]


def test_a_file_git_cannot_read_counts_as_changed(repo):
    """058/FR-003: `git add` fails on a repository without a commit, and the rest is still answered."""
    full(repo)
    subprocess.run(['git', 'init', '-q', str(repo / 'api' / 'empty')], check=True)
    out = report(repo)
    assert answers(out) == [T, P, P] and beside(out, API)[0] == 'changed: api/empty'


@pytest.mark.skipif(os.name != 'nt' and os.geteuid() == 0, reason='root may open everything')
def test_a_file_or_a_folder_nobody_may_open_counts_as_changed(repo, tmp_path):
    """058/FR-003: no answer of the others is lost."""
    full(repo)
    write(repo, 'tool/held.txt')
    if os.name == 'nt':
        import _winapi
        import ctypes
        ctypes.windll.kernel32.CreateFileW.restype = ctypes.c_void_p
        held = ctypes.windll.kernel32.CreateFileW(str(repo / 'tool' / 'held.txt'), 0x80000000, 0, None, 3, 0x80, None)
        assert answers(report(repo)) == [P, P, T]
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(held))
        (tmp_path / 'target').mkdir()
        _winapi.CreateJunction(str(tmp_path / 'target'), str(repo / 'api' / 'closed'))
        (tmp_path / 'target').rmdir()
    else:
        (repo / 'tool' / 'held.txt').chmod(0)
        assert answers(report(repo)) == [P, P, T]
        (repo / 'api' / 'closed').mkdir(mode=0)
    (repo / 'tool' / 'held.txt').unlink()
    out = report(repo)
    assert answers(out) == [T, P, P] and beside(out, API)[0] == 'changed: api/closed'


def test_a_marked_file_whose_name_is_not_utf_8(repo):
    """058/FR-011: made in the index alone, since not every system can hold it. It is not on the disk, so it is gone."""
    blob = git(repo, 'rev-parse', 'HEAD:api/a.txt')
    name = b'api/caf\xe9.txt'
    for args, given in ((['--index-info'], f'100644 {blob}\t'.encode() + name), (['--skip-worktree', '--stdin'], name)):
        subprocess.run(['git', 'update-index', '-z', *args], cwd=repo, input=given + b'\0', check=True)
        git(repo, 'commit', '-q', '--allow-empty', '-m', 'work')
    full(repo)
    assert answers(report(repo)) == [T, P, P]
    assert change_report.shown('api/caf\udce9.txt\n') == r'api/caf\xe9.txt\n'


def test_what_the_person_has_set_is_not_started_or_written(repo, tmp_path):
    """058/FR-011"""
    hooks = tmp_path / 'hooks'
    write(tmp_path, 'hooks/post-index-change', '#!/bin/sh\necho ran >> "$RAN"\n')
    (hooks / 'post-index-change').chmod(0o755)
    git(repo, 'config', 'core.hooksPath', hooks.as_posix())
    git(repo, 'config', 'core.splitIndex', 'true')
    git(repo, 'fetch', '-q', 'origin', 'main')
    log = tmp_path / 'ran.txt'
    log.unlink(missing_ok=True)
    before = (repo / '.git' / 'FETCH_HEAD').read_bytes(), sorted(p.name for p in (repo / '.git').glob('sharedindex*'))
    write(repo, 'api/a.txt', 'changed\n')
    assert answers(report(repo)) == [T, N, N]
    assert not log.exists()
    assert ((repo / '.git' / 'FETCH_HEAD').read_bytes(), sorted(p.name for p in (repo / '.git').glob('sharedindex*'))) == before


def test_the_newest_record_and_a_failure_beside_a_pass(repo):
    """058/FR-005"""
    full(repo)
    commit(repo, docs__d='1\n')
    full(repo, do='api')
    commit(repo, docs__d='2\n')
    full(repo)
    third = git(repo, 'rev-parse', 'HEAD')
    commit(repo, docs__d='3\n')
    notes = {name: records(repo, name=name)[0] for name in ('HEAD~3', 'HEAD~2', 'HEAD~1')}
    git(repo, 'notes', '--ref=refs/notes/francis-kit/full-run', 'remove', *(git(repo, 'rev-parse', f'{n}^{{tree}}') for n in notes))
    for n, (name, record) in enumerate(notes.items()):          # three runs within one second have one time
        git(repo, 'notes', '--ref=refs/notes/francis-kit/full-run', 'add', '-m', json.dumps({**record, 'time': f'2026-01-0{n + 1}T00:00:00Z'}),
            git(repo, 'rev-parse', f'{name}^{{tree}}'))
    passed, failed, left_out = beside(report(repo, '--offline'), API)
    assert passed.startswith(f'passed: commit {third[:10]}, 2026-01-03T')
    assert failed.startswith('failed on the same files: commit ') and '2026-01-02T' in failed
    assert left_out == 'left out by read_by_none: docs/d'


def test_a_record_cannot_write_a_line_of_its_own(repo):
    """058/FR-005, 059/FR-001: whoever can push can write a record."""
    full(repo)
    record, = records(repo)
    for time in ('2027-01-01\nkit-gate: passed', '2027\ud800'):
        text = json.dumps({**record, 'time': time, 'system': 'x\nkit-gate: y', 'commit': 'c\nkit-gate'})
        git(repo, 'notes', '--ref=refs/notes/francis-kit/full-run', 'add', '-f', '-m', text, 'HEAD^{tree}')
        bad = json.dumps({**json.loads(text), 'entries': [{**e, 'exit': 1} for e in record['entries']]})
        git(repo, 'notes', '--ref=refs/notes/francis-kit/full-run', 'append', '-m', bad, 'HEAD^{tree}')
        for out in (report(repo, '--offline'), report(repo, '--offline', '--short')):
            assert answers(out) == [P, P, P] and not re.search('^kit-gate', out, re.M) and out.count('failed on the same files') == 3


def test_a_partial_clone(repo, tmp_path):
    """058/FR-004, 058/FR-010: the records come whole, and without the network nothing is fetched."""
    commit(repo, web__w='changed\n')
    full(repo)
    git(repo, 'push', '-q', 'origin', 'topic')
    git(tmp_path / 'remote.git', 'config', 'uploadpack.allowFilter', 'true')
    for kind, unknown in (('blob:none', [N, T, N]), ('tree:0', [T, T, T])):     # in the second the content of the fork is not here
        part, without = (tmp_path / (name + kind.replace(':', '-')) for name in ('', 'without-'))
        for to in (part, without):
            subprocess.run(['git', 'clone', '-q', f'--filter={kind}', '-b', 'topic', (tmp_path / 'remote.git').as_uri(), str(to)], check=True)
        assert answers(report(part, '--offline')) == unknown
        kit_records.pull(part)
        assert answers(report(part, '--offline')) == [P, P, P]
        git(without, 'fetch', '-q', 'origin', 'refs/notes/francis-kit/*:refs/notes/francis-kit/*')
        assert answers(report(without, '--offline')) == unknown, 'the ref is here and the record is not'
        assert answers(report(without)) == [P, P, P]
    git(repo, 'checkout', '-q', '-b', 'kept', 'topic')
    commit(repo, web__w='of a branch nobody pushed\n')
    full(repo)
    write(tmp_path / 'blob-none', 'web/w.txt', 'changed\n')
    assert answers(report(tmp_path / 'blob-none')) == [P, T, P]
    assert not started(tmp_path / 'blob-none', '--offline') & REMOTE, 'a content that is not here is asked for'
    part = tmp_path / 'some'                    # one note is here, the other is not and cannot be fetched
    subprocess.run(['git', 'clone', '-q', '--filter=blob:none', '-b', 'topic', (tmp_path / 'remote.git').as_uri(), str(part)], check=True)
    git(part, 'fetch', '-q', 'origin', 'refs/notes/francis-kit/*:refs/notes/francis-kit/*')
    notes = dict(reversed(line.split()) for line in git(part, 'notes', '--ref=refs/notes/francis-kit/full-run', 'list').splitlines())
    assert len(notes) == 2
    git(part, 'cat-file', 'blob', notes[git(part, 'rev-parse', 'topic^{tree}')])
    git(part, 'remote', 'set-url', 'origin', (tmp_path / 'nowhere').as_uri())
    out = report(part)
    assert answers(out) == [P, P, P] and 'could not be read' in out


def test_the_base_is_a_branch_before_a_tag(repo):
    """058/FR-009"""
    git(repo, 'branch', 'rel')
    commit(repo, web__w='changed\n')
    git(repo, 'tag', 'rel')
    assert answers(report(repo, '--base', 'rel')) == [N, T, N]


def test_sc004_without_the_keys_every_change_reaches_every_entry(tmp_path):
    """058/FR-003, 058/FR-004"""
    repo = make(tmp_path, project())
    full(repo)
    assert answers(report(repo)) == [P, P, P]
    write(repo, 'docs/d.md', 'changed\n')
    assert answers(report(repo)) == [T, T, T]


def test_sc005_a_failure_is_told_and_is_no_pass(repo):
    """058/FR-004, 058/FR-005"""
    full(repo, do='web')
    out = report(repo)
    assert answers(out) == [P, T, P]
    commit(repo, docs__d='changed\n')
    out = report(repo)
    assert answers(out) == [P, N, P]
    assert [line for line in beside(out, WEB) if line.startswith('failed on the same files: commit ')]
    assert 'failed' not in ' '.join(beside(out, API))
    assert f"(it failed on the same files, {records(repo, name='HEAD~1')[0]['time']}; " in report(repo, '--short')
    write(repo, 'web/w.txt', 'changed\n')
    assert 'failed' not in report(repo)


def test_sc006_the_report_starts_no_entry_and_changes_nothing(repo):
    """058/FR-011"""
    write(repo, 'api/a.txt', 'staged\n')
    git(repo, 'add', '-A')
    write(repo, 'api/a.txt', 'more\n')
    write(repo, 'new.txt')

    def state():
        objects = sorted(p.name for p in (repo / '.git' / 'objects').rglob('*'))
        return git(repo, 'rev-parse', 'HEAD'), (repo / '.git' / 'index').read_bytes(), objects, git(repo, 'status', '--porcelain')
    before = state()
    assert answers(report(repo)) == [T, T, T]
    assert state() == before and not (repo.parent / 'ran.txt').exists()


def two(tmp_path, target='main'):
    """Two projects that have one entry in the same words, each with an item."""
    return make(tmp_path, *(project(n, n, [API], t, reads=[{'test': API, 'paths': [n]}]) for n, t in (('one', 'main'), ('two', target))),
                files=('one/f', 'two/f'))


def test_sc007_a_file_only_another_entry_names_is_shown(tmp_path):
    """058/FR-003, 058/FR-006"""
    repo = two(tmp_path)
    git(repo, 'checkout', '-q', 'main')
    full(repo, 'one')
    for n in range(7):
        write(repo, f'two/{n}')
    left_out = 'left out, since only the item of another entry names them: two/0, two/1, two/2, two/3, two/4, and 2 more'
    git(repo, 'update-ref', '-d', 'refs/notes/francis-kit/full-run')
    out = report(repo, '--offline')
    assert answers(out) == [N, T] and beside(out, API) == [left_out]
    assert beside(out, API, 1) == ['changed: two/0, two/1, two/2, two/3, two/4, and 2 more']
    commit(repo)
    git(repo, 'push', '-q', 'origin', 'main')
    git(repo, 'checkout', '-q', '-b', 'later')
    out = report(repo)
    assert answers(out) == [P, T] and beside(out, API)[1:] == [left_out]
    assert '7 file(s) changed since that pass, left out: another entry names them' in report(repo, '--short')


def in_short(repo, entry, *args):
    """What the short form says of an entry behind its words."""
    line, = [x for x in report(repo, '--short', *args).splitlines() if re.match(rf'  (passed|not reached|to run) +{entry}(?: \(|$)', x)]
    return line.split(entry, 1)[1].strip()


def forget(repo):
    git(repo, 'update-ref', '-d', 'refs/notes/francis-kit/full-run')


def test_060_sc001_a_file_left_out_by_read_by_none_is_shown(repo):
    """058/FR-006"""
    full(repo)
    write(repo, 'docs/d.md', 'changed\n')
    out = report(repo)
    assert answers(out) == [P, P, P]
    for entry in (API, WEB, TOOL):
        assert beside(out, entry)[1:] == ['left out by read_by_none: docs/d.md']
    forget(repo)
    out = report(repo, '--offline')
    assert answers(out) == [N, N, N]
    for entry in (API, WEB, TOOL):
        assert beside(out, entry) == ['left out by read_by_none: docs/d.md']


def test_060_sc002_the_first_five_and_the_number_of_the_others(repo):
    """058/FR-006"""
    for n in range(7):
        write(repo, f'docs/{n}')
    out = report(repo)
    for entry in (API, WEB, TOOL):
        assert beside(out, entry) == ['left out by read_by_none: docs/0, docs/1, docs/2, docs/3, docs/4, and 2 more']
        assert in_short(repo, entry) == '(7 changed file(s), left out by read_by_none)'


def test_060_sc003_the_two_kinds_are_told_apart(repo):
    """058/FR-006, 059/FR-002"""
    full(repo)
    write(repo, 'docs/d.md', 'changed\n')
    write(repo, 'web/w.txt', 'changed\n')
    other, nobody = 'left out: another entry names them', 'left out by read_by_none'
    out = report(repo)
    assert answers(out) == [P, T, P]
    assert beside(out, API)[1:] == ['left out, since only the item of another entry names them: web/w.txt',
                                    'left out by read_by_none: docs/d.md']
    assert beside(out, WEB) == ['changed: web/w.txt']
    since = '1 file(s) changed since that pass'
    assert in_short(repo, API).endswith(f'; {since}, {other}; {since}, {nobody})')
    assert in_short(repo, WEB) == ''
    forget(repo)
    assert in_short(repo, API, '--offline') == f'(1 changed file(s), {other}; 1 changed file(s), {nobody})'


def test_060_sc004_what_changed_on_the_base_since_the_pass_is_shown(repo):
    """058/FR-006: no part of the change, so it stands beside `passed` alone."""
    git(repo, 'checkout', '-q', 'main')
    full(repo)
    commit(repo, docs__d='changed\n')
    git(repo, 'push', '-q', 'origin', 'main')
    git(repo, 'checkout', '-q', '-b', 'later')
    commit(repo, web__w='changed\n')
    out = report(repo)
    assert answers(out) == [P, T, P] and '1 changed file(s), 0 of them' in out
    for entry in (API, TOOL):
        assert beside(out, entry)[1:] == ['left out, since only the item of another entry names them: web/w',
                                          'left out by read_by_none: docs/d']


def test_060_what_the_pass_already_held_is_not_left_out(repo):
    """058/FR-006: beside `passed` stands what differs from the content that passed, whatever the base is."""
    commit(repo, docs__d='changed\n')
    full(repo)
    out = report(repo)
    assert answers(out) == [P, P, P] and '1 changed file(s), 0 of them' in out and 'left out' not in out
    write(repo, 'docs/d.md', 'changed\n')
    out = report(repo, '--base', 'nowhere')
    assert answers(out) == [P, P, P]
    for entry in (API, WEB, TOOL):
        assert beside(out, entry)[1:] == ['left out by read_by_none: docs/d.md']


def test_060_sc005_the_short_form_says_how_old_a_pass_is(repo):
    """059/FR-002"""
    full(repo)
    passed, = records(repo)
    of_pass = f"{passed['time']}, on {passed['system']}"
    assert f'commit {passed["commit"][:10]}, {of_pass}' in beside(report(repo), API)[0]
    assert in_short(repo, API) == f'({of_pass})'
    write(repo, 'web/w.txt', 'changed\n')
    assert in_short(repo, WEB) == ''
    forget(repo)
    assert passed['time'] not in report(repo, '--short', '--offline')
    commit(repo)
    full(repo, do='web')
    failed, = records(repo)
    assert in_short(repo, WEB, '--offline') == f"(it failed on the same files, {failed['time']})"
    later = {**passed, 'time': '2099-01-01T00:00:00Z', 'tree': failed['tree']}
    git(repo, 'notes', '--ref=refs/notes/francis-kit/full-run', 'append', '-m', json.dumps(later), 'HEAD^{tree}')
    assert in_short(repo, WEB, '--offline') == (f"(2099-01-01T00:00:00Z, on {passed['system']}; "
                                                f"it failed on the same files, {failed['time']})")


def test_060_sc006_nothing_left_out_and_the_key_is_not_spoken_of(repo):
    """058/FR-006, 059/FR-002"""
    full(repo)
    write(repo, 'web/w.txt', 'changed\n')
    assert 'read_by_none' not in report(repo) + report(repo, '--short')


def test_060_sc007_the_page_starts_a_project_with_reads_alone():
    """060/FR-001"""
    text = between(read(KIT / 'references' / 'full-run.md'), '## The report on a change', '## ')
    example, = [yaml.safe_load(block) for block in re.findall(r'```yaml\n(.*?)```', '\n'.join(text), re.S)]
    assert 'reads' in example and 'read_by_none' not in example
    assert a_sentence_with(text, '`read_by_none: [docs]`')
    assert a_sentence_with(text, 'Start with `reads` alone')
    assert a_sentence_with(text, 'no item names', 'counts for every entry', 'a run of them all')
    assert a_sentence_with(text, '`read_by_none` only after', 'the tests', 'the scripts they call', 'no use of it')
    assert a_sentence_with(text, 'Once an entry reads a file there', 'the answer for that entry can be wrong')
    assert a_sentence_with(text, 'left out by `read_by_none`', '`passed` and `not reached`', 'the first five', 'look at them')


def test_the_command_of_the_page_names_every_file_left_out(repo):
    """058/FR-006: the report names five of them, and a moved file counts at both places."""
    full(repo)
    passed, = records(repo)
    git(repo, 'mv', 'docs/d.md', 'docs/e.md')
    assert beside(report(repo), API)[1:] == ['left out by read_by_none: docs/d.md, docs/e.md']
    command, = re.findall(r'`git (diff [^`]*)`', read(KIT / 'references' / 'full-run.md'))
    assert git(repo, *command.split(), passed['commit']).split() == ['docs/d.md', 'docs/e.md']


def test_sc007_each_project_against_its_own_base(tmp_path):
    """058/FR-009"""
    repo = two(tmp_path, 'dev')
    git(repo, 'push', '-q', 'origin', 'main:dev')
    commit(repo, one__f='changed\n')
    git(repo, 'push', '-q', 'origin', 'topic:main')
    out = report(repo)
    assert answers(out) == [T, N]
    first, second = out.splitlines()[:2]
    assert 'against main (' in first and ': 0 changed file(s)' in first
    assert 'against dev (' in second and ': 1 changed file(s)' in second
    assert 'project one (against main)' in out and 'project two (against dev)' in out
    out = report(repo, '--base', 'dev')
    assert answers(out) == [T, N] and 'against main' not in out


GAPS = {
    'the project has no `test` entry': {'reads': [{'test': 'mark none', 'paths': ['api']}]},
    'an earlier item names': {'reads': [READS[0], READS[0]]},
    'at least one path': {'reads': [{'test': API, 'paths': []}]},
    'is the whole repository': {'read_by_none': ['api/..']},
    'must be a path from the top of the repository': {'reads': [{'test': API, 'paths': ['../else']}]},
    'git tracks nothing at': {'reads': [{'test': API, 'paths': ['api/none']}]},
    'stands in both reads and read_by_none': {'reads': READS, 'read_by_none': ['api/']},
    'must hold `test`': {'reads': [{'test': API, 'path': ['api']}]},
    'reads must be a list': {'reads': {'test': API}},
    'read_by_none must be a list': {'read_by_none': 'docs'},
    'is not a path': {'read_by_none': [3]},
}


@pytest.mark.parametrize('said', GAPS)
def test_sc008_a_gap_of_the_keys_is_named_and_stops_the_report(repo, said):
    """058/FR-002, 058/FR-011"""
    manifest(repo, project(**GAPS[said]))
    gap, = kit_doctor.check_manifest(*kit_doctor.load_manifest(repo)[:2], repo)
    assert gap.startswith('shop: ') and said in gap
    assert f'change-report: no report: S01 (the manifest) reports a gap: {gap}' in report(repo, code=2)


def test_sc008_an_absolute_path_leads_out(repo):
    """058/FR-002"""
    for path in ('/api', 'C:/api', '..', 'api\\a.txt'):
        manifest(repo, project(read_by_none=[path]))
        gap, = kit_doctor.check_manifest(*kit_doctor.load_manifest(repo)[:2], repo)
        assert 'must be a path from the top of the repository' in gap


def test_sc009_a_project_that_is_off_is_recorded_and_not_asked_about(repo):
    """053/FR-002 as 058 has it"""
    def release():
        r = subprocess.run([sys.executable, str(SCRIPTS / 'release_check.py'), '--repo', str(repo), 'HEAD'], capture_output=True, text=True,
                           encoding='utf-8', env=environment(repo))
        return r.returncode, r.stdout + r.stderr
    before = release()
    full(repo)
    assert answers(report(repo)) == [P, P, P] and release() == before and before[0] == 1


def test_sc010_what_the_clone_does_not_have(repo, tmp_path):
    """058/FR-004, 058/FR-009, 058/FR-010"""
    commit(repo, web__w='changed\n')
    git(repo, 'push', '-q', 'origin', 'topic')
    other = tmp_path / 'single'
    subprocess.run(['git', 'clone', '-q', '--single-branch', '-b', 'topic', str(tmp_path / 'remote.git'), str(other)], check=True)
    git(other, 'branch', 'main')           # a branch of one's own is not the base `origin` last gave
    out = report(other)
    assert answers(out) == [T, T, T] and 'the base main is not in this clone, so what changed is not known' in out
    assert 'features reached: not known' in out
    full(repo)
    assert answers(report(other)) == [P, P, P]
    git(repo, 'remote', 'set-url', 'origin', (tmp_path / 'nowhere').as_posix())
    out = report(repo)
    assert answers(out) == [P, P, P] and 'the records of `origin` could not be read' in out


def started(repo, *args):
    """The commands of git the report started."""
    log = repo.parent / 'trace'
    log.unlink(missing_ok=True)
    report(repo, *args, GIT_TRACE=str(log))
    return set(re.findall(r'(?:built-in: git|exec: git|run_command:.*?git) ([a-z-]+)', log.read_text(encoding='utf-8', errors='replace')))


REMOTE = {'fetch', 'fetch-pack', 'upload-pack', 'ls-remote', 'pull', 'clone', 'push'}


def test_sc010_without_the_network_no_program_uses_it(repo):
    """058/FR-010"""
    assert started(repo) & REMOTE, 'the trace shows a fetch'
    offline = started(repo, '--offline')
    assert 'merge-base' in offline and not offline & REMOTE


def test_sc011_the_features_a_change_reaches(tmp_path):
    """058/FR-007"""
    files = ('api/a', 'web/deep/w.js', 'web/x', 'tool/t', 'docs/d', 'specs/003-pay/spec.md', 'specs/005-mail/spec.md', 'specs/006-off/spec.md')
    repo = make(tmp_path, project(reads=READS, read_by_none=['docs']), files=files)
    write(repo, 'specs/005-mail/tasks.md', '- [x] T001 the page (`deep/w.js:12`)\n')
    write(repo, 'specs/006-off/plan.md', 'It leaves `web/none.js` and api/b alone, and 003/FR-001 is of another.\n')
    commit(repo)
    git(repo, 'push', '-q', 'origin', 'topic:main')
    write(repo, 'api/a', '# 003/FR-001, 1003/FR-001, 006/FR-1\n')
    write(repo, 'web/deep/w.js', 'changed\n')
    write(repo, 'web/x', 'changed\n')
    out = report(repo)
    assert 'features reached: at least 2: 003-pay, 005-mail\n  1 changed file(s) lead to no feature\n' in out
    assert 'features reached: at least 2\n' in report(repo, '--short')
    git(repo, 'checkout', '-q', '.')
    odd = ('web/app/[id]/page.tsx', 'web/app/(g)/layout.tsx', 'web/my file.ts', 'docs/d')
    write(repo, 'specs/006-off/plan.md', f'{odd[0]}:12, `./{odd[1]}` and "{odd[2]}", [the page](../../docs/d#top).\n')
    commit(repo)
    git(repo, 'push', '-q', 'origin', 'topic:main')
    for name in odd:
        write(repo, name, 'changed\n')
    assert 'at least 1: 006-off\n  0 changed file(s) lead to no feature\n' in report(repo)
    git(repo, 'reset', '-q', '--hard')
    git(repo, 'clean', '-q', '-f', '-d')
    write(repo, 'api/a', '# 003/SC-001\n')
    commit(repo)
    git(repo, 'push', '-q', 'origin', 'topic:main')
    (repo / 'api' / 'a').unlink()
    assert 'at least 1: 003-pay' in report(repo), 'a file that is gone cited it'


@pytest.mark.parametrize('name, text, there', [
    ('web/[id].tsx', 'see web/[id].tsx.', True), ('web/[id].tsx', '`web/[id].tsx.snap`', False), ('web/[id].tsx', '`web/[id].tsx:3-9`', True),
    ('web/[id].tsx', '[it](../../web/[id].tsx#top)', True), ('web/[id].tsx', 'old-web/[id].tsx', False),
    ('web/my file', '`web/my file.ts`', False), ('web/my file', '(web/my file)', True), ('Report 1.pdf', 'the Final Report 1.pdf', False),
    ('Report 1.pdf', '"Report 1.pdf"', True)])
def test_a_name_of_several_words_is_found_whole_or_not_at_all(name, text, there):
    """058/FR-007: a feature too many is as wrong as one too few."""
    assert bool(change_report.as_written(name).search(text)) == there


def test_sc012_the_last_full_run(repo, tmp_path):
    """058/FR-008"""
    assert 'last full run that passed: none is known\n' in report(repo)
    full(repo)
    at = git(repo, 'rev-parse', 'HEAD')
    commit(repo, api__a='1\n')
    full(repo, do='web')
    commit(repo, api__a='2\n')
    record, = records(repo, name=at)
    assert f"last full run that passed: commit {at[:10]}, {record['time']}, 2 commit(s) ago\n" in report(repo)
    git(repo, 'push', '-q', 'origin', 'topic')
    shallow = tmp_path / 'shallow'
    subprocess.run(['git', 'clone', '-q', '--depth', '1', '--no-single-branch', '-b', 'topic', (tmp_path / 'remote.git').as_uri(), str(shallow)], check=True)
    assert 'none is known, and the history of this clone is cut' in report(shallow)


def test_sc012_the_nearest_run_and_the_newest_of_two_as_near():
    """058/FR-008: the history  top - (a, b), a - root, b - root, each with a content of its own."""
    listed = [('top', 't0'), ('a', 't1'), ('b', 't2'), ('root', 't3')]
    history = listed, {'top': ['a', 'b'], 'a': ['root'], 'b': ['root'], 'root': []}

    def run(tree, time):
        return {'tree': tree, 'time': time, 'entries': [{'exit': 0}], 'commit': 'elsewhere'}
    assert change_report.last_full_run(history, [run('t3', '9')])[1] == 3
    longer = [('top', 't0'), ('b', 't2'), ('a', 't1'), ('a2', 't4'), ('root', 't3')], {
        'top': ['a', 'b'], 'b': ['root'], 'a': ['a2'], 'a2': ['root'], 'root': []}
    found, after = change_report.last_full_run(longer, [run('t2', '9'), run('t1', '4')])
    assert (found['commit'], after) == ('a', 2), 'b is listed first and newer, and 3 commits are not in its history'
    for older, newer in (('t1', 't2'), ('t2', 't1')):
        found, after = change_report.last_full_run(history, [run(newer, '5'), run(older, '4'), run('t3', '3')])
        assert (found['tree'], found['commit'], after) == (newer, {'t1': 'a', 't2': 'b'}[newer], 2)


def test_sc013_without_the_keys_nothing_is_asked_of_git(repo, monkeypatch):
    """058/FR-001"""
    manifest(repo, project())
    monkeypatch.setattr(kit_doctor, 'tracked_paths', None)
    assert kit_doctor.check_manifest(*kit_doctor.load_manifest(repo)[:2], repo) == []


def test_a_content_this_clone_lacks_in_part_counts_as_not_there(repo):
    """058/FR-004: a directory of the record's content is gone."""
    full(repo)
    commit(repo, web__w='changed\n')
    assert answers(report(repo)) == [P, T, P]
    lost = git(repo, 'rev-parse', 'main:web')
    path = repo / '.git' / 'objects' / lost[:2] / lost[2:]
    path.chmod(0o644)
    path.unlink()
    out = report(repo, '--offline')
    assert answers(out) == [T, T, T] and 'is not whole in this clone' in out


def test_the_comparison_answers_as_git_does(repo, tmp_path, monkeypatch):
    """058/FR-003: a file that became a directory and back, a mode, an empty content."""
    write(repo, 'api/x/y/z')
    first = commit(repo)
    shutil.rmtree(repo / 'api' / 'x')
    write(repo, 'api/x', 'a file now\n')
    git(repo, 'update-index', '--chmod=+x', 'tool/t.txt')
    commit(repo)
    monkeypatch.setenv('GIT_OPTIONAL_LOCKS', '0')
    (tmp_path / 'room').mkdir()
    now = change_report.Now(repo, tmp_path / 'room')
    empty = subprocess.run(['git', 'hash-object', '-t', 'tree', '-w', '--stdin'], cwd=repo, input=b'', capture_output=True,
                           check=True).stdout.decode().strip()
    for tree in (git(repo, 'rev-parse', f'{first}^{{tree}}'), git(repo, 'rev-parse', 'main^{tree}'), empty):
        told = git(repo, 'diff-tree', '-r', '--name-only', '--no-renames', tree, now.tree).splitlines()
        assert told and now.differing(tree) == set(told)


# The texts (058/SC-014).

def test_the_page_says_how_the_keys_are_written():
    """058/FR-012"""
    page = read(KIT / 'references' / 'full-run.md')
    text = between(page, '## The report on a change', '## ')
    for words in (('A path is a file or a directory from the top of the git repository',),
                  ('An item lists every path the entry reads', 'also one that the item of another entry names', 'a file it reads as data',
                   'a specification, a document, a source it checks as text', 'the sources of what another entry builds'),
                  ('Leave an entry out of `reads` when it is not known for sure',),
                  ('does not see a file git ignores',),
                  ('no reason to leave a test out', 'of a pull request or of a release')):
        assert a_sentence_with(text, *words), words
    assert 'nothing here applies' not in page
    assert a_sentence_with(page.split('\n'), 'The run command, its records and the report on a change hold for every project, on or off')
    assert a_sentence_with(page.split('\n'), 'A project that is off', 'does not count on S19')


def test_the_example_of_the_page_is_a_manifest_the_check_accepts(tmp_path):
    """058/FR-012"""
    text = '\n'.join(between(read(KIT / 'references' / 'full-run.md'), '## The report on a change', '## '))
    keys = yaml.safe_load(re.search(r'```yaml\n(.*?)```', text, re.S)[1])
    repo = make(tmp_path, project(**keys), files=('api/a', 'api/openapi.json', 'web/w', 'specs/s', 'docs/d'))
    assert kit_doctor.check_manifest(*kit_doctor.load_manifest(repo)[:2], repo) == []


def test_the_row_and_the_changelog_name_the_keys():
    """058/FR-012"""
    s01 = [r for r in between(read(STANDARD), '## Rules', '## ') if r.startswith('| S01 |')]
    assert a_sentence_with(s01, '`reads`', '`read_by_none`', 'word for word and once', 'from the top of the repository')


@pytest.mark.private
def test_the_changelog_says_what_an_older_kit_does():
    """058/FR-012: the changelog is not exported."""
    lines = [line for line in read(KIT.parents[1] / 'CHANGELOG.md').split('\n') if '`change_report.py`' in line]
    assert len(lines) == 1 and '`reads` and `read_by_none`' in lines[0]
    assert 'an older kit reports the keys as unknown, so write the gate again from this version before adding them' in lines[0]


def test_both_forms_end_with_the_sentence_that_no_test_is_left_out(repo):
    """059/FR-002 as 061 has it"""
    ends = {report(repo, *form).splitlines()[-1] for form in ([], ['--short'])}
    assert ends == {'This only reports: it is no reason to leave a test out.'}
