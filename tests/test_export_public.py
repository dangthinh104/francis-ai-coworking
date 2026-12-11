"""tools/export_public.py: the public copy names no project and no private repository."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
EXPORT = ROOT / 'tools' / 'export_public.py'


@pytest.mark.private
def test_the_public_copy_holds_no_forbidden_word(tmp_path):
    out = tmp_path / 'pub'
    run = subprocess.run([sys.executable, str(EXPORT), str(out)], capture_output=True, text=True, encoding='utf-8')
    assert run.returncode == 0, run.stdout + run.stderr
    assert '0 forbidden word(s) left' in run.stdout
    assert (out / 'LICENSE').is_file() and (out / 'README.md').is_file()
    assert (out / 'SECURITY.md').is_file() and (out / 'CONTRIBUTING.md').is_file()
    assert not (out / 'specs').exists() and not (out / 'evals').exists()
    version = json.loads((out / 'plugins/francis-kit/.claude-plugin/plugin.json').read_text(encoding='utf-8'))['version']
    changelog = (out / 'CHANGELOG.md').read_text(encoding='utf-8')
    assert f'\n## {version}\n' in changelog, 'the public CHANGELOG has a heading for the plugin version'
    gate = (out / 'plugins/francis-kit/skills/kit-init/templates/common/kit-gate.yml').read_text(encoding='utf-8')
    assert 'repository: dangthinh104/francis-ai-coworking' in gate
    assert 'KIT_READ_TOKEN' not in gate and 'secrets.' not in gate
    for skill in ('kit-init', 'kit-adopt'):
        assert 'KIT_READ_TOKEN' not in (out / f'plugins/francis-kit/skills/{skill}/SKILL.md').read_text(encoding='utf-8')
    assert 'pytest_collection_modifyitems' in (out / 'tests' / 'conftest.py').read_text(encoding='utf-8')
    assert 'the secret' not in (out / 'plugins/francis-kit/skills/kit-init/SKILL.md').read_text(encoding='utf-8')


@pytest.mark.private
def test_every_readme_section_the_public_copy_names_is_in_its_readme(tmp_path):
    """A skill or a test that says 'see README, "<section>"' must find that section in the public README."""
    out = tmp_path / 'pub'
    assert subprocess.run([sys.executable, str(EXPORT), str(out)], capture_output=True).returncode == 0
    headings = {l.lstrip('#').strip() for l in (out / 'README.md').read_text(encoding='utf-8').splitlines()
                if l.startswith('#')}
    named = set()
    for p in list((out / 'plugins').rglob('*.md')) + list((out / 'tests').rglob('*.py')):
        named |= set(re.findall(r'README(?:\.md)?[,"\s]+"([A-Z][^"]+)"', p.read_text(encoding='utf-8')))
    assert named and named <= headings, sorted(named - headings)


@pytest.mark.private
def test_the_export_refuses_a_directory_that_is_not_empty(tmp_path):
    (tmp_path / 'x').write_text('x', encoding='utf-8')
    run = subprocess.run([sys.executable, str(EXPORT), str(tmp_path)], capture_output=True, text=True, encoding='utf-8')
    assert run.returncode == 2 and 'not empty' in run.stdout


def load_export():
    import importlib.util
    spec = importlib.util.spec_from_file_location('export_public', EXPORT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.private
def test_a_rendered_page_is_copied_byte_for_byte_and_its_base64_is_not_scanned(tmp_path):
    """Archify's HTML holds long base64 runs: a forbidden word in one is chance, not a leak, and a rename would
    break the gzip it encodes."""
    export = load_export()
    blob = 'A' * 150 + 'xORDERSx' + 'B' * 150
    page = tmp_path / 'members.html'
    page.write_bytes(f'<script>{blob}</script>\r\n<p>francis-ai-coworking orders</p>\n'.encode('utf-8'))
    out = tmp_path / 'out'
    assert export.copy_file('tests/fixtures/036/pages/C/members.html', page, out / 'members.html') is None
    assert (out / 'members.html').read_bytes() == page.read_bytes()
    assert export.copy_file('tests/fixtures/039/pages/C/members.html', page, out / 'later.html') is None
    assert (out / 'later.html').read_bytes() == page.read_bytes()
    (out / 'later.html').unlink()
    (out / 'members.html').write_text(f'<script>{blob}</script>\n', encoding='utf-8')
    assert export.forbidden_hits(out) == []
    (out / 'plain.txt').write_text('the orders service\n', encoding='utf-8')
    assert [h.split(':')[0] for h in export.forbidden_hits(out)] == ['plain.txt']
