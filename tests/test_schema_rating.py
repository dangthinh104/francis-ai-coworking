"""Spec 045: the rating, on the made schemas of rating_fixtures.py and on schemas written here."""
import json
import re
import shutil
import sys

import pytest

import rating_fixtures
from test_kit_gate import commit, git, start_repo, write
from test_schema_file import ENTRY, FILE, KIT, doctor, entry
from test_standard import manifest, project, run, save  # noqa: F401

RATING = KIT / 'skills' / 'map-project' / 'scripts' / 'schema_rating.py'
sys.path.insert(0, str(RATING.parent))
import schema_rating  # noqa: E402

ENGINES = list(rating_fixtures.FOUND)
OK = {'rule': 'C3', 'why': 'kept in UTC', 'by': 'Ann', 'date': '2026-12-14'}


def made(name):
    return json.loads((rating_fixtures.FOLDER / f'{name}.json').read_text(encoding='utf-8'))


def bare(findings):
    return {(f.rule, f.table.split('.')[-1], ' '.join(f.columns)) for f in findings}


@pytest.fixture
def repo(project):  # noqa: F811
    """A conforming project with the PostgreSQL fixture as its schema file and the entry it was built from."""
    if not (project / '.git').exists():
        start_repo(project)
    for key, value in (('user.email', 'p@example.invalid'), ('user.name', 'p'), ('core.autocrlf', 'false')):
        git(project, 'config', key, value)
    give(project, 'postgresql')
    return project


def give(repo, name):
    """The made schema as the project's file, current for the entry and the migration beside it."""
    schema = made(name)
    stamp = schema['stamp']
    entry(repo, **{k: stamp.get(k) for k in (*ENTRY, 'schemas')})
    sql = rating_fixtures.MADE[name][4]
    (repo / 'all.sql').write_bytes(sql.encode())
    write(repo / FILE, json.dumps(schema, ensure_ascii=False, indent=1) + '\n')
    commit(repo)


def rating(repo, **parts):
    data = manifest(repo)
    data['projects'][0]['rating'] = parts
    save(repo, data)


def rate(repo, *args):
    return run(RATING, '--repo', repo, *args)


def printed(repo, *args):
    done = rate(repo, *args)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def section(text, title):
    """The lines under the heading that starts with `title`."""
    found = re.search(rf'^(#+) {re.escape(title)}.*?\n(.*?)(?=^#{{1,3}} |\Z)', text, re.M | re.S)
    return found.group(2).strip().splitlines() if found else []


# SC-001, SC-002 -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('engine', ENGINES)
def test_sc001_each_fault_is_found_and_no_right_form_is(engine):
    found = schema_rating.rate(made(engine), {'money': ['b4_money.total']})
    assert found['idle'] == []
    got, wanted = bare(found['findings']), rating_fixtures.FOUND[engine]
    assert got == wanted, f'missing {sorted(wanted - got)}, too many {sorted(got - wanted)}'
    assert len(got) == len(found['findings']), 'a finding is given twice'


@pytest.mark.parametrize('engine', ENGINES)
def test_sc001_every_rule_of_the_engine_has_a_fault_and_a_right_form(engine):
    schema = {(t['name'].split('.')[-1], c['name']) for t in made(engine)['tables'] for c in t['columns']}
    found = rating_fixtures.FOUND[engine]
    for rule, about in schema_rating.RULES.items():
        if engine in about.engines:
            assert any(r == rule for r, _, _ in found), rule
            table, _, column = rating_fixtures.RIGHT[rule].partition('.')
            right = {(t, c) for t, c in schema if t.startswith(table) and column in ('', c)}
            assert right, rule
            assert not any(r == rule and (t, c) in right for r, t, of in found for c in of.split() or ['id']), rule


def one(engine, **table):
    """The findings of a schema of one table `t`, as (rule, columns)."""
    data = {'name': 'public.t' if engine == 'postgresql' else 't', 'type': 'BASE TABLE',
            'constraints': [{'name': 'pk', 'type': 'PRIMARY KEY', 'def': 'PRIMARY KEY (id)', 'columns': ['id']}], **table}
    data['columns'] = [{'name': n, 'type': k, 'nullable': True} for n, k in table['columns'].items()]
    data['indexes'] = [{'name': f'i{n}', 'def': d} for n, d in enumerate(table.get('indexes', []))]
    schema = {'stamp': {'engine': engine, 'schemas': ['public']}, 'tables': [data], 'relations': []}
    return [(f.rule, ' '.join(f.columns)) for f in schema_rating.rate(schema, {})['findings']]


