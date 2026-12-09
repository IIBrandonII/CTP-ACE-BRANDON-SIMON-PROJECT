from contextlib import asynccontextmanager
from functools import lru_cache
from fastapi import FastAPI,Query,HTTPException,Request
from fastapi.responses import FileResponse,JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.staticfiles import StaticFiles
from . import store, inventory, research_store, geocode
from .scoring import score,band,METRICS,WEIGHTS,distance_m
from .search import normalize_search
from math import isfinite
import re
import json
from collections import Counter
from pydantic import BaseModel, Field, StrictBool

# Cache only normalized public catalog text, never user-entered queries.
# The complete frozen catalog fits inside the bounded cache.
normalize_catalog_search = lru_cache(maxsize=2048)(normalize_search)

@asynccontextmanager
async def lifespan(app):
    store.init();yield
app=FastAPI(title='Scholytics',version='11.0.0',docs_url=None,redoc_url=None,lifespan=lifespan)
@app.middleware('http')
async def headers(request:Request,call_next):
    response=await call_next(request)
    response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()';response.headers['X-Content-Type-Options']='nosniff';response.headers['Referrer-Policy']='strict-origin-when-cross-origin';response.headers['X-Frame-Options']='DENY';response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https://tile.openstreetmap.org; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    path=request.url.path
    if path.startswith('/api/'):response.headers['Cache-Control']='no-store'
    elif path.startswith(('/assets/','/theme/')):
        response.headers['Cache-Control']='public, max-age=86400' if path.endswith(('.webp','.jpg','.svg','.png','.ico')) else 'no-cache'
    else:response.headers['Cache-Control']='no-cache'
    if request.url.scheme=='https':response.headers['Strict-Transport-Security']='max-age=31536000'
    response.headers['X-Permitted-Cross-Domain-Policies']='none'
    return response
@app.get('/api/health')
def health():return {'status':'ok','mode':store.mode(),'schools':len(store.read())}
@app.get('/api/sources')
def sources():
    
    rows=inventory.inventory()
    if store.mode() in ('research','evidence'):
        _,audit,_=research_store.load()
        rows=[dict(r,snapshot_included=True,snapshot_status='Build-time integrity checked; raw files may not be installed in serving image',review_note=r.get('review_note','')+' Snapshot receipt and analysis were checked at build time; consult the reporting period.') for r in rows]
    return {'mode':store.mode(),'weights':list(zip(METRICS,WEIGHTS)),'sources':rows}
@app.get('/api/readiness')
def readiness():
    # Liveness is not product readiness. Live rankings are intentionally disabled.
    rows=store.read()
    sources=inventory.inventory()
    acquired=sum(s['status']==inventory.DOWNLOADED for s in sources)
    return {'mode':store.mode(),'service_ready':True,'catalog_records':len(rows),
            'source_files_present':acquired,'source_families':len(sources),
            'public_rankings_ready':False,'statistical_validation':'not approved',
            'release_scope':{'demo':'private demonstration','live':'reviewed identities only','research':'local exploratory evidence; no public scores','evidence':'aggregate evidence only; no scores or rankings'}[store.mode()]}
def decorate(r):
    if store.mode()=='live':r=store.public_identity(r)
    v=score(r['metrics']);return dict(r,score=v,band=band(v),coverage=sum(x is not None for x in r['metrics']))
class AddressRequest(BaseModel):
    address: str = Field(min_length=3,max_length=150)
    consent: StrictBool = False

@app.exception_handler(RequestValidationError)
async def private_validation_error(request:Request,exc:RequestValidationError):
    if request.url.path == '/api/geocode':
        return JSONResponse(status_code=422,content={'detail':'Enter a valid NYC street address and explicitly consent to the lookup.'})
    if request.url.path in ('/api/schools', '/api/compare'):
        # Keep useful field-level diagnostics without reflecting search text or coordinates.
        errors = [{key: error[key] for key in ('type', 'loc', 'msg')} for error in exc.errors()]
        return JSONResponse(status_code=422, content={'detail': errors})
    return await request_validation_exception_handler(request,exc)

@app.post('/api/geocode')
def geocode_address(payload:AddressRequest):
    if store.mode() not in ('research','evidence'):raise HTTPException(404,'Address lookup is available in real-data mode only')
    if not payload.consent:raise HTTPException(422,'Consent to send the entered address to NYC GeoSearch is required')
    address=payload.address.strip()
    if len(address)<3 or any(ord(c)<32 for c in address):raise HTTPException(422,'Enter a valid NYC street address')
    try:matches=geocode.lookup(address)
    except Exception:raise HTTPException(503,'NYC GeoSearch unavailable; try a ZIP or school address instead') from None
    return {'candidates':matches,'source':'NYC Planning GeoSearch','radius_km':1,'note':'Straight-line distance, not walking routes or eligibility'}

