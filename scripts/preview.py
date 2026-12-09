"""Generate a self-contained fictional offline preview of Scholytics.

Edit web/index.html and frontend/ source sections; rebuild with scripts.build_web.
Rebuild with: python3 -m scripts.preview artifacts/preview.html
No network access or extra build dependencies are required.
"""

import argparse
import base64
import json
import re
from pathlib import Path

from app.scoring import band, score

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'web/assets'
PHOTOGRAPHS = (
    'case-pedestrian.webp',
    'case-school.webp',
    'case-traffic.webp',
    'case-family.webp',
    'landing-home.webp',
    'landing-map.webp',
    'landing-compare.webp',
    'landing-method.webp',
    'learning-hero.jpg',
    'city-learning.jpg',
    'comparison-family.jpg',
    'research-city.jpg',
    'pedestrian.jpg',
    'school-campus.jpg',
    'traffic.jpg',
    'learning-hero.webp',
    'city-learning.webp',
    'pedestrian.webp',
    'school-campus.webp',
    'traffic.webp',
    'research-city.webp',
)

# region 01 | Source files and embedded assets


def read_text(path):
    return path.read_text(encoding='utf-8')


def read_json(path):
    return json.loads(read_text(path))


def data_uri(path, mime):
    return f'data:{mime};base64,' + base64.b64encode(path.read_bytes()).decode('ascii')


def js(value):
    # Prevent JSON strings from ending an inline script element.
    return json.dumps(value, ensure_ascii=True).replace('<', '\\u003c')

# endregion

# region 02 | Fictional data and offline API


def demo_data():
    rows = read_json(ROOT / 'data/clean-data/demo/schools.json')
    rows = [
        dict(r, score=score(r['metrics']), band=band(score(r['metrics'])),
             coverage=sum(x is not None for x in r['metrics']))
        for r in rows
    ]
    sources = [dict(s, status='not downloaded') for s in read_json(ROOT / 'data/sources.json')]
    geometry = read_json(ASSETS / 'geometry.json')
    return rows, sources, geometry


# The preview uses only fictional records. This API adapter is not the backend.
OFFLINE_API = r"""
window.fetch = async (path) => {
    const u = new URL(path, 'https://offline.invalid'),
        p = u.searchParams,
        ok = body => ({ ok: true, status: 200, json: async () => body }),
        bad = status => ({ ok: false, status, json: async () => ({}) });
    if (u.pathname === '/assets/geometry.json')
        return ok(geometry);
    if (u.pathname === '/api/health')
        return ok({ mode: 'demo', schools: fixture.length });
    if (u.pathname === '/api/sources')
        return ok({ sources: sourceList });
    if (u.pathname === '/api/compare') {
        const ids = (p.get('ids') || '').split(',');
        if (ids.length < 2 || ids.length > 4 || new Set(ids).size !== ids.length)
            return bad(422);
        const schools = ids.map(id => fixture.find(r => r.id === id));
        return schools.every(Boolean) ? ok({ schools }) : bad(404);
    }
    if (u.pathname.startsWith('/api/schools/')) {
        const school = fixture.find(r => r.id === decodeURIComponent(u.pathname.split('/').pop()));
        return school ? ok(school) : bad(404);
    }
    if (u.pathname === '/api/schools') {
        const bbox=p.get('bbox')?.split(',').map(Number),
            q = (p.get('q') || '').trim().toLowerCase(),
            g = p.get('grade'),
            district = p.get('district'),
            sector = p.get('sector'),
            borough = p.get('borough'),
            min = p.get('minimum'),
            stem = p.get('stem'),
            range = p.get('grade_range'),
            lat = p.get('lat'),
            lon = p.get('lon'),
            radius = p.get('radius');
        const rad = x => x * Math.PI / 180,
            dist = r => 6371.0088 * 2 * Math.asin(Math.sqrt(Math.min(1, Math.sin(rad(r.lat - Number(lat)) / 2) ** 2
                + Math.cos(rad(Number(lat))) * Math.cos(rad(r.lat)) * Math.sin(rad(r.lon - Number(lon)) / 2) ** 2)));
        if ([lat, lon, radius].some(x => x !== null) && [lat, lon, radius].some(x => x === null))
            return bad(422);
        let schools = fixture.filter(r =>
            (!q || (/[\p{L}\p{N}]/u.test(q)
            && (/^\d{5}$/.test(q) ? r.zip === q : [r.id, r.name, r.borough, r.zip, r.address, r.district].join(' ').toLowerCase().includes(q))))
            && (g === null || g === '' || (+g >= r.grade_min && +g <= r.grade_max))
            && (!sector || sector === (r.sector || 'public'))
            && (!district || district === r.district)
            && (!borough || borough === r.borough)
            && (!bbox || (bbox.length===4 && r.lon>=bbox[0] && r.lat>=bbox[1] && r.lon<=bbox[2] && r.lat<=bbox[3]))
            && (!min || (r.score !== null && r.score >= +min))
            && (!stem || r.programs[stem] === 'available')
            && (!range || range === `${r.grade_min}-${r.grade_max}`)
            && (radius === null || dist(r) <= Number(radius)))
            .sort((a, b) => (a.score === null) - (b.score === null) || (b.score ?? 0) - (a.score ?? 0) || a.name.localeCompare(b.name));
        let prev = null, rank = 0;
        schools = schools.map((r, i) => {
            if (r.score === null)
                return { ...r, rank: null };
            if (r.score !== prev) {
                rank = i + 1;
                prev = r.score;
            }
            return { ...r, rank };
        });
        return ok({ schools: schools.slice(Number(p.get('offset') || 0), Number(p.get('offset') || 0) + Number(p.get('limit') || 2000)), total: schools.length, mode: 'demo' });
    }
    return bad(404);
};
"""


