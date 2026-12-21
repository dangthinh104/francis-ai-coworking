"""Spec 046: the pictures of a schema, on the made schemas of rating_fixtures.py."""
import copy
import json
import re
import sys

import pytest
import yaml

import rating_fixtures
from test_kit_gate import commit, git, start_repo, write
from test_schema_file import FILE, KIT
from test_schema_rating import OK, give, made, rating
from test_standard import manifest, project, run, save  # noqa: F401

DRAW = KIT / 'skills' / 'map-project' / 'scripts' / 'schema_draw.py'
CITE = KIT / 'skills' / 'map-project' / 'scripts' / 'cite_refs.py'
sys.path.insert(0, str(DRAW.parent))
import schema_draw  # noqa: E402

FOLDER = 'docs/diagrams/erd'
PLAN = {'pictures': [{'name': 'people', 'title': 'People', 'groups': {'Who': ['people', 'pairs'], 'What': ['badges', 'notes']}},
                     {'name': 'teams', 'title': 'Teams', 'groups': {'Teams': ['teams', 'old'], 'Ends': ['ends'], 'Kinds': ['kinds']}}],
        'links': [{'from': 'notes.person_id', 'to': 'people.id'}, {'from': 'badges.person_id', 'to': 'people.id'}],
        'not_drawn': ['spare*']}


@pytest.fixture
def repo(project):  # noqa: F811
    if not (project / '.git').exists():
        start_repo(project)
    for key, value in (('user.email', 'p@example.invalid'), ('user.name', 'p'), ('core.autocrlf', 'false')):
        git(project, 'config', key, value)
    give(project, 'drawing')
    rating(project, framework='laravel', leave_out=['old'], accepted=[{**OK, 'on': ['notes.ends_at']}])
    plan(project, PLAN)
    return project


