"""Acceptance checks for the master design specification and new controls."""
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect
from app.main import app
from test_scholytics import browser, mount

@pytest.mark.parametrize('width,height', [(390,844),(1440,900)])
def test_master_palette_team_and_calculator(browser,monkeypatch,width,height):
    monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
    with TestClient(app) as client:
        p=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
        try:
            mount(p,client)
            colors=p.evaluate('''()=>['royal','action','gold','weight-medium','weight-soft','weight-pale','white','black'].map(k=>getComputedStyle(document.documentElement).getPropertyValue('--ch-'+k).trim().toUpperCase())''')
            assert colors==['#233B85','#3365E3','#EBBA59','#4D69A9','#7589B8','#B8C8E6','#FFFFFF','#000000']
            p.locator('.footer-trust a[href="#method/research-contributors"]').click()
            expect(p.locator('#research-contributors')).to_have_text('Our Team.')
            expect(p.locator('.method-contributor-list li')).to_have_count(3)
            assert p.locator('.method-contributor-list a').evaluate_all('es=>es.map(e=>e.href)')==['https://www.linkedin.com/in/brandon-ljikovic-4b77b3222/','https://www.linkedin.com/in/simonzheng0/','https://www.linkedin.com/in/aakash-gharti-chhetri/']
            sliders=p.locator('#calculator input')
            assert sliders.evaluate_all('es=>es.map(e=>Number(e.dataset.weight))')==[25,20,20,15,10,10]
            for v,expected in [(0,'0.0 / 100'),(100,'100.0 / 100')]:
                sliders.evaluate_all('(es,v)=>es.forEach(e=>{e.value=v;e.dispatchEvent(new Event("input",{bubbles:true}))})',v)
                expect(p.locator('#calc-score')).to_have_text(expected)
            p.locator('#calculator-reset').click()
            expect(p.locator('#calc-score')).to_have_text('80.0 / 100')
            assert p.locator('[data-contribution-bar]').evaluate_all('es=>es.map(e=>getComputedStyle(e).backgroundColor)')==['rgb(35, 59, 133)','rgb(51, 101, 227)','rgb(235, 186, 89)','rgb(77, 105, 169)','rgb(117, 137, 184)','rgb(184, 200, 230)']
        finally:p.close()

def test_mobile_map_list_and_shortlist(browser,monkeypatch):
    monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
    with TestClient(app) as client:
        p=browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce')
        try:
            mount(p,client)
            p.evaluate('location.hash="map"')
            expect(p.locator('#results .school').first).to_be_visible()
            p.locator('[data-map-view="list"]').click()
            expect(p.locator('.mapbox')).to_be_hidden()
            expect(p.locator('#results')).to_be_visible()
            card=p.locator('.school:has([data-locate-school])').first
            btn=card.locator('[data-add]'); initial=p.locator('#map-shortlist-count').inner_text()
            btn.click()
            assert p.locator('#map-shortlist-count').inner_text()!=initial
            card.locator('[data-locate-school]').click()
            expect(p.locator('[data-map-view="map"]')).to_have_attribute('aria-pressed','true')
            expect(p.locator('#map')).to_be_visible()
            expect(p.locator('#results')).to_be_hidden()
            expect(card).to_have_attribute('data-map-focused','true')
            p.locator('[data-map-view="both"]').click()
            expect(p.locator('#results')).to_be_visible()
            expect(p.locator('#map')).to_be_visible()
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        finally:p.close()
