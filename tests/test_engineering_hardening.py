"""Regression tests for confirmed engineering audit defects."""
import json
import shutil
import subprocess
from pathlib import Path
from decimal import Decimal
import pytest
from app import inventory, research_store
from app.scoring import score
from app.main import app
from fastapi.testclient import TestClient

@pytest.mark.parametrize('malformed',[[{}],['unexpected'],True,5,None,'wrong'])
def test_malformed_multifile_receipt_does_not_break_sources(tmp_path,monkeypatch,malformed):
    source=next(r for r in inventory.catalog() if r.get('downloads'))
    (tmp_path/'manifest.json').write_text(json.dumps({source['id']:{'status':inventory.DOWNLOADED,'files':malformed}}))
    monkeypatch.setenv('SCHOLYTICS_RAW_DIR',str(tmp_path))
    monkeypatch.setenv('SCHOLYTICS_MODE','demo')
    monkeypatch.setenv('SCHOLYTICS_DB',str(tmp_path/'demo.sqlite3'))
    with TestClient(app) as c:
        r=c.get('/api/sources');assert r.status_code==200
        assert next(s for s in r.json()['sources'] if s['id']==source['id'])['status']=='incomplete acquisition receipt'

def test_extreme_integer_is_invalid_metric():
    with pytest.raises(ValueError):score([10**400,50,50,50,50,50])

def test_independent_decimal_reference_for_every_complete_composite():
    rows,_,_=research_store.load()
    for r in rows:
        v=r['research']['values']; actual=r['research']['composite']
        if any(x is None for x in v):assert actual is None;continue
        expected=sum(Decimal(str(x))*Decimal(w) for x,w in zip(v,(25,20,20,15,10,10)))/100
        assert abs(Decimal(str(actual))-expected)<=Decimal('0.005000000001'),r['id']

def test_request_deadline_and_parent_abort():
    node=shutil.which('node')
    if not node:pytest.skip('Node runtime unavailable')
    source=(Path(__file__).resolve().parents[1]/'frontend/js/shared/school-search.js').read_text()
    code=source[source.index('async function requestJSON'):source.index('function score(s)')]+'''
import assert from 'node:assert/strict';
let seen;globalThis.fetch=(path,{signal})=>{seen=signal;return new Promise((resolve,reject)=>{if(signal.aborted)reject(new Error('aborted'));else signal.addEventListener('abort',()=>reject(new Error('aborted')),{once:true})})};
await assert.rejects(requestJSON('/assets/geometry.json',undefined,10),/aborted/);assert(seen.aborted);
let parent=new AbortController();const p=requestJSON('/assets/geometry.json',parent.signal,1000);parent.abort();await assert.rejects(p,/aborted/);
globalThis.fetch=async()=>({ok:false,status:503});await assert.rejects(requestJSON('/assets/geometry.json'),/503/);
globalThis.fetch=async()=>({ok:true,json:async()=>({type:'FeatureCollection'})});assert.deepEqual(await requestJSON('/assets/geometry.json'),{type:'FeatureCollection'});
'''
    subprocess.run([node,'--input-type=module','-e',code],check=True,timeout=10)


def test_survey_map_uses_reported_percentage_not_percentile():
    rows,_,_=research_store.load()
    for r in rows:
        source=r['evidence']['survey']['guardian_q27']
        assert r['map_indices']['survey']==(source['positive_pct'] if source else None)
    node=shutil.which('node')
    if not node:pytest.skip('Node runtime unavailable')
    text=(Path(__file__).resolve().parents[1]/'frontend/js/shared/catalog-state.js').read_text()
    code='globalThis.document={querySelector:()=>null};\n'+text+'''
import assert from 'node:assert/strict';
mapMeasure='survey';assert(indexLegend().includes('reported agreement, 0-100%'));assert(indexLegend().includes('not a percentile'));
mapMeasure='traffic';assert(indexLegend().includes('relative index, 0-100'));assert(!indexLegend().includes('reported agreement, 0-100%'));
'''
    subprocess.run([node,'--input-type=module','-e',code],check=True,timeout=10)


def test_independent_spatial_sample_from_raw_collision_records():
    import csv, math
    root=Path(__file__).resolve().parents[1]
    rows=research_store.load()[0]
    chosen=[rows[0],next(r for r in rows if r['borough']=='Queens'),next(r for r in rows if r['borough']=='Staten Island')]
    counts=[[0,0,0] for _ in chosen];seen=set();valid=0
    for file in sorted((root/'data/row-data').glob('collisions_*.csv')):
        with file.open(newline='') as f:
            for record in csv.DictReader(f):
                cid=record['collision_id'];assert cid and cid not in seen;seen.add(cid)
                try:lat,lon=float(record['latitude']),float(record['longitude'])
                except ValueError:continue
                if not(40.45<=lat<=40.95 and -74.3<=lon<=-73.65):continue
                valid+=1
                for i,r in enumerate(chosen):
                    if abs(lat-r['lat'])>.005 or abs(lon-r['lon'])>.006:continue
                    a,b=map(math.radians,(lat,r['lat']));dl=math.radians(lon-r['lon'])
                    x=math.sin((a-b)/2)**2+math.cos(a)*math.cos(b)*math.sin(dl/2)**2
                    d=6371008.8*2*math.atan2(math.sqrt(x),math.sqrt(1-x))
                    for j,m in enumerate((100,200,300)):counts[i][j]+=d<=m
    assert len(seen)==273484 and valid==255633
    for r,c in zip(chosen,counts):assert c==[r['evidence']['traffic'][f'crashes_{m}m'] for m in (100,200,300)],r['id']