def plan(repo, data):
    write(repo / FOLDER / 'pictures.yml', data if isinstance(data, str) else yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def changed(**parts):
    return {**copy.deepcopy(PLAN), **parts}


def draw(repo, *args):
    return run(DRAW, '--repo', repo, *args)


def drawn(repo, name='people'):
    done = draw(repo)
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads((repo / FOLDER / f'{name}.json').read_text(encoding='utf-8'))


def table(picture, name):
    (found,) = [e for e in picture['entities'] if e['label'].split(' · ')[0] == name]
    return found, {a['name']: a for a in found['attributes']}


def texts(picture):
    return [i for c in picture['cards'] for i in c['items']]


# SC-001 -------------------------------------------------------------------------------------------------------------

def test_sc001_the_tables_their_columns_and_keys(repo):
    picture = drawn(repo)
    assert [(e['tag'], e['row'], e['col']) for e in picture['entities']] == [('Who', 0, 0), ('Who', 1, 0), ('What', 0, 1), ('What', 1, 1)]
    _, people = table(picture, 'people')
    assert list(people) == ['id', 'team_id', 'boss_id', 'a', 'b', 'email']
    assert people['id']['key'] == ['pk'] and people['email']['key'] == ['uk'] and people['a']['key'] == ['fk']
    assert people['a']['references'] == 't_pairs.a' and people['b']['references'] == 't_pairs.b'
    _, badges = table(picture, 'badges')
    assert badges['person_id']['key'] == ['fk', 'uk'] and badges['id']['type'] == 'integer'


def test_sc001_the_lines(repo):
    lines = {(x['from'], x['to'], 'variant' in x): x for x in drawn(repo)['relationships']}
    assert set(lines) == {('t_people', 't_pairs', False), ('t_badges', 't_people', False), ('t_notes', 't_people', True)}
    pairs, badge = lines['t_people', 't_pairs', False], lines['t_badges', 't_people', False]
    assert (pairs['fromCardinality'], pairs['toOptional']) == ('many', True)
    assert (badge['fromCardinality'], badge['toOptional']) == ('one', False)
    assert lines['t_notes', 't_people', True]['variant'] == 'dashed'


def test_sc001_what_leads_out_of_the_picture_stands_beside_the_type(repo):
    picture = drawn(repo)
    _, people = table(picture, 'people')
    _, notes = table(picture, 'notes')
    assert '→ teams' in people['team_id']['type'] == 'bigint FK → teams' and 'references' not in people['team_id']
    assert '→ people' in people['boss_id']['type'] and '→ elsewhere.places' in notes['place_id']['type']
    assert notes['person_id']['type'] == 'integer → people ⚠ C5' and people['a']['type'] == 'integer → pairs', 'one in it is named too'
    plan(repo, changed(pictures=[{'name': 'notes', 'title': 'Notes', 'groups': {'a': ['notes']}}]))
    assert '→ people' in table(drawn(repo, 'notes'), 'notes')[1]['person_id']['type']


def test_sc001_the_marks(repo):
    picture = drawn(repo)
    head, notes = table(picture, 'notes')
    assert head['label'] == 'notes · ⚠ Q1×1 C3×1 C6×1'
    narrow = [e for e in drawn(repo, 'teams')['entities'] if e['label'].startswith('old')]
    assert narrow[0]['width'] >= len(narrow[0]['label']) * 7.8 + 42
    assert notes['starts_at']['type'] == 'timestamp ⚠ C3' and notes['starts_at']['emphasis'] is True
    assert notes['ends_at']['type'] == 'timestamp' and 'emphasis' not in notes['ends_at']
    assert notes['badge_id']['type'].endswith('⚠ C5?')
    plan(repo, changed(links=[*PLAN['links'], {'from': 'notes.badge_id', 'to': 'badges.id'}]))
    confirmed = drawn(repo)
    assert table(confirmed, 'notes')[1]['badge_id']['type'] == 'integer → badges ⚠ C5', 'a person wrote the link down'
    assert 'guess that' not in ' '.join(texts(confirmed)) and 'C5 is not counted' in ' '.join(texts(confirmed)) and 'guess that' in ' '.join(texts(picture))
    assert table(picture, 'pairs')[0]['label'] == 'pairs'
    teams = drawn(repo, 'teams')
    assert [e['label'] for e in teams['entities']][:2] == ['teams', 'old · not rated']
    assert table(teams, 'teams')[1]['created_at']['type'] == 'timestamp(0)'


def test_sc001_the_text_of_the_picture(repo):
    picture = drawn(repo)
    said = texts(picture)
    explained = {i.split(' ')[0] for i in said if re.match(r'[QCB]\d \(', i)}
    assert explained == {'Q1', 'C3', 'C5', 'C6'}
    assert [c['title'] for c in picture['cards']] == ['Query speed', 'Consistency', 'About this picture']
    whole = ' '.join(said)
    assert 'commit 0000000000, on PostgreSQL 17' in whole and 'may differ' in whole and 'dashed line' in whole
    assert 'not marked: C3×1' in whole and 'no case on PostgreSQL: C7 (a storage engine' in whole
    assert 'C3 on created_at, deleted_at, email_verified_at, updated_at; B3' in whole and 'FK → is a foreign key' in whole and 'C6 (defect): a table with no primary key.' in whole
    assert 'dashed' not in ' '.join(texts(drawn(repo, 'teams')))
    plan(repo, changed(pictures=[{'name': 'pairs', 'title': 'Pairs', 'groups': {'a': ['pairs']}}]))
    assert '→' not in ' '.join(texts(drawn(repo, 'pairs')))
    plan(repo, changed(pictures=[{'name': 'badges', 'title': 'B', 'groups': {'a': ['badges', 'people', 'pairs', 'teams']}}], links=[]))
    assert 'itself' in ' '.join(texts(drawn(repo, 'badges')))
    plan(repo, changed(pictures=[{'name': 'badges', 'title': 'B', 'groups': {'a': ['badges', 'people']}}]))
    assert table(drawn(repo, 'badges'), 'people')[1]['a']['type'] == 'integer FK → pairs'


def test_the_card_says_what_a_foreign_key_to_its_own_table_looks_like(repo):
    picture = drawn(repo)
    assert 'FK' not in table(picture, 'people')[1]['boss_id']['type'], 'a key to its own table has no word FK'
    whole = ' '.join(texts(picture))
    assert 'or to the table itself' not in whole and 'A foreign key to the table itself has the FK badge' in whole
    plan(repo, changed(language='vi'))
    assert 'hoặc tới chính bảng đó' not in ' '.join(texts(drawn(repo)))


def test_sc001_in_vietnamese_only_the_words_differ(repo):
    english = drawn(repo)
    plan(repo, changed(language='vi'))
    other = drawn(repo)
    assert 'Dựng từ migration ở commit' in ' '.join(texts(other)) and 'Built' not in ' '.join(texts(other))
    assert other['meta']['locale'] == 'vi' and other['meta']['legend']['entries']['pk']['label'] == 'Khoá chính'
    assert [e['attributes'] for e in other['entities']] == [e['attributes'] for e in english['entities']]
    assert other['relationships'] == english['relationships']
    assert set(schema_draw.MEANS['vi']) == set(schema_draw.MEANS['en']) == set(schema_draw.RULES)
    assert schema_draw.WORDS['vi'].keys() == schema_draw.WORDS['en'].keys()


@pytest.mark.parametrize('engine', rating_fixtures.FOUND)
def test_sc001_on_each_engine(repo, engine):
    give(repo, engine)
    tables = ['b1_ok', 'shops']
    plan(repo, {'pictures': [{'name': 'one', 'title': 'One', 'groups': {'a': tables, 'b': ['c2_null', 'c6_keyless']}}]})
    picture = drawn(repo, 'one')
    _, child = table(picture, 'b1_ok')
    assert child['shop_id']['references'] == 't_shops.id' and child['id']['key'] == ['pk']
    assert [(x['from'], x['to'], x['fromCardinality'], x['toOptional']) for x in picture['relationships']] == [
        ('t_b1_ok', 't_shops', 'many', True)]
    assert 'C2×1' in table(picture, 'c2_null')[0]['label'] and 'C6×1' in table(picture, 'c6_keyless')[0]['label']
    idle = [r for r, about in schema_draw.RULES.items() if engine not in about.engines]
    (said,) = [i for i in texts(picture) if 'no case on' in i]
    assert re.findall(r'([QCB]\d) \(', said) == idle


def test_sc001_the_ends_of_a_line(repo):
    """A partial unique index makes nothing unique, a unique column within a key does, one NULL makes a parent optional."""
    picture = drawn(repo, 'teams')
    _, ends = table(picture, 'ends')
    assert ends['b']['key'] == ['pk', 'fk', 'uk'] and ends['c']['key'] == ['fk', 'uk'] and ends['f']['key'] == ['fk']
    assert ends['a']['key'] == ['pk'] and ends['x.y']['key'] == ['fk'] and ends['at']['type'] == 'timestamptz'
    assert ends['d']['type'].startswith('integer FK → pairs') and 'references' not in ends['d']
    (_, *lines) = [None, *((x['fromCardinality'], x['toOptional']) for x in picture['relationships'] if x['from'] == 't_ends')]
    # b, declared twice and drawn once; c; f; g; x.y
    assert sorted(lines) == [('many', True)] * 3 + [('one', False), ('one', True)]
    assert len({x['id'] for x in picture['relationships']}) == len(picture['relationships'])
    plan(repo, {'pictures': [{'name': 'one', 'title': 'x', 'groups': {'a': ['ends', 'pairs']}}]})
    (pair,) = drawn(repo, 'one')['relationships']
    assert pair['fromCardinality'] == 'one', 'd is unique, so the pair is'


def test_links_that_meet(repo):
    plan(repo, changed(links=[{'from': 'kinds.team_id', 'to': 'teams.id'}, {'from': 'kinds.team_id', 'to': 'teams.created_at'},
                              {'from': 'kinds.team_id', 'to': 'public.teams.id'}, {'from': 'teams.id', 'to': 'ends.g'}]))
    done = draw(repo)
    assert 'teams.id has a foreign key now' in done.stdout
    picture = drawn(repo, 'teams')
    dashed = [x for x in picture['relationships'] if 'variant' in x]
    assert table(picture, 'kinds')[1]['team_id']['type'] == 'bigint → teams ⚠ C5'
    assert [(x['from'], x['to'], x['fromCardinality']) for x in dashed] == [('t_kinds', 't_teams', 'many')] * 2
    assert len({x['id'] for x in picture['relationships']}) == len(picture['relationships'])


def test_whether_a_parent_is_needed(repo):
    schema = json.loads((repo / FILE).read_text(encoding='utf-8'))
    (ends,) = [t for t in schema['tables'] if t['name'] == 'public.ends']
    for column in ends['columns']:
        column['nullable'] = {'b': True, 'd': False}.get(column['name'], column['nullable'])
    write(repo / FILE, json.dumps(schema))
    plan(repo, {'pictures': [{'name': 'one', 'title': 'x', 'groups': {'a': ['ends', 'pairs', 'teams', 'kinds']}}],
                'links': [{'from': 'ends.a', 'to': 'kinds.id'}, {'from': 'ends.d', 'to': 'kinds.id'}]})
    lines = drawn(repo, 'one')['relationships']
    ends = {to: [(x['fromCardinality'], x['toOptional']) for x in lines if x['to'] == to] for to in ('t_pairs', 't_teams', 't_kinds')}
    assert ends['t_pairs'] == [('one', True)], 'one NULL of the two is enough'
    assert ('one', False) in ends['t_teams'], 'some databases call a column of the primary key nullable'
    assert ends['t_kinds'] == [('many', True)] * 2, 'of a link nothing is promised, though d is unique and a is never NULL'


def test_a_parent_column_with_a_dot_is_not_cited(repo):
    """Archify reads a reference as table.column and refuses a second dot."""
    text = (repo / FILE).read_text(encoding='utf-8')
    schema = json.loads(text)
    for found in schema['relations']:
        if found['table'] == 'public.badges':
            found['parent_columns'] = ['x.y']
    for t in schema['tables']:
        for c in t.get('constraints') or []:
            if t['name'] == 'public.badges' and c['type'] == 'FOREIGN KEY':
                c['referenced_columns'] = ['x.y']
                c['def'] = c['def'].replace('people(id)', 'people("x.y")')
    write(repo / FILE, json.dumps(schema))
    _, badges = table(drawn(repo), 'badges')
    assert badges['person_id']['type'] == 'integer FK → people' and 'references' not in badges['person_id']


def test_a_folder_that_leads_out(repo, tmp_path_factory):
    away = tmp_path_factory.mktemp('away')
    (repo / FOLDER / 'pictures.yml').replace(away / 'pictures.yml')
    (repo / FOLDER).rmdir()
    try:
        (repo / FOLDER).symlink_to(away, target_is_directory=True)
    except OSError:
        pytest.skip('no right to make a link')
    done = draw(repo)
    assert done.returncode == 2 and 'leads out' in done.stderr and [p.name for p in away.iterdir()] == ['pictures.yml']


def test_a_name_with_a_space_in_a_key_of_sqlite(repo):
    give(repo, 'sqlite')
    plan(repo, {'pictures': [{'name': 'odd', 'title': 'Odd', 'groups': {'a': ['odd_one', 'q1_ok_spaced']}}]})
    picture = drawn(repo, 'odd')
    assert table(picture, 'odd_one')[1]['my id']['key'] == ['pk']
    assert table(picture, 'q1_ok_spaced')[1]['odd id']['key'] == ['fk', 'uk']
    assert [(x['fromCardinality'], x['toOptional']) for x in picture['relationships']] == [('one', False)]


def test_a_picture_of_many_lines_is_named(repo, monkeypatch):
    schema = made('drawing')
    rated = schema_draw.schema_rating.rate(schema, {})
    assert not any('hard to tell' in s for s in schema_draw.pictures(schema, rated, PLAN)[1])
    monkeypatch.setattr(schema_draw, 'MANY_LINES', 2)
    assert any('people has 3 lines' in s for s in schema_draw.pictures(schema, rated, PLAN)[1])


def in_process(schema, data):
    texts, _ = schema_draw.pictures(schema, schema_draw.schema_rating.rate(schema, {}), data)
    return {name: json.loads(text) for name, text in texts.items()}


def sqlite_key(table, column, parent):
    return {'name': '- (Foreign key ID: 0)', 'type': 'FOREIGN KEY', 'table': table, 'referenced_table': parent,
            'columns': [column], 'referenced_columns': ['id'],
            'def': f'FOREIGN KEY ({column}) REFERENCES {parent} (id) ON UPDATE NO ACTION ON DELETE NO ACTION MATCH NONE'}


def test_a_primary_key_of_sqlite_may_be_null():
    """As the reader gives them: SQLite keeps a NULL in a `text primary key`, and gives an INTEGER PRIMARY KEY a rowid."""
    def primary(name, kind, indexed):
        index = {'name': f'sqlite_autoindex_{name}_1', 'def': 'PRIMARY KEY (id)', 'table': name, 'columns': ['id']}
        rule = {'name': index['name'] if indexed else 'id', 'type': 'PRIMARY KEY', 'def': 'PRIMARY KEY (id)', 'table': name, 'columns': ['id']}
        return {'name': name, 'type': 'table', 'columns': [{'name': 'id', 'type': kind, 'nullable': True}],
                **({'indexes': [index]} if indexed else {}), 'constraints': [rule],
                'def': f'CREATE TABLE {name} (id {kind.lower()} primary key' + (' references shops(id))' if name != 'shops' else ')')}
    schema = made('sqlite')
    schema['tables'] = [primary('shops', 'TEXT', True), primary('kids', 'TEXT', True), primary('ip', 'INTEGER', False)]
    schema['relations'] = []
    for child in schema['tables'][1:]:
        child['constraints'].append(sqlite_key(child['name'], 'id', 'shops'))
        schema['relations'].append({'table': child['name'], 'columns': ['id'], 'parent_table': 'shops', 'parent_columns': ['id'],
                                    'def': child['constraints'][-1]['def']})
    picture = in_process(schema, {'pictures': [{'name': 'one', 'title': 'x', 'groups': {'a': ['shops', 'kids', 'ip']}}]})['one.json']
    assert {x['from']: x['toOptional'] for x in picture['relationships']} == {'t_kids': True, 't_ip': False}


def test_a_column_with_keys_into_a_read_schema_and_another_names_both():
    schema = made('drawing')
    (people,) = [t for t in schema['tables'] if t['name'] == 'public.people']
    people['constraints'].append({'name': 'people_team_id_fkey1', 'type': 'FOREIGN KEY', 'def': 'FOREIGN KEY (team_id) REFERENCES elsewhere.places(id)',
                                  'table': 'public.people', 'referenced_table': 'elsewhere.places', 'columns': ['team_id'], 'referenced_columns': ['id']})
    _, fields = table(in_process(schema, PLAN)['people.json'], 'people')
    assert fields['team_id']['type'] == 'bigint FK → teams → elsewhere.places'


def test_ids_that_would_be_the_same_are_told_apart():
    assert schema_draw.ids_of(['public.a b', 'public.a_b', 'x.a']) == {'public.a b': 't_a_b', 'public.a_b': 't_a_b-2', 'x.a': 't_x_a'}


def test_a_name_wider_than_its_columns_asks_for_its_width():
    fields = [{'name': 'id', 'type': 'bigint'}]
    assert schema_draw.width_for('a', fields) is None
    assert schema_draw.width_for('a_rather_long_name · ⚠ Q1×2 C3×3', fields) >= 33 * 7.8 + 42


# SC-002, SC-005 to SC-008 -------------------------------------------------------------------------------------------

def test_sc002_the_same_bytes_and_only_the_picture_of_the_table(repo):
    drawn(repo)
    before = {p.name: p.read_bytes() for p in (repo / FOLDER).glob('*.json')}
    drawn(repo)
    assert before == {p.name: p.read_bytes() for p in (repo / FOLDER).glob('*.json')} and len(before) == 2
    schema = json.loads((repo / FILE).read_text(encoding='utf-8'))
    next(t for t in schema['tables'] if t['name'] == 'public.badges')['columns'].append(
        {'name': 'colour', 'type': 'text', 'nullable': True})
    write(repo / FILE, json.dumps(schema))
    drawn(repo)
    assert {n for n, old in before.items() if (repo / FOLDER / n).read_bytes() != old} == {'people.json'}


def picture_with(**parts):
    return changed(pictures=[{**PLAN['pictures'][0], **parts}, PLAN['pictures'][1]])


BROKEN = {
    'not a mapping': ('[]', 'is not a mapping'), 'not YAML': ('a: [', 'pictures.yml'),
    'a key twice': ('pictures: []\npictures: []\n', '`pictures` is given twice'),
    'a group twice': ('pictures:\n- {name: a, title: a, groups: {x: [people], x: [pairs]}}\n', '`x` is given twice'),
    'a name of 61 letters': (picture_with(name='a' * 61), 'name must be'),
    'an unknown part': (changed(colour='red'), 'unknown parts: colour'),
    'a language': (changed(language='fr'), 'language must be'), 'a language that is a list': (changed(language=['vi']), 'language must be'),
    'no pictures': (changed(pictures=[]), 'pictures must be'), 'a picture that is a text': (changed(pictures=['a']), 'must be a mapping'),
    'a part of a picture': (picture_with(note='x'), 'unknown parts: note'),
    'a name with capitals': (picture_with(name='People'), 'name must be'), 'a name that leaves': (picture_with(name='../x'), 'name must be'),
    'no title': (picture_with(title=''), 'title must be'), 'groups as a list': (picture_with(groups=['people']), 'groups must map'),
    'an empty group': (picture_with(groups={'a': []}), 'groups must map'), 'a star': (picture_with(groups={'a': ['peo*']}), 'with no *'),
    'a name twice': (picture_with(name='teams'), 'two pictures are named teams'),
    'a table twice': (picture_with(groups={'a': ['people'], 'b': ['public.people']}), 'is there twice'),
    'a table not drawn': (changed(not_drawn=['pairs']), 'under not_drawn too'),
    'no table the schema holds': (picture_with(groups={'a': ['gone']}), 'holds none of its tables'),
    'fourteen tables': (picture_with(groups={'a': [f't{n}' for n in range(14)]}), 'make two pictures'),
    'fourteen groups': (picture_with(groups={f'g{n}': ['people'] for n in range(14)}), 'make two pictures'),
    'not_drawn as a text': (changed(not_drawn='a'), 'not_drawn must be'), 'links as a mapping': (changed(links={}), 'links must be'),
    'a link as a text': (changed(links=['a']), 'must be a mapping'), 'a link to a table': (changed(links=[{'from': 'a.b', 'to': 'c'}]), 'to must be'),
    'a link with more': (changed(links=[{'from': 'a.b', 'to': 'c.d', 'why': 'x'}]), 'unknown parts: why'),
}


@pytest.mark.parametrize('case', BROKEN)
def test_sc005_a_plan_that_is_not_whole(repo, case):
    drawn(repo)
    before = {p.name: p.read_bytes() for p in (repo / FOLDER).glob('*.json')}
    data, said = BROKEN[case]
    plan(repo, data)
    for args in ((), ('--check',)):
        done = draw(repo, *args)
        assert done.returncode == 2 and said in done.stderr and done.stdout == '', done.stdout + done.stderr
    assert before == {p.name: p.read_bytes() for p in (repo / FOLDER).glob('*.json')}


def test_sc005_no_plan_no_schema_file_a_broken_rating_no_project(repo):
    data = manifest(repo)
    data['projects'].append({**data['projects'][0], 'name': 'second', 'root': 'second'})
    save(repo, data)
    unnamed = draw(repo)
    assert unnamed.returncode == 2 and 'second' in unnamed.stderr
    data['projects'].pop()
    data['projects'][0]['rating'] = {'framework': 'rails'}
    save(repo, data)
    assert draw(repo).returncode == 2 and 'framework must be' in draw(repo).stderr
    rating(repo)
    (repo / FOLDER / 'pictures.yml').unlink()
    assert draw(repo).returncode == 2 and 'schema-pictures.md' in draw(repo).stderr
    (repo / FILE).unlink()
    assert draw(repo).returncode == 2 and 'schema_file.py' in draw(repo).stderr


def test_sc005_nothing_is_half_written(repo):
    (repo / FOLDER / 'teams.json').mkdir(parents=True)
    done = draw(repo)
    assert done.returncode == 2 and 'teams.json' in done.stderr and not (repo / FOLDER / 'people.json').exists()
    (repo / FOLDER / 'teams.json').rmdir()
    (repo / FOLDER / 'pictures.yml').write_bytes('pictures: é'.encode('latin-1'))
    assert draw(repo).returncode == 2 and 'UTF-8' in draw(repo).stderr


def test_sc006_what_is_named_while_the_pictures_are_written(repo):
    data = changed(links=[*PLAN['links'], {'from': 'notes.gone', 'to': 'people.id'}])
    del data['pictures'][1]
    data['pictures'][0]['groups']['What'] += ['dropped', 'seen']
    plan(repo, data)
    write(repo / FOLDER / 'older.json', '{}')
    (repo / 'all.sql').write_bytes(b'create table z(a int);\n')
    commit(repo)
    done = draw(repo)
    assert done.returncode == 0, done.stderr
    for said in ('teams is in no picture', '`dropped` is no table', '`seen` is no table', '`notes.gone` is no column',
                 'older.json is in no plan', 'STALE: the migration files have changed', 'badges.person_id has a foreign key now'):
        assert said in done.stdout, said
    for silent in ('old is in no picture', 'spare is in', 'seen is in no picture', 'people is in'):
        assert silent not in done.stdout, silent
    assert (repo / FOLDER / 'people.json').is_file() and (repo / FOLDER / 'older.json').is_file()


def test_sc007_the_check(repo):
    missing = draw(repo, '--check')
    assert missing.returncode == 1 and 'people.json is missing' in missing.stdout and not list((repo / FOLDER).glob('*.json'))
    drawn(repo)
    assert draw(repo, '--check').returncode == 0
    path = repo / FOLDER / 'people.json'
    good = path.read_bytes()
    path.write_bytes(good.replace(b'\n', b'\r\n'))
    assert draw(repo, '--check').returncode == 0, 'a checkout on Windows may end its lines otherwise'

    def found():
        done = draw(repo, '--check')
        assert done.returncode == 1
        return re.findall(r'^WRONG .*/(\w+)\.json', done.stdout, re.M)
    path.write_bytes(good.replace(b'People', b'Persons'))
    assert found() == ['people']
    path.write_bytes(good)
    rating(repo, framework='laravel', leave_out=['old'])
    assert found() == ['people']
    rating(repo, framework='laravel', leave_out=['old'], accepted=[{**OK, 'on': ['notes.ends_at']}])
    plan(repo, changed(language='vi'))
    assert found() == ['people', 'teams']
    plan(repo, PLAN)
    rating(repo, leave_out=['old'])
    assert 'Laravel' not in ' '.join(texts(drawn(repo)))
    rating(repo, framework='laravel', leave_out=['old'], accepted=[{**OK, 'on': ['notes.ends_at']}])
    drawn(repo)
    plan(repo, PLAN)
    write(repo / FOLDER / 'older.json', '{}')
    assert found() == ['older']


def test_sc008_the_citation_check_passes_the_pictures_by(repo):
    def verdict():
        done = run(CITE, '--diagrams', repo / 'docs' / 'diagrams', '--root', repo, '--check')
        return done.returncode, done.stdout
    write(repo / 'app.py', 'def first_thing():\n    return 1\n')
    commit(repo)
    write(repo / 'docs' / 'diagrams' / 'map.refs.json', json.dumps({
        'meta': {'repository': {'revision': git(repo, 'rev-parse', 'HEAD').strip()}},
        'sections': [{'label': 'a', 'sources': [{'path': 'app.py', 'line': 1, 'label': 'first'}]}]}))
    before = verdict()
    drawn(repo)
    assert verdict() == before and before[0] == 0, before
    plan(repo, changed(pictures=PLAN['pictures'][:1]))
    assert verdict() == before
    write(repo / FOLDER / 'cites-nothing.json', json.dumps({'meta': {'repository': {'revision': '0' * 40}}, 'entities': []}))
    assert verdict()[0] == 2


# SC-009 -------------------------------------------------------------------------------------------------------------

def test_sc009_the_texts():
    skill = (KIT / 'skills' / 'map-project' / 'SKILL.md').read_text(encoding='utf-8')
    assert 'schema_draw.py' in skill and 'schema_draw.py" --repo <git root> --project <name> --check' in skill
    standard = (KIT / 'STANDARD.md').read_text(encoding='utf-8')
    assert 'docs/diagrams/erd/' in standard and 'pictures.yml' in standard
    text = (KIT / 'references' / 'schema-pictures.md').read_text(encoding='utf-8')
    (example,) = [yaml.safe_load(b) for b in re.findall(r'```yaml\n(.*?)```', text, re.S)]
    assert schema_draw.plan_problems(example) == []
    assert set(example) == {'language', 'pictures', 'links', 'not_drawn'}
    assert made('drawing')['stamp']['engine'] == 'postgresql'
