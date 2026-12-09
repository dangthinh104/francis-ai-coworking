"""035: an id with a one-letter lower-case suffix is a requirement of its own, ordered after its parent."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_commit_guard import asks, guard
from test_kit_gate import make_p
from test_spec_history import doctor, named
from test_what_declares import OLD_DEFINITION, lost

REPO = Path(__file__).resolve().parent.parent
KIT = REPO / 'plugins' / 'francis-kit' / 'skills'
REFS = KIT / 'comment-discipline' / 'scripts' / 'spec_refs.py'
INDEX = KIT / 'kit-init' / 'scripts' / 'spec_index.py'
LINT = KIT / 'write-spec' / 'scripts' / 'spec_lint.py'
sys.path.insert(0, str(KIT / 'kit-init' / 'scripts'))
import kit_doctor  # noqa: E402
import kit_spec  # noqa: E402

sys.path.insert(0, str(REPO / 'plugins' / 'francis-kit' / 'hooks'))
import commit_guard  # noqa: E402

SPEC = 'specs/008-x/spec.md'
HEADINGS = ''.join(f'### FR-{n} — {w}\n\nThe bar MUST {w}.\n\n' for n, w in zip(range(149, 153), 'abcd'))
SUFFIXED = '### FR-152b — e\n\nThe bar MUST e.\n\n'
TAIL = '## Success criteria\n\n- **SC-001**: x\n\n## Decisions\n\n- none\n'
HEAD = '# Feature Specification: x\n\n**Status**: Approved\n**Ticket**: none\n**Capability**: x\n\n## Requirements\n\n'
SPEC_008 = HEAD + HEADINGS + SUFFIXED + TAIL
SPEC_009 = ('# Feature Specification: y\n\n**Status**: Draft\n**Ticket**: none\n**Capability**: y\n\n## Requirements\n\n'
            '{items}\n## Success criteria\n\n- **SC-001**: y\n')
SC_002 = '\n'.join([
    '- **FR-152b**: x', '### FR-A01b — x', '| **FR-001.1b** | x |', '- **SC-002a**: x', '- **FR-152b2**: x',
    '- **FR-152b.1**: x', '- **FR-152b-2**: x', '- **FR-063-003**: x', '- **FR-152B**: x', '- **FR-152bb**: x',
    '- **FR-3xx** x', '- **FR-152_x**: x',
]) + '\n'
# NAMED_ID of kit_doctor.py at 4c43b0d, copied so the comparison does not move with the code.
OLD_NAMED_ID = re.compile(r'(?<![\w/-])(?:(\d{3})/)?((?:FR|SC)-[A-Z]?\d+(?:\.\d+)*)(?![\w.-]*\d)')


def run(script, *args, cwd):
    return subprocess.run([sys.executable, str(script), *map(str, args)],
                          capture_output=True, text=True, encoding='utf-8', cwd=cwd)


def git(repo, *args):
    done = subprocess.run(['git', *args], cwd=repo, capture_output=True, text=True, encoding='utf-8')
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def write(repo, name, text):
    p = repo / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode('utf-8'))      # bytes: Windows text mode would turn \n into \r\n


def commit(repo, files):
    for name, text in files.items():
        write(repo, name, text)
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', 'change')
    return git(repo, 'rev-parse', '--short=7', 'HEAD').strip()


@pytest.fixture
def repository(tmp_path):
    """The repository of 035's success criteria: 008-x declares FR-149 to FR-152 and FR-152b by headings."""
    repo = tmp_path / 'r'
    repo.mkdir()
    git(repo, 'init', '-q', '-b', 'main')
    for key, value in (('user.email', 'p@example.invalid'), ('user.name', 'p'), ('core.autocrlf', 'false'),
                       ('commit.gpgsign', 'false')):
        git(repo, 'config', key, value)
    commit(repo, {SPEC: SPEC_008})
    return repo


def test_sc_001_the_index_counts_a_suffixed_id(repository):
    """035/SC-001, 035/FR-001"""
    assert run(INDEX, '--root', '.', cwd=repository).returncode == 0
    index = (repository / 'specs' / 'INDEX.md').read_text(encoding='utf-8')
    row = [line for line in index.splitlines() if '[008-x]' in line]
    assert len(row) == 1 and row[0].split('|')[-2].strip() == '5', index


