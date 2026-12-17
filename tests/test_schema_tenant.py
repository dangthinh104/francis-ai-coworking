"""Spec 047: the tenant of a shared schema, on the made schemas of rating_fixtures.py and on schemas written here."""
import copy
import re

import pytest
import yaml

import rating_fixtures
from test_kit_gate import commit, git, start_repo, write
from test_schema_file import KIT, doctor
from test_schema_rating import OK, give, made, printed, rating, section
from test_standard import manifest, project, run, save  # noqa: F401

import schema_draw  # noqa: E402  (test_schema_rating puts the folder of both on the path)
import schema_rating  # noqa: E402

ENGINES = ('postgresql', 'mysql', 'mariadb', 'sqlite')
ENTRY = rating_fixtures.TENANT_ENTRY
T2 = {'rule': 'T2', 'why': 'a trigger holds it', 'by': 'Ann', 'date': '2026-12-16'}


@pytest.fixture
def repo(project):  # noqa: F811
    if not (project / '.git').exists():
        start_repo(project)
    for key, value in (('user.email', 'p@example.invalid'), ('user.name', 'p'), ('core.autocrlf', 'false')):
        git(project, 'config', key, value)
    give(project, 'tenant_postgresql')
    rating(project, tenant=copy.deepcopy(ENTRY))
    return project


def found_on(engine, **parts):
    return schema_rating.rate(made(f'tenant_{engine}'), {'tenant': {**copy.deepcopy(ENTRY), **parts}})['tenant']


def bare(findings):
    return {(f.rule, f.table.split('.')[-1], ' '.join(f.columns)) for f in findings}


# SC-001 -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('engine', ENGINES)
def test_sc001_each_finding_and_no_other(engine):
    found = found_on(engine)
    assert bare(found['findings'] + found['listed']) == rating_fixtures.TENANT_FOUND
    assert {f.rule for f in found['listed']} == {'T4'} and 'T4' not in {f.rule for f in found['findings']}
    assert [n.split('.')[-1] for n in found['tables']] == ['calls', 'customers', 'labels', 'loose', 'unindexed', 'visits']
    assert [(n.split('.')[-1], why) for n, why in found['without']] == [('apart', 'a log kept apart')]


@pytest.mark.parametrize('engine', ENGINES)
def test_sc001_without_its_without_the_table_apart_is_shared(engine):
    found = found_on(engine, without=[])
    assert ('T1', 'apart', 'shop_id') in bare(found['findings']) and found['without'] == []


def test_the_rules_leave_the_findings_of_045_alone():
    schema = made('tenant_postgresql')
    plain, told = schema_rating.rate(schema, {}), schema_rating.rate(schema, {'tenant': ENTRY})
    assert 'tenant' not in plain
    assert [plain[k] for k in ('findings', 'accepted', 'idle', 'notes')] == [told[k] for k in ('findings', 'accepted', 'idle', 'notes')]


# A schema written here, for what the made ones do not hold.
def schema_of(engine, tables, relations=()):
    return {'stamp': {'engine': engine, 'schemas': ['public']}, 'relations': list(relations),
            'tables': [{'name': name, 'type': 'BASE TABLE', 'columns': [{'name': c, 'type': 'integer', 'nullable': False} for c in columns],
                        'indexes': [{'name': i, 'def': d} for i, d in indexes], 'constraints': []}
                       for name, columns, indexes in tables]}


