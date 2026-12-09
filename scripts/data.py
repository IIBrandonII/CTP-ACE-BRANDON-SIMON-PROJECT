"""Scholytics official source acquisition, registration, identity normalization and processing.

Use the foldable sections below to navigate this file.
"""

# CONTENTS
# 01 | Publisher URL and report validation
# 02 | Acquisition settings and official downloads
# 03 | Manual source registration
# 04 | Reviewed identity normalization
# 05 | Receipt-verified data processing
# 06 | Import reviewed identities
# 07 | Command line entry point

import argparse
import concurrent.futures
import csv
import datetime
import hashlib
import json
import os
import re
import socket
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

from app import inventory, store
from app.inventory import raw_dir, inventory as inventory_rows, DOWNLOADED, manifest, catalog
from app.scoring import score, band
from scripts.research import compute, records

# region 01 | Publisher URL and report validation

class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.current=None; self.links=[]
    def handle_starttag(self, tag, attrs):
        if tag=='a': self.current=[dict(attrs).get('href',''), []]
    def handle_data(self, data):
        if self.current is not None:self.current[1].append(data)
    def handle_endtag(self, tag):
        if tag=='a' and self.current is not None:
            href, parts=self.current;self.links.append((href,' '.join(''.join(parts).split())));self.current=None

def official_url(url, hosts):
    p=urlparse(url)
    return p.scheme=='https' and p.hostname in hosts and not p.username and not p.password and p.port in (None,443)

def resolve_report(html, page, label, hosts):
    """Require an exact, unique label and an official downloadable file."""
    parser=Links();parser.feed(html)
    wanted=' '.join(label.casefold().replace('–','-').split())
    matches={urljoin(page, href) for href,text in parser.links if ' '.join(text.casefold().replace('–','-').split())==wanted and href}
    if len(matches)!=1:raise ValueError(f'Expected one exact publisher link for {label!r}; found {len(matches)}. Manual review required.')
    url=matches.pop()
    if not official_url(url,hosts) or not urlparse(url).path.lower().endswith(('.xlsx','.csv')):
        raise ValueError('Publisher link is not an approved CSV/XLSX download; manual review required.')
    return url

# endregion


# region 02 | Acquisition settings and official downloads

ROOT=Path(__file__).resolve().parents[1]; RAW=raw_dir();RAW.mkdir(parents=True,exist_ok=True)
PAGE_SIZE=5000

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def fetch(url,read,headers=None):
    h={'User-Agent':'Scholytics/8.0 (public data research)'};h.update(headers or {})
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=90) as r:return read(r)
        except Exception as e:
            if isinstance(getattr(e,'reason',None),socket.gaierror) or i==2 or getattr(e,'code',0) in (400,401,403,404):raise
            time.sleep(2**i)
def get(url):
    h={'Accept':'application/json'}
    if os.getenv('SOCRATA_APP_TOKEN'):h['X-App-Token']=os.environ['SOCRATA_APP_TOKEN']
    return fetch(url,json.load,h)

def save_report(url,name,hosts):
    if not re.fullmatch(r'[a-z0-9_]+',name) or not official_url(url,hosts):raise ValueError('Invalid workbook configuration')
    ext=Path(urllib.parse.urlparse(url).path).suffix.lower()
    if ext not in ('.xlsx','.csv'):raise ValueError('Unsupported report file type')
    fd,temp=tempfile.mkstemp(prefix=f'.{name}-',suffix='.part',dir=RAW);os.close(fd);tmp=Path(temp)
    try:
        def receive(response):
            if not official_url(response.geturl(),hosts):raise ValueError('Unexpected publisher redirect')
            with tmp.open('wb') as out:
                while chunk:=response.read(1024*1024):out.write(chunk)
        fetch(url,receive)
        if ext=='.xlsx':
            with zipfile.ZipFile(tmp) as z:
                if not {'[Content_Types].xml','xl/workbook.xml'}<=set(z.namelist()) or z.testzip():raise ValueError('Invalid XLSX workbook')
        else:
            with tmp.open(encoding='utf-8-sig',newline='') as f:
                reader=csv.reader(f);header=next(reader,[])
                if len(header)<2 or len(set(header))!=len(header) or any(not h.strip() for h in header):raise ValueError('Invalid CSV header')
                count=0
                for row in reader:
                    if len(row)!=len(header):raise ValueError('Invalid CSV row length')
                    count+=1
                if not count:raise ValueError('Empty CSV')
        with tmp.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
        # Content-addressed snapshots prevent failed multi-file refreshes from corrupting old receipts.
        dst=RAW/f'{name}-{digest[:16]}{ext}';tmp.replace(dst)
        return {'status':'downloaded','sha256':digest,'file':dst.name,'publisher_url':url,'time':now()}
    finally:tmp.unlink(missing_ok=True)

