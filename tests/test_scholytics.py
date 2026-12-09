"""Scholytics — Complete automated verification suite.

Run: python -m pytest -q
Run a section: python -m pytest -q tests/test_scholytics.py::TestScoring

All original test assertions and parametrized cases are retained. Classes
replace the previous modules as fixture boundaries. Test configuration and
fixture data are self-contained; no other files in tests/ are required.
"""

# CONTENTS
# 00  Imports, settings and shared fixtures
# 01  API contracts and basic scoring (TestApi)
# 02  Backend filtering, security and API validation (TestBackend)
# 03  Research layouts and comparison evidence (TestResearchLayouts)
# 04  Source catalog and dataset validation (TestDataset)
# 05  Download safeguards (TestDownload)
# 06  Responsive editorial page layouts (TestEditorialLayouts)
# 07  Family journey and navigation (TestFamilyJourney)
# 08  Search punctuation and offline preview (TestSearchAndPreview)
# 09  Cinematic page coverage and motion (TestCinematicLayouts)
# 10  Research modes, school discovery and address search (TestSchoolDiscovery)
# 11  Private-school geometry and dependency-free import (TestPrivateGeometry)
# 12  Scoring calculations and boundaries (TestScoring)
# 13  Spatial evidence calculations (TestSpatial)
# 14  Launcher startup and shutdown (TestStartup)
# 15  Browser accessibility, responsive layouts and interactions (TestBrowserUI)
# 16  Pagination, map preview and evidence sections (TestMapAndPagination)
# 17  Readiness, inventory, backups and source registration (TestInventoryAndReadiness)
# 18  Pipeline, browser assets and compact layout (TestPipelineAndAssets)
# 19  Map tiles, shortlist and data migration (TestMapAndMigration)
# 20  Bootstrap, publisher links and acquisition paging (TestBootstrapAndAcquisition)
# 21  Real-data catalog, evidence and map layers (TestRealData)

#region 00 | Imports, settings and shared fixtures
import base64
import hashlib
import importlib
import json
import math
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect
from playwright.sync_api import sync_playwright

from app import inventory
from app import research_store
from app import store
from app.main import app
from app.scoring import WEIGHTS
from app.scoring import band
from app.scoring import distance_m
from app.scoring import score
from scripts import data as download
from scripts import data as pipeline
from scripts.operations import backup
from scripts.operations import launch
from scripts.preview import build
from scripts.research import PolygonCoverage
from scripts.operations import FOLDERS
from scripts.operations import migrate
from scripts.data import resolve_report
from scripts.data import register
from scripts.research import compute

# Project paths and test expectations.
ROOT=Path(__file__).resolve().parents[1]
SOURCES=json.loads((ROOT/'data/sources.json').read_text(encoding='utf-8'))
# One canonical launcher; fail if it is missing.
LAUNCHERS = ('scholytics.py',)
PRIMARY_LAUNCHER = LAUNCHERS[0]

@pytest.fixture
def launcher():
    return importlib.import_module('scholytics')

# Synthetic acquisition receipt; preserved verbatim from the original fixture.
ACQUISITION_MANIFEST = '''{
  "school_locations": {
    "status": "manual download required",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "collisions": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "persons": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "cafeteria": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "air": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "districts": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "elementary_zones": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "middle_zones": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "zip_areas": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "neighborhoods": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "ssec": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "survey": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "enrollment": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "directory": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "quality": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  },
  "sca": {
    "status": "download failed",
    "error": "Synthetic test fixture; no network acquisition"
  }
}
'''

RESEARCH_READY={'home':'#featured-schools .featured-school','map':'.school','compare':'.picker-option','method':'#source-summary'}
SHELL = [[0,0],[10,0],[10,10],[0,10],[0,0]]
HOLE = [[3,3],[7,3],[7,7],[3,7],[3,3]]
OTHER = [[20,20],[24,20],[24,24],[20,24],[20,20]]
SIZES=[(320,780),(390,844),(768,1024),(1024,800),(1440,1000)]
ROUTES=['home','map','compare','method']
DEMO_READY={'home':'.hero-photo','map':'.school','compare':'table','method':'#source-summary'}

@pytest.fixture(scope="session", autouse=True)
def isolated_test_environment():
    """Isolate raw acquisitions and restore the original environment after tests."""
    with tempfile.TemporaryDirectory(prefix="scholytics-test-raw-") as raw:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("SCHOLYTICS_RAW_DIR", raw)
            # scripts.data captures RAW at import time; patch it as well.
            patch.setattr(download, "RAW", Path(raw))
            (ROOT / "artifacts" / "qa" / "screenshots").mkdir(parents=True, exist_ok=True)
            yield


@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'demo.db'));monkeypatch.setenv('SCHOLYTICS_MODE','demo')
    with TestClient(app) as c:yield c


@pytest.fixture(scope='class')
def editorial_client():
    with pytest.MonkeyPatch.context() as m:
        m.setenv('SCHOLYTICS_MODE','research')
        with TestClient(app) as c:
            yield c


@pytest.fixture(params=['research','evidence'])
def real(request,monkeypatch):
    monkeypatch.setenv('SCHOLYTICS_MODE',request.param)
    with TestClient(app) as c:yield c,request.param


def unused_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


@pytest.fixture(scope='class')
def api_client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as m:
        m.setenv('SCHOLYTICS_MODE','demo');m.setenv('SCHOLYTICS_DB',str(tmp_path_factory.mktemp('ui')/'demo.db'))
        with TestClient(app) as c:yield c


@pytest.fixture(scope='class')
def browser():
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or shutil.which('chromium'),args=['--no-sandbox']);yield b;b.close()


def click_header_link(page, selector):
    """Open the responsive disclosure menu through its visible control before navigation."""
    link=page.locator(selector)
    toggle=page.locator('.masthead-menu-toggle')
    if toggle.is_visible() and not link.is_visible():
        toggle.click()
        expect(toggle).to_have_attribute('aria-expanded','true')
        expect(link).to_be_visible()
    link.click()
    if toggle.is_visible():
        expect(toggle).to_have_attribute('aria-expanded','false')


def asset_response(client, path, mime=None):
    """Never embed a 404 or another error response as a valid browser asset."""
    response = client.get(path)
    assert response.status_code == 200, f"{path}: HTTP {response.status_code}"
    assert response.content, f"{path}: empty response"
    if mime:
        assert response.headers.get('content-type', '').startswith(mime), path
    return response


def open_compass_from_navigation(page):
    footer_link = page.locator('footer a[href="#compass"]')
    if footer_link.is_visible():
        footer_link.click()
    else:
        if not page.locator('main a[href="#compass"]').count():
            click_header_link(page, 'header nav a[href="#home"]')
        page.locator('main a[href="#compass"]').first.click()


def mount(page,client,*,online_tiles=False):
    def get(source,path):
        r=client.get(path);return {'status':r.status_code,'body':r.text}
    page.expose_binding('serverGet',get)
    page.evaluate('''()=>{const memory={'scholytics-compare':'["DEMO-01","DEMO-02"]'};Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>memory[k]??null,setItem:(k,v)=>memory[k]=v}});window.fetch=async path=>{const r=await window.serverGet(path);return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>JSON.parse(r.body)}}}''')
    html=asset_response(client, '/', 'text/html').text
    # External font provider is tested as configuration, not fetched by offline browser QA.
    html=re.sub(r'<link\b[^>]*data-typography-provider[^>]*>', '', html)
    css=asset_response(client, '/theme/scholytics.css', 'text/css').text
    logo=asset_response(client, '/assets/scholytics.svg', 'image/svg+xml').content
    logo_uri='data:image/svg+xml;base64,'+base64.b64encode(logo).decode()
    html=html.replace('<link rel="stylesheet" href="/theme/scholytics.css">','<style>'+css+'</style>').replace('<script type="module" src="/assets/app.js"></script>','')
    assert '/assets/scholytics.svg' in html, 'Website markup must reference the Scholytics logo'
    html=html.replace('/assets/scholytics.svg',logo_uri)
    page.set_content(html)
    js=asset_response(client, '/assets/app.js').text.replace('/assets/scholytics.svg',logo_uri)
    for filename in ('learning-hero.jpg','city-learning.jpg','comparison-family.jpg','research-city.jpg'):
        photo=asset_response(client, '/assets/'+filename, 'image/jpeg').content
        assert photo.startswith(b'\xff\xd8'), filename
        js=js.replace('/assets/'+filename,'data:image/jpeg;base64,'+base64.b64encode(photo).decode())
    if online_tiles:js=js.replace("const streetEnabled=/^https?:$/.test(location.protocol);","const streetEnabled=true;")
    page.add_script_tag(content=js,type='module');expect(page.locator('h1')).to_be_visible(timeout=10000)


@pytest.fixture(scope='class',params=[(w,h,r) for w,h in SIZES for r in ROUTES],ids=[f'{w}x{h}-{r}' for w,h in SIZES for r in ROUTES])
def screen(request,browser,api_client):
    w,h,route=request.param;p=browser.new_page(viewport={'width':w,'height':h},reduced_motion='reduce');errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    mount(p,api_client)
    if route!='home':click_header_link(p, f'nav a[href="#{route}"]')
    expect(p.locator(DEMO_READY[route]).first).to_be_visible(timeout=10000)
    p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'qa-{w}-{route}.png'),full_page=True)
    yield p,route,errors
    p.close()


@pytest.fixture
def migration_projects(tmp_path):
    old=tmp_path/'old';new=tmp_path/'new'
    for project in (old,new):
        for folder in FOLDERS:(project/'data'/folder).mkdir(parents=True)
    file=old/'data/row-data/cafeteria.jsonl';file.write_text('{"sample":true}\n');digest=hashlib.sha256(file.read_bytes()).hexdigest();(old/'data/row-data/manifest.json').write_text(json.dumps({'cafeteria':{'status':inventory.DOWNLOADED,'file':file.name,'sha256':digest}}));(new/'data/row-data/manifest.json').write_text('{}');(old/'data/clean-data/clean.json').write_text('{}');(old/'data/analytics-data/research.json').write_text('{}')
    return old,new,file


@pytest.fixture(params=['research','evidence'])
def real_client(request,monkeypatch):
    monkeypatch.setenv('SCHOLYTICS_MODE',request.param)
    with TestClient(app) as c:yield c,request.param


#endregion

#region 01 | API contracts and basic scoring
class TestApi:
    """API contracts and basic scoring."""

    @staticmethod
    @pytest.mark.parametrize('v,expected',[(100,'Lowest measured risk'),(85,'Lowest measured risk'),(84.9,'Lower measured risk'),(70,'Lower measured risk'),(55,'Moderate measured risk'),(40,'Elevated measured risk'),(39.9,'Highest measured risk'),(None,'Insufficient data')])
    def test_bands(v,expected):assert band(v)==expected

    @staticmethod
    @pytest.mark.parametrize('v',[-1,101,float('nan'),True])
    def test_invalid_metric(v):
        with pytest.raises(ValueError):score([v,50,50,50,50,50])

    @staticmethod
    def test_score():
        assert score([100,0,0,0,0,0])==25
        assert score([0,0,0,0,0,0])==0
        assert score([100,100,100,100,100,None]) is None
        assert abs(distance_m(40.7,-74,40.7018,-74)-200)<2

    @staticmethod
    def test_health(client):assert client.get('/api/health').json()=={'status':'ok','mode':'demo','schools':9}

    @staticmethod
    def test_filter_and_sort(client):
        rows=client.get('/api/schools').json()['schools'];assert len(rows)==9 and rows[-1]['score'] is None
        assert [r['score'] for r in rows[:-1]]==sorted([r['score'] for r in rows[:-1]],reverse=True)
        for r in client.get('/api/schools?grade=0&district=15&minimum=80').json()['schools']:assert r['grade_min']==0 and r['district']=='15' and r['score']>=80
        assert client.get('/api/schools?q=11215').json()['total']==2
        assert client.get('/api/schools?q=absent').json()['total']==0
        assert client.get('/api/schools?stem=Robotics').json()['total']>0
        assert client.get('/api/schools?lat=40.669&lon=-73.987&radius=0.01').json()['total']==1

    @staticmethod
    @pytest.mark.parametrize('query',['grade=9','minimum=101','radius=1','limit=0','lat=91&lon=0&radius=1'])
    def test_bad_query(client,query):assert client.get('/api/schools?'+query).status_code==422

    @staticmethod
    @pytest.mark.parametrize('ids,status',[('DEMO-01,DEMO-02',200),('DEMO-01',422),('DEMO-01,DEMO-01',422),('DEMO-01,nope',404),('DEMO-01,DEMO-02,DEMO-03,DEMO-04,DEMO-05',422)])
    def test_compare(client,ids,status):assert client.get('/api/compare',params={'ids':ids}).status_code==status

    @staticmethod
    def test_detail_and_sources(client):
        assert client.get('/api/schools/DEMO-09').json()['score'] is None
        assert client.get('/api/schools/invalid').status_code==404
        assert len(client.get('/api/sources').json()['sources'])==16
        assert 'script-src' in client.get('/').headers['content-security-policy']

    @staticmethod
    def test_live_gate(tmp_path,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_MODE','live');monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'live.db'))
        with TestClient(app) as c:
            assert c.get('/api/health').json()['schools']==0
            row=dict(id='15K999',name='Test only',borough='Brooklyn',district='15',zip='11215',grade_min=0,grade_max=5,lat=40.67,lon=-73.98,metrics=[90]*6,programs={},verified=True,period='2025',source='https://example.org',trend=[])
            with pytest.raises(ValueError):store.replace_live([row])
            row['metrics']=[None]*6;store.replace_live([row]);assert c.get('/api/schools').json()['schools'][0]['score'] is None
            with pytest.raises(ValueError):store.replace_live([row,row])
            assert c.get('/api/health').json()['schools']==1

    @staticmethod
    def test_mode_mismatch(tmp_path,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'mixed.db'));monkeypatch.setenv('SCHOLYTICS_MODE','demo');store.init();monkeypatch.setenv('SCHOLYTICS_MODE','live')
        with pytest.raises(RuntimeError):store.init()

    @staticmethod
    def test_radius_not_rounded_before_filter(client):
        # 0.3 m north of the record, but the requested radius is only 0.1 m.
        assert client.get('/api/schools?lat=40.6690027&lon=-73.987&radius=0.0001').json()['total']==0

    @staticmethod
    def test_scoring_contract(client):
        from app.scoring import WEIGHTS
        assert sum(WEIGHTS)==100
        rows=client.get('/api/schools').json()['schools']
        assert all(len(r['metrics'])==6 for r in rows)
        assert all(r['score']==score(r['metrics']) for r in rows)

#endregion


#region 02 | Backend filtering, security and API validation
class TestBackend:
    """Backend filtering, security and API validation."""

    @staticmethod
    @pytest.mark.parametrize('query', ['grade=-1','grade=9','grade=1.5','grade=abc','minimum=-1','minimum=101','minimum=NaN','minimum=inf','lat=-91&lon=0&radius=1','lat=91&lon=0&radius=1','lat=0&lon=181&radius=1','lat=0&lon=-181&radius=1','lat=0','lon=0','radius=1','lat=0&lon=0','lat=0&lon=0&radius=0','lat=0&lon=0&radius=101','limit=0','limit=3001','limit=1.1','q='+'x'*151,'district='+'1'*11,'borough='+'x'*31,'stem='+'x'*81])
    def test_invalid_filters(client,query):
        assert client.get('/api/schools?'+query).status_code==422

    @staticmethod
    @pytest.mark.parametrize('grade',range(9))
    def test_grade_filter(client,grade):
        data=client.get('/api/schools',params={'grade':grade}).json();assert data['schools']
        assert all(r['grade_min']<=grade<=r['grade_max'] for r in data['schools'])

    @staticmethod
    @pytest.mark.parametrize('threshold',[0,40,55,70,85,100])
    def test_score_filter(client,threshold):
        rows=client.get('/api/schools',params={'minimum':threshold}).json()['schools']
        all_rows=client.get('/api/schools').json()['schools']
        assert rows==[r | {'rank':i+1} for i,r in enumerate([x for x in all_rows if x['score'] is not None and x['score']>=threshold])]

    @staticmethod
    @pytest.mark.parametrize('ids,status',[('DEMO-01,DEMO-02',200),('DEMO-01,DEMO-02,DEMO-03',200),('DEMO-01,DEMO-02,DEMO-03,DEMO-04',200),('DEMO-01,DEMO-02,DEMO-03,DEMO-04,DEMO-05',422),('DEMO-01, DEMO-01',422),('DEMO-01,',422),('DEMO-01,missing',404),('',422)])
    def test_compare_contract(client,ids,status):
        resp=client.get('/api/compare',params={'ids':ids});assert resp.status_code==status
        if status==200:assert [r['id'] for r in resp.json()['schools']]==ids.split(',')

    @staticmethod
    @pytest.mark.parametrize('header,value',[('x-content-type-options','nosniff'),('referrer-policy','strict-origin-when-cross-origin'),('x-frame-options','DENY'),('cache-control','no-store'),('permissions-policy','camera=(), microphone=(), geolocation=()')])
    def test_security_headers(client,header,value):assert client.get('/api/health').headers[header]==value

    @staticmethod
    @pytest.mark.parametrize('q,expected',[('11215',2),(' 11215 ',2),('harbor grove',1),('DEMO-01',1),('missing school',0),('<script>',0)])
    def test_search(client,q,expected):assert client.get('/api/schools',params={'q':q}).json()['total']==expected

    @staticmethod
    @pytest.mark.parametrize('limit',[1,2,4,9,3000])
    def test_limit(client,limit):
        d=client.get('/api/schools',params={'limit':limit}).json();assert d['total']==9 and len(d['schools'])==min(limit,9)

    @staticmethod
    @pytest.mark.parametrize('index',range(1,10))
    def test_details(client,index):
        id=f'DEMO-{index:02d}';r=client.get('/api/schools/'+id).json();assert r['id']==id and len(r['metrics'])==6
        assert r['coverage']==sum(v is not None for v in r['metrics'])

#endregion


#region 03 | Research layouts and comparison evidence
class TestResearchLayouts:
    """Research layouts and comparison evidence."""

    @staticmethod
    @pytest.mark.parametrize('width,height', [(1440,900),(1280,800),(1024,768),(1920,1080),(390,844)])
    def test_full_first_viewport(browser,editorial_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,editorial_client)
            expect(p.locator('.hero-photo')).to_be_visible()
            cover=p.locator('.hero.editorial-cover').bounding_box()
            photo=p.locator('.hero-photo').bounding_box()
            assert cover['y']+cover['height']>=height-1,cover
            assert abs(cover['width']-width)<1 and abs(photo['width']-width)<1
            assert p.locator('#search input').is_enabled()
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('school_id',['28Q139','28Q157','PSS-00925569'])
    def test_detail_only_reported_evidence(browser,editorial_client,school_id):
        s=editorial_client.get('/api/schools/'+school_id).json()
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,editorial_client)
            p.locator('#search input').fill(school_id);p.locator('#search button').click()
            expect(p.locator(f'button.secondary[data-detail="{school_id}"]')).to_be_visible()
            p.locator(f'button.secondary[data-detail="{school_id}"]').click()
            d=p.locator('dialog');expect(d).to_be_visible()
            assert d.locator('.program-grid>div').count()==len(s['program_evidence'])
            assert d.locator('.stem-evidence').count()==int(bool(s['program_evidence']))
            assert d.locator('.evidence-grid>div').count()==s['research']['coverage']
            assert 'Not verified' not in d.inner_text()
            assert 'omitted measures are unknown' in d.inner_text()
            if school_id.startswith('PSS'):
                assert d.locator('.evidence-grid>div').first.locator('strong').inner_text()=='0'
                assert d.locator('.evidence-grid').get_by_text('Coded violations',exact=False).count()==0
                assert d.get_by_text('Admissions and eligibility',exact=True).count()==0
            assert not errors,errors
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('ids,expected_stem',[(('28Q139','28Q174'),[]),(('28Q139','28Q157'),['Algebra I','Robotics','Computer science','LEGO robotics'])])
    def test_comparison_omits_unreported_rows(browser,editorial_client,ids,expected_stem):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
        try:
            mount(p,editorial_client);p.locator('#search input').fill('11374');p.locator('#search button').click();expect(p.locator('.school')).to_have_count(7)
            for i in ids:p.locator(f'.school [data-add="{i}"]').click()
            click_header_link(p, 'header nav a[href="#compare"]');expect(p.locator('table')).to_be_visible()
            table=p.locator('table')
            for program in ['Computer science','Scratch','Python','Robotics','LEGO robotics','Engineering design','Science lab','Environmental science','Advanced mathematics','Algebra I','Game development','STEM club','Science fair','After-school STEM']:
                row=table.locator('th[scope=row]').get_by_text(program,exact=True)
                assert row.count()==int(program in expected_stem),program
            assert table.get_by_text('STEM directory mentions',exact=False).count()==int(bool(expected_stem))
            if expected_stem:assert table.get_by_text('Not reported',exact=True).count()>=len(expected_stem)
            assert table.get_by_text('Local rank',exact=True).count()==0
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('reduced',['reduce','no-preference'])
    def test_subtle_route_motion(browser,editorial_client,reduced):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion=reduced)
        try:
            mount(p,editorial_client)
            p.evaluate('''()=>{window.motionCalls=[];const fn=Element.prototype.animate;Element.prototype.animate=function(frames,options){if(this.id==='main')window.motionCalls.push({frames,options});return fn.call(this,frames,options)}}''')
            click_header_link(p, 'header nav a[href="#map"]');expect(p.locator('#filters')).to_be_visible()
            calls=p.evaluate('window.motionCalls')
            if reduced=='reduce':assert calls==[]
            else:
                assert len(calls)==1 and calls[0]['options']['duration']<=250
                assert all('transform' not in f for f in calls[0]['frames'])
            assert p.locator('footer #status').count()==0
            expect(p.locator('footer a[href="#method"]')).to_be_visible()
        finally:p.close()

