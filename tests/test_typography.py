"""Global typography contract, responsive role sizes, and text resizing."""
import pytest
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import expect
from app.main import app
from legacy_typography import validate
from test_scholytics import browser, mount

ROOT = Path(__file__).resolve().parents[1]
ROUTES = ['home', 'map', 'compare', 'method', 'compass', 'privacy', 'about', 'about/research-team', 'about/contact', 'about/data-issues', 'terms', 'accessibility', 'disclaimer', 'api-info']


def test_typography_source_guard():
    assert not validate()


def test_inter_provider():
    with TestClient(app) as client:
        for path in ['/', '/docs']:
            response = client.get(path)
            assert response.status_code == 200, path
            assert 'family=Inter:wght@400;500;600;700&amp;display=swap' in response.text
    assert '<link rel="stylesheet" data-typography-provider' not in (ROOT/'artifacts/preview.html').read_text()


@pytest.mark.parametrize('width,height,hero,h1', [(390,844,30,30),(768,1024,36,30),(1440,900,45,36)])
def test_responsive_typography(browser, monkeypatch, width,height,hero,h1):
    monkeypatch.setenv('SCHOLYTICS_MODE', 'evidence')
    with TestClient(app) as client:
        page = browser.new_page(viewport={'width':width,'height':height}, reduced_motion='reduce')
        errors=[]
        page.on('pageerror', lambda e: errors.append(str(e)))
        try:
            mount(page, client)
            assert page.locator('header').bounding_box()['height'] >= (72 if width<=1180 else 78)
            for root in [16, 32]:
                page.evaluate('(r)=>document.documentElement.style.fontSize=r+"px"',root)
                for route in ROUTES:
                    page.evaluate('(r)=>location.hash=r',route)
                    expect(page.locator(f'main[data-page="{route.split("/")[0]}"]')).to_be_visible()
                    page.wait_for_timeout(100)
                    expected = (hero if route=='home' else h1)*root/16
                    assert page.locator('main h1').first.evaluate('e=>parseFloat(getComputedStyle(e).fontSize)') == expected, route
                    bad=page.evaluate('''()=>{const scale=parseFloat(getComputedStyle(document.documentElement).fontSize)/16; const sizes=[14,16,18,20,24,30,36,45].map(n=>n*scale);return [...document.querySelectorAll('header *,main *,footer *,dialog *')].filter(e=>!e.closest('svg,[aria-hidden=true],.sr-only')&&e.getClientRects().length&&[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())).filter(e=>{let s=getComputedStyle(e);return !sizes.includes(parseFloat(s.fontSize))||!['400','500','600','700'].includes(s.fontWeight)||!s.fontFamily.startsWith('Inter')}).map(e=>e.textContent.slice(0,50))}''')
                    assert not bad, (route,root,bad)
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (route,root,width)
                school = client.get('/api/schools?sort=name&limit=1').json()['schools'][0]
                page.evaluate('(id)=>location.hash="map/school/"+id', school['id'])
                expect(page.locator('#drawer')).to_be_visible()
                assert page.locator('#detail-title').evaluate('e=>getComputedStyle(e).fontFamily.startsWith("Inter")')
                page.keyboard.press('Escape')
            assert not errors, errors
        finally:
            page.close()
