"""Public evidence profiles never disclose family state or research scores."""
import shutil
import subprocess
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect
from app.main import app
from test_scholytics import browser, mount
ROOT=Path(__file__).resolve().parents[1]

def test_public_profile_url_contract():
    node=shutil.which('node')
    if not node: pytest.skip('Optional Node runtime unavailable')
    js=(ROOT/'frontend/js/features/family-decisions.js').read_text()
    code='globalThis.document={addEventListener(){}};\n'+js+'''
const assert=(x)=>{if(!x)throw Error('Profile contract failed');};
assert(publicProfileLink(new URL('https://example.org/path?q=private#compass'),'01M015')==='https://example.org/path#map/school/01M015');
assert(publicProfileLink(new URL('file:///tmp/preview.html'),'01M015')===null);
assert(publicProfileId('#map/school/01M015')==='01M015');
for(const hash of ['#map/school/','#map/school/../abc','#map/school/a?private=1','#map/school/a/b','#map/school/%3Cscript%3E'])assert(publicProfileId(hash)===null);
'''
    subprocess.run([node,'--input-type=module','-e',code],check=True)

@pytest.mark.parametrize('width,height',[(390,844),(1440,900)])
def test_public_profile_download(browser,monkeypatch,width,height):
    monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
    with TestClient(app) as c:
        school=c.get('/api/schools?sort=name&limit=1').json()['schools'][0]
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce',accept_downloads=True)
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,c)
            p.evaluate('(id)=>location.hash="map/school/"+id',school['id'])
            expect(p.locator('#detail-title')).to_have_text(school['name'])
            expect(p.locator('#download-school-evidence')).to_be_visible()
            with p.expect_download() as info:
                p.locator('#download-school-evidence').click()
            text=Path(info.value.path()).read_text()
            assert school['name'] in text and school['id'] in text
            assert 'Missing means unknown, not zero' in text
            assert 'evidence measures reported' in text
            assert 'Child pedestrian injuries / deaths' in text and 'Guardian agreement' in text
            assert 'exploratory index' not in text and 'DEMO-01' not in text
            expect(p.locator('#school-profile-status')).to_contain_text('downloaded')
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors,errors
        finally:p.close()

def test_public_profile_rejects_research_mode(browser,monkeypatch):
    monkeypatch.setenv('SCHOLYTICS_MODE','research')
    with TestClient(app) as c:
        school=c.get('/api/schools?sort=name&limit=1').json()['schools'][0]
        p=browser.new_page(reduced_motion='reduce')
        try:
            mount(p,c)
            p.evaluate('(id)=>location.hash="map/school/"+id',school['id'])
            expect(p.locator('#toast')).to_contain_text('evidence mode required')
            assert not p.locator('#download-school-evidence').count()
        finally:p.close()

@pytest.mark.parametrize('width,height',[(390,844),(1440,900)])
def test_reduced_motion_navigation_state(browser,monkeypatch,width,height):
    monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
    with TestClient(app) as c:
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,c)
            p.mouse.move(1,1)
            selector = '.mobile-dock' if width<=1150 else 'header nav'
            nav=p.locator(selector)
            assert nav.is_visible()
            states=nav.locator('a').evaluate_all('els=>els.map(e=>[e.getAttribute("aria-current"),getComputedStyle(e).color,getComputedStyle(e).borderBottomColor])')
            assert len(states)==4 and sum(v=='page' for v,_,_ in states)==1
            active=next(color for v,color,_ in states if v=='page')
            assert active=='rgb(64, 203, 231)' and all(color!=active for v,color,_ in states if v!='page'),states
            if width>1150:
                assert all(border==('rgb(64, 203, 231)' if v=='page' else 'rgba(0, 0, 0, 0)') for v,_,border in states),states
            else:
                assert nav.locator('a').first.evaluate("e=>getComputedStyle(e).transitionDuration==='0s'")
        finally:p.close()