def cursor_where(base,field,last):
    if field not in ('collision_id','unique_id') or not re.fullmatch(r'[0-9]+',str(last)):raise ValueError('Invalid paging cursor')
    return f"({base}) AND {field} > '{last}'" if base else f"{field} > '{last}'"

def download(s):
    if not re.fullmatch(r'[a-z0-9_]+',s['id']) or s['format'] not in ('json','geojson','manual'):raise ValueError('Invalid source configuration')
    if s['format']!='manual' and not re.fullmatch(r'[a-z0-9]{4}-[a-z0-9]{4}',s.get('dataset','')):raise ValueError('Invalid Socrata identifier')
    if s['format']=='manual':
        if s.get('discover'):
            d=s['discover']
            try:
                if not official_url(s['url'],d['hosts']):raise ValueError('Invalid publisher page')
                def html(r):
                    if not official_url(r.geturl(),d['hosts']):raise ValueError('Unexpected publisher redirect')
                    return r.read(4*1024*1024).decode('utf-8',errors='replace')
                url=resolve_report(fetch(s['url'],html),s['url'],d['label'],d['hosts'])
                receipt=save_report(url,s['id'],d['hosts']);return {**receipt,'status':DOWNLOADED,'reporting_period':d['period']}
            except Exception as e:return {'status':'download failed','error':str(e),'url':s['url'],'manual_fallback':True}
        if not s.get('downloads'):return {'status':'manual download required','url':s['url']}
        results={};hosts={'infohub.nyced.org'}
        for name,url in s['downloads'].items():
            if not re.fullmatch(r'[a-z0-9_]+',name) or not official_url(url,hosts):raise ValueError('Invalid workbook configuration')
            try:results[name]=save_report(url,name,hosts)
            except Exception as e:results[name]={'status':'download failed','error':str(e)}
        return {'status':'download failed' if any(v['status']=='download failed' for v in results.values()) else DOWNLOADED,'files':results}
    dst=RAW/(s['id']+'.'+('geojson' if s['format']=='geojson' else 'jsonl'));tmp=dst.with_suffix(dst.suffix+'.part'); count=0
    try:
        base='https://data.cityofnewyork.us/resource/'+s['dataset']
        count_params={'$select':'count(*) as n'}
        if s.get('where'):count_params['$where']=s['where']
        count_url=base+'.json?'+urllib.parse.urlencode(count_params)
        expected=int(get(count_url)[0]['n'])
        if expected<=0:raise ValueError('Publisher reports no records')
        if s['format']=='geojson':
            # First use the existing resource endpoint; some newer views require v3 export.
            try:obj=get(base+'.geojson?'+urllib.parse.urlencode({'$limit':50000}))
            except Exception as e:
                if getattr(e,'code',0) not in (400,404,405,406,500):raise
                obj=get('https://data.cityofnewyork.us/api/v3/views/'+s['dataset']+'/query.geojson?'+urllib.parse.urlencode({'query':'SELECT * LIMIT 50000'}))
            if obj.get('type')!='FeatureCollection' or any(f.get('type')!='Feature' or not f.get('geometry') for f in obj['features']):raise ValueError('Invalid GeoJSON feature collection')
            count=len(obj['features'])
            if not count or count>=50000:raise ValueError('Empty or potentially truncated geometry')
            tmp.write_text(json.dumps(obj))
        else:
            last=None;seen=set();cursor=s.get('cursor')
            with tmp.open('w') as f:
                while count<expected:
                    params={'$limit':PAGE_SIZE,'$order':s.get('order',':id')}
                    if not cursor:params['$offset']=count
                    where=s.get('where','')
                    if cursor and last is not None:where=cursor_where(where,cursor,last)
                    if where:params['$where']=where
                    if s.get('select'):params['$select']=s['select']
                    page=get(base+'.json?'+urllib.parse.urlencode(params))
                    if not isinstance(page,list):raise ValueError('Expected JSON records')
                    if count+len(page)>expected:raise ValueError('More records than publisher count')
                    for row in page:
                        if not isinstance(row,dict):raise ValueError('Expected record object')
                        if cursor:
                            key=str(row.get(cursor,''))
                            if not re.fullmatch('[0-9]+',key) or key in seen:raise ValueError('Missing or duplicate publisher cursor')
                            seen.add(key);last=key
                        f.write(json.dumps(row,separators=(',',':'),allow_nan=False)+'\n')
                    count+=len(page)
                    if count%25000==0 or count==expected:print(f'{s["id"]}: {count:,}/{expected:,} rows',flush=True)
                    if len(page)<PAGE_SIZE:break
            if not count:raise ValueError('No records')
        if count!=expected or int(get(count_url)[0]['n'])!=expected:raise ValueError('Count reconciliation failed or publisher changed during download')
        with tmp.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
        tmp.replace(dst)
        return {'status':DOWNLOADED,'records':count,'publisher_count':expected,'sha256':digest,'file':dst.name,'time':now(),'where':s.get('where'),'select':s.get('select'),'publisher_url':s['url'] if 'url' in s else base+'.json'}
    except Exception as e:
        tmp.unlink(missing_ok=True);return {'status':'download failed','error':str(e),'retained_previous':dst.exists()}