@pytest.mark.parametrize('where, left', [
    ('((b IS NOT NULL) AND (a > 0))', False), ('((b IS NOT NULL) OR (a > 0))', True), ('(deleted_at IS NULL)', True),
    ('(NOT (b IS NOT NULL))', True), ('("b" IS NOT NULL)', False)])
def test_c2_reads_the_where(where, left):
    got = one('postgresql', columns={'id': 'integer', 'b': 'integer'},
              indexes=[f'CREATE UNIQUE INDEX i0 ON public.t USING btree (id2, b) WHERE {where}'])
    assert got == ([('C2', 'b')] if left else [])


def test_names_with_marks_inside_are_read_whole():
    got = one('postgresql', columns={'id': 'integer', 'a, (b)': 'integer', 'c': 'integer'},
              indexes=['CREATE INDEX i0 ON public.t USING btree ("a, (b)")',
                       'CREATE INDEX i1 ON public.t USING btree ("a, (b)", c)'])
    assert got == [('Q2', 'a, (b)')]


def test_q2_wants_an_index_over_all_rows():
    on = 'INDEX i{} ON public.t USING btree'
    assert one('postgresql', columns={'id': 'integer', 'a': 'integer', 'b': 'integer'}, indexes=[
        f'CREATE {on.format(0)} (a)', f'CREATE {on.format(1)} (a, b) WHERE (b > 0)']) == []


def test_q2_says_nothing_of_a_table_without_its_definition():
    columns, indexes = {'id': 'int', 'a': 'int', 'b': 'int'}, ['KEY i0 (a) USING BTREE', 'KEY i1 (a, b) USING BTREE']
    assert one('mariadb', columns=columns, indexes=indexes) == []


def test_c4_leaves_out_a_key_that_holds_the_primary_one():
    columns = {'id': 'integer', 'slug': 'text', 'deleted_at': 'timestamp with time zone'}
    on = 'CREATE UNIQUE INDEX i0 ON public.t USING btree'
    assert ('C4', 'id slug') not in one('postgresql', columns=columns, indexes=[f'{on} (id, slug)'])
    assert ('C4', 'slug') in one('postgresql', columns=columns, indexes=[f'{on} (slug)'])


def test_b2_wants_numbers_that_follow_and_one_type():
    columns = {'id': 'integer', 'a1': 'text', 'a2': 'text', 'a3': 'text', 'a7': 'text', 'b_9': 'text', 'b_10': 'text',
               'c': 'text', 'c3': 'text', 'x1': 'text', 'x2': 'integer', 'y1': 'text',
               'y_1': 'text', 'y2': 'text'}
    assert one('postgresql', columns=columns) == [('B2', 'a1 a2 a3'), ('B2', 'b_9 b_10'), ('B2', 'y1 y2')]


# SC-003 -------------------------------------------------------------------------------------------------------------

def test_sc003_the_report_names_the_rules_measured_as_the_record_says():
    """The record of the reading by someone else stands beside the fixtures; the command repeats its verdicts."""
    text = (rating_fixtures.FOLDER / 'MEASURED.md').read_text(encoding='utf-8').split('\n## ')[0]
    rows = re.findall(r'^\| (\w+) \| (\w+) \| (\d+) \| (\d+) \| (\d+) \|$', text, re.M)
    assert rows
    for rule, engine, found, judged, true in rows:
        found, judged, true = int(found), int(judged), int(true)
        assert judged == min(found, 20), (rule, engine)
        assert true * 100 >= judged * 80 and (judged >= 5 or true == judged), (rule, engine)
        assert (engine in schema_rating.MEASURED.get(rule, ())) == (judged >= 5), (rule, engine)
    named = {(r, e) for r, e, *_ in rows}
    assert {(r, e) for r, engines in schema_rating.MEASURED.items() for e in engines} <= named


# SC-004 -------------------------------------------------------------------------------------------------------------

