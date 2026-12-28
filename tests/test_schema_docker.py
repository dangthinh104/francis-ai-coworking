"""Specs 043 and 044 on real Docker: skipped, with the reason, where it cannot run a Linux container."""
import contextlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

from test_kit_gate import commit, git, start_repo, write
from test_schema_file import COMMAND, FILE

IMAGE = 'postgres:17'
MIGRATE = ('for f in db/*.sql; do psql -v ON_ERROR_STOP=1 -q -f "$f" || exit 1; done')


def why_not():
    program = shutil.which('docker')
    if program is None:
        return 'docker is not on the PATH'
    try:
        done = subprocess.run([program, 'version', '--format', '{{.Server.Os}}'], capture_output=True, text=True, encoding='utf-8',
                              timeout=60)
    except subprocess.TimeoutExpired:
        return 'docker does not answer'
    if done.returncode:
        return 'docker does not answer'
    return None if done.stdout.strip() == 'linux' else 'docker cannot run a Linux container'


REASON = why_not()
pytestmark = pytest.mark.skipif(REASON is not None, reason=str(REASON))


def docker(*args):
    return subprocess.run(['docker', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')


SQL = '''create table parent(id int generated always as identity primary key, name text);
create table child(a int, b int, at timestamp(3), tz timestamptz, gone timestamptz,
  parent_id int references parent(id), unique nulls not distinct (a, b));
create unique index child_part on child(a) where gone is null;
create index child_expr on child(a, lower(b::text));
create view seen as select a from child;
create materialized view kept as select b from child;
create schema other; create table other.hidden(a int);
'''
# Written by `migrate` itself, as the catalogue gives it: read back from the output of a failing run.
CATALOGUE = ("psql -Atc \"select 'DEF ' || indexdef from pg_indexes where schemaname = 'public' union all "
             "select 'CON ' || pg_get_constraintdef(oid) from pg_constraint where connamespace = 'public'::regnamespace "
             "and contype <> 'n'\"")


def scratch(tmp_path, migrate=MIGRATE, schemas=None, name='repo'):
    repo = tmp_path / name
    repo.mkdir()
    start_repo(repo)
    lines = ['version: 2', 'projects:', '  - name: demo', '    root: .', '    schema:', '      engine: postgresql', f'      image: {IMAGE}',
             f'      runner: {IMAGE}', f'      migrate: {json.dumps(migrate)}', '      migrations: ["db/*.sql"]']
    if schemas:
        lines.append(f'      schemas: {json.dumps(schemas)}')
    write(repo / '.claude' / 'kit.yml', '\n'.join(lines) + '\n')
    (repo / 'db').mkdir()
    (repo / 'db' / '1.sql').write_bytes(SQL.encode())
    commit(repo)
    return repo


def command(repo):
    return subprocess.run([sys.executable, str(COMMAND), '--repo', str(repo)], capture_output=True, text=True,
                          encoding='utf-8', timeout=900)


LABEL = 'francis-kit.schema'


def there(*volumes):
    """The containers of the kit, the volumes and the kit's temporary directories. Other programs of this machine make
    containers at any time: theirs do not carry the label. The kit makes no network
    and touches no volume by its name, which test_schema_file.py checks."""
    found = {f'directory {p.name}' for p in Path(tempfile.gettempdir()).glob('francis-kit-schema-*')}
    for kind, args in (('container', ('ps', '-aq', '--filter', f'label={LABEL}')), ('volume', ('volume', 'ls', '-q', *volumes))):
        done = docker(*args)
        assert done.returncode == 0, done.stderr
        found |= {f'{kind} {name}' for name in done.stdout.split()}
    return found


def left(before):
    """What was not there `before` and may be the kit's. A volume carries no label, so one that no container uses counts:
    also one that another program made since and left behind. What goes by itself within two seconds does not."""
    found = there('--filter', 'dangling=true') - before
    if found:
        time.sleep(2)
        found &= there('--filter', 'dangling=true')
    return sorted(found)


@contextlib.contextmanager
def a_container(*args):
    """(its id, its volume) of a container that is made and never started."""
    made = docker('create', *args, IMAGE)
    assert made.returncode == 0, made.stderr
    name = made.stdout.split()[-1]
    volume = docker('inspect', '-f', '{{(index .Mounts 0).Name}}', name).stdout.strip()
    try:
        yield name, volume
    finally:
        docker('rm', '-f', '-v', name)
        docker('volume', 'rm', '-f', volume)


def is_there(container, volume):
    return docker('inspect', container).returncode == 0 and docker('volume', 'inspect', volume).returncode == 0


def built(repo):
    done = command(repo)
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads((repo / FILE).read_text(encoding='utf-8'))


def test_sc003_the_file_holds_what_the_catalogue_gives(tmp_path):
    found = built(scratch(tmp_path))
    tables = {t['name']: t for t in found['tables']}
    assert {n: t['type'] for n, t in tables.items()} == {
        'public.parent': 'BASE TABLE', 'public.child': 'BASE TABLE', 'public.seen': 'VIEW',
        'public.kept': 'MATERIALIZED VIEW'}
    types = {c['name']: c['type'] for c in tables['public.child']['columns']}
    assert types['at'] == 'timestamp(3) without time zone' and types['tz'] == 'timestamp with time zone'
    failing = command(scratch(tmp_path, f'{MIGRATE}; {CATALOGUE}; exit 1', name='catalogue'))
    assert failing.returncode == 1
    for mark, key in (('DEF ', 'indexes'), ('CON ', 'constraints')):
        catalogue = sorted(l[4:].strip() for l in failing.stderr.splitlines() if l.startswith(mark))
        assert len(catalogue) == 4 if key == 'indexes' else len(catalogue) == 3, failing.stderr
        assert sorted(i['def'] for t in tables.values() for i in t.get(key) or []) == catalogue
    (relation,) = found['relations']
    assert (relation['table'], relation['parent_table']) == ('public.child', 'public.parent')
    # SC-012
    assert found['stamp']['database_version'].startswith('PostgreSQL 17') and found['stamp']['image'] == IMAGE
    assert set(found['stamp']) == {'commit', 'engine', 'image', 'runner', 'migrate', 'migrations', 'schemas', 'database_version',
                                   'reader', 'migrations_hash'}


def test_sc003_the_schemas_named_are_the_ones_read(tmp_path):
    found = built(scratch(tmp_path, schemas=['other']))
    assert [t['name'] for t in found['tables']] == ['other.hidden']


DOTTED = '''create schema "App"; create schema "App.x";
create table "App.x".u(id int primary key);
create table "App"."x.t"(id int primary key);
create table "App".plain(id int primary key, k int references "App"."x.t"(id), m int references "App.x".u(id));
'''


def test_fr004_a_schema_whose_name_holds_a_dot_is_not_one_asked_for(tmp_path):
    repo = scratch(tmp_path, schemas=['App'])
    (repo / 'db' / '1.sql').write_bytes(DOTTED.encode())
    commit(repo)
    before = there()
    found = built(repo)
    assert [t['name'] for t in found['tables']] == ['App.plain', 'App.x.t']
    assert [(r['table'], r['columns'], r['parent_table']) for r in found['relations']] == [('App.plain', ['k'], 'App.x.t')]
    (repo / 'db' / '2.sql').write_bytes(b'create table "App.x".t(id int);\n')
    commit(repo)
    done = command(repo)
    assert done.returncode == 1 and 'App.x.t is also "App.x"."t"' in done.stderr, done.stdout + done.stderr
    assert left(before) == []


def test_sc003_migrate_reaches_the_database_and_nothing_else(tmp_path):
    """A server of this machine, at each of its addresses and at the gateways docker gives it."""
    server = socket.socket()
    server.bind(('0.0.0.0', 0))
    server.listen(50)
    reached = []

    def accept():
        while True:
            try:
                reached.append(server.accept()[1])
            except OSError:
                return
    threading.Thread(target=accept, daemon=True).start()
    port = server.getsockname()[1]
    gateway = docker('network', 'inspect', 'bridge', '-f', '{{(index .IPAM.Config 0).Gateway}}').stdout.strip()
    own = socket.gethostbyname_ex(socket.gethostname())[2]
    places = [p for p in dict.fromkeys([gateway, *own, 'host.docker.internal', '1.1.1.1'])
              if p and (os.name == 'nt' or not p.startswith('127.'))]
    probe = '; '.join(f'(timeout 4 bash -c "exec 3<>/dev/tcp/{p}/{443 if p == "1.1.1.1" else port}" && echo REACHED {p})'
                      for p in places)
    try:
        # The probe works: a container with a network reaches one of these places.
        open_network = docker('run', '--rm', '--add-host', 'host.docker.internal:host-gateway', '--entrypoint', 'bash',
                              IMAGE, '-c', probe)
        done = command(scratch(tmp_path, f'{MIGRATE}; {probe}; psql -Atc "select 1" && echo DATABASE; exit 1'))
    finally:
        server.close()
    assert 'REACHED' in open_network.stdout, open_network.stdout + open_network.stderr
    assert 'DATABASE' in done.stderr and 'REACHED' not in done.stderr, done.stderr


def test_sc004_same_bytes_and_a_clean_tree(tmp_path):
    repo = scratch(tmp_path)
    clones = []
    for name in ('one', 'two'):
        git(tmp_path, 'clone', '-q', str(repo), name)
        built(tmp_path / name)
        clones.append((tmp_path / name / FILE).read_bytes())
    assert clones[0] == clones[1]
    built(repo)
    commit(repo)
    again = command(repo)
    assert 'is current' in again.stdout and git(repo, 'status', '--porcelain') == '', again.stdout


def test_what_the_kit_leaves_is_told_from_what_others_make():
    before = there()
    with a_container() as others, a_container('--label', f'{LABEL}={int(time.time())}') as (container, volume):
        assert left(before) == [f'container {container[:12]}']
        docker('rm', '-f', container)       # without -v
        assert left(before) == [f'volume {volume}'] and is_there(*others)
    assert left(before) == [] and not is_there(*others)


def test_sc007_nothing_is_left(tmp_path):
    """043/FR-009: nor is what another program made taken away."""
    good, bad = scratch(tmp_path), scratch(tmp_path, 'exit 7', name='bad')
    command(good)           # fetches the images
    before = there()
    with a_container() as others:
        assert command(good).returncode == 0 and left(before) == []
        assert command(bad).returncode == 1 and left(before) == []
        assert is_there(*others)


def test_sc007_a_killed_run_is_cleaned_by_the_next_one_past_the_limit(tmp_path):
    command(scratch(tmp_path, name='warm'))
    before = there()
    slow = scratch(tmp_path, 'sleep 300', name='slow')
    process = subprocess.Popen([sys.executable, str(COMMAND), '--repo', str(slow)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    for _ in range(120):
        if docker('ps', '-q', '--filter', f'label={LABEL}', '--format', '{{.Command}}').stdout.count('\n') >= 2:
            break
        time.sleep(0.5)
    process.kill()
    process.wait()
    assert left(before) != []
    # A limit of one second makes the killed run an old one at once.
    clean = (f'import sys; sys.path.insert(0, {str(COMMAND.parent)!r}); import schema_file as s; s.LIMIT = 1; '
             's.remove_killed(s.Run(s.kit_programs.find_program("docker")))')
    with a_container() as others:
        time.sleep(2)
        assert subprocess.run([sys.executable, '-c', clean]).returncode == 0
        assert left(before) == [] and is_there(*others)


def test_sc006_a_database_that_is_not_postgresql(tmp_path):
    repo = scratch(tmp_path)
    path = repo / '.claude' / 'kit.yml'
    path.write_text(re.sub(r'image: \S+', 'image: busybox:1.37', path.read_text(encoding='utf-8')), encoding='utf-8')
    commit(repo)
    done = command(repo)
    assert done.returncode == 2 and 'is not PostgreSQL' in done.stderr, done.stderr


# 044 ----------------------------------------------------------------------------------------------------------------

MYSQL = '''create table parent(id bigint unsigned auto_increment primary key, name varchar(50)) engine=InnoDB;
create table child(id int primary key, parent_id bigint unsigned, a int, b int, at datetime(3), kind enum('x','y'),
  unique key two (a, b), key falling (b desc), constraint up foreign key (parent_id) references parent(id),
  constraint positive check (a > 0)) engine=InnoDB;
create table old(id int primary key) engine=MyISAM;
create table twin(id int primary key, n int check (n > 5), note varchar(9) comment 'mã đơn') engine=InnoDB;
create table twin2(id int primary key, n int check (n > 7)) engine=InnoDB;
create view seen as select a from child;
insert into parent(name) values ('one'), ('two'), ('three');
'''
SQLITE = '''create table parent(id integer primary key autoincrement, name text);
create table child(id integer primary key, parent_id integer references parent(id), a int, b text, gone text);
create unique index part on child(a) where gone is null;
create index expr on child(a, lower(b));
create table firm(a int) strict;
create view seen as select a from child;
insert into parent(name) values ('one'), ('two');
'''
# An image with Python and its sqlite3 stands in for a project's own.
RUN_SQLITE = ("python -c \"import os, sqlite3, pathlib; d = sqlite3.connect(os.environ['SQLITE_DATABASE']); "
              "d.executescript(pathlib.Path('db/1.sql').read_text()); d.commit()\"")
CLIENT = 'for f in db/*.sql; do {} -h "$MYSQL_HOST" -u "$MYSQL_USER" "$MYSQL_DATABASE" < "$f" || exit 1; done'
ON = {
    'mysql': ('mysql:8.0', 'mysql:8.0', CLIENT.format('mysql --default-character-set=utf8mb4'), MYSQL),
    'mariadb': ('mariadb:11', 'mariadb:11', CLIENT.format('mariadb'), MYSQL),
    'sqlite': (None, 'python:3.13-slim', RUN_SQLITE, SQLITE),
}


def other(tmp_path, engine, migrate=None, image=None, name='repo'):
    """A repository whose entry names `engine`; `migrate` and `image` replace the ones of ON."""
    own, runner, command_, sql = ON[engine]
    repo = scratch(tmp_path, name=name)
    lines = ['version: 2', 'projects:', '  - name: demo', '    root: .', '    schema:', f'      engine: {engine}',
             f'      runner: {runner}', f'      migrate: {json.dumps(migrate or command_)}', '      migrations: ["db/*.sql"]']
    if image or own:
        lines.append(f'      image: {image or own}')
    write(repo / '.claude' / 'kit.yml', '\n'.join(lines) + '\n')
    (repo / 'db' / '1.sql').write_bytes(sql.encode())
    commit(repo)
    return repo


def squeezed(text):
    return re.sub(r'\s+', ' ', text.replace('`', ''))


@pytest.mark.parametrize('engine', ['mysql', 'mariadb'])
def test_044_sc001_what_the_file_holds_on_mysql_and_mariadb(tmp_path, engine):
    found = built(other(tmp_path, engine))
    tables = {t['name']: t for t in found['tables']}
    assert {n: t['type'] for n, t in tables.items()} == {'parent': 'BASE TABLE', 'child': 'BASE TABLE',
                                                         'old': 'BASE TABLE', 'twin': 'BASE TABLE', 'twin2': 'BASE TABLE',
                                                         'seen': 'VIEW'}
    child = tables['child']
    types = {c['name']: c['type'] for c in child['columns']}
    assert re.fullmatch(r'bigint(\(20\))? unsigned', types['parent_id'])
    assert types['at'] == 'datetime(3)' and types['kind'] == "enum('x','y')"
    rules = squeezed(' | '.join(c['def'] for c in child['constraints']))
    assert 'FOREIGN KEY (parent_id) REFERENCES parent (id)' in rules and 'UNIQUE KEY two (a, b)' in rules
    assert re.search(r'CHECK \(+a > 0', rules), rules
    assert {'two', 'falling'} <= {i['name'] for i in child['indexes']}
    assert 'KEY falling (b DESC)' in squeezed(child['def']) and 'ENGINE=InnoDB' in child['def']
    assert 'ENGINE=MyISAM' in tables['old']['def'] and 'CHARSET=utf8mb4' in tables['old']['def']
    assert 'AUTO_INCREMENT=' not in tables['parent']['def'] and 'AUTO_INCREMENT' in tables['parent']['def']
    for name, least in (('twin', 5), ('twin2', 7)):
        (check,) = [c['def'] for c in tables[name]['constraints'] if c['type'] == 'CHECK']
        assert f'> {least}' in check
    assert 'mã đơn' in tables['twin']['def']
    assert found['stamp']['engine'] == engine
    assert ('MariaDB' in found['stamp']['database_version']) == (engine == 'mariadb')


def test_044_sc002_what_the_file_holds_on_sqlite(tmp_path):
    found = built(other(tmp_path, 'sqlite'))
    tables = {t['name']: t for t in found['tables']}
    assert {n: t['type'] for n, t in tables.items()} == {'parent': 'table', 'child': 'table', 'firm': 'table', 'seen': 'view'}
    assert any(c['def'].startswith('FOREIGN KEY (parent_id) REFERENCES parent (id)') for c in tables['child']['constraints'])
    indexes = {i['name']: i['def'].lower() for i in tables['child']['indexes']}
    assert 'where gone is null' in indexes['part'] and 'lower(b)' in indexes['expr']
    assert tables['firm']['def'].lower().endswith('strict')


@pytest.mark.parametrize('engine', ON)
def test_044_sc001_sc002_migrate_reaches_nothing_else(tmp_path, engine):
    """With no network but a loopback of its own there is no route: each address is refused at once."""
    listed = 'cat /proc/net/route /proc/net/dev | sed "s/^/NET /"'
    done = command(other(tmp_path, engine, f'{ON[engine][2]}; env | sed "s/=.*//;s/^/VAR /"; {listed}; exit 1'))
    assert done.returncode == 1
    interfaces = re.findall(r'^NET +(\w+):', done.stderr, re.M)
    assert interfaces and not [i for i in interfaces if i.startswith(('eth', 'en', 'wl'))], done.stderr
    assert not re.search(r'^NET \w+\t[0-9A-F]{8}\t', done.stderr, re.M), done.stderr
    seen = set(re.findall(r'^VAR ((?:MYSQL|SQLITE|PG)\w*)', done.stderr, re.M))
    from test_schema_file import VARIABLES
    assert set(VARIABLES[engine]) <= seen


@pytest.mark.parametrize('engine', ON)
def test_044_sc003_same_bytes_failures_and_nothing_left(tmp_path, engine):
    repo = other(tmp_path, engine)
    built(repo)             # fetches the images
    first, before = (repo / FILE).read_bytes(), there()
    (repo / FILE).unlink()
    built(repo)
    assert (repo / FILE).read_bytes() == first and left(before) == []
    wrong = [f'{ON[engine][2]}; exit 3', 'true']
    if engine == 'sqlite':
        wrong += [RUN_SQLITE.replace("os.environ['SQLITE_DATABASE']", "'database.sqlite'"), 'rm "$SQLITE_DATABASE"']
    for number, migrate in enumerate(wrong):
        bad = other(tmp_path, engine, migrate, name=f'bad{number}')
        (bad / 'docs' / 'diagrams').mkdir(parents=True, exist_ok=True)
        (bad / FILE).write_bytes(first)
        done = command(bad)
        assert done.returncode == 1 and (bad / FILE).read_bytes() == first, (migrate, done.stdout + done.stderr)
        assert ('exit 3' if number == 0 else 'left no table') in done.stderr, done.stderr
    assert left(before) == []


@pytest.mark.parametrize('engine, image, named', [
    ('mysql', 'postgres:17', 'MySQL'), ('mysql', 'mariadb:11', 'MySQL'), ('mysql', 'busybox:1.37', 'MySQL'),
    ('mysql', 'mariadb:10.6', 'MySQL'), ('mariadb', 'mysql:8.0', 'MariaDB')])
def test_044_sc004_an_image_of_another_engine(tmp_path, engine, image, named):
    done = command(other(tmp_path, engine, image=image))
    assert done.returncode == 2 and f'{image} is not {named}' in done.stderr, done.stderr


def test_044_sc004_mysql_is_not_postgresql(tmp_path):
    repo = scratch(tmp_path)
    path = repo / '.claude' / 'kit.yml'
    path.write_text(re.sub(r'image: \S+', 'image: mysql:8.0', path.read_text(encoding='utf-8')), encoding='utf-8')
    commit(repo)
    done = command(repo)
    assert done.returncode == 2 and 'mysql:8.0 is not PostgreSQL' in done.stderr, done.stderr


def test_044_an_old_mariadb_whose_server_is_called_mysqld(tmp_path):
    repo = other(tmp_path, 'mariadb', image='mariadb:10.6')
    path = repo / '.claude' / 'kit.yml'
    path.write_text(path.read_text(encoding='utf-8').replace('runner: mariadb:11', 'runner: mariadb:10.6'), encoding='utf-8')
    commit(repo)
    assert 'MariaDB' in built(repo)['stamp']['database_version']


def test_044_an_index_on_an_expression_alone_is_listed_on_mysql(tmp_path):
    repo = other(tmp_path, 'mysql')
    (repo / 'db' / '1.sql').write_bytes(b"create table t(id int primary key, name varchar(9), key plain (name), "
                                        b"key lowered ((lower(name))));\n")
    commit(repo)
    (table,) = built(repo)['tables']
    indexes = {i['name']: i['def'] for i in table['indexes']}
    assert sorted(indexes) == ['PRIMARY', 'lowered', 'plain'] and 'lower(`name`)' in indexes['lowered']


def test_044_a_sequence_of_mariadb_is_no_table(tmp_path):
    repo = other(tmp_path, 'mariadb')
    (repo / 'db' / '1.sql').write_bytes(b'create sequence numbers;\n')
    commit(repo)
    done = command(repo)
    assert done.returncode == 1 and 'left no table' in done.stderr, done.stdout + done.stderr


def test_044_the_tables_an_r_tree_keeps_are_left_out(tmp_path):
    repo = other(tmp_path, 'sqlite')
    (repo / 'db' / '1.sql').write_bytes(b'create table a_node(id int); create virtual table rt using rtree(id, x, y);\n')
    commit(repo)
    assert [t['name'] for t in built(repo)['tables']] == ['a_node', 'rt']


def test_044_a_foreign_key_the_reader_cannot_read_says_the_remedy(tmp_path):
    repo = other(tmp_path, 'sqlite')
    (repo / 'db' / '1.sql').write_bytes(b'create table p(id integer primary key); create table c(p_id int references p);\n')
    commit(repo)
    done = command(repo)
    assert done.returncode == 1 and 'references parent(id)' in done.stderr, done.stderr