def test_an_index_that_serves_no_search_by_the_column():
    schema = schema_of('postgresql', [
        ('public.shops', ['id'], [('shops_pkey', 'CREATE UNIQUE INDEX shops_pkey ON public.shops USING btree (id)')]),
        ('public.part', ['id', 'shop_id'], [('p', 'CREATE INDEX p ON public.part USING btree (shop_id) WHERE (id > 0)')]),
        ('public.second', ['id', 'shop_id'], [('s', 'CREATE INDEX s ON public.second USING btree (id, shop_id)')]),
        ('public.first', ['id', 'shop_id'], [('f', 'CREATE INDEX f ON public.first USING hash (shop_id)')]),
        ('public.word', ['id', 'shop_id'], [('w', 'CREATE UNIQUE INDEX w ON public.word USING btree (lower((shop_id)::text), id)')])])
    found = schema_rating.rate(schema, {'tenant': {'column': 'shop_id', 'table': 'shops'}})['tenant']
    assert bare(f for f in found['findings'] if f.rule == 'T3') == {('T3', 'part', 'shop_id'), ('T3', 'second', 'shop_id'),
                                                                    ('T3', 'word', 'shop_id')}
    assert not found['listed']      # the expression of `w` names the column


def test_sqlite_does_not_tell_a_capital_from_a_small_letter():
    schema = schema_of('sqlite', [
        ('shops', ['id'], []), ('kept', ['id', 'Shop_ID'], [('k', 'CREATE INDEX k ON kept(SHOP_id)')]),
        ('linked', ['id', 'shop_id', 'kept_id'], [('l', 'CREATE INDEX l ON linked(shop_id)')])],
        [{'table': 'linked', 'columns': ['shop_id', 'kept_id'], 'parent_table': 'kept', 'parent_columns': ['Shop_ID', 'id']}])
    found = schema_rating.rate(schema, {'tenant': {'column': 'shop_id', 'table': 'shops'}})['tenant']
    assert found['tables'] == ['kept', 'linked'] and found['findings'] == [] and found['listed'] == []


def test_a_key_over_the_column_in_another_place_is_not_over_the_tenant():
    schema = schema_of('postgresql', [
        ('public.shops', ['id'], []), ('public.a', ['id', 'shop_id'], [('a', 'CREATE INDEX a ON public.a USING btree (shop_id)')]),
        ('public.b', ['id', 'shop_id', 'a_id'], [('b', 'CREATE INDEX b ON public.b USING btree (shop_id)')])],
        [{'table': 'public.b', 'columns': ['shop_id', 'a_id'], 'parent_table': 'public.a', 'parent_columns': ['id', 'shop_id']}])
    found = schema_rating.rate(schema, {'tenant': {'column': 'shop_id', 'table': 'shops'}})['tenant']
    assert bare(found['findings']) == {('T2', 'b', 'shop_id a_id')}


# FR-002 to FR-008, FR-012 -------------------------------------------------------------------------------------------

def test_the_section(repo):
    text = printed(repo)
    lines = section(text, 'The tenant')
    assert lines[0] == 'The column `shop_id`, the tenants in `shops`. 6 tenant tables.'
    assert 'Triggers, row-level security and the code are not read' in text and 'Each link of T2 may be held by one of them' in text
    assert '- T1 2, T2 2, T3 1; T4 1, listed apart and not counted' in lines and not re.search(r'total|score|grade', ' '.join(lines), re.I)
    assert '- `public.apart`: a log kept apart' in lines
    assert section(text, 'T2:')[2:] == ['- `public.calls` (customer_id): points to public.customers (id), and the key does not hold `shop_id`',
                                       '- `public.calls` (parent_id): points to public.calls (id), and the key does not hold `shop_id`']
    t4 = section(text, 'T4:')
    assert t4[0].startswith('Not counted') and '- `public.labels` (email): `labels_email_key` (email)' in t4
    assert 'Not yet measured' not in text.split('## The tenant')[1]      # judged on a project (SC-002)
    assert text.index('## Rules') < text.index('## The tenant')


