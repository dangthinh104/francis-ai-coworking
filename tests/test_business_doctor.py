"""Spec 036: the doctor's rule S21 (the business document), which never fails a project."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import business_fixture as bf
from test_business_doc import MEMBERS, b, b_template, change_first_line, edit, save, unparseable  # noqa: F401
from test_kit_gate import gate
from test_standard import DOCTOR, run

KIT = Path(__file__).resolve().parent.parent / 'plugins' / 'francis-kit'
STANDARD = KIT / 'STANDARD.md'
SUMMARY = re.compile(r'^summary: (\d+) pass, (\d+) gap, (\d+) debt, (\d+) skipped(?:, (\d+) notes?)?$', re.M)


def doctor(repo, script=DOCTOR):
    return run(script, '--repo', repo)


def counts(result):
    """(pass, gap, debt, skipped, notes) of the summary line."""
    (found,) = SUMMARY.findall(result.stdout)
    return tuple(int(n or 0) for n in found)


def s21(result):
    return [l.strip() for l in result.stdout.splitlines() if l.split()[1:2] == ['S21']]


def removed(repo):
    """The same repository with docs/business removed and committed."""
    shutil.rmtree(repo / 'docs' / 'business')
    save(repo, 'no business document')
    return repo


def copy(repo, tmp_path, name):
    target = tmp_path / name
    shutil.copytree(repo, target)
    return target


def shallow(repo, tmp_path, name, depth):
    target = tmp_path / name
    subprocess.run(['git', 'clone', '-q', '--depth', str(depth), repo.resolve().as_uri(), str(target)], check=True,
                   capture_output=True)
    return target


def test_sc011_pass_counts_one_more_pass(b, tmp_path):
    with_doc, without = doctor(b), doctor(removed(copy(b, tmp_path, 'none')))
    assert with_doc.returncode == without.returncode == 0, with_doc.stdout + with_doc.stderr
    assert s21(with_doc) == ['PASS S21 (the business document)'], with_doc.stdout
    assert s21(without)[0].startswith('SKIP S21 (the business document): ')
    p, g, d, s, n = counts(without)
    assert counts(with_doc) == (p + 1, g, d, s - 1, n)


def test_sc011_stale_is_a_note_and_the_gate_still_passes(b, tmp_path):
    without = counts(doctor(removed(copy(b, tmp_path, 'none'))))
    change_first_line(b)
    save(b)
    stale = doctor(b)
    assert stale.returncode == 0, stale.stdout + stale.stderr
    lines = stale.stdout.splitlines()
    at = next(i for i, l in enumerate(lines) if l.strip().startswith('STALE S21 (the business document)'))
    below = '\n'.join(lines[at + 1:at + 4])
    assert f'{MEMBERS}: lost: ' in below and 'business_check.py --root' in below, stale.stdout
    assert not any(l.strip().startswith('GAP') and 'S21' in l for l in lines)
    p, g, d, s, n = without
    assert counts(stale) == (p, g, d, s - 1, n + 1)
    verdict = gate(b)
    assert verdict.code == 0 and verdict.verdict.startswith('kit-gate: passed: '), '\n'.join(verdict.lines)


def test_sc011_standard_holds_the_row_and_the_layout_line():
    text = STANDARD.read_text(encoding='utf-8')
    (row,) = re.findall(r'^\| S21 \|.*$', text, re.M)
    assert 'STALE' in row and 'never counts as a gap' in row and 'no deviation' in row
    layout = text[text.index('## Layout'):]
    layout = layout[:layout.index('\n## ', 1)]
    assert 'docs/business/' in layout


def test_sc011_no_doctor_case_of_the_corpus_has_a_business_document():
    tests = Path(__file__).resolve().parent
    assert not any((tests / 'fixtures').rglob('docs/business')) or all(
        p.is_relative_to(tests / 'fixtures' / '036') or p.is_relative_to(tests / 'fixtures' / '039')
        for p in (tests / 'fixtures').rglob('docs/business'))


def crashing_doctor(tmp_path):
    """A copy of the plugin whose check raises an error it does not catch."""
    copied = tmp_path / 'kit'
    shutil.copytree(KIT, copied, ignore=shutil.ignore_patterns('__pycache__'))
    check = copied / 'skills' / 'business-doc' / 'scripts' / 'business_check.py'
    edit(check, lambda t: t.replace('\ndef _main(', '\ndef _main(argv=None):\n    raise RuntimeError("not foreseen")\n\n\n'
                                    'def _unused(', 1))
    return copied / 'skills' / 'kit-init' / 'scripts' / 'kit_doctor.py'


def import_crashing_doctor(tmp_path):
    """A copy of the plugin whose check fails while it imports what it reads with."""
    copied = tmp_path / 'kit'
    shutil.copytree(KIT, copied, ignore=shutil.ignore_patterns('__pycache__'))
    edit(copied / 'skills' / 'business-doc' / 'scripts' / 'in_force.py',
         lambda t: t.replace('\nimport argparse', '\nraise RuntimeError("not foreseen")\nimport argparse', 1))
    return copied / 'skills' / 'kit-init' / 'scripts' / 'kit_doctor.py'


@pytest.mark.parametrize('case', ['no docs/business', 'unparseable', 'shallow without P', 'crash', 'import crash'])
def test_sc012_skip_leaves_the_exit_status_and_the_summary_as_without_the_document(b, tmp_path, case):
    script = DOCTOR
    if case == 'no docs/business':
        repo = removed(b)
    elif case == 'unparseable':
        repo = b
        edit(repo / MEMBERS, unparseable)
        save(repo)
    elif case == 'shallow without P':
        repo = shallow(b, tmp_path, 'clone', 1)
    elif case == 'crash':
        repo, script = b, crashing_doctor(tmp_path)
    else:
        repo, script = b, import_crashing_doctor(tmp_path)
    found = doctor(repo, script)
    line = s21(found)
    assert len(line) == 1 and line[0].startswith('SKIP S21 (the business document): ') and len(line[0]) > 40, found.stdout
    if 'crash' in case:
        assert 'RuntimeError: not foreseen' in line[0] and 'Traceback' not in line[0], line
    if case != 'no docs/business':
        without = doctor(removed(copy(repo, tmp_path, 'none')), script)
        assert found.returncode == without.returncode and counts(found) == counts(without)


def test_sc012_a_shallow_clone_that_holds_p_is_judged(b, tmp_path):
    clone = shallow(b, tmp_path, 'clone', 3)
    assert bf.COMMITS['P'] in bf.git(clone, 'log', '--format=%H')
    assert s21(doctor(clone)) == ['PASS S21 (the business document)']
