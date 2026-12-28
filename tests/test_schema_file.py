"""Specs 043 and 044 with a stand-in for docker: the command, S01, S22 and the citation check."""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pytest

import docker_fake
from test_kit_gate import add_map, commit, gate, git, start_repo, write
from test_standard import DOCTOR, SCRIPTS, manifest, project, run, save  # noqa: F401

KIT = SCRIPTS.parent.parent.parent
COMMAND = KIT / 'skills' / 'map-project' / 'scripts' / 'schema_file.py'
CITE = KIT / 'skills' / 'map-project' / 'scripts' / 'cite_refs.py'
FILE = 'docs/diagrams/schema.json'
ENTRY = {'engine': 'postgresql', 'image': 'postgres:17', 'runner': 'app-dev', 'migrate': 'sh migrate.sh', 'migrations': ['db/**/*.sql']}
ENGINES = ('postgresql', 'mysql', 'mariadb', 'sqlite')
VARIABLES = {'mysql': ['MYSQL_DATABASE', 'MYSQL_HOST', 'MYSQL_PWD', 'MYSQL_TCP_PORT', 'MYSQL_USER'],
             'sqlite': ['SQLITE_DATABASE']}
VARIABLES['mariadb'] = VARIABLES['mysql']
OTHER = {'mysql': {'engine': 'mysql', 'image': 'mysql:8.0'}, 'mariadb': {'engine': 'mariadb', 'image': 'mariadb:11'},
         'sqlite': {'engine': 'sqlite', 'image': None}}
CONFLICT = '{\n<<<<<<< HEAD\n "stamp": 1\n=======\n "stamp": 2\n>>>>>>> other\n}\n'