def test_sc004_what_an_acceptance_covers(repo):
    before = printed(repo)
    assert 'C3 2' in before and 'C6 1' in before and 'C2 3' in before
    rating(repo, accepted=[OK])
    text = printed(repo)
    assert 'C3 0' in text and '### C3' not in text and 'C6 1' in text and 'C2 3' in text
    accepted = '\n'.join(section(text, 'Accepted'))
    assert 'kept in UTC (Ann, 2026-12-14)' in accepted and accepted.count('c3_times') == 2

    rating(repo, accepted=[{**OK, 'rule': 'C6', 'on': ['c6_keyless']}, {**OK, 'on': ['c3_times.starts_at']}])
    text = printed(repo)
    assert 'C6 0' in text and 'C3 1' in text

    rating(repo, accepted=[{**OK, 'rule': 'B2', 'on': ['b2_numbers.phone1']}])
    text = printed(repo)
    assert 'B2 2' in text and 'accepted: B2 on `b2_numbers.phone1` covers no finding' in text
    rating(repo, accepted=[{**OK, 'rule': 'B2', 'on': ['b2_numbers.phone1', 'b2_numbers.phone2']}])
    assert 'B2 1' in printed(repo)


def test_sc004_on_as_a_person_writes_it_in_yaml(repo):
    path = repo / '.claude' / 'kit.yml'
    rating(repo, accepted=[{**OK, 'on': ['c3_times.starts_at']}])
    text = path.read_text(encoding='utf-8')
    bare_key = re.sub(r'''(['"]?)\bon\b\1:''', 'on:', text)
    import yaml
    assert True in yaml.safe_load(bare_key)['projects'][0]['rating']['accepted'][0]
    write(path, bare_key)
    assert 'C3 1' in printed(repo) and 'GAP  S01' not in doctor(repo).stdout


def test_an_accepted_candidate_leaves_the_candidates(repo):
    assert any('c5_by_table' in l for l in section(printed(repo), 'Candidates, C5'))
    rating(repo, accepted=[{**OK, 'rule': 'C5', 'on': ['c5_by_table']}])
    text = printed(repo)
    assert not any('c5_by_table' in l for l in section(text, 'Candidates, C5'))
    assert any('c5_by_table' in l for l in section(text, 'Accepted'))


def test_sc004_a_key_on_an_expression_is_accepted_by_the_columns_it_names(repo):
    rating(repo, accepted=[{**OK, 'rule': 'C4', 'on': ['c4_lowered.tenant']}])
    assert 'C4 2' in printed(repo) and 'covers no finding' in printed(repo)
    rating(repo, accepted=[{**OK, 'rule': 'C4', 'on': ['c4_lowered.tenant', 'c4_lowered.email']}])
    assert 'C4 1' in printed(repo)


def test_fr008_an_item_after_another_that_took_its_findings(repo):
    rating(repo, accepted=[OK, {**OK, 'on': ['c3_times']}])
    assert 'C3 on `c3_times` covers only what an item above it accepts' in printed(repo)


def test_a_table_without_its_definition_is_said(repo):
    give(repo, 'mariadb')
    assert any('Q2, C7 and B5 were not checked' in l and 'c2_versioned' in l for l in section(printed(repo), 'Rules'))


@pytest.mark.parametrize('where, columns', [
    ("((status)::text = 'a'::text)", {'status'}), ('b IS NOT NULL AND (k = 1 OR k = 2)', {'b', 'k'}), ('b > 0 OR b < -5', {'b'}),
    ('b > 0 OR c > 0', set()), ('b IS NULL', set()), ('b IS DISTINCT FROM 3', set()), ('coalesce(b, 0) = 0', set()),
    ("CASE WHEN a = 1 AND b = 2 THEN 1 END = 1", set()), ('"b AND c" NOTNULL', {'b AND c'}), ('b IN (1, 2)', {'b'}),
    ("note = 'x OR y'", {'note'}), ('NOT (b > 0)', set())])
def test_the_columns_a_where_keeps_from_null(where, columns):
    assert schema_rating.not_null(where) == columns


@pytest.mark.parametrize('text, table, column', [
    ('a', 'public.a', None), ('a*', 'public.ab', None), ('app.a', 'app.a', None), ('app.*', 'app.x', None),
    ('a.b', 'public.a', 'b'), ('*.b', 'public.a', 'b'), ('app.a.b', 'app.a', 'b'), ('public.a', 'public.a', None)])
def test_a_pattern_is_read_in_one_way(text, table, column):
    pattern = schema_rating.Pattern(text, 'postgresql', ['app', 'public'])
    if column is None:
        assert pattern.is_table(table) and not pattern.is_column(table, 'b')
    else:
        assert pattern.is_column(table, column) and not pattern.is_table(table)
    assert not pattern.is_table('other.a') and not pattern.is_column('app.q.b', 'b')


# SC-005 -------------------------------------------------------------------------------------------------------------