def test_accepted_moves_its_findings_out_of_the_counts(repo):
    rating(repo, tenant=copy.deepcopy(ENTRY), accepted=[{**T2, 'on': ['calls.parent_id']},
                                                        {**T2, 'rule': 'T3', 'on': ['customers']}, {**OK, 'rule': 'Q1'}])
    text = printed(repo)
    assert '- T1 2, T2 1, T3 1; T4 1, listed apart and not counted' in section(text, 'The tenant')
    assert 'Accepted, not counted: T2, ' in text and 'a trigger holds it (Ann, 2026-12-16)' in text
    assert '- `public.calls` (parent_id): points to public.calls (id), and the key does not hold `shop_id`' in text.split('Accepted, not counted')[1]
    assert section(text, 'In the entry') == ['- accepted: T3 on `customers` covers no finding of the tenant left']
    assert any(l.startswith('Q1, ') for l in section(text, 'Accepted'))        # 045's own rule stays with 045
    assert not any(l.startswith('T') for l in section(text, 'Accepted'))        # 045's section holds only its rules


@pytest.mark.parametrize('parts, said', [({'table': 'stores'}, 'Not checked: the table of the tenants, `stores`, is not in the schema file.'),
                                         ({'column': 'tenant_id'}, 'Not checked: the column `tenant_id` is in no table of the schema file.')])
def test_fr007_nothing_to_check(repo, parts, said):
    rating(repo, tenant={**copy.deepcopy(ENTRY), **parts})
    assert section(printed(repo), 'The tenant') == [said]


def test_fr008_a_table_apart_that_matches_nothing(repo):
    rating(repo, tenant={**copy.deepcopy(ENTRY), 'without': [{'on': 'apart', 'why': 'w'}, {'on': 'gone*', 'why': 'w'}]})
    assert section(printed(repo), 'In the entry') == ['- `gone*` of tenant.without matches no table']


def test_fr012_a_rule_measured_on_an_engine_is_not_named(monkeypatch):
    found = found_on('postgresql')
    monkeypatch.setattr(schema_rating, 'MEASURED_T', {r: ('postgresql',) for r in ('T1', 'T2')})
    assert schema_rating.tenant_section(found, 'postgresql')[-1].startswith('Not yet measured on PostgreSQL: T3, T4. These rules were proven')
    monkeypatch.setattr(schema_rating, 'MEASURED_T', {r: ('postgresql',) for r in schema_rating.TENANT})
    assert not any('Not yet measured' in l for l in schema_rating.tenant_section(found, 'postgresql'))
    assert 'Not yet measured on SQLite: T1, T2, T3, T4.' in schema_rating.tenant_section(found_on('sqlite'), 'sqlite')[-1]


# FR-009, SC-003 -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('name', [*rating_fixtures.FOUND, 'laravel', 'drawing', 'tenant_postgresql'])
def test_sc003_the_report_outside_the_section_is_the_same(name):
    schema = made(name)
    plain = schema_rating.report('demo', schema, schema_rating.rate(schema, {}), ([], None))
    part = ENTRY if name.startswith('tenant') else {'column': 'shop_id', 'table': 'shops'}     # `without` names a table there only
    told = schema_rating.report('demo', schema, schema_rating.rate(schema, {'tenant': part}), ([], None))
    assert '## The tenant' not in plain and '## The tenant' in told
    assert re.sub(r'\n\n## The tenant\n.*?(?=\n\n## |\Z)', '', told, flags=re.S) == plain


# FR-010, SC-005 -----------------------------------------------------------------------------------------------------

def test_sc005_the_pictures_are_the_same():
    schema = made('tenant_postgresql')
    plan = {'pictures': [{'name': 'shops', 'title': 'Shops', 'groups': {'Shops': ['shops', 'customers', 'calls'],
                                                                         'Else': ['labels', 'loose', 'visits', 'unindexed', 'held', 'apart']}}]}
    plain = schema_draw.pictures(schema, schema_rating.rate(schema, {}), plan)
    told = schema_draw.pictures(schema, schema_rating.rate(schema, {'tenant': ENTRY, 'accepted': [{**T2, 'on': ['calls']}]}), plan)
    assert plain == told
    assert not re.search(r'\bT[1-4]\b', str(told))


# FR-001, SC-004 -----------------------------------------------------------------------------------------------------