class Fake:
    """The stand-in on a PATH of its own, with the state it keeps."""

    def __init__(self, base):
        self.state, self.bin, self.temp = base / 'state', base / 'bin', base / 'temp'
        for folder in (self.state, self.bin, self.temp):
            folder.mkdir(parents=True)
        fake = Path(docker_fake.__file__).resolve()
        if os.name == 'nt':
            (self.bin / 'docker.cmd').write_text(f'@"{sys.executable}" "{fake}" "{self.state}" %*\r\n', encoding='utf-8')
        else:
            shim = self.bin / 'docker'
            shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "{self.state}" "$@"\n', encoding='utf-8')
            shim.chmod(0o755)
        self.plan(reader=[0, docker_fake.schema('public.a', 'other.b')])

    def plan(self, **changes):
        path = self.state / 'plan.json'
        old = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        path.write_text(json.dumps({**old, **changes}), encoding='utf-8')

    def env(self, **more):
        path = os.pathsep.join([str(self.bin), os.environ['PATH']])
        return {**os.environ, 'PATH': path, 'TEMP': str(self.temp), 'TMP': str(self.temp), 'TMPDIR': str(self.temp), **more}

    def calls(self, first=None):
        path = self.state / 'calls.jsonl'
        found = [json.loads(l) for l in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []
        return [c for c in found if first is None or c[0] == first]

    def containers(self):
        path = self.state / 'containers.json'
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

    def add(self, name, started, run='other'):
        found = self.containers()
        found[name] = {'labels': {'francis-kit.schema': str(started), 'francis-kit.schema.run': run}}
        (self.state / 'containers.json').write_text(json.dumps(found), encoding='utf-8')


@pytest.fixture
def fake(tmp_path_factory):
    return Fake(tmp_path_factory.mktemp('docker') / 'fake')


def entry(repo, **changes):
    """The entry of the first project; a part set to None is left out."""
    data = manifest(repo)
    data['projects'][0]['schema'] = {k: v for k, v in {**ENTRY, **changes}.items() if v is not None}
    save(repo, data)


@pytest.fixture
def repo(project):  # noqa: F811
    """A conforming project with an entry and one migration, committed."""
    if not (project / '.git').exists():
        start_repo(project)
    for key, value in (('user.email', 'p@example.invalid'), ('user.name', 'p'), ('core.autocrlf', 'false')):
        git(project, 'config', key, value)
    entry(project)
    write(project / 'db' / '1.sql', 'create table a(id int);\n')
    write(project / 'src' / 'controller.py', 'x = 1\n')
    commit(project)
    return project


def command(repo, fake, *args, env=None, limit=None):
    call = [sys.executable, str(COMMAND)]
    if limit is not None:
        call = [sys.executable, '-c', f'import sys; sys.path.insert(0, {str(COMMAND.parent)!r}); import schema_file as s; '
                f's.LIMIT = {limit}; s.ANSWER = {limit}; sys.exit(s.main(sys.argv[1:]))']
    return subprocess.run([*call, '--repo', str(repo), *args], capture_output=True, text=True, encoding='utf-8',
                          env=fake.env(**(env or {})), timeout=120)


def built(repo, fake):
    done = command(repo, fake)
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads((repo / FILE).read_text(encoding='utf-8'))


def doctor(repo):
    return run(DOCTOR, '--repo', repo)


def s22(repo):
    return [l.strip() for l in doctor(repo).stdout.splitlines() if l.split()[1:2] == ['S22']]


def labelled(made):
    """043/FR-009: every container carries the time and the id of one run, by which it is found again."""
    given = [[c[i + 1] for i, a in enumerate(c) if a == '--label'] for c in made]
    assert all([part.split('=')[0] for part in g] == ['francis-kit.schema', 'francis-kit.schema.run'] for g in given), given
    assert len({tuple(g) for g in given}) == 1, given


def copied(fake):
    with tarfile.open(fake.state / 'copied.tar') as tar:
        return {m.name: (tar.extractfile(m).read() if m.isfile() else m.linkname) for m in tar.getmembers()}


# SC-001 -------------------------------------------------------------------------------------------------------------

def test_sc001_migrate_gets_the_commit_and_nothing_else(repo, fake):
    write(repo / '.gitignore', '.env\n')
    (repo / '.env.example').write_bytes(b'A=1\r\n')
    write(repo / '.gitattributes', '*.example text eol=lf export-ignore\n')
    git(repo, 'add', '-A')
    commit(repo)
    blob = subprocess.run(['git', 'cat-file', 'blob', 'HEAD:.env.example'], cwd=repo, capture_output=True).stdout
    write(repo / '.env', 'SECRET=1\n')
    write(repo / 'db' / '2.sql', 'create table b(id int);\n')
    built(repo, fake)
    files = copied(fake)
    assert files['kit-schema/.env.example'] == blob and 'kit-schema/db/1.sql' in files
    assert 'kit-schema/.env' not in files and 'kit-schema/db/2.sql' not in files


def test_sc001_the_directory_is_the_root_of_the_project_named(repo, fake):
    data = manifest(repo)
    second = json.loads(json.dumps(data['projects'][0]))
    second.update(name='second', root='apps/second')
    data['projects'].append(second)
    save(repo, data)
    write(repo / 'apps' / 'second' / 'db' / '1.sql', 'create table s(id int);\n')
    commit(repo)
    unnamed = command(repo, fake)
    assert unnamed.returncode == 2 and 'second' in unnamed.stderr
    done = command(repo, fake, '--project', 'second')
    assert done.returncode == 0, done.stderr
    assert (repo / 'apps' / 'second' / FILE).is_file() and not (repo / FILE).exists()
    (create,) = fake.calls('create')
    assert create[create.index('--workdir') + 1] == '/kit-schema/apps/second'


# SC-002, FR-003 -----------------------------------------------------------------------------------------------------

def test_sc002_migrate_sees_the_five_variables_and_none_of_the_caller(repo, fake):
    done = command(repo, fake, env={'DB_HOST': 'production', 'PGHOST': 'production', 'ANYTHING_9': 'production'})
    assert done.returncode == 0, done.stderr
    (create,) = fake.calls('create')
    given = [create[i + 1] for i, a in enumerate(create) if a == '-e']
    assert sorted(g.split('=')[0] for g in given) == ['PGDATABASE', 'PGHOST', 'PGPASSWORD', 'PGPORT', 'PGUSER']
    assert 'production' not in json.dumps(fake.calls())
    assert '--env-file' not in create
    script = create[-1]
    assert re.fullmatch(r'unset http_proxy [a-z_ ]+HTTP_PROXY [A-Z_ ]+; ' + re.escape(ENTRY['migrate']), script), script


def test_fr003_no_container_has_a_network_of_its_own(repo, fake):
    built(repo, fake)
    made = fake.calls('run') + fake.calls('create')
    assert len(made) == 4
    networks = [c[c.index('--network') + 1] for c in made]
    assert networks[:2] == ['none', 'none'] and all(n.startswith('container:') for n in networks[2:])
    labelled(made)
    assert not fake.calls('network') and not fake.calls('volume')
    assert not any(a in ('-p', '-P', '--publish', '--add-host', '-v', '--mount') for c in made for a in c[:c.index('sh')
                   if 'sh' in c else len(c)])


# FR-004, FR-005, FR-006 ---------------------------------------------------------------------------------------------

def test_fr004_only_the_schemas_asked_for_in_an_order_of_their_own(repo, fake):
    tables = [{'name': 'public.b', 'type': 'BASE TABLE', 'columns': [], 'triggers': [{'name': 't'}],
               'indexes': [{'name': 'z', 'def': 'Z'}, {'name': 'a', 'def': 'A'}]},
              {'name': 'publicity.x', 'type': 'BASE TABLE', 'columns': []},
              {'name': 'public.a', 'type': 'VIEW', 'columns': []}]
    relations = [{'table': 'public.b', 'columns': ['x'], 'parent_table': 'other.q'},
                 {'table': 'public.b', 'columns': ['y'], 'parent_table': 'public.a'}]
    fake.plan(reader=[0, json.dumps({'tables': tables, 'relations': relations, 'functions': [{'name': 'f'}],
                                     'driver': {'database_version': 'PostgreSQL 17'}})])
    found = built(repo, fake)
    assert [t['name'] for t in found['tables']] == ['public.a', 'public.b']
    assert [i['name'] for i in found['tables'][1]['indexes']] == ['a', 'z'] and 'triggers' not in found['tables'][1]
    assert [r['columns'] for r in found['relations']] == [['y']] and set(found) == {'stamp', 'tables', 'relations'}


def test_fr004_a_schema_whose_name_holds_a_dot_is_not_one_asked_for(repo, fake):
    """`App.x` beside `App`: the reader names `"App"."x.t"` and `"App.x"."u"` alike, the database tells them apart."""
    entry(repo, schemas=['App'])
    commit(repo)
    tables = [{'name': n, 'type': 'BASE TABLE', 'columns': []} for n in ('App.plain', 'App.x.t', 'App.x.u')]
    relations = [{'table': 'App.plain', 'columns': ['k'], 'parent_table': 'App.x.t'},
                 {'table': 'App.plain', 'columns': ['m'], 'parent_table': 'App.x.u'}]
    fake.plan(reader=[0, json.dumps({'tables': tables, 'relations': relations,
                                     'driver': {'database_version': 'PostgreSQL 17'}})],
              pairs=[['App', 'plain'], ['App', 'x.t'], ['App.x', 'u']])
    found = built(repo, fake)
    assert [t['name'] for t in found['tables']] == ['App.plain', 'App.x.t']
    assert [r['columns'] for r in found['relations']] == [['k']]
    (listing,) = [c for c in fake.calls('exec') if 'psql' in c]
    assert 'PGHOST=127.0.0.1' in listing and "relkind in ('r', 'p', 'v', 'm', 'f')" in listing[-1]


@pytest.mark.parametrize('schemas', [['App'], ['App', 'App.x']])
def test_fr004_one_name_for_two_tables(repo, fake, schemas):
    """`"App"."x.t"` and `"App.x"."t"` are both `App.x.t` to the reader: kept where both schemas are named, else no guess."""
    entry(repo, schemas=schemas)
    commit(repo)
    fake.plan(reader=[0, docker_fake.schema('App.plain', 'App.x.t', 'App.x.t')],
              pairs=[['App', 'plain'], ['App', 'x.t'], ['App.x', 't']])
    done = command(repo, fake)
    if len(schemas) == 2:
        assert done.returncode == 0, done.stderr
        assert [t['name'] for t in json.loads((repo / FILE).read_text(encoding='utf-8'))['tables']] == [
            'App.plain', 'App.x.t', 'App.x.t']
    else:
        assert done.returncode == 1 and 'App.x.t is also "App.x"."t"' in done.stderr, done.stdout + done.stderr
        assert not (repo / FILE).exists() and fake.containers() == {}


def test_fr005_the_stamp_says_what_the_file_was_built_from(repo, fake):
    stamp = built(repo, fake)['stamp']
    assert stamp['commit'] == git(repo, 'rev-parse', 'HEAD').strip()
    assert {k: stamp[k] for k in ENTRY} == ENTRY and stamp['schemas'] == ['public']
    assert stamp['database_version'] == 'PostgreSQL 17.1' and 'tbls:v1.97.0@sha256:' in stamp['reader']
    assert re.fullmatch(r'sha256:[0-9a-f]{64}', stamp['migrations_hash'])


def test_fr006_only_the_commit_differs_so_the_file_stays(repo, fake):
    built(repo, fake)
    before = (repo / FILE).read_bytes()
    commit(repo)
    done = command(repo, fake)
    assert done.returncode == 0 and 'is current' in done.stdout, done.stdout + done.stderr
    assert (repo / FILE).read_bytes() == before and git(repo, 'status', '--porcelain') == ''
    fake.plan(reader=[0, docker_fake.schema('public.a', 'public.c')])
    assert 'written' in command(repo, fake).stdout and (repo / FILE).read_bytes() != before


# SC-005, SC-007 -----------------------------------------------------------------------------------------------------

FAILURES = {
    'migrate fails': ({'migrate': [3, 'ERROR: relation "x" does not exist']}, None, 'relation "x" does not exist'),
    'migrate creates nothing': ({'reader': [0, docker_fake.schema('other.b')]}, None, 'no table in public'),
    'the reader fails': ({'reader': [1, 'cannot read']}, None, 'cannot read'),
    'the reader prints something else': ({'reader': [0, 'hello']}, None, 'something else'),
    'the database lists no tables': ({'listing': 2}, None, 'connection refused'),
    'the database stops': ({'ready': 1, 'running': 'false'}, None, 'the log of the database'),
    'migrate hangs': ({'hang': 'migrate'}, 8, 'half a migration'),
}


@pytest.mark.parametrize('case', FAILURES)
def test_sc005_a_failure_leaves_the_file_and_nothing_else(repo, fake, case):
    built(repo, fake)
    before = (repo / FILE).read_bytes()
    fake.add('in-progress', int(time.time()))
    plan, limit, said = FAILURES[case]
    fake.plan(**plan)
    done = command(repo, fake, limit=limit)
    assert done.returncode == 1 and said in done.stderr, done.stdout + done.stderr
    assert (repo / FILE).read_bytes() == before
    assert list(fake.containers()) == ['in-progress'] and not list(fake.temp.glob('francis-kit-*'))
    assert not list((repo / 'docs' / 'diagrams').glob('.schema-*'))


def test_sc007_a_killed_run_is_cleaned_by_the_next(repo, fake):
    now = int(time.time())
    fake.add('killed', now - 700)
    fake.add('in-progress', now - 300)
    old, young = fake.temp / f'francis-kit-schema-{now - 700}-x', fake.temp / f'francis-kit-schema-{now - 300}-x'
    for folder in (old, young):
        folder.mkdir()
    built(repo, fake)
    assert list(fake.containers()) == ['in-progress'] and young.is_dir() and not old.exists()


@pytest.mark.skipif(os.name == 'nt', reason='no signal can be sent to one process here')
@pytest.mark.parametrize('number', [signal.SIGINT, signal.SIGTERM])
def test_sc007_an_interruption_cleans_up(repo, fake, number):
    fake.plan(hang='migrate')
    process = subprocess.Popen([sys.executable, str(COMMAND), '--repo', str(repo)], env=fake.env(),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for _ in range(300):
        if (fake.state / 'hanging').exists():
            break
        time.sleep(0.1)
    process.send_signal(number)
    said = process.communicate(timeout=60)[1]
    assert process.returncode == 1 and 'stopped:\nhalf a migration' in said, said
    assert fake.containers() == {} and not list(fake.temp.glob('francis-kit-*')) and not (repo / FILE).exists()


def test_sc007_a_cleanup_that_fails_is_said(repo, fake):
    built(repo, fake)
    before = (repo / FILE).read_bytes()
    fake.plan(ps=1, reader=[0, docker_fake.schema('public.new')])
    done = command(repo, fake)
    assert done.returncode == 1 and 'may be left' in done.stderr and 'the daemon is gone' in done.stderr, done.stderr
    assert (repo / FILE).read_bytes() == before


def test_sc006_a_docker_that_stays_silent_is_refused(repo, fake):
    fake.plan(hang='version')
    done = command(repo, fake, limit=3)
    assert done.returncode == 2 and 'did not answer' in done.stderr, done.stderr


def test_every_temporary_directory_says_when_it_was_made(monkeypatch, tmp_path):
    """What a killed run leaves is found by its name, the directory of the index too."""
    monkeypatch.syspath_prepend(str(SCRIPTS))
    import kit_schema
    monkeypatch.setattr(kit_schema.tempfile, 'tempdir', str(tmp_path))
    assert re.fullmatch(r'francis-kit-schema-\d{10}-\w+', Path(kit_schema.temporary()).name)
    source = (SCRIPTS / 'kit_schema.py').read_text(encoding='utf-8') + COMMAND.read_text(encoding='utf-8')
    assert source.count('mkdtemp') == 1 and 'TemporaryDirectory' not in source


def test_fr007_a_file_that_cannot_be_written_is_a_failure(repo, fake):
    (repo / FILE).mkdir(parents=True)
    done = command(repo, fake)
    assert done.returncode == 1 and 'could not be written' in done.stderr, done.stderr


# SC-006 -------------------------------------------------------------------------------------------------------------

def refuse_no_docker(repo, fake):
    for shim in fake.bin.iterdir():
        shim.unlink()


def refuse_bad_entry(repo, fake):
    entry(repo, image='postgres')
    commit(repo)


def refuse_no_entry(repo, fake):
    data = manifest(repo)
    del data['projects'][0]['schema']
    save(repo, data)
    commit(repo)


def refuse_no_file(repo, fake):
    entry(repo, migrations=['db/**/*.sql', 'nowhere/*.sql'])
    commit(repo)


REFUSALS = {
    'docker does not answer': (lambda r, f: f.plan(version=1), 'Docker does not answer'),
    'docker runs no Linux container': (lambda r, f: f.plan(os='windows'), 'Linux containers'),
    'no entry': (refuse_no_entry, 'no schema entry'),
    'an entry S01 reports': (refuse_bad_entry, 'names no version'),
    'a pattern matches nothing': (refuse_no_file, "'nowhere/*.sql'"),
    'an image cannot be fetched': (lambda r, f: f.plan(missing=['app-dev']), 'app-dev is not on this machine'),
    'docker cannot run the image': (lambda r, f: f.plan(database=125), 'Docker cannot run postgres:17'),
    'not PostgreSQL': (lambda r, f: f.plan(database=127), 'postgres:17 is not PostgreSQL'),
}


@pytest.mark.parametrize('case', REFUSALS)
def test_sc006_what_cannot_start_says_why(repo, fake, case):
    built(repo, fake)
    before = (repo / FILE).read_bytes()
    prepare, said = REFUSALS[case]
    prepare(repo, fake)
    done = command(repo, fake)
    assert done.returncode == 2 and said in done.stderr, done.stdout + done.stderr
    assert (repo / FILE).read_bytes() == before and fake.containers() == {}


def test_sc006_no_docker_on_the_path(repo, fake, tmp_path):
    only_git = tmp_path / 'only-git'
    only_git.mkdir()
    real = shutil.which('git')
    refuse_no_docker(repo, fake)
    if os.name == 'nt':
        path = str(Path(real).parent)
    else:
        (only_git / 'git').symlink_to(real)
        path = str(only_git)
    done = command(repo, fake, env={'PATH': path})
    assert done.returncode == 2 and 'Docker is not on the PATH' in done.stderr, done.stderr


# SC-008, SC-011 -----------------------------------------------------------------------------------------------------

def change(path, text):
    return lambda repo: (write(repo / path, text), commit(repo))


STALE = {
    'a migration changed': (change('db/1.sql', 'create table z(id int);\n'), 'migration files have changed'),
    'a migration added': (change('db/deep/2.sql', 'x\n'), 'migration files have changed'),
    'a migration renamed': (lambda r: (git(r, 'mv', 'db/1.sql', 'db/9.sql'), commit(r)), 'migration files have changed'),
    'the entry changed': (lambda r: (entry(r, image='postgres:18'), commit(r)), '`image` has changed'),
    'the file is missing': (lambda r: (r / FILE).unlink(), 'is missing'),
    'a merge conflict': (lambda r: write(r / FILE, CONFLICT), 'cannot be read'),
    'another JSON': (lambda r: write(r / FILE, '[]'), 'cannot be read'),
}


@pytest.mark.parametrize('case', STALE)
def test_sc008_stale_is_a_note(repo, fake, case):
    built(repo, fake)
    commit(repo)
    assert s22(repo) == ['PASS S22 (the schema file)']
    act, said = STALE[case]
    act(repo)
    found = doctor(repo)
    assert found.returncode == 0, found.stdout + found.stderr
    lines = [l.strip() for l in found.stdout.splitlines()]
    at = next(i for i, l in enumerate(lines) if l.startswith('STALE S22 (the schema file)'))
    assert said in lines[at + 1] and 'schema_file.py' in ' '.join(lines[at + 2:at + 8])
    assert not any(l.startswith('GAP') for l in lines)


def test_sc008_what_does_not_make_it_stale(repo, fake):
    built(repo, fake)
    commit(repo)
    change('src/controller.py', 'x = 2\n')(repo)
    write(repo / 'db' / '1.sql', 'not committed\n')
    assert s22(repo) == ['PASS S22 (the schema file)']


def test_sc008_skipped_where_there_is_no_entry_or_a_broken_one(repo):
    entry(repo, image=None)
    commit(repo)
    assert s22(repo)[0].startswith('SKIP S22 (the schema file): ') and 'S01' in s22(repo)[0]
    refuse_no_entry(repo, None)
    assert s22(repo) == ['SKIP S22 (the schema file): no schema entry in .claude/kit.yml']


DIGEST = 'postgres@sha256:' + 'a' * 64


@pytest.mark.parametrize('changes, said', [
    ({'runner': None}, 'lacks runner'), ({'extra': 1}, 'unknown keys: extra'), ({'image': 'postgres'}, 'names no version'),
    ({'image': 'postgres:latest'}, 'names no version'), ({'image': 'host:5000/postgres'}, 'names no version'),
    ({'image': '--privileged'}, 'must be the name'), ({'migrate': ''}, 'must be a command'),
    ({'migrations': 'db/*.sql'}, 'non-empty list'), ({'migrations': ['../x']}, "under the project's root"),
    ({'schemas': []}, 'non-empty list'), ({'migrations': ['db/\0x']}, 'non-empty list'),
    ({'migrate': 'a\0b'}, 'must be a command'),
    ({'engine': None}, 'lacks engine'), ({'engine': 'oracle'}, 'engine must be one of'),
    ({'engine': ['mysql']}, 'engine must be one of'), ({'engine': 'sqlite'}, 'image has no use'),
    ({'engine': 'mysql', 'image': None}, 'lacks image'), ({**OTHER['mysql'], 'schemas': ['app']}, 'schemas has no use'),
    ({**OTHER['sqlite'], 'schemas': ['app']}, 'schemas has no use'),
    (OTHER['mysql'], None), (OTHER['mariadb'], None), (OTHER['sqlite'], None),
    ({}, None), ({'image': DIGEST}, None), ({'image': 'postgres:17@sha256:' + 'a' * 64}, None),
    ({'image': 'host:5000/postgres:17'}, None), ({'schemas': ['app', 'public']}, None)])
def test_sc011_s01_reads_the_entry(repo, changes, said):
    entry(repo, **changes)
    found = doctor(repo)
    gaps = [l for l in found.stdout.splitlines() if l.strip().startswith('GAP  S01')]
    if said is None:
        assert not gaps, gaps
    else:
        assert len(gaps) == 1 and said in gaps[0] and found.returncode == 1, found.stdout


# SC-009, SC-012 -----------------------------------------------------------------------------------------------------

CITES_NOTHING = json.dumps({'meta': {'repository': {'revision': 'a' * 40}}, 'sections': []})


@pytest.mark.parametrize('text', [docker_fake.schema('public.a'), CONFLICT, CITES_NOTHING])
def test_sc009_the_gate_never_fails_on_the_schema_file(repo, text):
    add_map(repo, git(repo, 'rev-parse', 'HEAD').strip())
    commit(repo)
    without = gate(repo)
    write(repo / FILE, text)
    commit(repo)
    having = gate(repo)
    assert having.code == without.code == 0 and 'kit-gate: passed' in having.lines[-1], having.lines
    for mode in ('--check', '--report', '--fix'):
        done = run(CITE, '--diagrams', repo / 'docs' / 'diagrams', '--root', repo, mode)
        assert done.returncode == 0 and 'schema.json' not in done.stdout + done.stderr, done.stdout + done.stderr
    assert (repo / FILE).read_text(encoding='utf-8') == text


def test_sc009_without_an_entry_the_path_is_any_diagram(repo):
    add_map(repo, git(repo, 'rev-parse', 'HEAD').strip())
    refuse_no_entry(repo, None)
    write(repo / FILE, CONFLICT)
    done = run(CITE, '--diagrams', repo / 'docs' / 'diagrams', '--root', repo, '--check')
    assert done.returncode == 2 and 'schema.json' in done.stderr


def test_sc012_the_hash_follows_paths_and_contents(repo, fake):
    first = built(repo, fake)['stamp']['migrations_hash']
    git(repo, 'mv', 'db/1.sql', 'db/2.sql')
    commit(repo)
    renamed = built(repo, fake)['stamp']['migrations_hash']
    git(repo, 'mv', 'db/2.sql', 'db/1.sql')
    commit(repo)
    assert first != renamed and built(repo, fake)['stamp']['migrations_hash'] == first


def test_the_persons_index_is_not_touched(repo, fake):
    write(repo / 'staged.txt', 'x\n')
    git(repo, 'add', 'staged.txt')
    before = git(repo, 'status', '--porcelain')
    built(repo, fake)
    s22(repo)
    assert [l for l in git(repo, 'status', '--porcelain').splitlines() if 'docs/' not in l] == before.splitlines()


# SC-013 -------------------------------------------------------------------------------------------------------------

def test_sc013_the_texts():
    standard = (KIT / 'STANDARD.md').read_text(encoding='utf-8')
    (s01,), (row,) = (re.findall(rf'^\| {r} \|.*$', standard, re.M) for r in ('S01', 'S22'))
    assert all(f'`{part}`' in s01 for part in ('schema', 'engine', *ENGINES, 'image', 'runner', 'migrate', 'migrations', 'schemas'))
    assert '`STALE`' in row and 'never counts as a gap' in row and FILE in standard.split('## Conventions')[0]
    text = (KIT / 'references' / 'schema-file.md').read_text(encoding='utf-8')
    assert 'artisan migrate' in text and 'ON_ERROR_STOP' in text and 'must stop at the first error' in text
    import yaml
    sys.path.insert(0, str(SCRIPTS))
    import kit_schema
    examples = [yaml.safe_load(b)['schema'] for b in re.findall(r'```yaml\n(.*?)```', text, re.S)]
    assert all(kit_schema.problems(e) == [] for e in examples)
    assert {e['engine'] for e in examples} == set(kit_schema.ENGINES)
    assert all(v in text for v in ('the one production runs', *VARIABLES['mysql'], *VARIABLES['sqlite']))
    assert 'references/schema-file.md' in (KIT / 'skills' / 'map-project' / 'SKILL.md').read_text(encoding='utf-8')


# 044 ----------------------------------------------------------------------------------------------------------------

def on(repo, fake, engine, *tables, **more):
    entry(repo, **OTHER[engine])
    commit(repo)
    made = [{'name': 'a', 'type': 'table' if engine == 'sqlite' else 'BASE TABLE', 'columns': [], **more}, *tables]
    fake.plan(reader=[0, json.dumps({'tables': made, 'relations': [{'table': 'a', 'columns': ['x'], 'parent_table': 'a'}],
                                     'driver': {'name': 'mysql', 'database_version': '8.0.46'}})])


@pytest.mark.parametrize('engine', OTHER)
def test_044_migrate_sees_the_variables_of_the_engine(repo, fake, engine):
    on(repo, fake, engine)
    done = command(repo, fake, env={'MYSQL_HOST': 'production', 'SQLITE_DATABASE': 'production'})
    assert done.returncode == 0, done.stderr
    (create,) = fake.calls('create')
    given = [create[i + 1] for i, a in enumerate(create) if a == '-e']
    assert sorted(g.split('=')[0] for g in given) == VARIABLES[engine]
    assert 'production' not in json.dumps(fake.calls())
    made = fake.calls('run') + fake.calls('create')
    networks = [c[c.index('--network') + 1] for c in made]
    assert all(n == 'none' or n.startswith('container:') for n in networks)
    labelled(made)
    assert not fake.calls('network') and not fake.calls('volume')
    if engine == 'sqlite':
        assert len(made) == 2 and set(networks) == {'none'}
        assert create[create.index('-v') + 1].startswith('/') and ':' not in create[create.index('-v') + 1]


@pytest.mark.parametrize('engine', OTHER)
def test_044_every_table_by_its_own_name_and_the_engine_in_the_stamp(repo, fake, engine):
    on(repo, fake, engine, {'name': 'seen', 'type': 'view' if engine == 'sqlite' else 'VIEW', 'columns': []},
       *([{'name': 'sqlite_sequence', 'type': 'table', 'columns': []}] if engine == 'sqlite' else []))
    done = command(repo, fake)
    assert f'1 tables, 1 views, {dict(mysql="MySQL", mariadb="MariaDB", sqlite="SQLite")[engine]} 8.0.46' in done.stdout
    found = json.loads((repo / FILE).read_text(encoding='utf-8'))
    assert [t['name'] for t in found['tables']] == ['a', 'seen'] and len(found['relations']) == 1
    assert found['stamp']['engine'] == engine and 'schemas' not in found['stamp']
    assert ('image' in found['stamp']) == (engine != 'sqlite')


@pytest.mark.parametrize('counter', ['42', '[Redacted by tbls]'])
def test_044_the_counter_of_the_next_id_is_cut_and_nothing_else(repo, fake, counter):
    body = "CREATE TABLE `a` (\n  `id` int COMMENT ') ENGINE=InnoDB AUTO_INCREMENT=5'\n) /*!50100 TABLESPACE `t` */ ENGINE=InnoDB{} DEFAULT CHARSET=utf8mb4"
    on(repo, fake, 'mysql', **{'def': body.format(f' AUTO_INCREMENT={counter}')})
    assert built(repo, fake)['tables'][0]['def'] == body.format('')


@pytest.mark.parametrize('engine', OTHER)
def test_044_only_views_is_no_table(repo, fake, engine):
    on(repo, fake, engine)
    kind = 'view' if engine == 'sqlite' else 'VIEW'
    fake.plan(reader=[0, json.dumps({'tables': [{'name': 'v', 'type': kind, 'columns': []}], 'relations': [],
                                     'driver': {'database_version': '1'}})])
    done = command(repo, fake)
    assert done.returncode == 1 and 'left no table in' in done.stderr and 'migrated' in done.stderr, done.stderr


def test_044_another_engine_is_stale(repo, fake):
    on(repo, fake, 'mysql')
    built(repo, fake)
    commit(repo)
    assert s22(repo) == ['PASS S22 (the schema file)']
    entry(repo, engine='mariadb', image='mysql:8.0')
    commit(repo)
    found = doctor(repo).stdout
    assert 'STALE S22' in found and '`engine` has changed' in found and '`image` has' not in found