@app.get('/api/schools')
def schools(q:str=Query('',max_length=150),grade:int|None=Query(None,ge=0,le=8),district:str|None=Query(None,max_length=10),borough:str|None=Query(None,max_length=30),minimum:float|None=Query(None,ge=0,le=100),stem:str|None=Query(None,max_length=80),lat:float|None=Query(None,ge=-90,le=90),lon:float|None=Query(None,ge=-180,le=180),radius:float|None=Query(None,gt=0,le=100),limit:int=Query(2000,ge=1,le=3000),offset:int=Query(0,ge=0,le=100000),grade_range:str|None=Query(None,pattern=r'^[0-8]-(?:[0-9]|1[0-2])$'),map_points:bool=False,sector:str|None=Query(None,pattern=r'^(public|charter|private)$'),sort:str|None=Query(None,pattern=r'^(name|research|traffic|child|incidents|cafeteria|air|survey)$'),bbox:str|None=Query(None,max_length=100)):
    bounds=None
    if bbox is not None:
        try:
            west,south,east,north=map(float,bbox.split(','))
            if not all(isfinite(v) for v in (west,south,east,north)) or not (-180<=west<east<=180 and -90<=south<north<=90):raise ValueError()
            bounds=(west,south,east,north)
        except (ValueError,TypeError):raise HTTPException(422,'Provide west,south,east,north as valid ordered coordinates') from None
    if any(v is not None and not isfinite(v) for v in (minimum,lat,lon,radius)):raise HTTPException(422,'Numeric filters must be finite')
    if any(v is not None for v in (lat,lon,radius)) and any(v is None for v in (lat,lon,radius)):raise HTTPException(422,'Provide lat, lon and radius together')
    if grade_range and int(grade_range.split('-')[0])>int(grade_range.split('-')[1]):raise HTTPException(422,'Invalid grade range')
    real=store.mode() in ('research','evidence')
    if sort=='research' and store.mode()!='research':raise HTTPException(422,'Composite sorting is available in local research mode only')
    sort=sort or ('research' if store.mode()=='research' else 'name')
    query=q.strip().casefold()
    normalized_query=normalize_search(query)
    zip_query=bool(re.fullmatch(r"\d{5}",query))
    normalize_hay=normalize_catalog_search if real else normalize_search
    # Blank input browses the catalog; punctuation-only input is not a school query.
    punctuation_only=bool(query) and not any(c.isalnum() for c in query)
    out=[]
    for r in store.read():
        if punctuation_only:break
        hay=' '.join(str(r.get(k) or '') for k in ('id','name','borough','zip','address','district')).casefold()
        if zip_query:
            if str(r.get('zip'))!=query:continue
        elif query and query not in hay and (not normalized_query or normalized_query not in normalize_hay(hay)):continue
        if sector and r.get('sector','public')!=sector:continue
        if grade is not None and (grade not in r['served_grades'] if 'served_grades' in r else not r['grade_min']<=grade<=r['grade_max']):continue
        if grade_range and grade_range!=f"{r['grade_min']}-{r['grade_max']}":continue
        if district and r['district']!=district:continue
        if borough and r['borough']!=borough:continue
        if bounds is not None and (r.get('lat') is None or r.get('lon') is None or not (bounds[0]<=r['lon']<=bounds[2] and bounds[1]<=r['lat']<=bounds[3])):continue
        if lat is not None:
            distance=distance_m(lat,lon,r['lat'],r['lon'])/1000
            if distance>radius:continue
        s=decorate(r)
        if minimum is not None and (s['score'] is None or s['score']<minimum):continue
        if stem and not (stem in s.get('program_evidence',{}) if real else s['programs'].get(stem)=='available'):continue
        if lat is not None:s['distance_km']=round(distance,3)
        out.append(s)
    if real:
        for r in out:
            r['display_measure']=sort
            r['display_index']=r.get('research',{}).get('composite') if sort=='research' else r.get('map_indices',{}).get(sort)
        out.sort(key=lambda r:(r['display_index'] is None,-(r['display_index'] or 0),r['name'].casefold(),r['id']))
        if sort=='research':
            prior=None;rank=0
            for i,r in enumerate(out):
                v=r['display_index']
                if v is None:r['research_rank']=None;continue
                if v!=prior:rank=i+1;prior=v
                r['research_rank']=rank
    else:out.sort(key=lambda r:(r['score'] is None,-(r['score'] or 0),r['name'],r['id']))
    prev=None;rank=0
    for i,r in enumerate(out):
        if r['score'] is None:r['rank']=None;continue
        if r['score']!=prev:rank=i+1;prev=r['score']
        r['rank']=rank
    result={'mode':store.mode(),'total':len(out),'schools':[research_store.brief(r) for r in out[offset:offset+limit]] if store.mode() in ('research','evidence') else out[offset:offset+limit]}
    if real:
        result['sort']=sort
        result['sector_counts']={k:sum(r.get('sector')==k for r in out) for k in ('public','charter','private')}
        result['related']=[r for r in research_store.related() if not punctuation_only and query and (query==r['zip'] or query in (r['name']+' '+r['address']).casefold()) and not sector and grade is None and not district and not borough and not grade_range and not stem and minimum is None and lat is None and bounds is None]
        result['unmapped']=[r for r in research_store.unmapped() if not punctuation_only and (not query or (r['zip']==query if zip_query else query in ' '.join(str(r.get(k,'')) for k in ('id','name','address','borough','zip','district')).casefold())) and (not sector or r['sector']==sector) and (not district or r['district']==district) and (not borough or r['borough']==borough) and (grade is None or r['grade_min']<=grade<=r['grade_max']) and (not grade_range or grade_range==f"{r['grade_min']}-{r['grade_max']}") and not stem and minimum is None and lat is None and bounds is None]
        result['catalog_note']='Public/charter source snapshot plus targeted private supplement; private citywide coverage incomplete.'
    if map_points and real:
        result['map_points']=[research_store.map_point(r) for r in out]
    return result
