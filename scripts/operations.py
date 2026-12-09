"""Scholytics operator checks, backups, migration, and real HTTP/browser smoke tests.

Use the foldable sections below to navigate this file.
"""

# CONTENTS
# 01 | Setup and bootstrap workflow
# 02 | Database backup
# 03 | Verified data migration
# 04 | Source receipt audit
# 05 | Research snapshot integrity
# 06 | Actual HTTP smoke tests
# 07 | Manual browser origin checks
# 08 | Command line entry point

import argparse
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import closing
from pathlib import Path

from app import inventory, store
from app.inventory import inventory as inventory_rows, DOWNLOADED, manifest, raw_dir
from app.research_store import load, DATA

ROOT = Path(__file__).resolve().parents[1]

# region 01 | Setup and bootstrap workflow

def launch(run, *, skip_data=False, skip_tests=False, no_serve=False, port=8000):
    def stage(title,args):
        print(f'\n=== {title} ===',flush=True)
        return run(args)
    if stage('Install dependencies and browser tools',['setup']):
        print('Setup failed. Resolve the reported dependency error and run start again.',flush=True);return 1
    acquisition=0 if skip_data else stage('Acquire missing official snapshots',['download','--missing'])
    processing=stage('Process receipt-verified datasets',['process-data'])
    verified=stage('Verify actual source files',['check-data'])
    incomplete=bool(acquisition or processing or verified or skip_data)
    if incomplete:
        print('\nDATA INCOMPLETE: inspect the source report; rerunning start skips verified files.',flush=True)
    else:
        print('\nAcquisition receipts complete; statistical review still required.',flush=True)
    if not skip_tests:
        if stage('Run regression suite',['test']):return 1
        if stage('Run real HTTP smoke checks',['smoke']):return 1
    print('Public rankings remain disabled. Demo mode displays clearly labeled fictional data.',flush=True)
    if no_serve:return int(incomplete)
    print(f'Open http://127.0.0.1:{port} in your browser. Press Ctrl+C to stop.',flush=True)
    return stage('Launch local demonstration',['run','--mode','demo','--port',str(port)])

# endregion


# region 02 | Database backup

