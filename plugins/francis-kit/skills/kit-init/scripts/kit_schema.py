"""The entries `schema` and `rating` of a project in .claude/kit.yml, and the schema file (specs 043 to 047).

Shared by the command that writes the file (map-project/scripts/schema_file.py), the one that rates it
(schema_rating.py), the doctor (S01, S22) and cite_refs.py, which leaves the file alone.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import kit_programs
import kit_spec

SCHEMA_FILE = 'docs/diagrams/schema.json'
FOLDER = 'francis-kit-schema-'      # then the second it was made: the next run removes an old one
ENGINES = {'postgresql': 'PostgreSQL', 'mysql': 'MySQL', 'mariadb': 'MariaDB', 'sqlite': 'SQLite'}
PARTS = ('engine', 'image', 'runner', 'migrate', 'migrations', 'schemas')
RULES = ('Q1', 'Q2', 'C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7', 'B1', 'B2', 'B3', 'B4', 'B5')     # of the rating
TENANT_RULES = ('T1', 'T2', 'T3')       # of the tenant (047); T4 is only listed, and cannot be accepted
FRAMEWORKS = ('laravel',)
RATING = ('framework', 'leave_out', 'money', 'accepted', 'tenant')
ACCEPTED = ('rule', 'why', 'by', 'date', 'on')
TENANT = ('column', 'table', 'without')
IMAGE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._/:-]*(?:@sha256:[0-9a-f]{64})?')


def git(repo, *args, env=None):
    """The standard output of git as text, or None where it fails."""
    done = subprocess.run([kit_programs.git(), *args], cwd=repo, capture_output=True,
                          env={**os.environ, **env} if env else None)
    return None if done.returncode else done.stdout.decode('utf-8', 'surrogateescape')


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and '\0' not in value


def _texts(value):
    return isinstance(value, list) and bool(value) and all(map(_text, value))


def temporary(second=None):
    """A temporary directory whose name says when it was made."""
    return tempfile.mkdtemp(prefix=f'{FOLDER}{int(second or time.time())}-')


def _pinned(image):
    if '@sha256:' in image:
        return True
    _, colon, tag = image.rsplit('/', 1)[-1].partition(':')
    return bool(colon) and tag not in ('', 'latest')


def required(engine):
    return [k for k in PARTS if k != 'schemas' and not (k == 'image' and engine == 'sqlite')]


def problems(entry):
    """What S01 says of the entry (043/FR-010): a list, empty where it is whole."""
    if not isinstance(entry, dict):
        return ['schema must be a mapping with ' + ', '.join(required(None))]
    found = []
    engine = entry.get('engine')
    if 'engine' in entry and not (isinstance(engine, str) and engine in ENGINES):
        found.append(f'schema.engine must be one of {", ".join(ENGINES)}')
        engine = None
    if engine == 'sqlite' and 'image' in entry:
        found.append('schema.image has no use with engine sqlite, which has no server: leave it out')
    if engine not in (None, 'postgresql') and 'schemas' in entry:
        found.append(f'schema.schemas has no use with engine {engine}: leave it out')
    unknown = sorted(str(k) for k in entry if k not in PARTS)
    if unknown:
        found.append(f'schema: unknown keys: {", ".join(unknown)}')
    missing = [k for k in required(engine) if k not in entry]
    if missing:
        found.append(f'schema lacks {", ".join(missing)}')
    for key in ('image', 'runner'):
        if key in entry and not (isinstance(entry[key], str) and IMAGE.fullmatch(entry[key])):
            found.append(f'schema.{key} must be the name of a Docker image')
        elif key == 'image' and key in entry and not _pinned(entry[key]):
            found.append(f'schema.image {entry[key]!r} names no version: give the tag production runs '
                         '(postgres:17) or a digest')
    if 'migrate' in entry and not _text(entry['migrate']):
        found.append('schema.migrate must be a command')
    for key in ('migrations', 'schemas'):
        if key in entry and not _texts(entry[key]):
            found.append(f'schema.{key} must be a non-empty list of strings')
    if _texts(entry.get('migrations')):
        outside = [p for p in entry['migrations'] if p.startswith('/') or '..' in p.split('/')]
        if outside:
            found.append(f"schema.migrations must stay under the project's root: {', '.join(outside)}")
    return found


def _date(value):
    if isinstance(value, datetime.date):        # YAML reads 2026-12-14 as one
        return not isinstance(value, datetime.datetime)
    try:
        return isinstance(value, str) and datetime.datetime.strptime(value, '%Y-%m-%d').strftime('%Y-%m-%d') == value
    except ValueError:
        return False


def _items(found):
    """YAML reads the bare key `on` as true."""
    if not isinstance(found, list):
        return found
    return [{'on' if k is True else k: v for k, v in i.items()} if isinstance(i, dict) else i for i in found]


def accepted_of(entry):
    """The list `accepted` of an entry `rating`."""
    return _items(entry.get('accepted', []))


def without_of(tenant):
    """The list `without` of a part `tenant`."""
    return _items(tenant.get('without', []))


def tenant_problems(tenant):
    """What S01 says of the part `tenant` of an entry `rating` (047/FR-001)."""
    if not isinstance(tenant, dict):
        return ['rating.tenant must be a mapping with column and table']
    found = []
    unknown = sorted(str(k) for k in tenant if k not in TENANT)
    if unknown:
        found.append(f'rating.tenant: unknown keys: {", ".join(unknown)}')
    found += [f'rating.tenant lacks {key}' for key in ('column', 'table') if key not in tenant]
    found += [f'rating.tenant.{key} must be a text' for key in ('column', 'table')
              if key in tenant and not _text(tenant[key])]
    without = without_of(tenant)
    if not isinstance(without, list):
        return found + ['rating.tenant.without must be a list']
    for number, item in enumerate(without, 1):
        label = f'rating.tenant.without[{number}]'
        if not isinstance(item, dict):
            found.append(f'{label} must be a mapping with on and why')
            continue
        unknown = sorted(str(k) for k in item if k not in ('on', 'why'))
        if unknown:
            found.append(f'{label}: unknown keys: {", ".join(unknown)}')
        found += [f'{label}: {key} must be a text' for key in ('on', 'why') if not _text(item.get(key))]
    return found


def rating_problems(project):
    """What S01 says of the entry `rating` of a project (045/FR-012)."""
    entry = project['rating']
    found = [] if 'schema' in project else ['rating needs a schema entry, whose file it rates']
    if not isinstance(entry, dict):
        return found + ['rating must be a mapping with ' + ', '.join(RATING)]
    unknown = sorted(str(k) for k in entry if k not in RATING)
    if unknown:
        found.append(f'rating: unknown keys: {", ".join(unknown)}')
    if 'framework' in entry and entry['framework'] not in FRAMEWORKS:
        found.append(f'rating.framework must be one of {", ".join(FRAMEWORKS)}')
    for key in ('leave_out', 'money'):
        if key in entry and not _texts(entry[key]):
            found.append(f'rating.{key} must be a non-empty list of strings')
    if 'tenant' in entry:
        found += tenant_problems(entry['tenant'])
    accepted = accepted_of(entry)
    if not isinstance(accepted, list):
        return found + ['rating.accepted must be a list']
    for number, item in enumerate(accepted, 1):
        label = f'rating.accepted[{number}]'
        if not isinstance(item, dict):
            found.append(f'{label} must be a mapping with rule, why, by and date')
            continue
        unknown = sorted(str(k) for k in item if k not in ACCEPTED)
        if unknown:
            found.append(f'{label}: unknown keys: {", ".join(unknown)}')
        rule = item.get('rule')
        if rule == 'T4':
            found.append(f'{label}: T4 is listed for a person to decide and counted nowhere, so it cannot be accepted')
        elif rule in TENANT_RULES and 'tenant' not in entry:
            found.append(f'{label}: {rule} is a rule of the part tenant, which the entry does not have')
        elif rule not in RULES + TENANT_RULES:
            found.append(f'{label}: rule must be one of {", ".join(RULES + TENANT_RULES)}')
        found += [f'{label}: {key} must be a text' for key in ('why', 'by') if not _text(item.get(key))]
        if not _date(item.get('date')):
            found.append(f'{label}: date must be a day such as 2026-12-14')
        if 'on' in item and not _texts(item['on']):
            found.append(f'{label}: on must be a non-empty list of strings')
    return found


def normal(entry):
    """The parts of a whole entry as the stamp holds them."""
    whole = {'schemas': ['public'], **entry} if entry['engine'] == 'postgresql' else entry
    return {k: whole[k] for k in PARTS if k in whole}


def manifest_at(repo, commit):
    """(manifest, None) as the commit holds it, or (None, why)."""
    from kit_doctor import load_yaml        # the doctor imports this module
    text = git(repo, 'show', f'{commit}:.claude/kit.yml')
    if text is None:
        return None, 'the commit holds no .claude/kit.yml'
    # Read as the doctor reads the file, so that both judge one text.
    data, problem = load_yaml(kit_spec.decode(text.encode('utf-8', 'surrogateescape')))
    return data, f'.claude/kit.yml {problem}' if problem else None


def projects_of(data):
    found = data.get('projects') if isinstance(data, dict) else None
    return [p for p in found if isinstance(p, dict)] if isinstance(found, list) else []


def migration_files(repo, commit, root, patterns):
    """({pattern: [(path from the root, blob id)]}, None) at the commit, matched by git, or (None, why)."""
    folder = temporary()
    try:
        env = {'GIT_INDEX_FILE': str(Path(folder) / 'index')}       # the person's own index is not touched
        if git(repo, 'read-tree', commit if root == '.' else f'{commit}:{root}', env=env) is None:
            return None, f'git cannot read {root} of the commit'
        found = {}
        for pattern in patterns:
            listed = git(repo, 'ls-files', '-s', '-z', '--full-name', '--', f':(top,glob){pattern}', env=env)
            if listed is None:
                return None, f'git cannot read the pattern {pattern!r}'
            found[pattern] = [(line.split('\t', 1)[1], line.split()[1]) for line in listed.split('\0') if line]
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return found, None


def hash_of(found):
    """One hash over the paths and contents of the migration files (043/FR-005)."""
    digest = hashlib.sha256()
    for path, blob in sorted({f for files in found.values() for f in files}):
        digest.update(f'{path}\0{blob}\n'.encode('utf-8', 'surrogateescape'))
    return 'sha256:' + digest.hexdigest()


def read_stamp(path):
    """(stamp, None) of the schema file, or (None, why there is none)."""
    if not path.is_file():
        return None, f'{SCHEMA_FILE} is missing'
    try:
        stamp = json.loads(path.read_text(encoding='utf-8'))['stamp']
        if isinstance(stamp, dict):
            return stamp, None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return None, f'{SCHEMA_FILE} cannot be read as a schema file'


def behind(repo, root, name):
    """(findings, why skipped) of S22 (043/FR-011): what the schema file was built from, against HEAD."""
    if git(repo, 'rev-parse', '--verify', '-q', 'HEAD') is None:
        return [], 'no commit to compare with'
    data, problem = manifest_at(repo, 'HEAD')
    if problem:
        return [], problem
    entry = next((p['schema'] for p in projects_of(data) if p.get('name') == name and 'schema' in p), None)
    if entry is None:
        return [], 'the schema entry of .claude/kit.yml is not committed'
    if problems(entry):
        return [], 'the schema entry is not whole, which S01 reports'
    now = normal(entry)
    files, problem = migration_files(repo, 'HEAD', '.' if root == repo else root.relative_to(repo).as_posix(),
                                     now['migrations'])
    if problem:
        return [], problem
    stamp, problem = read_stamp(root / SCHEMA_FILE)
    if problem:
        return [problem], None
    found = [f'`{k}` has changed in .claude/kit.yml since the file was built' for k in PARTS if stamp.get(k) != now.get(k)]
    if stamp.get('migrations_hash') != hash_of(files):
        found.append('the migration files have changed since the file was built')
    return found, None


def schema_paths(repo):
    """The resolved path of the schema file of each project with an entry, from the manifest on disk."""
    from kit_doctor import load_manifest
    return {(repo / p['root'] / SCHEMA_FILE).resolve() for p in projects_of(load_manifest(repo)[0])
            if isinstance(p.get('root'), str) and '\0' not in p['root'] and 'schema' in p}