@pytest.mark.parametrize('bad_coordinate',[10**400, -(10**400), float('inf'), float('nan'), True, None])
def test_geocoder_skips_invalid_candidate_and_preserves_valid_match(bad_coordinate):
    from app.geocode import parse_candidates
    def feature(label, xy):
        return {'type':'Feature','geometry':{'type':'Point','coordinates':xy},'properties':{'label':label,'layer':'address'}}
    good=feature('Valid fixture',[-73.864,40.728])
    body={'type':'FeatureCollection','features':[feature('Bad fixture',[bad_coordinate,40.728]),good,good]}
    assert parse_candidates(body)==[{'label':'Valid fixture','lat':40.728,'lon':-73.864}]


def test_catalog_search_cache_is_bounded_and_excludes_user_queries(monkeypatch):
    from app.main import normalize_catalog_search, normalize_search
    monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
    normalize_catalog_search.cache_clear()
    with TestClient(app) as client:
        q='Unmatched fixture 123456789 private query'
        first=client.get('/api/schools',params={'q':q,'limit':60,'map_points':True})
        assert first.status_code==200 and first.json()['total']==0
        info=normalize_catalog_search.cache_info()
        assert 0<info.currsize<=1394 and info.maxsize==2048
        second=client.get('/api/schools',params={'q':q,'limit':60,'map_points':True})
        assert first.content==second.content
        warmed=normalize_catalog_search.cache_info()
        assert warmed.misses==info.misses and warmed.hits>info.hits
        # A different unmatched query traverses the same public strings without cache misses.
        third=client.get('/api/schools',params={'q':'Another unmatched fixture 987654321','limit':60,'map_points':True})
        assert third.status_code==200 and third.json()['total']==0
        assert normalize_catalog_search.cache_info().misses==warmed.misses
        assert normalize_catalog_search('93-06 63 Dr')==normalize_search('93-06 63 Dr')
    normalize_catalog_search.cache_clear()


def test_research_normalization_does_not_import_web_application(tmp_path):
    import sys
    root = Path(__file__).resolve().parents[1]
    # Only copy the research and shared modules; no served assets or web app startup.
    (tmp_path / 'app').mkdir()
    (tmp_path / 'scripts').mkdir()
    for name in ('__init__.py', 'search.py', 'scoring.py'):
        shutil.copyfile(root / 'app' / name, tmp_path / 'app' / name)
    shutil.copyfile(root / 'scripts/research.py', tmp_path / 'scripts/research.py')
    subprocess.run([sys.executable, '-c',
        'import sys; from scripts.research import normalize_search; '
        'assert normalize_search("93-06 63rd Dr.") == "93 06 63 drive"; '
        'assert normalize_search(" P.S. 6 ") == "p s 6"; '
        'assert "app.main" not in sys.modules'], cwd=tmp_path, check=True, timeout=10)


@pytest.mark.parametrize('params,private_value', [
    ({'q': 'private-fixture-' + 'x'*150}, 'private-fixture-'),
    ({'bbox': 'private-bounds-' + 'x'*100}, 'private-bounds-'),
    ({'lat': 'private-coordinate'}, 'private-coordinate'),
])
def test_invalid_school_queries_do_not_echo_private_input(monkeypatch, params, private_value):
    monkeypatch.setenv('SCHOLYTICS_MODE', 'evidence')
    with TestClient(app) as client:
        response = client.get('/api/schools', params=params)
    assert response.status_code == 422
    assert private_value not in response.text
    assert response.json()['detail']
    assert response.headers['cache-control'] == 'no-store'


@pytest.mark.parametrize('path', ['/assets/geometry.json', '/assets/layers/traffic_grid.geojson'])
def test_unversioned_geographic_data_revalidates_after_release(monkeypatch, path):
    monkeypatch.setenv('SCHOLYTICS_MODE', 'evidence')
    with TestClient(app) as client:
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers['cache-control'] == 'no-cache'
        etag = response.headers['etag']
        cached = client.get(path, headers={'If-None-Match': etag})
        assert cached.status_code == 304
        assert cached.headers['cache-control'] == 'no-cache'