def offline_script():
    rows, sources, geometry = demo_data()
    return (
        '// #region Fictional data and geographic fixtures\n'
        'const fixture = ' + js(rows) + ';\n'
        'const sourceList = ' + js(sources) + ';\n'
        'const geometry = ' + js(geometry) + ';\n'
        '// #endregion\n\n'
        '// #region Offline API adapter\n'
        + OFFLINE_API.strip() + '\n'
        '// #endregion\n'
    )

# endregion

# region 03 | Embedded stylesheet and application


def application_script():
    app = read_text(ASSETS / 'app.js')
    if '/assets/scholytics.svg' in app:
        app = app.replace('/assets/scholytics.svg', data_uri(ASSETS / 'scholytics.svg', 'image/svg+xml'))
    for filename in PHOTOGRAPHS:
        app = app.replace('/assets/' + filename, data_uri(ASSETS / filename, 'image/webp' if filename.endswith('.webp') else 'image/jpeg'))
    return (
        app.replace('DEMONSTRATION DATA · Fictional schools and scores',
                    'OFFLINE UI PREVIEW · Fictional schools and scores')
           .replace('const streetEnabled=/^https?:$/.test(location.protocol);',
                    'const streetEnabled=false;')
           .replace("+ ' | Scholytics';",
                    "+ ' | Scholytics · Offline fictional preview';")
    )

# endregion

# region 04 | Assemble standalone HTML


NOTICE = """<!--
  Scholytics | OFFLINE FICTIONAL PREVIEW
  GENERATED FILE — do not edit directly.
  Source: web/index.html, theme/scholytics.css, web/assets/app.js
  Rebuild: python3 -m scripts.preview artifacts/preview.html

  01 | Document metadata
  02 | Embedded stylesheet
  03 | Shared website markup
  04 | Fictional data and offline API
  05 | Embedded application JavaScript

  No real school records or public safety rankings are published here.
-->"""


def build(out):
    html = read_text(ROOT / 'web/index.html')
    # Accept the current branded title regardless of its wording or indentation.
    html = re.sub(r'<title\b[^>]*>.*?</title>',
                  '<title>Scholytics | Offline fictional preview</title>',
                  html, count=1, flags=re.IGNORECASE | re.DOTALL)
    html = html.replace('<body>', '<body><!-- OFFLINE PREVIEW · FICTIONAL DATA -->', 1)
    html = html.replace('<link rel="icon" href="/favicon.ico">', '')
    html = html.replace('<link rel="apple-touch-icon" href="/apple-touch-icon.png">', '')
    html = re.sub(r'<link\b[^>]*data-typography-provider[^>]*>', '', html)
    html = html.replace('<script type="module" src="/assets/app.js"></script>', '')
    html = html.replace('/assets/scholytics.svg', data_uri(ASSETS / 'scholytics.svg', 'image/svg+xml'))
    html = html.replace('/assets/scholytics-brand.svg', data_uri(ASSETS / 'scholytics-brand.svg', 'image/svg+xml'))

    # Only format known document boundaries; never reflow application templates.
    html = re.sub(r'<!doctype\s+html\s*>',
                  lambda match: match.group(0) + '\n' + NOTICE + '\n',
                  html, count=1, flags=re.IGNORECASE)
    html = html.replace('<head>', '<head>\n<!-- #region 01 | Document metadata -->\n', 1)
    for tag in ('<meta ', '<title>'):
        html = html.replace(tag, '\n' + tag)
    html = html.replace('<link rel="stylesheet" href="/theme/scholytics.css">',
                        '\n<!-- #endregion -->\n<!-- #region 02 | Embedded stylesheet -->\n'
                        '<style>\n' + read_text(ROOT / 'theme/scholytics.css') + '</style>\n'
                        '<!-- #endregion -->\n')
    # The head and body may be separated by whitespace or source comments.
    html = re.sub(r'<body\b[^>]*>',
                  lambda match: match.group(0) + '\n<!-- #region 03 | Shared website markup -->\n',
                  html, count=1, flags=re.IGNORECASE)
    # Top-level elements only. Preserve all inline whitespace and text inside them.
    for boundary in ('<header>', '<main id="main"', '<p id="status"',
                     '<footer class="site-footer">', '<dialog id="drawer"', '<div id="toast"'):
        html = html.replace(boundary, '\n' + boundary, 1)
    html = html.replace('</body>',
                        '\n<!-- #endregion -->\n'
                        '<!-- #region 04 | Fictional data and offline API -->\n'
                        '<script>\n' + offline_script() + '</script>\n'
                        '<!-- #endregion -->\n'
                        '<!-- #region 05 | Embedded application JavaScript -->\n'
                        '<script type="module">\n' + application_script() + '</script>\n'
                        '<!-- #endregion -->\n</body>\n', 1)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(html, encoding='utf-8', newline='\n')

# endregion

# region 05 | Command-line entry point


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    build(parser.parse_args().output)

# endregion
