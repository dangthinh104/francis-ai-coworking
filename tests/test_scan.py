"""Spec 062 (a scan a project can correct): four small repositories with invented content."""
import json
import os
import re
import subprocess
import sys

import pytest
import yaml

from test_a_fix_quotes import CHANGELOG, KIT, STANDARD, a_sentence_with, between, read
from test_spec_refs import REFS, git, run, spec

SCRIPTS = KIT / 'skills' / 'kit-init' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import kit_scan  # noqa: E402

NEW = ('.mjs .cjs .mts .cts .kts .xml .svelte .swift .dart .scala .ps1 .gradle .tf .c .h .cpp .css .scss').split()
ANDROID = {'app/src/androidTest/kotlin/PayTest.kt': '// 001/FR-001\n', 'app/build.gradle.kts': '// 001/FR-002\n',
           'app/src/main/res/values/strings.xml': '<!-- 001/FR-002 -->\n'}
SHARP = {'Shop.Tests/OrderTests.cs': '// 001/FR-001\n', 'Shop/Order.cs': '// 001/FR-002\n'}
GO = {'pay/pay.go': '// 001/FR-002\n', 'pay/pay_test.go': '// 001/FR-001\n'}
PAGE = 'packages/docs/src/app.ts'


def entry(root='.', **more):
    return {'name': root.replace('.', 'shop'), 'root': root, 'interface': False, 'test': ['make test'], 'tracker': {'type': 'none'},
            'release': {'pr_target': 'main', 'deploy_branches': []}, **more}


def make(repo, files, *projects):
    """A repository whose projects each declare 001/FR-001 and 001/FR-002; no manifest without `projects`."""
    repo.mkdir(exist_ok=True)
    git(repo, 'init', '-q')
    for root in [p['root'] for p in projects] or ['.']:
        spec(repo / root, '001-pay', '# Pay\n\n**Status**: Built\n**Ticket**: none\n\n- **FR-001**: pay\n- **FR-002**: refund\n')
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_bytes(text if isinstance(text, bytes) else text.encode('utf-8'))
    if projects:
        manifest(repo, *projects)
    git(repo, 'add', '-A')
    return repo


def manifest(repo, *projects):
    (repo / '.claude').mkdir(exist_ok=True)
    (repo / '.claude' / 'kit.yml').write_text(yaml.safe_dump({'version': 2, 'projects': list(projects)}), encoding='utf-8')


def refs(repo, *args, root='.'):
    r = run(REFS, '--repo', repo, '--root', root, *(args or ['--report']))
    return r.returncode, r.stdout + r.stderr


def doctor(repo):
    r = subprocess.run([sys.executable, str(SCRIPTS / 'kit_doctor.py'), '--repo', str(repo), '--all'], capture_output=True, text=True, encoding='utf-8')
    return r.stdout


def test_sc001_each_new_ending_is_read(tmp_path):
    """062/FR-001"""
    repo = make(tmp_path / 'r', {f'src/a{ending}': '001/FR-001\n' for ending in NEW})
    out = refs(repo)[1]
    assert out.startswith(f'{len(NEW)} citation(s)') and f' ok={len(NEW)} ' in out and 'not read' not in out


def test_sc001_a_go_project_reads_as_before(tmp_path):
    """062/FR-001"""
    code, out = refs(make(tmp_path / 'r', GO, entry()), '--check')
    assert code == 0 and out.startswith('2 citation(s)') and ' ok=2 ' in out and 'NOTE' not in out
    assert 'WARN 1 requirement(s) cited by no test file' in out


@pytest.mark.parametrize('files,folder', [(ANDROID, 'app/src/androidTest/**'), (SHARP, 'Shop.Tests/**')])
def test_sc002_a_folder_of_tests_the_script_does_not_know(tmp_path, files, folder):
    """062/FR-002, 062/FR-005"""
    repo = make(tmp_path / 'r', files, entry())
    out = refs(repo)[1]
    assert 'untested  001/FR-001' in out and 'only because of' not in out
    manifest(repo, entry(scan={'tests_also': [folder]}))
    for mode in ('--report', '--check'):
        out = refs(repo, mode)[1]
        assert 'NOTE 1 requirement(s) count as cited by a test only because of `tests_also`' in out
        assert 'WARN 1 requirement(s) cited by no test file' in out and 'untested  001/FR-001' not in out


def test_a_requirement_a_known_test_cites_too_does_not_count_as_by_the_key(tmp_path):
    """062/FR-005"""
    repo = make(tmp_path / 'r', {**ANDROID, 'tests/a.py': '# 001/FR-001\n'}, entry(scan={'tests_also': ['app/src/androidTest/**', 'tests/**']}))
    assert 'only because of' not in refs(repo)[1]


