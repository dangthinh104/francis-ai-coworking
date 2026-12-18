"""Spec 048: the doctor names a core.hooksPath that is another checkout's .githooks."""
import shutil
from pathlib import Path

import pytest

from test_doctor_tells_the_hook import NOTE_B, doctor, hooks_path, notes, quiet_env, summary_head  # noqa: F401
from test_gate_hook import h, h_bare, h_filled, k  # noqa: F401
from test_kit_gate import git

NOTE_C = ("note: S14: core.hooksPath is {}, the .githooks of another checkout of this repository, so a push from "
          "here runs that checkout's hook: set it with git config core.hooksPath .githooks")


@pytest.fixture
def w(h, tmp_path):
    """`W`: a linked worktree of `H` on a branch that holds the kit's hook file."""
    path = tmp_path / 'w'
    git(h, 'worktree', 'add', '-q', '-b', 'w', str(path))
    return path


def test_sc001_the_worktree_is_told_what_cures_it(h, w, quiet_env):
    """048/FR-001, 048/SC-001."""
    value = (h / '.githooks').as_posix()
    hooks_path(h, value)
    told = doctor(w, quiet_env)
    assert notes(told) == [NOTE_C.format(value)], told.stderr
    hooks_path(h, '.githooks')
    on = doctor(w, quiet_env)
    assert notes(on) == [], on.stderr
    assert (told.returncode, summary_head(told)) == (on.returncode, summary_head(on)), (told.stdout, on.stdout)


def test_sc002_the_checkout_whose_githooks_it_is_gets_no_note(h, w, quiet_env):
    """048/SC-002, with 027/SC-002."""
    hooks_path(h, (h / '.githooks').as_posix())
    assert notes(doctor(h, quiet_env)) == []


def test_sc003_no_note_in_ci_or_in_a_listing(h, w, quiet_env):
    """048/SC-003."""
    hooks_path(h, (h / '.githooks').as_posix())
    assert notes(doctor(w, dict(quiet_env, CI='true'))) == []
    for args in (('--roots',), ('--lint-features', '.')):
        r = doctor(w, quiet_env, *args)
        assert notes(r) == [], (args, r.stderr)


def test_sc004_a_global_value_or_another_manager_keeps_note_b(h, w, quiet_env):
    """048/SC-004: 027's note B where 048/FR-001's conditions do not all hold."""
    value = (h / '.githooks').as_posix()
    Path(quiet_env['GIT_CONFIG_GLOBAL']).write_text(f'[core]\n\thooksPath = {value}\n', encoding='utf-8')
    assert notes(doctor(w, quiet_env)) == [NOTE_B.format(value, f'core.hooksPath={value}')]
    Path(quiet_env['GIT_CONFIG_GLOBAL']).write_text('', encoding='utf-8')
    hooks_path(h, value)
    (w / '.husky').mkdir()
    assert notes(doctor(w, quiet_env)) == [NOTE_B.format(value, f'core.hooksPath={value}, .husky/')]


def test_sc006_the_main_checkout_is_told_of_a_worktrees_githooks(h, w, quiet_env):
    """048/SC-006: from the main checkout too; a worktree deleted and not pruned is no checkout."""
    value = (w / '.githooks').as_posix()
    hooks_path(h, value)
    assert notes(doctor(h, quiet_env)) == [NOTE_C.format(value)]
    shutil.rmtree(w)
    assert notes(doctor(h, quiet_env)) == [NOTE_B.format(value, f'core.hooksPath={value}')]


@pytest.mark.private
def test_sc005_the_texts():
    """048/FR-002, 048/FR-003, 048/SC-005: the line under `## Unreleased`, or under the release that moved it there."""
    root = Path(__file__).resolve().parent.parent
    readme = (root / 'README.md').read_text(encoding='utf-8')
    section = readme[readme.index('### The gate as a git hook'):readme.index('## Releasing the kit')]
    assert any(all(w in l for w in ('core.hooksPath', '.githooks', 'absolute', 'worktree')) for l in section.splitlines())
    log = (root / 'CHANGELOG.md').read_text(encoding='utf-8')
    unreleased = log[log.index('## Unreleased'):log.index('\n## 0.26.0')]   # down to 0.26.0, the last release without it
    assert any(all(w in l for w in ('worktree', 'core.hooksPath', 'git config core.hooksPath .githooks', 'nothing red'))
               for l in unreleased.splitlines())
