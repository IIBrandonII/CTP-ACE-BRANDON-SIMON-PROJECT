"""New release gates: privacy, map filtering, and unchanged public research scope."""
from fastapi.testclient import TestClient
from app.main import app
import pytest, re

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
    with TestClient(app) as c: yield c

@pytest.mark.parametrize('bbox',['','bad','0,0,0,0','nan,0,5,6','-181,0,5,6','0,-91,5,6','0,0,181,6','0,0,5,91','1,1,0,0'])
def test_bbox_invalid(client,bbox):
    assert client.get('/api/schools',params={'bbox':bbox}).status_code==422

def test_bbox_exact_and_pagination(client):
    box=(-74.05,40.65,-73.90,40.80)
    base=client.get('/api/schools?limit=1&map_points=true').json()['map_points']
    expected={s['id'] for s in base if box[0]<=s['lon']<=box[2] and box[1]<=s['lat']<=box[3]}
    r=client.get('/api/schools',params={'bbox':','.join(map(str,box)),'map_points':'true','limit':7,'offset':7}).json()
    assert r['total']==len(expected)>7
    assert {s['id'] for s in r['map_points']}==expected
    assert len(r['schools'])==7 and all(s['id'] in expected for s in r['schools'])
    assert r['unmapped']==[] and r['related']==[]
    assert all(s['score'] is None and 'research' not in s for s in r['schools'])

def test_no_match_area(client):
    r=client.get('/api/schools?bbox=0,0,1,1&map_points=true').json()
    assert r['total']==0 and r['schools']==[] and r['map_points']==[]

def test_security_headers_and_caching(client):
    for path in ['/','/assets/app.js','/api/health','/assets/scholytics.svg']:
        r=client.get(path);assert r.status_code==200
        for h in ['content-security-policy','x-frame-options','x-content-type-options','permissions-policy','referrer-policy','x-permitted-cross-domain-policies']:assert h in r.headers
        assert r.headers['cache-control']==('no-store' if path.startswith('/api') else 'public, max-age=86400' if path.endswith('.svg') else 'no-cache')
    assert 'strict-transport-security' not in client.get('/').headers
    with TestClient(app,base_url='https://testserver') as c:assert c.get('/').headers['strict-transport-security']=='max-age=31536000'

def test_footer_brand_and_routes(client):
    html=client.get('/').text
    footer=re.search(r'<footer.*?</footer>',html,re.S)[0]
    assert re.findall(r'href="(#[a-z]+)"',footer)==['#home','#home','#map','#compare','#method']
    assert 'Independent academic group project.' in footer
    assert 'Not affiliated with or endorsed by NYC Public Schools or NYSED.' in footer
    assert client.get('/assets/scholytics.svg').text.strip()==client.get('/assets/scholytics-brand.svg').text.strip()

def test_coverage_consistency_all_mapped_schools(client):
    data=client.get('/api/schools?limit=3000&map_points=true').json()
    counts={r['id']:sum(v is not None for v in r['map_values'].values()) for r in data['map_points']}
    assert all(r['observed_coverage']==counts[r['id']] for r in data['schools'])
    assert counts['84K752']==counts['84X487']==3

def test_snapshot_provenance_and_public_gate(client):
    data=client.get('/api/research-summary').json()
    assert re.fullmatch(r'[0-9a-f]{64}',data['snapshot']['evidence_sha256'])
    assert sum(r['schools'] for r in data['snapshot']['identity_periods'])==1394
    assert 'sensitivity' not in data['eda'] and 'composite' not in data['audit']
    assert data['public_rankings_ready'] is False
    assert all(v['n']+v['missing']==1394 for v in data['eda']['distributions'].values())