WHOLE = {'column': 'shop_id', 'table': 'shops', 'without': [{'on': 'apart', 'why': 'w'}]}


@pytest.mark.parametrize('parts, said', [
    ({'tenant': 'shop_id'}, 'rating.tenant must be a mapping'), ({'tenant': {'table': 'shops'}}, 'rating.tenant lacks column'),
    ({'tenant': {'column': 'shop_id'}}, 'rating.tenant lacks table'), ({'tenant': {**WHOLE, 'column': ['a']}}, 'tenant.column must be a text'),
    ({'tenant': {**WHOLE, 'table': ''}}, 'tenant.table must be a text'), ({'tenant': {**WHOLE, 'kind': 'row'}}, 'tenant: unknown keys: kind'),
    ({'tenant': {**WHOLE, 'without': 'apart'}}, 'tenant.without must be a list'),
    ({'tenant': {**WHOLE, 'without': ['apart']}}, 'without[1] must be a mapping'),
    ({'tenant': {**WHOLE, 'without': [{'why': 'w'}]}}, 'without[1]: on must be a text'),
    ({'tenant': {**WHOLE, 'without': [{'on': 'apart'}]}}, 'without[1]: why must be a text'),
    ({'tenant': {**WHOLE, 'without': [{'on': ['apart'], 'why': 'w'}]}}, 'without[1]: on must be a text'),
    ({'tenant': {**WHOLE, 'without': [{'on': 'apart', 'why': 'w', 'until': 1}]}}, 'without[1]: unknown keys: until'),
    ({'tenant': WHOLE, 'accepted': [{**OK, 'rule': 'T4'}]}, 'T4 is listed for a person to decide'),
    ({'accepted': [{**OK, 'rule': 'T2'}]}, 'T2 is a rule of the part tenant'),
    ({'tenant': WHOLE, 'accepted': [{**OK, 'rule': 'T9'}]}, 'rule must be one of'),
    ({'tenant': WHOLE}, None), ({'tenant': {'column': 'shop_id', 'table': 'shops'}, 'accepted': [{**OK, 'rule': r} for r in ('T1', 'T2', 'T3')]}, None)])
def test_sc004_s01_reads_the_part(repo, parts, said):
    rating(repo, **parts)
    found = doctor(repo)
    gaps = [l for l in found.stdout.splitlines() if l.strip().startswith('GAP  S01')]
    if said is None:
        assert not gaps, gaps
    else:
        assert len(gaps) == 1 and said in gaps[0] and found.returncode == 1, found.stdout
        done = run(schema_rating.__file__, '--repo', repo)
        assert done.returncode == 2 and said in done.stderr


def test_sc004_the_bare_key_on_as_yaml_reads_it(repo):
    path = repo / '.claude' / 'kit.yml'
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    data['projects'][0]['rating'] = {'tenant': WHOLE}
    write(path, yaml.safe_dump(data).replace("'on'", 'on'))
    assert 'on: apart' in path.read_text(encoding='utf-8')
    assert 'GAP  S01' not in doctor(repo).stdout and '- `public.apart`: w' in printed(repo)


# FR-011 -------------------------------------------------------------------------------------------------------------

def test_fr011_the_texts():
    text = (KIT / 'references' / 'schema-rating.md').read_text(encoding='utf-8')
    part = text.split('## The tenant', 1)[1]
    example = yaml.safe_load(re.search(r'```yaml\n(.*?)```', part, re.S).group(1))['rating']
    assert schema_rating.kit_schema.tenant_problems(example['tenant']) == []
    rows = dict(re.findall(r'^\| (T\d) \|(.*)$', part, re.M))
    assert set(rows) == set(schema_rating.TENANT)
    for rule, about in schema_rating.TENANT.items():
        assert about.source in rows[rule] and about.weight in rows[rule], rule
    assert 'does not read' in part and 'row-level security' in part
    standard = (KIT / 'STANDARD.md').read_text(encoding='utf-8')
    (s01,) = re.findall(r'^\| S01 \|.*$', standard, re.M)
    assert all(f'`{w}`' in s01 for w in ('tenant', 'column', 'table', 'without', 'on', 'why')) and 'tenant: {column:' in s01


