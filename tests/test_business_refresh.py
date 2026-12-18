"""Spec 039, SC-001 to SC-006: the refresh, run by hand, which re-points moved citations and re-pins a page,
and changes nothing where it cannot.

A test that renders needs node and archify where Claude Code finds skills; without them it is skipped, with
that reason. The cases that stop before a render run everywhere."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import business_fixture as bf
from archify_fakes import business_env, installed_archify
from business_fixture import FIXTURES
from test_business_doc import (INDEX, MEMBERS, Checked, b, b_template, change_first_line, check,  # noqa: F401
                               diagram_files, edit, head, insert_above, living, repeat_block, save, sources,
                               unparseable, without_node)
from test_business_doctor import copy, counts, doctor, removed
from test_kit_gate import gate

SCRIPTS = Path(__file__).resolve().parent.parent / 'plugins' / 'francis-kit' / 'skills' / 'business-doc' / 'scripts'
REFRESH = SCRIPTS / 'refresh.py'
EVENTS = 'docs/business/events.archify.md'
ARCHIFY_URL = 'https://github.com/tt-a1i/archify'


def archify_found():
    return installed_archify() is not None


renders = pytest.mark.skipif(not archify_found(), reason='the refresh renders: node and archify are needed')


def refresh(repo, env=None, script=None):
    done = subprocess.run([sys.executable, *(script or [str(REFRESH)]), '--root', '.'], cwd=repo,
                          capture_output=True, text=True, encoding='utf-8', env=env or business_env())
    return Checked(done)


@pytest.fixture(scope='session')
def d_template(tmp_path_factory):
    repo = tmp_path_factory.mktemp('d') / 'D'
    bf.build_d(repo)
    return repo


@pytest.fixture
def d(d_template, tmp_path):
    repo = tmp_path / 'D'
    shutil.copytree(d_template, repo)
    return repo


def files(repo):
    """{path: bytes} of every file under docs/business."""
    business = repo / 'docs' / 'business'
    return {p.relative_to(repo).as_posix(): p.read_bytes() for p in sorted(business.rglob('*')) if p.is_file()}


def page_files(repo, page):
    stem = page[:-len('.archify.md')]
    return {k: v for k, v in files(repo).items() if k.startswith(stem + '.')}


def masked(repo):
    """Each page's source and diagram files with their line numbers and pins left out (SC-003)."""
    out = {}
    for name, data in files(repo).items():
        if name.endswith('.archify.md'):
            text = data.decode('utf-8')
            # only a well-formed value is masked: a corrupted one, or a line glued to the next, shows
            out[name] = re.sub(r' (lines=\d+(?::\d+)?|repo_revision=[0-9a-f]{40})(?=[ \t]*\r?$)',
                               lambda m: ' ' + m.group(1).split('=')[0] + '=*', text, flags=re.M)
        elif name.endswith('.json'):
            out[name] = mask_json(json.loads(data.decode('utf-8')))
    return out


def mask_json(node):
    if isinstance(node, dict):
        return {k: ('*' if k in ('line', 'end_line', 'revision') else mask_json(v)) for k, v in node.items()}
    if isinstance(node, list):
        return [mask_json(v) for v in node]
    return node


def pins(repo):
    """{file: pin} of every page source and diagram file that has one."""
    found = {}
    for name, data in files(repo).items():
        if name.endswith('.archify.md'):
            found[name] = re.search(r' repo_revision=(\S+)', data.decode('utf-8')).group(1)
        elif name.endswith('.json'):
            rev = json.loads(data.decode('utf-8')).get('meta', {}).get('repository', {}).get('revision')
            if rev:
                found[name] = rev
    return found


def refreshed(repo, code=0):
    """Run the refresh, and check SC-003 on what it changed: only line numbers and pins."""
    before = masked(repo)
    r = refresh(repo)
    assert r.code == code, r.out + r.err
    assert masked(repo) == before
    return r


def insert_in(repo, path, above):
    """A comment line inserted above the line `above` (1-based) of a file, committed alone."""
    lines = (repo / path).read_text(encoding='utf-8').split('\n')
    lines.insert(above - 1, '# a line above')
    (repo / path).write_text('\n'.join(lines), encoding='utf-8')
    save(repo, f'a line above {path}:{above}')


