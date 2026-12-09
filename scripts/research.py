"""Scholytics scientific snapshot rebuilding, geometry and private-school evidence.
Numerical dependencies are required only for a scientific rebuild, not geometry or private imports.

Use the foldable sections below to navigate this file.
"""

# CONTENTS
# 01 | Dependency-free polygon geometry
# 02 | Spatial collision evidence
# 03 | Historical private-school catalog
# 04 | Scientific research settings, helpers and full rebuild
# 05 | Command line entry point

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
import zipfile
from collections import Counter, defaultdict
from fractions import Fraction
from math import isfinite
from pathlib import Path

from app.scoring import WEIGHTS, distance_m
from app.search import normalize_search

# region 01 | Dependency-free polygon geometry

def _orientation(a, b, p):
    """Sign of cross product; exact fallback for near-collinear float input."""
    left = (b[0] - a[0]) * (p[1] - a[1])
    right = (b[1] - a[1]) * (p[0] - a[0])
    cross = left - right
    if abs(cross) <= 1e-14 * (abs(left) + abs(right)):
        ax, ay = map(Fraction, a)
        bx, by = map(Fraction, b)
        px, py = map(Fraction, p)
        cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    return (cross > 0) - (cross < 0)


def _bounds(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def _in_bounds(bounds, p):
    x0, y0, x1, y1 = bounds
    return x0 <= p[0] <= x1 and y0 <= p[1] <= y1


def _compile_ring(raw):
    points = tuple((float(p[0]), float(p[1])) for p in raw)
    if (len(points) < 4 or points[0] != points[-1]
            or not all(isfinite(v) for p in points for v in p)
            or len(set(points)) < 3):
        raise ValueError('Invalid GeoJSON linear ring')
    return _bounds(points), tuple(zip(points, points[1:]))


def _ring_location(ring, p):
    """Return -1 outside, 0 on boundary, 1 inside a closed ring."""
    bounds, edges = ring
    if not _in_bounds(bounds, p):
        return -1
    inside = False
    x, y = p
    for a, b in edges:
        if min(a[1], b[1]) <= y <= max(a[1], b[1]):
            sign = _orientation(a, b, p)
            if sign == 0 and min(a[0], b[0]) <= x <= max(a[0], b[0]):
                return 0
            # Half-open crossing rule prevents counting shared vertices twice.
            if (a[1] > y) != (b[1] > y) and (sign > 0) == (b[1] > a[1]):
                inside = not inside
    return 1 if inside else -1


class PolygonCoverage:
    """Precompiled valid publisher geometry; covers includes hole boundaries."""
    def __init__(self, geometry):
        kind = geometry.get('type')
        coords = geometry.get('coordinates')
        if kind == 'Polygon':
            coords = [coords]
        elif kind != 'MultiPolygon':
            raise ValueError('Expected GeoJSON Polygon or MultiPolygon')
        if not coords or any(not poly for poly in coords):
            raise ValueError('Empty GeoJSON polygon')
        self.polygons = tuple(tuple(_compile_ring(r) for r in poly) for poly in coords)

    def covers(self, lon, lat):
        p = float(lon), float(lat)
        if not all(map(isfinite, p)):
            return False
        for shell, *holes in self.polygons:
            outer = _ring_location(shell, p)
            if outer == -1:
                continue
            if outer == 0 or not any(_ring_location(hole, p) == 1 for hole in holes):
                return True
        return False

# endregion


# region 02 | Spatial collision evidence

def records(p):
    with p.open() as f:
        for line in f:
            if line.strip():yield json.loads(line)
def compute(schools,crashes,persons):
    grid=defaultdict(list);points={};seen={};missing=0
    for c in crashes:
        cid=str(c.get('collision_id') or '')
        if not cid:raise ValueError('Crash missing ID')
        try:lat,lon=float(c['latitude']),float(c['longitude'])
        except (ValueError,KeyError,TypeError):missing+=1;continue
        if not (40.45<=lat<=40.95 and -74.3<=lon<=-73.65):missing+=1;continue
        if cid in points:
            if points[cid]!=(lat,lon):raise ValueError('Conflicting duplicate crash '+cid)
            continue
        points[cid]=(lat,lon);grid[math.floor(lat*100),math.floor(lon*100)].append(cid)
    children=defaultdict(int);unknown_age=0;unmatched=0
    for p in persons:
        if str(p.get('person_type','')).casefold()!='pedestrian' or str(p.get('person_injury','')).casefold() not in ('injured','killed'):continue
        uid=str(p.get('unique_id') or '')
        if not uid:raise ValueError('Person missing unique ID')
        fingerprint=(str(p.get('collision_id') or ''),str(p.get('person_age')),str(p.get('person_injury','')).casefold())
        if uid in seen:
            if seen[uid]!=fingerprint:raise ValueError('Conflicting duplicate person '+uid)
            continue
        seen[uid]=fingerprint;cid=fingerprint[0]
        if cid not in points:unmatched+=1;continue
        try:age=int(p['person_age'])
        except (KeyError,ValueError,TypeError):unknown_age+=1;continue
        if not 0<=age<=120:unknown_age+=1;continue
        if age<18:children[cid]+=1
    result=[]
    for s in schools:
        lat,lon=s['lat'],s['lon'];a,b=math.floor(lat*100),math.floor(lon*100)
        nearby=[cid for i in range(a-1,a+2) for j in range(b-1,b+2) for cid in grid[i,j] if distance_m(lat,lon,*points[cid])<=200]
        result.append({'id':s['id'],'crashes_200m':len(nearby),'child_pedestrian_injuries_or_deaths_200m':sum(children[c] for c in nearby)})
    return {'status':'research only; no exposure normalization or safety score','missing_crash_coordinates':missing,'unknown_pedestrian_age':unknown_age,'unmatched_person_crashes':unmatched,'schools':result}

def spatial_main():
    p=argparse.ArgumentParser();p.add_argument('schools',type=Path);p.add_argument('crashes',type=Path);p.add_argument('persons',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.write_text(json.dumps(compute(json.loads(a.schools.read_text()),records(a.crashes),records(a.persons)),indent=2))

# endregion


# region 03 | Historical private-school catalog

PSS_URL='https://nces.ed.gov/surveys/pss/pssdata.asp'
EDGE_URL='https://services1.arcgis.com/Ua5sjt3LWTPigjyD/arcgis/rest/services/Private_School_Locations_Current/FeatureServer/0'
COUNTIES={'36005':'Bronx','36047':'Brooklyn','36061':'Manhattan','36081':'Queens','36085':'Staten Island'}
GRADE_FIELDS={0:'P155',**{g:f'P{175+10*g}' for g in range(1,13)}}
def rows(path, fields):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            candidates=[x for x in z.infolist() if x.filename.lower().endswith('.csv') and x.file_size<400_000_000]
            if len(candidates)!=1:raise ValueError('Expected one CSV in official archive')
            data=z.read(candidates[0])
    else:data=path.read_bytes()
    for encoding in ('utf-8-sig','cp1252'):
        try:text=data.decode(encoding);break
        except UnicodeDecodeError:continue
    reader=csv.DictReader(io.StringIO(text))
    actual={k.strip().upper() for k in reader.fieldnames or []}
    if not fields<=actual:raise ValueError('Missing required official columns: '+', '.join(sorted(fields-actual)))
    return [{k.strip().upper():(v or '').strip() for k,v in r.items() if k is not None} for r in reader]
def norm_id(v):
    v=v.strip().upper()
    return v.zfill(8) if v.isdigit() else v

def build_private_catalog(pss,edge,district_file):
    p=rows(pss,{'PPIN',*GRADE_FIELDS.values(),'P145'})
    e=rows(edge,{'PPIN','NAME','STREET','STATE','ZIP','CNTY','LAT','LON','SCHOOLYEAR'})
    lookup={};duplicates=set()
    for r in p:
        k=norm_id(r['PPIN'])
        if k in lookup:duplicates.add(k)
        lookup[k]=r
    districts=[(str(f['properties']['schooldist']),PolygonCoverage(f['geometry'])) for f in json.loads(district_file.read_text())['features']]
    out=[];seen=set();audit={'pss_rows':len(p),'edge_rows':len(e),'excluded':{}}
    def reject(reason):audit['excluded'][reason]=audit['excluded'].get(reason,0)+1
    for r in e:
        county=r['CNTY'];key=norm_id(r['PPIN']);g=lookup.get(key)
        if county not in COUNTIES or r['STATE']!='NY':continue
        if not re.fullmatch(r'[A-Z0-9]{8}',key) or key in duplicates or key in seen or not g:reject('identity missing or duplicate');continue
        if r['SCHOOLYEAR'].replace(' ','') not in ('2023-24','2023-2024','202324','2023–24','2023–2024'):reject('unexpected source year');continue
        served=[v for v,k in GRADE_FIELDS.items() if g[k]=='1']
        if not served or min(served)>8:reject('no confirmed K–8 grade');continue
        try:lat=float(r['LAT']);lon=float(r['LON'])
        except ValueError:reject('missing coordinates');continue
        if not(40.45<=lat<=40.95 and -74.3<=lon<=-73.65) or not re.fullmatch(r'\d{5}(?:-\d{4})?',r['ZIP']) or not r['NAME'] or not r['STREET']:reject('invalid physical identity');continue
        matches=[d for d,geom in districts if geom.covers(lon,lat)]
        if len(matches)!=1:reject('ambiguous geographic district');continue
        seen.add(key);lo,hi=min(served),max(served);grade=lambda x:'K' if x==0 else str(x)
        out.append({'id':'PSS-'+key,'name':r['NAME'],'sector':'private','borough':COUNTIES[county],'district':str(int(matches[0])),'zip':r['ZIP'][:5],'address':r['STREET'],'grade_min':lo,'grade_max':hi,'served_grades':served,'grade_label':('PK' if g['P145']=='1' else grade(lo))+'–'+grade(hi),'lat':lat,'lon':lon,'source':PSS_URL,'coordinate_source':EDGE_URL,'period':'NCES PSS / EDGE 2023–24 historical snapshot; current grades/address unconfirmed'})
    if not out:raise ValueError('No eligible NYC private schools — check the inputs and school year')
    return {'coverage':'Historical NCES PSS/EDGE matched subset; private census not verified current','schools':out,'audit':audit,'inputs':{'pss_sha256':sha(pss),'edge_sha256':sha(edge),'district_sha256':sha(district_file)},'sources':[PSS_URL,EDGE_URL]}

def private_catalog_main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--pss',type=Path,required=True);p.add_argument('--edge',type=Path,required=True);p.add_argument('--attest',action='store_true',required=True,help='Attest both inputs are authentic official 2023–24 publisher exports');a=p.parse_args()
    out=build_private_catalog(a.pss,a.edge,RAW/'school_district_boundaries.geojson');dest=RAW/'private_catalog_import.json'
    if dest.exists():raise FileExistsError('Do not overwrite a prior reviewed import. Work in a fresh project copy.')
    # Preserve publisher files alongside derived import and receipt.
    import shutil
    for label,source in [('nces_pss_2023_24',a.pss),('nces_edge_2023_24',a.edge)]:
        target=RAW/(label+source.suffix.lower());
        if target.exists():raise FileExistsError(target)
        shutil.copy2(source,target)
    temp=dest.with_suffix('.part');temp.write_text(json.dumps(out,indent=2));temp.replace(dest)
    print(json.dumps({'imported':len(out['schools']),'audit':out['audit']},indent=2));print('Run python3 -m scripts.research rebuild in the working copy, review the snapshot, and rerun tests.')

# endregion


# region 04 | Scientific research settings, helpers and full rebuild

ROOT=Path(__file__).resolve().parents[1]; RAW=ROOT/'data/row-data'; CLEAN=ROOT/'data/clean-data'; OUT=ROOT/'data/analytics-data'; WEB=ROOT/'web/assets/layers'
BORO={'M':'Manhattan','X':'Bronx','K':'Brooklyn','Q':'Queens','R':'Staten Island'}
SCOPE={(0,5),(0,6),(0,8),(6,8)}
METRIC_KEYS=['child','incidents','cafeteria','traffic','air','perception']
PROGRAMS={'Computer science':r'\bcomputer science\b','Scratch':r'\bScratch\b','Python':r'\bPython\b','Robotics':r'\brobotics\b','LEGO robotics':r'\blego\s+robotics\b','Engineering design':r'\bengineering design\b','Science lab':r'\bscience laborator(?:y|ies)\b|\bscience labs?\b','Environmental science':r'\benvironmental science\b','Advanced mathematics':r'\badvanced math(?:ematics)?\b','Algebra I':r'\balgebra (?:i|1)\b','Game development':r'\bgame development\b','STEM club':r'\bstem clubs?\b','Science fair':r'\bscience fairs?\b','After-school STEM':r'\bafter[- ]school stem\b'}
def jsonout(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False));t.replace(p)
def number(x):
 try:
  n=float(x);return n if math.isfinite(n) else None
 except (TypeError,ValueError):return None
def text(x):
 import pandas as pd
 return '' if pd.isna(x) else str(x).strip()
def integer(x):
 n=number(x);return int(n) if n is not None and n>=0 and n.is_integer() else None
def exact_grades(s):
 g=sorted({0 if x=='0K' else int(x) for x in str(s).split(',') if x=='0K' or x.isdigit()});return (g[0],g[-1]) if g and g==list(range(g[0],g[-1]+1)) else None
def unique_map(df,key):
 return {str(r[key]):r for _,r in df[~df[key].duplicated(False)&df[key].notna()].iterrows()}
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load_months(prefix):
 import pandas as pd
 frames=[]; counts={}
 for y in range(2023,2026):
  for m in range(1,13):
   key=f'{y}-{m:02d}';p=RAW/f'{prefix}_{key}.csv';d=pd.read_csv(p,dtype=str);assert d.crash_date.str.startswith(key).all(),p.name;counts[key]=len(d);frames.append(d)
 return pd.concat(frames,ignore_index=True),counts
def unit_xyz(lat,lon):
 import numpy as np
 a,b=np.radians(lat),np.radians(lon);return np.column_stack((np.cos(a)*np.cos(b),np.cos(a)*np.sin(b),np.sin(a)))
def percentile(values,higher=False):
 import pandas as pd
 s=pd.Series(values,dtype=float);n=s.count()
 if not n:return [None]*len(s)
 # Midrank empirical percentile, direction explicit, constant cohort = 50.
 p=(s.rank(method='average',ascending=higher)-.5)/n*100
 return [round(float(v),2) if pd.notna(v) else None for v in p]
def score(v,weights=WEIGHTS):return round(sum(a*b for a,b in zip(v,weights))/sum(weights),2) if all(x is not None for x in v) else None

def build():
 import numpy as np
 import pandas as pd
 import shapefile
 from scipy.spatial import cKDTree
 from app.inventory import inventory,DOWNLOADED
 receipts=inventory(RAW,verify_hash=True);assert all(r['status']==DOWNLOADED for r in receipts),receipts
 derivation=json.loads((RAW/'derivation.json').read_text());assert all(sha(RAW/n)==d for n,d in derivation['school_points']['files'].items()),'School point receipt mismatch'
 receipt=json.loads((RAW/'missing_months_acquisition.json').read_text());assert all(sha(RAW/d['filename'])==d['sha256'] for d in receipt['datasets']),'Missing-month source receipt mismatch'
 audit={'acquisition_families':len(receipts),'source_hashes_verified':True,'public_rankings_approved':False,'validation_scope':'internal integrity, reproducibility, spatial cross-check and sensitivity; no external outcome or expert validation'}
 loc=pd.read_csv(RAW/'school_locations.csv',dtype=str);pts=pd.DataFrame([r.as_dict() for r in shapefile.Reader(str(RAW/'SchoolPoints_APS_2024_08_28.shp')).records()]); points=unique_map(pts,'ATS');schools=[];excluded=Counter();unmapped=[];unmapped_catalog=[]
 for _,r in loc.iterrows():
  dbn=text(r['ATS System Code']);g=exact_grades(r['Grades']);dist=integer(r['Geographical District Code'])
  if r['Managed By Name'] not in ('DOE','Charter') or r['Status Description']!='Open' or not re.fullmatch(r'\d{2}[MXKQR]\d{3}',dbn) or g is None or g[0]>8 or g[1]<0 or not dist or not 1<=dist<=32:excluded['outside_open_K8_overlap_scope']+=1;continue
  p=points.get(dbn)
  if p is None or text(p['Location_C'])!=text(r['Location Code']) or text(p['Building_C'])!=text(r['Building Code']):
   excluded['point_key_or_building_mismatch']+=1;unmapped.append(dbn)
   unmapped_catalog.append(dict(id=dbn,name=text(r['Location Name']),sector='charter' if r['Managed By Name']=='Charter' else 'public',borough=BORO[dbn[2]],district=str(dist),zip=text(r['Zip']),address=text(r['Primary Address']),grade_min=g[0],grade_max=g[1],grade_label=('PK–' if 'PK' in str(r['Grades']).split(',') else ('K–' if g[0]==0 else str(g[0])+'–'))+str(g[1]),source='https://infohub.nyced.org/in-our-schools/operations/lcgms',note='School identity is in the LCGMS export; building/point reconciliation is incomplete, so no map pin or research score is assigned.'));continue
  lat,lon=number(p['Latitude']),number(p['Longitude']);z=text(r['Zip'])
  if lat is None or lon is None or not(40.45<=lat<=40.95 and -74.3<=lon<=-73.65) or not re.fullmatch(r'\d{5}',z):excluded['invalid_point_or_zip']+=1;unmapped.append(dbn);continue
  schools.append(dict(id=dbn,sector='charter' if r['Managed By Name']=='Charter' else 'public',grade_label=('PK–' if 'PK' in str(r['Grades']).split(',') else ('K–' if g[0]==0 else str(g[0])+'–'))+str(g[1]),name=text(r['Location Name']),borough=BORO[dbn[2]],district=str(dist),zip=z,address=text(r['Primary Address']),grade_min=g[0],grade_max=g[1],lat=lat,lon=lon,verified=True,period='LCGMS export 2026-12-05; points 2024-08-28',source='https://infohub.nyced.org/in-our-schools/operations/lcgms',beds=text(r['BEDS Number']),bbl=text(r['Borough Block Lot']),cd=integer(r['Community District']),building=text(r['Building Code']),metrics=[None]*6,programs={},trend=[],evidence={},admissions=[],program_evidence={}))
 seed=json.loads((RAW/'private_catalog_seed.json').read_text());private=list(seed['schools'])
 extra=RAW/'private_catalog_import.json'
 if extra.exists():
  more=json.loads(extra.read_text());private.extend(r for r in more['schools'] if r['id'] not in {x['id'] for x in private})
 for r in private:
  assert r['sector']=='private' and 0<=r['grade_min']<=8 and r['grade_max']>=r['grade_min'] and 40.45<=r['lat']<=40.95 and -74.3<=r['lon']<=-73.65
  schools.append(dict(r,verified=True,beds='',bbl='',cd=None,building='',metrics=[None]*6,programs={},trend=[],evidence={},admissions=[],program_evidence={}))
 assert len({s['id'] for s in schools})==len(schools);schools.sort(key=lambda s:s['id']);audit['identity']={'input_locations':len(loc),'points':len(pts),'catalog':len(schools),'exclusions':dict(excluded),'unmapped_dbns':unmapped,'unmapped_catalog_count':len(unmapped_catalog),'grade_field':'Grades (current export), not Grades Final','current_vs_final_grade_differences':int(sum(exact_grades(a)!=exact_grades(b) for a,b in zip(loc.Grades,loc['Grades Final']))),'borough_counts':dict(Counter(s['borough'] for s in schools)),'sector_counts':dict(Counter(s['sector'] for s in schools)),'private_coverage':'Targeted supplement only' if not extra.exists() else 'Historical NCES PSS/EDGE matched subset, not a current census','scope':'Any confirmed K–8 grade overlap; upper grades preserved; standalone early childhood listed separately'}
 c,cc=load_months('collisions');p,pc=load_months('persons');assert c.collision_id.notna().all() and not c.collision_id.duplicated().any();assert p.unique_id.notna().all() and not p.unique_id.duplicated().any() and p.person_type.eq('Pedestrian').all();assert p.collision_id.isin(c.collision_id).all();assert (p.crash_date.str[:10].values==p.collision_id.map(c.set_index('collision_id').crash_date).str[:10].values).all()
 c['year']=c.crash_date.str[:4].astype(int);c['latitude']=pd.to_numeric(c.latitude,errors='coerce');c['longitude']=pd.to_numeric(c.longitude,errors='coerce');valid=c.latitude.between(40.45,40.95)&c.longitude.between(-74.3,-73.65);age=pd.to_numeric(p.person_age,errors='coerce');age_ok=age.between(0,120)&age.mod(1).eq(0);hurt=p.person_injury.isin(['Injured','Killed']);p['child_hurt']=(age_ok&age.lt(18)&hurt).astype(int);p['child_5_14_hurt']=(age_ok&age.between(5,14)&hurt).astype(int);p['unknown_age_hurt']=(~age_ok&hurt).astype(int);p['child_killed']=(age_ok&age.lt(18)&p.person_injury.eq('Killed')).astype(int);cols=['child_hurt','child_5_14_hurt','unknown_age_hurt','child_killed'];a=p.groupby('collision_id')[cols].sum();c=c.join(a,on='collision_id');c[cols]=c[cols].fillna(0).astype(int)
 audit['traffic']={'crashes':len(c),'pedestrians':len(p),'crash_months':cc,'person_months':pc,'unique_join_match':int(p.collision_id.isin(c.collision_id).sum()),'invalid_crash_coordinates':int((~valid).sum()),'unknown_or_invalid_age':int((~age_ok).sum()),'injured_or_killed_child_records':int(p.child_hurt.sum()),'child_records_without_valid_crash_point':int(c.loc[~valid,'child_hurt'].sum()),'unmatched_person_rows':0,'monthly_source_counts_not_independently_requeried':True}
 c.to_csv(CLEAN/'crashes_with_pedestrian_aggregates.csv',index=False);p.drop(columns=cols).to_csv(CLEAN/'pedestrians.csv',index=False)
 cv=c[valid].reset_index(drop=True);xyz=unit_xyz(cv.latitude,cv.longitude);tree=cKDTree(xyz);sx=unit_xyz([s['lat'] for s in schools],[s['lon'] for s in schools]);rad=lambda d:2*math.sin(d/(2*6371008.8));neighbors=tree.query_ball_point(sx,rad(200));n100=tree.query_ball_point(sx,rad(100));n300=tree.query_ball_point(sx,rad(300));audit['spatial_check']={'radius_m':200,'earth_radius_m':6371008.8,'independent_brute_force_checks':0,'mismatches':0}
 for i,s in enumerate(schools):
  ix=neighbors[i];rows=cv.iloc[ix];e=s['evidence'];e['traffic']={'crashes_200m':len(ix),'child_injured_or_killed_200m':int(rows.child_hurt.sum()),'child_5_14_injured_or_killed_200m':int(rows.child_5_14_hurt.sum()),'child_fatalities_200m':int(rows.child_killed.sum()),'unknown_age_injured_or_killed_200m':int(rows.unknown_age_hurt.sum()),'crashes_100m':len(n100[i]),'crashes_300m':len(n300[i]),'child_hurt_100m':int(cv.iloc[n100[i]].child_hurt.sum()),'child_hurt_300m':int(cv.iloc[n300[i]].child_hurt.sum()),'period':'2023–2025','annual':[{'year':y,'crashes':int((rows.year==y).sum()),'child_injured_or_killed':int(rows.loc[rows.year==y,'child_hurt'].sum())} for y in range(2023,2026)]}
  if i%max(1,len(schools)//20)==0:
   # Independent vectorized haversine cross-check (not tree/chord distance).
   lat=np.radians(cv.latitude.to_numpy());lon=np.radians(cv.longitude.to_numpy());slat=math.radians(s['lat']);slon=math.radians(s['lon']);dist=2*6371008.8*np.arcsin(np.sqrt(np.clip(np.sin((lat-slat)/2)**2+np.cos(lat)*math.cos(slat)*np.sin((lon-slon)/2)**2,0,1)));actual=set(np.flatnonzero(dist<=200));assert actual==set(ix);audit['spatial_check']['independent_brute_force_checks']+=1
  assert len(n100[i])<=len(ix)<=len(n300[i]);assert sum(a['crashes'] for a in e['traffic']['annual'])==len(ix)
 # School incidents: exact BEDS, no duplicate identifier or suppression imputation.
 incident_maps={};inc_cols=['Homicide','Sexual Offense','Assault','Weapons Possession','Dignity Act Excluding Cyberbullying','Dignity Act Cyberbullying'];incident_audit={}
 for f in sorted(RAW.glob('school-safety*.xlsx')):
  year=re.search(r'(20\d\d-20\d\d)',f.name).group(1);d=pd.read_excel(f,sheet_name=1,header=1,dtype=str);d.columns=d.columns.str.strip();d=d.rename(columns={'Dignity Act Cyber Bullying':'Dignity Act Cyberbullying'});d['BEDS Code']=d['BEDS Code'].str.strip();incident_maps[year]=unique_map(d,'BEDS Code');incident_audit[year]={'rows':len(d),'duplicate_beds_rows':int(d['BEDS Code'].duplicated(False).sum())}
 for s in schools:
  history=[]
  for y,lookup in incident_maps.items():
   r=lookup.get(s['beds']) if s['beds'] else None;en=integer(r['Enrollment (BEDS)']) if r is not None else None;vals=[integer(r[k]) for k in inc_cols] if r is not None else []
   if r is not None and en and all(v is not None for v in vals):history.append({'year':y,'enrollment':en,'categories':dict(zip(inc_cols,vals)),'reported_category_sum':sum(vals),'rate_per_100':round(100*sum(vals)/en,4)})
  s['evidence']['incidents']={'annual':history,'definition':'Sum of six reported categories per 100 enrolled; not necessarily distinct events.'}
 audit['incident_sources']=incident_audit
 # Cafeteria: match public cafeteria by exact valid BBL; latest dated inspection per permit within 2025–2026, unique violation codes.
 caf=pd.read_csv(RAW/'school_cafeteria_inspections.csv',dtype=str);caf['date']=pd.to_datetime(caf.InspectionDate,format='%m/%d/%Y',errors='coerce');cf=caf[caf['Site Type'].eq('FSE (Public School Cafeteria)')&caf.BBL.str.fullmatch(r'[1-5]\d{9}',na=False)&caf.date.between('2025-01-01','2026-12-05')&caf['Record ID'].notna()].copy();latest=cf.groupby('Record ID').date.transform('max');cf=cf[cf.date.eq(latest)];lots={k:g for k,g in cf.groupby('BBL')};lot_counts=Counter(s['bbl'] for s in schools if s['bbl'])
 allcf=caf[caf.date.between('2025-01-01','2026-12-05')&caf['Record ID'].notna()].copy();allcf=allcf[allcf.date.eq(allcf.groupby('Record ID').date.transform('max'))]
 nonpublic=allcf[allcf['Site Type'].str.contains('Private School Cafeteria',na=False)].copy();nonpublic['normalized_name']=nonpublic.SchoolName.map(normalize_search);nonpublic['normalized_address']=(nonpublic.Number.fillna('')+' '+nonpublic.Street.fillna('')).map(normalize_search);name_groups={k:g for k,g in nonpublic.groupby('normalized_name')}
 for s in schools:
  g=lots.get(s['bbl']);e=s['evidence'];e['cafeteria']=None
  if g is not None and s['sector']=='public':
   # Conflicting permit BBL excluded; unknown blank codes with nonblank descriptions excluded.
   if any(cf.loc[cf['Record ID'].eq(k),'BBL'].nunique()!=1 for k in g['Record ID'].unique()):continue
   if (g.Code.isna()&g.ViolationDescription.notna()).any():continue
   visits=g[['Record ID','date']].drop_duplicates();viol=g[g.Code.notna()][['Record ID','date','Code']].drop_duplicates();e['cafeteria']={'facilities':int(visits['Record ID'].nunique()),'latest_inspection_dates':sorted(visits.date.dt.strftime('%Y-%m-%d').unique().tolist()),'distinct_coded_violations':len(viol),'codes_per_latest_visit':round(len(viol)/len(visits),4),'shared_lot_catalog_schools':lot_counts[s['bbl']],'scope':'Public cafeteria permit(s) on matching tax lot; not school-specific.'}
  elif s['sector'] in ('charter','private'):
   # Exact normalized name/address/ZIP, plus 100 m geographic consistency. Explicit typo alias independently reviewed for Valence.
   key=normalize_search(s['name']);keys=[key]+(['valance college preparatory charter school'] if s['id']=='84Q387' else [])
   groups=[name_groups[k] for k in keys if k in name_groups]
   if not groups:continue
   g=pd.concat(groups);g=g[g.ZipCode.eq(s['zip'])&g.normalized_address.eq(normalize_search(s['address']))]
   if g.empty or g['Record ID'].nunique()!=1 or (g.Code.isna()&g.ViolationDescription.notna()).any():continue
   # Do not join on similar name alone or assume a private facility based on tax lot.
   g=g[g.apply(lambda r:number(r['LATITUDE']) is not None and number(r['LONGITUDE']) is not None and distance_m(s['lat'],s['lon'],number(r['LATITUDE']),number(r['LONGITUDE']))<=100,axis=1)]
   if g.empty:continue
   visits=g[['Record ID','date']].drop_duplicates();viol=g[g.Code.notna()][['Record ID','date','Code']].drop_duplicates()
   e['cafeteria']={'facilities':int(visits['Record ID'].nunique()),'latest_inspection_dates':sorted(visits.date.dt.strftime('%Y-%m-%d').unique().tolist()),'distinct_coded_violations':len(viol),'codes_per_latest_visit':round(len(viol)/len(visits),4),'shared_lot_catalog_schools':None,'scope':'Named permit with exact physical address and ZIP, point within 100 m. Valence uses reviewed publisher spelling alias Valance. No guarantee of current food service.'}
 # For supplementary private sites, derive community district only by exact official polygon containment.
 from shapely.geometry import shape,Point
 nta_geo=json.loads((RAW/'neighborhood_boundaries.geojson').read_text());nta_shapes=[(f['properties'],shape(f['geometry'])) for f in nta_geo['features']]
 for s in schools:
  if s['sector']!='private':continue
  matches=[props for props,geom in nta_shapes if geom.covers(Point(s['lon'],s['lat']))]
  if len(matches)==1:
   props=matches[0];code=props.get('cdta2020','');boro=props.get('borocode','')
   if re.fullmatch(r'[A-Z]{2}\d{2}',code) and str(boro) in ('1','2','3','4','5'):s['cd']=int(boro)*100+int(code[-2:])
 # Air: annual PM2.5 community district, exact code, 2024; no fabricated individual exposure.
 air=pd.read_csv(RAW/'nyc_air_quality.csv',dtype=str);air=air[(air.Name=='Fine particles (PM 2.5)')&(air.Measure=='Annual mean')&(air['Geo Type Name']=='CD')&(air['Time Period']=='2024')];amap=unique_map(air,'Geo Join ID')
 # Survey guardian question q27, minimum 10 responses and 20% response rate (explicit research QC, not publisher threshold).
 def survey(file,sheet,indices):
  headers=pd.read_excel(RAW/file,sheet_name=sheet,header=None,nrows=3,usecols=[0,2,3,*indices]);expected_codes={'Family Pos & Neg %':['p_q27_P'],'Student Pos & Neg %':[f's_q{i}_P' for i in range(39,44)],'Teacher Pos & Neg %':[f't_q{i}_P' for i in range(129,133)]};assert headers.iloc[2,3:].tolist()==expected_codes[sheet],(sheet,headers.iloc[2,3:].tolist())
  d=pd.read_excel(RAW/file,sheet_name=sheet,header=None,skiprows=3,usecols=[0,2,3,*indices]);d.columns=['dbn','responses','response_rate',*[str(i) for i in indices]];return unique_map(d,'dbn')
 gm=survey('school_survey_guardian_2026.xlsx','Family Pos & Neg %',[57]);sm=survey('school_survey_student_2026.xlsx','Student Pos & Neg %',[81,83,85,87,89]);tm=survey('school_survey_teacher_2026.xlsx','Teacher Pos & Neg %',[257,259,261,263]);
 def survey_ev(row,keys):
  if row is None:return None
  n=integer(row['responses']);rate=number(row['response_rate']);v=[number(row[str(k)]) for k in keys]
  if n is None or rate is None or n<10 or not .2<=rate<=1 or any(x is None or not 0<=x<=1 for x in v):return None
  return {'responses':n,'response_rate_pct':round(rate*100,2),'positive_pct':round(100*sum(v)/len(v),2),'questions':len(keys)}
 for s in schools:
  r=amap.get(str(s['cd']));v=number(r['Data Value']) if r is not None else None;s['evidence']['air']={'pm25_ug_m3':v,'community_district':s['cd'],'year':2024,'match_method':'2020 NTA polygon containment of approximate private school point' if s['sector']=='private' else 'LCGMS community district'} if v is not None and v>=0 else None
  s['evidence']['survey']={'year':2026,'guardian_q27':survey_ev(gm.get(s['id']),[57]),'student_q39_43':survey_ev(sm.get(s['id']),[81,83,85,87,89]),'teacher_q129_132':survey_ev(tm.get(s['id']),[257,259,261,263])}
 # Enrollment, quality, admissions and program mentions from exact DBN rows; mentions are not confirmed current offerings.
 en=pd.read_excel(RAW/'demographic_enrollment_2021_2026.xlsx',sheet_name='School',usecols=['DBN','Year','Total Enrollment'],dtype=str);quality=pd.read_excel(RAW/'school_quality_reports_2024_2025.xlsx',sheet_name='Summary',header=3,usecols=['DBN','Safety - School Percent Positive'],dtype=str);qm=unique_map(quality,'DBN');em={k:g for k,g in en.groupby('DBN')}
 dirs=[]
 for kind in ['elementary','middle']:
  f=RAW/f'{kind}_school_directory_2026.xlsx';d=pd.read_excel(f,sheet_name='Data',dtype=str);dirs.append((kind,unique_map(d,'schooldbn')))
 sca=pd.read_csv(RAW/'sca_inspections.csv',dtype=str);sca_map={k:g for k,g in sca.groupby('School Code')}
 for s in schools:
  e=s['evidence'];g=em.get(s['id']);e['enrollment']=[{'year':text(r['Year']),'students':integer(r['Total Enrollment'])} for _,r in g.iterrows() if integer(r['Total Enrollment']) is not None] if g is not None else [];q=qm.get(s['id']);e['quality_safety_2024_25']=text(q['Safety - School Percent Positive']) if q is not None else None
  e['sca_requests']=None
  for kind,d in dirs:
   r=d.get(s['id']);
   if r is None:continue
   for j in range(1,16):
    n=text(r.get(f'name_prog{j}'));method=text(r.get(f'admissionsmethod_prog{j}'));priority=text(r.get(f'priority1_prog{j}'))
    if n:s['admissions'].append({'directory':kind,'program':n,'method':method,'first_priority':priority,'period':'Fall 2026 directory; not current eligibility'})
   for field in ['overview','other_features','activities_description','electiveclasses','acceleratedclasses']:
    t=text(r.get(field));
    for name,pattern in PROGRAMS.items():
     match=re.search(pattern,t,re.I)
     if match and name not in s['program_evidence']:
      s['program_evidence'][name]={'directory':kind,'field':field,'excerpt':t[max(0,match.start()-65):min(len(t),match.end()+65)],'period':'Fall 2026','status':'directory mention; confirm availability'}
 # Clean intermediate tables retain source identifiers, periods and measurement units.
 incident_rows=[];facility_rows=[];survey_rows=[];admission_rows=[];mention_rows=[];enrollment_rows=[]
 for s in schools:
  sid=s['id'];e=s['evidence']
  for r in e['incidents']['annual']:incident_rows.append({'dbn':sid,'year':r['year'],'enrollment':r['enrollment'],'reported_category_sum':r['reported_category_sum'],'rate_per_100':r['rate_per_100'],**r['categories']})
  if e['cafeteria']:facility_rows.append({'dbn':sid,'tax_lot':s['bbl'],**{k:(' | '.join(v) if isinstance(v,list) else v) for k,v in e['cafeteria'].items()}})
  for k in ('guardian_q27','student_q39_43','teacher_q129_132'):
   if e['survey'][k]:survey_rows.append({'dbn':sid,'year':2026,'instrument':k,**e['survey'][k]})
  for r in s['admissions']:admission_rows.append({'dbn':sid,**r})
  for k,r in s['program_evidence'].items():mention_rows.append({'dbn':sid,'program_mention':k,**r})
  for r in e['enrollment']:enrollment_rows.append({'dbn':sid,**r})
 for name,records in [('school_year_incidents',incident_rows),('cafeteria_lot_matches',facility_rows),('school_survey_measures',survey_rows),('directory_admissions',admission_rows),('directory_stem_mentions',mention_rows),('school_enrollment',enrollment_rows)]:pd.DataFrame(records).to_csv(CLEAN/(name+'.csv'),index=False)
 air[['Geo Join ID','Geo Place Name','Time Period','Data Value','Measure Info']].to_csv(CLEAN/'community_district_pm25_2024.csv',index=False)
 # EDA for all input families, not just the derived composite.
 audit['source_profiles']={'cafeteria_rows':len(caf),'cafeteria_public_rows':int(caf['Site Type'].eq('FSE (Public School Cafeteria)').sum()),'latest_permit_rows':len(cf),'latest_permits':int(cf['Record ID'].nunique()),'pm25_district_rows':len(air),'guardian_unique_dbns':len(gm),'student_unique_dbns':len(sm),'teacher_unique_dbns':len(tm),'enrollment_rows':len(en),'quality_unique_dbns':len(qm),'directory_unique_dbns':{kind:len(d) for kind,d in dirs},'geography_features':{f.name:len(json.loads(f.read_text())['features']) for f in RAW.glob('*.geojson')}}
 audit['traffic']['coordinate_missing_by_year']={str(y):int(((~valid)&c.year.eq(y)).sum()) for y in range(2023,2026)}
 audit['traffic']['invalid_age_by_year']={str(y):int(((~age_ok)&p.crash_date.str.startswith(str(y))).sum()) for y in range(2023,2026)}
 # Six exploratory transforms. No public score, rank, or inference of safety.
 raw=[]
 for s in schools:
  e=s['evidence'];t=e['traffic'];inc=next((x for x in e['incidents']['annual'] if x['year']=='2024-2025'),None);ca=e['cafeteria'];air=e['air'];g=e['survey']['guardian_q27'];raw.append([t['child_injured_or_killed_200m'],inc['rate_per_100'] if inc else None,ca['codes_per_latest_visit'] if ca else None,t['crashes_200m'],air['pm25_ug_m3'] if air else None,g['positive_pct'] if g else None])
 vals=[percentile([r[i] for r in raw]) if i!=5 else [r[i] for r in raw] for i in range(6)];equal=[];sensitivity=[];summary=[]
 for j,s in enumerate(schools):
  v=[a[j] for a in vals];s['research']={'values':v,'composite':score(v),'coverage':sum(x is not None for x in v),'status':'exploratory, not an approved safety score'};s['map_indices']=dict(zip(['child','incidents','cafeteria','traffic','air','survey'],v));s['trend']=s['evidence']['traffic']['annual'];s['evidence']['periods']='Mixed reporting periods; see individual sources.';s['programs']={};
  if score(v) is not None:sensitivity.append(abs(score(v)-score(v,[1]*6)))
  summary.append({'id':s['id'],'name':s['name'],'sector':s['sector'],'borough':s['borough'],'district':s['district'],'grade_range':f"{s['grade_min']}-{s['grade_max']}",**dict(zip(METRIC_KEYS,raw[j])),**{k+'_index':v[i] for i,k in enumerate(METRIC_KEYS)},'research_composite':score(v),'coverage':s['research']['coverage']})
 audit['metrics']={k:{'available':sum(v is not None for v in vals[i]),'missing':sum(v is None for v in vals[i]),'min':min((v for v in vals[i] if v is not None),default=None),'max':max((v for v in vals[i] if v is not None),default=None)} for i,k in enumerate(METRIC_KEYS)};audit['composite']={'complete_cases':len(sensitivity),'missing_cases':len(schools)-len(sensitivity),'equal_weight_sensitivity_mean_absolute_points':round(float(np.mean(sensitivity)),3) if sensitivity else None,'equal_weight_sensitivity_max_absolute_points':round(max(sensitivity),3) if sensitivity else None};audit['directory_mentions']=sum(bool(s['program_evidence']) for s in schools);audit['sca']={'rows':len(sca),'unique_rows':len(sca.drop_duplicates()),'school_level_link':'not established: source codes are not DBNs; no inferred match used'};audit['validation']={'all_72_months':True,'unique_crash_and_person_ids':True,'person_crash_join_and_date_match':True,'all_spatial_checks_match':True,'all_metric_values_bounded':all(x is None or 0<=x<=100 for a in vals for x in a),'public_ranking_gate':'closed; exposure, measurement validity, missingness and equity review outstanding'}
 # EDA and sensitivity: no significance tests on overlapping, non-independent school buffers.
 df=pd.DataFrame(summary);eda={'rows':len(df),'distributions':{},'coverage_by_borough':{},'coverage_by_grade_range':{},'coverage_by_sector':{},'spearman_pairwise_correlations':{},'sensitivity':{}}
 for k in METRIC_KEYS:
  x=df[k].dropna();eda['distributions'][k]={'n':len(x),'missing':len(df)-len(x),'mean':round(float(x.mean()),4) if len(x) else None,'quantiles':{str(q):round(float(x.quantile(q)),4) for q in (0,.25,.5,.75,1)} if len(x) else {}}
 for col,key in [('borough','coverage_by_borough'),('sector','coverage_by_sector'),('grade_range','coverage_by_grade_range')]:
  for label,g in df.groupby(col):eda[key][label]={'schools':len(g),'complete':int(g.coverage.eq(6).sum()),'missing_by_metric':{k:int(g[k].isna().sum()) for k in METRIC_KEYS}}
 cor=df[METRIC_KEYS].corr(method='spearman');eda['spearman_pairwise_correlations']={k:{j:round(float(cor.loc[k,j]),4) if pd.notna(cor.loc[k,j]) else None for j in METRIC_KEYS} for k in METRIC_KEYS}
 for variant in ['radius_100m','radius_300m','all_unknown_age_injured_as_children']:
  tv=[s['evidence']['traffic'] for s in schools];child=[t['child_hurt_100m' if variant=='radius_100m' else 'child_hurt_300m'] if variant.startswith('radius') else t['child_injured_or_killed_200m']+t['unknown_age_injured_or_killed_200m'] for t in tv];traffic=[t['crashes_100m' if variant=='radius_100m' else 'crashes_300m' if variant=='radius_300m' else 'crashes_200m'] for t in tv];ci=percentile(child);ti=percentile(traffic);diff=[]
  for j,s in enumerate(schools):
   v=list(s['research']['values']);v[0]=ci[j];v[3]=ti[j];a=score(v);b=s['research']['composite'];
   if a is not None and b is not None:diff.append(abs(a-b))
  eda['sensitivity'][variant]={'complete_cases':len(diff),'mean_absolute_composite_points':round(float(np.mean(diff)),3) if diff else None,'max_absolute_composite_points':round(max(diff),3) if diff else None}
 jsonout(OUT/'eda_report.json',eda)
 audit['sensitivity']=eda['sensitivity']
 # Ensure every source geometry and school point is usable. CRS is EPSG:3857; compare attributes with inverse projection.
 sr=shapefile.Reader(str(RAW/'SchoolPoints_APS_2024_08_28.shp'));max_delta=0
 for shape_record in sr.iterShapeRecords():
  attr=shape_record.record.as_dict();x,y=shape_record.shape.points[0];lon=math.degrees(x/6378137);lat=math.degrees(math.atan(math.sinh(y/6378137)));delta=distance_m(lat,lon,float(attr['Latitude']),float(attr['Longitude']));max_delta=max(max_delta,delta)
 audit['point_geometry']={'records':len(sr),'max_attribute_vs_geometry_distance_m':round(max_delta,3),'note':'2024 GIS point attribute and projection consistency; not present-day entrance verification'}
 # Remove private join keys from public school catalog.
 for s in schools:
  for k in ('beds','bbl','cd','building'):s.pop(k)
 jsonout(OUT/'school_evidence.json',schools);pd.DataFrame(summary).to_csv(OUT/'school_indicators.csv',index=False);jsonout(OUT/'validation_report.json',audit);jsonout(CLEAN/'school_identities.json',[{k:v for k,v in s.items() if k not in ('research','evidence','admissions','program_evidence','trend')} for s in schools]);print(json.dumps(audit,indent=2))
 # Public geographic layers are official polygons simplified with topology preservation for rendering.
 from shapely.geometry import shape,mapping
 WEB.mkdir(parents=True,exist_ok=True)
 for f in sorted(RAW.glob('*.geojson')):
  d=json.loads(f.read_text());out=[]
  for feat in d['features']:
   g=shape(feat['geometry']).simplify(.00008,preserve_topology=True);out.append({'type':'Feature','geometry':mapping(g),'properties':({'zip':feat['properties'].get('zcta5')} if f.name=='zip_code_boundaries.geojson' else {})})
  (WEB/f.name).write_text(json.dumps({'type':'FeatureCollection','features':out},separators=(',',':')))
 # Fixed local-degree grid, approximately 250 m x 250 m at NYC latitude. Counts, not exposure-adjusted risk.
 from collections import defaultdict
 grid=defaultdict(int);dy=.00225;dx=.003
 for lat,lon in zip(cv.latitude,cv.longitude):grid[(math.floor((lon+75)/dx),math.floor((lat-40)/dy))]+=1
 features=[]
 for (ix,iy),n in sorted(grid.items()):
  x=-75+ix*dx;y=40+iy*dy;features.append({'type':'Feature','geometry':{'type':'Polygon','coordinates':[[[x,y],[x+dx,y],[x+dx,y+dy],[x,y+dy],[x,y]]]},'properties':{'crashes':n,'band':0 if n<5 else 1 if n<15 else 2 if n<30 else 3 if n<60 else 4}})
 assert sum(f['properties']['crashes'] for f in features)==len(cv)
 (WEB/'traffic_grid.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features,'period':'2023–2025','definition':'Approximate 250 m cells; observed geocoded crash counts, not exposure-adjusted hazard or safety risk. Blank cells not scored.'},separators=(',',':')))
 # Derive borough outlines from the official NTA layer instead of schematic fallback.
 from shapely.ops import unary_union
 ntas=json.loads((RAW/'neighborhood_boundaries.geojson').read_text());groups={}
 for feat in ntas['features']:groups.setdefault(feat['properties']['boroname'],[]).append(shape(feat['geometry']))
 outlines=[]
 for name,geoms in sorted(groups.items()):
  g=unary_union([x if x.is_valid else x.buffer(0) for x in geoms]).simplify(.00012,preserve_topology=True);polys=[g] if g.geom_type=='Polygon' else list(g.geoms);rings=[]
  for poly in polys:
   if poly.geom_type=='Polygon':rings.extend([list(poly.exterior.coords),*[list(x.coords) for x in poly.interiors]])
  outlines.append({'name':name,'rings':rings})
 jsonout(WEB/'borough_outlines.json',{'boroughs':outlines,'source':'NYC 2020 NTA boundary snapshot, union by boroname'})
 jsonout(OUT/'related_catalog.json',seed['related'])
 jsonout(OUT/'unmapped_catalog.json',unmapped_catalog)
 jsonout(OUT/'release_manifest.json',{'schema_version':1,'files':{name:sha(OUT/name) for name in ('school_evidence.json','school_indicators.csv','validation_report.json','eda_report.json','related_catalog.json','unmapped_catalog.json')},'clean_outputs':{f.name:sha(f) for f in sorted(CLEAN.iterdir()) if f.is_file() and f.name!='README.md'},'raw_sources':{f.name:sha(f) for f in sorted(RAW.iterdir()) if f.is_file() and f.name!='README.md'},'layers':{f.name:sha(f) for f in sorted(WEB.iterdir()) if f.is_file()},'public_rankings_approved':False})

# endregion


# region 05 | Command line entry point

if __name__ == "__main__":
    # Retain the existing bare research module rebuild command.
    if len(sys.argv) == 1:
        build()
    else:
        def main():
            """Dispatch a command without changing the original argument contract."""
            commands = {
                'rebuild': build,
                'import-private-catalog': private_catalog_main,
                'spatial-evidence': spatial_main,
            }
            if len(sys.argv) < 2 or sys.argv[1] not in commands:
                print("Available commands: " + ", ".join(commands))
                return 0 if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help") else 2
            command = sys.argv.pop(1)
            return commands[command]()

        raise SystemExit(main())

# endregion

