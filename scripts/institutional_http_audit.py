"""Small local HTTP audit; not a penetration test or field performance benchmark."""
import concurrent.futures, json, os, socket, subprocess, sys, time, urllib.request, urllib.error
from pathlib import Path
with socket.socket() as s:
    s.bind(('127.0.0.1',0));port=s.getsockname()[1]
base=f'http://127.0.0.1:{port}'
proc=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],env={**os.environ,'SCHOLYTICS_MODE':'evidence'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def get(path):
    try:
        with urllib.request.urlopen(base+path,timeout=10) as r:return r.status,dict(r.headers),r.read()
    except urllib.error.HTTPError as e:return e.code,dict(e.headers),e.read()
try:
    for _ in range(100):
        try:
            if get('/api/health')[0]==200:break
        except OSError:time.sleep(.1)
    else:raise RuntimeError('Server startup failed')
    checks=[]
    for path in ['/','/explore','/compare','/methodology','/api/health','/api/readiness','/api/research-summary','/assets/app.js']:
        status,h,body=get(path);assert status==200,(path,status);h={k.lower():v for k,v in h.items()};assert h.get('content-security-policy') and h.get('x-content-type-options')=='nosniff';checks.append(path)
    assert not json.loads(get('/api/readiness')[2])['public_rankings_ready']
    assert get('/api/schools?bbox=nan,0,1,1')[0]==422
    assert get('/data/analytics-data/school_evidence.json')[0]==404
    paths=['/api/schools?limit=60','/api/schools?limit=60&bbox=-74.05,40.65,-73.90,40.80','/api/schools?q=Brooklyn&limit=8','/api/research-summary']
    def timed(i):
        start=time.perf_counter();code,_,_=get(paths[i%4]);assert code==200;return (time.perf_counter()-start)*1000
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:ms=sorted(pool.map(timed,range(40)))
    report={'scope':'Local loopback, 40 mixed HTTP requests, concurrency 4; not production load or Core Web Vitals','checks':checks+['public composite gate closed','malformed bounds rejected','raw snapshot not exposed'],'requests':len(ms),'p50_ms':round((ms[19]+ms[20])/2,2),'p95_ms':round(ms[37],2),'max_ms':round(ms[-1],2)}
    output = Path(__file__).resolve().parents[1] / 'artifacts/qa/institutional-http-audit.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
finally:
    proc.terminate();proc.wait(timeout=15)