def lifecycle_sources(repo):
    (path,) = diagram_files(repo / MEMBERS)
    data = json.loads(path.read_text(encoding='utf-8'))
    return [s for state in data['states'] for s in state.get('sources', [])]


# SC-001

@renders
def test_sc001_the_moved_change_is_re_pointed_pinned_and_rendered(b):
    insert_above(b)
    save(b)
    html = (b / 'docs' / 'business' / 'members.html').read_bytes()
    refreshed(b)
    assert sources(b / MEMBERS)['join']['lines'] == '12:15'
    assert set(pins(b).values()) == {head(b)}
    assert (b / 'docs' / 'business' / 'members.html').read_bytes() != html
    assert check(b).code == 0


@renders
def test_sc001_a_moved_line_of_a_diagram_file_is_re_pointed(b):
    (cited,) = lifecycle_sources(b)
    insert_in(b, cited['path'], cited['line'])
    refreshed(b)
    (moved,) = lifecycle_sources(b)
    assert (moved['line'], moved['end_line']) == (cited['line'] + 1, cited['end_line'] + 1)
    assert set(pins(b).values()) == {head(b)}
    assert check(b).code == 0


@renders
def test_sc001_all_ok_pins_every_page_at_head_and_a_second_run_exits_0(b):
    lines = {k: v['lines'] for k, v in sources(b / MEMBERS).items() if 'lines' in v}
    refreshed(b)
    assert {k: v['lines'] for k, v in sources(b / MEMBERS).items() if 'lines' in v} == lines
    assert set(pins(b).values()) == {head(b)} and head(b) != bf.COMMITS['P']
    assert check(b).code == 0
    save(b, 'refreshed')
    refreshed(b)
    assert check(b).code == 0


@renders
def test_sc001_a_changed_sentence_is_rendered_again(b):
    from test_business_doc import change_sentence
    edit(b / MEMBERS, change_sentence)
    save(b)
    assert 'HTML out of date' in check(b).out
    refreshed(b)
    assert check(b).code == 0


# SC-002

def grow_first_line(repo):
    """The first line `join` cites, with text put in at its end: 050's `changed`."""
    from test_business_doc import join_lines
    start, _ = join_lines(repo)
    lines = (repo / 'src' / 'members.py').read_text(encoding='utf-8').split('\n')
    lines[start - 1] = lines[start - 1].rstrip('\r') + '  # grown'
    (repo / 'src' / 'members.py').write_text('\n'.join(lines), encoding='utf-8')


def insert_above_open(repo):
    start = int(sources(repo / EVENTS)['open']['lines'].split(':')[0])
    insert_in(repo, 'src/events.py', start)
    return start


@renders
@pytest.mark.parametrize('broken,verdict', [
    (change_first_line, 'lost'),
    (lambda r: (r / 'src' / 'members.py').unlink(), 'file gone'),
    (repeat_block, 'ambiguous'),
    (lambda r: grow_first_line(r), 'changed'),       # 050/FR-009, 050/SC-008
])
def test_sc002_a_page_with_a_broken_citation_is_left_and_the_others_refreshed(d, broken, verdict):
    broken(d)
    save(d)
    start = insert_above_open(d)
    members = page_files(d, MEMBERS)
    r = refreshed(d, code=1)
    assert page_files(d, MEMBERS) == members
    line = next(l for l in r.lines if 'members.archify.md' in l and f': {verdict}: ' in l)
    assert 'join' in line, r.out
    begin, end = sources(d / EVENTS)['open']['lines'].split(':')
    assert int(begin) == start + 1
    assert pins(d)[EVENTS] == head(d)
    assert check(d).findings() and all(page == MEMBERS for page, _ in check(d).findings())


# SC-003