def test_sc_002_a_suffix_is_one_lower_case_letter_and_a_refused_end_is_no_id():
    """035/SC-002, 035/FR-001, 035/FR-005"""
    assert kit_spec.requirements(SC_002) == {'FR-152b', 'FR-A01b', 'FR-001.1b', 'SC-002a'}
    assert set(OLD_DEFINITION.findall(SC_002)) == {'FR-001.1', 'FR-152', 'FR-3', 'FR-A01', 'SC-002'}


def test_sc_003_spec_refs_judges_a_suffixed_citation(repository):
    """035/SC-003, 035/FR-002"""
    lines = '# 008/FR-152b\n# 008/FR-152\n# FR-152b\n# FR-149..FR-151\n'
    commit(repository, {'src/x.py': lines})
    first = run(REFS, '--repo', '.', '--root', '.', '--report', cwd=repository).stdout.splitlines()[0]
    assert '5 citation(s) against 6 requirement(s)' in first and ' ok=2 ' in first and ' unique=3 ' in first, first
    commit(repository, {'src/x.py': lines + '# 008/FR-152c\n'})
    first = run(REFS, '--repo', '.', '--root', '.', '--report', cwd=repository).stdout.splitlines()[0]
    assert ' dead=1 ' in first, first


def test_sc_004_a_fix_line_may_cite_a_suffixed_id(repository):
    """035/SC-004, 035/FR-003"""
    write(repository, 'specs/008-x/tasks.md', '# Tasks\n\n## Fixes\n\n- [x] none: the bar was short, 008/FR-152b\n')
    r = run(LINT, '--root', '.', '008', cwd=repository)
    assert r.returncode == 0 and 'ERROR' not in r.stdout, r.stdout
    write(repository, 'specs/008-x/tasks.md', '# Tasks\n\n## Fixes\n\n- [x] none: the bar was short, 008/FR-152c\n')
    r = run(LINT, '--root', '.', '008', cwd=repository)
    assert r.returncode == 1, r.stdout
    assert any(l.startswith('ERROR 008-x: fix cites 008/FR-152c, which no feature declares: ')
               for l in r.stdout.splitlines()), r.stdout


def test_sc_005_a_suffixed_id_declared_twice(repository):
    """035/SC-005, 035/FR-004"""
    spec = repository / SPEC
    spec.write_bytes((HEAD + HEADINGS + SUFFIXED + '### FR-152b — again\n\nThe bar MUST e.\n\n' + TAIL).encode('utf-8'))
    r = run(LINT, '--root', '.', '008', cwd=repository)
    assert r.returncode == 1 and 'ERROR 008-x: declared twice: FR-152b' in r.stdout.splitlines(), r.stdout
    spec.write_bytes((HEAD + HEADINGS + SUFFIXED + '- **FR-152b**: The bar MUST e.\n\n' + TAIL).encode('utf-8'))
    r = run(LINT, '--root', '.', '008', cwd=repository)
    assert 'declared twice' not in r.stdout, r.stdout
    items = '- **FR-152**: The bar MUST d.\n- **FR-152b**: The bar MUST e.\n- **FR-152b**: The bar MUST e.\n'
    write(repository, 'specs/009-y/spec.md', SPEC_009.format(items=items))
    r = run(LINT, '--root', '.', '009', cwd=repository)
    assert 'ERROR 009-y: declared twice: FR-152b' in r.stdout.splitlines(), r.stdout


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    """A project that passes the gate, on `main`."""
    repo = make_p(tmp_path_factory.mktemp('project') / 'p')
    git(repo, 'branch', '-M', 'main')
    return repo