#endregion


#region 04 | Source catalog and dataset validation
class TestDataset:
    """Source catalog and dataset validation."""

    @staticmethod
    @pytest.mark.parametrize('src',SOURCES,ids=[s['id'] for s in SOURCES])
    def test_source_catalog_contract(src):
        assert re.fullmatch('[a-z0-9_]+',src['id']) and src['name'] and src['role']
        u=urlparse(src['url']);assert u.scheme=='https' and u.hostname in {'data.cityofnewyork.us','infohub.nyced.org','www.nysed.gov'}
        if src['format']!='manual':assert re.fullmatch('[a-z0-9]{4}-[a-z0-9]{4}',src['dataset']) and src['dataset'] in src['url']
        else:assert all(urlparse(v).scheme=='https' and urlparse(v).hostname=='infohub.nyced.org' for v in src.get('downloads',{}).values())

    @staticmethod
    @pytest.mark.parametrize('src',SOURCES,ids=[s['id'] for s in SOURCES])
    def test_source_manifest_not_false_success(src):
        m=json.loads(ACQUISITION_MANIFEST)[src['id']]
        assert m['status'] in ('download failed','manual download required','downloaded; not normalized or verified')
        if m['status'].startswith('downloaded'):
            entries=[m] if 'file' in m else list(m['files'].values())
            for entry in entries:
                p=ROOT/'data/row-data'/entry['file'];assert p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==entry['sha256']
        else:assert 'sha256' not in m

    @staticmethod
    def test_catalog_unique():assert len({s['id'] for s in SOURCES})==len(SOURCES)==16

    @staticmethod
    @pytest.mark.parametrize('page,expected',[([],1),([1],1),([{'id':1},{'id':2}],1),([{'id':float('nan')}],1),({'bad':'data'},1)])
    def test_reject_invalid_payload(monkeypatch,tmp_path,page,expected):
        monkeypatch.setattr(download,'RAW',tmp_path);monkeypatch.setattr(download,'get',lambda u:[{'n':str(expected)}] if 'count%28%2A%29' in u else page)
        out=download.download({'id':'fixture','format':'json','dataset':'abcd-efgh'});assert out['status']=='download failed' and not list(tmp_path.iterdir())

    @staticmethod
    @pytest.mark.parametrize('src',[{'id':'../escape','format':'json','dataset':'abcd-efgh'},{'id':'test','format':'bad'},{'id':'test','format':'json','dataset':'bad'}])
    def test_reject_bad_config(src):
        with pytest.raises(ValueError):download.download(src)

    @staticmethod
    @pytest.mark.parametrize('age,expected',[('0',1),('17',1),('18',0),('120',0),('-1',0),('unknown',0),('',0)])
    def test_pedestrian_age(age,expected):
        out=compute([{'id':'s','lat':40.7,'lon':-74}], [{'collision_id':'c','latitude':40.7,'longitude':-74}], [{'unique_id':'p','collision_id':'c','person_type':'Pedestrian','person_injury':'Injured','person_age':age}]);assert out['schools'][0]['child_pedestrian_injuries_or_deaths_200m']==expected

    @staticmethod
    @pytest.mark.parametrize('field,value',[('id','DEMO-01'),('verified',False),('source','https://'),('source','http://example.com'),('period',' '),('name',' '),('district','99'),('borough','Other'),('zip','bad'),('grade_min',-1),('grade_max',9),('lat',0),('lon',0),('metrics',[90]*6),('programs',{'Robotics':'available'}),('trend',[90])])
    def test_live_import_rejects_invalid(tmp_path,monkeypatch,field,value):
        monkeypatch.setenv('SCHOLYTICS_MODE','live');monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'live.db'));store.init()
        r=dict(id='15K999',name='Test identity',borough='Brooklyn',district='15',zip='11215',grade_min=0,grade_max=5,lat=40.67,lon=-73.98,metrics=[None]*6,programs={},verified=True,period='2025',source='https://example.org',trend=[]);r[field]=value
        with pytest.raises(ValueError):store.replace_live([r])
        assert store.read()==[]

#endregion


#region 05 | Download safeguards
class TestDownload:
    """Download safeguards."""

    @staticmethod
    def test_count_mismatch_retains_prior(monkeypatch,tmp_path):
        monkeypatch.setattr(download,'RAW',tmp_path)
        dst=tmp_path/'fixture.jsonl';dst.write_text('previous\n')
        def get(url):
            if 'count%28%2A%29' in url:return [{'n':'2'}]
            return [{'id':'1'}]
        monkeypatch.setattr(download,'get',get)
        result=download.download({'id':'fixture','dataset':'abcd-efgh','format':'json'})
        assert result['status']=='download failed' and result['retained_previous']
        assert dst.read_text()=='previous\n'
        assert not list(tmp_path.glob('*.part'))

    @staticmethod
    def test_count_success(monkeypatch,tmp_path):
        monkeypatch.setattr(download,'RAW',tmp_path)
        monkeypatch.setattr(download,'get',lambda url:[{'n':'1'}] if 'count%28%2A%29' in url else [{'id':'1'}])
        result=download.download({'id':'fixture','dataset':'abcd-efgh','format':'json'})
        assert result['publisher_count']==result['records']==1
        assert len(result['sha256'])==64

#endregion


#region 06 | Responsive editorial page layouts
class TestEditorialLayouts:
    """Responsive editorial page layouts."""

    @staticmethod
    @pytest.mark.parametrize('width,height',[(1440,900),(1280,800),(1024,768),(390,844),(320,780)])
    @pytest.mark.parametrize('route',list(RESEARCH_READY))
    def test_editorial_layout(browser,editorial_client,width,height,route):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,editorial_client)
            if route!='home':click_header_link(p, f'nav a[href="#{route}"]')
            expect(p.locator(RESEARCH_READY[route]).first).to_be_visible(timeout=10000)
            if route=='method':expect(p.locator('#research-summary')).to_contain_text('273,484')
            p.evaluate('window.scrollTo(0,0)')
            p.wait_for_function("document.querySelector('header').offsetHeight > 0")
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            # Font bounds apply to visible application HTML; SVG geographic marks and tile labels
            # scale independently with the geographic view, and screen-reader-only text is excluded.
            bad=p.evaluate('''()=>[...document.querySelectorAll('header *,#status,main *,footer *')].filter(e=>!e.closest('svg,[aria-hidden=true],.sr-only')&&e.getClientRects().length&&Array.from(e.childNodes).some(n=>n.nodeType===3&&n.textContent.trim())&&!['OPTION','SCRIPT','STYLE'].includes(e.tagName)).map(e=>[e.textContent.trim().slice(0,40),parseFloat(getComputedStyle(e).fontSize),e.matches('header nav a,header nav #count,.eyebrow,.hero-search-label,.preview-label')?12:13]).filter(x=>x[1]<x[2]||x[1]>96)''')
            assert not bad,bad
            assert p.evaluate("getComputedStyle(document.querySelector('header')).backgroundColor===getComputedStyle(document.querySelector('footer')).backgroundColor")
            assert not any(x in p.locator('body').inner_text() for x in ('→','↗','↓','AI-GENERATED ILLUSTRATION'))
            assert p.locator('.compare-emblem,.scroll-cue,.floating,#back-top').count()==0
            assert p.locator('h1').evaluate("e=>getComputedStyle(e).fontFamily.startsWith('Inter')")
            if width>=1024:
                # Methodology includes the deeper cinematic landing and all research disclosures.
                ratio=p.evaluate('document.documentElement.scrollHeight/innerHeight')
                assert 1<=ratio<=(5 if route=='method' else 3.5),(route,width,height,ratio)
            if route=='map':
                assert p.locator('#results').get_attribute('tabindex')=='0'
                assert p.locator('#results').evaluate('e=>e.scrollHeight>e.clientHeight&&e.clientHeight<900')
            if route=='method':
                p.locator('.source-directory summary').first.click()
                expect(p.locator('#sources .source').first).to_be_visible()
                assert p.locator('#sources').evaluate("e=>getComputedStyle(e).overflowY==='visible'&&e.scrollHeight<=e.clientHeight+1")
            if route=='home':
                assert p.locator('.editorial-photo img').evaluate('e=>e.complete&&e.naturalWidth>0')
                # The cinematic homepage intentionally has no visible photo caption.
                # Keep the image's accessible description and verify the new design.
                photo=p.locator('.editorial-photo img')
                assert (photo.get_attribute('alt') or '').strip()
                expect(p.locator('.editorial-photo figcaption')).not_to_be_visible()
            else:
                assert p.locator('.editorial-heading').evaluate("e=>getComputedStyle(e).backgroundImage.includes('url(')")
            assert not errors,errors
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('width,height',[(1440,900),(1280,800),(1024,768)])
    def test_selected_comparison_compact(browser,editorial_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,editorial_client)
            click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(60)
            p.locator('.school [data-add]').first.click();p.locator('.school [data-add]').nth(1).click()
            click_header_link(p, 'nav a[href="#compare"]');expect(p.locator('table')).to_be_visible()
            assert p.locator('.tablewrap').evaluate('e=>e.scrollHeight>e.clientHeight&&e.clientHeight<=420')
            ratio=p.evaluate('document.documentElement.scrollHeight/innerHeight')
            assert 1.5<=ratio<=3.5,(width,height,ratio)
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('route',['home','method','compare'])
    @pytest.mark.parametrize('width,height',[(1024,768),(1280,800)])
    def test_desktop_font_metric_headroom(browser,editorial_client,route,width,height):
        """Stress wrapping with alternate font metrics, not a claim of macOS emulation."""
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,editorial_client)
            p.add_style_tag(content=":root{--editorial-serif:'DejaVu Serif',Georgia,serif;--editorial-sans:'DejaVu Sans',Arial,sans-serif} body{letter-spacing:.13px}")
            if route=='compare':
                click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(60)
                p.locator('.school [data-add]').first.click();p.locator('.school [data-add]').nth(1).click()
                click_header_link(p, 'nav a[href="#compare"]');expect(p.locator('table')).to_be_visible()
            else:
                if route!='home':click_header_link(p, f'nav a[href="#{route}"]')
                expect(p.locator(RESEARCH_READY[route]).first).to_be_visible(timeout=10000)
                if route=='method':expect(p.locator('#research-summary')).to_contain_text('273,484')
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            ratio=p.evaluate('document.documentElement.scrollHeight/innerHeight')
            assert 1<=ratio<=(5 if route=='method' else 3.5),(route,width,height,ratio)
        finally:p.close()

#endregion


#region 07 | Family journey and navigation
class TestFamilyJourney:
    """Family journey and navigation."""

    @staticmethod
    @pytest.mark.parametrize('route,next_route', [('home','map'),('map','compare'),('compare','method'),('method','home')])
    @pytest.mark.parametrize('width,height', [(1440,900),(390,844)])
    def test_compact_navigation(browser, editorial_client, route, next_route, width, height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        errors=[];p.on('pageerror', lambda e:errors.append(str(e)))
        try:
            mount(p, editorial_client)
            if route!='home': click_header_link(p, f'header nav a[href="#{route}"]')
            expect(p.locator(RESEARCH_READY[route]).first).to_be_visible(timeout=10000)
            assert p.locator('.family-journey,.journey-track,.journey-detail,.footer-bottom').count()==0
            assert p.locator('header + #status').count()==0
            assert p.locator('footer #status').count()==0
            expect(p.locator('#status.sr-only')).to_contain_text('Public safety rankings not approved')
            assert p.locator('footer a[href="#method"]').is_visible() == (width > 1180)
            assert p.locator('.footer-legal, .footer-credits').count() == 0
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            click_header_link(p, f'header nav a[href="#'+next_route+'"]')
            expect(p.locator('header nav [aria-current=page]')).to_have_attribute('href','#'+next_route)
            expect(p.locator(RESEARCH_READY[next_route]).first).to_be_visible(timeout=10000)
            assert p.locator('.family-journey,.footer-bottom').count()==0
            assert not errors,errors
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('filename', ['learning-hero.jpg','city-learning.jpg','comparison-family.jpg','research-city.jpg'])
    def test_story_images_served(editorial_client,filename):
        r=editorial_client.get('/assets/'+filename)
        assert r.status_code==200 and r.headers['content-type'].startswith('image/jpeg')
        assert r.content.startswith(b'\xff\xd8') and len(r.content)<200_000

#endregion


#region 08 | Search punctuation and offline preview
class TestSearchAndPreview:
    """Search punctuation and offline preview."""

    @staticmethod
    @pytest.mark.parametrize('mode', ['demo', 'research', 'evidence'])
    def test_punctuation_is_not_browse_all(mode, monkeypatch, tmp_path):
        monkeypatch.setenv('SCHOLYTICS_MODE', mode)
        monkeypatch.setenv('SCHOLYTICS_DB', str(tmp_path / 'demo.sqlite3'))
        with TestClient(app) as client:
            assert client.get('/api/schools', params={'q':' ', 'limit':1}).json()['total'] > 0
            for query in ('!!!', '---', '.'):
                response = client.get('/api/schools', params={'q':query, 'map_points':True})
                assert response.status_code == 200
                data = response.json()
                assert data['total'] == 0 and data['schools'] == []
                for key in ('related', 'unmapped', 'map_points'):
                    assert not data.get(key)

    @staticmethod
    def test_scholytics_website_branding():
        from html.parser import HTMLParser
        class Branding(HTMLParser):
            def __init__(self):
                super().__init__(); self.logos=[]; self.in_title=False; self.title=''
            def handle_starttag(self, tag, attrs):
                if tag=='title': self.in_title=True
                if tag=='img': self.logos.append(dict(attrs).get('src'))
            def handle_endtag(self, tag):
                if tag=='title': self.in_title=False
            def handle_data(self, data):
                if self.in_title: self.title+=data
        # Static routes do not require a data-mode startup.
        c=TestClient(app)
        try:
            html=asset_response(c, '/', 'text/html').text
            parser=Branding();parser.feed(html)
            assert 'Scholytics' in parser.title
            assert parser.logos.count('/assets/scholytics.svg')>=2
            assert '/assets/ifms-mark.svg' not in html
        finally:c.close()

    @staticmethod
    @pytest.mark.parametrize('status,content,mime', [
        (404, b'Not found', 'application/json'),
        (200, b'', 'image/svg+xml'),
        (200, b'Not an SVG', 'text/html'),
    ])
    def test_asset_response_rejects_invalid_assets(status, content, mime):
        from types import SimpleNamespace
        response = SimpleNamespace(status_code=status, content=content,
                                   headers={'content-type': mime})
        client = SimpleNamespace(get=lambda path: response)
        with pytest.raises(AssertionError, match='/assets/scholytics.svg'):
            asset_response(client, '/assets/scholytics.svg', 'image/svg+xml')

    @staticmethod
    def test_scholytics_logo_served():
        from xml.etree import ElementTree
        c=TestClient(app)
        try:
            r=asset_response(c, '/assets/scholytics.svg', 'image/svg+xml')
            assert ElementTree.fromstring(r.content).tag in ('svg', '{http://www.w3.org/2000/svg}svg')
        finally:c.close()

    @staticmethod
    def test_offline_preview_matches_current_assets(tmp_path):
        target = tmp_path / 'preview.html'
        build(target)
        assert target.read_bytes() == (ROOT / 'artifacts/preview.html').read_bytes()
        assert 'OFFLINE PREVIEW · FICTIONAL DATA' in target.read_text(encoding='utf-8')

#endregion


#region 09 | Cinematic page coverage and motion
class TestCinematicLayouts:
    """Cinematic page coverage and motion."""

    @staticmethod
    @pytest.mark.parametrize('route', ['home','map','compare','method'])
    @pytest.mark.parametrize('width,height', [(1440,900),(390,844)])
    def test_full_width_cover(browser,editorial_client,route,width,height):
        page=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(page,editorial_client)
            if route!='home':click_header_link(page, f'header nav a[href="#{route}"]')
            expect(page.locator(RESEARCH_READY[route]).first).to_be_visible(timeout=10000)
            cover=page.locator('.hero.editorial-cover' if route=='home' else '.editorial-heading')
            rect=cover.bounding_box();assert rect and abs(rect['x'])<1 and abs(rect['width']-width)<1,rect
            assert rect['height']>=175
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert cover.locator('h1').evaluate("e=>getComputedStyle(e).color==='rgb(255, 255, 255)'")
            if route=='home':
                image=cover.locator('.hero-photo');expect(image).to_be_visible()
                assert image.evaluate('e=>e.complete&&e.naturalWidth>=850&&e.naturalHeight>=500')
                photo=image.bounding_box();assert photo and photo['height']>=200 and photo['width']>=width*.6,photo
                assert cover.locator('.editorial-photo').evaluate('e=>e.getBoundingClientRect().height>=200')
                assert page.locator('.home-statistics .hero-facts').is_visible()
                page.locator('#search input').fill('11374');page.locator('#search button').click()
                expect(page.locator('#results')).to_contain_text('7 matching schools',timeout=10000)
            else:
                assert cover.evaluate("e=>getComputedStyle(e).backgroundImage.includes('data:image/jpeg;base64,')")
                if route=='method':
                    # The methodology cover has two distinct navigation actions.
                    expect(cover.locator('[data-scroll="calculator-section"]')).to_be_visible()
                    cover.get_by_role('link',name='View source status',exact=True).click()
                    expect(page.locator('#source-summary')).to_contain_text('16 of 16')
                    expect(page.locator('#source-summary')).to_be_in_viewport()
                elif route=='map':
                    cover.locator('.button').click();expect(page.locator('#compare-picker')).to_be_visible()
                else:
                    # Comparison has no redundant cover navigation; use the persistent masthead.
                    expect(cover.locator('.compare-hero-actions')).to_have_count(0)
                    expect(cover.get_by_role('link',name='Explore map',exact=True)).to_have_count(0)
                    expect(cover.get_by_role('link',name='Understand the methodology',exact=False)).to_have_count(0)
                    click_header_link(page, 'header nav a[href="#map"]')
                    expect(page.locator('#filters')).to_be_visible()
            assert not errors,errors
        finally:page.close()

    @staticmethod
    @pytest.mark.parametrize('reduced',['reduce','no-preference'])
    def test_cover_motion_preference(browser,editorial_client,reduced):
        page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion=reduced)
        try:
            mount(page,editorial_client)
            image=page.locator('.hero-photo');expect(image).to_be_visible()
            name=image.evaluate('e=>getComputedStyle(e).animationName')
            assert name==('none' if reduced=='reduce' else 'cover-settle'),name
            assert page.locator('#search input').is_enabled()
        finally:page.close()

#endregion