@renders
def test_sc003_a_citation_not_in_force_is_kept(b):
    insert_above(b)
    edit(living(b), lambda t: re.sub(r'^(- \*\*001/FR-001\*\*:).*$',
                                     r'\1 Removed by specs/009-q (was specs/001-a)', t, flags=re.M))
    save(b)
    refreshed(b)
    assert sources(b / MEMBERS)['join']['lines'] == '12:15'
    assert 'req-001-fr-001' in sources(b / MEMBERS)
    assert {kind for _, kind in check(b).findings()} == {'not in force'}


# SC-004 and SC-005: nothing written, every case named

def unchanged(repo, before, r, code, *words):
    assert r.code == code, r.out + r.err
    assert files(repo) == before
    assert bf.git(repo, 'status', '--porcelain', 'docs/business') == ''
    for word in words:
        assert word in r.out, (word, r.out)


@renders
def test_sc004_an_uncommitted_cited_file(d):
    insert_above(d)
    before = files(d)
    unchanged(d, before, refresh(d), 1, 'src/members.py', 'commit first')


@renders
def test_sc004_a_page_that_cannot_be_read(d):
    insert_above_open(d)
    edit(d / MEMBERS, unparseable)
    save(d)
    before = files(d)
    unchanged(d, before, refresh(d), 2, f'{MEMBERS}: cannot be read: ')


def no_archify_env(tmp_path, keep_folder=False):
    home = tmp_path / 'home'
    (home / '.claude' / 'skills').mkdir(parents=True)
    if keep_folder:
        (home / '.claude' / 'skills' / 'archify' / 'bin').mkdir(parents=True)
    return {**business_env(), 'CLAUDE_CONFIG_DIR': str(home / '.claude'), 'HOME': str(home), 'USERPROFILE': str(home)}


def test_sc004_node_missing(b):
    insert_above(b)
    save(b)
    before = files(b)
    r = refresh(b, env=without_node())
    unchanged(b, before, r, 2, 'node', ARCHIFY_URL)


def test_sc004_archify_entry_script_missing(b, tmp_path):
    insert_above(b)
    save(b)
    before = files(b)
    r = refresh(b, env=no_archify_env(tmp_path, keep_folder=True))
    unchanged(b, before, r, 2, 'archify.mjs', ARCHIFY_URL)


def test_sc004_no_docs_business(b):
    removed(b)
    r = refresh(b)
    assert r.code == 2 and 'docs/business' in r.out and not (b / 'docs' / 'business').exists(), r.out


@renders
def test_sc004_a_render_that_fails(b):
    insert_above(b)
    save(b)
    before = files(b)
    env = {**business_env(), 'NODE_OPTIONS': f'--import={(FIXTURES / "fail-members.mjs").resolve().as_uri()}'}
    r = refresh(b, env=env)
    unchanged(b, before, r, 2, 'members', 'render')


def test_sc004_a_lost_citation_and_archify_missing_are_both_named(b, tmp_path):
    change_first_line(b)
    save(b)
    before = files(b)
    r = refresh(b, env=no_archify_env(tmp_path))
    unchanged(b, before, r, 2, ': lost: ', ARCHIFY_URL)


@renders
def test_sc004_a_requirement_added_since_the_page_was_written(b):
    insert_above(b)
    edit(living(b), lambda t: t + '- **001/FR-004**: The secretary MUST greet each new member. (specs/001-a)\n')
    save(b)
    before = files(b)
    unchanged(b, before, refresh(b), 1, '001/FR-004', 'business-doc skill')


def test_sc005_a_refresh_that_breaks_exits_2(b):
    crash = ['-c', 'import subprocess, runpy, sys\n'
                   'def boom(*a, **k):\n    raise RuntimeError("not foreseen")\n'
                   'subprocess.run = boom\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name="__main__")\n',
             str(REFRESH)]
    before = files(b)
    r = refresh(b, script=crash)
    assert r.code == 2 and 'RuntimeError: not foreseen' in r.err and 'Traceback' not in r.err, r.out + r.err
    assert files(b) == before


# SC-006: neither the doctor nor the gate runs the refresh

