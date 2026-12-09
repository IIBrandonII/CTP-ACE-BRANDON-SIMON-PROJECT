"""Targeted release checks for keyboard flow, narrow/short screens and recovery."""
from fastapi.testclient import TestClient
from playwright.sync_api import expect
import pytest
from app.main import app
from test_scholytics import browser, mount

@pytest.fixture
def evidence(monkeypatch):
    monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
    with TestClient(app) as client:
        yield client


def test_keyboard_suggestions_and_landing_focus(browser,evidence):
    p=browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce')
    errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    try:
        mount(p,evidence)
        p.locator('.mobile-dock a[href="#map"]').click()
        p.locator('.school').first.wait_for()
        p.get_by_role('link',name='Start exploring',exact=True).click()
        field=p.locator('#filters [name=q]');expect(field).to_be_focused()
        field.fill('Academy')
        options=p.locator('#map-suggestions button');expect(options.first).to_be_visible()
        expect(p.locator('#map-suggestion-status')).to_contain_text('suggestions available')
        p.keyboard.press('ArrowDown');expect(options.first).to_be_focused()
        p.keyboard.press('ArrowDown');expect(options.nth(1)).to_be_focused()
        p.keyboard.press('ArrowUp');expect(options.first).to_be_focused()
        p.keyboard.press('ArrowUp');expect(field).to_be_focused()
        p.keyboard.press('ArrowDown');p.keyboard.press('Escape');expect(field).to_be_focused();expect(p.locator('#map-suggestions')).to_be_hidden()
        field.fill('Academy of');expect(options.first).to_be_visible()
        p.keyboard.press('ArrowDown');p.keyboard.press('Enter');expect(p.locator('#drawer')).to_be_visible()
        p.keyboard.press('Escape');expect(p.locator('#drawer')).to_be_hidden();expect(field).to_be_focused()
        assert not errors,errors
    finally:p.close()

@pytest.mark.parametrize('width,height',[(320,480),(568,320),(844,390)])
def test_short_viewport_and_workspace(browser,evidence,width,height):
    p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
    try:
        mount(p,evidence)
        p.locator('header nav a[href="#map"]').focus()
        p.set_viewport_size({'width':width,'height':height})
        expect(p.locator('.mobile-dock a[href="#map"]')).to_be_focused()
        p.keyboard.press('Enter');p.locator('.school').first.wait_for()
        p.locator('#expand-workspace').click()
        assert p.locator('#map-workspace-shell').evaluate("e=>{let a=e.getBoundingClientRect(),d=document.querySelector('.mobile-dock').getBoundingClientRect();return a.height>100&&a.bottom<d.top&&d.bottom<=innerHeight}")
        p.keyboard.press('Escape');expect(p.locator('#expand-workspace')).to_have_attribute('aria-pressed','false')
        for route,selector in [('home','.cin-hero'),('compare','#picker-form'),('method','#calculator')]:
            p.locator(f'.mobile-dock a[href="#{route}"]').click();p.locator(selector).first.wait_for()
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            p.evaluate('window.scrollTo(0,document.documentElement.scrollHeight)')
            assert p.locator('.footer-trust').evaluate("e=>e.getBoundingClientRect().bottom<=document.querySelector('.mobile-dock').getBoundingClientRect().top")
    finally:p.close()


def test_comparison_retry_after_temporary_failure(browser,evidence,monkeypatch):
    p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
    errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    try:
        mount(p,evidence)
        p.locator('header nav a[href="#map"]').click();p.locator('.school [data-add]').first.wait_for()
        p.locator('.school [data-add]').nth(0).click();p.locator('.school [data-add]').nth(1).click()
        # Fail only the comparison response once, not the actual records or school lookup.
        p.evaluate("""()=>{const real=window.fetch;let fail=true;window.fetch=async(path,options)=>{if(fail&&path.startsWith('/api/compare?')){fail=false;return {ok:false,status:503,json:async()=>({})}}return real(path,options)}}""")
        p.locator('header nav a[href="#compare"]').click();expect(p.locator('#retry-comparison')).to_be_visible()
        p.locator('#retry-comparison').click();expect(p.locator('#comparison table')).to_be_visible();expect(p.locator('#comparison thead th')).to_have_count(3)
        assert not errors,errors
    finally:p.close()


