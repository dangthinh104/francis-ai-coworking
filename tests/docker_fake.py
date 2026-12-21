"""A stand-in for `docker` (spec 043): it keeps its containers in a JSON file and runs no image.

`python docker_fake.py <state directory> <docker arguments>`. The test sets its behaviour in `plan.json`:
version, os, pull, database (does the image hold the engine), migrate ([exit, output]), reader ([exit, output]), hang (a docker command),
pairs (the (schema, table) pairs psql lists; by default the reader's names cut at their first dot), listing (psql's exit).
"""
import json
import sys
import time
from pathlib import Path

ENV_PLAN = {'version': 0, 'os': 'linux', 'missing': [], 'database': 0, 'migrate': [0, 'migrated'],
            'reader': [0, ''], 'hang': '', 'running': 'true', 'ready': 0, 'ps': 0,
            'pairs': None, 'listing': 0}


def column(name, kind='integer'):
    return {'name': name, 'type': kind, 'nullable': True}


def schema(*names, version='PostgreSQL 17.1 on x'):
    """What tbls prints for these tables."""
    return json.dumps({'name': 'schema', 'tables': [{'name': n, 'type': 'BASE TABLE', 'columns': [column('id')]}
                                                    for n in names],
                       'relations': [], 'driver': {'name': 'postgres', 'database_version': version}})


def options(args):
    """(options as [(name, value)], the rest) of docker run and docker create."""
    found, i = [], 0
    while i < len(args) and args[i].startswith('-'):
        if args[i] in ('--rm', '-d'):
            found.append((args[i], ''))
            i += 1
        else:
            found.append((args[i], args[i + 1]))
            i += 2
    return found, args[i:]


def main(state, args):
    state = Path(state)
    plan = {**ENV_PLAN, **json.loads((state / 'plan.json').read_text(encoding='utf-8'))}
    store = state / 'containers.json'
    containers = json.loads(store.read_text(encoding='utf-8')) if store.exists() else {}
    with (state / 'calls.jsonl').open('a', encoding='utf-8') as log:
        log.write(json.dumps(args) + '\n')

    def keep():
        store.write_text(json.dumps(containers), encoding='utf-8')

    def make(args):
        found, rest = options(args)
        name = f'c{len((state / "calls.jsonl").read_text(encoding="utf-8").splitlines())}'
        containers[name] = {'labels': dict(v.split('=', 1) for k, v in found if k == '--label'),
                            'options': found, 'image': rest[0], 'command': rest[1:]}
        return name, containers[name]

    command = args[0]
    if plan['hang'] == command:
        time.sleep(60)
    if command == 'version':
        print(plan['os'])
        return plan['version']
    if command == 'image':
        return 1 if args[2] in plan['missing'] else 0
    if command == 'pull':
        print('no such image', file=sys.stderr)
        return 1
    if command == 'ps' and plan['ps'] and any('.run=' in a for a in args):
        print('the daemon is gone', file=sys.stderr)
        return plan['ps']
    if command == 'ps':
        wanted = args[args.index('--filter') + 1][len('label='):].split('=', 1)
        for name, c in containers.items():
            if wanted[0] in c['labels'] and (len(wanted) == 1 or c['labels'][wanted[0]] == wanted[1]):
                print(name if '-aq' in args else f'{name} {c["labels"][wanted[0]]}')
        return 0
    if command == 'rm':
        assert '-v' in args, 'volumes stay behind'
        for name in args[1:]:
            containers.pop(name, None)
        keep()
        return 0
    if command in ('run', 'create'):
        name, c = make(args[1:])
        named = dict(c['options'])
        if command == 'create':
            keep()
            print(name)
            return 0
        if '-d' in named:
            keep()
            print(name)
            return 0
        if 'tbls' in c['image']:
            if plan['hang'] == 'reader':
                time.sleep(60)
            print(plan['reader'][1])
            return plan['reader'][0]
        return plan['database']
    if command == 'exec' and 'psql' in args:
        if plan['listing']:
            print('psql: error: connection refused', file=sys.stderr)
            return plan['listing']
        pairs = plan['pairs']
        if pairs is None:
            try:
                pairs = [t['name'].split('.', 1) for t in json.loads(plan['reader'][1])['tables']]
            except (ValueError, KeyError, TypeError):
                pairs = []
        print(json.dumps(pairs))
        return 0
    if command == 'exec':
        return plan['ready']
    if command == 'inspect':
        print(plan['running'])
        return 0
    if command == 'logs':
        print('the log of the database')
        return 0
    if command == 'cp':
        (state / 'copied.tar').write_bytes(sys.stdin.buffer.read())
        return 0
    if command == 'start':
        if plan['hang'] == 'migrate':
            print('half a migration', flush=True)
            (state / 'hanging').write_text('', encoding='utf-8')
            time.sleep(60)
        print(plan['migrate'][1])
        return plan['migrate'][0]
    print(f'the stand-in does not know {command}', file=sys.stderr)
    return 125


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2:]))