def test_sc003_a_folder_that_is_passed_over_is_named_and_can_be_added(tmp_path):
    """062/FR-002, 062/FR-004, 062/FR-007: the key of one project says nothing of the other."""
    repo = make(tmp_path / 'r', {f'{root}/{PAGE}': '// 001/FR-001\n' for root in ('desk', 'shop')}, entry('desk'), entry('shop'))
    before = refs(repo, root='shop')[1]
    assert f'NOTE 1 tracked file(s) that cite a requirement were not read' in before and f'  not read  {PAGE}\n' in before
    manifest(repo, entry('desk', scan={'code_also': ['packages/docs/src/**']}), entry('shop'))
    out = refs(repo, root='desk')[1]
    assert out.startswith('1 citation(s)') and 'not read' not in out and 'WARN 2 requirement(s) cited by no test file' in out
    assert refs(repo, root='shop')[1] == before


def test_the_specs_of_the_project_are_never_added(tmp_path):
    """062/FR-002; a folder `specs` further down can be."""
    repo = make(tmp_path / 'r', {'e2e/specs/pay.ts': '// 001/FR-001\n'}, entry(scan={'code_also': ['**'], 'tests_also': ['**/specs/**']}))
    out = refs(repo)[1]
    assert out.startswith('1 citation(s)') and 'untested  001/FR-002' in out and 'untested  001/FR-001' not in out


def test_sc004_five_are_named_and_the_number(tmp_path):
    """062/FR-004"""
    files = {**{f'deploy/{n}.conf': '# 001/FR-001\n' for n in 'gfedcb'}, 'deploy/a.conf': '# 001/SC-009\n'}
    quiet = {'README.md': '001/FR-001', 'docs/business/a.html': '001/FR-001', 'specs/001-pay/x.txt': '001/FR-001', 'b.bin': b'\0 001/FR-001',
             'docs/a.markdown': '001/FR-001', '.specify/x.txt': '001/FR-001', 'c.conf': 'no FR- here', 'd.conf': 'spec-refs: ignore\n001/FR-001'}
    for mode in ('--report', '--check'):
        code, out = refs(make(tmp_path / mode[2:], {**files, **quiet}), mode)
        assert code == 0 and 'NOTE 7 tracked file(s)' in out and '  ... and 2 more\n' in out
        assert re.findall(r'^  not read  (.*)$', out, re.M) == [f'deploy/{n}.conf' for n in 'abcde']
    assert 'not read' not in refs(make(tmp_path / 'none', quiet))[1]


def test_sc005_fix_leaves_what_is_new_alone(tmp_path):
    """062/FR-003"""
    line = '// spec 001 FR-001\n'
    repo = make(tmp_path / 'r', {'a.xml': line, 'b.conf': line, 'docs/c.ts': line, 'd.ts': line},
                entry(scan={'code_also': ['*.conf', 'docs/**']}))
    assert 'rewrote 1 citation(s) in 1 file(s)' in refs(repo, '--fix')[1]
    assert [(repo / n).read_bytes().decode() for n in ('a.xml', 'b.conf', 'docs/c.ts', 'd.ts')] == [line] * 3 + ['// 001/FR-001\n']


@pytest.mark.parametrize('scan', [
    {'code_also': '**/*.conf'}, {'code_also': ['']}, {'tests_also': ['/etc/**']}, {'code_also': ['../x/**']}, {'code_also': ['a/../../b']},
    {'leave_out': ['a/**']}, {'code_also': [3]}, {'code_also': ['a\0b']}, ['a'], None, 'a'])
def test_sc006_a_key_that_is_wrong(tmp_path, scan):
    """062/FR-007, 062/FR-008"""
    repo = make(tmp_path / 'r', GO, entry(scan=scan))
    assert 'GAP  S01' in doctor(repo) and 'scan' in doctor(repo)
    for mode in ('--check', '--report', '--fix', '--write-baseline'):
        code, out = refs(repo, mode)
        assert code == 2 and 'scan' in out, mode
    code, out = refs(repo, '--touched', repo / 'pay' / 'pay.go')
    assert code == 0 and 'scan' in out


def test_sc006_a_manifest_that_is_no_yaml(tmp_path):
    """062/FR-007"""
    repo = make(tmp_path / 'r', GO, entry())
    (repo / '.claude' / 'kit.yml').write_text('a: [', encoding='utf-8')
    code, out = refs(repo, '--check')
    assert code == 2 and 'kit.yml' in out
    assert refs(repo, '--touched', repo / 'pay' / 'pay.go')[0] == 0


def test_a_good_key_is_no_gap(tmp_path):
    """062/FR-008"""
    for scan in ({}, {'code_also': ['**/*.conf']}, {'code_also': [], 'tests_also': ['e2e/**', 'a b/[id]/*.x']}):
        assert kit_scan.problems(scan) == []
    assert not re.search(r'scan', doctor(make(tmp_path / 'r', GO, entry(scan={'code_also': ['**/*.conf']}))))