def write_manifest(path,state):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(state,indent=2));temp.replace(path)

def download_main():
    ap=argparse.ArgumentParser();ap.add_argument('--only',nargs='+');ap.add_argument('--missing',action='store_true',help='Skip source families with checksum-verified receipts');args=ap.parse_args();sources=json.loads((ROOT/'data/sources.json').read_text()); chosen=[s for s in sources if not args.only or s['id'] in args.only]
    if not chosen or (args.only and set(args.only)!={s['id'] for s in chosen}):ap.error('Unknown dataset ID')
    mf=RAW/'manifest.json';state,error=manifest(RAW)
    if error:raise ValueError(error+' Repair the manifest before downloading.')
    if args.missing:
        good={x['id'] for x in inventory_rows(RAW,verify_hash=True) if x['status']==DOWNLOADED}
        for s in chosen:
            if s['id'] in good:print(s['id'],'existing receipt verified; skipped',flush=True)
        chosen=[s for s in chosen if s['id'] not in good]
    retry_failed=False
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(download,s):s for s in chosen}
        for future in concurrent.futures.as_completed(futures):
            s=futures[future];result=future.result();result['attempted_at']=now();previous=state.get(s['id'],{})
            if result['status']=='manual download required' and previous.get('method')=='operator-attested manual acquisition':
                print(s['id'],'retained manual acquisition receipt',flush=True);continue
            if result['status']=='download failed':
                retry_failed=True;detail=result.get('error') or '; '.join(f'{k}: {v.get("error")}' for k,v in result.get('files',{}).items() if v.get('error'))
                print(s['id'],'download failed:',detail,flush=True)
                previous_status=next(x['status'] for x in inventory_rows(RAW,verify_hash=True) if x['id']==s['id'])
                if previous_status==DOWNLOADED:
                    previous['last_refresh_failure']={'attempted_at':result['attempted_at'],'error':detail};state[s['id']]=previous;write_manifest(mf,state);print(s['id'],'previous verified receipt retained',flush=True);continue
            state[s['id']]=result;write_manifest(mf,state);print(s['id'],result['status'],flush=True)
    return int(retry_failed or any(state[s['id']]['status']=='download failed' for s in chosen))

# endregion


# region 03 | Manual source registration

PUBLISHERS={'infohub.nyced.org','www.nycenet.edu','www.nysed.gov','data.cityofnewyork.us','www.schools.nyc.gov','schools.nyc.gov'}

