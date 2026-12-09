// #region 06 · HOME PAGE - NEIGHBORHOOD PREVIEW
// Borough selector, preview map and featured school records.

let homeReq = 0, homeMapObserver, previewState = null;
const boroughCenters = {
    Brooklyn: [-73.953, 40.655],
    Manhattan: [-73.972, 40.778],
    Queens: [-73.825, 40.735],
    Bronx: [-73.869, 40.849],
    'Staten Island': [-74.15, 40.58]
};
function boroughMap(borough, schools = [], showStreets = true) {
    previewState = { borough, schools, showStreets };
    const el = $('#home-map-preview');
    if (!el)
        return;
    const [cx, cy] = project(...boroughCenters[borough]);
    const ratio = Math.max(1, Math.min(2.6, el.clientWidth / Math.max(1, el.clientHeight)));
    const w = 440, h = w / ratio, x = cx - w / 2, y = cy - h / 2;
    const outlines = (geo?.boroughs || []).map(b => `<path d="${b.rings.map(r => r.map((p, i) => {
        const [a, b] = project(...p);
        return `${i ? 'L' : 'M'}${a.toFixed(2)} ${b.toFixed(2)}`;
    }).join(' ') + 'Z').join(' ')}" fill="var(--ch-gray)" fill-rule="evenodd" stroke="var(--ch-border-strong)" stroke-width="1"/>`).join('');
    el.innerHTML = `<svg viewBox="${x} ${y} ${w} ${h}" role="group" aria-label="${esc(borough)} map and school locations"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="var(--ch-blue-soft)"/>${outlines}<g class="street-tiles">${showStreets ? tileMarkup(x, y, w, h, 2) : ''}</g>${schools.map(s => {
        const [a, b] = project(s.lon, s.lat);
        return `<g class="marker" role="button" tabindex="0" data-featured="${esc(s.id)}" aria-label="Find ${displayEsc(s.name)} on map"><circle cx="${a}" cy="${b}" r="8" fill="${mode === 'evidence' ? 'var(--ch-blue-strong)' : realMode() ? color(listIndex(s)) : color(s.score)}" stroke="white" stroke-width="1.5"/>${mode === 'evidence' ? `<circle cx="${a}" cy="${b}" r="2.7" fill="white" pointer-events="none"/>` : `<text x="${a}" y="${b + 2.5}" text-anchor="middle" font-size="6.5" class="map-marker-label" fill="white" pointer-events="none">${realMode() ? (listIndex(s) == null ? '?' : Math.round(listIndex(s))) : s.score == null ? '?' : Math.round(s.score)}</text>`}\
</g>`;
    }).join('')}</svg>\
<div class="preview-map-label">\
<b>${esc(borough)}</b> \
<span id="home-basemap-status" role="status">${streetEnabled && showStreets ? 'Loading streets…' : 'Offline geographic preview'}</span>\
</div>\
<div class="preview-map-credit">\
<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors</a>\
</div>`;
    watchTiles(el, $('#home-basemap-status'), 'Street map');
}
async function homePreview(borough) {
    const e = epoch, req = ++homeReq;
    const el = $('#home-map-preview');
    if (!el)
        return;
    homeMapObserver?.disconnect();
    $('#featured-title').textContent = borough + ' school preview';
    $('#featured-schools').textContent = 'Loading school preview…';
    document.querySelectorAll('[data-home-borough]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.homeBorough === borough)));
    let schools = [];
    let visible = false;
    const paint = () => {
        if (e === epoch && req === homeReq)
            boroughMap(borough, schools, visible);
    };
    if (window.IntersectionObserver) {
        homeMapObserver = new IntersectionObserver(entries => {
            if (entries.some(x => x.isIntersecting)) {
                visible = true;
                homeMapObserver.disconnect();
                paint();
            }
        }, { threshold: .01 });
        homeMapObserver.observe(el);
    }
    else {
        visible = true;
        paint();
    }
    try {
        const data = await api('schools?' + new URLSearchParams({ borough, limit: realMode() ? '2' : '3', ...(mode === 'evidence' ? {sort:'name'} : {}) }));
        if (e !== epoch || req !== homeReq)
            return;
        schools = data.schools;
        $('#featured-schools').innerHTML = schools.length ? schools.map(r => `<article class="featured-school">\
<div>\
<b>${displayEsc(r.name)}</b>\
<p class="muted">${label(r)}</p>\
<button class="secondary small" data-featured="${esc(r.id)}">Find on map</button>\
</div>${score(r)}</article>`).join('') : '<p class="notice">No reviewed records available for this borough.</p>';
        paint();
    }
    catch {
        if (e === epoch && req === homeReq)
            $('#featured-schools').textContent = 'School preview unavailable. Select another borough to retry.';
    }
}

// #endregion

