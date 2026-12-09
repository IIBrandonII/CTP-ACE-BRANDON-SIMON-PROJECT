"""Guard source ownership and deterministic browser artifacts."""
import json
import shutil
from pathlib import Path

import pytest

from scripts import build_web

ROOT = Path(__file__).resolve().parents[1]


def test_served_bundles_match_all_source_sections():
    for target, content in build_web.assemble().items():
        assert (ROOT / target).read_bytes() == content


def test_generated_preview_and_bundles_are_current():
    assert build_web.build(check=True) == 0


@pytest.fixture
def frontend_copy(tmp_path):
    shutil.copytree(ROOT / 'frontend', tmp_path / 'frontend')
    return tmp_path


@pytest.mark.parametrize('defect', ['duplicate', 'missing', 'escape', 'unlisted', 'wrong_suffix'])
def test_manifest_rejects_invalid_section_inventory(frontend_copy, defect):
    path = frontend_copy / 'frontend/bundles.json'
    manifest = json.loads(path.read_text())
    parts = manifest['web/assets/app.js']
    if defect == 'duplicate':
        parts.append(parts[0])
    elif defect == 'missing':
        parts.pop()
    elif defect == 'escape':
        parts.append('../outside.js')
    elif defect == 'unlisted':
        (frontend_copy / 'frontend/js/extra.js').write_text('// not registered')
    else:
        parts.append('theme/tokens.css')
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        build_web.assemble(frontend_copy)


def test_build_check_rejects_stale_served_asset(tmp_path, monkeypatch):
    shutil.copytree(ROOT / 'frontend', tmp_path / 'frontend')
    for target in build_web.TARGETS:
        path = tmp_path / target
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / target, path)
    stale = tmp_path / 'web/assets/app.js'
    stale.write_bytes(stale.read_bytes() + b'\n// stale output\n')
    before = stale.read_bytes()
    monkeypatch.setattr(build_web, 'ROOT', tmp_path)
    assert build_web.assemble(tmp_path) == build_web.assemble(ROOT)
    assert build_web.build(check=True) == 1
    assert stale.read_bytes() == before