def register(source_id, file, publisher_url, period, directory=None):
    folder=Path(directory) if directory is not None else raw_dir()
    source=next((s for s in catalog() if s['id']==source_id),None)
    if not source or source['format']!='manual' or source.get('downloads'):
        raise ValueError('Choose a manual-selection source (LCGMS, SSEC or School Quality).')
    url=urlparse(publisher_url)
    if url.scheme!='https' or url.hostname not in PUBLISHERS or url.username or url.password:
        raise ValueError('Provide an HTTPS official publisher URL.')
    if not period.strip():raise ValueError('Reporting period required.')
    file=Path(file)
    if not file.is_file() or file.is_symlink():raise ValueError('Source must be a local regular file.')
    ext=file.suffix.lower()
    folder.mkdir(parents=True,exist_ok=True)
    current,error=manifest(folder)
    if error:raise ValueError(error+' Repair the manifest before registering a new file.')
    # Hash and validate the copied bytes, not a separate potentially changed input.
    fd,name=tempfile.mkstemp(prefix='.register-',dir=folder)
    try:
        with os.fdopen(fd,'wb') as out,file.open('rb') as src:
            while chunk:=src.read(1024*1024):out.write(chunk)
        staged=Path(name)
        if ext=='.xlsx':
            with zipfile.ZipFile(staged) as book:
                if not {'[Content_Types].xml','xl/workbook.xml'}<=set(book.namelist()) or book.testzip():raise ValueError('Invalid XLSX workbook.')
        elif ext=='.csv':
            with staged.open(encoding='utf-8-sig',newline='') as f:
                reader=csv.reader(f);headers=next(reader,[])
                if not headers or any(not h.strip() for h in headers) or len(set(headers))!=len(headers):raise ValueError('Invalid CSV header.')
                count=0
                for row in reader:
                    if len(row)!=len(headers):raise ValueError('Inconsistent CSV row length.')
                    count+=1
                if count==0:raise ValueError('Empty CSV file.')
        else:raise ValueError('Only CSV and XLSX are supported.')
        with staged.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
        dst=folder/f'{source_id}-{digest[:16]}{ext}'
        if dst.exists():
            with dst.open('rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=digest:raise ValueError('Existing file checksum mismatch.')
        else:os.link(staged,dst)
        receipt={'status':DOWNLOADED,'file':dst.name,'sha256':digest,'publisher_url':publisher_url,'reporting_period':period.strip(),'method':'operator-attested manual acquisition','time':datetime.datetime.now(datetime.timezone.utc).isoformat()}
        current[source_id]=receipt
        fd2,tmp=tempfile.mkstemp(prefix='.manifest-',dir=folder)
        try:
            with os.fdopen(fd2,'w',encoding='utf-8') as f:json.dump(current,f,indent=2)
            os.replace(tmp,folder/'manifest.json')
        finally:Path(tmp).unlink(missing_ok=True)
        return receipt
    finally:Path(name).unlink(missing_ok=True)

def register_main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source');p.add_argument('file',type=Path);p.add_argument('--publisher-url',required=True);p.add_argument('--period',required=True);p.add_argument('--attest',action='store_true',required=True,help='Confirm you obtained this file from the stated publisher.')
    a=p.parse_args();print(json.dumps(register(a.source,a.file,a.publisher_url,a.period),indent=2))

# endregion


# region 04 | Reviewed identity normalization

REQUIRED=('id','name','borough','district','zip','address','grade_min','grade_max','lat','lon','period','source')
def convert(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not set(REQUIRED)<=set(reader.fieldnames or []):raise ValueError('Missing required columns: '+', '.join(REQUIRED))
        rows=[]
        for r in reader:
            if r.get('reviewed','').lower()!='true':raise ValueError('Each row requires explicit review')
            result={k:r[k].strip() for k in REQUIRED};result.update(grade_min=int(r['grade_min']),grade_max=int(r['grade_max']),lat=float(r['lat']),lon=float(r['lon']),metrics=[None]*6,programs={},trend=[],verified=True)
            if not 0<=result['grade_min']<=result['grade_max']<=12:raise ValueError('Invalid grade range')
            if (result['grade_min'],result['grade_max']) in {(0,5),(0,6),(0,8),(6,8)}:rows.append(result)
    return rows

def normalize_main():
    p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.write_text(json.dumps(convert(a.input),indent=2))

# endregion


# region 05 | Receipt-verified data processing

def atomic(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        tmp=Path(f.name)
        try:json.dump(obj,f,indent=2,allow_nan=False)
        except Exception:tmp.unlink(missing_ok=True);raise
    tmp.replace(path)

def clean_rows(path,dest):
    seen=set();count=duplicates=0;columns=set()
    with tempfile.NamedTemporaryFile('w',dir=dest.parent,delete=False,encoding='utf8') as out:
        tmp=Path(out.name)
        try:
            for row in records(path):
                if not isinstance(row,dict):raise ValueError('Expected row object')
                text=json.dumps(row,sort_keys=True,allow_nan=False,separators=(',',':'));key=hashlib.sha256(text.encode()).digest();columns.update(row)
                if key in seen:duplicates+=1;continue
                seen.add(key);out.write(text+'\n');count+=1
        except Exception:tmp.unlink(missing_ok=True);raise
    tmp.replace(dest);return {'rows':count,'exact_duplicates_removed':duplicates,'columns':sorted(columns)}

def profile_other(path,dest):
    if path.suffix=='.geojson':
        obj=json.loads(path.read_text());features=obj['features']
        if obj['type']!='FeatureCollection' or not isinstance(features,list):raise ValueError('Invalid feature collection')
        atomic(dest,obj);return {'features':len(features),'note':'Topology and reporting-year review pending'}
    if path.suffix=='.xlsx':
        from openpyxl import load_workbook
        wb=load_workbook(path,read_only=True,data_only=True);sheets=[]
        try:
            for sheet in wb:
                rows=sheet.iter_rows(values_only=True);first=next(rows,());n=sum(any(v is not None for v in row) for row in rows);sheets.append({'sheet':sheet.title,'first_row':[str(v) if v is not None else None for v in first],'nonempty_rows_after_first':n})
        finally:wb.close()
        report={'worksheets':sheets,'note':'Header and school-year mappings require review'};atomic(dest,report);return report
    if path.suffix=='.csv':
        with path.open(encoding='utf-8-sig',newline='') as f:
            r=csv.DictReader(f);report={'columns':r.fieldnames,'rows':sum(1 for _ in r),'note':'Semantic mapping requires review'}
        atomic(dest,report);return report
    raise ValueError('Unsupported input format')

def build_pipeline(raw=None,clean=None,analytics=None,reviewed=None):
    raw=Path(raw or inventory.raw_dir());clean=Path(clean or ROOT/'data/clean-data');analytics=Path(analytics or ROOT/'data/analytics-data');clean.mkdir(parents=True,exist_ok=True);analytics.mkdir(parents=True,exist_ok=True)
    state,_=inventory.manifest(raw);report={'public_rankings_ready':False,'source_families':[],'research_collision_evidence':'unavailable','note':'Cleaning is not statistical validation. Only receipt-verified inputs processed.'};outputs={}
    (analytics/'collision-evidence.json').unlink(missing_ok=True)
    for source in inventory.inventory(raw,verify_hash=True):
        sid=source['id'];result={'id':sid,'status':source['status'],'files':[]};report['source_families'].append(result)
        if source['status']!=inventory.DOWNLOADED:continue
        receipts=state[sid].get('files') or {'main':state[sid]};paths=[]
        try:
            for key,receipt in receipts.items():
                if not isinstance(key,str) or not re.fullmatch(r'[a-z0-9_]+',key):raise ValueError('Invalid receipt key')
                path=raw/receipt['file'];dest=clean/(sid+'-'+key+('.jsonl' if path.suffix=='.jsonl' else '.geojson' if path.suffix=='.geojson' else '.profile.json'))
                profile=clean_rows(path,dest) if path.suffix=='.jsonl' else profile_other(path,dest)
                result['files'].append({'input':path.name,'sha256':receipt['sha256'],'output':dest.name,**profile});paths.append(dest)
            result['status']='processed; review pending';outputs[sid]=paths
        except Exception as e:result['status']='processing failed';result['error']=str(e)
    if reviewed:
        rows=convert(Path(reviewed));atomic(clean/'reviewed-schools.json',rows)
        if rows and all(k in outputs for k in ('collisions','persons')):
            evidence=compute(rows,records(outputs['collisions'][0]),records(outputs['persons'][0]));atomic(analytics/'collision-evidence.json',evidence);report['research_collision_evidence']='calculated; not approved for publication'
    demo=json.loads((ROOT/'data/clean-data/demo/schools.json').read_text());atomic(analytics/'demo-scores.json',{'mode':'fictional demonstration','schools':[{'id':r['id'],'score':score(r['metrics']),'band':band(score(r['metrics']))} for r in demo]});atomic(analytics/'pipeline-report.json',report);return report

def pipeline_main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reviewed',type=Path);a=p.parse_args();r=build_pipeline(reviewed=a.reviewed);print(json.dumps(r,indent=2));return int(any(s['status']!='processed; review pending' for s in r['source_families']))

# endregion


# region 06 | Import reviewed identities

def import_reviewed_main():
    from app.store import init, replace_live
    p=argparse.ArgumentParser();p.add_argument('file',type=Path);a=p.parse_args();init();replace_live(json.loads(a.file.read_text()));print('Reviewed school identities imported')

# endregion


# region 07 | Command line entry point

def main():
    """Dispatch a command without changing the original argument contract."""
    commands = {
        'download': download_main,
        'register-source': register_main,
        'normalize-identity': normalize_main,
        'process': pipeline_main,
        'import-reviewed': import_reviewed_main,
    }
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        print("Available commands: " + ", ".join(commands))
        return 0 if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help") else 2
    command = sys.argv.pop(1)
    return commands[command]()


if __name__ == "__main__":
    raise SystemExit(main())

# endregion