#region 10 | Research modes, school discovery and address search
class TestSchoolDiscovery:
    """Research modes, school discovery and address search."""

    @staticmethod
    def test_rego_park_exact_zip(real):
        c,mode=real;d=c.get('/api/schools',params={'q':'11374','map_points':'true'}).json()
        assert d['total']==7 and d['sector_counts']=={'public':5,'charter':1,'private':1}
        assert {s['id'] for s in d['schools']}=={'28Q139','28Q157','28Q174','28Q175','28Q206','84Q387','PSS-00925569'}
        assert len(d['map_points'])==7 and all(s['zip']=='11374' for s in d['schools'])
        assert len(d['related'])==1 and d['related'][0]['grade_label']=='3-K / Pre-K'
        assert next(s for s in d['schools'] if s['id']=='28Q157')['grade_max']==9
        assert next(s for s in d['schools'] if s['id']=='84Q387')['address']=='97-29 64 Road'
        indices=[s['display_index'] for s in d['schools']];nums=[x for x in indices if x is not None]
        assert nums==sorted(nums,reverse=True) and all(x is None for x in indices[len(nums):])
        if mode=='research':
            assert next(s for s in d['schools'] if s['id']=='PSS-00925569')['display_index'] is None
        else:
            assert d['sort']=='name' and all(x is None for x in indices)
            assert [s['name'].casefold() for s in d['schools']]==sorted(s['name'].casefold() for s in d['schools'])
            assert all('research' not in s and 'research_rank' not in s for s in d['schools'])
            assert all('research_index' not in p for p in d['map_points'])
            assert c.get('/api/schools?sort=research').status_code==422

    @staticmethod
    @pytest.mark.parametrize('sector,n',[('public',5),('charter',1),('private',1)])
    def test_school_type_filter(real,sector,n):
        c,_=real;d=c.get('/api/schools',params={'q':'11374','sector':sector,'map_points':'true'}).json();assert d['total']==n;assert all(x['sector']==sector for x in d['schools']);assert not d['related']

    @staticmethod
    @pytest.mark.parametrize('measure',['traffic','child','incidents','cafeteria','air','survey','name'])
    def test_measure_sort(real,measure):
        c,_=real;d=c.get('/api/schools',params={'q':'11374','sort':measure,'map_points':'true'}).json();v=[s['display_index'] for s in d['schools']];nums=[x for x in v if x is not None];assert nums==sorted(nums,reverse=True) and all(x is None for x in v[len(nums):]);assert all(0<=x<=100 for x in nums)
        if measure=='traffic':assert len(nums)==7
        if measure=='name':assert len(nums)==0

    @staticmethod
    def test_address_normalization(real):
        c,_=real;d=c.get('/api/schools',params={'q':'97-29 64th Rd'}).json();assert [s['id'] for s in d['schools']]==['84Q387']

    @staticmethod
    def test_unmapped_records_not_scored(real):
        c,_=real;d=c.get('/api/schools?map_points=true').json();assert len(d['unmapped'])==42;assert not ({r['id'] for r in d['unmapped']}&{r['id'] for r in d['map_points']});assert all('score' not in r and 'lat' not in r for r in d['unmapped'])

    @staticmethod
    def test_grid_integrity(real):
        c,_=real;g=c.get('/assets/layers/traffic_grid.geojson').json();assert len(g['features'])>1000
        assert sum(f['properties']['crashes'] for f in g['features'])==273484-17851
        for f in g['features']:
            n=f['properties']['crashes'];assert f['properties']['band']==(0 if n<5 else 1 if n<15 else 2 if n<30 else 3 if n<60 else 4)
        z=c.get('/assets/layers/zip_code_boundaries.geojson').json();assert any(f['properties']['zip']=='11374' for f in z['features'])

    @staticmethod
    def test_valence_cafeteria(real):
        c,_=real;s=c.get('/api/schools/84Q387').json();ca=s['evidence']['cafeteria'];assert ca is not None and 'Valance' in ca['scope'] and ca['shared_lot_catalog_schools'] is None

    @staticmethod
    def test_no_public_composites(real):
        c,mode=real;data=c.get('/api/schools?limit=100&map_points=true').json();assert not c.get('/api/readiness').json()['public_rankings_ready'];assert all(s['score'] is None and s['rank'] is None for s in data['schools'])
        if mode=='evidence':assert all('research_index' not in r for r in data['map_points'])

    @staticmethod
    @pytest.mark.parametrize('width,height',[(1440,900),(390,844)])
    def test_zip_map_workflow(real,browser,width,height):
        c,mode=real;p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce');errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,c);assert p.locator('.scroll-cue,.floating,#back-top,.distance-filter').count()==0;assert p.locator('#count').is_hidden();assert 'Scholytics' in p.title();assert p.locator('.footer-grid').count()==1
            p.locator('#search input').fill('11374');p.locator('#search button').click();expect(p.locator('.school')).to_have_count(7);expect(p.locator('.zip-outline')).to_be_visible();expect(p.locator('.related-marker')).to_have_count(1);assert p.locator('.school .index-badge').count()==(7 if mode=='research' else 0)
            expect(p.locator('#results')).to_contain_text('Related early-childhood option');assert p.locator('[name=sector]').count()==1;assert p.locator('.marker:not(.cluster)').count()==7
            p.locator('#layer-select').select_option('traffic_grid.geojson');expect(p.locator('.crash-grid')).to_be_visible();expect(p.locator('#grid-legend')).to_be_visible()
            p.locator('#measure-select').select_option('traffic');expect(p.locator('#results')).to_contain_text('Descending observed-measure index');assert len(set(p.locator('.marker circle').evaluate_all('(els)=>els.map(e=>e.getAttribute("fill"))')))>=3
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'scholytics-{mode}-{width}-11374.png'),full_page=False)
            p.locator('[name=sector]').select_option('charter');p.locator('#filters button').first.click();expect(p.locator('.school')).to_have_count(1);expect(p.locator('#results')).to_contain_text('Valence');assert not errors,errors
            assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('consent,code',[(False,422),(True,200)])
    def test_geocode_explicit_consent(real,monkeypatch,consent,code):
        from app import geocode
        c,_=real;calls=[]
        def fake(address):calls.append(address);return [{'label':'Fixture, Queens','lat':40.728,'lon':-73.864}]
        monkeypatch.setattr(geocode,'lookup',fake)
        r=c.post('/api/geocode',json={'address':'93-06 63 Drive, Queens','consent':consent});assert r.status_code==code;assert bool(calls)==consent
        if consent:assert r.json()['radius_km']==1 and r.json()['candidates'][0]['lat']==40.728

    @staticmethod
    def test_geocode_unavailable(real,monkeypatch):
        from app import geocode
        c,_=real
        def fail(address):raise TimeoutError('fixture timeout')
        monkeypatch.setattr(geocode,'lookup',fail);r=c.post('/api/geocode',json={'address':'93-06 63 Drive','consent':True});assert r.status_code==503 and 'fixture timeout' not in r.text

    @staticmethod
    def test_geocode_candidate_validation():
        from app.geocode import parse_candidates
        def feature(label,coords,layer='address'):return {'type':'Feature','geometry':{'type':'Point','coordinates':coords},'properties':{'label':label,'layer':layer}}
        ok=feature('Queens',[-73.864,40.728]);bad=[feature('Outside',[10,10]),feature('Invalid',['nan',40.728]),feature('Region',[-73.864,40.728],'locality')]
        assert parse_candidates({'type':'FeatureCollection','features':[ok,ok,*bad]})==[{'label':'Queens','lat':40.728,'lon':-73.864}]

    @staticmethod
    @pytest.mark.parametrize('width,height',[(1440,900),(390,844)])
    def test_address_choice_ui(real,browser,width,height):
        c,mode=real;p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce');errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,c);p.evaluate('''()=>{const old=window.fetch;window.fetch=async (path,opts)=>path==='/api/geocode'?{ok:JSON.parse(opts.body).consent===true,json:async()=>({candidates:[{label:'93-06 63 Drive, Queens',lat:40.728,lon:-73.864}]})}:old(path,opts)}''')
            p.locator('#search input').fill('93-06 63 Drive, Queens');p.locator('[data-near-address="search"]').click();expect(p.locator('dialog')).to_be_visible();p.locator('[data-address-choice="0"]').click();expect(p.locator('.address-origin')).to_be_visible();expect(p.locator('.map-address-action')).to_contain_text('Within 1 km');assert p.locator('.school').count()>0;assert not errors,errors
            p.locator('#reset').click();expect(p.locator('.address-origin')).to_have_count(0)
        finally:p.close()

    @staticmethod
    def test_private_import_fixture(tmp_path):
        from scripts.research import build_private_catalog as build, GRADE_FIELDS
        import csv
        pss=tmp_path/'pss.csv';edge=tmp_path/'edge.csv'
        row={'PPIN':'12345678','P145':'1',**{v:('1' if k in (0,2,8) else '2') for k,v in GRADE_FIELDS.items()}}
        for path,r in [(pss,row),(edge,{'PPIN':'12345678','NAME':'Fixture Private','STREET':'Fixture Address','STATE':'NY','ZIP':'11374','CNTY':'36081','LAT':'40.728','LON':'-73.864','SCHOOLYEAR':'2023-24'})]:
            with path.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=r.keys());w.writeheader();w.writerow(r)
        out=build(pss,edge,ROOT/'data/row-data/school_district_boundaries.geojson');assert len(out['schools'])==1 and out['schools'][0]['served_grades']==[0,2,8];assert out['schools'][0]['sector']=='private'

#endregion


#region 11 | Private-school geometry and dependency-free import
class TestPrivateGeometry:
    """Private-school geometry and dependency-free import."""

    @staticmethod
    @pytest.mark.parametrize('p,expected', [((1,1),True),((5,5),False),((3,5),True),((0,0),True),((10,4),True),((11,4),False),((2,10),True),((22,22),True),((15,15),False),((float('nan'),5),False),((7,7),True)])
    def test_polygon_multipolygon_and_hole(p,expected):
        assert PolygonCoverage({'type':'MultiPolygon','coordinates':[[SHELL,HOLE],[OTHER]]}).covers(*p) is expected

    @staticmethod
    @pytest.mark.parametrize('geometry',[{'type':'Point','coordinates':[1,1]},{'type':'Polygon','coordinates':[]},{'type':'Polygon','coordinates':[[[0,0],[1,0],[1,1],[0,1]]]}])
    def test_bad_geometry_rejected(geometry):
        with pytest.raises(ValueError):
            PolygonCoverage(geometry)

    @staticmethod
    def test_reversed_ring_and_shared_boundary():
        a=PolygonCoverage({'type':'Polygon','coordinates':[SHELL[::-1]]})
        b=PolygonCoverage({'type':'Polygon','coordinates':[[[10,0],[20,0],[20,10],[10,10],[10,0]]]})
        assert a.covers(5,5) and a.covers(10,5) and b.covers(10,5)
        assert not a.covers(10.00000001,5)

    @staticmethod
    def test_importer_without_scientific_dependencies():
        # Explicitly block optional science modules even on a machine that has them.
        code = '''
import sys
class BlockScience:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'shapely','numpy','pandas','scipy','shapefile'}:
            raise ModuleNotFoundError('blocked optional science dependency: '+fullname)
sys.meta_path.insert(0, BlockScience())
from scripts.research import build_private_catalog as build
from runpy import run_path
TestSchoolDiscovery = run_path(sys.argv[1])['TestSchoolDiscovery']
test_private_import_fixture = TestSchoolDiscovery.test_private_import_fixture
from tempfile import TemporaryDirectory
from pathlib import Path
with TemporaryDirectory() as tmp:
    test_private_import_fixture(Path(tmp))
