"""Distribution checks run before dependency installation."""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
import pytest
from scripts.verify_release import verify

ROOT=Path(__file__).resolve().parents[1]

@pytest.fixture
def distribution(tmp_path):
    (tmp_path/'artifacts').mkdir()
    (tmp_path/'sample.txt').write_text('scholytics')
    records={'sample.txt':hashlib.sha256(b'scholytics').hexdigest()}
    (tmp_path/'artifacts/SHA256.json').write_text(json.dumps(records))
    return tmp_path


def test_release_integrity(distribution):
    assert verify(distribution)==1

@pytest.mark.parametrize('defect',['modified','missing','escape','duplicate','symlink'])
def test_release_rejects_damage(distribution,defect):
    manifest=distribution/'artifacts/SHA256.json'
    if defect=='modified':(distribution/'sample.txt').write_text('changed')
    elif defect=='missing':(distribution/'sample.txt').unlink()
    elif defect=='escape':manifest.write_text(json.dumps({'../sample.txt':'0'*64}))
    elif defect=='duplicate':manifest.write_text('{"sample.txt":"'+('0'*64)+'","sample.txt":"'+('0'*64)+'"}')
    else:
        (distribution/'sample.txt').unlink()
        try:(distribution/'sample.txt').symlink_to(manifest)
        except (OSError,NotImplementedError):pytest.skip('Symbolic links unavailable')
    with pytest.raises(ValueError):verify(distribution)


def test_share_url_pure_contract():
    node=shutil.which('node')
    if not node:pytest.skip('Optional Node runtime unavailable')
    js=(ROOT/'frontend/js/features/family-decisions.js').read_text()
    code='globalThis.document={addEventListener(){}};\n'+js+'''
const assert=(ok)=>{if(!ok)throw Error('Contract failed');};
assert(comparisonLink(new URL('https://example.org/?q=private'),['01M015','01M019'])==='https://example.org/#compare/shared/evidence/01M015,01M019');
assert(comparisonLink(new URL('file:///tmp/preview.html'),['01M015','01M019'])===null);
assert(sharedComparisonIds('#compare/shared/evidence/01M015,01M015')===null);
assert(sharedComparisonIds('#compare/shared/research/01M015,01M019')===null);
assert(sharedComparisonIds('#compare/shared/evidence/01M015,<script>')===null);
assert(comparisonLink(new URL('https://example.org/compare?q=private'),['01M015','01M019'])==='https://example.org/compare#compare/shared/evidence/01M015,01M019');
'''
    subprocess.run([node,'--input-type=module','-e',code],check=True)
