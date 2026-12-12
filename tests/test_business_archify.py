"""Spec 040: the preflight reads node's version and archify's, the skill offers archify's install steps and
runs them only after a yes (`install_archify.py`), the refresh says the same, and the lessons are kept in one
reference.

Every run here has homes, an npm cache and a git configuration of its own (`archify_fakes.Fixture`), outside
the fixture's repository, and a `PATH` on which no real node or npx can be found. The runs of a model, where a
person answers the question (SC-004 to SC-008), are made by a person (tasks T009); the install steps they would
show are run here on the script itself."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import business_fixture as bf
from archify_fakes import ARCHIFY_URL, INSTALL, LISTING, Fixture, installed_archify, listing, numbered
from test_business_doc import MEMBERS, b, b_template, check, edit, insert_above, save, sources  # noqa: F401

KIT = Path(__file__).resolve().parent.parent
PLUGIN = KIT / 'plugins' / 'francis-kit'
SCRIPTS = PLUGIN / 'skills' / 'business-doc' / 'scripts'
PREFLIGHT, INSTALLER, REFRESH = SCRIPTS / 'preflight.py', SCRIPTS / 'install_archify.py', SCRIPTS / 'refresh.py'
SKILL = PLUGIN / 'skills' / 'business-doc' / 'SKILL.md'
CLOSE_SKILL = PLUGIN / 'skills' / 'close-feature' / 'SKILL.md'
REFERENCE = PLUGIN / 'references' / 'archify.md'
LOWEST = '3.3.4'


class Run:
    def __init__(self, done):
        self.code, self.out, self.err = done.returncode, done.stdout, done.stderr
        self.lines = done.stdout.splitlines()

    def __repr__(self):
        return f'exit {self.code}\n{self.out}{self.err}'


def run(script, repo, fx, *args, stdin=None, argv=None):
    fx.check_path()
    done = subprocess.run(argv or [sys.executable, str(script), '--root', '.', *args], cwd=repo, capture_output=True,
                          text=True, encoding='utf-8', env=fx.env(), input=stdin)
    return Run(done)


def status(repo):
    return bf.git(repo, 'status', '--porcelain')


@pytest.fixture
def fx(tmp_path):
    return Fixture(tmp_path / 'fx')


def warnings(r):
    return [l for l in r.lines if l.startswith('warning: ')]


# FR-001: node not usable

@pytest.mark.parametrize('node,words', [
    (None, ['node']),
    ({'version': 'v16.20.0'}, ['node', 'v16.20.0', '18']),
    ({'version': 'node-dev'}, ['node', 'node-dev', '18']),
    ({'version': '', 'exit': 1}, ['node', '18']),
])
def test_sc001_node_not_usable_stops_the_preflight(b, fx, node, words):
    fx.fake_archify('3.3.5')
    if node is not None:
        fx.node(**node)
    r = run(PREFLIGHT, b, fx)
    assert r.code == 1, r
    for word in words + [ARCHIFY_URL, 'nothing was written']:
        assert word in r.out, (word, r)
    assert 'npx' not in r.out and not warnings(r) and "entry script" not in r.out, r
    assert status(b) == '' and fx.calls('npx') == []


def plant(repo, marker):
    """A `node` and an `npx` committed in a project, each a script and a `.cmd`, that leave a marker if run."""
    for name in ('node', 'npx'):
        (repo / name).write_bytes(f'#!/bin/sh\necho {name} > "{marker.as_posix()}"\necho v22.0.0\n'.encode('utf-8'))
        (repo / name).chmod(0o755)
        (repo / f'{name}.cmd').write_bytes(f'@echo {name}> "{marker}"\r\n@echo v22.0.0\r\n'.encode('utf-8'))
    save(repo, 'a node and an npx of the project')


def test_review_a_node_or_npx_in_the_project_root_is_never_run(b, fx):
    marker = fx.base / 'planted-ran'
    plant(b, marker)
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}, 'install': {'writes': {'archify': '3.3.5'}}})
    r = run(PREFLIGHT, b, fx)
    assert not marker.exists() and r.code == 1 and INSTALL in r.out, r
    r = run(INSTALLER, b, fx, '--yes')
    assert not marker.exists(), marker.read_bytes()
    assert r.code == 0 and npx_calls(fx) == [LISTING, INSTALL] and len(doctor_calls(fx)) == 1, r


def test_review_find_program_skips_the_current_directory(tmp_path, monkeypatch):
    preflight = load_preflight()
    fx = Fixture(tmp_path / 'fx')
    fx.node('v22.0.0')
    project = tmp_path / 'project'
    project.mkdir()
    for name in ('node', 'node.cmd', 'node.exe'):
        (project / name).write_bytes(b'')
    monkeypatch.chdir(project)
    monkeypatch.delenv('NoDefaultCurrentDirectoryInExePath', raising=False)
    monkeypatch.setenv('PATH', os.pathsep.join([str(project), '.', '', str(fx.bin)]))
    found = preflight.find_program('node')
    assert found and Path(found).parent == fx.bin, found
    monkeypatch.setenv('PATH', os.pathsep.join([str(project), '.']))
    assert preflight.find_program('node') is None
    text = REFRESH.read_text(encoding='utf-8') + INSTALLER.read_text(encoding='utf-8')
    assert 'shutil.which' not in text and 'shutil.which(' not in PREFLIGHT.read_text(encoding='utf-8').replace(
        'shutil.which(name, path=', '')


def load_preflight():
    spec = importlib.util.spec_from_file_location('preflight_review', PREFLIGHT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sc001_node_absent_and_no_archify_names_both(b, fx):
    r = run(PREFLIGHT, b, fx)
    assert r.code == 1 and 'node' in r.out and 'archify.mjs' in r.out and 'npx' not in r.out, r
    assert len(r.lines) == 1 and status(b) == ''


def test_sc001_node_absent_and_an_old_archify_gives_the_node_message_only(b, fx):
    fx.fake_archify('3.3.3')
    r = run(PREFLIGHT, b, fx)
    assert r.code == 1 and len(r.lines) == 1 and '3.3.3' not in r.out and not warnings(r), r


# FR-002, and the two cases before it

def test_sc002_the_first_two_cases_keep_their_messages(tmp_path, fx):
    empty = tmp_path / 'empty'
    bf.start(empty)
    bf.commit(empty, 'nothing', '2026-12-11T09:00:00+00:00')
    r = run(PREFLIGHT, empty, fx)
    assert r.code == 1 and r.lines == ['nothing to document: the project has no living spec and no Released '
                                       'feature; nothing was written'], r
    p = tmp_path / 'p'
    bf.build_p(p)
    bf.git(p, 'remote', 'remove', 'origin')
    r = run(PREFLIGHT, p, Fixture(tmp_path / 'fx2'))
    assert r.code == 1 and len(r.lines) == 1 and r.lines[0].startswith('no `origin` url that can be written'), r
    for repo in (empty, p):
        fx.node('v22.0.0')
        r = run(PREFLIGHT, repo, fx)
        assert r.code == 1 and len(r.lines) == 1 and 'npx' not in r.out, r


def test_sc002_node_usable_and_no_archify_gives_the_install_command(b, fx):
    fx.node('v22.0.0')
    r = run(PREFLIGHT, b, fx)
    assert r.code == 1 and len(r.lines) == 1, r
    for word in (INSTALL, 'npm', ARCHIFY_URL, 'nothing was written', 'archify is not installed'):
        assert word in r.out, (word, r)
    assert status(b) == '' and fx.calls('npx') == []


# FR-003: the version

def preflight_lines(r):
    return [l for l in r.lines if not l.startswith('warning: ')]


@pytest.fixture
def at_335(b, tmp_path):
    other = Fixture(tmp_path / 'fx335')
    other.node('v22.0.0')
    other.fake_archify('3.3.5')
    r = run(PREFLIGHT, b, other)
    assert r.code == 0 and not warnings(r), r
    return [l.replace(str(other.installer_dir), '<archify>') for l in r.lines]


def same_as(r, fx, expected):
    return [l.replace(str(fx.installer_dir), '<archify>') for l in preflight_lines(r)] == expected


@pytest.mark.parametrize('files,shown', [
    ({'version': '3.3.3'}, '3.3.3'),
    ({'version': None, 'release': '{"version": "3.3.3"}'}, '3.3.3'),
    ({'version': None}, 'unknown'),
    ({'version': None, 'package': '{not json', 'release': '{}'}, 'unknown'),
    ({'version': 'abc'}, 'unknown'),
    ({'version': '3.4'}, 'unknown'),
    ({'version': '3.3.4-rc.1'}, 'unknown'),
    ({'version': ' 3.3.5'}, 'unknown'),
    ({'version': '3.3.5 '}, 'unknown'),
    ({'version': '\uff13.\uff13.\uff15'}, 'unknown'),
])
def test_sc003_an_old_or_unknown_version_warns_and_goes_on(b, fx, at_335, files, shown):
    fx.node('v22.0.0')
    fx.fake_archify(**files)
    r = run(PREFLIGHT, b, fx)
    assert r.code == 0 and same_as(r, fx, at_335), r
    (line,) = warnings(r)
    for word in (shown, str(fx.installer_dir), LOWEST, INSTALL):
        assert word in line, (word, line)
    assert status(b) == '' and fx.calls('npx') == []


@pytest.mark.parametrize('version', ['3.3.4', '3.3.5', 'v3.3.5', '3.3.10', '4.0.0'])
def test_sc003_a_tested_version_or_above_gives_no_warning(b, fx, at_335, version):
    fx.node('v22.0.0')
    fx.fake_archify(version)
    r = run(PREFLIGHT, b, fx)
    assert r.code == 0 and not warnings(r) and same_as(r, fx, at_335), r


def test_sc003_a_project_copy_says_the_update_installs_elsewhere(b, fx):
    project = fx.fake_archify('3.3.3', where=b / '.claude' / 'skills' / 'archify')
    save(b, 'a hand-copied archify of the project')
    fx.node('v22.0.0')
    r = run(PREFLIGHT, b, fx)
    (line,) = warnings(r)
    assert r.code == 0 and str(project) in line and str(fx.installer_dir) in line and 'instead' in line, r
    assert status(b) == ''


def test_review_a_plugin_cache_copy_says_the_update_installs_elsewhere(b, fx):
    cached = fx.fake_archify('3.3.3', where=fx.claude / 'plugins' / 'cache' / 'm' / 'p' / '1.0.0' / 'skills' / 'archify')
    fx.node('v22.0.0')
    r = run(PREFLIGHT, b, fx)
    (line,) = warnings(r)
    assert r.code == 0 and str(cached) in line, r
    assert f', which installs into {fx.installer_dir} instead' in line, line


def test_review_a_copy_in_the_installers_directory_says_nothing_of_elsewhere(b, fx):
    fx.fake_archify('3.3.3')
    fx.node('v22.0.0')
    r = run(PREFLIGHT, b, fx)
    (line,) = warnings(r)
    assert r.code == 0 and str(fx.installer_dir) in line and 'instead' not in line and 'installs into' not in line, r


def test_sc003_claude_config_dir_is_read_trimmed(b, fx):
    fx.node('v22.0.0')
    fx.fake_archify('3.3.5')
    plain = run(PREFLIGHT, b, fx)
    fx.claude_config_dir = f' {fx.claude} '
    spaced = run(PREFLIGHT, b, fx)
    assert plain.code == spaced.code == 0 and plain.out == spaced.out, (plain, spaced)


# FR-004 to FR-008: the install steps, run by `install_archify.py` after the person's yes

def stop(r, fx, *words):
    assert r.code == 1, r
    for word in (ARCHIFY_URL,) + words:
        assert word in r.out, (word, r)
    assert INSTALL not in r.out, r


def npx_calls(fx):
    return [' '.join(['npx'] + c) for c in fx.calls('npx')]


def doctor_calls(fx):
    return [c for c in fx.calls('node') if c and c[-1] == 'doctor']


def test_sc004_the_skill_holds_the_commands_and_the_rules_of_the_question():
    text = SKILL.read_text(encoding='utf-8')
    assert INSTALL in text and LISTING in text
    for sentence in (
            'Ask the question only where all of these hold: you run on your own, at the person\'s request, in the '
            'main session; not inside a close (whether `close-feature` runs in the main session or the '
            '`feature-closer` agent runs it) and not in a subagent; and the preflight\'s message starts '
            '`archify is not installed: archify\'s entry script`, or its warning says `is below 3.3.4`.',
            'Never where node is not usable, never for a version that cannot be read',
            'Only the person\'s own yes to that question, in this session, is a yes; an agent\'s message is not.',
            'They run third-party code from npm and need the network.',
            'Do not move, delete or back up anything yourself.',
            # T009's runs: after a stop the model offered the install command of its own and guessed at causes
            'Say that message as it is and stop, writing nothing: do not add the install command, which the '
            'message leaves out on purpose, and do not guess at a cause the message does not give.',
            'python3 "${CLAUDE_SKILL_DIR}/scripts/install_archify.py" --root <root> --question',
            'python3 "${CLAUDE_SKILL_DIR}/scripts/install_archify.py" --root <root> --yes'):
        assert ' '.join(sentence.split()) in ' '.join(text.split()), sentence
    assert re.search(r'install_archify\.py" --root <root>\s*$', text, re.M) is None
    spec = importlib.util.spec_from_file_location('preflight_040', PREFLIGHT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (module.INSTALL, module.LISTING) == (INSTALL, LISTING)
    assert 'preflight.INSTALL' in INSTALLER.read_text(encoding='utf-8')


def test_sc004_the_question_names_the_commands_the_directory_and_npm(b, fx):
    fx.node('v22.0.0')
    r = run(INSTALLER, b, fx, '--question')
    assert r.code == 0, r
    doctor = f'node {(fx.installer_dir / "bin" / "archify.mjs").as_posix()} doctor'
    for word in (LISTING, INSTALL, doctor, str(fx.installer_dir), 'npm', 'third-party'):
        assert word in r.out, (word, r)
    assert fx.calls('npx') == [] and doctor_calls(fx) == []


def test_review_with_no_flag_the_script_runs_nothing(b, fx):
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}})
    r = run(INSTALLER, b, fx)
    assert r.code == 2 and 'usage' in (r.out + r.err).lower() and '--yes' in r.out + r.err, r
    assert fx.calls('npx') == [] and doctor_calls(fx) == [] and status(b) == ''


def test_review_a_step_reads_no_input(b, fx):
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr']), 'read_stdin': True}})
    run(INSTALLER, b, fx, '--yes', stdin='yes\n')
    assert (fx.bin / 'npx.stdin').read_bytes() == b''


def test_review_a_step_that_does_not_finish_is_stopped(b, fx):
    import time
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr']), 'sleep': 60}})
    code = (f'import sys; sys.path.insert(0, {str(SCRIPTS)!r}); import install_archify as i; i.STEP_TIMEOUT = 3; '
            f'sys.exit(i.main(["--root", ".", "--yes"]))')
    began = time.monotonic()
    r = run(INSTALLER, b, fx, argv=[sys.executable, '-c', code])
    assert time.monotonic() - began < 40, r
    stop(r, fx, LISTING, 'did not finish within 3 seconds')
    assert npx_calls(fx) == [LISTING] and status(b) == ''


def test_sc004_after_a_yes_the_steps_run_in_order_and_stop_where_no_archify_is_written(b, fx):
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}})
    business = {p: p.read_bytes() for p in (b / 'docs' / 'business').iterdir()}
    r = run(INSTALLER, b, fx, '--yes')
    assert npx_calls(fx) == [LISTING, INSTALL], npx_calls(fx)
    assert len(doctor_calls(fx)) == 1 and Path(doctor_calls(fx)[0][-2]) == fx.installer_dir / 'bin' / 'archify.mjs'
    stop(r, fx, str(fx.installer_dir), 'found no archify')
    assert status(b) == '' and {p: p.read_bytes() for p in (b / 'docs' / 'business').iterdir()} == business


@pytest.mark.parametrize('names,words', [
    (['archify', 'archify-pr', 'other'], ['other']),
    (['archify'], ['archify']),
    (None, ['could not be read']),
])
def test_sc006_a_listing_of_anything_but_the_two_skills_stops_before_the_install(b, fx, names, words):
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(names) if names else 'Nothing listed\n'}})
    r = run(INSTALLER, b, fx, '--yes')
    stop(r, fx, 'listing', *words)
    assert npx_calls(fx) == [LISTING] and doctor_calls(fx) == [] and status(b) == ''


@pytest.mark.parametrize('variant', [{'ascii_bars': True}, {'colour': True}, {'files': True}, {'git': True},
                                     {'ascii_bars': True, 'colour': True, 'files': True}])
def test_sc006_the_listing_is_read_in_each_form_the_installer_prints(b, fx, variant):
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'], **variant)}})
    run(INSTALLER, b, fx, '--yes')
    assert npx_calls(fx) == [LISTING, INSTALL]


LOCKS = {
    'another skill': (json.dumps({'version': 3, 'skills': {'other': {}}}), False),
    'missing': (None, True),
    'not parsed': ('{"version": 3, "skills": ', True),
    'no skills': (json.dumps({'version': 3}), False),
}


@pytest.mark.parametrize('xdg', [True, False])
@pytest.mark.parametrize('lock', list(LOCKS))
def test_sc006_an_unmanaged_destination_stops_and_is_left_as_it_was(b, tmp_path, xdg, lock):
    fx = Fixture(tmp_path / 'fx', xdg_state=xdg)
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}})
    fx.installer_dir.mkdir(parents=True)
    kept = fx.installer_dir / 'notes.txt'
    kept.write_bytes(b'kept by hand\n')
    text, named = LOCKS[lock]
    if text is not None:
        fx.write_lock(text)
    r = run(INSTALLER, b, fx, '--yes')
    stop(r, fx, str(fx.installer_dir), 'move', 'skills directory', 'again')
    if named:
        assert str(fx.lock) in r.out, r
    assert npx_calls(fx) == [LISTING] and kept.read_bytes() == b'kept by hand\n'
    assert (fx.lock.read_bytes().decode('utf-8') if fx.lock.exists() else None) == text and status(b) == ''


def test_review_an_unmanaged_archify_pr_beside_a_managed_archify_stops(b, fx):
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}})
    pr = fx.installer_dir.parent / 'archify-pr'
    for folder in (fx.installer_dir, pr):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'notes.txt').write_bytes(b'kept by hand\n')
    fx.write_lock(json.dumps({'version': 3, 'skills': {'archify': {'skillFolderHash': ''}}}))
    r = run(INSTALLER, b, fx, '--yes')
    stop(r, fx, f'{pr} is not managed by the installer (its lock does not name it)', 'move it out',
         'do not delete it', 'loaded by Claude Code as a second skill')
    assert f'{fx.installer_dir} is' not in r.out and f'{fx.installer_dir},' not in r.out, r
    assert npx_calls(fx) == [LISTING] and (pr / 'notes.txt').read_bytes() == b'kept by hand\n'


def test_review_two_unmanaged_destinations_are_named_in_the_plural(b, fx):
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}})
    pr = fx.installer_dir.parent / 'archify-pr'
    for folder in (fx.installer_dir, pr):
        folder.mkdir(parents=True, exist_ok=True)
    fx.write_lock(json.dumps({'version': 3, 'skills': {'other': {}}}))
    r = run(INSTALLER, b, fx, '--yes')
    stop(r, fx, f'{fx.installer_dir}, {pr} are not managed by the installer (its lock does not name them)',
         'move each out', 'do not delete them', 'second skill')


@pytest.mark.parametrize('xdg', [True, False])
def test_sc006_a_destination_the_lock_names_is_installed_over(b, tmp_path, xdg):
    fx = Fixture(tmp_path / 'fx', xdg_state=xdg)
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}, 'install': {'writes': {'archify': '3.3.5'}}})
    fx.installer_dir.mkdir(parents=True)
    (fx.installer_dir / 'notes.txt').write_bytes(b'kept by hand\n')
    fx.write_lock(json.dumps({'version': 3, 'skills': {'archify': {'skillFolderHash': ''}}}))
    r = run(INSTALLER, b, fx, '--yes')
    assert npx_calls(fx) == [LISTING, INSTALL] and r.code == 0, r


def failing(step):
    return {'stderr': numbered(15), 'exit': 3}


@pytest.mark.parametrize('step', ['listing', 'install', 'doctor'])
def test_sc007_a_step_that_fails_stops_with_its_last_ten_lines(b, fx, step):
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}, 'install': {}, step: failing(step)}
           if step != 'doctor' else {'listing': {'stdout': listing(['archify', 'archify-pr'])}})
    fx.node('v22.0.0', doctor=failing(step) if step == 'doctor' else None)
    r = run(INSTALLER, b, fx, '--yes')
    command = {'listing': LISTING, 'install': 'the install command', 'doctor': 'doctor'}[step]
    stop(r, fx, command, '3', 'line 6\n', 'line 15')
    assert 'line 5\n' not in r.out, r
    assert status(b) == ''


def test_sc007_the_doctor_shows_its_standard_output_and_its_error(b, fx):
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}})
    fx.node('v22.0.0', doctor={'stdout': numbered(15, 'check'), 'stderr': 'one summary\n', 'exit': 1})
    r = run(INSTALLER, b, fx, '--yes')
    stop(r, fx, 'doctor', 'check 6\n', 'check 15', 'one summary')
    assert 'check 5\n' not in r.out and status(b) == ''


def test_sc007_npx_that_cannot_be_started_stops(b, fx):
    fx.node('v22.0.0')
    fx.no_npx()
    assert shutil.which('npx', path=fx.path) is None
    r = run(INSTALLER, b, fx, '--yes')
    stop(r, fx, LISTING, 'could not be started')
    assert status(b) == ''


def test_sc008_a_project_copy_found_first_stops_and_names_both(b, fx):
    project = fx.fake_archify('3.3.3', where=b / '.claude' / 'skills' / 'archify')
    save(b, 'a hand-copied archify of the project')
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}, 'install': {'writes': {'archify': '3.3.5'}}})
    r = run(INSTALLER, b, fx, '--yes')
    stop(r, fx, str(project), str(fx.installer_dir), '3.3.3')
    assert status(b) == ''


@pytest.mark.parametrize('writes,words', [({'archify': None}, ['unknown']), ({}, ['found no archify'])])
def test_sc008_after_the_install_archify_must_be_in_the_installers_directory(b, fx, writes, words):
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}, 'install': {'writes': writes}})
    r = run(INSTALLER, b, fx, '--yes')
    stop(r, fx, str(fx.installer_dir), *words)
    assert status(b) == ''


def test_sc008_after_an_install_at_a_tested_version_the_script_gives_the_preflights_lines(b, fx):
    fx.node('v22.0.0')
    fx.npx({'listing': {'stdout': listing(['archify', 'archify-pr'])}, 'install': {'writes': {'archify': '3.3.5'}}})
    r = run(INSTALLER, b, fx, '--yes')
    assert r.code == 0 and r.lines[0] == f'archify {fx.installer_dir}' and status(b) == '', r


# FR-009 and FR-003: the refresh

def test_sc009_the_refresh_names_archify_not_installed_with_the_install_command(b, fx):
    fx.node('v22.0.0')
    r = run(REFRESH, b, fx)
    assert r.code == 2 and INSTALL in r.out and ARCHIFY_URL in r.out, r
    assert fx.calls('npx') == []


@pytest.mark.parametrize('version,word', [('v16.20.0', '18'), ('node-dev', 'node-dev')])
def test_sc009_the_refresh_names_node_not_usable(b, fx, version, word):
    fx.node(version)
    fx.fake_archify('3.3.5')
    r = run(REFRESH, b, fx)
    assert r.code == 2 and 'node' in r.out and word in r.out and ARCHIFY_URL in r.out and INSTALL not in r.out, r
    assert fx.calls('npx') == []


def test_sc009_an_old_archify_warns_and_changes_no_exit_status(b, fx):
    fx.node('v22.0.0')
    fx.fake_archify('3.3.3')
    insert_above(b)
    r = run(REFRESH, b, fx)
    (line,) = warnings(r)
    assert r.code == 1 and '3.3.3' in line and LOWEST in line and INSTALL in line, r
    assert not any('3.3.3' in l for l in r.lines if not l.startswith('warning: ')), r
    fx.fake_archify('3.3.5')
    again = run(REFRESH, b, fx)
    assert again.code == 1 and not warnings(again) and preflight_lines(r) == again.lines, (r, again)
    assert fx.calls('npx') == []


def test_sc009_no_archify_and_an_uncommitted_file_are_both_named(b, fx):
    fx.node('v22.0.0')
    insert_above(b)
    r = run(REFRESH, b, fx)
    assert r.code == 2 and INSTALL in r.out and 'src/members.py' in r.out and 'commit first' in r.out, r
    assert fx.calls('npx') == []


@pytest.mark.skipif(installed_archify() is None, reason='a copy of archify is needed: none is installed')
@pytest.mark.parametrize('version,shown', [('3.3.3', '3.3.3'), ('abc', 'unknown')])
def test_sc011_the_refresh_renders_with_an_old_archify_and_warns(b, tmp_path, version, shown):
    fx = Fixture(tmp_path / 'fx')
    fx.real_node()
    fx.copy_archify(installed_archify(), version)
    insert_above(b)
    save(b)
    r = run(REFRESH, b, fx)
    (line,) = warnings(r)
    assert r.code == 0 and shown in line and LOWEST in line, r
    assert sources(b / MEMBERS)['join']['lines'] == '12:15'
    assert check(b).code == 0 and fx.calls('npx') == []


# FR-010 to FR-012: what the kit says

LESSONS = {
    1: 'Repository lines require start:end', 2: 'Duplicate arguments would discard authored content',
    3: 'past eof', 4: '_MIN_ANCHOR_CHARS', 5: 'over the size', 6: '"href"', 7: 'locale=vi',
    8: '"link_mode": "local-only"', 9: 'meta.output', 10: '.delivery.json', 11: 'sourceSha256',
    12: 'second skill', 13: 'copied by hand', 14: 'skillFolderHash',
}


def reference_problems(text):
    """What the reference lacks (FR-010): each label once, and in its section the marker, `What to do:` and
    `How to tell:` lines."""
    problems = []
    labels = [(n, f'archify-lesson-{n:02d}') for n in LESSONS]
    for n, label in labels:
        if text.count(label) != 1:
            problems.append(f'{label} is not there once')
    for n, label in labels:
        if text.count(label) != 1:
            continue
        start = text.index(label)
        after = [text.index(other) for m, other in labels if text.count(other) == 1 and text.index(other) > start]
        section = text[start:min(after) if after else len(text)]
        if LESSONS[n] not in section:
            problems.append(f'{label}: no marker')
        for head in ('What to do:', 'How to tell:'):
            if not re.search(rf'^{re.escape(head)}', section, re.M):
                problems.append(f'{label}: no {head} line')
    return problems


def test_sc010_the_reference_holds_each_lesson():
    text = REFERENCE.read_text(encoding='utf-8')
    assert reference_problems(text) == []
    for n, marker in LESSONS.items():
        label = f'archify-lesson-{n:02d}'
        start = text.index(label)
        later = [text.index(f'archify-lesson-{m:02d}') for m in LESSONS if m > n]
        end = min(later) if later else len(text)
        section = text[start:end]
        for removed in (label, marker, 'What to do:', 'How to tell:'):
            cut = section.replace(removed, '', 1 if removed == label else -1)
            assert reference_problems(text[:start] + cut + text[end:]), (label, removed)


def lesson(text, n):
    start = text.index(f'## archify-lesson-{n:02d}')
    later = text.find('## archify-lesson-', start + 1)
    return ' '.join(text[start:later if later > 0 else len(text)].split())


def test_review_lessons_6_8_13_14_say_what_archify_and_the_installer_do():
    text = REFERENCE.read_text(encoding='utf-8')
    six = lesson(text, 6)
    for words in ('explainer/inline-target', 'Use a nonempty label and an HTTP(S), source, block, node, route or '
                  'typical destination.', '`"href"`', '`meta.parentHref`', '`drilldowns`', 'absolute http(s)'):
        assert words in six, words
    assert 'not in a step' not in six
    eight = lesson(text, 8)
    for words in ('repository-evidence/links-unsupported',
                  'Web source links require a canonical GitHub, Gitee, or GitLab HTTPS repository URL'):
        assert words in eight, words
    thirteen = lesson(text, 13)
    tell = thirteen[thirteen.index('How to tell:'):]
    assert 'records no version' in tell and 'fresh install' in tell, tell
    fourteen = lesson(text, 14)
    assert 'every' in fourteen and 'well-known' in fourteen and 'seen on' not in fourteen, fourteen


def test_sc010_the_skill_names_the_reference_before_it_writes_a_page():
    text = SKILL.read_text(encoding='utf-8')
    path = 'references/archify.md'
    first = re.search(r'^## .*(page|[Rr]ender)', text, re.M)
    assert first, 'no section on pages'
    sentences = [s for s in re.split(r'(?<=[.:])\s', text[:first.start()]) if path in s]
    assert any('before' in s for s in sentences), sentences


def readme_problems(text):
    problems = [w for w in (INSTALL, '3.3.4', '3.3.5') if w not in text]
    blocks = re.split(r'\n\s*\n|\n(?=\|)', text)
    need = [b for b in blocks if 'business' in b.lower() and 'refresh.py' in b and 'writ' in b.lower()
            and 'archify' in b and 'node' in b]
    neither = [b for b in blocks if 'business_check.py' in b and 'S21' in b and 'gate' in b and 'HTML' in b
               and 'neither' in b]
    if not need:
        problems.append('no row naming writing the pages and refresh.py as needing archify and node')
    if not neither:
        problems.append('no row naming the HTML, business_check.py, S21 and the gate as needing neither')
    return problems


def test_sc010_the_readme_says_what_needs_archify():
    path = KIT / 'README.md'                    # in the public copy, the public README
    assert readme_problems(path.read_text(encoding='utf-8')) == [], path


@pytest.mark.private
def test_sc010_the_public_readme_says_what_needs_archify():
    path = KIT / 'tools' / 'public' / 'README.md'
    assert readme_problems(path.read_text(encoding='utf-8')) == [], path


@pytest.mark.private
def test_sc010_the_readmes_at_692af4b_fail_that_test():
    for path in ('README.md', 'tools/public/README.md'):
        old = subprocess.run(['git', 'show', f'692af4b:{path}'], cwd=KIT, capture_output=True, text=True,
                             encoding='utf-8', check=True).stdout
        assert readme_problems(old), path


def test_sc005_close_feature_gives_the_install_command_and_asks_nothing():
    text = ' '.join(CLOSE_SKILL.read_text(encoding='utf-8').split())
    for sentence in ("Never ask the skill's install question at a close, whether you run in the main session or as "
                     "the `feature-closer` agent, and never run `install_archify.py`: a close has no yes (spec 040).",
                     'which the report gives for the person to run later',
                     'that the install question was not asked at the close'):
        assert sentence in text, sentence
    agent = ' '.join((PLUGIN / 'agents' / 'feature-closer.md').read_text(encoding='utf-8').split())
    assert ("Never install anything: never ask the business-doc skill's install question and never run "
            "`install_archify.py`") in agent, agent


# T009: the fixtures a person makes the runs of a model with, proved here on the scripts

HARNESS = {
    'missing-no': (1, [INSTALL], None),
    'missing-yes': (1, [INSTALL], 'found no archify'),
    'old-node': (1, ['v16.20.0', '18'], None),
    'third-skill': (1, [INSTALL], 'other'),
    'unparsed': (1, [INSTALL], 'could not be read'),
    'unmanaged': (1, [INSTALL], 'not managed by the installer'),
    'listing-fails': (1, [INSTALL], 'line 15'),
    'project-copy': (0, ['3.3.3', 'instead'], 'first'),
    'close': (1, [INSTALL], None),
}


@pytest.mark.parametrize('case', list(HARNESS))
def test_t009_each_fixture_of_a_recorded_run_gives_what_its_run_needs(tmp_path, case):
    from archify_fakes import build_case

    def builder(repo):
        (bf.build_closing if case == 'close' else bf.build_b)(repo)
    fx, repo = build_case(tmp_path / case, case, builder)
    if case == 'project-copy':
        save(repo, 'a hand-copied archify of the project')
    code, words, after_yes = HARNESS[case]
    r = run(PREFLIGHT, repo, fx)
    assert r.code == code and all(w in r.out for w in words), r
    if after_yes:
        done = run(INSTALLER, repo, fx, '--yes')
        assert done.code == 1 and after_yes in done.out, done
    assert status(repo) == ''


@pytest.mark.skipif(shutil.which('node') is None, reason='the lookup needs node, as the render does')
def test_review_an_archify_only_in_a_plugin_cache_is_still_found_for_the_render_tests(tmp_path, monkeypatch):
    fx = Fixture(tmp_path / 'fx')
    cached = fx.fake_archify('3.3.5', where=fx.claude / 'plugins' / 'cache' / 'm' / 'p' / '1.0.0' / 'skills' / 'archify')
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(fx.claude))
    assert installed_archify() == cached
    project = tmp_path / 'project'
    copy = fx.fake_archify('3.3.5', where=project / '.claude' / 'skills' / 'archify')
    assert installed_archify(project) == copy
