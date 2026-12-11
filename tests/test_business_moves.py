"""Spec 039, SC-011 and SC-012: the objects that have states, the table of the moves of those not drawn,
and the skill's report of which were drawn. The pages and reports were written by a session following the
skill and are kept under tests/fixtures/039 (pages/, runs/)."""
import re
import shutil

import business_fixture as bf
from business_fixture import LATER, LATER_PAGES, PAGES
from test_business_doc import (CITED, MEMBERS, check, directives, edit, forbidden, items, native, save,
                               visible_text)

RUNS = LATER / 'runs'
LIVING_C = bf.FIXTURES / 'C' / 'specs' / '_living' / 'members' / 'spec.md'
OBJECTS = ('Alpha', 'Beta', 'Gamma', 'Delta')


def built_c(tmp_path, pages):
    repo = tmp_path / 'C'
    bf.build_b(repo, pages=pages, kit=False, after=bf.build_c)
    return repo


def in_force_naming(name):
    """The ids of the requirements of fixture C's living spec that name an object."""
    found = re.findall(r'^- \*\*(001/FR-\d+)\*\*: (.*)$', LIVING_C.read_text(encoding='utf-8'), re.M)
    return {rid for rid, text in found if re.search(rf'\b{name}\b', text) and not text.startswith('Removed by')}


def requirement_of(source_id, page):
    (title,) = [a['title'] for n, bare, a, _ in directives(page) if n == 'source' and bare == [source_id]]
    return title.split(':')[0]


def report(name):
    text = (RUNS / f'{name}.txt').read_text(encoding='utf-8')
    return text.split('== report', 1)[1]


def objects(name):
    """{object: (drawn, {ids})} of the lines `- <object>: drawn|not drawn; named in <ids>` of a run's report."""
    found = {}
    for obj, state, ids in re.findall(r'^- (\w+): (drawn|not drawn); named in (.+)$', report(name), re.M):
        found[obj] = (state == 'drawn', set(re.findall(r'\d{3}/FR-\d+', ids)))
    return found


def test_sc011_in_c_three_lifecycles_and_a_table_of_the_moves_of_delta(tmp_path):
    page = LATER_PAGES / 'C' / 'members.archify.md'
    drawn = [a['source'] for kind, a in native(page) if kind == 'lifecycle']
    assert sorted(drawn) == ['members.alpha.lifecycle.json', 'members.beta.lifecycle.json',
                             'members.gamma.lifecycle.json']
    moves = [cells for kind, cells in items(page) if kind == 'move']
    assert moves and {cells[0] for cells in moves} == {'Delta'}
    for cells in moves:
        cited = CITED.findall(' '.join(cells))
        named = {requirement_of(c, page) for c in cited if c.startswith('req-')}
        assert named and named <= in_force_naming('Delta'), cells
    repo = built_c(tmp_path, LATER_PAGES / 'C')
    r = check(repo)
    assert {kind for _, kind in r.findings()} <= {'no code found'} and r.code in (0, 1), r.out + r.err
    assert forbidden(visible_text(repo / MEMBERS)) == []


def test_sc011_in_b_no_sentence_and_no_table():
    page = PAGES / 'B' / 'members.archify.md'
    assert not [d for d in directives(page) if d[0] == 'comparison']
    assert 'drawn' not in page.read_text(encoding='utf-8')
    assert objects('B') == {'member': (True, {'001/FR-002'})}


def limit(tmp_path, more):
    repo = built_c(tmp_path, LATER_PAGES / 'C')
    business = repo / 'docs' / 'business'
    for path in (LATER_PAGES / 'C-limit').iterdir():
        shutil.copy(path, business / path.name)
    if more:
        edit(repo / MEMBERS, lambda t: t.replace('@list id=rules\n', '@list id=rules\n| One rule more holds.'
                                                 '[](source:req-001-fr-001)[](source:join) |\n', 1))
    save(repo)
    return repo


def test_sc011_thirty_rules_besides_the_moves_are_not_over_the_size(tmp_path):
    repo = limit(tmp_path, more=False)
    page = repo / MEMBERS
    assert sum(1 for kind, _ in items(page) if kind == 'rule') == 30
    assert any(kind == 'move' for kind, _ in items(page))
    r = check(repo)
    assert 'over the size' not in {kind for _, kind in r.findings()}, r.out + r.err


def test_sc011_thirty_one_rules_are(tmp_path):
    repo = limit(tmp_path, more=True)
    assert sum(1 for kind, _ in items(repo / MEMBERS) if kind == 'rule') == 31
    r = check(repo)
    assert 'over the size' in {kind for _, kind in r.findings()}, r.out + r.err


def test_sc012_the_report_names_each_object_drawn_or_not_with_its_requirements():
    found = objects('C')
    assert set(found) == set(OBJECTS)
    assert {name for name, (drawn, _) in found.items() if drawn} == {'Alpha', 'Beta', 'Gamma'}
    for name, (_, ids) in found.items():
        assert ids == in_force_naming(name), name
    assert [len(found[name][1]) for name in OBJECTS] == [3, 2, 2, 2]


def test_review_a_move_with_no_requirement_citation_is_a_finding(tmp_path):
    repo = built_c(tmp_path, LATER_PAGES / 'C')
    edit(repo / MEMBERS, lambda t: t.replace('starts an idle Delta.[](source:req-001-fr-010) |',
                                             'starts an idle Delta. |'))
    save(repo)
    r = check(repo)
    assert any(l.endswith(': no requirement citation: move "Delta: Idle to Busy"') for l in r.lines), r.out
