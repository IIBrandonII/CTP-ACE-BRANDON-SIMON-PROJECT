import json,os,sqlite3,re
from contextlib import closing
from urllib.parse import urlparse
from pathlib import Path
from .scoring import score
ROOT=Path(__file__).resolve().parents[1]
def mode():
    m=os.getenv('SCHOLYTICS_MODE', os.getenv('GRAVITY_MODE', 'demo'))
    if m not in ('demo','live','research','evidence'):raise RuntimeError('Invalid mode')
    return m
def path():return Path(os.getenv('SCHOLYTICS_DB', os.getenv('GRAVITY_DB', str(ROOT/'data'/f'{mode()}.sqlite3'))))
def connect():
    c=sqlite3.connect(path(),timeout=10);c.row_factory=sqlite3.Row;c.execute('PRAGMA busy_timeout=10000');return c
def init():
    if mode() in ('research','evidence'):
        from .research_store import load
        load();return
    path().parent.mkdir(parents=True,exist_ok=True)
    with closing(connect()) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS schools (id TEXT PRIMARY KEY, record TEXT NOT NULL CHECK(json_valid(record)))')
        c.execute('CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        existing=c.execute("SELECT value FROM metadata WHERE key='mode'").fetchone()
        if existing and existing[0]!=mode():raise RuntimeError('Database mode mismatch')
        c.execute("INSERT OR IGNORE INTO metadata VALUES('mode',?)",(mode(),))
        if mode()=='demo' and not c.execute('SELECT 1 FROM schools LIMIT 1').fetchone():
            rows=json.loads((ROOT/'data/clean-data/demo/schools.json').read_text()); c.executemany('INSERT INTO schools VALUES(?,?)',[(r['id'],json.dumps(r)) for r in rows])
def read():
    if mode() in ('research','evidence'):
        from .research_store import records
        return records(mode())
    with closing(connect()) as c, c:
        existing=c.execute("SELECT value FROM metadata WHERE key='mode'").fetchone()
        if not existing or existing[0]!=mode():raise RuntimeError('Database mode mismatch')
        rows=[json.loads(r[0]) for r in c.execute('SELECT record FROM schools ORDER BY id')]
        if mode()=='live':
            # Legacy/out-of-band rows must not turn a fictional identity into a live record.
            rows=[r for r in rows if isinstance(r,dict) and r.get('verified') is True and isinstance(r.get('id'),str) and re.fullmatch(r'\d{2}[A-Z]\d{3}',r['id'])]
            rows=[public_identity(r) for r in rows]
        return rows
PUBLIC_FIELDS=('id','name','borough','district','zip','address','grade_min','grade_max','lat','lon','verified','period','source')
def public_identity(r):
    # Only allow public identity fields; no unapproved evidence or arbitrary private fields.
    out={**{k:r.get(k) for k in PUBLIC_FIELDS},'metrics':[None]*6,'programs':{},'trend':[]}
    if isinstance(out['district'],str) and out['district'].isdigit():out['district']=str(int(out['district']))
    return out
def replace_live(rows):
    if mode()!='live':raise ValueError('Live import requires SCHOLYTICS_MODE=live')
    if not rows:raise ValueError('Empty import rejected')
    ids=set()
    for r in rows:
        if not re.fullmatch(r'\d{2}[A-Z]\d{3}',r['id']) or r['id'] in ids:raise ValueError('Invalid or duplicate DBN')
        ids.add(r['id'])
        u=urlparse(str(r.get('source','')))
        if r.get('verified') is not True or u.scheme!='https' or not u.hostname or u.username or not str(r.get('period','')).strip() or not str(r.get('name','')).strip():raise ValueError('Identity provenance missing')
        if not isinstance(r.get('district'),str) or not re.fullmatch(r'\d{1,2}',r['district']) or not 1<=int(r['district'])<=32:raise ValueError('Invalid district')
        if r.get('borough') not in {'Brooklyn','Queens','Manhattan','Bronx','Staten Island'}:raise ValueError('Invalid borough')
        if not re.fullmatch(r'\d{5}',str(r.get('zip',''))):raise ValueError('Invalid ZIP')
        if any(type(r.get(k)) is not int for k in ('grade_min','grade_max')):raise ValueError('Invalid grade type')
        if any(type(r.get(k)) not in (int,float) for k in ('lat','lon')):raise ValueError('Invalid coordinate type')
        if not 0<=r['grade_min']<=r['grade_max']<=8 or (r['grade_min'],r['grade_max']) not in {(0,5),(0,6),(0,8),(6,8)}:raise ValueError('Invalid grade coverage')
        if not 40.45<=r['lat']<=40.95 or not -74.3<=r['lon']<=-73.65:raise ValueError('Outside NYC bounds')
        score(r['metrics'])
        # Public scores deliberately disabled until independent statistical and source validation.
        if any(v is not None for v in r['metrics']):raise ValueError('Live safety scores are not approved for publication')
        if not isinstance(r.get('programs',{}),dict):raise ValueError('Invalid program record')
        if any(v!='unknown' for v in r.get('programs',{}).values()):raise ValueError('Live STEM claims require reviewed evidence workflow')
        if r.get('trend'):raise ValueError('Live trends not approved')
    normalized=[public_identity(r) for r in rows]
    with closing(connect()) as c, c:
        existing=c.execute("SELECT value FROM metadata WHERE key='mode'").fetchone()
        if not existing or existing[0]!='live':raise RuntimeError('Database mode mismatch')
        c.execute('DELETE FROM schools');c.executemany('INSERT INTO schools VALUES(?,?)',[(r['id'],json.dumps(r,allow_nan=False)) for r in normalized])