def test_sc007_without_a_manifest_and_a_pattern_that_matches_nothing(tmp_path):
    """062/FR-006, 062/FR-007"""
    assert refs(make(tmp_path / 'none', GO), '--check')[0] == 0
    repo = make(tmp_path / 'r', GO, entry(scan={'code_also': ['pay/**'], 'tests_also': ['*.nothing']}))
    for mode in ('--report', '--check', '--write-baseline', '--fix'):
        code, out = refs(repo, mode)
        assert code == 0 and out.count('git tracks no file at') == 1 and "git tracks no file at '*.nothing'" in out
    assert "git tracks no file at '*.nothing'" in refs(repo, '--touched', repo / 'pay' / 'pay.go')[1]


def test_touched_reads_what_the_key_adds_before_git_tracks_it(tmp_path):
    """062/FR-002"""
    repo = make(tmp_path / 'r', GO, entry(scan={'code_also': ['deploy/**']}))
    (repo / 'deploy').mkdir()
    for name in ('a.conf', 'b.conf'):
        (repo / 'deploy' / name).write_text('# 001/FR-009\n', encoding='utf-8')
    (repo / '.gitignore').write_text('b.conf\n', encoding='utf-8')
    assert 'dead      deploy/a.conf:1' in refs(repo, '--touched', repo / 'deploy' / 'a.conf')[1]
    assert 'dead' not in refs(repo, '--touched', repo / 'deploy' / 'b.conf')[1]


def test_fr012_a_finding_leads_to_the_section(tmp_path):
    """062/FR-012"""
    said = 'If a finding looks wrong: STANDARD.md of the kit, "A finding that looks wrong"'
    clean = {'pay/pay_test.go': '// 001/FR-001 001/FR-002\n'}
    for name, files, shown in (('clean', clean, ()), ('untested', GO, ('--report', '--check')),
                               ('legacy', {**clean, 'a.go': '// spec 001 FR-001\n'}, ('--report',)),
                               ('dead', {**clean, 'a.go': '// 001/FR-009\n'}, ('--report', '--check'))):
        repo = make(tmp_path / name, files)
        for mode in ('--report', '--check'):
            assert (said in refs(repo, mode)[1]) == (mode in shown), (name, mode)
    assert '\n## A finding that looks wrong\n' in read(STANDARD)


def test_sc008_the_two_other_scripts_say_what_they_did_not_read(tmp_path):
    """062/FR-009, 062/FR-010"""
    audit, detect = KIT / 'skills' / 'ui-copy' / 'scripts' / 'copy_audit.py', SCRIPTS / 'kit_detect.py'
    res = tmp_path / 'values'
    res.mkdir()
    for name in 'abc':
        (res / f'{name}.xml').write_text('<string>a</string>', encoding='utf-8')
    for path, said in ((res, 'not read: 3 .xml'), (res / 'a.xml', 'not read: 1 .xml')):
        r = run(audit, path)
        assert r.returncode == 2 and r.stdout.splitlines() == [said, 'no string found']
    for name in ('README', 'a.abc'):
        (res / name).write_text('a', encoding='utf-8')
    assert run(audit, res, res / 'a.xml').stdout.startswith('not read: 3 .xml, 1 .abc, 1 without an ending\n')
    (res / 'vi.json').write_text('{"a": "Xin chào"}', encoding='utf-8')
    assert 'not read: 3 .xml' in run(audit, res).stdout and run(audit, res).returncode == 0
    assert 'not read' not in run(audit, res / 'vi.json').stdout

    def warned(repo, root):
        return [w for w in json.loads(run(detect, '--repo', repo, '--project-root', root).stdout)['warnings'] if 'command of tests' in w]

    repo = make(tmp_path / 'r', {**ANDROID, 'shop/a.kt': '', 'web/package.json': '{"scripts": {"test": "vitest"}}'})
    (repo / 'new').mkdir()
    for root in ('.', 'shop'):
        assert warned(repo, root) == [f'no command of tests was found under the project root `{root}`: ask for it by name']
    assert warned(repo, 'web') == warned(repo, 'new') == []


def test_a_pattern_is_matched_as_a_glob_from_the_root(tmp_path):
    """062/FR-002: `*` stops at a folder; a test of the key is read where no list reads it; `[` in the root is no set."""
    files = {'s[1]/a.conf': '# 001/FR-001\n', 's[1]/d/b.conf': '# 001/FR-002\n', 's1/a.conf': '# 001/FR-009\n'}
    repo = make(tmp_path / 'r', files, entry('s[1]', scan={'tests_also': ['*.conf']}))
    out = refs(repo, root='s[1]')[1]
    assert out.startswith('1 citation(s)') and 'untested  001/FR-002' in out and 'untested  001/FR-001' not in out
    assert re.findall(r'^  not read  (.*)$', out, re.M) == ['d/b.conf']


