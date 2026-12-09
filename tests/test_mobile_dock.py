"""Static contract for the mobile dock and preservation of the desktop route set."""
from html.parser import HTMLParser
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.main import app

ROOT=Path(__file__).resolve().parents[1]

class NavigationParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.nav=None; self.links={}; self.viewport=''
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='nav':
            self.nav=a.get('aria-label'); self.links[self.nav]=[]
        if tag=='a' and self.nav:
            self.links[self.nav].append((a.get('href'),a.get('aria-label')))
        if tag=='meta' and a.get('name')=='viewport': self.viewport=a.get('content','')
    def handle_endtag(self, tag):
        if tag=='nav': self.nav=None

@pytest.mark.parametrize('path',['/','/explore','/compare','/methodology'])
def test_navigation_landmarks(monkeypatch,path):
    monkeypatch.setenv('SCHOLYTICS_MODE','evidence')
    with TestClient(app) as client:
        response=client.get(path)
    assert response.status_code==200
    p=NavigationParser();p.feed(response.text)
    routes=['#home','#map','#compare','#method']
    assert [x[0] for x in p.links['Main navigation']]==routes
    assert p.links['Mobile navigation']==list(zip(routes,['Home','Explore Maps','Compare Schools','Methodology & Sources']))
    assert [x[0] for x in p.links['Footer navigation']]==routes
    assert 'viewport-fit=cover' in p.viewport and 'user-scalable=no' not in p.viewport

def test_no_legacy_menu_construction():
    js=(ROOT/'frontend/js/components/navigation.js').read_text()
    assert 'masthead-menu-toggle' not in js and 'setupMastheadMenu' not in js
    assert '.mobile-dock a' in (ROOT/'frontend/js/routing.js').read_text()
