"""Real-origin smoke check for supported deployment hosts. Requires running evidence-mode app."""
import argparse
import os
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base',default='http://127.0.0.1:8000');p.add_argument('--browser',choices=['chromium','firefox','webkit'],action='append');args=p.parse_args()
with sync_playwright() as pw:
    for name in args.browser or ['chromium','firefox','webkit']:
        with getattr(pw,name).launch(**({'executable_path': os.environ['CHROMIUM_PATH']} if name == 'chromium' and os.getenv('CHROMIUM_PATH') else {})) as b:
            page=b.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce');errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            response=page.goto(args.base,wait_until='domcontentloaded');assert response and response.ok and 'content-security-policy' in response.headers
            expect(page.locator('.cin-hero')).to_be_visible();assert page.locator('header nav a').count()==4
            for width in (320,390,768,1150):
                page.set_viewport_size({'width':width,'height':844})
                expect(page.locator('header nav')).to_be_hidden()
                expect(page.locator('.mobile-dock')).to_be_visible()
                expect(page.locator('.mobile-dock a')).to_have_count(4)
                expect(page.locator('.mobile-dock a[aria-current=page]')).to_have_attribute('href','#home')
                assert page.locator('.masthead-menu-toggle').count()==0
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert page.locator('.landing-hero').evaluate("e=>getComputedStyle(e,'::before').top==='0px'")
            page.locator('.mobile-dock a[href="#map"]').focus();page.keyboard.press('Enter');expect(page.locator('.school').first).to_be_visible()
            expect(page.locator('.mobile-dock a[aria-current=page]')).to_have_attribute('href','#map')
            page.locator('#expand-workspace').click();assert page.locator('#map-workspace-shell').evaluate("e=>e.getBoundingClientRect().bottom<document.querySelector('.mobile-dock').getBoundingClientRect().top")
            page.keyboard.press('Escape');page.locator('.mobile-dock a[href="#home"]').click();expect(page.locator('.cin-hero')).to_be_visible()
            page.set_viewport_size({'width':1440,'height':900});page.locator('header nav a[href="#map"]').click();expect(page.locator('.school').first).to_be_visible();page.locator('.school [data-add]').first.click();page.locator('.school [data-add]').nth(1).click();page.locator('header nav a[href="#compare"]').click();expect(page.locator('#comparison thead th')).to_have_count(3);page.reload();expect(page.locator('#comparison thead th')).to_have_count(3)
            page.locator('header nav a[href="#method"]').click();expect(page.locator('#evidence-coverage .coverage-table').first).to_be_visible();assert not errors,errors
            print(f'PASS {name}: actual origin, mobile dock, map, shortlist reload, methodology and CSP')
