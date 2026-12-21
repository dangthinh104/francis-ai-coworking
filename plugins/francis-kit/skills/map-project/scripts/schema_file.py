#!/usr/bin/env python3
"""Build a project's database schema from its migrations and write docs/diagrams/schema.json (specs 043, 044).

Usage: schema_file.py [--repo DIR] [--project NAME]

Reads the entry `schema` of .claude/kit.yml and the project's files as HEAD holds them, runs the
migrations in a container against an empty temporary database that nothing but these containers can
reach (PostgreSQL, MySQL, MariaDB or SQLite), reads the schema with tbls, and removes what it created.
It never connects to a real database.
How to write the entry: references/schema-file.md of the plugin.

Exit 0 when the file was written or is current. Exit 1 when the migrations or the reader failed, or the
run was stopped. Exit 2 when it could not start. On 1 and 2 the file is left as it was.
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'kit-init' / 'scripts'))
import kit_programs  # noqa: E402
import kit_schema  # noqa: E402

LIMIT = 600             # seconds, from the moment the images are on the machine
ANSWER = 60             # seconds docker may take for a question, before the run and while cleaning up
SHOWN = 100_000         # bytes of a step's output, from its end
READER = ('ghcr.io/k1low/tbls:v1.97.0'
          '@sha256:4d602901a7f47821735d4cf75faf528ee300c40a4ed56dcd88c4cabf8403d1c3')
LABEL = 'francis-kit.schema'
NEXT_ID = re.compile(r'(\n\)[^\n]*? ENGINE=\w+) AUTO_INCREMENT=(?:\d+|\[Redacted by tbls\])')      # there only where rows are
KEY_LINE = re.compile(r'^  ((?:UNIQUE |FULLTEXT |SPATIAL )?KEY `((?:[^`]|``)+)` .*?),?$', re.M)
COPY = 'kit-schema'     # the directory of the copy in the container of the migrations
SQLITE = '/kit-schema-database'        # a volume of the container of the migrations, which the reader mounts too
# What `migrate` sees, and how the reader is told of the same database.
VARIABLES = {
    'postgresql': {'PGHOST': '127.0.0.1', 'PGPORT': '5432', 'PGDATABASE': 'schema', 'PGUSER': 'postgres',
                   'PGPASSWORD': 'schema'},
    'mysql': {'MYSQL_HOST': '127.0.0.1', 'MYSQL_TCP_PORT': '3306', 'MYSQL_DATABASE': 'app', 'MYSQL_USER': 'root',
              'MYSQL_PWD': 'schema'},
    'sqlite': {'SQLITE_DATABASE': f'{SQLITE}/schema.sqlite'},
}
VARIABLES['mariadb'] = VARIABLES['mysql']
ADDRESS = {
    'postgresql': 'postgres://{PGUSER}:{PGPASSWORD}@{PGHOST}:{PGPORT}/{PGDATABASE}?sslmode=disable',
    'mysql': 'mysql://{MYSQL_USER}:{MYSQL_PWD}@{MYSQL_HOST}:{MYSQL_TCP_PORT}/{MYSQL_DATABASE}',
    'sqlite': 'sqlite://{SQLITE_DATABASE}',
}
ADDRESS['mariadb'] = ADDRESS['mysql']
# What the image of the server wants to make the database.
SERVER = {
    'postgresql': {'POSTGRES_USER': 'postgres', 'POSTGRES_DB': 'schema', 'POSTGRES_PASSWORD': 'schema'},
    'mysql': {'MYSQL_ROOT_PASSWORD': 'schema', 'MYSQL_DATABASE': 'app'},
}
SERVER['mariadb'] = SERVER['mysql']
# Shell that succeeds in an image of the engine only. MariaDB also answers to the name mysqld.
IS_IT = {
    'postgresql': 'command -v postgres && command -v pg_isready',
    'mysql': 'said=$(mysqld --version) && case $said in *MariaDB*) exit 1;; esac',
    'mariadb': 'case $(mariadbd --version || mysqld --version) in *MariaDB*) ;; *) exit 1;; esac',
}
# Shell that succeeds once the database answers. By its address: while an image makes the database, its
# server listens on a socket only.
READY = {
    'postgresql': 'pg_isready -q -h 127.0.0.1 -U postgres -d schema',
    'mysql': 'client=$(command -v mariadb || command -v mysql) && MYSQL_PWD=schema "$client" -h 127.0.0.1 -P 3306 '
             '-u root app -e "select 1"',
}
READY['mariadb'] = READY['mysql']
# Every relation of the kinds 043/FR-004 names, as (schema, name): the reader writes both as one dotted name.
RELATIONS = ("select coalesce(json_agg(json_build_array(n.nspname, c.relname)), '[]') from pg_class c "
             "join pg_namespace n on n.oid = c.relnamespace where c.relkind in ('r', 'p', 'v', 'm', 'f')")
# The docker client writes the proxies of the caller's docker config into every container it starts.
PROXIES = 'unset {0} {1}; '.format(*(' '.join(case(p) for p in ('http_proxy', 'https_proxy', 'ftp_proxy', 'no_proxy',
                                                                'all_proxy')) for case in (str.lower, str.upper)))


class CannotStart(Exception):
    """Exit 2."""


class NoAnswer(CannotStart):
    """Docker was asked before the run, or while cleaning up, and stayed silent."""


class Failed(Exception):
    """Exit 1."""


def stopped(*_):
    raise KeyboardInterrupt


def printed(*parts):
    text = '\n'.join(('[...] ' if len(p) > SHOWN else '') + p[-SHOWN:].decode('utf-8', 'replace').strip()
                     for p in parts if p and p.strip())
    return f':\n{text}' if text else ''


class Run:
    """One run: the time it has left, and what it created."""

    def __init__(self, program):
        self.program = program
        self.id = uuid.uuid4().hex[:12]
        self.started = self.end = None

    def start_clock(self):
        self.started = int(time.time())
        self.end = time.monotonic() + LIMIT

    def docker(self, *args, stdin=None, what='', limit=None):
        """Run docker within `limit`, or the time left: (exit status, standard output, standard error) as bytes."""
        left = limit if self.end is None or limit else max(self.end - time.monotonic(), 0.01)
        # Ctrl-C reaches this process alone, which then stops docker itself.
        apart = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:

            def said():
                found = []
                for stream in (out, err):
                    stream.seek(0)
                    found.append(stream.read())
                return found
            process = subprocess.Popen([self.program, *args], stdin=stdin or subprocess.DEVNULL, stdout=out, stderr=err,
                                       **apart)
            try:
                process.wait(timeout=left)
            except subprocess.TimeoutExpired:
                if self.end is None:
                    raise NoAnswer(f'docker {args[0]} did not answer within {left} seconds') from None
                raise Failed(f'{what or args[0]} was still running when the {LIMIT} seconds of a run ended'
                             + printed(*said())) from None
            except KeyboardInterrupt:
                raise KeyboardInterrupt(printed(*said())) from None
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
            return (process.returncode, *said())

    def ask(self, *args):
        """A question to docker before the run: its output, or CannotStart."""
        code, out, err = self.docker(*args, limit=ANSWER)
        if code:
            raise CannotStart('Docker does not answer' + printed(err))
        return out

    def labels(self):
        return ['--label', f'{LABEL}={self.started}', '--label', f'{LABEL}.run={self.id}']

    def remove(self):
        """Every container of this run with its volumes; what went wrong, or '' (043/FR-009)."""
        self.end = None
        quiet, why = 0, ''
        try:
            for _ in range(10):
                code, out, err = self.docker('ps', '-aq', '--filter', f'label={LABEL}.run={self.id}', limit=ANSWER)
                found = out.decode().split()
                if code:
                    why = printed(err)
                elif found:
                    quiet = 0
                    why = printed(self.docker('rm', '-f', '-v', *found, limit=ANSWER)[2])
                else:
                    quiet += 1
                    if quiet == 2:      # a container whose creation was interrupted can appear a moment later
                        return ''
                time.sleep(0.3)
        except NoAnswer as exc:
            why = f': {exc}'
        return (f'containers of this run may be left{why}\nlist them with: docker ps -a --filter label={LABEL}.run={self.id}')


def remove_killed(run):
    """What a killed run of any project left: whatever is older than a run may last (043/FR-009)."""
    oldest = time.time() - LIMIT
    listed = run.ask('ps', '-a', '--filter', f'label={LABEL}', '--format', f'{{{{.ID}}}} {{{{.Label "{LABEL}"}}}}')
    rows = [line.split() for line in listed.decode().splitlines()]
    old = [row[0] for row in rows if len(row) == 2 and row[1].isdigit() and int(row[1]) < oldest]
    if old:
        run.docker('rm', '-f', '-v', *old, limit=ANSWER)
    for folder in Path(tempfile.gettempdir()).glob(kit_schema.FOLDER + '*'):
        made = folder.name[len(kit_schema.FOLDER):].split('-')[0]
        if made.isdigit() and int(made) < oldest and not folder.is_symlink():
            shutil.rmtree(folder, ignore_errors=True)


def entry_of(repo, commit, name):
    """(the project's root, its entry) as the commit holds them, or CannotStart."""
    data, problem = kit_schema.manifest_at(repo, commit)
    if problem:
        raise CannotStart(problem)
    projects = kit_schema.projects_of(data)
    if name is None and len(projects) == 1:
        name = projects[0].get('name')
    project = next((p for p in projects if p.get('name') == name), None)
    if project is None:
        names = ', '.join(str(p.get('name')) for p in projects)
        raise CannotStart(f'name one project of the manifest with --project: {names}')
    if 'schema' not in project:
        raise CannotStart(f'{name} has no schema entry in .claude/kit.yml as committed: write it, as '
                          'references/schema-file.md says, and commit it')
    wrong = kit_schema.problems(project['schema'])
    if wrong:
        raise CannotStart('; '.join(wrong))
    root = project.get('root')
    whole = (repo / root).resolve() if isinstance(root, str) and '\0' not in root else None
    if whole is None or (whole != repo and repo not in whole.parents):
        raise CannotStart(f'{name}: root must be a path inside the repository')
    return '.' if whole == repo else whole.relative_to(repo).as_posix(), kit_schema.normal(project['schema'])


def pack(repo, commit, target):
    """The commit's files, byte for byte, as a tar with everything under COPY."""
    listed = kit_schema.git(repo, 'ls-tree', '-r', '-z', '--full-tree', commit)
    if listed is None:
        raise CannotStart('git cannot read the commit')
    rows = []
    for line in filter(None, listed.split('\0')):
        facts, path = line.split('\t', 1)
        mode, kind, blob = facts.split()
        if kind == 'blob':          # a submodule is a commit of another repository
            rows.append((mode, blob, path))
    with tempfile.TemporaryFile() as wanted, tarfile.open(target, 'w') as tar:
        wanted.write(''.join(f'{blob}\n' for _, blob, _ in rows).encode())
        wanted.seek(0)
        with subprocess.Popen([kit_programs.git(), 'cat-file', '--batch'], cwd=repo, stdin=wanted,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as reader:
            for mode, _, path in rows:
                head = reader.stdout.readline().split()
                if len(head) != 3:
                    raise CannotStart(f'git cannot read {path} of the commit')
                body = reader.stdout.read(int(head[2]))
                reader.stdout.read(1)
                info = tarfile.TarInfo(f'{COPY}/{path}')
                if mode == '120000':
                    info.type, info.linkname = tarfile.SYMTYPE, body.decode('utf-8', 'surrogateescape')
                    tar.addfile(info)
                else:
                    info.size, info.mode = len(body), 0o755 if mode == '100755' else 0o644
                    tar.addfile(info, BytesIO(body))


def fetch(run, image):
    if run.docker('image', 'inspect', image, limit=ANSWER)[0] == 0:
        return
    print(f'fetching {image}', flush=True)
    code, _, err = run.docker('pull', '-q', image)
    if code:
        raise CannotStart(f'the image {image} is not on this machine and cannot be fetched' + printed(err))


def start_database(run, engine, image):
    """The container of an empty database that answers. It has no network but its own loopback (043/FR-003)."""
    code, _, err = run.docker('run', '--rm', *run.labels(), '--network', 'none', '--entrypoint', 'sh', image, '-c',
                              IS_IT[engine], what='the image of the database')
    if code == 125:         # docker's own failure, not the image's
        raise CannotStart(f'Docker cannot run {image}' + printed(err))
    if code:
        raise CannotStart(f'{image} is not {kit_schema.ENGINES[engine]}, the engine the entry names')
    code, out, err = run.docker('run', '-d', *run.labels(), '--network', 'none', *passed(SERVER[engine]), image,
                                what='the database')
    if code:
        raise Failed('the database did not start' + printed(err))
    database = out.decode().strip()
    while True:
        if run.docker('exec', database, 'sh', '-c', READY[engine], what='the start of the database')[0] == 0:
            return database
        if run.docker('inspect', '-f', '{{.State.Running}}', database)[1].strip() != b'true':
            raise Failed('the database stopped while starting' + printed(*run.docker('logs', database)[1:]))
        time.sleep(0.5)


def passed(variables):
    return [part for k, v in variables.items() for part in ('-e', f'{k}={v}')]


def migrate(run, database, entry, root, archive):
    """Run the project's command on a copy of the commit (043/FR-001, FR-002, FR-003): (its container, its output)."""
    if database:
        place, before = ['--network', f'container:{database}'], PROXIES
    else:
        place, before = ['--network', 'none', '-v', SQLITE], PROXIES + ': > "$SQLITE_DATABASE"; '
    code, out, err = run.docker(
        'create', *run.labels(), *place, '--user', '0:0',
        '--workdir', f'/{COPY}' if root == '.' else f'/{COPY}/{root}', *passed(VARIABLES[entry['engine']]),
        '--entrypoint', 'sh', entry['runner'], '-c', before + entry['migrate'])
    if code:
        raise Failed('the container of the migrations could not be made' + printed(err))
    container = out.decode().strip()
    with open(archive, 'rb') as tar:
        code, _, err = run.docker('cp', '-', f'{container}:/', stdin=tar, what='the copy of the commit')
    if code:
        raise Failed('the commit could not be copied into the container' + printed(err))
    code, out, err = run.docker('start', '-a', container, what='migrate')
    if code:
        raise Failed(f'migrate failed (exit {code})' + printed(out, err))
    return container, printed(out, err)


def mend(table):
    """What the reader gets wrong of a MySQL or MariaDB table, set right from the table's own definition."""
    table['def'] = NEXT_ID.sub(r'\1', table['def'])
    # MariaDB names a check after its column, and the reader gives it to every table with a check of that name.
    whole, kept = ''.join(table['def'].split()), []
    for rule in table.get('constraints') or []:
        if rule['type'] != 'CHECK' or (''.join(rule['def'].split()) in whole and rule not in kept):
            kept.append(rule)
    if kept:
        table['constraints'] = kept
    else:
        table.pop('constraints', None)
    # The reader leaves out an index that holds expressions only.
    known = {i['name'] for i in table.get('indexes') or []}
    for line, name in KEY_LINE.findall(table['def']):
        name = name.replace('``', '`')
        if name not in known:
            table['indexes'] = [*(table.get('indexes') or []),
                                {'name': name, 'def': line, 'table': table['name'], 'columns': []}]


def listed(run, database, schemas):
    """The dotted names of the relations of `schemas`, as the database lists them (043/FR-004)."""
    code, out, err = run.docker('exec', *passed(VARIABLES['postgresql']), database, 'psql', '-X', '-At',
                                '-v', 'ON_ERROR_STOP=1', '-c', RELATIONS, what='the list of the tables')
    try:
        pairs = json.loads(out.decode('utf-8')) if code == 0 else None
        wanted = {f'{s}.{t}' for s, t in pairs if s in schemas}
        others = {f'{s}.{t}': (s, t) for s, t in pairs if s not in schemas}
    except (ValueError, TypeError):
        pairs = None
    if pairs is None:
        raise Failed(f'the database did not list its tables (exit {code})' + printed(out, err))
    both = sorted(wanted & set(others))
    if both:
        raise Failed('the reader gives one name to a table of ' + ', '.join(schemas) + ' and to one of another schema, '
                     'and cannot tell them apart: ' + '; '.join(f'{n} is also "{others[n][0]}"."{others[n][1]}"'
                                                               for n in both)
                     + '\nrename one of them, or name its schema in schemas too')
    return wanted


def read_schema(run, place, engine, wanted):
    """(version, tables, relations) as tbls reads them, sorted by name (043/FR-004, 044/FR-003, FR-004).

    `place` is how the reader's container reaches the database. `wanted` holds the names to keep, None on an
    engine without schemas.
    """
    address = ADDRESS[engine].format(**VARIABLES[engine])
    code, out, err = run.docker('run', '--rm', *run.labels(), *place, READER, 'out', address, '-t', 'json',
                                what='the reader')
    if code:
        hint = ('\nwrite the column in each foreign key: `references parent(id)`, not `references parent`'
                if engine == 'sqlite' and b'name "to": converting NULL' in out + err else '')
        raise Failed(f'the reader failed (exit {code})' + printed(out, err) + hint)

    def ours(name):
        if wanted is None:
            return not (engine == 'sqlite' and name.startswith('sqlite_'))
        return name in wanted
    try:
        data = json.loads(out.decode('utf-8'))
        tables = []
        for table in data['tables'] or []:
            if ours(table['name']):
                table.pop('triggers', None)         # out of scope of 043
                if engine in ('mysql', 'mariadb') and table.get('def'):
                    mend(table)
                for key in ('indexes', 'constraints'):
                    if table.get(key):
                        table[key].sort(key=lambda x: (x['name'], x.get('def', '')))
                tables.append(table)
        if engine == 'mariadb':
            tables = [t for t in tables if t['type'] != 'SEQUENCE']
        if engine == 'sqlite':      # an R-Tree keeps its rows in three tables of its own
            trees = [t['name'] for t in tables if re.search(r'\busing\s+rtree', t.get('def') or '', re.I)]
            inner = {f'{name}_{part}' for name in trees for part in ('node', 'parent', 'rowid')}
            tables = [t for t in tables if t['name'] not in inner]
        relations = [r for r in data.get('relations') or [] if ours(r['table']) and ours(r['parent_table'])]
        relations.sort(key=lambda r: (r['table'], r['columns'], r['parent_table'], r.get('def', '')))
        # Without the processor and the compiler, which differ from one machine to another.
        return data['driver']['database_version'].split(' on ')[0], sorted(tables, key=lambda t: t['name']), relations
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise Failed(f'the reader printed something else than a schema ({type(exc).__name__})') from None


def is_view(table):
    return 'VIEW' in table['type'].upper()


def same_but_commit(path, document):
    """043/FR-006."""
    try:
        old = json.loads(path.read_text(encoding='utf-8'))
        old['stamp']['commit'] = document['stamp']['commit']
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return False
    return old == document


def write(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix='.schema-', suffix='.tmp')
    try:
        with os.fdopen(handle, 'wb') as out:
            out.write((json.dumps(document, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))
        os.chmod(name, 0o644)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def start(repo, name):
    """Everything that can refuse before a container is made (043/FR-008)."""
    commit = (kit_schema.git(repo, 'rev-parse', '--verify', '-q', 'HEAD') or '').strip()
    if not commit:
        raise CannotStart('the repository has no commit')
    root, entry = entry_of(repo, commit, name)
    files, problem = kit_schema.migration_files(repo, commit, root, entry['migrations'])
    if problem:
        raise CannotStart(problem)
    for pattern, found in files.items():
        if not found:
            raise CannotStart(f'the pattern {pattern!r} of schema.migrations matches no file of the commit')
    target = repo / root / kit_schema.SCHEMA_FILE
    if repo not in target.parent.resolve().parents:
        raise CannotStart(f'{target.parent} leads out of the repository')
    program = kit_programs.find_program('docker')
    if program is None:
        raise CannotStart('Docker is not on the PATH')
    run = Run(program)
    if run.ask('version', '--format', '{{.Server.Os}}').strip() != b'linux':
        raise CannotStart('Docker does not run Linux containers here')
    remove_killed(run)
    for image in dict.fromkeys(filter(None, (entry.get('image'), entry['runner'], READER))):
        fetch(run, image)
    return run, commit, root, entry, files, target


def build(repo, name):
    run, commit, root, entry, files, target = start(repo, name)
    run.start_clock()
    folder = Path(kit_schema.temporary(run.started))
    left = ''
    try:
        pack(repo, commit, folder / 'commit.tar')
        engine, schemas = entry['engine'], entry.get('schemas')
        database = start_database(run, engine, entry['image']) if 'image' in entry else None
        container, said = migrate(run, database, entry, root, folder / 'commit.tar')
        place = ['--network', f'container:{database}'] if database else ['--network', 'none', '--volumes-from', container]
        wanted = listed(run, database, schemas) if schemas is not None else None
        version, tables, relations = read_schema(run, place, engine, wanted)
        views = sum(is_view(t) for t in tables)
        if views == len(tables):
            where = ', '.join(schemas) if schemas else 'the file SQLITE_DATABASE names' if engine == 'sqlite' else \
                'the temporary database'
            raise Failed(f'migrate left no table in {where}' + said)
    finally:
        # A second Ctrl-C must not leave half of it behind.
        handlers = {s: signal.signal(s, signal.SIG_IGN) for s in (signal.SIGINT, signal.SIGTERM)}
        try:
            left = run.remove()
            if left:
                print(left, file=sys.stderr)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            for number, handler in handlers.items():
                signal.signal(number, handler)

    if left:
        raise Failed('the run did not clean up after itself')
    document = {'stamp': {'commit': commit, **entry, 'database_version': version, 'reader': READER,
                          'migrations_hash': kit_schema.hash_of(files)},
                'tables': tables, 'relations': relations}
    shown = f'{target.relative_to(repo).as_posix()}'
    named = '' if engine == 'postgresql' else kit_schema.ENGINES[engine] + ' '     # PostgreSQL says its own name
    counts = f'{len(tables) - views} tables, {views} views, {named}{version}'
    if same_but_commit(target, document):
        print(f'{shown} is current: {counts}')
    else:
        try:
            write(target, document)
        except OSError as exc:
            raise Failed(f'{shown} could not be written: {exc}') from None
        print(f'{shown} written from {commit[:10]}: {counts}')


def main(argv=None):
    """A crash is never a verdict: it exits 2."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    try:
        return _main(argv)
    except Exception as exc:
        print(f'crashed: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2


def _main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--repo', type=Path, default=Path('.'))
    ap.add_argument('--project', metavar='NAME', help='needed where the manifest lists several')
    args = ap.parse_args(argv)
    signal.signal(signal.SIGTERM, stopped)
    try:
        top = kit_schema.git(args.repo, 'rev-parse', '--show-toplevel') if args.repo.is_dir() else None
        if top is None:
            raise CannotStart(f'{args.repo} is not in a git repository')
        build(Path(top.rstrip('\r\n')).resolve(), args.project)
        return 0
    except Failed as exc:
        code, said = 1, str(exc)
    except KeyboardInterrupt as exc:
        code, said = 1, f'stopped{exc}'
    except (CannotStart, OSError) as exc:
        code, said = 2, f'cannot start: {exc}'
    print(f'{said}\n{kit_schema.SCHEMA_FILE} was left as it was', file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(main())
