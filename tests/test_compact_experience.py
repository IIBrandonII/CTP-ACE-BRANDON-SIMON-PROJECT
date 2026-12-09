"""Responsive spacing and functional homepage checks for the compact experience."""
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect
from app.main import app
from test_scholytics import browser, mount

@pytest.mark.parametrize('width,height', [(390,844),(768,1024),(1440,900)])
def test_compact_home_and_routes(browser, monkeypatch, width, height):
    monkeypatch.setenv('SCHOLYTICS_MODE', 'evidence')
    with TestClient(app) as client:
        page = browser.new_page(viewport={'width':width,'height':height}, reduced_motion='reduce')
        errors=[]
        page.on('pageerror', lambda error: errors.append(str(error)))
        try:
            mount(page, client)
            expect(page.locator('.hero-visual')).to_be_visible()
            assert page.locator('main').evaluate("e=>getComputedStyle(e).backgroundImage.startsWith('linear-gradient(')")
            assert page.locator('#search button').bounding_box()['y'] + page.locator('#search button').bounding_box()['height'] <= height
            assert page.locator('.hero-inner').evaluate("e=>getComputedStyle(e).minHeight==='0px'")
            for selector in ('.home-discovery','.narrative-pathways','.next-steps'):
                assert page.locator(selector).evaluate('e=>e.getBoundingClientRect().left>=12')
            page.locator('.parent-start summary').click()
            expect(page.locator('.parent-start-grid')).to_be_visible()
            page.locator('.parent-start summary').click()
            page.locator('[data-home-borough="Queens"]').click()
            expect(page.locator('#featured-title')).to_have_text('Queens school preview')
            page.locator('#search input').fill('11374')
            page.locator('#search button').click()
            expect(page.locator('.school')).to_have_count(7)
            for route in ['map','compare','method','compass','privacy']:
                page.evaluate('(r)=>location.hash=r',route)
                expect(page.locator(f'main[data-page="{route}"]')).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), route
            assert not errors, errors
        finally:
            page.close()