@pytest.mark.parametrize("payload", [{"type":"FeatureCollection"}, {"type":"FeatureCollection", "features":[{}]}, None])
def test_invalid_layer_does_not_poison_subsequent_map_interactions(browser,evidence,payload):
    p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
    errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    try:
        mount(p,evidence);p.locator('header nav a[href="#map"]').click();p.locator('.school').first.wait_for()
        p.evaluate("""payload=>{const real=window.fetch;window.fetch=async(path,options)=>path==='/assets/layers/traffic_grid.geojson'?{ok:true,json:async()=>payload}:real(path,options)}""",payload)
        p.locator('#layer-select').select_option('traffic_grid.geojson')
        expect(p.locator('#layer-status')).to_have_text('Boundary layer unavailable')
        before=p.locator('#map-svg').get_attribute('viewBox');p.locator('#zin').click()
        assert p.locator('#map-svg').get_attribute('viewBox')!=before
        assert not errors,errors
    finally:p.close()


def test_slow_address_lookup_cannot_replace_newer_school_dialog(browser,evidence):
    p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
    errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    try:
        mount(p,evidence);p.locator('header nav a[href="#map"]').click();p.locator('.school').first.wait_for()
        p.evaluate("""()=>{const real=window.fetch;window.fetch=(path,options)=>path==='/api/geocode'?new Promise(resolve=>window.resolveAddress=()=>resolve({ok:true,json:async()=>({candidates:[{label:'Fixture address',lat:40.728,lon:-73.864}]})})):real(path,options)}""")
        p.locator('#filters [name=q]').fill('Test address, Queens');p.locator('[data-near-address="filters"]').click()
        p.wait_for_function('typeof window.resolveAddress === "function"')
        p.locator('.school [data-detail]').first.click();expect(p.locator('dialog[open] #detail-title')).to_be_visible()
        title=p.locator('#detail-title').inner_text();assert title!='Choose an address'
        p.evaluate('window.resolveAddress()');p.wait_for_timeout(150)
        assert p.locator('#detail-title').inner_text()==title
        assert not errors,errors
    finally:p.close()


def test_slow_school_lookup_cannot_replace_newer_address_dialog(browser,evidence):
    p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
    errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    try:
        mount(p,evidence);p.locator('header nav a[href="#map"]').click();p.locator('.school').first.wait_for()
        p.evaluate("""()=>{const real=window.fetch;window.fetch=(path,options)=>{if(path==='/api/geocode')return Promise.resolve({ok:true,json:async()=>({candidates:[{label:'Fixture address',lat:40.728,lon:-73.864}]})});if(path.startsWith('/api/schools/'))return new Promise(resolve=>window.resolveSchool=()=>resolve(real(path,options)));return real(path,options)}}""")
        p.locator('.school [data-detail]').first.click();p.wait_for_function('typeof window.resolveSchool === "function"')
        p.locator('#filters [name=q]').fill('Test address, Queens');p.locator('[data-near-address="filters"]').click()
        expect(p.locator('#detail-title')).to_have_text('Choose an address')
        p.evaluate('window.resolveSchool()');p.wait_for_timeout(200)
        expect(p.locator('#detail-title')).to_have_text('Choose an address')
        p.locator('[data-address-choice="0"]').click();expect(p.locator('.address-origin')).to_be_visible()
        assert not errors,errors
    finally:p.close()


