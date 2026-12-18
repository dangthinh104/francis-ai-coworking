"""Spec 036: the business document, its check, and the pages the skill wrote, kept with the fixture.

The pages under tests/fixtures/036/pages were written by a session following the skill and rendered by
archify 3.3.4; runs/ holds each run's report. Nothing here needs node or archify (SC-015).
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import business_fixture as bf
from archify_fakes import business_env
from business_fixture import FIXTURES, ORIGIN, PAGES, RUNS, commit, git

KIT = Path(__file__).resolve().parent.parent / 'plugins' / 'francis-kit' / 'skills' / 'business-doc'
SCRIPTS = KIT / 'scripts'
CHECK, IN_FORCE, PREFLIGHT = SCRIPTS / 'business_check.py', SCRIPTS / 'in_force.py', SCRIPTS / 'preflight.py'
MEMBERS, INDEX = 'docs/business/members.archify.md', 'docs/business/index.archify.md'
KINDS = ('moved', 'changed', 'lost', 'file gone', 'past eof', 'ambiguous', 'weak anchor', 'not in force',
         'no requirement citation', 'no code found', 'pin mismatch', 'no repo_url', 'HTML missing',
         'HTML out of date', 'over the size', 'requirement added')
NATIVE = ('architecture', 'workflow', 'sequence', 'dataflow', 'lifecycle', 'erd', 'class', 'tree', 'timeline',
          'waterfall')
DIRECTIVE = re.compile(r'^@([\w-]+)(?:[ \t]+(.*))?$')
ARGUMENT = re.compile(r'''([\w-]+)=("(?:[^"\\]|\\.)*"|'[^']*'|\S+)|(\S+)''')
CITED = re.compile(r'\[[^\]]*\]\(source:([A-Za-z][\w-]*)\)')
REQUIREMENT = re.compile(r'^(\d{3}/(?:FR|SC)-\d+[a-z]?)\b')


# The fixture repositories.

@pytest.fixture(scope='session')
def b_template(tmp_path_factory):
    repo = tmp_path_factory.mktemp('b') / 'B'
    bf.build_b(repo)
    return repo


@pytest.fixture
def b(b_template, tmp_path):
    repo = tmp_path / 'B'
    shutil.copytree(b_template, repo)
    return repo


def head(repo):
    return git(repo, 'rev-parse', 'HEAD').strip()


def save(repo, message='change'):
    return commit(repo, message, '2026-12-10T13:00:00+00:00')


# Running the check, and reading what it prints.

class Checked:
    def __init__(self, done):
        self.code, self.out, self.err = done.returncode, done.stdout, done.stderr
        self.lines = done.stdout.splitlines()

    def findings(self):
        """[(page, kind)] of every finding line, in order."""
        found = []
        for line in self.lines:
            page, _, rest = line.partition(': ')
            kind = next((k for k in KINDS if rest.startswith(k + ':') or rest == k), None)
            if kind:
                found.append((page, kind))
        return found

    def unread(self):
        return [line.split(': cannot be read: ')[0] for line in self.lines if ': cannot be read: ' in line]


def check(repo, env=None, script=None):
    done = subprocess.run([sys.executable, *(script or [str(CHECK)]), '--root', '.'], cwd=repo, capture_output=True,
                          text=True, encoding='utf-8', env=env)
    return Checked(done)


def without_node():
    """The environment with only git's directory on the PATH: neither node nor archify can be found."""
    path = os.path.dirname(shutil.which('git'))
    assert shutil.which('node', path=path) is None
    return {**business_env(), 'PATH': path}


# Reading a page's source the way the tests need it: the directives, the citations, the diagrams.

def arguments(text):
    found, bare = {}, []
    for match in ARGUMENT.finditer(text or ''):
        key, value, word = match.groups()
        if word:
            bare.append(word)
        elif value.startswith('"'):
            found[key] = json.loads(value)
        else:
            found[key] = value.strip("'")
    return bare, found


def directives(source):
    """[(name, bare words, arguments, rows)] of a page's source, rows as lists of cells."""
    out = []
    for line in source.read_text(encoding='utf-8').split('\n'):
        match = DIRECTIVE.match(line.strip())
        if match:
            out.append((match.group(1), *arguments(match.group(2)), []))
        elif line.strip().startswith('|') and out and line.strip():
            out[-1][3].append([c.strip() for c in re.split(r'(?<!\\)\|', line.strip())[1:-1]])
        elif not line.strip() and out:
            out.append(('', [], {}, []))
    return [d for d in out if d[0]]