def test_an_index_no_search_uses_does_not_count():
    schema = made('tenant_mysql')
    (labels,) = [t for t in schema['tables'] if t['name'] == 'labels']
    assert labels['def'].count('KEY `labels_shop` (`shop_id`)') == 1
    labels['def'] = labels['def'].replace('KEY `labels_shop` (`shop_id`)', 'KEY `labels_shop` (`shop_id`) /*!80000 INVISIBLE */')
    found = schema_rating.rate(schema, {'tenant': ENTRY})['tenant']
    assert ('T3', 'labels', 'shop_id') in bare(found['findings'])


def test_the_tenants_and_the_tables_not_rated_are_not_apart():
    found = schema_rating.rate(made('tenant_mysql'), {'tenant': {**ENTRY, 'without': [{'on': 'shop*', 'why': 'x'}, {'on': 'held', 'why': 'y'}]},
                                                     'leave_out': ['held']})
    assert found['tenant']['without'] == [] and '`held` of tenant.without matches no table' in ' '.join(found['idle'])


def test_a_partial_unique_key_says_its_condition():
    schema = schema_of('postgresql', [
        ('public.shops', ['id'], []), ('public.a', ['id', 'shop_id', 'device'], [
            ('s', 'CREATE INDEX s ON public.a USING btree (shop_id)'),
            ('u', 'CREATE UNIQUE INDEX u ON public.a USING btree (device) WHERE (id > 0)')])])
    (listed,) = schema_rating.rate(schema, {'tenant': {'column': 'shop_id', 'table': 'shops'}})['tenant']['listed']
    assert listed.said == '`u` (device) where (id > 0)'


def test_a_link_to_a_shared_table_and_a_full_text_index():
    schema = schema_of('postgresql', [
        ('public.shops', ['id'], []), ('public.common', ['id'], []),
        ('public.a', ['id', 'shop_id', 'common_id'], [('s', 'CREATE INDEX s ON public.a USING btree (shop_id)')])],
        [{'table': 'public.a', 'columns': ['common_id'], 'parent_table': 'public.common', 'parent_columns': ['id']}])
    found = schema_rating.rate(schema, {'tenant': {'column': 'shop_id', 'table': 'shops'}})['tenant']
    assert bare(found['findings']) == {('T1', 'common', '')}
    mine = schema_of('mysql', [('shops', ['id'], []), ('b', ['id', 'shop_id'], [])])
    mine['tables'][1]['def'] = 'CREATE TABLE `b` (\n  `id` int NOT NULL,\n  `shop_id` int NOT NULL,\n  PRIMARY KEY (`id`),\n  FULLTEXT KEY `f` (`shop_id`)\n) ENGINE=InnoDB'
    found = schema_rating.rate(mine, {'tenant': {'column': 'shop_id', 'table': 'shops'}})['tenant']
    assert bare(found['findings']) == {('T3', 'b', 'shop_id')}


def test_sc002_the_record_of_the_trial_and_what_the_report_says_of_it():
    """Every finding of the trial was judged; the rules the report calls measured are those of the record."""
    text = (rating_fixtures.FOLDER / 'MEASURED.md').read_text(encoding='utf-8').split('\n## The tenant')[1]
    rows = re.findall(r'^\| (T\d) \| (\w+) \| (\d+) \| (\d+) \| (\d+) \|$', text, re.M)
    assert {r for r, *_ in rows} == set(schema_rating.TENANT)
    for rule, engine, found, judged, true in rows:
        assert found == judged == true, (rule, engine)
    assert {(r, e) for r, e, *_ in rows} == {(r, e) for r, es in schema_rating.MEASURED_T.items() for e in es}