@pytest.mark.parametrize('width,height', [(1440,900),(390,844),(320,700)])
def test_research_copy_spacing_and_short_hyphens(browser,evidence,width,height):
    """Real records must remain readable and retain their original numeric values."""
    import re
    from pathlib import Path
    p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce',accept_downloads=True)
    errors=[];p.on('pageerror',lambda error:errors.append(str(error)))
    try:
        mount(p,evidence)
        results=evidence.get('/api/schools',params={'q':'P.S. 139 Rego Park','limit':5}).json()['schools']
        row=next(s for s in results if 'Rego Park' in s['name'])
        record=evidence.get('/api/schools/'+row['id']).json()
        p.evaluate('(id)=>location.hash="map/school/"+id',row['id'])
        expect(p.locator('#detail-title')).to_contain_text('Rego Park')
        cards=p.locator('.research-evidence .evidence-grid > div')
        expect(cards).to_have_count(record['observed_coverage'] if 'observed_coverage' in record else row['observed_coverage'])
        for card in cards.all():
            assert card.locator('.evidence-label').count()==1
            assert card.locator('.evidence-value').count()==1
            assert card.locator('.evidence-context').count()==1
            assert card.locator('.evidence-source-link').count()==1
            # Test actual DOM separation, not just CSS margins.
            parts=[card.locator(sel).text_content() for sel in ('.evidence-label','.evidence-value','.evidence-context')]
            assert ' '.join(parts) in re.sub(r'\s+',' ',card.text_content())
            boxes=[card.locator(sel).bounding_box() for sel in ('.evidence-label','.evidence-value','.evidence-context')]
            assert all(a['y']+a['height']<=b['y']+.1 for a,b in zip(boxes,boxes[1:]))
        history=p.locator('.traffic-history > div')
        expect(history).to_have_count(len(record['evidence']['traffic']['annual']))
        for card,annual in zip(history.all(),record['evidence']['traffic']['annual']):
            assert card.locator('.history-year').text_content()==str(annual['year'])
            assert card.locator('.history-count strong').text_content()==str(annual['crashes'])
            assert f"{annual['crashes']} reported crashes" in card.text_content()
            assert f"{annual['child_injured_or_killed']} injured or killed pedestrians under 18" in card.text_content()
        assert not re.search('[\u2013\u2014]',p.locator('dialog').inner_text())
        # The UI spelling change must also propagate to readable exported summaries.
        with p.expect_download() as downloaded:p.locator('#download-school-evidence').click()
        text=Path(downloaded.value.path()).read_text()
        assert '2023-25' in text and not re.search('[\u2013\u2014]',text)
        assert 'Reported incident categories per 100 enrolled:' in text
        p.keyboard.press('Escape')
        nav='.mobile-dock' if width<=1150 else 'header nav'
        for route,ready in [('home','.family-use-photo'),('map','.school'),('compare','.picker-option'),('method','#research-summary .snapshot-counts')]:
            p.locator(f'{nav} a[href="#{route}"]').click()
            p.locator(ready).first.wait_for()
            assert not re.search('[\u2013\u2014]',p.locator('main').inner_text()),route
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),route
        audit=p.locator('.snapshot-counts > div')
        expect(audit).to_have_count(3)
        for card,value in zip(audit.all(),['1,394','273,484','30,142']):
            assert card.locator('strong').text_content()==value
            assert value+' ' in card.text_content()
        assert not errors,errors
    finally:p.close()


def test_group_identity_and_compact_home_layout(browser,evidence):
    """Keep the feature grid and statistics readable through breakpoint changes."""
    p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
    try:
        mount(p,evidence)
        expect(p.locator('.cin-tag')).to_contain_text('GROUP PROJECT')
        expect(p.locator('.footer-trust')).to_contain_text('Independent academic group project.')
        expect(p.locator('[data-stat-slot="1"]')).to_have_text('273,484')
        for width in (320,350,351,390,520,521,800,1000,1001,1099,1100,1440,1920,2560):
            p.set_viewport_size({'width':width,'height':900})
            layout=p.evaluate("""()=>{
              const box=e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom}};
              const cards=[...document.querySelectorAll('.cap-card')].map(e=>({card:box(e),heading:box(e.querySelector('.cap-card-heading')),desc:box(e.querySelector('p')),link:box(e.querySelector('a')),icon:box(e.querySelector('svg'))}));
              const stats=[...document.querySelectorAll('.cin-stats>div')].map(box);
              return {cards,stats,overflow:document.documentElement.scrollWidth>innerWidth};
            }""")
            assert not layout['overflow'],width
            assert len(layout['cards'])==4 and len(layout['stats'])==5
            for card in layout['cards']:
                outer=card['card']
                for key in ('heading','desc','link','icon'):
                    r=card[key];assert r['x']>=outer['x']-.1 and r['right']<=outer['right']+.1 and r['bottom']<=outer['bottom']+.1,(width,key,r,outer)
                assert card['link']['h']>=44 and card['desc']['y']>=card['heading']['bottom']-.1
                assert card['link']['y']>=card['desc']['bottom']-.1
                assert card['icon']['w']==card['icon']['h']==26
            for a in layout['cards']:
                for b in layout['cards']:
                    if abs(a['card']['y']-b['card']['y'])<.1:
                        assert abs(a['desc']['y']-b['desc']['y'])<.1,(width,a,b)
                        assert abs(a['link']['y']-b['link']['y'])<.1,(width,a,b)
            # Every statistics row ends at the same right edge, including the partial rows.
            edge=max(s['right'] for s in layout['stats'])
            for stat in layout['stats']:
                row=[s for s in layout['stats'] if abs(s['y']-stat['y'])<.1]
                assert abs(max(s['right'] for s in row)-edge)<.1,(width,layout['stats'])
        p.set_viewport_size({'width':1440,'height':900})
        for label,route,ready in [('Explore maps','map','.school'),('Find schools','map','.school'),('Compare schools','compare','#picker-form'),('Review sources','method','#calculator')]:
            p.locator('.cap-card a').get_by_text(label,exact=True).click()
            p.locator(ready).first.wait_for()
            expect(p.locator('header nav a[aria-current=page]')).to_have_attribute('href','#'+route)
            if route=='method':expect(p.locator('.scene-facts strong').last).to_have_text('Group study')
            p.locator('header nav a[href="#home"]').click()
            expect(p.locator('.cap-cards')).to_be_visible()
    finally:p.close()


