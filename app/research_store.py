"""Immutable, aggregate school snapshot. Raw person records never served by API."""
from functools import lru_cache
from pathlib import Path
import hashlib,json,os
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/analytics-data'
@lru_cache(maxsize=1)
def load():
    receipt=json.loads((DATA/'release_manifest.json').read_text())
    for name in ('school_evidence.json','validation_report.json','eda_report.json','related_catalog.json','unmapped_catalog.json'):
        f=DATA/name
        with f.open('rb') as stream: actual=hashlib.file_digest(stream,'sha256').hexdigest()
        if actual!=receipt['files'][name]:raise RuntimeError('Research snapshot checksum mismatch: '+name)
    rows=json.loads((DATA/'school_evidence.json').read_text())
    audit=json.loads((DATA/'validation_report.json').read_text())
    if audit['public_rankings_approved'] is not False or len(rows)!=audit['identity']['catalog'] or len({r['id'] for r in rows})!=len(rows):raise RuntimeError('Invalid research snapshot')
    if any(r['metrics']!=[None]*6 for r in rows):raise RuntimeError('Public score publication prohibited')
    return rows,audit,json.loads((DATA/'eda_report.json').read_text())

def records(mode):
    rows,_,_=load()
    # Never mutate cached data or publish the composite in evidence-only mode.
    return [dict(r) if mode=='research' else {k:v for k,v in r.items() if k!='research'} for r in rows]

def brief(r):
    keys=('id','name','borough','district','zip','address','grade_min','grade_max','lat','lon','verified','period','source','metrics','programs','score','band','coverage','rank','distance_km','sector','grade_label','served_grades','map_indices','research_rank','display_index','display_measure')
    out={k:r[k] for k in keys if k in r}
    if 'evidence' in r:
        out['observed_coverage']=sum(v is not None for v in map_point(r)['map_values'].values())
        out['program_mentions']=list(r.get('program_evidence',{}))
    if 'research' in r:out['research']=r['research']
    return out


def map_point(r):
    """Minimal, school-aggregated points. No individual collision coordinates."""
    e=r['evidence'];t=e['traffic'];c=e['cafeteria'];a=e['air'];g=e['survey']['guardian_q27']
    return {**{k:r[k] for k in ('id','name','lat','lon')},'map_values':{
        'incidents':next((i['rate_per_100'] for i in e['incidents']['annual'] if i['year']=='2024-2025'),None),'traffic':t['crashes_200m'],'child':t['child_injured_or_killed_200m'],
        'cafeteria':c['codes_per_latest_visit'] if c else None,
        'air':round(a['pm25_ug_m3'],1) if a else None,
        'survey':g['positive_pct'] if g else None},'map_indices':r['map_indices'],'sector':r['sector'],**({'research_index':r['research']['composite']} if 'research' in r else {})}

@lru_cache(maxsize=1)
def related():
    load()
    return json.loads((DATA/"related_catalog.json").read_text())

@lru_cache(maxsize=1)
def unmapped():
    load()
    return json.loads((DATA/"unmapped_catalog.json").read_text())