def test_sc_006_s20_names_a_changed_suffixed_id_and_only_its_own_line_clears_it(project, tmp_path):
    """035/SC-006, 035/FR-007"""
    repo = tmp_path / 'p'
    shutil.copytree(project, repo)
    commit(repo, {SPEC: SPEC_008})
    git(tmp_path, 'clone', '-q', '--bare', str(repo), str(tmp_path / 'origin.git'))
    git(repo, 'remote', 'add', 'origin', str(tmp_path / 'origin.git'))
    git(repo, 'fetch', '-q', 'origin')
    git(repo, 'checkout', '-q', '-b', 'work')
    wider = SPEC_008.replace('### FR-152b — e\n', '### FR-152b — e, wider\n')
    c = commit(repo, {SPEC: wider})
    gap = f'GAP  S20 approved requirement changed with no dated line under Decisions: 008/FR-152b ({c})'
    assert named(doctor(repo)) == [gap]
    parent = wider + '- 008/FR-152 changed, approved 2026-12-09\n'
    commit(repo, {SPEC: parent})
    assert named(doctor(repo)) == [gap]
    commit(repo, {SPEC: parent + '- 008/FR-152b changed, approved 2026-12-09\n'})
    assert named(doctor(repo)) == []


def test_sc_007_the_commit_guard_names_a_suffixed_id_after_its_parent(repository):
    """035/SC-007, 035/FR-008"""
    with_153 = HEAD + HEADINGS + SUFFIXED + '### FR-153 — f\n\nThe bar MUST f.\n\n' + TAIL
    commit(repository, {SPEC: with_153})
    changed = (with_153.replace('### FR-153 — f', '### FR-153 — f2').replace('### FR-152b — e', '### FR-152b — e2')
               .replace('### FR-152 — d', '### FR-152 — d2')
               .replace('### FR-152b', '### FR-152a — g\n\nThe bar MUST g.\n\n### FR-152b', 1)
               .replace('- **SC-001**: x', '- **SC-001**: y'))
    write(repository, SPEC, changed)
    git(repository, 'add', '-A')
    asks(guard(repository, 'git commit -m x'),
         (repository, '008-x/FR-152 changes, 008-x/FR-152a changes, 008-x/FR-152b changes, 008-x/FR-153 changes, '
                      '008-x/SC-001 changes'))


def test_sc_008_no_word_on_a_parent_nobody_declared(tmp_path):
    """035/SC-008, 035/FR-006, 035/FR-003"""
    items = '- **FR-175a**: x MUST a.\n- **FR-175b**: x MUST b.\n'
    write(tmp_path, 'specs/015-z/spec.md', SPEC_009.format(items=items))
    r = run(LINT, '--root', '.', '015', cwd=tmp_path)
    assert not re.search(r'FR-175(?![a-z])', r.stdout + r.stderr), r.stdout
    write(tmp_path, 'specs/015-z/tasks.md', '# Tasks\n\n## Fixes\n\n- [x] none: x, 015/FR-175\n')
    r = run(LINT, '--root', '.', '015', cwd=tmp_path)
    assert any(l.startswith('ERROR 015-z: fix cites 015/FR-175, which no feature declares: ')
               for l in r.stdout.splitlines()), r.stdout


def test_sc_009_fix_keeps_the_suffix(repository):
    """035/SC-009, 035/FR-012"""
    commit(repository, {'src/y.py': '# spec 008 FR-152b\n'})
    r = run(REFS, '--repo', '.', '--root', '.', '--fix', cwd=repository)
    assert r.returncode == 0, r.stdout
    assert (repository / 'src' / 'y.py').read_bytes() == b'# 008/FR-152b\n', r.stdout


def grep(pattern, path):
    return subprocess.run(['git', 'grep', '-n', pattern, '--', path], cwd=REPO, capture_output=True, text=True,
                          encoding='utf-8').stdout.splitlines()


@pytest.mark.private
def test_sc_010_the_readme_and_the_standard_say_what_an_id_is():
    """035/SC-010, 035/FR-009, 035/FR-010"""
    assert grep('letter suffix are not judged', 'README.md') == []
    found = grep('one lower-case letter', 'README.md')
    assert len(found) == 1 and all(t in found[0] for t in ('FR-152B', 'FR-152bb', 'FR-3xx')), found
    readme = (REPO / 'README.md').read_text(encoding='utf-8')
    limits = readme[readme.index('## Known limits'):]
    assert found[0].split(':', 2)[2] in limits.split('\n## ', 1)[0]
    assert grep('NNN/FR-152b', 'plugins/francis-kit/STANDARD.md')
    assert grep('FR-152a. < .FR-152b', 'plugins/francis-kit/STANDARD.md')