def sources(source):
    return {bare[0]: args for name, bare, args, _ in directives(source) if name == 'source'}


def requirement_ids(source):
    return {REQUIREMENT.match(a.get('title', '')).group(1) for a in sources(source).values()
            if 'path' not in a and REQUIREMENT.match(a.get('title', ''))}


def items(source):
    """[(kind, cells)] of the flow steps and the business rules of a page."""
    found = []
    for name, _, args, rows in directives(source):
        if name == 'steps':
            found += [('step', row) for row in rows]
        elif name == 'list' and args.get('id', '').startswith('rules'):
            found += [('rule', row) for row in rows]
        elif name == 'comparison' and args.get('id', '').startswith('moves'):
            found += [('move', row) for row in rows]
    return found


def native(source):
    return [(name if name != 'diagram' else bare[0], args) for name, bare, args, _ in directives(source)
            if name in NATIVE or name == 'diagram']


def diagram_files(source):
    return [source.parent / args['source'] for name, _, args, _ in directives(source)
            if name == 'diagram' and 'source' in args]


def skill_files(directory):
    """What the skill writes in a docs/business directory: each page's source, its diagram files and its HTML."""
    files = set()
    for page in directory.glob('*.archify.md'):
        files |= {page, page.with_name(page.name[:-len('.archify.md')] + '.html'), *diagram_files(page)}
    return files


def run_record(name):
    """The sections of a recorded run, `== <title>` followed by its text."""
    text = (RUNS / f'{name}.txt').read_text(encoding='utf-8')
    parts = re.split(r'^== (.+)$', text, flags=re.M)
    return {title.strip(): body.strip('\n') for title, body in zip(parts[1::2], parts[2::2])}


# The visible text of a page (SC-005): what a reader sees without pointing at anything.

HIDDEN = {'meta', 'source', 'code', 'image', 'chart', 'diff'}
SHOWN_ARGUMENTS = ('title', 'scope', 'label', 'text', 'caption', 'note', 'value')
LABELS = ('label', 'sublabel', 'tag', 'title', 'subtitle', 'explanation', 'items')
FORBIDDEN = {
    'a repository path': re.compile(r'[A-Za-z_][\w.-]*/[\w./-]*[A-Za-z]|\b[\w-]+\.(?:py|js|ts|php|go|rb|java|json|md'
                                    r'|html|sql|vue|yml|yaml)\b'),
    'a name in backticks': re.compile(r'`[^`\n]+`'),
    'an identifier written as code': re.compile(r'\b[a-z][a-z0-9]*_[a-z0-9_]+\b|\b[a-z]+[A-Z][A-Za-z0-9]*\b|'
                                                r'\b[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*\('),
    'a requirement id': re.compile(r'\b\d{3}/(?:FR|SC)-\d+'),
}