@pytest.mark.parametrize('width,height',[(1440,900),(1280,720),(390,844),(320,568),(844,390)])
def test_landing_screen_boundary(browser,evidence,width,height):
    """The approved content-led opening replaces the retired exact-height contract."""
    p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
    try:
        mount(p,evidence)
        nav='header nav' if width>1150 else '.mobile-dock'
        for route,included,following in [('home','.capabilities','.cin-split'),('map','.map-filter-panel','#map-workspace-shell'),('compare','#compare-picker','.catalog-panel'),('method','.research-weights','.research-board')]:
            if route!='home':
                p.locator(f'{nav} a[href="#{route}"]').click()
            p.locator(following).wait_for()
            p.evaluate('window.scrollTo(0,0)')
            bounds=p.evaluate('''([included,following])=>{const s=document.querySelector('.landing-screen'),r=s.getBoundingClientRect(),h=s.querySelector('.landing-hero'),d=document.querySelector(following).getBoundingClientRect(),c=document.querySelector(included),copy=h.querySelector('.landing-copy').getBoundingClientRect(),hero=h.getBoundingClientRect(),children=[...s.children].map(e=>e.getBoundingClientRect());return {bottom:r.bottom,detail:d.top,hero:hero.height,copy:copy.height,scroll:h.scrollHeight,client:h.clientHeight,overflow:document.documentElement.scrollWidth>innerWidth,inside:s.contains(c),outside:!s.contains(document.querySelector(following)),minHeight:getComputedStyle(s).minHeight,gaps:children.slice(1).map((v,i)=>v.top-children[i].bottom)}}''',[included,following])
            assert not bounds['overflow'], (route,width,bounds)
            assert bounds['inside'] and bounds['outside'], (route,width,bounds)
            assert bounds['minHeight']=='auto' or bounds['minHeight']=='0px',bounds
            assert 0<=bounds['detail']-bounds['bottom']<=32,(route,width,bounds)
            assert all(-1<=gap<=24 for gap in bounds['gaps']),(route,width,bounds)
            assert bounds['scroll']<=bounds['client']+1,(route,width,bounds)
            assert bounds['hero']-bounds['copy']<=180,(route,width,bounds)
            p.locator(following).scroll_into_view_if_needed()
            assert p.locator(following).is_visible()
    finally:p.close()


def test_map_filters_keep_workspace_in_view(browser,evidence):
    p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
    try:
        mount(p,evidence)
        p.locator('header nav a[href="#map"]').click()
        p.locator('.school').first.wait_for()
        p.get_by_role('link',name='Start exploring',exact=True).click()
        p.locator('#filters select[name=borough]').select_option('Queens')
        p.get_by_role('button',name='Apply filters',exact=True).click()
        expect(p.locator('#filters select[name=borough]')).to_have_value('Queens')
        assert p.evaluate('window.scrollY')>0
        p.get_by_role('button',name='Reset',exact=True).click()
        expect(p.locator('#filters select[name=borough]')).to_have_value('')
        assert p.evaluate('window.scrollY')>0
    finally:p.close()