@pytest.mark.private
def test_sc_010_the_changelog_names_what_goes_red():
    """035/SC-010, 035/FR-011"""
    diff = subprocess.run(['git', 'diff', '4c43b0d', '--', 'CHANGELOG.md'], cwd=REPO, capture_output=True,
                          text=True, encoding='utf-8').stdout
    changelog = (REPO / 'CHANGELOG.md').read_text(encoding='utf-8')
    unreleased = changelog[changelog.index('## Unreleased'):changelog.index('\n## 0.21.0')]   # moves under its release
    added = [l[1:] for l in diff.splitlines() if l.startswith('+') and '008-x/FR-152b changes' in l]
    assert len(added) == 1 and added[0] in unreleased, diff
    for word in ('spec_index.py', 'declared twice', 'fix cites', 'dead', 'S20', '008-x/FR-152b changes',
                 'commit the index', 'remove one declaration', 'cite the suffixed id that holds the requirement',
                 'cite the id the feature declares', 'add the dated line'):
        assert word in added[0], word


def test_sc_011_a_range_starts_with_an_id():
    """035/SC-011, 035/FR-001, 035/FR-007"""
    assert kit_spec.requirements('# x\n\n## Requirements\n\n- FR-001..FR-003 x\n') == {'FR-001'}
    line = '- FR-001..FR-003 changed, approved 2026-12-09'
    assert [rid for _, rid in kit_doctor.NAMED_ID.findall(line)] == ['FR-001', 'FR-003']
    assert kit_doctor.names(line, '008', 'FR-001') and kit_doctor.names(line, '008', 'FR-003')
    assert [rid for _, rid in OLD_NAMED_ID.findall(line)] == ['FR-003']


def test_sc_011_a_line_names_a_suffixed_id_only_with_its_suffix():
    """035/FR-007"""
    assert kit_doctor.names('- 008/FR-152b changed, approved 2026-12-09', '008', 'FR-152b')
    assert not kit_doctor.names('- 008/FR-152b changed, approved 2026-12-09', '008', 'FR-152')
    assert not kit_doctor.names('- 008/FR-152 changed, approved 2026-12-09', '008', 'FR-152b')


def test_sc_012_a_bare_suffixed_citation_is_judged(repository):
    """035/SC-012, 035/FR-002, 035/FR-005"""
    write(repository, 'specs/009-y/spec.md', SPEC_009.format(items='- **FR-152b**: The bar MUST e.\n'))
    commit(repository, {'src/z.py': '# FR-152b\n# FR-152z\n'})
    out = run(REFS, '--repo', '.', '--root', '.', '--report', cwd=repository).stdout.splitlines()
    assert '  contested src/z.py:1  FR-152b' in out and '  undefined src/z.py:2  FR-152z' in out, out


def test_sc_013_the_check_of_024_fr_003_spares_a_suffix_and_a_refused_end():
    """035/SC-013, 024/FR-003"""
    old = {'FR-152', 'FR-A01', 'FR-001.1', 'SC-002', 'FR-3'}
    assert old <= set(OLD_DEFINITION.findall(SC_002)) and not old & kit_spec.requirements(SC_002)
    assert lost(SC_002) == set()
    assert lost('- **FR-152**: x\n', readers=lambda text: set()) == {'FR-152'}


def test_id_order_puts_a_suffix_after_its_parent():
    """035/FR-008, without the order of a set: FR-152 < FR-152a < FR-152b < FR-152.1 < FR-153."""
    order = ['FR-152', 'FR-152a', 'FR-152b', 'FR-152.1', 'FR-152.1a', 'FR-153', 'FR-A01', 'FR-A01b', 'SC-001']
    assert sorted(reversed(order), key=commit_guard.id_order) == order


def test_a_dot_and_a_digit_after_a_suffix_is_no_id():
    """035/FR-005: `FR-152b.1` and `FR-152b-2` declare nothing on their own."""
    for line in ('- **FR-152b.1**: x\n', '- **FR-152b-2**: x\n'):
        assert kit_spec.requirements(line) == set(), line
