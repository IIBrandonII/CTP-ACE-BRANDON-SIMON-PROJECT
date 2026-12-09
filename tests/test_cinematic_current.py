"""Current design regression contract. Legacy visual tests are retained separately in source history."""
import json, os, re, shutil, subprocess
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.main import app
ROOT=Path(__file__).resolve().parents[1]

@pytest.fixture
def evidence(monkeypatch):
    monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
    with TestClient(app) as client:yield client

@pytest.mark.parametrize('path',['/','/explore','/compare','/methodology'])
def test_four_direct_routes(evidence,path):
    r=evidence.get(path)
    assert r.status_code==200
    nav=re.search(r'<nav aria-label="Main navigation">(.*?)</nav>',r.text,re.S)[1]
    assert re.findall(r'href="([^"]+)"',nav)==['#home','#map','#compare','#method']
    assert 'Content-Security-Policy' in r.headers

@pytest.mark.parametrize('path',['/compass','/field-guide','/team','/about','/privacy'])
def test_removed_routes(evidence,path):assert evidence.get(path).status_code==404

def test_evidence_gate(evidence):
    assert evidence.get('/api/health').json()['schools']==1394
    assert not evidence.get('/api/readiness').json()['public_rankings_ready']
    row=evidence.get('/api/schools?limit=1').json()['schools'][0]
    assert row['score'] is None and 'research' not in row
    assert evidence.get('/api/schools?sort=research').status_code==422

@pytest.mark.parametrize('factor',['child','incidents','cafeteria','traffic','air','survey'])
def test_factor_range(evidence,factor):
    r=evidence.get('/api/schools',params={'sort':factor,'map_points':True,'limit':1}).json()
    assert len(r['map_points'])==1394
    assert all(p['map_indices'].get(factor) is None or 0<=p['map_indices'][factor]<=100 for p in r['map_points'])

@pytest.mark.parametrize('name',['borough_outlines.json','school_district_boundaries.geojson','elementary_school_zones_2024_2025.geojson','middle_school_zones_2024_2025.geojson','zip_code_boundaries.geojson','neighborhood_boundaries.geojson','traffic_grid.geojson'])
def test_geographic_asset(evidence,name):assert evidence.get('/assets/layers/'+name).status_code==200

def test_compare_capacity(evidence):
    rows=evidence.get('/api/schools?limit=5').json()['schools']; ids=[r['id'] for r in rows]
    for n in (2,3,4):assert len(evidence.get('/api/compare',params={'ids':','.join(ids[:n])}).json()['schools'])==n
    for bad in (ids[:1],ids,[ids[0],ids[0]]):assert evidence.get('/api/compare',params={'ids':','.join(bad)}).status_code==422

def test_marker_color_boundaries():
    node=shutil.which('node')
    if not node:pytest.skip('Node is unavailable')
    js=(ROOT/'frontend/js/shared/catalog-state.js').read_text()
    bands=js[js.index('const bands ='):js.index('const val =')]
    code=bands+'''\nconst vals=[null,undefined,NaN,-1,101,0,39.99,40,54.99,55,69.99,70,84.99,85,100];const exp=['#666','#666','#666','#666','#666','#b22730','#b22730','#a34b12','#a34b12','#836600','#836600','#39793e','#39793e','#19623c','#19623c'];vals.forEach((v,i)=>{if(color(v)!==exp[i])throw Error('Boundary '+v);});'''
    subprocess.run([node,'-e',code],check=True)


def test_final_visual_cleanup():
    home=(ROOT/'frontend/js/features/home.js').read_text()
    index=(ROOT/'web/index.html').read_text()
    picker=(ROOT/'frontend/js/features/comparison-picker.js').read_text()
    comparison=(ROOT/'frontend/js/features/comparison.js').read_text()
    method=(ROOT/'frontend/js/features/methodology.js').read_text()
    assert not any(x in home for x in ('cin-float','image-credit','step-no','→','↗','Generated educational illustration'))
    assert 'EDUCATIONAL INTELLIGENCE' not in index
    assert 'slot-number' not in picker+comparison
    assert 'M4 12h15m-6-6 6 6-6 6' not in comparison
    assert 'AI-generated' in method and 'not photographs of identified schools' in method
    assert 'Not available' in home