def test_sc005_without_an_entry_and_with_two_projects(repo):
    assert 'Rating of the schema of' in printed(repo)
    data = manifest(repo)
    second = json.loads(json.dumps(data['projects'][0]))
    second.update(name='second', root='second')
    data['projects'].append(second)
    save(repo, data)
    (repo / 'second' / 'docs' / 'diagrams').mkdir(parents=True)
    shutil.copy(rating_fixtures.FOLDER / 'mysql.json', repo / 'second' / FILE)
    assert 'of second' in printed(repo, '--project', 'second') and 'MySQL 8.0' in printed(repo, '--project', 'second')
    unnamed = rate(repo)
    assert unnamed.returncode == 2 and 'second' in unnamed.stderr


def remove(repo):
    (repo / FILE).unlink()


CASES = {
    'no file': (remove, 'schema_file.py'),
    'a merge conflict': (lambda r: write(r / FILE, '<<<<<<< HEAD\n'), 'cannot be read'),
    'a file of another kind': (lambda r: write(r / FILE, '{"stamp": {}}'), 'does not say its engine'),
    'a broken entry': (lambda r: rating(r, accepted=[{'rule': 'C3'}]), 'why must be a text'),
    'no repository': (lambda r: shutil.rmtree(r / '.claude'), 'kit.yml is missing'),
}


@pytest.mark.parametrize('case', CASES)
def test_sc005_what_cannot_be_rated_says_why(repo, case):
    act, said = CASES[case]
    act(repo)
    done = rate(repo)
    assert done.returncode == 2 and said in done.stderr and done.stdout == '', done.stdout + done.stderr


# SC-006, SC-007, SC-008 ---------------------------------------------------------------------------------------------

def test_sc006_the_rules_that_did_not_run(repo):
    give(repo, 'mysql')
    text = printed(repo)
    rules = section(text, 'Rules')
    for rule in ('Q1', 'C1', 'C3', 'B3'):
        assert any(re.match(rf'- {rule} did not run on MySQL: \w+', l) for l in rules), rules
        assert not re.search(rf'\b{rule} \d', text)
    (new,) = [l for l in rules if 'Not yet measured on MySQL' in l]
    assert re.search(r'\bC7\b', new)


def test_sc007_what_was_not_rated_and_what_laravel_wrote(repo):
    give(repo, 'laravel')
    rating(repo, framework='laravel', leave_out=['old_*', 'nowhere'], money=['orders.totl'])
    text = printed(repo)
    left = '\n'.join(section(text, 'Not rated'))
    assert '`public.seen`: a view' in left and '`public.sessions`: a table of Laravel' in left
    assert '`public.old_2025`: left out by `old_*`' in left
    idle = '\n'.join(section(text, 'In the entry'))
    assert '`orders.totl` of money matches no column' in idle and '`nowhere` of leave_out' in idle and 'old_' not in idle
    notes = '\n'.join(section(text, 'Written by Laravel'))
    assert re.search(r'C3,.*: 5 columns', notes) and re.search(r'B3,.*: 2 columns', notes)
    assert section(text, 'C3:')[-1] == '- `public.events` (starts_at): timestamp(0) without time zone'
    assert section(text, 'B3:')[-1] == '- `public.events` (number): integer' and 'C3 1' in text and 'B3 1' in text
    assert '2 tables rated' in text and '1 of 2 tables have no finding' in text


def test_sc007_an_acceptance_does_not_change_the_note(repo):
    give(repo, 'laravel')
    rating(repo, framework='laravel', accepted=[OK])
    text = printed(repo)
    assert re.search(r'C3,.*: 5 columns', text) and len([l for l in section(text, 'Accepted') if 'starts_at' in l]) == 1


def test_sc008_a_stale_file_is_rated_and_said_first(repo):
    assert 'STALE' not in printed(repo)
    (repo / 'all.sql').write_bytes(b'create table z(a int);\n')
    commit(repo)
    text = printed(repo)
    head = text.split('## Counts')[0]
    assert 'STALE: the migration files have changed' in head and '### Q1' in text
    assert 'PostgreSQL 17' in head and '0000000000' in head and 'tables rated' in head


# FR-003, FR-004, SC-009, SC-010 -------------------------------------------------------------------------------------