def backup(destination):
    destination = Path(destination).resolve()
    source = store.path().resolve()
    if not source.is_file():
        raise ValueError('Database does not exist; start the service first.')
    if destination == source or destination.exists():
        raise ValueError('Backup destination must be a new file.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.scholytics-backup-', dir=destination.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro', uri=True)) as src, closing(sqlite3.connect(name)) as dst:
            row = src.execute("SELECT value FROM metadata WHERE key='mode'").fetchone()
            if not row or row[0] != store.mode():
                raise ValueError('Database mode mismatch.')
            src.backup(dst)
            if dst.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Backup integrity check failed.')
        # hard link publishes atomically without replacing an existing path
        os.link(name, destination)
    finally:
        Path(name).unlink(missing_ok=True)
    return destination

def backup_main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    print(backup(parser.parse_args().destination))

# endregion


# region 03 | Verified data migration

FOLDERS=('row-data','clean-data','analytics-data')
BASELINE={'row-data':{'manifest.json','README.md'},'clean-data':{'README.md','demo'},'analytics-data':{'README.md','pipeline-report.json','demo-scores.json'}}


def migrate(old_project, new_project):
    old=Path(old_project).resolve()/ 'data'
    new=Path(new_project).resolve()/ 'data'
    if old==new or old in new.parents or new in old.parents:
        raise ValueError('Use two separate project folders.')
    if not old.is_dir() or not new.is_dir():raise ValueError('Both project data folders must exist.')
    state,error=inventory.manifest(old/'row-data')
    if error or not state:raise ValueError('The previous acquisition manifest is missing or invalid.')
    for folder in FOLDERS:
        if not (old/folder).is_dir() or not (new/folder).is_dir():raise ValueError(f'Missing data directory: {folder}')
        if set(p.name for p in (new/folder).iterdir())-BASELINE[folder]:raise ValueError('Destination has existing data; use a fresh release folder.')
        for p in (old/folder).rglob('*'):
            if p.is_symlink():raise ValueError(f'Symbolic links are not migrated: {p.name}')
    current,_=inventory.manifest(new/'row-data')
    if any(isinstance(x,dict) and x.get('status')==inventory.DOWNLOADED for x in current.values()):raise ValueError('Destination contains acquisition receipts; use a fresh release folder.')
    if (new/'live.sqlite3').exists():raise ValueError('Destination contains a live database; use a fresh release folder.')
    # Retain complete, verified source files, and also preserve acquisition errors for future diagnosis.
    before=inventory.inventory(old/'row-data',verify_hash=True)
    good={x['id'] for x in before if x['status']==inventory.DOWNLOADED}
    claimed={x for x,v in state.items() if isinstance(v,dict) and v.get('status')==inventory.DOWNLOADED}
    if claimed-good:raise ValueError('Previous receipts failed verification: '+', '.join(sorted(claimed-good)))
    with tempfile.TemporaryDirectory(prefix='.scholytics-migrate-',dir=new.parent) as tmp:
        temp=Path(tmp);stage=temp/'data';shutil.copytree(new,stage)
        for folder in FOLDERS:
            for p in (old/folder).iterdir():
                if p.name in ('README.md','demo') or p.name.endswith(('.part','.tmp')):continue
                target=stage/folder/p.name
                if p.is_dir():shutil.copytree(p,target,dirs_exist_ok=True)
                elif p.is_file():shutil.copy2(p,target)
        live=old/'live.sqlite3'
        if live.exists():
            if not live.is_file() or live.is_symlink():raise ValueError('Live database is not a regular file.')
            with closing(sqlite3.connect(live.as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(stage/'live.sqlite3')) as dst:
                if src.execute("SELECT value FROM metadata WHERE key='mode'").fetchone()!=('live',):raise ValueError('Previous live database has unexpected mode.')
                src.backup(dst)
                if dst.execute('PRAGMA integrity_check').fetchone()!=('ok',):raise ValueError('Migrated database failed integrity check.')
        after=inventory.inventory(stage/'row-data',verify_hash=True)
        if {x['id'] for x in after if x['status']==inventory.DOWNLOADED}!=good:raise ValueError('Copied acquisition receipts failed verification.')
        prior=temp/'original-data';new.rename(prior)
        try:stage.rename(new)
        except Exception:prior.rename(new);raise
    return {'copied_source_families':len(good),'source_families':len(before),'source_project_unchanged':True,'public_rankings_ready':False}

def migrate_main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('old_project',type=Path);a=parser.parse_args()
    print(json.dumps(migrate(a.old_project,Path(__file__).resolve().parents[1]),indent=2))

# endregion


# region 04 | Source receipt audit

def check_data():
    rows=inventory_rows(verify_hash=True);state,_=manifest();sources=[]
    for r in rows:
        row={k:r[k] for k in ('id','name','status','url')};entry=state.get(r['id'],{});entry=entry if isinstance(entry,dict) else {}
        if entry.get('error'):row['error']=entry['error']
        files=entry.get('files');files=files if isinstance(files,dict) else {}
        failures={k:v.get('error') for k,v in files.items() if isinstance(v,dict) and v.get('error')}
        if failures:row['file_errors']=failures
        if entry.get('last_refresh_failure'):row['last_refresh_failure']=entry['last_refresh_failure']
        if r['status']!=DOWNLOADED:row['next_action']='Run download --missing or follow the official publisher link.'
        sources.append(row)
    print(json.dumps({'source_families':len(rows),'receipts_verified':sum(r['status']==DOWNLOADED for r in rows),'public_rankings_ready':False,'sources':sources},indent=2))
    return int(any(r['status']!=DOWNLOADED for r in rows))

# endregion


# region 05 | Research snapshot integrity

def verify_snapshot():
    rows,audit,eda=load()
    receipt=json.loads((DATA/'release_manifest.json').read_text())
    for name,digest in receipt['files'].items():
        with (DATA/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=digest:raise ValueError('Output checksum mismatch: '+name)
    assert len(rows)==eda['rows']==audit['identity']['catalog']
    assert audit['traffic']['unique_join_match']==audit['traffic']['pedestrians']
    assert audit['spatial_check']['mismatches']==0
    assert not audit['public_rankings_approved']
    for name,digest in receipt.get('layers',{}).items():
        with (ROOT/'web/assets/layers'/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=digest:raise ValueError('Layer checksum mismatch: '+name)
    for name,digest in receipt.get('clean_outputs',{}).items():
        with (ROOT/'data/clean-data'/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=digest:raise ValueError('Clean output checksum mismatch: '+name)
    for name,digest in receipt.get('raw_sources',{}).items():
        with (raw_dir()/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=digest:raise ValueError('Raw snapshot checksum mismatch: '+name)
    print(f'PASS: {len(rows)} reconciled real schools; release output checksums, traffic join, spatial checks, raw/layer receipts and publication gate.')

# endregion


# region 06 | Actual HTTP smoke tests

def smoke_check(mode):
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        base=f'http://127.0.0.1:{port}'
        # Keep existing backend configuration keys for compatibility.
        env=dict(os.environ,SCHOLYTICS_MODE=mode,SCHOLYTICS_DB=str(Path(tmp)/'db.sqlite3'))
        with subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as proc:
            try:
                for _ in range(100):
                    if proc.poll() is not None: raise RuntimeError('Uvicorn stopped before readiness')
                    try:
                        with urllib.request.urlopen(base+'/api/health',timeout=1) as response: health=json.load(response)
                        break
                    except OSError: time.sleep(.1)
                else: raise RuntimeError('Uvicorn did not start')
                expected=9 if mode=='demo' else 0 if mode=='live' else json.loads((ROOT/'data/analytics-data/validation_report.json').read_text())['identity']['catalog']
                assert health == {'status':'ok','mode':mode,'schools':expected}
                for path in ('/','/docs','/openapi.json','/assets/app.js','/assets/learning-hero.jpg','/assets/city-learning.jpg','/assets/comparison-family.jpg','/assets/research-city.jpg','/assets/scholytics.svg','/theme/scholytics.css','/api/sources','/api/readiness','/api/schools','/favicon.ico','/apple-touch-icon.png','/apple-touch-icon-precomposed.png'):
                    with urllib.request.urlopen(base+path,timeout=5) as response:
                        body = response.read()
                        assert response.status == 200 and body
                        if path == '/':
                            assert b'<title>Scholytics |' in body
                            assert b'/assets/scholytics.svg' in body
                        assert response.headers['X-Content-Type-Options']=='nosniff'
                with urllib.request.urlopen(base+'/api/readiness') as response:
                    state=json.load(response);assert state['public_rankings_ready'] is False and state['service_ready'] is True
                if mode in ('research','evidence'):
                    with urllib.request.urlopen(base+'/api/schools?limit=2') as response:
                        schools=json.load(response)['schools'];assert len(schools)==2 and all(s['score'] is None for s in schools)
                    ids=','.join(s['id'] for s in schools)
                    with urllib.request.urlopen(base+'/api/compare?ids='+ids) as response:
                        data=json.load(response)['schools'];assert len(data)==2 and all('evidence' in r and ('research' in r)==(mode=='research') for r in data)
                    with urllib.request.urlopen(base+'/api/research-summary') as response:assert json.load(response)['audit']['identity']['catalog']==expected
                    with urllib.request.urlopen(base+'/assets/layers/school_district_boundaries.geojson') as response:assert json.load(response)['type']=='FeatureCollection'
                    with urllib.request.urlopen(base+'/api/schools?q=11374&map_points=true') as response:
                        z=json.load(response);assert z['total']==7 and z['sector_counts']=={'public':5,'charter':1,'private':1} and len(z['related'])==1 and len(z['map_points'])==7
                    with urllib.request.urlopen(base+'/assets/layers/traffic_grid.geojson') as response:
                        grid=json.load(response);assert sum(f['properties']['crashes'] for f in grid['features'])==255633
                    try:urllib.request.urlopen(urllib.request.Request(base+'/api/geocode',data=b'{"address":"93-06 63 Drive","consent":false}',headers={'Content-Type':'application/json'}));raise AssertionError('Geocoder consent not enforced')
                    except urllib.error.HTTPError as e:assert e.code==422
                    try:urllib.request.urlopen(base+'/data/row-data/manifest.json');raise AssertionError('Raw data exposed')
                    except urllib.error.HTTPError as e:assert e.code==404
                print(f'{mode}: actual HTTP server, routes and publication gate passed')
            finally:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()

def smoke_main():
    for mode in ('demo','live','research','evidence'):smoke_check(mode)

# endregion


# region 07 | Manual browser origin checks

def browser_check(base):
    # Browser tooling is optional for data-only commands.
    from playwright.sync_api import sync_playwright, expect
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or shutil.which('chromium'))
        try:
            page=browser.new_page(viewport={'width':1440,'height':1000},reduced_motion='reduce')
            def navigate(route):
                nav = '.mobile-dock' if page.locator('.mobile-dock').is_visible() else 'header nav'
                page.locator(f'{nav} a[href="#{route}"]').click()
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' else None)
            response=page.goto(base,wait_until='domcontentloaded',timeout=15000)
            assert response and response.ok and 'content-security-policy' in response.headers
            expect(page.locator('#status')).to_contain_text('DEMONSTRATION DATA',timeout=10000)
            expect(page.locator('.cin-hero')).to_be_visible()
            assert page.locator('header nav a').count()==4
            image = page.locator('.theme-card img').first
            image.scroll_into_view_if_needed()
            page.wait_for_function('(img) => img.complete && img.naturalWidth > 0', arg=image.element_handle(), timeout=10000)
            page.evaluate('window.scrollTo(0,0)')
            navigate('map');expect(page.locator('.school')).to_have_count(9)
            page.locator('.school [data-add]').first.click();page.locator('.school [data-add]').nth(1).click()
            navigate('compare');expect(page.locator('table')).to_be_visible()
            page.reload();expect(page.locator('table')).to_be_visible();expect(page.locator('thead th')).to_have_count(3)
            navigate('method');expect(page.locator('.source')).to_have_count(16)
            expect(page.locator('#source-summary')).to_contain_text('16 source families')
            navigate('map');page.locator('.school [data-detail]').first.click();expect(page.locator('dialog')).to_be_visible();page.keyboard.press('Escape');expect(page.locator('dialog')).not_to_be_visible()
            assert not errors,errors
            print('PASS: real browser origin, CSP, local assets, comparison persistence across reload, map drawer, source directory and navigation.')
        finally:browser.close()

def browser_main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base',default='http://127.0.0.1:8000');browser_check(p.parse_args().base)

# endregion


# region 08 | Command line entry point

def main():
    """Dispatch a command without changing the original argument contract."""
    commands = {
        'backup': backup_main,
        'migrate-data': migrate_main,
        'check-data': check_data,
        'verify-snapshot': verify_snapshot,
        'smoke': smoke_main,
        'browser-origin': browser_main,
    }
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        print("Available commands: " + ", ".join(commands))
        return 0 if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help") else 2
    command = sys.argv.pop(1)
    return commands[command]()


if __name__ == "__main__":
    raise SystemExit(main())

# endregion