def test_landing_comparison_search_reveals_catalog(browser,evidence):
    p=browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce')
    try:
        mount(p,evidence)
        p.locator('.mobile-dock a[href="#compare"]').click()
        p.get_by_role('button',name='Build a comparison').click()
        field=p.locator('#picker-form input');expect(field).to_be_focused()
        field.fill('Rego Park');p.locator('#picker-form button').click()
        expect(p.locator('#picker-results')).to_be_focused()
        expect(p.locator('#picker-results')).to_contain_text('P.S. 139 Rego Park')
        assert p.locator('#picker-search').evaluate("e=>e.getBoundingClientRect().top<innerHeight/2")
        p.locator('#picker-results .picker-option').filter(has_text='P.S. 139 Rego Park').get_by_role('button',name='Add school').click()
        expect(p.locator('#picker-slots')).to_contain_text('P.S. 139 Rego Park')
    finally:p.close()


def test_desktop_landing_alignment_matches_comparison(browser,evidence):
    """All four openings share the approved comparison hero geometry."""
    p=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
    try:
        mount(p,evidence)
        geometry={}
        for route,ready in [('home','.capabilities'),('map','#filters'),('compare','#compare-picker'),('method','.research-weights')]:
            if route!='home':
                p.locator(f'header nav a[href="#{route}"]').click()
            p.locator(ready).wait_for()
            p.evaluate('window.scrollTo(0,0)')
            geometry[route]=p.locator('.landing-hero').evaluate('e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}')
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        for route,rect in geometry.items():
            assert all(abs(a-b)<=2 for a,b in zip(rect,geometry['compare'])),(route,geometry)
        assert p.locator('.research-weights .method-contents').count()==1
        p.locator('header nav a[href="#map"]').click()
        assert p.locator('#filters .map-search-control').evaluate('e=>e.getBoundingClientRect().width>=e.parentElement.clientWidth-1')
        assert p.locator('#filters select[name=grade]').evaluate('e=>e.getBoundingClientRect().height>=44')
    finally:p.close()


@pytest.mark.parametrize('width,height',[(320,568),(360,780),(390,844),(430,932),(480,854),(520,900)])
def test_phone_landing_alignment(browser,evidence,width,height):
    """Phone openings retain common geometry without cropping text or touch controls."""
    p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
    try:
        mount(p,evidence)
        geometry={}
        for route in ('home','map','compare','method'):
            if route!='home':
                p.locator(f'.mobile-dock a[href="#{route}"]').click()
            p.locator('.landing-hero').wait_for()
            p.evaluate('window.scrollTo(0,0)')
            data=p.locator('.landing-hero').evaluate('''e=>{const r=e.getBoundingClientRect(),c=e.querySelector('.landing-copy').getBoundingClientRect();return {rect:[r.x,r.y,r.width,r.height],copy:c.height,ratio:c.width/r.width,scroll:e.scrollHeight,client:e.clientHeight,actions:[...e.querySelectorAll('button,.button')].map(a=>a.getBoundingClientRect().height)}}''')
            geometry[route]=data['rect']
            if route=='map':
                assert p.locator('#filters select[name=sector]').evaluate('e=>Math.abs(e.getBoundingClientRect().width-e.closest("form").clientWidth)<=1')
            if route=='method':
                assert p.locator('.research-weights .method-contents>div').evaluate("e=>getComputedStyle(e).gridTemplateColumns.split(' ').length===2")
            assert .59<data['ratio']<=.71 and data['scroll']<=data['client']+1,data
            assert data['rect'][3]-data['copy']<=112,data
            assert all(h>=44 for h in data['actions']),data
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert p.locator('.mobile-dock a[aria-current=page]').get_attribute('href')=='#'+route
        for route,rect in geometry.items():
            assert all(abs(a-b)<=2 for a,b in zip(rect,geometry['compare'])),(route,width,geometry)
    finally:p.close()