'''
        result=subprocess.run([sys.executable,'-c',code,str(Path(__file__).resolve())],cwd=ROOT,capture_output=True,text=True)
        assert result.returncode==0, result.stdout+result.stderr

    @staticmethod
    def test_real_district_geojson_known_point():
        features=json.loads((ROOT/'data/row-data/school_district_boundaries.geojson').read_text())['features']
        districts=[f['properties']['schooldist'] for f in features if PolygonCoverage(f['geometry']).covers(-73.864,40.728)]
        assert districts==['28']

#endregion


#region 12 | Scoring calculations and boundaries
class TestScoring:
    """Scoring calculations and boundaries."""

    @staticmethod
    @pytest.mark.parametrize('index',range(6))
    def test_each_weight(index):
        v=[0]*6;v[index]=100;assert score(v)==WEIGHTS[index]

    @staticmethod
    @pytest.mark.parametrize('index',range(6))
    def test_each_missing(index):
        v=[100]*6;v[index]=None;assert score(v) is None

    @staticmethod
    @pytest.mark.parametrize('value',[-1,100.1,float('nan'),float('inf'),-float('inf'),True,False,'90',[],{}])
    def test_reject_bad_metric(value):
        with pytest.raises(ValueError):score([value,50,50,50,50,50])

    @staticmethod
    @pytest.mark.parametrize('n',[0,1,5,7])
    def test_wrong_metric_count(n):
        with pytest.raises(ValueError):score([0]*n)

    @staticmethod
    @pytest.mark.parametrize('v,expected',[(0,'Highest measured risk'),(39.9,'Highest measured risk'),(40,'Elevated measured risk'),(54.9,'Elevated measured risk'),(55,'Moderate measured risk'),(69.9,'Moderate measured risk'),(70,'Lower measured risk'),(84.9,'Lower measured risk'),(85,'Lowest measured risk'),(100,'Lowest measured risk'),(None,'Insufficient data')])
    def test_band_boundary(v,expected):assert band(v)==expected

    @staticmethod
    @pytest.mark.parametrize('v',[0,1,25,50,75,99,100])
    def test_constant_scores(v):assert score([v]*6)==v

    @staticmethod
    @pytest.mark.parametrize('i',range(6))
    def test_monotonicity(i):
        v=[50]*6;base=score(v);v[i]+=10;assert score(v)==pytest.approx(base+WEIGHTS[i]/10)

    @staticmethod
    def test_known_combination():assert score([94,91,96,85,81,87])==90.5

#endregion


#region 13 | Spatial evidence calculations
class TestSpatial:
    """Spatial evidence calculations."""

    @staticmethod
    def test_spatial_dedup_and_radius():
        s=[{'id':'TEST','lat':40.7,'lon':-74.0}];c=[{'collision_id':'1','latitude':40.701,'longitude':-74.0},{'collision_id':'2','latitude':40.71,'longitude':-74.0}];p=[{'unique_id':'1','collision_id':'1','person_type':'Pedestrian','person_injury':'Injured','person_age':'12'}]
        r=compute(s,c+c,p+p);assert r['schools']==[{'id':'TEST','crashes_200m':1,'child_pedestrian_injuries_or_deaths_200m':1}]

#endregion


#region 14 | Launcher startup and shutdown
class TestStartup:
    """Launcher startup and shutdown."""

    @staticmethod
    @pytest.mark.skipif(os.name != 'posix', reason='POSIX signal semantics; Windows console handling requires Windows')
    @pytest.mark.parametrize('entrypoint', LAUNCHERS)
    @pytest.mark.parametrize('mode',['evidence','research'])
    def test_server_interrupt_releases_port(entrypoint, tmp_path, mode):
        port = unused_port()
        env = dict(os.environ, SCHOLYTICS_DB=str(tmp_path/'test.sqlite3'))
        base = f'http://127.0.0.1:{port}'
        with subprocess.Popen([sys.executable, str(ROOT/entrypoint), '--system-python', 'run', '--mode', mode, '--port', str(port)],
                              cwd=tmp_path, env=env, start_new_session=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as proc:
            try:
                for _ in range(150):
                    assert proc.poll() is None, 'Server exited before readiness'
                    try:
                        with urllib.request.urlopen(base+'/api/health', timeout=1) as r:
                            assert json.load(r)['mode'] == mode
                        break
                    except OSError:
                        time.sleep(.1)
                else:
                    pytest.fail('Server not ready')
                # SIGINT to the terminal process group, as Control+C would deliver.
                os.killpg(proc.pid, signal.SIGINT)
                log, _ = proc.communicate(timeout=20)
                assert proc.returncode == 0, log
                assert 'Application shutdown complete' in log and 'Finished server process' in log, log
                assert 'Traceback' not in log and 'KeyboardInterrupt' not in log, log
                with socket.socket() as s:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    s.bind(('127.0.0.1', port))
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

    @staticmethod
    def test_start_uses_single_server_launch(monkeypatch, launcher):
        calls = []
        monkeypatch.setattr(sys, 'argv', [Path(launcher.__file__).name,'--system-python','start','--port','8012'])
        monkeypatch.setattr(launcher, 'run', lambda args, **kw: calls.append(args[-1]) or 0)
        monkeypatch.setattr(launcher, 'launch_server', lambda py, mode, host, port: calls.append((mode,host,port)) or 0)
        assert launcher.main() == 0
        assert calls == ['setup','check-data','test','smoke',('evidence','127.0.0.1',8012)]

    @staticmethod
    def test_start_preserves_test_failure(monkeypatch, launcher):
        calls=[]
        monkeypatch.setattr(sys, 'argv', [Path(launcher.__file__).name,'--system-python','start'])
        def fake_run(args, **kw):
            calls.append(args[-1]); return 1 if args[-1]=='test' else 0
        monkeypatch.setattr(launcher,'run',fake_run)
        monkeypatch.setattr(launcher,'launch_server',lambda *a: pytest.fail('failed checks must block startup'))
        assert launcher.main() == 1
        assert calls == ['setup','check-data','test']

    @staticmethod
    def test_preflight_interrupt_is_clean(monkeypatch, capsys, launcher):
        def interrupt(): raise KeyboardInterrupt
        monkeypatch.setattr(launcher,'_main',interrupt)
        assert launcher.main() == 130
        assert capsys.readouterr().err.strip() == 'Operation cancelled.'

    @staticmethod
    def test_busy_port_reports_failure(tmp_path):
        with socket.socket() as s:
            s.bind(('127.0.0.1',0));s.listen();port=s.getsockname()[1]
            p=subprocess.run([sys.executable,str(ROOT/PRIMARY_LAUNCHER),'--system-python','run','--port',str(port)],cwd=tmp_path,capture_output=True,text=True,timeout=20)
            assert p.returncode != 0
            assert 'address already in use' in p.stderr.lower() or 'error while attempting to bind' in p.stderr.lower()

#endregion


#region 15 | Browser accessibility, responsive layouts and interactions
class TestBrowserUI:
    """Browser accessibility, responsive layouts and interactions."""

    @staticmethod
    def test_no_runtime_errors(screen):
        p,r,e=screen;assert not e,e;assert not p.locator('main [role=alert]').count()

    @staticmethod
    def test_viewport_width(screen):
        p,r,e=screen;assert p.evaluate('document.documentElement.scrollWidth <= innerWidth'),(r,p.viewport_size,p.evaluate('document.documentElement.scrollWidth'))

    @staticmethod
    def test_heading_and_navigation(screen):
        p,r,e=screen;assert p.locator('main h1').count()==1;assert p.locator('nav [aria-current=page]').get_attribute('href')=='#'+r;assert p.locator('nav a').count()==4
        assert float(p.locator('main h1').evaluate('(e)=>parseFloat(getComputedStyle(e).fontSize)'))>=28

    @staticmethod
    def test_readable_text(screen):
        p,r,e=screen
        bad=p.evaluate('''()=>[...document.querySelectorAll('main h1,main h2,main h3,main p,main label,main button,main .source small')].filter(e=>e.getClientRects().length && !e.closest('[aria-hidden=true]')).flatMap(e=>{const s=getComputedStyle(e);return parseFloat(s.fontSize)<12 || +s.opacity<.9 || s.visibility!=='visible' ? [e.textContent.slice(0,70)] : []})''');assert not bad,bad

    @staticmethod
    def test_controls_have_names(screen):
        p,r,e=screen
        bad=p.evaluate('''()=>[...document.querySelectorAll('button,input,select,[role=button]')].filter(e=>e.getClientRects().length).filter(e=>!((e.getAttribute('aria-label')||e.textContent||'').trim() || e.labels?.length || e.getAttribute('aria-labelledby'))).map(e=>e.outerHTML.slice(0,120))''');assert not bad,bad

    @staticmethod
    def test_text_not_clipped(screen):
        p,r,e=screen
        bad=p.evaluate('''()=>[...document.querySelectorAll('main h1,main h2,main h3,main p,main label,main button,main .source,main .source-state,nav a')].filter(e=>e.getClientRects().length).filter(e=>e.scrollWidth>e.clientWidth+2 && getComputedStyle(e).display!=='inline' && !e.closest('svg')).map(e=>[e.textContent.slice(0,70),e.scrollWidth,e.clientWidth])''');assert not bad,bad

    @staticmethod
    def test_primary_content_and_assets(screen):
        p,r,e=screen
        if r=='home':assert p.locator('.hero-photo').evaluate('(e)=>e.complete && e.naturalWidth>=776 && e.naturalHeight>=185');assert p.locator('.hero-photo').get_attribute('alt');assert p.locator('#search input').count()==1
        elif r=='map':assert p.locator('.school').count()==9;assert p.locator('.marker').count()==9;assert p.locator('.legend span').count()==6
        elif r=='compare':assert p.locator('thead th').count()==3;assert p.locator('tbody tr').count()>=24;assert p.locator('.tablewrap').get_attribute('tabindex')=='0'
        else:assert p.locator('.source').count()==16;assert p.locator('[data-weight]').count()==6;assert sum(int(x) for x in p.locator('[data-weight]').evaluate_all('(es)=>es.map(e=>e.dataset.weight)'))==100

    @staticmethod
    def test_demo_disclosure(screen):
        p,r,e=screen;expect(p.locator('#status')).to_contain_text('Fictional schools and scores')
        if r=='method': expect(p.locator('.method-contributors')).to_contain_text('Not affiliated')

    @staticmethod
    def test_solid_background_text_contrast(screen):
        p,r,e=screen
        bad=p.evaluate('''()=>{const rgb=s=>{const a=s.match(/[\\d.]+/g)?.map(Number)||[];return a.length>=3?a:null};const lum=c=>c.slice(0,3).map(x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4}).reduce((a,x,i)=>a+x*[.2126,.7152,.0722][i],0);const out=[];for(const el of document.querySelectorAll('header *,#status,main *,footer *')){if(el.closest('svg,[aria-hidden=true],.sr-only')||!el.getClientRects().length||!Array.from(el.childNodes).some(n=>n.nodeType===3&&n.textContent.trim()))continue;const cs=getComputedStyle(el);if(cs.visibility!=='visible'||cs.opacity<.9||['OPTION','SCRIPT','STYLE'].includes(el.tagName))continue;let bg=null;for(let a=el;a;a=a.parentElement){const st=getComputedStyle(a);if(st.backgroundImage!=='none'){bg=null;break}const c=rgb(st.backgroundColor);if(c&&(c.length===3||c[3]===1)){bg=c;break}}if(!bg)continue;const fg=rgb(cs.color);if(!fg)continue;const x=lum(fg),y=lum(bg),ratio=(Math.max(x,y)+.05)/(Math.min(x,y)+.05);const large=parseFloat(cs.fontSize)>=24||parseFloat(cs.fontSize)>=18.67&&parseInt(cs.fontWeight)>=700;if(ratio<(large?3:4.5)-.01)out.push([el.textContent.trim().slice(0,60),ratio.toFixed(2),cs.color,cs.fontSize]);}return out}''');assert not bad,bad

    @staticmethod
    @pytest.mark.parametrize('w,h',SIZES,ids=[str(w) for w,h in SIZES])
    def test_school_drawer_and_subsections(browser,api_client,w,h):
        p=browser.new_page(viewport={'width':w,'height':h},reduced_motion='reduce');errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,api_client);click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(9)
            p.locator('.school [data-detail]').first.click();d=p.locator('dialog');expect(d).to_be_visible();expect(d.locator('#detail-title')).to_contain_text('Harbor Grove');assert d.locator('.metric').count()==6;assert d.locator('.program-grid>div').count()==14
            for summary in d.locator('summary').all():summary.click();assert summary.locator('..').get_attribute('open') is not None
            assert d.evaluate('(e)=>e.scrollWidth<=e.clientWidth+1');assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'qa-{w}-drawer.png'),full_page=True)
            p.keyboard.press('Escape');expect(d).not_to_be_visible();assert not errors,errors
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('case',['search','borough','empty','map_controls','compare_limit','compare_pairs','calculator','method_disclosure','motion','skip','missing_score','live_links','retry'])
    def test_interactions(browser,api_client,case):
        p=browser.new_page(viewport={'width':1440,'height':1000},reduced_motion='reduce' if case!='motion' else 'no-preference');errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,api_client)
            if case=='search':
                p.locator('#search input').fill('11215');p.locator('#search select').select_option('0');p.locator('#search button').click();expect(p.locator('#results')).to_contain_text('2 matching schools')
            elif case=='motion':
                assert p.locator('#motion-toggle').count()==0; p.evaluate("window.dispatchEvent(new Event('scroll'))"); assert p.locator('body').evaluate("e=>e.classList.contains('motion-idle-wait')"); p.wait_for_function("!document.body.classList.contains('motion-idle-wait')",timeout=4000); assert p.locator('.floating').count()==0 and p.locator('.scroll-cue').count()==0
            elif case=='skip':
                p.locator('.skip').focus();p.keyboard.press('Enter');assert p.evaluate('document.activeElement.id')=='main';assert p.locator('main h1').count()==1
            elif case in ('calculator','method_disclosure','live_links'):
                click_header_link(p, 'nav a[href="#method"]');expect(p.locator('.source')).to_have_count(16)
                if case=='calculator':
                    p.locator('[data-weight]').first.evaluate('(e)=>{e.value=100;e.dispatchEvent(new Event("input",{bubbles:true}))}');expect(p.locator('#calc-score')).to_have_text('85.0 / 100')
                elif case=='method_disclosure':
                    assert p.locator('.indicator-guide').count()==6
                    for d in p.locator('.indicator-guide').all():d.locator('summary').click();expect(d.locator('p')).to_be_visible()
                else:assert all(x.startswith('https://') for x in p.locator('.source a').evaluate_all('(es)=>es.map(e=>e.href)'))
            else:
                click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(9)
                if case=='borough':
                    p.locator('[name=borough]').select_option('Brooklyn');p.locator('#filters button').first.click();expect(p.locator('#results')).to_contain_text('Brooklyn');assert all('Brooklyn' in e.inner_text() for e in p.locator('.school').all())
                elif case=='empty':
                    p.locator('#filters input[name=q]').fill('no-such-school');p.locator('#filters button').first.click();expect(p.locator('#results')).to_contain_text('No matching records');assert p.locator('.marker').count()==0;p.locator('#reset').click();expect(p.locator('.school')).to_have_count(9)
                elif case=='map_controls':
                    before=p.locator('#map-svg').get_attribute('viewBox');p.locator('#zin').click();assert p.locator('#map-svg').get_attribute('viewBox')!=before;p.locator('#buffers').click();expect(p.locator('#buffers')).to_have_attribute('aria-pressed','true');assert p.locator('#map-svg .safety-buffer').count()==9;p.locator('#map').focus();before=p.locator('#map-svg').get_attribute('viewBox');p.keyboard.press('ArrowRight');assert p.locator('#map-svg').get_attribute('viewBox')!=before
                elif case in ('compare_limit','compare_pairs'):
                    p.locator('.school [data-add="DEMO-03"]').click();p.locator('.school [data-add="DEMO-04"]').click();expect(p.locator('#count')).to_have_text('4')
                    if case=='compare_limit':p.locator('.school [data-add="DEMO-05"]').click();expect(p.locator('#count')).to_have_text('4');expect(p.locator('#toast')).to_contain_text('up to four')
                    else:click_header_link(p, 'nav a[href="#compare"]');expect(p.locator('.comparison-insights article')).to_have_count(6);p.locator('.comparison-insights summary').first.click();expect(p.locator('.difference-row').first).to_be_visible()
                elif case=='missing_score':
                    p.locator('.school [data-detail="DEMO-09"]').first.click();expect(p.locator('dialog')).to_contain_text('Incomplete evidence');expect(p.locator('dialog .unscored')).to_have_text('Not scored')
                else:
                    p.evaluate('''()=>{window.originalFetch=window.fetch;window.fetch=async path=>path.startsWith('/api/schools?')?{ok:false,status:503}:window.originalFetch(path)}''');p.locator('#reset').click();expect(p.locator('#retry')).to_be_visible();assert p.locator('.marker').count()==0;p.evaluate('()=>window.fetch=window.originalFetch');p.locator('#retry').click();expect(p.locator('.school')).to_have_count(9)
            assert not errors,errors
        finally:p.close()

#endregion


#region 16 | Pagination, map preview and evidence sections
class TestMapAndPagination:
    """Pagination, map preview and evidence sections."""

    @staticmethod
    @pytest.mark.parametrize('offset,limit,expected',[(0,3,3),(3,3,3),(8,3,1),(9,3,0),(100,3,0)])
    def test_pagination(api_client,offset,limit,expected):
        result=api_client.get('/api/schools',params={'offset':offset,'limit':limit}).json()
        whole=api_client.get('/api/schools').json()['schools']
        assert result['total']==9 and len(result['schools'])==expected
        assert result['schools']==whole[offset:offset+limit]

    @staticmethod
    @pytest.mark.parametrize('grade_range',['0-5','0-6','0-8','6-8'])
    def test_exact_grade_range(api_client,grade_range):
        result=api_client.get('/api/schools',params={'grade_range':grade_range}).json()['schools']
        assert result==[r|{'rank':i+1 if r['score'] is not None else None} for i,r in enumerate(x for x in api_client.get('/api/schools').json()['schools'] if f"{x['grade_min']}-{x['grade_max']}"==grade_range)]

    @staticmethod
    @pytest.mark.parametrize('params',[{'offset':-1},{'offset':100001},{'grade_range':'8-2'}])
    def test_invalid_new_filters(api_client,params):
        assert api_client.get('/api/schools',params=params).status_code==422

    @staticmethod
    def test_live_read_gate_and_private_fields(tmp_path,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_MODE','live');monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'live.db'))
        identity=dict(id='15K999',name='Test only',borough='Brooklyn',district='15',zip='11215',grade_min=0,grade_max=5,lat=40.67,lon=-73.98,metrics=[None]*6,programs={},verified=True,period='2025',source='https://example.org',trend=[],private_note='not for publication')
        with TestClient(app) as c:
            store.replace_live([identity]);assert 'private_note' not in store.read()[0]
            # Simulate an older or out-of-band record with unapproved evidence.
            identity.update(metrics=[90]*6,programs={'Robotics':'available'},trend=[90])
            with store.connect() as db:db.execute('UPDATE schools SET record=? WHERE id=?',(json.dumps(identity),identity['id']))
            for path in ['/api/schools','/api/schools/15K999']:
                data=c.get(path).json();r=data['schools'][0] if 'schools' in data else data
                assert r['score'] is None and r['metrics']==[None]*6 and r['coverage']==0
                assert not r['programs'] and not r['trend'] and 'private_note' not in r
            assert c.get('/api/schools?stem=Robotics').json()['total']==0
            assert c.get('/api/schools?minimum=1').json()['total']==0

    @staticmethod
    @pytest.mark.parametrize('width,height',[(320,780),(768,1024),(1440,1000)])
    def test_home_borough_preview(browser,api_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,api_client);expect(p.locator('.featured-school').first).to_be_visible()
            assert p.locator('.indicator-tiles>div').count()==6
            p.locator('[data-home-borough="Queens"]').click();expect(p.locator('#featured-title')).to_have_text('Queens school preview')
            expect(p.locator('#featured-schools')).to_contain_text('Queens')
            p.locator('[data-featured]').first.click();expect(p.locator('#results')).to_contain_text('1 matching school')
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('case',['radius','grade_range','drawer','pipeline'])
    def test_added_sections(browser,api_client,case):
        p=browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce');errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,api_client)
            if case=='pipeline':
                click_header_link(p, 'nav a[href="#method"]');expect(p.locator('#data-pipeline-title')).to_be_visible();assert p.locator('#data-pipeline-title').locator('..').locator('details').count()==4
            else:
                click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(9)
                if case=='radius':
                    assert p.locator('.distance-filter').count()==0
                    response=api_client.get('/api/schools?lat=40.669&lon=-73.987&radius=0.01');assert response.status_code==200
                elif case=='grade_range':
                    p.locator('[name=grade_range]').select_option('0-5');p.locator('#filters button').first.click();expect(p.locator('.school')).to_have_count(api_client.get('/api/schools?grade_range=0-5').json()['total'])
                else:
                    p.locator('.school [data-detail]').first.click();expect(p.locator('dialog')).to_be_visible();assert p.locator('.evidence-grid>div').count()==6;assert p.locator('.evidence-grid').inner_text().count('Source records not available')==6
            assert not errors,errors
        finally:p.close()

#endregion


#region 17 | Readiness, inventory, backups and source registration
class TestInventoryAndReadiness:
    """Readiness, inventory, backups and source registration."""

    # This group retains its original demo-client setup order.
    @staticmethod
    @pytest.fixture
    def client(tmp_path,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_MODE','demo');monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'demo.db'))
        with TestClient(app) as c:yield c

    @staticmethod
    def test_readiness(client):
        data=client.get('/api/readiness').json()
        assert data['service_ready'] and not data['public_rankings_ready'] and data['catalog_records']==9
        assert data['source_families']==16 and data['release_scope']=='private demonstration'

    @staticmethod
    def test_live_readiness(tmp_path,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_MODE','live');monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'live.db'))
        with TestClient(app) as c:
            data=c.get('/api/readiness').json();assert data['catalog_records']==0 and not data['public_rankings_ready']
            assert data['release_scope']=='reviewed identities only'

    @staticmethod
    def test_offline_api_reference(client):
        r=client.get('/docs');assert r.status_code==200 and '/openapi.json' in r.text and '<script' not in r.text
        assert '/api/readiness' in client.get('/openapi.json').json()['paths']

    @staticmethod
    def test_mode_mismatch_read(client,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_MODE','live')
        with pytest.raises(RuntimeError,match='mode mismatch'):store.read()

    @staticmethod
    @pytest.mark.parametrize('state,expected',[('missing','not downloaded'),('bad','acquisition manifest invalid'),('list','acquisition manifest invalid'),('unknown','invalid acquisition receipt'),('invalid_entry','invalid acquisition receipt')])
    def test_inventory_errors(tmp_path,state,expected):
        p=tmp_path/'manifest.json'
        if state=='bad':p.write_text('{')
        elif state=='list':p.write_text('[]')
        elif state=='unknown':p.write_text(json.dumps({'school_locations':{'status':'approved'}}))
        elif state=='invalid_entry':p.write_text(json.dumps({'school_locations':[] }))
        assert inventory.inventory(tmp_path)[0]['status']==expected

    @staticmethod
    @pytest.mark.parametrize('case,expected',[('ok',inventory.DOWNLOADED),('missing','downloaded file missing or unavailable'),('tampered','downloaded file checksum mismatch'),('badpath','invalid acquisition receipt'),('badsha','invalid acquisition receipt'),('empty','incomplete acquisition receipt')])
    def test_inventory_receipts(tmp_path,case,expected):
        p=tmp_path/'record.jsonl';p.write_text('{}\n');digest=hashlib.sha256(p.read_bytes()).hexdigest()
        entry={'status':inventory.DOWNLOADED,'file':p.name,'sha256':digest}
        if case=='missing':p.unlink()
        elif case=='tampered':p.write_text('tampered')
        elif case=='badpath':entry['file']='../record.jsonl'
        elif case=='badsha':entry['sha256']='invalid'
        elif case=='empty':entry['files']={}
        (tmp_path/'manifest.json').write_text(json.dumps({'school_locations':entry}))
        assert inventory.inventory(tmp_path,verify_hash=True)[0]['status']==expected

    @staticmethod
    def test_incomplete_workbook_receipts(tmp_path):
        (tmp_path/'manifest.json').write_text(json.dumps({'survey':{'status':inventory.DOWNLOADED,'files':{'student':{}}}}))
        assert next(s for s in inventory.inventory(tmp_path) if s['id']=='survey')['status']=='incomplete acquisition receipt'

    @staticmethod
    @pytest.mark.parametrize('key,url',[('../escape','https://infohub.nyced.org/x'),('workbook','http://infohub.nyced.org/x'),('workbook','https://example.org/x')])
    def test_workbook_configuration_rejected(tmp_path,monkeypatch,key,url):
        monkeypatch.setattr(download,'RAW',tmp_path)
        with pytest.raises(ValueError):download.download({'id':'workbook','format':'manual','downloads':{key:url}})
        assert not list(tmp_path.iterdir())

    @staticmethod
    def test_backup(client,tmp_path):
        dest=backup(tmp_path/'archive.db')
        with sqlite3.connect(dest) as db:
            assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            assert db.execute('SELECT COUNT(*) FROM schools').fetchone()[0]==9
        with pytest.raises(ValueError):backup(dest)
        with pytest.raises(ValueError):backup(store.path())

    @staticmethod
    def test_backup_mode(client,tmp_path,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_MODE','live')
        with pytest.raises(ValueError,match='mode mismatch'):backup(tmp_path/'archive.db')
        assert not (tmp_path/'archive.db').exists()

    @staticmethod
    def test_no_raw_http_access(client):
        for path in ('/data/row-data/manifest.json','/data/clean-data/demo/schools.json','/app/store.py'):
            assert client.get(path).status_code==404

    @staticmethod
    def test_grade_scope(tmp_path,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_MODE','live');monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'live.db'));store.init()
        r=dict(id='15K999',name='Test only',borough='Brooklyn',district='15',zip='11215',grade_min=2,grade_max=4,lat=40.67,lon=-73.98,metrics=[None]*6,programs={},verified=True,period='2025',source='https://example.org',trend=[])
        with pytest.raises(ValueError,match='grade coverage'):store.replace_live([r])
        assert store.read()==[]

    @staticmethod
    def test_register_manual(tmp_path):
        f=tmp_path/'publisher.csv';f.write_text('id,name\n01,test\n');raw=tmp_path/'raw'
        receipt=register('school_locations',f,'https://infohub.nyced.org/in-our-schools/operations/lcgms','2026',raw)
        assert (raw/receipt['file']).read_bytes()==f.read_bytes()
        assert inventory.inventory(raw,verify_hash=True)[0]['status']==inventory.DOWNLOADED
        assert receipt['method']=='operator-attested manual acquisition'

    @staticmethod
    @pytest.mark.parametrize('source,url,period,content',[('bad','https://infohub.nyced.org/x','2026','a\nb\n'),('survey','https://infohub.nyced.org/x','2026','a\nb\n'),('ssec','https://example.com/x','2026','a\nb\n'),('ssec','https://www.nysed.gov/x','','a\nb\n'),('ssec','https://www.nysed.gov/x','2026','a,a\nb,c\n'),('ssec','https://www.nysed.gov/x','2026','a,b\nc\n'),('ssec','https://www.nysed.gov/x','2026','a,b\n')])
    def test_register_invalid(tmp_path,source,url,period,content):
        f=tmp_path/'publisher.csv';f.write_text(content);raw=tmp_path/'raw'
        with pytest.raises(ValueError):register(source,f,url,period,raw)
        assert not (raw/'manifest.json').exists()

    @staticmethod
    def test_live_read_discards_unreviewed_rows(tmp_path,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_MODE','live');monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'live.db'));store.init()
        with store.connect() as db:db.execute('INSERT INTO schools VALUES(?,?)',('DEMO-01',json.dumps({'id':'DEMO-01','verified':True})))
        assert store.read()==[]

    @staticmethod
    def test_normalize_district():
        assert store.public_identity({'district':'01'})['district']=='1'

    @staticmethod
    def test_offline_preview():
        import os,shutil
        from pathlib import Path
        from playwright.sync_api import sync_playwright,expect
        root=Path(__file__).resolve().parents[1]
        with sync_playwright() as p:
            b=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or shutil.which('chromium'),args=['--no-sandbox'])
            try:
                page=b.new_page(viewport={'width':390,'height':844},reduced_motion='reduce');errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.set_content((root/'artifacts/preview.html').read_text(encoding='utf-8'))
                expect(page.locator('#status')).to_contain_text('OFFLINE UI PREVIEW')
                page.locator('.mobile-dock a[href="#method"]').click();expect(page.locator('#source-summary')).to_contain_text('0 of 16 source families')
                assert not errors,errors
            finally:b.close()

#endregion


#region 18 | Pipeline, browser assets and compact layout
class TestPipelineAndAssets:
    """Pipeline, browser assets and compact layout."""

    @staticmethod
    @pytest.mark.parametrize('path,mime',[('/favicon.ico','image/x-icon'),('/apple-touch-icon.png','image/png'),('/apple-touch-icon-precomposed.png','image/png')])
    def test_browser_icons(api_client,path,mime):
        r=api_client.get(path);assert r.status_code==200 and r.headers['content-type'].startswith(mime) and len(r.content)>100

    @staticmethod
    def test_map_csp_and_referrer(api_client):
        r=api_client.get('/');assert 'https://tile.openstreetmap.org' in r.headers['content-security-policy'];assert r.headers['referrer-policy']=='strict-origin-when-cross-origin'

    @staticmethod
    def test_clean_exact_duplicate(tmp_path):
        src=tmp_path/'raw.jsonl';src.write_text('{"id":1,"x":2}\n{"x":2,"id":1}\n{"id":2}\n');out=tmp_path/'clean.jsonl';r=pipeline.clean_rows(src,out);assert r['rows']==2 and r['exact_duplicates_removed']==1;assert len(out.read_text().splitlines())==2

    @staticmethod
    def test_pipeline_receipt_verified(tmp_path):
        raw=tmp_path/'row-data';raw.mkdir();src=raw/'collisions.jsonl';src.write_text('{"collision_id":"c"}\n');digest=hashlib.sha256(src.read_bytes()).hexdigest();(raw/'manifest.json').write_text(json.dumps({'collisions':{'status':inventory.DOWNLOADED,'file':src.name,'sha256':digest}}));clean=tmp_path/'clean-data';analytics=tmp_path/'analytics-data';r=pipeline.build_pipeline(raw,clean,analytics);assert r['public_rankings_ready'] is False;assert (clean/'collisions-main.jsonl').exists();assert (analytics/'demo-scores.json').exists();assert not (analytics/'collision-evidence.json').exists();src.write_text('{}\n');r=pipeline.build_pipeline(raw,clean,analytics);assert next(s for s in r['source_families'] if s['id']=='collisions')['status']=='downloaded file checksum mismatch'

    @staticmethod
    def test_pipeline_missing_no_false_success(tmp_path):
        raw=tmp_path/'raw';clean=tmp_path/'clean';analytics=tmp_path/'analytics';r=pipeline.build_pipeline(raw,clean,analytics);assert not r['public_rankings_ready'];assert len(r['source_families'])==16;assert all(x['status']=='not downloaded' for x in r['source_families']);assert not (analytics/'collision-evidence.json').exists()

    @staticmethod
    @pytest.mark.parametrize('width,height',[(390,844),(1440,900)])
    def test_compact_first_screen(browser,api_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,api_client);assert p.locator('#motion-toggle').count()==0;assert p.locator('#search button').bounding_box()['y']+p.locator('#search button').bounding_box()['height']<=height;assert p.locator('.hero').bounding_box()['height']<height
            click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(9);assert p.locator('.map-credit a').first.get_attribute('href')=='https://www.openstreetmap.org/copyright';assert p.locator('#basemap-status').inner_text().startswith('Offline');assert p.locator('#map-svg .marker').count()==9
        finally:p.close()

    @staticmethod
    def test_street_tile_markup_and_projection(browser,api_client):
        p=browser.new_page(viewport={'width':1200,'height':800},reduced_motion='reduce')
        try:
            mount(p,api_client);click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(9)
            # Isolate actual tile math from network. The provider cannot be reached in this runner.
            js=api_client.get('/assets/app.js').text;fragment=js[js.index('const streetEnabled='):js.index('function fitResults')];fragment=fragment.replace("const streetEnabled=/^https?:$/.test(location.protocol);","const streetEnabled=true;")
            result=p.evaluate('''(src)=>{const zoom=1;return Function('zoom',src+';return {tiles:tileMarkup(0,0,800,800),point:project(-73.98,40.71)}')(zoom)}''',fragment)
            assert result['point']==[400,400];assert 'https://tile.openstreetmap.org/11/' in result['tiles'];assert 4<=result['tiles'].count('<image')<=25
        finally:p.close()

#endregion


#region 19 | Map tiles, shortlist and data migration
class TestMapAndMigration:
    """Map tiles, shortlist and data migration."""

    @staticmethod
    @pytest.mark.parametrize('width,height',[(1440,900),(1024,800),(390,844)])
    def test_home_search_above_fold_and_compact_cover(browser,api_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,api_client);expect(p.locator('.hero-facts')).to_be_visible()
            assert p.locator('.hero').bounding_box()['y']>=0
            assert p.locator('#search button').bounding_box()['y']+p.locator('#search button').bounding_box()['height']<=height
            # The category strip now belongs to the cinematic hero, after its facts.
            hero=p.locator('.hero');topics=hero.locator('.topics');facts=hero.locator('.hero-facts')
            expect(topics).to_be_visible()
            expect(topics.locator('span')).to_have_text(['Public schools','Charter schools','Available private schools','Official data sources','STEM discovery'])
            h,t,f=hero.bounding_box(),topics.bounding_box(),facts.bounding_box()
            assert h and t and f,(h,t,f)
            assert t['y']>=f['y']+f['height']-2,(t,f)
            assert t['y']+t['height']<=h['y']+h['height']+2,(t,h)
            assert t['x']>=h['x']-2 and t['x']+t['width']<=h['x']+h['width']+2,(t,h)
            assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('borough',['Brooklyn','Manhattan','Queens','Bronx','Staten Island'])
    def test_neighborhood_map_preview(browser,api_client,borough):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
        try:
            mount(p,api_client);p.locator(f'[data-home-borough="{borough}"]').click();expect(p.locator('#home-map-preview svg')).to_be_visible();expect(p.locator('.preview-map-label b')).to_have_text(borough)
            expect(p.locator('#home-basemap-status')).to_contain_text('Offline geographic preview');assert p.locator('.preview-map-credit a').get_attribute('href')=='https://www.openstreetmap.org/copyright'
            expected=api_client.get('/api/schools',params={'borough':borough,'limit':3}).json()['schools'];expect(p.locator('#home-map-preview .marker')).to_have_count(len(expected))
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('width,height',[(1440,900),(390,844)])
    def test_shortlist_from_empty_and_remove(browser,api_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce');errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,api_client);click_header_link(p, 'nav a[href="#compare"]');expect(p.locator('.picker-slot.filled')).to_have_count(2)
            p.locator('.picker-slot [data-picker="DEMO-01"]').click();expect(p.locator('#compare-overview')).to_contain_text('one more school');expect(p.locator('.picker-slot.filled')).to_have_count(1)
            p.locator('.picker-slot [data-picker="DEMO-02"]').click();expect(p.locator('.picker-slot.filled')).to_have_count(0);expect(p.locator('#compare-overview')).to_contain_text('at least two schools')
            expect(p.locator('#picker-search')).to_have_attribute('open','');p.locator('[name=picker-q]').fill('Harbor Grove');p.locator('#picker-form button').click();expect(p.locator('.picker-option')).to_have_count(1)
            p.locator('.picker-option [data-picker="DEMO-01"]').click();expect(p.locator('.picker-slot.filled')).to_have_count(1)
            p.locator('[name=picker-q]').fill('Maple Bridge');p.locator('#picker-form button').click();expect(p.locator('.picker-option')).to_have_count(1);p.locator('.picker-option [data-picker="DEMO-02"]').click();expect(p.locator('.overview-schools article')).to_have_count(2);expect(p.locator('table')).to_be_visible();assert not errors
        finally:p.close()

    @staticmethod
    def test_map_fit_viewport_and_method_stage(browser,api_client):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
        try:
            mount(p,api_client);click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.marker')).to_have_count(9)
            # The cinematic landing precedes the map. The full map and attribution
            # must remain usable after scrolling, not squeezed into the first screen.
            assert p.locator('.mapbox').bounding_box()['height'] < 900
            p.locator('.map-credit').scroll_into_view_if_needed()
            expect(p.locator('.map-credit')).to_be_in_viewport()
            expect(p.locator('#fit')).to_be_visible()
            p.locator('#fit').click()
            click_header_link(p, 'nav a[href="#method"]');expect(p.locator('.source')).to_have_count(16)
            assert p.locator('#calculator-section').bounding_box()['y'] >= 350
            p.locator('[data-scroll="calculator-section"]').click();assert p.locator('#calculator-section').bounding_box()['y']<180
        finally:p.close()

    @staticmethod
    def test_motion_enabled_controls(browser,api_client):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='no-preference');errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,api_client);click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(9);p.locator('.school [data-detail]').first.click();expect(p.locator('dialog')).to_be_visible();p.keyboard.press('Escape');expect(p.locator('dialog')).not_to_be_visible();click_header_link(p, 'nav a[href="#method"]');expect(p.locator('.source')).to_have_count(16);p.locator('.indicator-guide summary').first.click();expect(p.locator('.indicator-guide p').first).to_be_visible();assert not errors
        finally:p.close()

    @staticmethod
    def test_migration_preserves_data(migration_projects):
        old,new,file=migration_projects;report=migrate(old,new);assert report['copied_source_families']==1 and not report['public_rankings_ready'];assert file.read_bytes()==(new/'data/row-data'/file.name).read_bytes();assert (new/'data/clean-data/clean.json').exists() and (new/'data/analytics-data/research.json').exists();assert file.exists()
        with pytest.raises(ValueError,match='existing data'):migrate(old,new)

    @staticmethod
    def test_migration_rejects_tampered_receipt(migration_projects):
        old,new,file=migration_projects;file.write_text('tampered');withheld=new/'data/row-data/manifest.json'
        with pytest.raises(ValueError,match='failed verification'):migrate(old,new)
        assert withheld.read_text()=='{}'

    @staticmethod
    def test_migration_copies_live_database(migration_projects):
        old,new,_=migration_projects
        with sqlite3.connect(old/'data/live.sqlite3') as c:c.execute('CREATE TABLE metadata(key TEXT,value TEXT)');c.execute("INSERT INTO metadata VALUES('mode','live')")
        migrate(old,new)
        with sqlite3.connect(new/'data/live.sqlite3') as c:assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)

    @staticmethod
    def test_migration_rejects_same_folder(migration_projects):
        old,_,_=migration_projects
        with pytest.raises(ValueError,match='separate project'):migrate(old,old)

    @staticmethod
    def test_prior_receipt_preserved_on_failed_refresh(tmp_path,monkeypatch):
        monkeypatch.setattr(download,'RAW',tmp_path);f=tmp_path/'collisions.jsonl';f.write_text('{}\n');receipt={'status':inventory.DOWNLOADED,'file':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()};(tmp_path/'manifest.json').write_text(json.dumps({'collisions':receipt}));monkeypatch.setattr(sys,'argv',['download','--only','collisions']);monkeypatch.setattr(download,'download',lambda s:{'status':'download failed','error':'fixture network error','retained_previous':True});assert download.download_main()==1;out=next(x for x in inventory.inventory(tmp_path,verify_hash=True) if x['id']=='collisions');assert out['status']==inventory.DOWNLOADED and 'prior' in out['refresh_warning'];assert f.exists()

    @staticmethod
    @pytest.mark.parametrize('available',[True,False],ids=['tile-load','tile-failure'])
    def test_online_map_tile_states(browser,api_client,available):
        # Synthetic one-pixel test fixture; tests network behavior, not real cartography.
        png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jK8sAAAAASUVORK5CYII=')
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce');requests=[]
        def tiles(route):
            requests.append(route.request.url)
            if available:route.fulfill(status=200,content_type='image/png',body=png)
            else:route.abort()
        p.route('https://tile.openstreetmap.org/**',tiles)
        try:
            mount(p,api_client,online_tiles=True);assert not requests
            p.locator('#home-map-preview').scroll_into_view_if_needed();expect(p.locator('#home-map-preview .street-tile').first).to_be_attached();expect(p.locator('#home-basemap-status')).to_contain_text('Street map' if available else 'Street tiles unavailable');assert requests
            click_header_link(p, 'nav a[href="#map"]');expect(p.locator('#map-svg .street-tile').first).to_be_attached();expect(p.locator('#basemap-status')).to_contain_text('Street map · drag or zoom' if available else 'Street tiles unavailable');assert all(url.startswith('https://tile.openstreetmap.org/') for url in requests)
        finally:p.close()

#endregion


#region 20 | Bootstrap, publisher links and acquisition paging
class TestBootstrapAndAcquisition:
    """Bootstrap, publisher links and acquisition paging."""

    @staticmethod
    @pytest.mark.parametrize('failed,expected_last',[('setup','setup'),('test','test'),('smoke','smoke'),('download','run'),('process-data','run'),('check-data','run'),(None,'run')])
    def test_bootstrap_stages(failed,expected_last):
        calls=[]
        def run(args):calls.append(args);return int(args[0]==failed)
        status=launch(run);assert calls[-1][0]==expected_last
        assert status==int(failed in ('setup','test','smoke'))
        if expected_last=='run':assert calls[-1]==['run','--mode','demo','--port','8000']

    @staticmethod
    def test_bootstrap_no_serve_reports_incomplete():
        calls=[]
        def run(args):calls.append(args);return int(args[0]=='check-data')
        assert launch(run,no_serve=True)==1 and all(a[0]!='run' for a in calls)

    @staticmethod
    def test_bootstrap_offline_mode():
        calls=[]
        assert launch(lambda a:calls.append(a) or 0,skip_data=True,skip_tests=True,port=8123)==0
        assert [a[0] for a in calls]==['setup','process-data','check-data','run'];assert calls[-1][-1]=='8123'

    @staticmethod
    @pytest.mark.parametrize('html,ok',[('<a href="/files/data.xlsx">NYC 2024-25</a>',True),('<a href="/files/data.csv">NYC <b>2024–25</b></a>',True),('<a href="/files/a.xlsx">Rest of State 2024-25</a>',False),('<a href="https://evil.example/a.xlsx">NYC 2024-25</a>',False),('<a href="/a.xlsx">NYC 2024-25</a><a href="/b.xlsx">NYC 2024-25</a>',False),('<a href="/a.pdf">NYC 2024-25</a>',False)])
    def test_report_link(html,ok):
        args=(html,'https://www.nysed.gov/page','NYC 2024-25',{'www.nysed.gov'})
        if ok:assert resolve_report(*args).startswith('https://www.nysed.gov/files/')
        else:
            with pytest.raises(ValueError):resolve_report(*args)

    @staticmethod
    @pytest.mark.parametrize('duplicates',[False,True])
    def test_keyset_paging(tmp_path,monkeypatch,duplicates):
        monkeypatch.setattr(download,'RAW',tmp_path);monkeypatch.setattr(download,'PAGE_SIZE',2);pages=[]
        def get(url):
            p=parse_qs(urlparse(url).query)
            if p.get('$select')==['count(*) as n']:return [{'n':'3'}]
            pages.append(p)
            return [{'collision_id':'1'},{'collision_id':'2'}] if len(pages)==1 else [{'collision_id':'2' if duplicates else '3'}]
        monkeypatch.setattr(download,'get',get)
        r=download.download({'id':'fixture','dataset':'abcd-efgh','format':'json','where':'valid = true','order':'collision_id','cursor':'collision_id'})
        assert '$offset' not in pages[1] and pages[1]['$where']==["(valid = true) AND collision_id > '2'"]
        assert r['status']==('download failed' if duplicates else inventory.DOWNLOADED)
        assert (tmp_path/'fixture.jsonl').exists() is not duplicates

    @staticmethod
    def test_skip_verified(tmp_path,monkeypatch):
        monkeypatch.setattr(download,'RAW',tmp_path);f=tmp_path/'a.jsonl';f.write_text('{}\n');(tmp_path/'manifest.json').write_text(json.dumps({'collisions':{'status':inventory.DOWNLOADED,'file':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()}}))
        monkeypatch.setattr(sys,'argv',['download','--only','collisions','--missing']);monkeypatch.setattr(download,'download',lambda s:pytest.fail('Verified data must be skipped'))
        assert download.download_main()==0

#endregion


#region 21 | Real-data catalog, evidence and map layers
class TestRealData:
    """Real-data catalog, evidence and map layers."""

    @staticmethod
    def test_release_manifest():
        rows,audit,eda=research_store.load();assert len(rows)==1394 and eda['rows']==1394
        assert audit['traffic']['crashes']==273484 and audit['traffic']['pedestrians']==30142
        assert len(audit['traffic']['crash_months'])==len(audit['traffic']['person_months'])==36
        assert audit['traffic']['unique_join_match']==30142 and audit['spatial_check']['mismatches']==0
        assert audit['composite']['complete_cases']+audit['composite']['missing_cases']==1394
        assert audit['identity']['grade_field'].startswith('Grades (current')
        assert audit['point_geometry']['max_attribute_vs_geometry_distance_m']<1
        assert not audit['public_rankings_approved']

    @staticmethod
    def test_raw_hash_inventory():
        rows=inventory.inventory(ROOT/'data/row-data',verify_hash=True)
        assert len(rows)==16 and all(r['status']==inventory.DOWNLOADED for r in rows)
        manifest=json.loads((ROOT/'data/analytics-data/release_manifest.json').read_text())
        for n,h in manifest['raw_sources'].items():
            with (ROOT/'data/row-data'/n).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==h

    @staticmethod
    @pytest.mark.parametrize('key',['id','name','borough','district','zip','lat','lon','grade_min','grade_max','evidence','research','admissions','program_evidence'])
    def test_catalog_field(key):assert all(key in r for r in research_store.load()[0])

    @staticmethod
    def test_all_school_invariants():
        rows,_,_=research_store.load();assert len({r['id'] for r in rows})==len(rows)
        for r in rows:
            assert r['metrics']==[None]*6 and r['verified'] is True
            assert 0<=r['grade_min']<=8 and r['grade_min']<=r['grade_max']<=12
            assert r['sector'] in ('public','charter','private') and 1<=int(r['district'])<=32
            assert 40.45<=r['lat']<=40.95 and -74.3<=r['lon']<=-73.65
            t=r['evidence']['traffic'];assert t['crashes_100m']<=t['crashes_200m']<=t['crashes_300m']
            assert t['child_5_14_injured_or_killed_200m']<=t['child_injured_or_killed_200m']
            assert sum(y['crashes'] for y in t['annual'])==t['crashes_200m']
            v=r['research']['values'];assert len(v)==6 and all(x is None or 0<=x<=100 for x in v)
            if None in v:assert r['research']['composite'] is None
            else:assert r['research']['composite']==round(sum(x*w for x,w in zip(v,[25,20,20,15,10,10]))/100,2)

    @staticmethod
    def test_snapshot_modes(real_client):
        c,mode=real_client;assert c.get('/api/health').json()=={'status':'ok','mode':mode,'schools':1394}
        x=c.get('/api/readiness').json();assert not x['public_rankings_ready'] and x['service_ready']
        r=c.get('/api/schools',params={'limit':3}).json();assert r['total']==1394 and len(r['schools'])==3
        for s in r['schools']:
            assert s['score'] is None and s['rank'] is None and 'evidence' not in s
            assert ('research' in s)==(mode=='research')
            d=c.get('/api/schools/'+s['id']).json();assert 'evidence' in d and ('research' in d)==(mode=='research') and not any(k in d for k in ['beds','bbl','building','unique_id'])
        a=c.get('/api/compare',params={'ids':','.join(s['id'] for s in r['schools'][:2])}).json()['schools'];assert len(a)==2 and all('evidence' in s for s in a)
        assert c.get('/api/schools?minimum=85').json()['total']==0
        assert c.get('/data/analytics-data/school_evidence.json').status_code==404
        assert c.get('/data/row-data/manifest.json').status_code==404
        z=c.get('/api/research-summary').json();assert not z['public_rankings_ready'];assert ('composite' in z['audit'])==(mode=='research')

    @staticmethod
    @pytest.mark.parametrize('borough',['Manhattan','Brooklyn','Queens','Bronx','Staten Island'])
    def test_real_borough(real_client,borough):
        c,mode=real_client;data=c.get('/api/schools',params={'borough':borough,'limit':3000}).json();assert data['total']>0 and all(s['borough']==borough for s in data['schools'])

    @staticmethod
    @pytest.mark.parametrize('range_', ['0-5','0-6','0-8','6-8'])
    def test_real_grade(real_client,range_):
        c,mode=real_client;data=c.get('/api/schools',params={'grade_range':range_,'limit':3000}).json();assert data['total']>0 and all(f"{s['grade_min']}-{s['grade_max']}"==range_ for s in data['schools'])

    @staticmethod
    @pytest.mark.parametrize('layer',['school_district_boundaries','elementary_school_zones_2024_2025','middle_school_zones_2024_2025','zip_code_boundaries','neighborhood_boundaries'])
    def test_layers(real_client,layer):
        c,_=real_client;r=c.get('/assets/layers/'+layer+'.geojson');assert r.status_code==200 and r.json()['type']=='FeatureCollection' and len(r.json()['features'])>0

    @staticmethod
    @pytest.mark.parametrize('width,height',[(1440,900),(390,844)])
    def test_real_browser(real_client,browser,width,height):
        c,mode=real_client;p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce');errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,c);expect(p.locator('#status')).to_contain_text('1,394 real school records')
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'v9-{mode}-{width}-home.png'),full_page=False)
            click_header_link(p, 'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(60)
            assert p.locator('[name=minimum]').is_disabled()
            expect(p.locator('#results')).to_contain_text('1,394' if False else '1394 matching schools')
            p.locator('#layer-select').select_option('school_district_boundaries.geojson');expect(p.locator('.official-boundaries')).to_be_visible()
            p.locator('#measure-select').select_option('traffic');expect(p.locator('#measure-select')).to_have_value('traffic')
            assert p.locator('.cluster').count()>0
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'v9-{mode}-{width}-map.png'),full_page=False)
            p.locator('.school [data-detail]').first.click();expect(p.locator('dialog')).to_be_visible();expect(p.locator('.research-evidence')).to_contain_text('Observed evidence')
            assert p.locator('.research-index').count()==int(mode=='research')
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'v9-{mode}-{width}-drawer.png'),full_page=False)
            p.keyboard.press('Escape');expect(p.locator('dialog')).not_to_be_visible()
            p.locator('.school [data-add]').first.click();p.locator('.school [data-add]').nth(1).click();click_header_link(p, 'nav a[href="#compare"]');expect(p.locator('table')).to_contain_text('Child pedestrians injured / killed')
            click_header_link(p, 'nav a[href="#method"]');expect(p.locator('#research-summary')).to_contain_text('273,484')
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'v9-{mode}-{width}-method.png'),full_page=False)
            assert p.evaluate('document.documentElement.scrollWidth <= innerWidth'),p.viewport_size
            assert not errors,errors
        finally:p.close()

    @staticmethod
    def test_all_filtered_map_points(real_client):
        c,mode=real_client;data=c.get('/api/schools',params={'map_points':'true','limit':5,'borough':'Brooklyn'}).json();assert data['total']==439 and len(data['schools'])==5 and len(data['map_points'])==439
        for p in data['map_points']:
            assert {'id','name','lat','lon','map_values','map_indices','sector'}<=set(p) and p['map_values']['traffic']>=0 and ('research_index' in p)==(mode=='research')
            assert not any(k in p for k in ('research','score','rank','unique_id'))

#endregion


class TestStudioExperience:
    """Premium design interactions; preserve the original 714 regression cases."""
    @staticmethod
    @pytest.mark.parametrize('width,height',[(390,844),(1440,900)])
    def test_applied_filters_and_shortcut(browser,api_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,api_client)
            p.keyboard.press('/')
            assert p.locator('#search input').evaluate('e=>e===document.activeElement')
            p.locator('#search input').fill('11215')
            p.locator('#search button').click()
            expect(p.locator('#results')).to_contain_text('2 matching schools')
            expect(p.get_by_role('button',name='Remove Search filter')).to_be_visible()
            p.get_by_role('button',name='Remove Search filter').click()
            expect(p.locator('#results')).to_contain_text('9 matching schools')
            expect(p.locator('.applied-filters')).to_have_count(0)
            assert p.locator('#filters input').input_value()==''
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        finally:p.close()

    @staticmethod
    def test_comparison_csv(browser,api_client):
        import csv
        p=browser.new_page(viewport={'width':1440,'height':900},accept_downloads=True,reduced_motion='reduce')
        try:
            mount(p,api_client)
            click_header_link(p,'nav a[href="#compare"]')
            expect(p.locator('#export-comparison')).to_be_visible()
            with p.expect_download() as captured:
                p.locator('#export-comparison').click()
            download=captured.value
            assert download.suggested_filename=='scholytics-comparison.csv'
            with download.path().open(encoding='utf-8-sig',newline='') as f:
                rows=list(csv.reader(f))
            assert rows[0]==['Scholytics comparison','FICTIONAL DEMONSTRATION DATA']
            assert 'Public safety rankings are not approved' in rows[1][1]
            assert any('Harbor Grove' in cell for row in rows for cell in row)
            assert any(row[0]=='Data completeness' for row in rows)
            assert not any('Remove' in cell for row in rows for cell in row)
        finally:p.close()

    @staticmethod
    def test_home_map_renders_without_scroll(browser,api_client):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
        try:
            mount(p,api_client)
            expect(p.locator('#featured-schools .featured-school').first).to_be_visible()
            assert p.locator('#home-map-preview svg').count()==1
        finally:p.close()

    @staticmethod
    def test_difference_highlighting_and_csv_formula_guard(browser,api_client):
        import csv
        p=browser.new_page(viewport={'width':1440,'height':900},accept_downloads=True,reduced_motion='reduce')
        try:
            mount(p,api_client)
            click_header_link(p,'nav a[href="#compare"]')
            expect(p.locator('#comparison table')).to_be_visible()
            before=p.locator('#comparison tbody tr').count()
            p.locator('#highlight-differences').click()
            expect(p.locator('#highlight-differences')).to_have_attribute('aria-pressed','true')
            assert p.locator('#comparison tr.studio-difference').count()>0
            assert p.locator('#comparison tbody tr').count()==before
            p.locator('#highlight-differences').click()
            expect(p.locator('#comparison tr.studio-difference')).to_have_count(0)
            # Exercise the guard against publisher text beginning with a spreadsheet formula.
            p.locator('#comparison tbody td').first.evaluate("e=>e.textContent=' =1+1'")
            with p.expect_download() as captured:
                p.locator('#export-comparison').click()
            with captured.value.path().open(encoding='utf-8-sig',newline='') as f:
                rows=list(csv.reader(f))
            assert any(cell=="'=1+1" for row in rows for cell in row)
        finally:p.close()


class TestObsidianExperience:
    """Catalog recovery and evidence trust cues."""


    @staticmethod
    def test_catalog_retry(browser,api_client):
        class FailOnce:
            failed=False
            def get(self,path):
                if path=='/api/health' and not self.failed:
                    self.failed=True
                    import httpx
                    return httpx.Response(503,text='temporarily unavailable')
                return api_client.get(path)
        p=browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce')
        try:
            mount(p,FailOnce());expect(p.locator('h1')).to_have_text('School catalog unavailable')
            p.locator('#retry-start').click();expect(p.locator('#search')).to_be_visible()
            expect(p.locator('#status')).to_contain_text('Fictional schools')
        finally:p.close()

    @staticmethod
    def test_evidence_home_examples_are_not_ranked(browser,monkeypatch):
        monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
        with TestClient(app) as c:
            p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
            try:
                mount(p,c);expect(p.locator('#featured-schools .featured-school')).to_have_count(2)
                assert p.locator('#featured-schools .featured-school div > b').all_text_contents()==[r['name'] for r in c.get('/api/schools?borough=Brooklyn&limit=2&sort=name').json()['schools']]
                assert p.locator('#featured-schools .index-badge').count()==0
                assert p.locator('#home-map-preview .marker text').count()==0
                p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/'obsidian-home-1440.png'),full_page=True)
            finally:p.close()

class TestTranscendenceExperience:
    """Evidence field guide: availability is not a ranking or a current condition."""
    @staticmethod
    @pytest.mark.parametrize('width,height,school_id',[(320,780,'PSS-00925569'),(1440,900,'28Q139')])
    def test_field_guide(real,browser,width,height,school_id):
        c,mode=real; school=c.get('/api/schools/'+school_id).json()
        p=browser.new_page(viewport={'width':width,'height':height},accept_downloads=True,reduced_motion='reduce')
        errors=[]; p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,c); p.locator('#search input').fill(school_id);p.locator('#search button').click()
            p.locator(f'button.secondary[data-detail="{school_id}"]').click();guide=p.locator('.evidence-compass');expect(guide).to_be_visible()
            e=school['evidence']; v=[e['traffic']['child_injured_or_killed_200m'],e['traffic']['crashes_200m'],next((r['rate_per_100'] for r in e['incidents']['annual'] if r['year']=='2024-2025'),None),(e['cafeteria'] or {}).get('codes_per_latest_visit'),(e['air'] or {}).get('pm25_ug_m3'),(e['survey']['guardian_q27'] or {}).get('positive_pct')]
            expect(guide.locator('.compass-count strong')).to_have_text(f'{sum(x is not None for x in v)}/6')
            expect(guide.locator('.evidence-strip .reported')).to_have_count(sum(x is not None for x in v))
            guide.locator('summary').focus();p.keyboard.press('Enter');expect(guide.locator('.compass-details')).to_have_attribute('open','')
            assert guide.locator('.compass-item').count()==6
            assert guide.locator('.compass-item[data-reported=false]').count()==sum(x is None for x in v)
            if school_id.startswith('PSS'):
                expect(guide.locator('[data-measure=child] .compass-observation')).to_contain_text(': 0')
                expect(guide.locator('[data-measure=cafeteria] .compass-state')).to_have_text('Not reported')
            assert p.locator('#drawer').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'transcendence-{mode}-guide-{width}.png'))
            with p.expect_download() as got: guide.locator('[data-export-compass]').click()
            text=got.value.path().read_text();assert got.value.suggested_filename=='scholytics-visit-guide.txt'
            assert school['name'] in text and text.count('Ask: ')==6 and 'not a safety score' in text and 'Missing means unknown, not zero' in text
            expect(guide.locator('#compass-feedback')).to_have_text('Visit guide downloaded.')
            p.keyboard.press('Escape');expect(p.locator('#drawer')).not_to_be_visible();assert not errors,errors
        finally:p.close()

    @staticmethod
    def test_comparison_uses_neutral_availability(real,browser):
        c,mode=real;p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
        try:
            mount(p,c);p.locator('#search input').fill('11374');p.locator('#search button').click();expect(p.locator('.school')).to_have_count(7)
            for id in ['28Q139','PSS-00925569']:p.locator(f'.school [data-add="{id}"]').click()
            click_header_link(p,'nav a[href="#compare"]');expect(p.locator('.overview-schools article')).to_have_count(2)
            expect(p.locator('.overview-schools .index-badge')).to_have_count(0)
            expect(p.locator('.overview-schools .evidence-strip')).to_have_count(2)
            expect(p.locator('.overview-schools article').filter(has_text='Resurrection').locator('.evidence-strip .reported')).to_have_count(3)
            expect(p.locator('.overview-schools article').filter(has_text='Resurrection')).to_contain_text('3/6')
            expect(p.locator('#comparison table')).to_be_visible();assert 'Relative index' not in p.locator('#comparison table').inner_text()
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'transcendence-{mode}-comparison.png'),full_page=True)
        finally:p.close()

    @staticmethod
    def test_demo_does_not_present_real_field_guide(browser,api_client):
        p=browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce')
        try:
            mount(p,api_client);p.locator('#search input').fill('11215');p.locator('#search button').click();p.locator('.school button[data-detail]').first.click();expect(p.locator('#drawer')).to_be_visible()
            expect(p.locator('.evidence-compass')).to_have_count(0);expect(p.locator('#drawer')).to_contain_text('Fictional demonstration record')
        finally:p.close()

class TestChromaDesignSystem:
    """Design governance: palette, responsive roles, contrast and semantics."""
    @staticmethod
    def test_color_governance():
        css=(ROOT/'theme/scholytics.css').read_text()
        base,rest=css.split('/* #region 01',1)
        tokens=dict(re.findall(r'--ch-([a-z0-9-]+):\s*(#[a-fA-F0-9]{6,8});',base))
        assert {k:tokens[k].lower() for k in ('royal','action','gold','gray','white')}=={'royal':'#1e3a8a','action':'#2563eb','gold':'#f4b942','gray':'#f1f5f9','white':'#ffffff'}
        assert not re.findall(r'#[a-fA-F0-9]{3,8}\b',rest), 'Color literals belong in the Chroma token block'
        assert '--font-family: Inter, system-ui, Arial, sans-serif' in base
        # Scientific colors carry documented meanings; neutral map colors must come from the palette.
        allowed=set(v.lower() for v in tokens.values())|{'#19623c','#39793e','#836600','#a34b12','#b22730','#555','#666','#19623c22','#278449','#83b949','#e0b43d','#d87b2a','#b62d38','#fff'}
        js=(ROOT/'web/assets/app.js').read_text()
        assert set(x.lower() for x in re.findall(r'#[a-fA-F0-9]{3,8}\b',js))<=allowed
        assert all(x in js for x in ('#19623c','#39793e','#836600','#a34b12','#b22730','#278449','#83b949','#e0b43d','#d87b2a','#b62d38'))
        logo=(ROOT/'web/assets/scholytics.svg').read_text()
        assert set(x.lower() for x in re.findall(r'#[a-fA-F0-9]{6}\b',logo))<=set(v.lower() for v in tokens.values())
        def lum(h):
            v=[int(h[i:i+2],16)/255 for i in (1,3,5)]
            return sum(w*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for w,x in zip((.2126,.7152,.0722),v))
        for a,b in [('royal','gold'),('royal','white'),('royal','gray'),('blue-strong','white'),('blue-strong','gray'),('white','action'),('white','action-hover'),('white','text-muted'),('navy','gold')]:
            a,b=sorted((lum(tokens[a]),lum(tokens[b])))
            assert (b+.05)/(a+.05)>=4.5

    @staticmethod
    @pytest.mark.parametrize('width,height,size,logo',[(320,780,30,20),(768,1024,36,20),(1440,900,45,20)])
    def test_responsive_roles(browser,api_client,width,height,size,logo):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,api_client)
            for route in ROUTES:
                if route!='home':click_header_link(p,f'nav a[href="#{route}"]')
                expect(p.locator(DEMO_READY[route]).first).to_be_visible()
                assert p.locator('h1').evaluate('e=>parseFloat(getComputedStyle(e).fontSize)')==(size if route=='home' else 30 if width<=1180 else 36)
                assert p.locator('header .brand-name').evaluate('e=>parseFloat(getComputedStyle(e).fontSize)')==logo
                assert p.locator('header').evaluate('e=>getComputedStyle(e).backgroundColor')=='rgb(30, 58, 138)'
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            p.keyboard.press('Tab'); p.locator('header .brand').focus(); assert p.locator('header .brand').evaluate('e=>e.matches(":focus-visible") && getComputedStyle(e).outlineStyle==="solid"')
        finally:p.close()

class TestLuminousPurity:
    """Button governance, input modalities and non-decorative feedback."""
    @staticmethod
    def test_no_ornamental_symbols_and_shared_tokens():
        paths=[ROOT/'web/assets/app.js', ROOT/'theme/scholytics.css', ROOT/'web/index.html', ROOT/'web/api-reference.html', ROOT/'web/assets/scholytics.svg']
        forbidden='✦✧★☆✨🌟⭐◆◇✶✷✴✵✸✹✺✻✼✽✾✿❇❈❉❊❋'
        for p in paths:
            s=p.read_text()
            assert not any(c in s for c in forbidden), p.name
            assert not re.search(r'(?:icon|class)[\w ="\'-]*(?:sparkle|twinkle|magic-wand)',s,re.I),p.name
        css=paths[1].read_text()
        assert '--light-radius:999px' in css and '@keyframes scholytics-light-release' in css
        assert 'prefers-reduced-motion:reduce' in css and 'forced-colors:active' in css

    @staticmethod
    def test_pointer_light_and_keyboard(browser,api_client):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='no-preference')
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,api_client)
            b=p.locator('#search button').first; expect(b).to_be_visible()
            p.mouse.move(1,1)
            base=b.evaluate('e=>getComputedStyle(e).boxShadow')
            r=b.bounding_box()
            assert b.evaluate('e=>parseFloat(getComputedStyle(e).borderRadius)')>=100
            p.mouse.move(r['x']+r['width']*.22,r['y']+r['height']*.45)
            p.wait_for_function("document.querySelector('#search button').style.getPropertyValue('--light-x')!==''")
            x=float(b.evaluate("e=>e.style.getPropertyValue('--light-x')").rstrip('%'));assert 10<x<35
            p.mouse.move(r['x']+r['width']*.78,r['y']+r['height']*.45)
            p.wait_for_function("parseFloat(document.querySelector('#search button').style.getPropertyValue('--light-x'))>65")
            p.wait_for_timeout(260);assert b.evaluate('e=>getComputedStyle(e).boxShadow')!=base
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots/luminous-home-hover.png'))
            p.mouse.move(1,1);p.wait_for_function("document.querySelector('#search button').style.getPropertyValue('--light-x')===''" )
            p.keyboard.press('Tab');b.focus();assert b.evaluate('e=>e.matches(":focus-visible") && getComputedStyle(e).outlineStyle==="solid"')
            p.locator('#search input').fill('11215');b.focus();p.keyboard.press('Enter');expect(p.locator('.school')).to_have_count(2)
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots/luminous-map.png'))
            assert not errors,errors
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('width,height,touch',[(320,780,True),(768,1024,True),(1440,900,False)])
    def test_route_controls_and_reduced_motion(browser,api_client,width,height,touch):
        p=browser.new_page(viewport={'width':width,'height':height},has_touch=touch,reduced_motion='reduce')
        try:
            mount(p,api_client)
            if touch: p.locator('#search button').first.tap()
            else: p.locator('#search button').first.click()
            expect(p.locator('.school').first).to_be_visible()
            for route in ('home','map','compare','method'):
                click_header_link(p,f'nav a[href="#{route}"]');expect(p.locator(DEMO_READY[route]).first).to_be_visible()
                bad=p.evaluate('''()=>[...document.querySelectorAll('button,.button')].filter(e=>e.getClientRects().length).filter(e=>{const c=getComputedStyle(e);return c.animationName!=='none'||c.transitionDuration.split(',').some(x=>parseFloat(x)>0)||(!e.textContent.trim()&&!e.getAttribute('aria-label'))}).map(e=>e.outerHTML.slice(0,100))''')
                assert not bad,bad
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            open_compass_from_navigation(p)
            p.locator('#family-compass-clear').click()
            disabled = p.locator('#family-compass-export')
            expect(disabled).to_be_disabled()
            assert disabled.evaluate('e=>getComputedStyle(e).boxShadow==="none" && getComputedStyle(e).animationName==="none"')
        finally:p.close()

    @staticmethod
    def test_pulse_is_bounded_and_nonblocking(browser,api_client):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='no-preference')
        try:
            mount(p,api_client);click_header_link(p,'nav a[href="#map"]');expect(p.locator('.school')).to_have_count(9)
            b=p.locator('#zin');b.click();assert b.evaluate('e=>e.classList.contains("light-release")')
            b.click();assert b.evaluate('e=>e.getAnimations().filter(a=>a.animationName==="scholytics-light-release").length<=1')
            p.wait_for_function("!document.querySelector('#zin').classList.contains('light-release')",timeout=2000)
            p.emulate_media(reduced_motion='reduce');b.click();assert not b.evaluate('e=>e.classList.contains("light-release")')
        finally:p.close()

    @staticmethod
    def test_forced_colors_and_reduced_motion_pressed(browser,api_client):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
        try:
            mount(p,api_client);b=p.locator('#search button').first;expect(b).to_be_visible()
            b.hover();p.mouse.down()
            assert b.evaluate('e=>getComputedStyle(e).transform==="none" && getComputedStyle(e).animationName==="none"')
            # Release away from the button, so this test does not submit the search.
            p.mouse.move(1,1);p.mouse.up()
            p.emulate_media(forced_colors='active',reduced_motion='reduce');p.keyboard.press('Tab');b.focus()
            assert b.evaluate('e=>getComputedStyle(e).backgroundImage==="none" && getComputedStyle(e).outlineStyle==="solid" && getComputedStyle(e).boxShadow==="none"')
            b.hover();assert b.evaluate('e=>getComputedStyle(e).backgroundImage==="none" && getComputedStyle(e).boxShadow==="none"')
        finally:p.close()

class TestFinalRelease:
    """Privacy and safe defaults."""

    @staticmethod
    @pytest.mark.parametrize('width,height',[(320,780),(768,1024),(1440,900)])
    def test_privacy_page(browser,api_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,api_client);p.evaluate('location.hash = "privacy"')
            expect(p.locator('h1')).to_have_text('Privacy & data use')
            expect(p.locator('main')).to_contain_text('Downloaded visit guides remain on your device')
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'final-privacy-{width}.png'),full_page=True)
            p.locator('.privacy-page a[href="#method"]').click();expect(p.locator('#source-summary')).to_be_visible()
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('consent',['true',1,False,None])
    def test_geocode_validation_privacy(real,monkeypatch,consent):
        c,_=real
        from app import geocode
        monkeypatch.setattr(geocode,'lookup',lambda a:pytest.fail('Invalid consent must not contact provider'))
        secret='PRIVATE ADDRESS '+('x'*160)
        response=c.post('/api/geocode',json={'address':secret,'consent':consent})
        assert response.status_code==422 and 'PRIVATE ADDRESS' not in response.text
        assert c.post('/api/geocode',json={'address':'Example address','consent':consent}).status_code==422

    @staticmethod
    def test_geocode_malformed_provider_records():
        from app.geocode import parse_candidates
        valid={'type':'Feature','geometry':{'type':'Point','coordinates':[-73.864,40.728]},'properties':{'label':'Fixture','layer':'address'}}
        assert parse_candidates({'type':'FeatureCollection','features':[None,{}, {'type':'Feature','geometry':3},valid]})==[{'label':'Fixture','lat':40.728,'lon':-73.864}]

    @staticmethod
    @pytest.mark.parametrize('argv,expected',[(['run'],'evidence'),(['run','--mode','research'],'research'),(['start','--mode','research','--skip-tests'],'research')])
    def test_default_and_explicit_research_mode(monkeypatch,launcher,argv,expected):
        calls=[];monkeypatch.setattr(sys,'argv',[Path(launcher.__file__).name,'--system-python',*argv]);monkeypatch.setattr(launcher,'run',lambda *a,**kw:0)
        monkeypatch.setattr(launcher,'launch_server',lambda py,mode,host,port:calls.append(mode) or 0)
        assert launcher.main()==0 and calls==[expected]

class TestMastheadRefinement:
    """Header-specific typography exception and shared luminous navigation."""
    @staticmethod
    @pytest.mark.parametrize('width,height',[(320,780),(390,844),(768,1024),(1180,820),(1181,820),(1440,900),(2048,1100)])
    def test_compact_navigation_targets(browser,api_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce',has_touch=width<=760)
        try:
            mount(p,api_client)
            toggle=p.locator('.masthead-menu-toggle')
            if width<=1180:
                expect(toggle).to_be_visible();toggle.click()
                expect(toggle).to_have_attribute('aria-expanded','true')
            else:expect(toggle).not_to_be_visible()
            links=p.locator('header nav a')
            assert links.count()==4
            for a in links.all():
                expect(a).to_be_visible()
                s=a.evaluate('e=>({size:parseFloat(getComputedStyle(e).fontSize),height:e.getBoundingClientRect().height,radius:parseFloat(getComputedStyle(e).borderRadius),motion:getComputedStyle(e).animationName,transition:getComputedStyle(e).transitionDuration})')
                # Navigation uses the shared 14px medium role at all widths.
                assert s['size']==14,s
                assert s['height']>=44 and s['radius']>=100 and s['motion']=='none',s
                assert all(float(x.strip().removesuffix('s'))==0 for x in s['transition'].split(',')),s
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'masthead-{width}.png'))
            p.locator('header nav a[href="#map"]').click()
            expect(p.locator('header nav a[aria-current=page]')).to_have_attribute('href','#map')
            if width<=1180:expect(toggle).to_have_attribute('aria-expanded','false')
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        finally:p.close()

    @staticmethod
    def test_pointer_keyboard_and_contrast(browser,api_client):
        p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='no-preference')
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,api_client)
            a=p.locator('header nav a[href="#map"]');r=a.bounding_box()
            p.mouse.move(r['x']+r['width']*.2,r['y']+r['height']*.5)
            p.wait_for_function("parseFloat(document.querySelector('header nav a[href=\"#map\"]').style.getPropertyValue('--light-x'))<40")
            p.mouse.move(r['x']+r['width']*.8,r['y']+r['height']*.5)
            p.wait_for_function("parseFloat(document.querySelector('header nav a[href=\"#map\"]').style.getPropertyValue('--light-x'))>60")
            p.screenshot(path=str(ROOT/'artifacts/qa/screenshots/masthead-hover.png'))
            p.mouse.move(1,1)
            p.wait_for_function("!document.querySelector('header nav a[href=\"#map\"]').style.getPropertyValue('--light-x')")
            p.keyboard.press('Tab');a.focus()
            assert a.evaluate('e=>e.matches(":focus-visible") && getComputedStyle(e).outlineStyle==="solid"')
            p.keyboard.press('Enter');expect(p.locator('header nav a[aria-current=page]')).to_have_attribute('href','#map')
            p.wait_for_function("!document.querySelector('header nav a[href=\"#map\"]').classList.contains('light-release')",timeout=2000)
            p.emulate_media(forced_colors='active',reduced_motion='reduce')
            a.hover();assert a.evaluate('e=>getComputedStyle(e).backgroundImage==="none" && getComputedStyle(e).boxShadow==="none" && getComputedStyle(e).animationName==="none"')
            assert not errors,errors
        finally:p.close()

class TestCompactMastheadDisclosure:
    """The menu must not stretch into oversized equal-width tablet tiles."""
    @staticmethod
    @pytest.mark.parametrize('width',[320,390,639,640,720,768,1024,1180])
    def test_intrinsic_links_or_bounded_phone_menu(browser,api_client,width):
        p=browser.new_page(viewport={'width':width,'height':900},reduced_motion='reduce')
        try:
            mount(p,api_client)
            toggle=p.locator('.masthead-menu-toggle');toggle.click()
            nav=p.locator('header nav');expect(nav).to_be_visible()
            boxes=nav.locator('a').evaluate_all('els=>els.map(e=>({y:e.getBoundingClientRect().top,w:e.getBoundingClientRect().width,h:e.getBoundingClientRect().height,scroll:e.scrollWidth,client:e.clientWidth}))')
            assert len(boxes)==4 and all(b['h']>=44 and b['scroll']<=b['client']+1 for b in boxes),boxes
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            if width>=640:
                assert len({round(b['y']) for b in boxes})==1,boxes
                assert boxes[0]['w']<120 and max(b['w'] for b in boxes)<300,boxes
            else:
                assert len({round(b['y']) for b in boxes})==4,boxes
                assert nav.bounding_box()['width']<=291
            p.keyboard.press('Escape');expect(nav).not_to_be_visible();expect(toggle).to_be_focused()
            toggle.click();nav.locator('a[href="#map"]').click();expect(toggle).to_have_attribute('aria-expanded','false')
            expect(nav.locator('[aria-current=page]')).to_have_attribute('href','#map')
        finally:p.close()


class TestChromaRuntime:
    """Brand roles in the rendered interface, including neutral map colors."""
    @staticmethod
    @pytest.mark.parametrize('width,height',[(390,844),(768,1024),(1440,900)])
    def test_rendered_roles(browser,api_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,api_client)
            assert p.locator('header').evaluate('e=>getComputedStyle(e).backgroundColor')=='rgb(30, 58, 138)'
            search=p.locator('#search button').first
            assert search.evaluate('e=>getComputedStyle(e).backgroundColor')=='rgb(244, 185, 66)'
            assert search.evaluate('e=>getComputedStyle(e).color')=='rgb(20, 38, 80)'
            assert p.locator('#search input').evaluate('e=>getComputedStyle(e).backgroundColor')=='rgb(255, 255, 255)'
            # The current spatial design uses the original gray and soft blue in a visible gradient.
            background=p.locator('main').evaluate('e=>getComputedStyle(e).backgroundImage')
            assert background.startswith('linear-gradient(') and 'rgb(241, 245, 249)' in background and 'rgb(219, 234, 254)' in background
            assert p.locator('#home-map-preview svg > rect').evaluate('e=>getComputedStyle(e).fill')=='rgb(219, 234, 254)'
            toggle=p.locator('.masthead-menu-toggle')
            if toggle.is_visible():toggle.click()
            active=p.locator('header nav a[aria-current=page]')
            assert active.evaluate('e=>getComputedStyle(e).backgroundColor')=='rgb(37, 99, 235)'
            assert active.evaluate('e=>getComputedStyle(e).color')=='rgb(255, 255, 255)'
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        finally:p.close()

class TestFamilyCompass:
    """Personal priorities change questions, never school ranks."""
    @staticmethod
    @pytest.mark.parametrize('width,height',[(320,780),(768,1024),(1440,900)])
    def test_priorities_and_demo(browser,api_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},accept_downloads=True,reduced_motion='reduce')
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            p.evaluate('''()=>{const values={};Object.defineProperty(window,'localStorage',{value:{getItem:k=>values[k]??null,setItem:(k,v)=>values[k]=v}})}''')
            mount(p,api_client);open_compass_from_navigation(p)
            expect(p.locator('h1')).to_have_text('Scholytics Compass')
            expect(p.locator('[data-family-priority]:checked')).to_have_count(2)
            expect(p.locator('[data-family-priority=academics]')).to_be_checked();expect(p.locator('[data-family-priority=environment]')).to_be_checked()
            p.locator('[data-family-priority=transport]').check();expect(p.locator('.family-compass-topic')).to_have_count(3)
            assert p.evaluate('JSON.parse(localStorage.getItem("scholytics-family-compass-v1-demo"))')==['academics','transport','environment']
            assert p.evaluate('localStorage.getItem("scholytics-family-compass-v1-evidence")') is None
            p.locator('#family-compass-clear').click();expect(p.locator('#family-compass-export')).to_be_disabled()
            p.locator('#family-compass-reset').click();expect(p.locator('.family-compass-topic')).to_have_count(2)
            p.locator('#family-compass-search input').fill('11215');p.locator('#family-compass-search button').click();expect(p.locator('[data-family-school]').first).to_be_visible()
            names=p.locator('[data-family-school] strong').all_text_contents();assert names==sorted(names,key=str.casefold)
            p.locator('[data-family-school]').first.click();expect(p.locator('.family-compass-selected h3')).to_have_text(names[0]);expect(p.locator('.family-compass-topic .family-compass-note').first).to_contain_text('No verified evidence')
            assert p.locator('.family-compass-observations').count()==0
            with p.expect_download() as got:p.locator('#family-compass-export').click()
            text=got.value.path().read_text();assert 'Fictional demonstration' in text and 'Academic programs' in text and 'School environment' in text and 'Missing means unknown, not zero' in text
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors,errors
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('school_id',['PSS-00925569','28Q139','01M140'])
    def test_real_evidence_and_detail_entry(real,browser,school_id):
        c,data_mode=real;s=c.get('/api/schools/'+school_id).json()
        p=browser.new_page(viewport={'width':1440,'height':900},accept_downloads=True,reduced_motion='reduce')
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,c);p.locator('#search input').fill(school_id);p.locator('#search button').click()
            p.locator(f'button.secondary[data-detail="{school_id}"]').click();expect(p.locator('[data-open-family-compass]')).to_be_visible()
            p.locator('[data-open-family-compass]').click();expect(p.locator('h1')).to_have_text('Scholytics Compass');expect(p.locator('.family-compass-selected h3')).to_have_text(s['name'])
            expect(p.locator('.family-compass-observations dd')).to_have_count(7)
            expect(p.locator('.family-compass-observations dd').first).to_contain_text('Fall 2026')
            if s.get('program_evidence'):
                for name in s['program_evidence']:expect(p.locator('.family-compass-observations dd').first).to_contain_text(name)
                expect(p.locator('.family-compass-excerpts')).to_be_visible()
            if school_id.startswith('PSS'):
                expect(p.locator('.family-compass-observations dd').nth(1).locator('strong')).to_have_text('0')
                expect(p.locator('.family-compass-observations dd').nth(4).locator('strong')).to_have_text('Not reported')
            with p.expect_download() as got:p.locator('#family-compass-export').click()
            text=got.value.path().read_text();assert s['name'] in text and 'not scores or rankings' in text and '2023-25' in text and 'exploratory index' not in text.lower()
            p.locator('[data-family-priority=environment]').uncheck();expect(p.locator('.family-compass-topic')).to_have_count(1);expect(p.locator('.family-compass-observations dd')).to_have_count(1)
            p.locator('.family-compass-selected [data-detail]').click();expect(p.locator('[data-open-family-compass]')).to_be_visible();expect(p.locator('#drawer')).to_be_visible()
            assert not errors,errors
        finally:p.close()

    @staticmethod
    def test_storage_unavailable_and_empty_search(browser,api_client):
        p=browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce')
        try:
            p.evaluate('''()=>Object.defineProperty(window,'localStorage',{get(){throw new Error('blocked')}})''')
            mount(p,api_client);open_compass_from_navigation(p)
            expect(p.locator('#family-compass-storage')).to_contain_text('Browser storage unavailable')
            p.locator('[data-family-priority=academics]').uncheck();expect(p.locator('.family-compass-topic')).to_have_count(1)
            p.locator('#family-compass-search input').fill('No matching school xyz123');p.locator('#family-compass-search button').click();expect(p.locator('#family-compass-search-status')).to_contain_text('No matches')
            p.locator('.family-compass-page a[href="#map"]').click();open_compass_from_navigation(p);expect(p.locator('[data-family-priority=academics]')).not_to_be_checked()
        finally:p.close()


class TestBrandAndFooter:
    @staticmethod
    def test_wordmark_and_footer_follow_navigation_breakpoint(browser, api_client):
        page = browser.new_page(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        try:
            mount(page, api_client)
            toggle = page.locator('.masthead-menu-toggle')
            about = page.locator('.footer-about')
            footer_grid = page.locator('.footer-grid')
            offsets = [0, 5, 7, 9, 11, 13, 15, 17, 19, 21]
            for width in (320, 375, 390, 414, 480, 600, 639, 640, 649, 650, 760, 761, 768, 820, 1024, 1179, 1180, 1181, 1280, 1440, 1920, 390):
                page.set_viewport_size({'width': width, 'height': 844 if width < 650 else 900})
                compact = width <= 1180
                assert toggle.is_visible() == compact, width
                assert about.is_visible() != compact, width
                if compact:
                    assert about.evaluate('element => element.getClientRects().length') == 0
                assert footer_grid.is_visible() != compact, width
                assert page.locator('footer .footer-grid > div:visible').count() == (0 if compact else 4)
                assert page.locator('footer .footer-grid > div:visible').evaluate_all('elements => elements.every(element => getComputedStyle(element).textAlign === "center")')
                assert page.locator('footer a[href="#compass"]').count() == 0
                assert page.locator('.footer-legal, .footer-credits').count() == 0
                assert page.locator('footer').is_visible() != compact
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
                for selector, baseline in [('header .brand-name', 26 if width <= 760 else 36), ('footer .brand-name', 22)]:
                    wordmark = page.locator(selector)
                    assert wordmark.text_content() == 'SCHOLYTICS'
                    first_size = baseline + 2
                    drop = min(21, first_size - 12)
                    if compact and selector.startswith('footer'):
                        assert wordmark.is_hidden()
                        continue
                    sizes = wordmark.locator('span').evaluate_all('letters => letters.map(letter => parseFloat(getComputedStyle(letter).fontSize))')
                    assert sizes == [30,24,20,20,18,18,16,16,14,14], (width, selector)
                    assert wordmark.locator('small').count() == 0
                    assert wordmark.locator('span').evaluate_all('letters => letters.every(letter => getComputedStyle(letter).color === "rgb(244, 185, 66)")')
                expect(page.locator('header .brand')).to_have_accessible_name('SCHOLYTICS home')
                if compact and width in (320, 640, 768, 1180):
                    toggle.click()
                    expect(toggle).to_have_attribute('aria-expanded', 'true')
                    assert not footer_grid.is_visible()
                    assert page.locator('.footer-legal, .footer-credits').count() == 0
                    toggle.click()
                    expect(toggle).to_have_attribute('aria-expanded', 'false')
                    assert not footer_grid.is_visible()
                    assert page.locator('.footer-legal, .footer-credits').count() == 0
            assert not errors, errors
        finally:
            page.close()

    @staticmethod
    def test_removed_feature_leaves_existing_local_data_untouched(browser, api_client):
        page = browser.new_page(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
        try:
            page.evaluate('''() => {
                const values = {'scholytics-notebook-v1-demo': '[{"id":"DEMO-01","note":"legacy data"}]'};
                Object.defineProperty(window, 'localStorage', {value: {
                    getItem: key => values[key] ?? null,
                    setItem: (key, value) => { values[key] = value; },
                    removeItem: key => { delete values[key]; }
                }});
            }''')
            mount(page, api_client)
            assert page.locator('[data-open-notebook], [data-save-notebook]').count() == 0
            open_compass_from_navigation(page)
            expect(page.locator('h1')).to_have_text('Scholytics Compass')
            page.locator('#family-compass-search input').fill('11215')
            page.locator('#family-compass-search button').click()
            page.locator('[data-family-school]').first.click()
            page.locator('.family-compass-selected [data-detail]').click()
            expect(page.locator('[data-open-family-compass]')).to_be_visible()
            assert page.locator('[data-save-notebook], [data-open-notebook], #notebook-form').count() == 0
            assert page.evaluate('JSON.parse(localStorage.getItem("scholytics-notebook-v1-demo"))[0].note') == 'legacy data'
        finally:
            page.close()


class TestStationaryWordmark:
    @staticmethod
    def test_gold_wordmark_remains_stationary_at_all_widths(browser, api_client):
        page = browser.new_page(viewport={'width':1440,'height':900}, reduced_motion='no-preference')
        try:
            mount(page, api_client)
            for width in (320,375,390,414,480,600,639,640,649,650,760,761,768,820,1024,1179,1180,1181,1280,1440,1920):
                page.set_viewport_size({'width':width,'height':900})
                page.wait_for_timeout(30)
                results = page.locator('.brand-name:visible').evaluate_all('''marks => marks.map(mark => {
                    const letters = [...mark.children];
                    const last = letters.at(-1), style = getComputedStyle(last);
                    return {name:mark.textContent, colors:letters.map(e=>getComputedStyle(e).color),
                        animations:last.getAnimations().length, transform:style.transform,
                        font:style.fontFamily, firstFont:getComputedStyle(letters[0]).fontFamily,
                        weight:style.fontWeight, firstWeight:getComputedStyle(letters[0]).fontWeight};
                })''')
                assert results
                for result in results:
                    assert result['name'] == 'SCHOLYTICS'
                    assert set(result['colors']) == {'rgb(244, 185, 66)'}
                    assert result['animations'] == 0 and result['transform'] == 'none'
                    assert result['font'] == result['firstFont'] and result['weight'] == result['firstWeight']
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            expect(page.locator('header .brand')).to_have_accessible_name('SCHOLYTICS home')
            for media in ('reduce','no-preference'):
                page.emulate_media(reduced_motion=media)
                assert page.locator('header .brand-name > span:last-child').evaluate('e=>e.getAnimations().length===0 && getComputedStyle(e).color==="rgb(244, 185, 66)"')
        finally:
            page.close()


class TestExpandedCovers:
    @staticmethod
    @pytest.mark.parametrize('width,height',[(320,780),(390,844),(768,1024),(1024,768),(1180,820),(1181,820),(1280,800),(1440,900),(1920,1080)])
    def test_header_measurements_and_cover_width(browser, editorial_client, width, height):
        page = browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        try:
            mount(page,editorial_client)
            for route,banner,copy in [('map','.map-stage > .stage-heading','.stage-heading > div'),('compare','.filmstrip-banner','.compare-hero-copy'),('method','.research-banner','.research-intro')]:
                click_header_link(page,f'nav a[href="#{route}"]')
                expect(page.locator(RESEARCH_READY[route]).first).to_be_visible()
                page.wait_for_function("Math.abs(parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--masthead-height'))-document.querySelector('header').getBoundingClientRect().height)<.1")
                header = page.locator('header').bounding_box()
                assert header['height'] == pytest.approx(69.3 if width>1180 else 64.05,abs=.1)
                assert page.evaluate("Math.abs(parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-height'))-document.querySelector('header').getBoundingClientRect().height)<.1")
                if width>1180:
                    share = page.locator(banner).evaluate('''(el,sel)=>{const cs=getComputedStyle(el);const available=el.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight);return el.querySelector(sel).getBoundingClientRect().width/available} ''',copy)
                    assert (.74 if route=='map' else .80)<=share<=.851,(route,width,share)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                if route=='map' and width>1180:
                    assert page.locator(banner).evaluate("""e=>{const a=e.firstElementChild.getBoundingClientRect(),b=e.querySelector('.button').getBoundingClientRect();return a.right<=b.left+.5||a.bottom<=b.top+.5;}""")
                assert not errors,errors
        finally:
            page.close()


class TestInstitutionalFooter:
    @staticmethod
    def test_all_internal_footer_destinations(browser, api_client):
        page = browser.new_page(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        try:
            mount(page, api_client)
            links = page.locator('footer a[href^="#"]:not(.brand)').evaluate_all('nodes => nodes.map(a => a.getAttribute("href"))')
            assert len(links) == len(set(links)) == 7
            for href in links:
                page.locator(f'footer a[href="{href}"]:not(.brand)').click()
                route, _, section = href[1:].partition('/')
                expect(page.locator('main')).to_have_attribute('data-page', route)
                if section:
                    target = page.locator(f'main [id="{section}"]')
                    expect(target).to_be_visible()
                    expect(target).to_be_focused()
            assert page.locator('footer .footer-credits, footer .footer-legal').count() == 0
            assert not errors, errors
        finally:
            page.close()

    @staticmethod
    def test_four_columns_and_hidden_compact_footer_at_all_breakpoints(browser, api_client):
        page = browser.new_page(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
        try:
            mount(page, api_client)
            assert page.locator('footer > div').count() == 1
            assert page.locator('footer .footer-grid > div').count() == 4
            for width in (320,390,479,480,767,768,1024,1179,1180,1181,1440,1920,390,1440):
                page.set_viewport_size({'width': width, 'height': 900})
                compact = width <= 1180
                grid = page.locator('.footer-grid')
                assert page.locator('.masthead-menu-toggle').is_visible() == compact
                assert grid.is_visible() != compact
                if compact:
                    assert grid.evaluate('e=>e.getClientRects().length') == 0
                    assert page.locator('footer > div:visible').count() == 0
                else:
                    assert grid.evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length') == 4
                assert page.locator('footer').is_visible() != compact
                assert page.locator('.footer-legal, .footer-credits').count() == 0
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        finally:
            page.close()

    @staticmethod
    def test_wordmark_gap(browser, api_client):
        page = browser.new_page(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
        try:
            mount(page, api_client)
            for width in (320, 390, 479, 480, 600, 768, 1180, 1181, 1440, 1920, 2560):
                page.set_viewport_size({'width': width, 'height': 900})
                for mark in page.locator('.brand-name:visible').all():
                    assert mark.evaluate('''e => {
                        const brand = e.closest('.brand'), icon = brand.querySelector('img');
                        const style = getComputedStyle(brand);
                        const actualGap = e.getBoundingClientRect().left - icon.getBoundingClientRect().right;
                        return style.display === 'flex' && style.alignItems === 'center' &&
                            style.justifyContent === 'flex-start' && style.columnGap === '8px' &&
                            getComputedStyle(e).marginInlineStart === '0px' && Math.abs(actualGap - 8) < 0.5;
                    }'''), width
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        finally:
            page.close()


    @staticmethod
    @pytest.mark.parametrize('width', [320, 390, 1181, 1440])
    def test_institutional_pages_share_editorial_layout(browser, api_client, width):
        page = browser.new_page(viewport={'width': width, 'height': 900}, reduced_motion='reduce')
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        routes = {
            'about': 'About the Project', 'about/research-team': 'Research Team',
            'about/contact': 'Contact Information', 'about/data-issues': 'Report a Data Issue',
            'privacy': 'Privacy & data use', 'terms': 'Terms of Use',
            'accessibility': 'Accessibility', 'disclaimer': 'Disclaimer',
        }
        try:
            mount(page, api_client)
            assert page.locator('footer a[href="#compass"], footer a[href="#api-info"]').count() == 0
            for route, title in routes.items():
                page.evaluate('route => location.hash = route', route)
                expect(page.locator('main h1')).to_have_text(title)
                expect(page.locator('main .editorial-heading')).to_be_visible()
                assert page.locator('main .institutional-card').count() >= 2
                expect(page.locator('main .institutional-nav [aria-current="page"]')).to_have_attribute('href', '#' + route)
                assert page.title() == title + ' | Scholytics'
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, route)
            assert not errors, errors
        finally:
            page.close()


    @staticmethod
    @pytest.mark.parametrize('width', [320, 390, 768, 1440])
    def test_research_profiles_and_contact_channels(browser, api_client, width):
        profiles = {
            'Brandon Ljikovic': 'https://www.linkedin.com/in/brandon-ljikovic-4b77b3222/',
            'Simon Zheng': 'https://www.linkedin.com/in/simonzheng0/',
            'Aakash Gharti Chhetri': 'https://www.linkedin.com/in/aakash-gharti-chhetri/',
        }
        page = browser.new_page(viewport={'width': width, 'height': 900}, reduced_motion='reduce')
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        try:
            mount(page, api_client)
            page.evaluate('location.hash = "about/research-team"')
            expect(page.locator('main h1')).to_have_text('Research Team')
            expect(page.locator('main .researcher-card')).to_have_count(3)
            for name, url in profiles.items():
                card = page.locator('main .researcher-card').filter(has=page.get_by_role('heading', name=name, exact=True))
                link = card.locator('a.researcher-link')
                expect(link).to_have_attribute('href', url)
                expect(link).to_have_attribute('target', '_blank')
                expect(link).to_have_attribute('rel', 'noopener noreferrer')
                expect(link).to_have_accessible_name(f'LinkedIn profile: {name} (opens in a new tab)')
                assert link.bounding_box()['height'] >= 44
            expect(page.locator('main')).to_contain_text('Individual qualifications and technical specialties remain unconfirmed')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.get_by_role('link', name='Research inquiries', exact=True).click()
            expect(page.locator('main h1')).to_have_text('Contact Information')
            for name, url in profiles.items():
                link = page.get_by_role('link', name=f'Connect on LinkedIn: {name} (opens in a new tab)')
                expect(link).to_have_attribute('href', url)
                expect(link).to_have_attribute('rel', 'noopener noreferrer')
            expect(page.locator('main')).to_contain_text('No dedicated project inbox or submission form is available')
            assert page.locator('main a[href^="mailto:"], main form').count() == 0
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors, errors
        finally:
            page.close()


class TestAboutEditorialRefinement:
    @staticmethod
    @pytest.mark.parametrize('width', [320, 390, 768, 1180, 1181, 1440, 1920])
    def test_about_layout_and_footer_alignment(browser, api_client, width):
        page = browser.new_page(viewport={'width': width, 'height': 900}, reduced_motion='reduce')
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        try:
            mount(page, api_client)
            routes = {'about': '.about-story', 'about/research-team': '.about-research-directory',
                      'about/contact': '.about-contact-layout', 'about/data-issues': '.about-issue-layout'}
            for route, selector in routes.items():
                page.evaluate('route => location.hash = route', route)
                expect(page.locator(selector)).to_be_visible()
                expect(page.locator('.about-editorial .institutional-nav [aria-current="page"]')).to_have_attribute('href', '#' + route)
                assert page.locator('main .panel.institutional-card').count() == 0
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, route)
                assert page.locator('main .institutional-cover').evaluate('e => e.getBoundingClientRect().height >= 240')
                assert page.evaluate('scrollY === 0'), (width, route)
            assert page.locator('.footer-grid').is_visible() == (width > 1180)
            if width > 1180:
                assert page.locator('.footer-grid h3').evaluate_all("""headings => {
                    const tops = headings.map(h => h.getBoundingClientRect().top);
                    return Math.max(...tops) - Math.min(...tops) < 1;
                }""")
            assert page.locator('.footer-legal, .footer-credits').count() == 0
            assert not errors, errors
        finally:
            page.close()


class TestMethodContributors:
    @staticmethod
    @pytest.mark.parametrize('width', [320, 390, 768, 1180, 1181, 1440])
    def test_contributor_directory(browser, api_client, width):
        profiles = {
            'Brandon Ljikovic': 'https://www.linkedin.com/in/brandon-ljikovic-4b77b3222/',
            'Simon Zheng': 'https://www.linkedin.com/in/simonzheng0/',
            'Aakash Gharti Chhetri': 'https://www.linkedin.com/in/aakash-gharti-chhetri/',
        }
        page = browser.new_page(viewport={'width': width, 'height': 900}, reduced_motion='reduce')
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        try:
            mount(page, api_client)
            click_header_link(page, 'header nav a[href="#method"]')
            section = page.locator('.method-contributors')
            expect(section.get_by_role('heading')).to_have_text('Research & Contributors')
            expect(section.locator('li')).to_have_count(3)
            for name, url in profiles.items():
                link = section.get_by_role('link', name=f'Connect on LinkedIn: {name} (opens in a new tab)')
                expect(link).to_have_attribute('href', url)
                expect(link).to_have_attribute('target', '_blank')
                expect(link).to_have_attribute('rel', 'noopener noreferrer')
                assert link.bounding_box()['height'] >= 44
            assert page.locator('.footer-credits, .footer-legal').count() == 0
            assert page.locator('footer').is_visible() == (width > 1180)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors, errors
        finally:
            page.close()


class TestCinematicSecondaryLandings:
    @staticmethod
    @pytest.mark.parametrize('width,height', [(320,780),(390,844),(768,1024),(1180,820),(1440,900),(1920,1080)])
    def test_scene_geometry_and_primary_actions(browser, editorial_client, width, height):
        page = browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        try:
            mount(page,editorial_client)
            for route, stage, hero, action in [
                ('map','.map-stage','.stage-heading','#filters .filter-actions button:not(.secondary)'),
                ('compare','.filmstrip-stage','.filmstrip-banner','#picker-form button'),
                ('method','.research-studio','.research-banner','.research-banner-actions a.button')]:
                click_header_link(page,f'header nav a[href="#{route}"]')
                expect(page.locator(RESEARCH_READY[route]).first).to_be_visible()
                scene=page.locator(stage)
                box=scene.bounding_box()
                assert abs(box['x'])<1 and abs(box['width']-width)<1
                assert scene.evaluate("e=>getComputedStyle(e).backgroundImage.includes('data:image/jpeg;base64,')")
                assert page.locator(hero).evaluate("e=>{const r=e.getBoundingClientRect(); return r.height>=175&&r.width<=innerWidth;}")
                if route=='compare':
                    assert page.locator(hero).evaluate("e=>getComputedStyle(e).backgroundImage==='none'&&getComputedStyle(e).borderRadius==='0px'")
                else:
                    expect(page.locator('.scene-facts > div')).to_have_count(3)
                primary=page.locator(action)
                assert primary.evaluate("e=>getComputedStyle(e).backgroundColor==='rgb(244, 185, 66)'&&getComputedStyle(e).color==='rgb(20, 38, 80)'")
                primary.hover()
                assert primary.evaluate("e=>getComputedStyle(e).color==='rgb(20, 38, 80)'")
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                assert not errors,errors
        finally:
            page.close()


class TestOmegaEvidencePresentation:
    @staticmethod
    @pytest.mark.parametrize('width,height',[(390,844),(1440,900)])
    def test_discovery_and_white_comparison(browser,monkeypatch,width,height):
        """Public discovery is alphabetical; indices are explicit, not default school rankings."""
        monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
        client=TestClient(app)
        page=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(page,client)
            page.locator('#search input').fill('11374')
            page.locator('#search button').click()
            expect(page.locator('.school')).to_have_count(7)
            # Public evidence mode.
            expect(page.locator('#measure-select')).to_have_value('')
            expect(page.locator('.school .index-badge')).to_have_count(0)
            expect(page.locator('#measure-legend')).to_contain_text('Location markers')
            page.locator('#measure-select').select_option('traffic')
            expect(page.locator('.school .index-badge')).to_have_count(7)
            expect(page.locator('#measure-legend')).to_contain_text('not school quality')
            page.locator('#measure-select').select_option('')
            expect(page.locator('.school .index-badge')).to_have_count(0)
            expect(page.locator('#results')).to_contain_text('Alphabetical')
            click_header_link(page,'header nav a[href="#compare"]')
            expect(page.locator('.picker-option').first).to_be_visible()
            expect(page.locator('.picker-count')).to_contain_text('0 / 4')
            for sel in ('.picker-slot-group','.comparison-preview','.compare-resources article','.family-visit-checklist'):
                assert page.locator(sel).first.evaluate("e=>getComputedStyle(e).backgroundColor==='rgb(255, 255, 255)'")
            assert page.locator('.picker-count').evaluate("e=>getComputedStyle(e).color==='rgb(20, 38, 80)'")
            expect(page.locator('.compare-review-button')).to_be_disabled()
            page.locator('.family-visit-checklist summary').click()
            expect(page.locator('.family-question-grid')).to_be_visible()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        finally:page.close();client.close()


class TestNarrativeComposition:
    @staticmethod
    @pytest.mark.parametrize('width,height',[(390,844),(1440,900)])
    def test_atlas_and_editorial_story(browser,editorial_client,width,height):
        """Navigation stays functional while each page has a distinct reading order."""
        page=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        try:
            mount(page,editorial_client)
            expect(page.locator('.narrative-pathways h2')).to_have_text('Evidence, not a verdict.')
            assert page.locator('.editorial-weight-band span').count()==6
            assert page.locator('.editorial-weight-band span').evaluate_all('els=>els.map(e=>Number(e.style.flexGrow))')==[25,20,20,15,10,10]
            page.locator('[data-home-borough="Queens"]').click()
            expect(page.locator('#featured-title')).to_have_text('Queens school preview')
            click_header_link(page,'header nav a[href="#map"]')
            expect(page.locator('.school').first).to_be_visible()
            assert page.locator('.workspace').evaluate("e=>Boolean(e.compareDocumentPosition(document.querySelector('.scene-facts'))&Node.DOCUMENT_POSITION_FOLLOWING)")
            click_header_link(page,'header nav a[href="#compare"]')
            expect(page.locator('.comparison-next-chapter h2')).to_have_text('Take the next step in person.')
            assert page.locator('.compare-resources').evaluate("e=>getComputedStyle(e).backgroundColor==='rgba(0, 0, 0, 0)'")
            click_header_link(page,'header nav a[href="#method"]')
            expect(page.locator('.research-chapter-intro h2')).to_have_text('Six measures. One transparent method.')
            expect(page.locator('#sources .source')).to_have_count(16)
            assert page.locator('.editorial-weight-band span').evaluate_all('els=>els.map(e=>Number(e.style.flexGrow))')==[25,20,20,15,10,10]
            page.locator('.source-directory > summary').click()
            assert page.locator('#sources').evaluate("e=>getComputedStyle(e).overflowY==='visible'")
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors,errors
        finally:page.close()


class TestSpatialDesignReconstruction:
    @staticmethod
    def test_typography_provider_contract(api_client):
        """Font families and weights are declared; actual provider delivery requires connectivity."""
        response=api_client.get('/')
        assert response.status_code==200
        assert 'data-typography-provider media="print"' in response.text
        assert 'family=Inter:wght@400;500;600;700&amp;display=swap' in response.text
        assert response.text.count('family=') == 1
        assert 'https://fonts.googleapis.com' in response.headers['content-security-policy']
        assert 'https://fonts.gstatic.com' in response.headers['content-security-policy']
        assert 'data-typography-provider' not in (ROOT/'artifacts/preview.html').read_text().split('<script type="module">')[0]

    @staticmethod
    @pytest.mark.parametrize('width,height',[(390,844),(1440,900)])
    def test_independent_surfaces_and_comparison_state(browser,editorial_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,editorial_client)
            assert p.locator('h1').evaluate("e=>getComputedStyle(e).fontFamily.startsWith('Inter')")
            assert p.locator('.hero-facts b').first.evaluate("e=>getComputedStyle(e).fontFamily.startsWith('Inter')")
            for selector in ('.preview-grid','.narrative-pathways'):
                assert p.locator(selector).first.evaluate("e=>getComputedStyle(e).backgroundColor==='rgba(0, 0, 0, 0)'")
            click_header_link(p,'nav a[href="#compare"]')
            expect(p.locator('.picker-option').first).to_be_visible()
            expect(p.locator('.comparison-preview')).to_be_visible()
            assert p.locator('#compare-overview').evaluate("e=>getComputedStyle(e).backgroundColor==='rgba(0, 0, 0, 0)'")
            assert p.locator('.comparison-intro h2').evaluate("e=>getComputedStyle(e).color==='rgb(255, 255, 255)'")
            assert p.locator('.compare-resources').evaluate("e=>getComputedStyle(e).backgroundColor==='rgba(0, 0, 0, 0)'")
            expect(p.locator('.compare-review-button')).to_be_disabled()
            p.locator('.comparison-intro button').click()
            expect(p.locator('#picker-form input')).to_be_focused()
            first=p.locator('.picker-option button[data-picker]').first
            first.click();expect(p.locator('.picker-count')).to_contain_text('1 / 4')
            expect(p.locator('.comparison-state-note')).to_contain_text('1 of 2')
            p.locator('.picker-option button[data-picker][aria-pressed="false"]').first.click()
            expect(p.locator('#comparison table')).to_be_visible()
            expect(p.locator('.compare-review-button')).to_be_enabled()
            expect(p.locator('.comparison-preview')).to_have_count(0)
            assert p.locator('#comparison thead th').count()==3
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors,errors
        finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('width,height',[(390,844),(1440,900)])
    def test_research_workbench_and_source_search(browser,editorial_client,width,height):
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        try:
            mount(p,editorial_client);click_header_link(p,'nav a[href="#method"]')
            expect(p.locator('#sources .source')).to_have_count(16)
            assert p.locator('.method-body.research-documentation').evaluate("e=>getComputedStyle(e).backgroundColor==='rgba(0, 0, 0, 0)' && parseFloat(getComputedStyle(e).gap)>=16")
            assert p.locator('#calculator-section').evaluate("e=>getComputedStyle(e).backgroundColor==='rgb(255, 255, 255)'")
            assert p.locator('#contribution-title').is_visible()
            expect(p.locator('#calc-score')).to_have_text('80.0 / 100')
            for i,value in enumerate([100,50,20,0,80,90]):
                p.locator('#calculator input').nth(i).evaluate('(e,v)=>{e.value=v;e.dispatchEvent(new Event("input",{bubbles:true}))}',value)
            expect(p.locator('#calc-score')).to_have_text('56.0 / 100')
            expect(p.locator('[data-contribution-value="0"]')).to_have_text('25.0 / 25')
            expect(p.locator('[data-contribution-value="1"]')).to_have_text('10.0 / 20')
            assert p.locator('[data-contribution-bar="3"]').evaluate('e=>e.style.width')=='0%'
            p.locator('#calculator-reset').click()
            expect(p.locator('#calc-score')).to_have_text('80.0 / 100')
            assert p.locator('#calculator input').evaluate_all('es=>es.map(e=>e.value)')==['80']*6
            p.locator('.source-directory > summary').click()
            expect(p.locator('#source-query')).to_be_visible()
            p.locator('#source-query').fill('not-a-real-publisher-xyz')
            expect(p.locator('#source-match-count')).to_contain_text('0 of 16')
            expect(p.locator('#sources .source:visible')).to_have_count(0)
            p.locator('#source-query').fill('traffic')
            assert 0 < p.locator('#sources .source:visible').count() < 16
            p.locator('#source-query').fill('')
            expect(p.locator('#sources .source:visible')).to_have_count(16)
            p.locator('.indicator-guide summary').first.click()
            expect(p.locator('.indicator-guide p').first).to_be_visible()
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors,errors
        finally:p.close()

class TestFamilyDecisionTools:
    """Public comparisons, local planning and source context; no recommendations."""
    @staticmethod
    @pytest.mark.parametrize('width,height',[(390,844),(1440,900)])
    def test_shared_comparison_confirmation_and_print(browser,monkeypatch,width,height):
        monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
        with TestClient(app) as c:
            selected=c.get('/api/schools?sort=name&limit=2').json()['schools']
            ids=','.join(s['id'] for s in selected)
            p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
            errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
            try:
                mount(p,c)
                p.evaluate('(ids)=>location.hash="compare/shared/evidence/"+ids',ids)
                expect(p.locator('#load-shared-selection')).to_be_visible()
                expect(p.locator('.picker-count')).to_contain_text('0 / 4')
                for s in selected:expect(p.locator('.shared-comparison-notice')).to_contain_text(s['name'])
                p.locator('#load-shared-selection').click()
                expect(p.locator('#comparison table')).to_be_visible()
                expect(p.locator('.picker-count')).to_contain_text('2 / 4')
                assert p.evaluate('JSON.parse(sessionStorage.getItem("scholytics-compare"))')==[s['id'] for s in selected]
                p.emulate_media(media='print')
                expect(p.locator('header')).not_to_be_visible()
                expect(p.locator('#compare-picker')).not_to_be_visible()
                expect(p.locator('#comparison table')).to_be_visible()
                expect(p.locator('#comparison')).to_contain_text('Not reported means unknown, not zero')
                p.emulate_media(media='screen')
                p.evaluate('location.hash="compare/shared/evidence/NOT-A-SCHOOL,NO-SUCH-SCHOOL"')
                expect(p.locator('.shared-comparison-notice')).to_contain_text('Your selection has not changed.')
                expect(p.locator('.picker-count')).to_contain_text('2 / 4')
                p.evaluate('(ids)=>location.hash="compare/shared/evidence/"+ids',selected[0]['id']+','+selected[0]['id'])
                expect(p.locator('.shared-comparison-notice')).to_contain_text('invalid or requires evidence mode')
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
                assert not errors,errors
            finally:p.close()

    @staticmethod
    @pytest.mark.parametrize('width,height',[(320,780),(390,844),(768,1024),(1440,900)])
    def test_compass_named_shortlist_calendar_and_source_periods(browser,monkeypatch,width,height):
        monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
        with TestClient(app) as c:
            selected=c.get('/api/schools?sort=name&limit=2').json()['schools'];ids=','.join(s['id'] for s in selected)
            p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce',accept_downloads=True)
            errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
            try:
                mount(p,c);p.evaluate('(ids)=>location.hash="compare/shared/evidence/"+ids',ids)
                p.locator('#load-shared-selection').click();expect(p.locator('#comparison table')).to_be_visible()
                p.evaluate('location.hash="compass"')
                expect(p.locator('#family-compass-saved option').nth(1)).to_have_text(selected[0]['name'])
                p.locator('#family-compass-saved').select_option(selected[0]['id'])
                expect(p.locator('.family-compass-selected h3')).to_have_text(selected[0]['name'])
                p.locator('.visit-planner summary').click()
                p.locator('#family-visit-calendar input').fill('2027-01-15')
                with p.expect_download() as result:p.locator('#family-visit-calendar button').click()
                text=result.value.path().read_bytes().decode();unfolded=text.replace('\r\n ','')
                assert 'DTSTART;VALUE=DATE:20270115' in text and 'DTEND;VALUE=DATE:20270116' in text and 'STATUS:TENTATIVE' in text
                assert selected[0]['name'] in unfolded and 'Not an appointment or an official deadline.' in unfolded
                assert all(len(line.encode())<=75 for line in text.split('\r\n'))
                p.locator('#family-compass-search input').fill('Brooklyn');p.locator('#family-compass-search button').click()
                expect(p.locator('[data-family-school]')).to_have_count(20)
                expect(p.locator('#family-compass-search-status')).to_contain_text('showing first 20')
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
                if width in (390,1440):p.locator('.visit-planner').screenshot(path=str(ROOT/'artifacts/qa/screenshots'/f'visit-planner-{width}.png'))
                p.evaluate('location.hash="method"');expect(p.locator('#sources .source')).to_have_count(16)
                p.locator('.source-directory > summary').click();expect(p.locator('.source-period-note').first).to_be_visible()
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
                assert not errors,errors
            finally:p.close()

    @staticmethod
    def test_research_mode_rejects_public_share(browser,editorial_client):
        p=browser.new_page(reduced_motion='reduce')
        try:
            mount(p,editorial_client);p.evaluate('location.hash="compare/shared/evidence/01M015,01M019"')
            expect(p.locator('.shared-comparison-notice')).to_contain_text('requires evidence mode')
            expect(p.locator('#load-shared-selection')).to_have_count(0)
            expect(p.locator('.picker-count')).to_contain_text('0 / 4')
        finally:p.close()

    @staticmethod
    def test_search_decorates_only_matching_records(monkeypatch):
        import importlib
        module=importlib.import_module('app.main')
        monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
        original=module.decorate;count=0
        def tracked(record):
            nonlocal count
            count+=1
            return original(record)
        monkeypatch.setattr(module,'decorate',tracked)
        with TestClient(app) as c:
            response=c.get('/api/schools?q=11374&map_points=true').json()
        assert response['total']==7 and count==7
        assert response['sector_counts']=={'public':5,'charter':1,'private':1}
        assert len(response['map_points'])==7 and all(r['score'] is None for r in response['schools'])