def labels(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == 'sources':
                continue
            if key in LABELS and isinstance(value, str):
                yield value
            elif key in LABELS and isinstance(value, list):
                yield from (v for v in value if isinstance(v, str))
            else:
                yield from labels(value)
    elif isinstance(node, list):
        for value in node:
            yield from labels(value)


def shown_cells(name, cells):
    if name == 'steps':
        return cells[1:3]
    if name in NATIVE and len(cells) > 1:
        return cells[1:2] if (cells[0].startswith(('lane ', 'role ', 'actor ', 'entity ')) or '>' in cells[0]
                              or name != 'sequence') else cells[2:3]
    return cells


def visible_text(source):
    out, current = [], None
    for line in source.read_text(encoding='utf-8').split('\n'):
        text = line.strip()
        match = DIRECTIVE.match(text)
        if match:
            current = match.group(1)
            bare, args = arguments(match.group(2))
            if current in HIDDEN:
                continue
            out += [str(args[k]) for k in SHOWN_ARGUMENTS if k in args]
            if current == 'diagram':
                spec = (json.loads(args['spec']) if 'spec' in args
                        else json.loads((source.parent / args['source']).read_text(encoding='utf-8')))
                out += list(labels(spec))
        elif text.startswith('|'):
            cells = [c.strip() for c in re.split(r'(?<!\\)\|', text)[1:-1]]
            if current not in HIDDEN:
                out += shown_cells(current, cells) if current else cells
        elif text:
            current = None
            out.append(re.sub(r'\{#[^}]*\}', '', text).lstrip('#').strip())
        else:
            current = None
    joined = '\n'.join(out)
    return re.sub(r'\[([^\]]*)\]\((?:source|node|route|block|typical):[^)]*\)', r'\1', joined)


def forbidden(text):
    return sorted(name for name, pattern in FORBIDDEN.items() if pattern.search(text))


# SC-001: only requirements in force.

def test_sc001_the_pages_cite_only_requirements_in_force(b):
    cited = set().union(*(requirement_ids(p) for p in (PAGES / 'B').glob('*.archify.md')))
    assert cited and cited <= {'001/FR-001', '001/FR-002', '002/FR-001'}
    r = check(b)
    assert r.code == 0 and r.findings() == [], r.out + r.err


def test_sc001_a_citation_of_a_requirement_not_in_force_is_a_finding_each(b):
    page = b / MEMBERS
    added = ''.join(f'@source not-{i} title="{rid}: not in force"\n' for i, rid in
                    enumerate(('003/FR-001', '004/FR-001', '005/FR-001', '002/FR-002', '001/FR-003')))
    text = page.read_text(encoding='utf-8')
    at = text.index('@source ')
    page.write_text(text[:at] + added + text[at:], encoding='utf-8')
    save(b)
    r = check(b)
    lines = [l for l in r.lines if ': not in force: ' in l]
    assert len(lines) == 5 and r.code == 1, r.out
    for rid in ('003/FR-001', '004/FR-001', '005/FR-001', '002/FR-002', '001/FR-003'):
        assert sum(rid in l for l in lines) == 1, (rid, lines)


# SC-002: where the skill must stop, it writes nothing and says why (recorded), and the preflight says the same.

@pytest.mark.parametrize('name,words', [
    ('no-archify', ['archify is not installed', 'https://github.com/tt-a1i/archify']),
    ('nothing', ['nothing to document']),
    ('no-origin', ['no `origin` url that can be written']),
    ('credentials', ['no `origin` url that can be written']),
    ('render-fails', ['archify failed to render', 'members']),
])
def test_sc002_the_skill_writes_nothing_and_says_why(name, words):
    run = run_record(name)
    for word in words:
        assert word in run['message'], (name, run['message'])
    assert run['git status --porcelain'] == ''
    if name == 'render-fails':
        assert run['docs/business before'] == run['docs/business after'] != ''


def preflight(repo, env=None):
    return subprocess.run([sys.executable, str(PREFLIGHT), '--root', '.'], cwd=repo, capture_output=True,
                          text=True, encoding='utf-8', env=env or business_env())


def no_archify(tmp_path):
    empty = tmp_path / 'home'
    empty.mkdir(parents=True)
    return {**business_env(), 'CLAUDE_CONFIG_DIR': str(empty / '.claude'), 'HOME': str(empty), 'USERPROFILE': str(empty)}


def test_sc002_preflight_names_each_case(tmp_path):
    repo = tmp_path / 'p'
    bf.build_p(repo)
    gone = preflight(repo, no_archify(tmp_path))
    assert gone.returncode == 1 and 'archify is not installed' in gone.stdout
    assert 'https://github.com/tt-a1i/archify' in gone.stdout
    git(repo, 'remote', 'remove', 'origin')
    env = no_archify(tmp_path / 'other')
    assert 'no `origin` url that can be written' in preflight(repo, env).stdout
    git(repo, 'remote', 'add', 'origin', 'https://user:secret@example.invalid/x.git')
    refused = preflight(repo, env)
    assert refused.returncode == 1 and 'no `origin` url that can be written' in refused.stdout
    assert 'secret' not in refused.stdout + refused.stderr
    git(repo, 'remote', 'set-url', 'origin', 'git@example.invalid:club.git')
    ssh = preflight(repo, env)
    assert ssh.returncode == 1 and 'ssh' in ssh.stdout and 'https' in ssh.stdout, ssh.stdout
    empty = tmp_path / 'empty'
    bf.start(empty)
    (empty / 'README.md').write_text('x\n', encoding='utf-8')
    commit(empty, 'x', '2026-12-10T09:00:00+00:00')
    assert 'nothing to document' in preflight(empty, env).stdout


# SC-003: one index page and one capability page, pinned at HEAD with the url, left to be committed.

def test_sc003_one_index_page_and_one_page_per_capability():
    run = run_record('B')
    pages = PAGES / 'B'
    assert sorted(p.name for p in pages.glob('*.archify.md')) == ['index.archify.md', 'members.archify.md']
    listed = run['git status --porcelain --untracked-files=all docs/business'].splitlines()
    assert sorted(listed) == sorted(f'?? docs/business/{p.name}' for p in skill_files(pages))
    for page in pages.glob('*.archify.md'):
        meta = next(args for name, _, args, _ in directives(page) if name == 'meta')
        assert meta['repo_url'] == ORIGIN and meta['repo_revision'] == run['HEAD'] == bf.COMMITS['P']
        for diagram in diagram_files(page):
            assert json.loads(diagram.read_text(encoding='utf-8'))['meta']['repository']['revision'] == run['HEAD']
    (overview,) = native(pages / 'index.archify.md')
    spec = json.loads(overview[1]['spec'])
    assert spec['lanes'] and 'members.html' in {n.get('href') for n in spec['nodes']}
    kinds = {kind for kind, _ in items(pages / 'members.archify.md')}
    assert kinds == {'step', 'rule'}
    assert requirement_ids(pages / 'members.archify.md') >= {'001/FR-001', '002/FR-001'}


# SC-005: the visible text names no file, code or requirement id.

@pytest.mark.parametrize('name', ['src/members.py', 'MemberService(', 'members_table', '001/FR-001'])
def test_sc005_a_forbidden_name_in_the_visible_text_fails(tmp_path, name):
    for where in ('text', 'label'):
        pages = tmp_path / where
        shutil.copytree(PAGES / 'B', pages)
        page = pages / 'members.archify.md'
        if where == 'text':
            lines = page.read_text(encoding='utf-8').split('\n')
            lines.insert(2, f'The club keeps {name} for each member.')
            page.write_text('\n'.join(lines), encoding='utf-8')
        else:
            (diagram,) = diagram_files(page)
            data = json.loads(diagram.read_text(encoding='utf-8'))
            data['states'][0]['label'] += f' {name}'
            diagram.write_text(json.dumps(data), encoding='utf-8')
        assert forbidden(visible_text(page)), (where, name)


def test_sc005_the_pages_the_skill_wrote_name_nothing_forbidden():
    for page in [*PAGES.glob('*/*.archify.md')]:
        text = visible_text(page)
        assert text.strip() and forbidden(text) == [], (page.name, forbidden(text))


# SC-006: a step whose code is found cites it; one whose code is not is still written, and reported.

def code_ids(source):
    return {sid for sid, a in sources(source).items() if 'path' in a and 'lines' in a}


def test_sc006_every_step_and_rule_of_b_cites_its_code():
    page = PAGES / 'B' / 'members.archify.md'
    code = code_ids(page)
    assert {sources(page)[c]['path'] for c in code} == {'src/members.py'}
    for _, cells in items(page):
        assert set(CITED.findall(' '.join(cells))) & code, cells


def test_sc006_a_requirement_no_code_does_is_written_and_reported(tmp_path):
    page = PAGES / 'R' / 'members.archify.md'
    new = [cells for _, cells in items(page) if 'req-001-fr-004' in CITED.findall(' '.join(cells))]
    assert len(new) == 1 and not set(CITED.findall(' '.join(new[0]))) & code_ids(page)
    repo = tmp_path / 'r'
    bf.build_b(repo, pages=PAGES / 'R', kit=False, after=bf.build_r)
    r = check(repo)
    assert r.code == 1 and r.findings() == [(MEMBERS, 'no code found')], r.out + r.err
    assert new[0][0] in r.out


# SC-007: the diagrams of each page.

def test_sc007_the_diagrams_of_b_and_of_c():
    assert [kind for kind, _ in native(PAGES / 'B' / 'index.archify.md')] == ['workflow']
    members = native(PAGES / 'B' / 'members.archify.md')
    assert sorted(kind for kind, _ in members) == ['lifecycle', 'workflow']
    (lifecycle,) = diagram_files(PAGES / 'B' / 'members.archify.md')
    assert lifecycle.name == 'members.member.lifecycle.json'
    run = run_record('B')
    for page in ('index', 'members'):
        receipt = json.loads(run[f'finalize {page}'])
        assert receipt['ok'] is True and receipt['status'] == 'pass', receipt
    c = PAGES / 'C' / 'members.archify.md'
    assert len(native(c)) == 4 and 'class' not in [kind for kind, _ in native(c)]
    assert sorted(p.name for p in diagram_files(c)) == [
        'members.alpha.lifecycle.json', 'members.beta.lifecycle.json', 'members.gamma.lifecycle.json']


# SC-008 and SC-009: each change, made and committed alone, and what the check prints.

def edit(path, change):
    path.write_text(change(path.read_text(encoding='utf-8')), encoding='utf-8')


def join_lines(repo):
    start, end = sources(repo / MEMBERS)['join']['lines'].split(':')
    return int(start), int(end)


def insert_above(repo):
    start, _ = join_lines(repo)
    edit(repo / 'src' / 'members.py', lambda t: '\n'.join(t.split('\n')[:start - 1] + ['# joining'] +
                                                         t.split('\n')[start - 1:]))


def change_first_line(repo):
    start, _ = join_lines(repo)
    lines = (repo / 'src' / 'members.py').read_text(encoding='utf-8').split('\n')
    lines[start - 1] = lines[start - 1].replace('join', 'enrol')
    # CRLF on every system, as Windows wrote it when 039 recorded the close of this change
    (repo / 'src' / 'members.py').write_bytes('\r\n'.join(lines).encode('utf-8'))


def repeat_block(repo):
    start, end = join_lines(repo)
    lines = (repo / 'src' / 'members.py').read_text(encoding='utf-8').split('\n')
    block = lines[start - 1:end]
    (repo / 'src' / 'members.py').write_text('\n'.join(['# a', '# b', '# c'] + lines + ['x = 1'] * 7 + block) + '\n',
                                             encoding='utf-8')


def living(repo):
    return repo / 'specs' / '_living' / 'members' / 'spec.md'


def lifecycle(repo):
    (path,) = diagram_files(repo / MEMBERS)
    return path


def set_revision(repo):
    data = json.loads(lifecycle(repo).read_text(encoding='utf-8'))
    data['meta']['repository']['revision'] = head(repo)
    lifecycle(repo).write_text(json.dumps(data, indent=2), encoding='utf-8')


def change_label(repo):
    data = json.loads(lifecycle(repo).read_text(encoding='utf-8'))
    data['states'][0]['label'] += ' now'
    lifecycle(repo).write_text(json.dumps(data, indent=2), encoding='utf-8')


def drop_step_requirement(text):
    lines = text.split('\n')
    at = next(i for i, l in enumerate(lines) if l.startswith('|') and '[](source:req-001-fr-001)' in l)
    lines[at] = lines[at].replace('[](source:req-001-fr-001)', '', 1)
    return '\n'.join(lines)


def drop_join(text):
    return re.sub(r'^@source join .*\n', '', text, flags=re.M).replace('[](source:join)', '')


def change_sentence(text):
    lines = text.split('\n')
    at = next(i for i, l in enumerate(lines) if i and l.strip() and not l.startswith(('#', '@', '|')))
    lines[at] += ' Always.'
    return '\n'.join(lines)


def count(repo, kind):
    page = repo / MEMBERS
    return {'flows': sum(1 for d in directives(page) if d[0] == 'steps'),
            'rules': sum(1 for k, _ in items(page) if k == 'rule'),
            'lifecycles': sum(1 for k, _ in native(page) if k == 'lifecycle'),
            'native': len(native(page))}[kind]


def add_flows(repo):
    more = ''.join(f'\n@steps id=flow-more-{i}\n| more-{i} | Step {i} | The club does it.[](source:req-001-fr-001)'
                   f'[](source:join) |\n' for i in range(9 - count(repo, 'flows')))
    edit(repo / MEMBERS, lambda t: t + more)


def add_rules(repo):
    rows = ''.join(f'| Rule {i} holds.[](source:req-002-fr-001)[](source:join) |\n'
                   for i in range(31 - count(repo, 'rules')))
    edit(repo / MEMBERS, lambda t: t + '\n@list id=rules-more\n' + rows)


def add_lifecycles(repo):
    lines = ''
    for i in range(4 - count(repo, 'lifecycles')):
        shutil.copy(lifecycle(repo), repo / 'docs' / 'business' / f'members.more{i}.lifecycle.json')
        lines += f'\n@diagram lifecycle id=more-{i} source=members.more{i}.lifecycle.json title="More {i}"\n'
    edit(repo / MEMBERS, lambda t: t + lines)


def add_diagrams(repo):
    more = ''.join(f'\n@workflow id=more-flow-{i} title="More {i}"\n| a{i} | Start |\n| b{i} | End |\n| a{i} > b{i} | |\n'
                   for i in range(5 - count(repo, 'native')))
    edit(repo / MEMBERS, lambda t: t + more)


def remove_living(repo):
    edit(living(repo), lambda t: re.sub(r'^- \*\*001/FR-001\*\*:.*\n', '', t, flags=re.M))


def rewrite_living(repo):
    edit(living(repo), lambda t: re.sub(r'^(- \*\*001/FR-001\*\*:).*$', r'\1 Removed by specs/009-q (was specs/001-a)',
                                        t, flags=re.M))


def remove_by_feature(repo):
    spec = repo / 'specs' / '009-q' / 'spec.md'
    spec.parent.mkdir(parents=True)
    spec.write_text('# Feature Specification: no names\n\n**Status**: Released\n**Ticket**: none\n'
                    '**Capability**: members\n\n## Removed\n\n- 002/FR-001\n', encoding='utf-8')


OUT_OF_DATE = 'HTML out of date'
CHANGES = {
    'moved': (insert_above, ['moved']),
    'lost': (change_first_line, ['lost']),
    'file gone': (lambda r: (r / 'src' / 'members.py').unlink(), ['file gone']),
    'ambiguous': (repeat_block, ['ambiguous']),
    'removed from the living spec': (remove_living, ['not in force']),
    'rewritten as Removed by': (rewrite_living, ['not in force']),
    'removed by a Released feature': (remove_by_feature, ['not in force']),
    'step without its requirement': (lambda r: edit(r / MEMBERS, drop_step_requirement),
                                     ['no requirement citation', OUT_OF_DATE]),
    'join deleted': (lambda r: edit(r / MEMBERS, drop_join), ['no code found', OUT_OF_DATE]),
    'lifecycle at Q': (set_revision, ['pin mismatch', OUT_OF_DATE]),
    'no repo_url': (lambda r: edit(r / MEMBERS, lambda t: re.sub(r' repo_url=\S+', '', t)), ['no repo_url', OUT_OF_DATE]),
    'a sentence changed': (lambda r: edit(r / MEMBERS, change_sentence), [OUT_OF_DATE]),
    'a label changed': (change_label, [OUT_OF_DATE]),
    'HTML deleted': (lambda r: (r / 'docs' / 'business' / 'members.html').unlink(), ['HTML missing']),
    '9 flows': (add_flows, ['over the size', OUT_OF_DATE]),
    '31 rules': (add_rules, ['over the size', OUT_OF_DATE]),
    '4 lifecycle diagrams': (add_lifecycles, ['over the size', OUT_OF_DATE]),
    '5 native diagrams': (add_diagrams, ['over the size', OUT_OF_DATE]),
}


@pytest.mark.parametrize('name', CHANGES)
def test_sc008_each_change_prints_its_finding_and_no_other(b, name):
    change, kinds = CHANGES[name]
    change(b)
    save(b)
    r = check(b)
    assert r.code == 1, r.out + r.err
    found = r.findings()
    assert {page for page, _ in found} == {MEMBERS} and sorted(set(k for _, k in found)) == sorted(kinds), r.out


def test_sc008_at_8_flows_30_rules_and_3_lifecycles_rendered_again_is_not_over(b):
    business = b / 'docs' / 'business'
    for path in skill_files(business):
        if path.name.startswith('members.'):
            path.unlink()
    for path in (PAGES / 'limit').iterdir():
        shutil.copy(path, business / path.name)
    save(b)
    page = b / MEMBERS
    assert (count(b, 'flows'), count(b, 'rules'), count(b, 'lifecycles'), count(b, 'native')) == (8, 30, 3, 4)
    r = check(b)
    assert r.code == 0 and r.findings() == [], r.out + r.err
    assert page.is_file()


def test_sc009_the_exit_status_of_the_check(b, tmp_path):
    assert check(b).code == 0
    clone = tmp_path / 'clone'
    subprocess.run(['git', 'clone', '-q', '--depth', '1', b.resolve().as_uri(), str(clone)], check=True,
                   capture_output=True)
    shallow = check(clone)
    assert shallow.code == 2 and shallow.unread(), shallow.out
    crash = ['-c', 'import hashlib, runpy, sys\n'
                   'def boom(*a, **k):\n    raise RuntimeError("not foreseen")\n'
                   'hashlib.sha256 = boom\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name="__main__")\n',
             str(CHECK)]
    crashed = check(b, script=crash)
    assert crashed.code == 2 and 'RuntimeError: not foreseen' in crashed.out + crashed.err
    assert 'Traceback' not in crashed.err


def unparseable(text):
    return text.replace('\n@meta ', '\n@callout title="unclosed\n@meta ', 1)


@pytest.mark.parametrize('name,change', [
    ('no docs/business', lambda r: shutil.rmtree(r / 'docs' / 'business')),
    ('unparseable', lambda r: edit(r / MEMBERS, unparseable)),
    ('no repo_revision', lambda r: edit(r / MEMBERS, lambda t: re.sub(r' repo_revision=\S+', '', t))),
])
def test_sc009_nothing_could_be_read_exits_2(b, name, change):
    change(b)
    save(b)
    r = check(b)
    assert r.code == 2 and r.findings() == [], r.out + r.err
    if name != 'no docs/business':
        assert r.unread() == [MEMBERS], r.out


def test_sc009_one_page_not_read_hides_no_finding_of_another(b):
    edit(b / INDEX, unparseable)
    change_first_line(b)
    save(b)
    r = check(b)
    assert r.code == 2 and r.unread() == [INDEX] and r.findings() == [(MEMBERS, 'lost')], r.out


# SC-010: the reading of living-spec declarations.

def load_in_force():
    import importlib.util
    spec = importlib.util.spec_from_file_location('in_force', IN_FORCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sc010_a_living_spec_declares_what_is_not_marked_removed():
    text = (FIXTURES / 'P' / 'specs' / '_living' / 'members' / 'spec.md').read_text(encoding='utf-8')
    assert load_in_force().living_ids(text) == {'001/FR-001', '001/FR-002'}


@pytest.mark.private
def test_sc010_the_living_specs_of_this_repository_at_f67f53b():
    repo = Path(__file__).resolve().parent.parent
    names = git(repo, 'ls-tree', '--name-only', 'f67f53b', 'specs/_living/').split()
    module, total = load_in_force(), 0
    for directory in names:
        listed = git(repo, 'ls-tree', '--name-only', 'f67f53b', f'{directory}/')
        if f'{directory}/spec.md' not in listed.split():
            continue
        text = git(repo, 'show', f'f67f53b:{directory}/spec.md')
        written = set(re.findall(r'^[ \t]*[-*] \*\*(\d{3}/(?:FR|SC)-\d+[a-z]?)\*\*', text, re.M))
        assert module.living_ids(text) == written, directory
        total += len(written)
    assert total > 100


# SC-014: a second run replaces only the files the skill writes, and reports what changed.

def test_sc014_a_second_run_keeps_other_files_and_names_the_added_step():
    pages = PAGES / 'R'
    assert (pages / 'notes.txt').read_bytes() == (FIXTURES / 'R' / 'docs' / 'business' / 'notes.txt').read_bytes()
    assert {p for p in pages.iterdir()} - skill_files(pages) == {pages / 'notes.txt'}
    (new,) = [cells for _, cells in items(pages / 'members.archify.md')
              if 'req-001-fr-004' in CITED.findall(' '.join(cells))]
    report = run_record('R')['report']
    added = [l for l in report.splitlines() if l.lstrip('- ').startswith('added') and new[0] in l]
    assert added, report


# SC-015: the check needs neither node nor archify.

def test_sc015_the_same_output_without_node_or_archify(b, tmp_path):
    def both(repo):
        full, bare = check(repo), check(repo, env=without_node())
        assert (full.code, full.out) == (bare.code, bare.out)
    both(b)
    more = [lambda r: edit(r / MEMBERS, unparseable), lambda r: shutil.rmtree(r / 'docs' / 'business'),
            lambda r: edit(r / MEMBERS, lambda t: re.sub(r' repo_revision=\S+', '', t)),
            lambda r: (edit(r / INDEX, unparseable), change_first_line(r))]
    for i, change in enumerate([c for c, _ in CHANGES.values()] + more):
        repo = tmp_path / f'r{i}'
        shutil.copytree(b, repo)
        change(repo)
        save(repo)
        both(repo)
    clone = tmp_path / 'clone'
    subprocess.run(['git', 'clone', '-q', '--depth', '1', b.resolve().as_uri(), str(clone)], check=True,
                   capture_output=True)
    both(clone)


# The review of the build: rows and arguments read as archify reads them, and what cannot be read.

RULE = '| A name holds at least two letters; the club refuses a name of one letter.[](source:req-002-fr-001)[](source:join) |'


def test_review_a_rule_row_with_no_closing_bar_is_read_and_hides_no_other_finding(b):
    edit(b / MEMBERS, lambda t: t.replace(RULE, RULE[:-2].replace('[](source:join)', '')))
    change_first_line(b)
    save(b)
    r = check(b)
    assert r.code == 1 and r.unread() == [], r.out + r.err
    assert {(MEMBERS, 'no code found'), (MEMBERS, 'lost')} <= set(r.findings()), r.out


def test_review_rows_run_until_a_blank_line_as_archify_reads_them(b):
    edit(b / MEMBERS, lambda t: t.replace(RULE, RULE + '\nA name holds at least two letters.\n| Members pay nothing. |'))
    save(b)
    r = check(b)
    assert r.code == 1, r.out + r.err
    assert sum(1 for line in r.lines if ': no requirement citation: rule ' in line) == 2, r.out
    assert sum(1 for line in r.lines if ': no code found: rule ' in line) == 2, r.out


@pytest.mark.parametrize('lines', ['abc', '0:3', '14:11'])
def test_review_a_line_range_that_is_not_one_makes_the_page_unreadable(b, lines):
    change_first_line(b)
    edit(b / MEMBERS, lambda t: t.replace('lines=11:14', f'lines={lines}'))
    save(b)
    r = check(b)
    assert r.code == 2 and r.unread() == [MEMBERS] and 'could not finish' not in r.err, r.out + r.err


def test_review_a_checkout_with_crlf_line_endings_is_the_same_text(b):
    for path in [*(b / 'docs' / 'business').iterdir(), *(b / 'src').iterdir(), *(b / 'specs').rglob('*.md')]:
        if path.is_file() and path.suffix != '.html':
            path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
    r = check(b)
    assert r.code == 0 and r.findings() == [], r.out + r.err


def test_review_an_id_with_a_letter_before_its_number_is_a_requirement(b):
    edit(living(b), lambda t: t + '- **001/FR-A1**: A member MUST be able to leave the club. (specs/001-a)\n')
    assert '001/FR-A1' in load_in_force().living_ids(living(b).read_text(encoding='utf-8'))
    edit(b / MEMBERS, lambda t: t.replace('@source join ', '@source req-009-fr-a1 title="009/FR-A1: gone"\n@source join ')
         .replace(RULE, RULE.replace('[](source:join)', '[](source:join)[](source:req-009-fr-a1)')))
    save(b)
    r = check(b)
    assert r.code == 1 and (MEMBERS, 'not in force') in r.findings() and '009/FR-A1' in r.out, r.out + r.err


@pytest.mark.parametrize('source', ['../business/members.member.lifecycle.json', '/tmp/members.member.lifecycle.json'])
def test_review_a_diagram_file_outside_the_page_directory_cannot_be_read(b, source):
    edit(b / MEMBERS, lambda t: t.replace('source=members.member.lifecycle.json', f'source={source}'))
    save(b)
    r = check(b)
    assert r.code == 2 and r.unread() == [MEMBERS], r.out + r.err


def test_review_a_quoted_value_is_unescaped_as_archify_does(b):
    edit(b / MEMBERS, lambda t: t.replace('title="Joining the club"', r'title="Joining the club\path, \"quoted\""'))
    save(b)
    r = check(b)
    assert r.code == 1 and r.unread() == [] and set(k for _, k in r.findings()) == {OUT_OF_DATE}, r.out + r.err


def test_review_a_check_that_fails_on_import_exits_2_without_a_traceback(b, tmp_path):
    shutil.copytree(KIT.parent, tmp_path / 'skills', ignore=shutil.ignore_patterns('__pycache__'))
    copied = tmp_path / 'skills' / 'business-doc' / 'scripts'
    edit(copied / 'in_force.py', lambda t: t.replace('\nimport argparse', '\nraise RuntimeError("not foreseen")\nimport argparse', 1))
    r = check(b, script=[str(copied / 'business_check.py')])
    assert r.code == 2 and 'RuntimeError: not foreseen' in r.err and 'Traceback' not in r.err, r.out + r.err