def test_sc006_the_doctor_and_the_gate_report_and_change_nothing(b, tmp_path):
    without = doctor(removed(copy(b, tmp_path, 'none')))
    insert_above(b)
    save(b)
    found = doctor(b)
    stale = [l for l in found.stdout.splitlines() if l.strip().startswith('STALE S21')]
    assert stale and f'{MEMBERS}: moved: ' in found.stdout, found.stdout
    assert found.returncode == without.returncode
    verdict = gate(b)
    assert verdict.code == 0 and verdict.verdict.startswith('kit-gate: passed: '), '\n'.join(verdict.lines)
    assert bf.git(b, 'status', '--porcelain') == ''


# The review of 039: the exact value written, whatever the number of its digits

def source_line(repo, page, sid):
    (line,) = [l for l in (repo / page).read_bytes().decode('utf-8').split('\n') if l.startswith(f'@source {sid} ')]
    return line.rstrip('\r')


def delete_lines(repo, path, first, count):
    lines = (repo / path).read_text(encoding='utf-8').split('\n')
    assert all(not l.strip() for l in lines[first - 1:first - 1 + count])
    del lines[first - 1:first - 1 + count]
    (repo / path).write_text('\n'.join(lines), encoding='utf-8')


@renders
def test_review_a_range_that_loses_a_digit_then_gains_one_is_written_exactly(b):
    assert sources(b / MEMBERS)['join']['lines'] == '11:14'
    delete_lines(b, 'src/members.py', 9, 2)
    save(b, 'two blank lines fewer')
    refreshed(b)
    assert source_line(b, MEMBERS, 'join').endswith(' lines=9:12'), source_line(b, MEMBERS, 'join')
    assert check(b).code == 0
    save(b, 'refreshed')
    insert_in(b, 'src/members.py', 9)
    refreshed(b)
    assert source_line(b, MEMBERS, 'join').endswith(' lines=10:13'), source_line(b, MEMBERS, 'join')
    assert check(b).code == 0


@renders
def test_review_a_single_line_and_a_quoted_title_that_looks_like_an_argument(b):
    # archify takes only a range, start:end, so one line is N:N
    edit(b / MEMBERS, lambda t: t.replace('@source join ', '@source one title="join lines=12 here" '
                                          'path=src/members.py lines=11:11\n@source join ', 1))
    insert_above(b)
    save(b)
    refreshed(b)
    assert source_line(b, MEMBERS, 'one') == '@source one title="join lines=12 here" path=src/members.py lines=12:12'
    assert source_line(b, MEMBERS, 'join').endswith(' lines=12:15')
    assert check(b).code == 0


@renders
def test_review_a_page_in_a_subfolder_with_the_name_of_another(b):
    sub = b / 'docs' / 'business' / 'more'
    sub.mkdir()
    for path in (b / 'docs' / 'business').glob('members.*'):
        shutil.copyfile(path, sub / path.name)
    insert_above(b)
    save(b)
    refreshed(b)
    for page in (MEMBERS, 'docs/business/more/members.archify.md'):
        assert source_line(b, page, 'join').endswith(' lines=12:15'), page
    assert set(pins(b).values()) == {head(b)}
    assert sorted(p.relative_to(b).as_posix() for p in sub.iterdir()) == sorted(
        f'docs/business/more/{n}' for n in ('members.archify.md', 'members.html', 'members.member.lifecycle.json'))
    assert check(b).code == 0


@renders
def test_review_a_file_that_is_a_symlink_is_not_written_through(b, tmp_path):
    outside = tmp_path / 'outside.html'
    outside.write_bytes(b'not the page')
    html = b / 'docs' / 'business' / 'members.html'
    html.unlink()
    try:
        os.symlink(outside, html)
    except OSError:
        pytest.skip('this system does not let a test make a symlink')
    insert_above(b)
    save(b)
    before = files(b)
    r = refresh(b)
    assert r.code == 2 and 'symlink' in r.out, r.out + r.err
    assert outside.read_bytes() == b'not the page' and files(b) == before


def test_review_a_repository_with_no_commit(tmp_path):
    repo = tmp_path / 'new'
    bf.start(repo)
    (repo / 'docs' / 'business').mkdir(parents=True)
    r = refresh(repo)
    assert r.code == 2 and 'no commit' in r.out and 'no docs/business/' not in r.out, r.out + r.err
