// #region 08 · MAP ENGINE & GEOGRAPHIC LAYERS
// Projection, map tiles, zoom, panning, markers, address lookup and official layers.

// Web Mercator: SVG world units are exactly zoom-10 tile pixels.
const streetEnabled=/^https?:$/.test(location.protocol);
const world = 262144, radians = d => d * Math.PI / 180;
const merc = (lon, lat) => [(lon + 180) / 360 * world, (1 - Math.asinh(Math.tan(radians(Math.max(-85, Math.min(85, lat))))) / Math.PI) / 2 * world];
const origin = merc(-73.98, 40.71);
const project = (lon, lat) => {
    const [x, y] = merc(lon, lat);
    return [400 + (x - origin[0]) * 2, 400 + (y - origin[1]) * 2];
};
function tileMarkup(x, y, w, h, scale = zoom) {
    if (!streetEnabled)
        return '';
    const z = Math.max(10, Math.min(18, Math.round(11 + Math.log2(scale))));
    const size = 2 * world / (2 ** z);
    const ox = 400 - origin[0] * 2, oy = 400 - origin[1] * 2;
    const out = [];
    for (let ty = Math.floor((y - oy) / size); ty <= Math.ceil((y + h - oy) / size) - 1; ty++)
        for (let tx = Math.floor((x - ox) / size); tx <= Math.ceil((x + w - ox) / size) - 1; tx++) {
            if (tx < 0 || ty < 0 || tx >= 2 ** z || ty >= 2 ** z)
                continue;
            out.push(`<image class="street-tile" href="https://tile.openstreetmap.org/${z}/${tx}/${ty}.png" x="${ox + tx * size}" y="${oy + ty * size}" width="${size + .15}" height="${size + .15}"/>`);
        }
    return out.join('');
}
function watchTiles(el, status, success) {
    if (!status)
        return;
    const tiles = el.querySelectorAll('.street-tile');
    if (!tiles.length)
        return;
    let loaded = 0, failed = 0;
    const update = () => {
        if (!el.isConnected)
            return;
        status.textContent = loaded === tiles.length ? success : failed ? (loaded ? 'Street map partially available' : (geo ? 'Street tiles unavailable · geographic preview' : 'Street tiles unavailable · no basemap')) : 'Loading street map…';
    };
    for (const tile of tiles) {
        tile.addEventListener('load', () => {
            loaded++;
            update();
        }, { once: true });
        tile.addEventListener('error', () => {
            failed++;
            update();
        }, { once: true });
    }
}
function fitResults() {
    const schools = [...plotted(), ...relatedRecords, ...(activeOrigin && filters.lat ? [activeOrigin] : [])];
    if (!schools.length)
        return;
    const pts = schools.map(s => project(s.lon, s.lat));
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
    const left = Math.min(...xs), right = Math.max(...xs), top = Math.min(...ys), bottom = Math.max(...ys), el = $('#map'), ratio = Math.max(.55, Math.min(3, (el?.clientWidth || 800) / Math.max(1, el?.clientHeight || 500)));
    zoom = realMode() ? Math.min(48, Math.max(1, 800 / Math.max(18, (right - left) * 1.35 / Math.max(1, ratio), (bottom - top) * 1.35 / Math.max(1, 1 / ratio)))) : Math.min(24, Math.max(1, 800 / Math.max(right - left + 150, bottom - top + 150)));
    pan = [(left + right) / 2 - 400, (top + bottom) / 2 - 400];
    drawMap();
}
function sizeMap() {
    const el = $('#map'), box = el?.closest('.mapbox');
    if (!el || !box)
        return;
    if (window.innerWidth <= 760) {
        box.style.removeProperty('--map-height');
        return;
    }
    const top = box.getBoundingClientRect().top + window.scrollY;
    const foot = box.querySelector('.legend').offsetHeight + box.querySelector('.map-credit').offsetHeight + (box.querySelector('.layer-control')?.offsetHeight || 0);
    const height = Math.max(340, Math.floor(window.innerHeight - top - foot - 12));
    box.style.setProperty('--map-height', height + 'px');
}
let focusedMapSchool = null;
function focusMapSchool(id) {
    focusedMapSchool = id;
    for (const card of document.querySelectorAll('.school[data-school-id]')) card.dataset.mapFocused = String(card.dataset.schoolId === id);
    for (const marker of document.querySelectorAll('#map .marker[data-detail]')) marker.dataset.mapFocused = String(marker.dataset.detail === id);
}
function drawMap() {
    const el = $('#map');
    if (!el)
        return;
    const legend = $('#measure-legend');
    if (legend) legend.innerHTML = indexLegend();
    sizeMap();
    const focused = el.contains(document.activeElement) ? document.activeElement?.dataset?.detail : null;
    const ratio = Math.max(.55, Math.min(3, el.clientWidth / Math.max(1, el.clientHeight || window.innerHeight * .57)));
    const width = 800 / zoom * Math.max(1, ratio), height = 800 / zoom * Math.max(1, 1 / ratio);
    const x0 = 400 - width / 2 + pan[0], y0 = 400 - height / 2 + pan[1];
    const rings = geo?.boroughs || [];
    const path = r => r.map((p, i) => {
        const [x, y] = project(...p);
        return `${i ? 'L' : 'M'}${x.toFixed(2)} ${y.toFixed(2)}`;
    }).join(' ') + 'Z';
    const fallback = rings.map(b => `<path d="${b.rings.map(path).join(' ')}" fill="var(--ch-gray)" fill-rule="evenodd" stroke="var(--ch-border-strong)" stroke-width="${1 / zoom}"/>`).join('');
    el.innerHTML = `<svg id="map-svg" viewBox="${x0} ${y0} ${width} ${height}" role="group" aria-label="NYC school markers. Use the school list as an alternative."><rect x="-3000" y="-3000" width="7000" height="7000" fill="var(--ch-blue-soft)"/>${fallback}<g class="street-tiles">${tileMarkup(x0, y0, width, height)}</g>${realMode() ? renderLayer(x0, y0, width, height) + renderZip() + renderRelated() + renderAddressOrigin() : ''}${realMode() ? realMarkers(Math.max(width / Math.max(1, el.clientWidth), height / Math.max(1, el.clientHeight))) : all.map(s => {
        const [x, y] = project(s.lon, s.lat);
        const buffer = 200 / (Math.cos(radians(s.lat)) * 40075016 / world) * 2;
        return `${showBuffers ? `<circle class="safety-buffer" cx="${x}" cy="${y}" r="${buffer}" fill="#19623c22" stroke="#19623c" stroke-width="${1 / zoom}"/>` : ''}<g class="marker" tabindex="0" role="button" aria-label="${displayEsc(s.name)}, ${s.score == null ? 'score unavailable' : 'score ' + s.score + ' out of 100'}" data-detail="${esc(s.id)}"><circle cx="${x}" cy="${y}" r="${(zoom < 2 ? 12 : 18) / zoom}" fill="${color(s.score)}" stroke="white" stroke-width="${2 / zoom}"/><text x="${x}" y="${y + 4 / zoom}" text-anchor="middle" fill="white" font-size="${(zoom < 2 ? 9 : 12) / zoom}" class="map-marker-label" pointer-events="none">${s.score == null ? '?' : zoom < 2 ? Math.round(s.score) : s.score}</text>\
</g>`;
    }).join('')}</svg>`;
    const svg = $('#map-svg');
    applyViewportResults();
    svg.style.setProperty('--map-zoom',zoom);
    if (focusedMapSchool) focusMapSchool(focusedMapSchool);
    let start = null;
    const status = $('#basemap-status');
    if (status)
        status.textContent = streetEnabled ? 'Loading street map…' : 'Offline location preview · zoom to separate schools';
    watchTiles(svg, status, 'Street map · drag or zoom');
    const update = () => {
        pan = pan.map(v => Math.max(-1000, Math.min(1000, v)));
        svg.setAttribute('viewBox', `${400 - width / 2 + pan[0]} ${400 - height / 2 + pan[1]} ${width} ${height}`);
    };
    svg.addEventListener('pointerdown', e => {
        if (e.target.closest('[data-detail],[data-cluster]') || e.button !== 0)
            return;
        start = [e.clientX, e.clientY, ...pan];
        svg.setPointerCapture(e.pointerId);
        svg.classList.add('dragging');
    });
    svg.addEventListener('pointermove', e => {
        if (!start)
            return;
        const scale = Math.max(width / svg.clientWidth, height / svg.clientHeight);
        pan = [start[2] - (e.clientX - start[0]) * scale, start[3] - (e.clientY - start[1]) * scale];
        update();
    });
    const stop = () => {
        if (!start)
            return;
        start = null;
        drawMap();
    };
    svg.addEventListener('pointerup', stop);
    svg.addEventListener('pointercancel', stop);
    svg.addEventListener('lostpointercapture', stop);
    svg.addEventListener('wheel', e => {
        if (!e.ctrlKey && !e.metaKey)
            return;
        e.preventDefault();
        zoom = Math.max(1, Math.min(64, zoom * (e.deltaY < 0 ? 1.35 : 1 / 1.35)));
        drawMap();
    }, { passive: false });
    svg.addEventListener('dblclick', e => {
        if (!e.target.closest('[data-detail]')) {
            zoom = Math.min(64, zoom * 1.6);
            drawMap();
        }
    });
    if (focused)
        Array.from(svg.querySelectorAll('[data-detail]')).find(n => n.dataset.detail === focused)?.focus();
}
function realMarkers(unit) {
    const groups = new Map(), step = (mapMeasure ? 55 : 43) * unit;
    for (const school of plotted()) {
        const [x, y] = project(school.lon, school.lat), key = zoom >= 40 || plotted().length <= 12 ? school.id : `${Math.floor(x / step)}:${Math.floor(y / step)}`;
        if (!groups.has(key))
            groups.set(key, []);
        groups.get(key).push({ school, x, y });
    }
    return [...groups.values()].map(group => {
        if (group.length > 1) {
            const x = group.reduce((a, g) => a + g.x, 0) / group.length, y = group.reduce((a, g) => a + g.y, 0) / group.length;
            return `<g class="marker cluster" tabindex="0" role="button" aria-label="Zoom to ${group.length} schools" data-cluster="${x},${y}"><circle cx="${x}" cy="${y}" r="${18 * unit}" fill="var(--ch-text-muted)" stroke="white" stroke-width="${2 / zoom}"/><circle cx="${x}" cy="${y}" r="${14 * unit}" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="${.7 / zoom}"/><text x="${x}" y="${y + 5 * unit}" font-size="${14 * unit}" text-anchor="middle" fill="white" pointer-events="none">${group.length}</text>\
</g>`;
        }
        const { school: s, x, y } = group[0], value = mapIndex(s), showValue = !!mapMeasure, shade = showValue ? color(value) : 'var(--ch-text-muted)', buffer = 200 / (Math.cos(radians(s.lat)) * 40075016 / world) * 2;
        return `${showBuffers ? `<circle cx="${x}" cy="${y}" r="${buffer}" fill="${shade}" fill-opacity=".149" stroke="${shade}" stroke-width="${1 / zoom}" class="safety-buffer"/>` : ''}<g class="marker" tabindex="0" role="button" aria-label="${displayEsc(s.name)}, ${showValue ? esc(mapMeasures[mapMeasure]) + (mapMeasure === 'survey' ? ': reported agreement percentage ' : ': relative index ') + countVal(value) : 'school evidence'}" data-detail="${esc(s.id)}"><title>${displayEsc(s.name)} · ${showValue ? countVal(value) : "Location"}</title><circle cx="${x}" cy="${y}" r="${(showValue ? 20 : 9) * unit}" fill="${shade}" stroke="white" stroke-width="${2 / zoom}"/>${showValue ? `<text x="${x}" y="${y + 5 * unit}" text-anchor="middle" font-size="${14 * unit}" fill="white" pointer-events="none">${value == null ? '?' : Math.round(value)}</text>` : `<circle cx="${x}" cy="${y}" r="${2.5 * unit}" fill="white" pointer-events="none"/>`}</g>`;
    }).join('');
}
function ringPath(ring) {
    return ring.map((p, i) => {
        const [x, y] = project(...p);
        return `${i ? 'L' : 'M'}${x.toFixed(2)} ${y.toFixed(2)}`;
    }).join(' ') + 'Z';
}
function polygons(d) {
    return d.features.flatMap(f => f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.type === 'MultiPolygon' ? f.geometry.coordinates : []);
}
function renderZip() {
    if (!zipGeometry?.features?.length)
        return '';
    return `<g class="zip-outline" pointer-events="none">${polygons(zipGeometry).map(poly => `<path d="${poly.map(ringPath).join(' ')}" fill="var(--ch-action-a26)" stroke="var(--ch-blue-strong)" stroke-width="${2.5 / zoom}" fill-rule="evenodd" stroke-dasharray="${4 / zoom} ${2 / zoom}"/>`).join('')}</g>`;
}
function renderAddressOrigin() {
    if (!activeOrigin || !filters.lat)
        return '';
    const [x, y] = project(activeOrigin.lon, activeOrigin.lat);
    return `<g role="img" aria-label="Selected address" class="address-origin" pointer-events="none"><circle cx="${x}" cy="${y}" r="${8 / zoom}" fill="var(--ch-blue-strong)" stroke="white" stroke-width="${2 / zoom}"/><circle cx="${x}" cy="${y}" r="${2.4 / zoom}" fill="white"/><title>Selected address · straight-line search</title>\
</g>`;
}
async function nearAddress(formId) {
    const value = document.querySelector('#' + formId + ' [name=q]')?.value.trim();
    if (!value || value.length < 3) {
        toast('Enter a full NYC street address with borough or ZIP.');
        return;
    }
    // Address choices and school details share one dialog: only the latest intent may render.
    const req = ++detailEpoch, screen = epoch;
    toast('Looking up address with NYC Planning…');
    const controller=new AbortController(), deadline=setTimeout(()=>controller.abort(),15000);
    try {
        const res = await fetch('/api/geocode', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ address: value, consent: true }),signal:controller.signal });
        if (!res.ok)
            throw Error('NYC GeoSearch unavailable; use ZIP or school name.');
        const d = await res.json();
        if (req !== detailEpoch || screen !== epoch)
            return;
        addressCandidates = d.candidates || [];
        if (!addressCandidates.length) {
            toast('No confirmed address match. Try a complete street address and borough.');
            return;
        }
        dialog.innerHTML = `<div class="drawer-head">\
<div>\
<h2 id="detail-title">Choose an address</h2>\
<p class="muted">NYC Planning GeoSearch · Search within 1 km, not walking distance.</p>\
</div>\
<button id="close" class="secondary" aria-label="Close address choices">×</button>\
</div>\
<div class="address-candidates">${addressCandidates.map((r, i) => `<button class="secondary" data-address-choice="${i}">${displayEsc(r.label)}</button>`).join('')}</div>`;
        if (!dialog.open)
            dialog.showModal();
    }
    catch (e) {
        if (req === detailEpoch && screen === epoch)
            toast('Address lookup unavailable. Try again or use a ZIP or school name.');
    } finally {clearTimeout(deadline);}
}
function chooseAddress(index) {
    const r = addressCandidates[index];
    if (!r)
        return;
    activeOrigin = r;
    const gradeValue = $('#search [name=grade]')?.value || $('#filters [name=grade]')?.value || '';
    filters = { lat: String(r.lat), lon: String(r.lon), radius: '1', grade: gradeValue };
    pageOffset = 0;
    addressCandidates = [];
    dialog.close();
    go('map');
}
function renderRelated() {
    return relatedRecords.map(s => {
        const [x, y] = project(s.lon, s.lat);
        return `<g class="related-marker" role="img" aria-label="${displayEsc(s.name)} - early childhood, not scored"><title>${displayEsc(s.name)} · 3-K / Pre-K only</title><rect x="${x - 5 / zoom}" y="${y - 5 / zoom}" width="${10 / zoom}" height="${10 / zoom}" fill="#fff" stroke="var(--ch-text-muted)" stroke-width="${2 / zoom}" transform="rotate(45 ${x} ${y})"/>\
</g>`;
    }).join('');
}
function renderLayer(x0, y0, w, h) {
    if (!layerGeometry || !mapLayer)
        return '';
    if (mapLayer === 'traffic_grid.geojson') {
        const shades = ['#278449', '#83b949', '#e0b43d', '#d87b2a', '#b62d38'];
        return `<g class="official-boundaries crash-grid" pointer-events="none">${layerGeometry.features.map(f => {
            const r = f.geometry.coordinates[0], a = project(...r[0]), b = project(...r[2]);
            if (Math.max(a[0], b[0]) < x0 || Math.min(a[0], b[0]) > x0 + w || Math.max(a[1], b[1]) < y0 || Math.min(a[1], b[1]) > y0 + h)
                return '';
            return `<path d="${ringPath(r)}" fill="${shades[f.properties.band]}" fill-opacity=".34" stroke="none"><title>${f.properties.crashes} reported geocoded crashes · 2023-25</title></path>`;
        }).join('')}</g>`;
    }
    return `<g class="official-boundaries" pointer-events="none">${polygons(layerGeometry).map(poly => `<path d="${poly.map(ringPath).join(' ')}" fill="var(--ch-text-muted-a12)" fill-rule="evenodd" stroke="var(--ch-text-muted)" stroke-opacity=".65" stroke-width="${1.1 / zoom}"/>`).join('')}</g>`;
}
async function setLayer(value) {
    const req = ++layerEpoch, e = epoch;
    layerRequest?.abort();
    const request = new AbortController(); layerRequest = request;
    mapLayer = value;
    layerGeometry = null;
    drawMap();
    const status = $('#layer-status'), legend = $('#grid-legend');
    if (legend)
        legend.hidden = value !== 'traffic_grid.geojson';
    if (!value) {
        if (status)
            status.textContent = '';
        return;
    }
    if (!Object.hasOwn(layerChoices, value))
        return;
    if (status)
        status.textContent = 'Loading geographic layer…';
    try {
        const data = await requestJSON('/assets/layers/' + value, request.signal);
        if (e !== epoch || req !== layerEpoch)
            return;
        if (data?.type !== 'FeatureCollection' || !Array.isArray(data.features))
            throw Error('Invalid geography');
        layerGeometry = data;
        drawMap();
        if (status)
            status.textContent = value === 'traffic_grid.geojson' ? 'Reported crashes, 2023-25 · counts only' : 'Official snapshot · historical zones not eligibility';
    }
    catch {
        if (e === epoch && req === layerEpoch) {
            // A failed render must not leave invalid geometry in subsequent redraws.
            layerGeometry = null;
            if (status) status.textContent = 'Boundary layer unavailable';
        }
    }
}
function zoomCluster(node) {
    const [x, y] = node.dataset.cluster.split(',').map(Number);
    pan = [x - 400, y - 400];
    zoom = Math.min(64, Math.max(zoom * 2, 3));
    drawMap();
}

// #endregion

