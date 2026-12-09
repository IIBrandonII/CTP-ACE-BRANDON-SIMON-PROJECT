"""Controlled Chromium render with actual application source and FastAPI TestClient bridge.
Not direct-origin, external network, or production-device verification."""
import os,base64,json,shutil,sys,csv,io
from pathlib import Path
from playwright.sync_api import sync_playwright
from fastapi.testclient import TestClient
os.environ['SCHOLYTICS_MODE']='evidence'
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from app.main import app
out=root/'artifacts/qa';out.mkdir(parents=True,exist_ok=True)
R={'mode':'controlled Chromium with real FastAPI response bridge','checks':[],'responsive':[],'errors':[]}
def save(): (out/'mobile-browser-results.json').write_text(json.dumps(R,indent=2))
def log(name,detail=True): R['checks'].append({'name':name,'result':detail});print(name,detail,flush=True);save()
with TestClient(app) as client,sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage'])
 p=b.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce',accept_downloads=True);p.set_default_timeout(12000)
 p.on('pageerror',lambda e:R['errors'].append(str(e)))
 def get(_,path):
  r=client.get(path);return {'status':r.status_code,'body':r.text}
 p.expose_binding('serverGet',get)
 p.evaluate('''()=>{const session={},local={};for(const [key,memory] of [['sessionStorage',session],['localStorage',local]])Object.defineProperty(window,key,{value:{getItem:k=>memory[k]??null,setItem:(k,v)=>memory[k]=v,removeItem:k=>delete memory[k]}});window.fetch=async(path,opts)=>{if(opts?.signal?.aborted)throw new DOMException('Aborted','AbortError');const r=await window.serverGet(path);if(opts?.signal?.aborted)throw new DOMException('Aborted','AbortError');return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>JSON.parse(r.body)}}}''')
 h,css,js=[client.get(n).text for n in ['/','/theme/scholytics.css','/assets/app.js']]
 h=h.replace('<link rel="stylesheet" href="/theme/scholytics.css">','<style>'+css+'</style>').replace('<script type="module" src="/assets/app.js"></script>','')
 for asset in (root/'web/assets').glob('*'):
  if asset.suffix not in ('.jpg','.svg','.webp'):continue
  typ={'.jpg':'image/jpeg','.svg':'image/svg+xml','.webp':'image/webp'}[asset.suffix];uri=f'data:{typ};base64,'+base64.b64encode(asset.read_bytes()).decode();h=h.replace('/assets/'+asset.name,uri);js=js.replace('/assets/'+asset.name,uri)
 p.set_content(h);p.add_script_tag(content=js,type='module');p.locator('.cin-hero').wait_for();p.wait_for_function("document.querySelector('[data-stat-slot=\"1\"]')?.textContent==='273,484'")
 def nav(route,selector):
  loc='.mobile-dock' if p.viewport_size['width']<=1150 else 'header nav'
  p.locator(loc+' a[href="#'+route+'"]').click();p.locator(selector).first.wait_for()
 def shot(name,full=True):p.screenshot(path=str(out/f'mobile-dock-{name}.png'),full_page=full,timeout=20000)
 def rects(selector):return p.locator(selector).evaluate_all('(es)=>es.map(e=>{let r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height}})')
 # Capture fresh default-route screens before any interaction changes the shortlist or map view.
 for opening_route,ready in [('home','.cin-hero'),('map','.school'),('compare','.picker-option'),('method','#calculator')]:
  p.set_viewport_size({'width':1440,'height':900})
  if opening_route!='home': nav(opening_route,ready)
  p.locator(ready).first.wait_for()
  if opening_route=='home':p.wait_for_function("document.querySelector('[data-stat-slot=\"1\"]')?.textContent==='273,484'")
  p.evaluate('window.scrollTo(0,0)');p.wait_for_timeout(180)
  shot(opening_route+'-opening-desktop',False)
  p.set_viewport_size({'width':390,'height':844});p.evaluate('window.scrollTo(0,0)');p.wait_for_timeout(120);shot(opening_route+'-opening-mobile',False)
 p.set_viewport_size({'width':1440,'height':900});nav('home','.cin-hero');p.wait_for_function("document.querySelector('[data-stat-slot=\"1\"]')?.textContent==='273,484'")
 assert p.locator('header nav a[aria-current=page]').count()==1;shot('home-desktop')
 foot=rects('.footer-grid>.brand,.footer-grid nav a');assert len(foot)==5 and len({round(x['y']) for x in foot})==1,foot
 assert p.locator('.footer-grid nav a').nth(1).evaluate('(e)=>getComputedStyle(e).borderLeftWidth')=='1px';log('Desktop footer: single row and separators',foot)
 p.set_viewport_size({'width':390,'height':844});assert p.locator('.mobile-dock').is_visible();assert p.locator('header nav').is_hidden();assert p.locator('.masthead-menu-toggle').count()==0
 assert p.locator('.mobile-dock a').count()==4;assert p.locator('.mobile-dock a[aria-current=page]').count()==1;assert p.locator('.wordmark-final').evaluate('(e)=>e.getAnimations().length')==0;shot('home-dock',False)
 for route,ready in [('map','.school'),('compare','#picker-form'),('method','#calculator'),('home','.cin-hero')]:
  nav(route,ready);assert p.locator('.mobile-dock a[aria-current=page]').get_attribute('href')=='#'+route
  assert p.locator('.mobile-dock a[aria-current=page]').count()==1
 # Keyboard-operable links and active status.
 p.locator('.mobile-dock a[href="#map"]').focus();p.keyboard.press('Enter');p.locator('.school').first.wait_for();assert p.locator('.mobile-dock a[aria-current=page]').get_attribute('href')=='#map'
 log('Mobile dock: four real routes, single current item, keyboard activation, no drawer')
 p.emulate_media(reduced_motion='no-preference');assert p.locator('.mobile-dock a').first.evaluate("e=>getComputedStyle(e).transitionDuration.split(', ').every(t=>t==='0.2s')")
 p.emulate_media(reduced_motion='reduce');assert p.locator('.mobile-dock a').first.evaluate("e=>getComputedStyle(e).transitionDuration==='0s'")
 log('200ms dock transitions and reduced-motion fallback')
 # Expanded mobile map must reserve the fixed navigation region, and route links remain reachable.
 p.locator('#expand-workspace').click();p.wait_for_function("document.body.classList.contains('workspace-open')")
 assert p.locator('#map-workspace-shell').evaluate("e=>e.getBoundingClientRect().bottom < document.querySelector('.mobile-dock').getBoundingClientRect().top")
 assert p.locator('.mobile-dock').is_visible();shot('expanded-map',False);p.keyboard.press('Escape');assert not p.locator('footer').evaluate('(e)=>e.inert')
 log('Mobile expanded map respects dock clearance')
 p.evaluate("window.scrollTo(0,document.documentElement.scrollHeight)");p.wait_for_timeout(100)
 assert p.locator('.footer-trust').evaluate("e=>e.getBoundingClientRect().bottom < document.querySelector('.mobile-dock').getBoundingClientRect().top")
 log('Footer can scroll fully clear of dock')
 p.set_viewport_size({'width':1440,'height':900});p.locator('.school').first.wait_for();p.locator('#filters [name=q]').fill('Brooklyn');p.locator('#map-suggestions button').first.wait_for();p.locator('#map-suggestions button').first.click();p.locator('dialog[open]').wait_for();assert p.locator('.evidence-source-link').count()>0;p.keyboard.press('Escape');p.locator('dialog').wait_for(state='hidden');log('School suggestions and actual detail dialog')
 p.locator('#filters [name=q]').fill('');p.locator('#zin').click();p.locator('#viewport-results').click();p.locator('.listhead').get_by_text('Filtered to selected map area',exact=False).wait_for();assert p.locator('#clear-map-area').is_visible();log('Search map area',p.locator('.listhead').inner_text().splitlines()[:2]);p.locator('#clear-map-area').click();p.wait_for_function("document.querySelector('.listhead')?.textContent.includes('1,394 matching schools')");log('Clear area restores catalog')
 p.locator('#expand-workspace').click();assert p.locator('#map-workspace-shell').evaluate('(e)=>e.classList.contains("map-workspace-expanded")');assert p.locator('footer').evaluate('(e)=>e.inert');shot('map-expanded',False);p.keyboard.press('Escape');assert not p.locator('footer').evaluate('(e)=>e.inert');log('Expanded workspace and focus isolation')
 p.locator('[data-map-view="list"]').click();p.locator('.school [data-add]').first.click();p.locator('.school [data-add]').nth(1).click();assert len(p.evaluate("JSON.parse(localStorage.getItem('scholytics-compare-v1'))"))==2;shot('map-list-desktop');nav('compare','#comparison table');assert p.locator('#comparison thead th').count()==3;log('Shortlist and local persistence')
 p.locator('#differences-only').check();assert p.locator('#comparison tbody tr[hidden]').count()>0;p.locator('#differences-only').uncheck();assert p.locator('#comparison tbody tr[hidden]').count()==0;p.locator('#highlight-differences').click();assert p.locator('.studio-difference').count()>0
 with p.expect_download() as d:p.locator('#export-comparison').click()
 data=d.value.path().read_text();rows=len(list(csv.reader(io.StringIO(data))));assert rows>10;log('Comparison differences, highlighting and CSV export',rows);shot('compare-desktop')
 nav('map','.school');assert p.locator('.workspace').get_attribute('data-mobile-view')=='list';log('Map view restored after comparison');nav('method','#calculator');p.locator('.method-contents a[href="#method/calculator-section"]').click();p.wait_for_function("document.activeElement.id==='calculator-section'");p.locator('#calculator [data-weight]').first.fill('100');assert p.locator('#calc-score').inner_text()=='85.0 / 100';p.locator('#calculator-reset').click();assert p.locator('#calc-score').inner_text()=='80.0 / 100';p.locator('#evidence-coverage .coverage-table').first.wait_for();assert p.locator('#evidence-coverage .coverage-table').first.locator('tbody tr').count()==6;shot('method-desktop');log('Methodology navigation, calculator and verified coverage tables')
 widths=[320,360,375,390,414,430,600,768,820,1024,1150,1280,1366,1440,1536,1920,2560,3840]
 for route,selector in [('home','.cin-hero'),('map','.school'),('compare','#picker-form'),('method','#calculator')]:
  p.set_viewport_size({'width':1440,'height':900});nav(route,selector)
  # Capture the actual opening screen and the full scrollable page, at rest.
  p.wait_for_function("!document.querySelector('#toast')?.textContent");p.evaluate('window.scrollTo(0,0)');p.wait_for_timeout(150)
  assert p.locator('.landing-hero').count()==1
  assert p.locator('.landing-hero h1').count()==1
  hero=p.locator('.landing-hero').evaluate("e=>({w:e.clientWidth,h:e.clientHeight,photo:getComputedStyle(e,'::before').backgroundImage,copy:e.querySelector('.landing-copy').getBoundingClientRect().width,after:getComputedStyle(e,'::after').backgroundImage})")
  assert hero['photo'].startswith('url(\"data:image/webp;base64,'),route
  assert hero['h']>240 and hero['copy']<hero['w']*.73 and hero['copy']>hero['w']*.60,(route,hero['copy'],hero['w'])
  # Decode the actual image URL, not only check its presence in CSS.
  assert p.locator('.landing-hero').evaluate("async e=>{const i=new Image();i.src=getComputedStyle(e,'::before').backgroundImage.slice(5,-2);try{await i.decode();return i.naturalWidth>=800&&i.naturalHeight>=460}catch{return false}}")
  shot(route+'-first-screen',False)
  log('Landing image and composition: '+route,{'heroWidth':hero['w'],'heroHeight':hero['h'],'textWidth':hero['copy'],'ratio':round(hero['copy']/hero['w'],3)})
  if route=='compare':
   p.get_by_role('button',name='Build a comparison',exact=True).click();p.wait_for_function("document.querySelector('#compare-picker').getBoundingClientRect().top<innerHeight/2");p.evaluate('window.scrollTo(0,0)');log('Landing comparison CTA scrolls to picker')
  if route=='map':
   p.get_by_role('link',name='Start exploring',exact=True).click();p.wait_for_function("document.querySelector('#filters').getBoundingClientRect().top<innerHeight/2");p.evaluate('window.scrollTo(0,0)');log('Landing map CTA scrolls to filters')
  for w in widths:
   p.set_viewport_size({'width':w,'height':844 if w<800 else 900});p.wait_for_timeout(60)
   r=p.evaluate('''()=>({overflow:document.documentElement.scrollWidth>innerWidth,letters:[...document.querySelectorAll('.wordmark-letter')].map(e=>parseFloat(getComputedStyle(e).fontSize)),current:document.querySelectorAll('header nav a[aria-current=page]').length})''');r.update(width=w,route=route);R['responsive'].append(r);save()
   assert not r['overflow'],r;assert r['current']==1,r;assert all(14<=n<=45 for n in r['letters']),r;assert all(abs(r['letters'][i]-r['letters'][i+1]-1.5)<.01 for i in range(9)),r
   if w<=1150:
    m=p.evaluate("""()=>{const d=document.querySelector('.mobile-dock'),r=d.getBoundingClientRect(),s=getComputedStyle(d),links=[...d.querySelectorAll('a')],hero=document.querySelector('.landing-hero'),hr=hero.getBoundingClientRect(),copy=hero.querySelector('.landing-copy').getBoundingClientRect(),ph=getComputedStyle(hero,'::before');return {display:s.display,x:r.x,right:r.right,height:r.height,bottom:r.bottom,radius:s.borderTopLeftRadius,links:links.map(a=>{const q=a.getBoundingClientRect(),t=a.querySelector('span').getBoundingClientRect();return {w:q.width,h:q.height,clipped:t.width>q.width+0.1,name:a.getAttribute('aria-label')}}),current:links.filter(a=>a.getAttribute('aria-current')==='page').length,copyRatio:copy.width/hr.width,photoTop:ph.top,photoBottom:ph.bottom,photoLeft:ph.left,photoHeight:parseFloat(ph.height),heroHeight:hr.height,clearance:parseFloat(getComputedStyle(document.body).paddingBottom),headerNav:getComputedStyle(document.querySelector('header nav')).display}}""");r['mobile']=m;save()
    assert m['display']=='grid' and m['headerNav']=='none' and m['current']==1 and m['radius']=='24px',m
    assert m['x']>=0 and m['right']<=w+.1 and m['bottom']<p.viewport_size['height'] and m['height']==72,m
    assert len(m['links'])==4 and all(x['w']>=44 and x['h']>=44 and not x['clipped'] for x in m['links']),m
    assert max(x['w'] for x in m['links'])-min(x['w'] for x in m['links'])<.1,m
    assert .59<m['copyRatio']<=.71 and m['photoTop']=='0px' and m['photoBottom']=='0px' and m['photoHeight']>=m['heroHeight']-3,m
    assert m['clearance']>=96,m
    if route=='method' and w<=350:
     assert p.locator('.scene-facts strong').last.evaluate('e=>e.getBoundingClientRect().height <= parseFloat(getComputedStyle(e).lineHeight)+1'), 'Group study label should fit on one line'
   else:assert p.locator('.mobile-dock').is_hidden() and p.locator('header nav').is_visible()

   if w in (320,390):
    p.evaluate('window.scrollTo(0,0)');shot(route+('-320px' if w==320 else '-first-screen-mobile'),False)
  print('Responsive',route,len(widths),flush=True)
 p.set_viewport_size({'width':1440,'height':900});nav('home','.cin-hero');p.emulate_media(reduced_motion='no-preference');p.wait_for_timeout(200)
 assert p.locator('.wordmark-final').evaluate('(e)=>e.getAnimations().length')==2
 motion=p.evaluate('''()=>{const g=document.querySelector('.wordmark-final'),others=[...document.querySelectorAll('.wordmark-letter:not(.wordmark-final)'),document.querySelector('.masthead-brand img')],a=g.getAnimations().find(a=>!a.animationName),c=g.getAnimations().find(a=>a.animationName);a.pause();c.pause();a.currentTime=0;const start=g.getBoundingClientRect(),head=document.querySelector('header').getBoundingClientRect(),fixed=others.map(e=>e.getBoundingClientRect());let overlap=0,bad=0,rest=0,shift=0;for(let t=0;t<=30000;t+=20){a.currentTime=t;const r=g.getBoundingClientRect();if(r.top<head.top-.1||r.bottom>head.bottom+.1)bad++;if(fixed.some(q=>q.left<r.right-.1&&q.right>r.left+.1&&q.top<r.bottom-.1&&q.bottom>r.top+.1))overlap++;if(t%3000>=2000&&(Math.abs(r.x-start.x)>.01||Math.abs(r.y-start.y)>.01))rest++;if(others.some((e,i)=>{const b=e.getBoundingClientRect();return Math.abs(b.x-fixed[i].x)>.01||Math.abs(b.y-fixed[i].y)>.01}))shift++;}return{duration:a.effect.getTiming().duration,colorDuration:c.effect.getTiming().duration,restOffset:a.effect.getKeyframes().at(-2).offset,overlap,bad,rest,shift,samples:1501};}''');assert not any(motion[k] for k in ['overlap','bad','rest','shift']),motion;log('Home orbit sampled ten cycles',motion)
 p.locator('.masthead-brand').hover();p.get_by_role('button',name='Pause logo animation').click();assert p.locator('.wordmark-final').evaluate('(e)=>e.getAnimations().length')==0;p.get_by_role('button',name='Resume logo animation').click();p.wait_for_timeout(100);assert p.locator('.wordmark-final').evaluate('(e)=>e.getAnimations().length')==2;nav('map','.school');assert p.locator('.wordmark-final').evaluate('(e)=>e.getAnimations().length')==0;log('Home-only logo motion, pause and resume');p.emulate_media(reduced_motion='reduce');nav('home','.cin-hero');assert p.locator('.wordmark-final').evaluate('(e)=>e.getAnimations().length')==0;log('Reduced motion')
 # Verify the actual new illustrations decode and match the existing measure destinations.
 for card,key in zip(p.locator('.theme-card').all(),['child','incidents','traffic','survey']):
  assert card.get_attribute('href')=='#map/measure/'+key
  assert card.locator('img').evaluate('async img=>{await img.decode();return img.naturalWidth>=800}')
 assert p.locator('.family-use-photo img').evaluate('async img=>{await img.decode();return img.naturalWidth>=800}')
 shot('home-polished-full');log('All four use-case illustrations and family photograph decode')
 p.locator('.capabilities').screenshot(path=str(out/'home-capabilities-desktop.png'))
 p.locator('.cin-stats').screenshot(path=str(out/'home-statistics-desktop.png'))
 p.set_viewport_size({'width':390,'height':844})
 p.locator('.capabilities').screenshot(path=str(out/'home-capabilities-mobile.png'))
 p.locator('.cin-stats').screenshot(path=str(out/'home-statistics-mobile.png'))

 # Reproduce the exact school in the reported spacing defect.
 p.set_viewport_size({'width':1440,'height':1200});p.evaluate('location.hash="map/school/28Q139"');p.locator('#detail-title').wait_for()
 assert p.locator('#detail-title').inner_text()=='P.S. 139 Rego Park'
 p.locator('.research-evidence .evidence-grid').wait_for()
 assert p.locator('.evidence-grid .evidence-value').count()==6
 assert p.locator('.traffic-history .history-count strong').all_text_contents()==['23','15','20']
 p.locator('dialog').evaluate("e=>{e.scrollTop=e.querySelector('.research-evidence').offsetTop-e.querySelector('.drawer-head').offsetHeight-16}")
 p.wait_for_timeout(150);shot('school-detail-polished',False)
 p.set_viewport_size({'width':390,'height':844});p.locator('dialog').evaluate("e=>{e.scrollTop=e.querySelector('.research-evidence').offsetTop-e.querySelector('.drawer-head').offsetHeight-16}");p.wait_for_timeout(150);shot('school-detail-polished-mobile',False)
 p.keyboard.press('Escape');log('Exact P.S. 139 reproduction: six values and annual counts correctly separated')
 assert not R['errors'],R['errors'];save();b.close()
print('PASS',len(R['checks']),'checks;',len(R['responsive']),'responsive page/width samples',flush=True)