def test_specify_is_never_added_and_docs_are_named(tmp_path):
    """062/FR-002, 062/FR-004"""
    repo = make(tmp_path / 'r', {'.specify/a.conf': '001/FR-009\n', 'docs/a.html': '001/FR-001\n', 'e.conf': '001/FR-001\n',
                                 '.gitattributes': '*.html binary\n'}, entry(scan={'code_also': ['**/*.conf']}))
    code, out = refs(repo, '--check')
    assert code == 0 and out.startswith('1 citation(s)') and re.findall(r'^  not read  (.*)$', out, re.M) == ['docs/a.html']


def test_a_hook_of_a_linked_worktree_finds_the_same(tmp_path, monkeypatch):
    """062/FR-002, 062/FR-004: git sets GIT_DIR there, and a red check must not turn green."""
    repo = make(tmp_path / 'r', {'shop/d/a.conf': '# 001/FR-009\n', 'shop/z.conf': '# 001/FR-001\n'}, entry('shop', scan={'code_also': ['d/**']}))
    before = refs(repo, '--check', root='shop')
    assert before[0] == 1 and '  not read  z.conf\n' in before[1]
    monkeypatch.setenv('GIT_DIR', str(repo / '.git'))
    assert refs(repo, '--check', root='shop') == before


@pytest.mark.skipif(sys.platform == 'win32', reason='Windows has no such folder names')
def test_a_root_with_a_backslash_and_a_loop_of_links(tmp_path):
    """062/FR-002, 062/FR-007"""
    repo = make(tmp_path / 'r', {'a\\b/a.conf': '# 001/FR-009\n'}, entry('a\\b', scan={'code_also': ['*.conf']}))
    assert refs(repo, '--check', root='a\\b')[0] == 1
    (repo / 'loop').symlink_to('loop')
    manifest(repo, entry('loop', scan={}))
    assert refs(repo, '--touched', repo / 'a\\b' / 'a.conf', root='a\\b')[0] == 0


def test_touched_goes_on_without_git(tmp_path):
    """062/FR-007"""
    repo = make(tmp_path / 'r', {'a.py': '# 001/FR-009\n'})
    r = subprocess.run([sys.executable, str(REFS), '--repo', str(repo), '--touched', str(repo / 'a.py')], capture_output=True, text=True,
                       encoding='utf-8', env={**{k: v for k, v in os.environ.items() if k.upper() != 'PATH'}, 'PATH': str(tmp_path)})
    assert r.returncode == 0 and 'dead      a.py:1' in r.stdout and 'git' in r.stdout


def test_the_manifest_is_the_one_at_the_git_root(tmp_path):
    """062/FR-007: also where --repo is a folder below it."""
    repo = make(tmp_path / 'r', {'shop/a.conf': '# 001/FR-001\n'}, entry('shop', scan={'code_also': ['*.conf']}))
    assert refs(repo / 'shop')[1].startswith('1 citation(s)')
    manifest(repo, {**entry('shop'), 'root': 3, 'scan': {}})
    assert refs(repo / 'shop')[1].startswith('0 citation(s)')


# The texts (062/SC-009).

@pytest.mark.parametrize('words', [
    ('The project is wrong', 'correct the project'),
    ('The script does not know how the project is built', 'correct the key `scan`'), ('An agent may do this by itself',),
    ('only by the line `spec-refs: ignore`', 'only after the owner said yes'),
    ('The script itself is wrong', 'do not edit its copy', 'neither in the plugin nor in the cache of the gate',
     'do not bend code of the project to please it'),
    ('a line of `work` whose text starts with `kit:`', '`docs/OWED.md`', 'its `why` says how to show the defect',
     'when the project has moved to a version of the kit that repairs it')])
def test_sc009_the_standard_says_what_to_do(words):
    """062/FR-011"""
    assert a_sentence_with(between(read(STANDARD), '## A finding that looks wrong', '## '), *words), words


def test_sc009_the_row_of_s01_names_the_key():
    """062/FR-008"""
    [row] = [l for l in between(read(STANDARD), '## Rules', '## ') if l.startswith('| S01 |')]
    assert '`scan`, where there is one' in row and '`code_also` and `tests_also`' in row


@pytest.mark.private
def test_sc009_the_changelog_says_what_can_turn_red():
    [line] = [l for l in between(read(CHANGELOG), '## Unreleased', '## 0.31.0') if '(062)' in l]
    for words in ('an older kit reports the key as unknown', 'above the baseline', '`--write-baseline --allow-rise`'):
        assert words in line