def test_fr003_fr004_sources_and_counts_and_no_total(repo):
    text = printed(repo)
    for rule in {r for r, _, _ in rating_fixtures.FOUND['postgresql']} - {'C5'}:
        (about,) = [l for l in section(text, f'{rule}:') if l.startswith('Weight:')]
        assert schema_rating.RULES[rule].source in about and schema_rating.RULES[rule].weight in about
    counts = section(text, 'Counts')
    assert [l.split(':')[0] for l in counts[:3]] == ['- query speed', '- consistency', '- good practice']
    assert 'C5' not in ' '.join(counts) and not any('C5' in l for l in text.split('## Findings')[1].split('## Candidates')[0].splitlines()) and not re.search(r'total|score|grade', ' '.join(counts), re.I)
    assert len(section(text, 'Candidates, C5')) > 2


@pytest.mark.parametrize('parts, said', [
    ({'extra': 1}, 'unknown keys: extra'), ({'framework': 'rails'}, 'framework must be one of'),
    ({'framework': ['laravel']}, 'framework must be one of'), ({'leave_out': 'a'}, 'leave_out must be'),
    ({'money': []}, 'money must be'), ({'accepted': {}}, 'accepted must be a list'), ({'accepted': ['C3']}, 'must be a mapping'),
    ({'accepted': [{**OK, 'rule': 'Z9'}]}, 'rule must be one of'), ({'accepted': [{**OK, 'rule': ['C3']}]}, 'rule must be one of'),
    *[({'accepted': [{k: v for k, v in OK.items() if k != gone}]}, f'{gone} must be') for gone in OK],
    ({'accepted': [{**OK, 'date': '14/12/2026'}]}, 'date must be'), ({'accepted': [{**OK, 'date': '2026-13-01'}]}, 'date must be'),
    ({'accepted': [{**OK, 'on': 'a'}]}, 'on must be'), ({'accepted': [{**OK, 'until': 1}]}, 'unknown keys: until'),
    ({}, None), ({'framework': 'laravel', 'leave_out': ['a'], 'money': ['a.b'], 'accepted': [OK, {**OK, 'on': ['a']}]}, None)])
def test_sc009_s01_reads_the_entry(repo, parts, said):
    rating(repo, **parts)
    found = doctor(repo)
    gaps = [l for l in found.stdout.splitlines() if l.strip().startswith('GAP  S01')]
    if said is None:
        assert not gaps, gaps
    else:
        assert len(gaps) == 1 and said in gaps[0] and found.returncode == 1, found.stdout


def test_sc009_a_rating_without_a_schema_and_a_date_yaml_reads(repo):
    path = repo / '.claude' / 'kit.yml'
    import yaml
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    data['projects'][0]['rating'] = {'accepted': [OK]}
    write(path, yaml.safe_dump(data).replace("'2026-12-14'", '2026-12-14'))
    assert 'GAP  S01' not in doctor(repo).stdout and 'Ann, 2026-12-14' in printed(repo)
    del data['projects'][0]['schema']
    save(repo, data)
    assert 'rating needs a schema entry' in doctor(repo).stdout


def test_sc010_the_texts():
    standard = (KIT / 'STANDARD.md').read_text(encoding='utf-8')
    (s01,) = re.findall(r'^\| S01 \|.*$', standard, re.M)
    assert all(f'`{part}`' in s01 for part in ('rating', 'framework', 'leave_out', 'money', 'accepted'))
    text = (KIT / 'references' / 'schema-rating.md').read_text(encoding='utf-8')
    rows = {r: rest for r, rest in re.findall(r'^\| ([QCB]\d) \|(.*)$', text, re.M)}
    assert set(rows) == set(schema_rating.RULES) == set(schema_rating.RUN) == set(schema_rating.kit_schema.RULES)
    for rule, about in schema_rating.RULES.items():
        assert about.source in rows[rule] and about.weight in rows[rule], rule
        engines = 'all' if about.engines == schema_rating.ALL else ', '.join(about.engines)
        assert f'| {engines} |' in rows[rule], rule
    import yaml
    example = yaml.safe_load(re.findall(r'```yaml\n(.*?)```', text, re.S)[0])     # the second is the tenant's (047)
    assert set(example['rating']) == set(schema_rating.kit_schema.RATING) - {'tenant'}
    assert schema_rating.kit_schema.rating_problems({'schema': {}, **example}) == []
    assert schema_rating.kit_schema.accepted_of(example['rating'])[1]['on'] == ['attendances.guest_id']
    assert 'references/schema-rating.md' in (KIT / 'skills' / 'map-project' / 'SKILL.md').read_text(encoding='utf-8')