@app.get('/api/compare')
def compare(ids:str=Query(...,max_length=256)):
    selected=[v.strip() for v in ids.split(',')]
    if any(not v for v in selected):raise HTTPException(422,'School identifiers cannot be empty')
    if not 2<=len(selected)<=4 or len(set(selected))!=len(selected):raise HTTPException(422,'Choose 2–4 unique schools')
    by={r['id']:r for r in store.read()}
    if any(k not in by for k in selected):raise HTTPException(404,'School not found')
    return {'schools':[decorate(by[k]) for k in selected],'mode':store.mode()}
@app.get('/api/schools/{school_id}')
def detail(school_id:str):
    for r in store.read():
        if r['id']==school_id:return decorate(r)
    raise HTTPException(404,'School not found')
@app.get('/api/research-summary')
def research_summary():
    if store.mode() not in ('research','evidence'):raise HTTPException(404,'Snapshot unavailable')
    rows,audit,eda=research_store.load()
    receipt=json.loads((research_store.DATA/'release_manifest.json').read_text())
    snapshot={'schema_version':receipt['schema_version'],'evidence_sha256':receipt['files']['school_evidence.json'],'identity_periods':[{'period':period,'schools':count} for period,count in Counter(r['period'] for r in rows).items()]}
    if store.mode()=='evidence':
        audit={k:v for k,v in audit.items() if k not in ('composite','sensitivity','metrics')};eda={k:v for k,v in eda.items() if k not in ('sensitivity','spearman_pairwise_correlations')}
    return {'audit':audit,'eda':eda,'snapshot':snapshot,'public_rankings_ready':False}
app.mount('/assets',StaticFiles(directory=store.ROOT/'web/assets'),name='assets')
app.mount('/theme', StaticFiles(directory=store.ROOT/'theme'), name='theme')
@app.get('/docs',include_in_schema=False)
def docs():return FileResponse(store.ROOT/'web/api-reference.html')
@app.get('/explore',include_in_schema=False)
@app.get('/compare',include_in_schema=False)
@app.get('/methodology',include_in_schema=False)
@app.get('/')
def home():return FileResponse(store.ROOT/'web/index.html')

@app.get('/favicon.ico',include_in_schema=False)
def favicon():return FileResponse(store.ROOT/'web/assets/favicon.ico',media_type='image/x-icon')
@app.get('/apple-touch-icon.png',include_in_schema=False)
@app.get('/apple-touch-icon-precomposed.png',include_in_schema=False)
def touch_icon():return FileResponse(store.ROOT/'web/assets/touch.png',media_type='image/png')
