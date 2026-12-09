let lastRenderedProfileHash = null;
function render({ preserveScroll = false } = {}) {
    const savedScroll = window.scrollY;
    closeExpandedWorkspace();
    homeMapObserver?.disconnect();
    mapListRequest?.abort();
    layerRequest?.abort();
    suggestionRequest?.abort();
    clearTimeout(suggestionTimer);
    main.getAnimations().forEach(a => a.cancel());
    epoch++;
    detailEpoch++;
    if (dialog.open) {
        dialog.close();
    }
    let [p, section] = (location.hash.slice(1) || ({'/explore':'map','/compare':'compare','/methodology':'method'}[location.pathname] || 'home')).split('/');
    if (!routes.includes(p))
        p = 'home';
    if (p === 'map' && section === 'view' && mode === 'evidence') {
        const params=new URLSearchParams(location.hash.split('/').slice(2).join('/'));filters={};activeOrigin=null;pageOffset=0;
        if(['Bronx','Brooklyn','Manhattan','Queens','Staten Island'].includes(params.get('borough')))filters.borough=params.get('borough');
        if(['public','charter','private'].includes(params.get('sector')))filters.sector=params.get('sector');
        if(/^[0-8]$/.test(params.get('grade')||''))filters.grade=params.get('grade');
        mapMeasure=measureOptions().some(([v])=>v===params.get('measure'))?params.get('measure'):'';filters.sort=mapMeasure||'name';
        mapLayer=Object.hasOwn(layerChoices,params.get('layer'))?params.get('layer'):'';layerGeometry=null;mapWorkspaceView='both';
    }
    if (p === 'map' && section === 'measure') { const key = location.hash.split('/')[2]; if (measureOptions().some(([v]) => v === key)) { mapMeasure = key; filters = {...filters, sort:key}; } }
    if (previousPage === 'compare')
        filmstripObserver?.disconnect();
    if (p === 'compare' && previousPage !== p)
        filmstripOffset = 0;
    document.querySelectorAll('header nav a,.mobile-dock a,footer nav a').forEach(a => a.getAttribute('href') === '#' + p ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
    ({ home, map: mapScreen, compare: compareScreen, method: methodology }[p])();
    if (mode === 'demo')
        main.insertAdjacentHTML('afterbegin', '<p class="demo-disclosure">Demonstration only: fictional school records and scores. Not for admissions decisions.</p>');
    const changed = p !== previousPage;
    previousPage = p;
    main.dataset.page = p;
    if (pageScenes[p]) main.style.setProperty('--page-photo', `url('${pageScenes[p]}')`);
    else main.style.removeProperty('--page-photo');
    const description = {home:'Explore NYC school records and prepare informed questions.',map:'Find schools by location, grade and available evidence.',compare:'Compare two to four schools without unsupported rankings.',method:'Review research measures, source records, limitations and the team.'}[p];
    if (description) document.querySelector('meta[name=description]')?.setAttribute('content', description);
    document.title = ({ home: 'Home', map: 'Explore Maps', compare: 'Compare Schools', method: 'Methodology & Sources' }[p]) + ' | Scholytics';
    window.scrollTo({ top: preserveScroll && !changed ? savedScroll : 0, behavior: 'instant' });
    if (changed)
        motion(main, [{ opacity: .88 }, { opacity: 1 }], { duration: 220, easing: 'ease-out' });
    // No delayed text reveal; immediate readable interaction.
    if (p === 'compare' && section === 'shared') showSharedComparison(location.hash);
    const profileHash = p === 'map' && section === 'school' ? location.hash : null;
    if (profileHash && profileHash !== lastRenderedProfileHash) {
        const id = publicProfileId(profileHash);
        if (mode === 'evidence' && id) detail(id);
        else toast('Invalid school profile link, or evidence mode required.');
    }
    lastRenderedProfileHash = profileHash;
    if (section && p === 'method') {
        const destination = document.getElementById(section);
        if (destination && main.contains(destination)) {
            if (destination.tagName === 'DETAILS') destination.open = true;
            destination.tabIndex = -1;
            destination.focus({ preventScroll: true });
            // About subsections are complete pages, not in-page anchors.
            if (p === 'method') destination.scrollIntoView({ block: 'start', behavior: 'instant' });
        }
    }
    if (homeStemFocus) {
        homeStemFocus = false;
        if (p === 'map')
            $('#filters [name=stem]')?.focus();
    }
}
document.addEventListener('submit', e => {
    if (e.target.id === 'picker-form') {
        e.preventDefault();
        loadPicker(new FormData(e.target).get('picker-q') || '');
        const results = $('#picker-results');
        results?.focus({preventScroll:true});
        $('#picker-search')?.scrollIntoView({block:'start',behavior:reduced()?'instant':'smooth'});
        return;
    }
    if (!['search', 'filters'].includes(e.target.id))
        return;
    e.preventDefault();
    const next = Object.fromEntries(new FormData(e.target));
    if (e.target.id === 'filters' && activeOrigin && filters.lat && !next.q) {
        Object.assign(next, { lat: filters.lat, lon: filters.lon, radius: filters.radius });
    }
    else
        activeOrigin = null;
    const proximity = [next.lat, next.lon, next.radius].filter(v => v !== undefined && v !== '');
    if (proximity.length !== 0 && proximity.length !== 3) {
        toast('Enter latitude, longitude and radius together.');
        return;
    }
    if(e.target.id==='filters'&&filters.bbox)next.bbox=filters.bbox;
    filters = next;
    pageOffset = 0;
    if (e.target.id === 'search')
        go('map');
    else
        render({ preserveScroll: true });
});
document.addEventListener('click', e => {
    if (e.target.closest('.skip')) {
        e.preventDefault();
        main.focus();
        main.scrollIntoView();
        return;
    }
    let b = e.target.closest('button,[data-detail],[data-featured],[data-scroll],[data-cluster],#compare-link,[data-home-stem]');
    if (!b)
        return;
    if (b.dataset.clearFilter && main.dataset.page === 'map') {
        const key = b.dataset.clearFilter;
        if (key === 'proximity') {
            for (const part of ['lat', 'lon', 'radius']) delete filters[part];
            activeOrigin = null;
        } else if (['q','grade','borough','district','minimum','stem','sector','grade_range'].includes(key)) {
            delete filters[key];
        }
        pageOffset = 0;
        render({ preserveScroll: true });
        $('#filters input')?.focus({preventScroll:true});
        return;
    }
    if (b.hasAttribute('data-export-compass')) {
        if (realMode() && currentDetailSchool && $('#compass-feedback')) exportCompass(currentDetailSchool);
        return;
    }
    if (b.id === 'highlight-differences') {
        const enabled = b.getAttribute('aria-pressed') !== 'true';
        b.setAttribute('aria-pressed', String(enabled));
        b.textContent = enabled ? 'Hide highlights' : 'Highlight differences';
        document.querySelectorAll('#comparison tbody tr:not(.section)').forEach(row => {
            const cells = [...row.querySelectorAll('td')];
            const differs = cells.length > 1 && new Set(cells.map(cell => cell.textContent.replace(/\s+/g, ' ').trim())).size > 1;
            row.classList.toggle('studio-difference', enabled && differs);
        });
        toast(enabled ? 'Different displayed values highlighted, not a recommendation.' : 'Difference highlights cleared.');
        return;
    }
    if (b.id === 'clear-shortlist') {
        if (chosen.length && window.confirm('Clear all saved school selections on this browser?')) { chosen=[]; persistShortlist(); updateCount(); render({ preserveScroll: true }); }
        return;
    }
    if (b.id === 'export-comparison') {
        exportComparison();
        return;
    }
    if (b.dataset.parentStart && main.dataset.page === 'home') {
        const field = $(`#search [name="${b.dataset.parentStart}"]`);
        if (field) {
            field.focus({ preventScroll: true });
            $('#search').scrollIntoView({ block: 'center', behavior: reduced() ? 'instant' : 'smooth' });
        }
        return;
    }
    if (b.dataset.homeSector && main.dataset.page === 'home' && realMode()) {
        activeOrigin = null;
        pageOffset = 0;
        filters = { sector: b.dataset.homeSector };
        go('map');
        return;
    }
    if (b.hasAttribute('data-home-stem') && main.dataset.page === 'home') {
        e.preventDefault();
        activeOrigin = null;
        pageOffset = 0;
        filters = {};
        homeStemFocus = true;
        go('map');
        return;
    }
    if (b.hasAttribute('data-open-picker')) {
        const catalog = $('#picker-search'), input = $('#picker-form input');
        if (catalog && input) {
            catalog.open = true;
            input.focus();
            input.select();
        }
        return;
    }
    if (b.dataset.nearAddress) {
        e.preventDefault();
        nearAddress(b.dataset.nearAddress);
        return;
    }
    if (b.dataset.addressChoice !== undefined) {
        chooseAddress(Number(b.dataset.addressChoice));
        return;
    }
    if (b.dataset.cluster) {
        zoomCluster(b);
        return;
    }
    if (b.dataset.picker) {
        const before = chosen.join(',');
        add(b.dataset.picker);
        if (before !== chosen.join(',')) {
            const y = window.scrollY;
            filmstripOffset = $('#picker-results')?.scrollLeft || 0;
            pickerFocus = b.dataset.picker;
            render();
            $('#picker-search').open = true;
            window.scrollTo({ top: y, behavior: 'instant' });
        }
        return;
    }
    if (b.dataset.scroll) {
        e.preventDefault();
        const target = document.getElementById(b.dataset.scroll);
        if (target) {
            if (target.tagName === 'DETAILS') target.open = true;
            const destination = target.matches('form') ? (target.querySelector('input:not([type=hidden]),select,button') || target) : target.tagName === 'DETAILS' ? (target.querySelector('summary') || target) : target;
            if (!destination.matches('input,select,button,a[href],summary,[tabindex]')) destination.tabIndex = -1;
            destination.focus({preventScroll:true});
            target.scrollIntoView({ behavior: reduced() ? 'instant' : 'smooth' });
        }
        return;
    }
    if (b.dataset.detail) {
        if (main.dataset.page === 'map') focusMapSchool(b.dataset.detail);
        detail(b.dataset.detail);
        return;
    }
    if (b.dataset.add) {
        add(b.dataset.add);
        return;
    }
    if (b.dataset.remove) {
        add(b.dataset.remove);
        render({ preserveScroll: true });
        return;
    }
    if (b.dataset.homeBorough) {
        homePreview(b.dataset.homeBorough);
        return;
    }
    if (b.dataset.featured) {
        activeOrigin = null;
        filters = { q: b.dataset.featured };
        pageOffset = 0;
        go('map');
        return;
    }
    if (b.dataset.quick) {
        activeOrigin = null;
        pageOffset = 0;
        filters = { q: b.dataset.quick };
        go('map');
        return;
    }
    if (b.dataset.district) {
        activeOrigin = null;
        pageOffset = 0;
        filters = { district: b.dataset.district };
        go('map');
        return;
    }
    if (b.dataset.stem) {
        activeOrigin = null;
        pageOffset = 0;
        filters = { stem: b.dataset.stem };
        go('map');
        return;
    }
    if (b.dataset.high) {
        pageOffset = 0;
        filters = { minimum: '85' };
        go('map');
        return;
    }
    switch (b.id) {
        case 'close':
            closeDrawer();
            break;
        case 'compare-link':
            dialog.close();
            break;
        case 'reset':
            activeOrigin = null;
            filters = {};
            pageOffset = 0;
            render({ preserveScroll: true });
            break;
        case 'prev-results':
            pageOffset = Math.max(0, pageOffset - pageSize);
            loadSchools();
            break;
        case 'next-results':
            pageOffset += pageSize;
            loadSchools();
            break;
        case 'retry':
            loadSchools();
            break;
        case 'zin':
            zoom = Math.min(zoom * 1.6, 64);
            drawMap();
            break;
        case 'zout':
            zoom = Math.max(zoom / 1.6, 1);
            drawMap();
            break;
        case 'fit':
            fitResults();
            break;
        case 'center':
            zoom = 1;
            pan = [0, 0];
            drawMap();
            break;
        case 'buffers':
            showBuffers = !showBuffers;
            b.setAttribute('aria-pressed', showBuffers);
            drawMap();
            break;
    }
});
document.addEventListener('keydown', e => {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('g[data-detail],g[data-featured],g[data-cluster]')) {
        e.preventDefault();
        if (e.target.dataset.cluster)
            zoomCluster(e.target);
        else if (e.target.dataset.featured)
            e.target.dispatchEvent(new MouseEvent('click', { bubbles: true }));
        else
            detail(e.target.dataset.detail);
    }
});
window.addEventListener('hashchange', () => {
    if (mode !== 'unknown' && location.hash !== '#main')
        render();
});
function closeDrawer() {
    if (!dialog.open)
        return;
    const token = ++detailEpoch;
    if (reduced() || !dialog.animate) {
        dialog.close();
        return;
    }
    const anim = dialog.animate([{ transform: 'translateX(0)' }, { transform: 'translateX(100%)' }], { duration: 240, easing: 'cubic-bezier(.4,0,.8,.3)' });
    anim.finished.then(() => {
        if (token === detailEpoch && dialog.open)
            dialog.close();
    }).catch(() => { });
}
dialog.addEventListener('cancel', e => {
    e.preventDefault();
    closeDrawer();
});
dialog.addEventListener('close', () => detailEpoch++);
document.addEventListener('change', e => {
    if (e.target.id === 'differences-only') {
        const enabled=e.target.checked;
        document.querySelectorAll('#comparison tbody tr:not(.section)').forEach(row=>{ const cells=[...row.querySelectorAll('td')]; row.hidden=enabled && new Set(cells.map(cell=>cell.textContent.replace(/\s+/g,' ').trim())).size<2; });
        return;
    }
    if (e.target.id === 'layer-select')
        setLayer(e.target.value);
    if (e.target.id === 'measure-select') {
        mapMeasure = e.target.value;
        if (mapMeasure) {
            filters.sort = mapMeasure;
            pageOffset = 0;
            const sort = $('#filters [name=sort]');
            if (sort)
                sort.value = mapMeasure;
            loadSchools();
        }
        else {
            filters.sort = 'name';
            pageOffset = 0;
            const sort = $('#filters [name=sort]');
            if (sort) sort.value = 'name';
            loadSchools();
        }
    }
});
function updateCalculator() {
    const inputs = [...document.querySelectorAll('#calculator [data-weight]')];
    if (!inputs.length) return;
    let total = 0;
    inputs.forEach((input, i) => {
        const value = Number(input.value), weight = Number(input.dataset.weight), points = value * weight / 100;
        input.nextElementSibling.value = input.value;
        input.style.setProperty('--range-fill', value + '%');
        const bar = $(`[data-contribution-bar="${i}"]`), label = $(`[data-contribution-value="${i}"]`);
        if (bar) bar.style.width = value + '%';
        if (label) label.textContent = points.toFixed(1) + ' / ' + weight;
        total += points;
    });
    $('#calc-score').textContent = total.toFixed(1) + ' / 100';
}
function updateSourceFilter() {
    const field = $('#source-query'), status = $('#source-match-count');
    if (!field || !status) return;
    const query = field.value.trim().toLocaleLowerCase();
    const records = [...document.querySelectorAll('#sources .source')];
    let shown = 0;
    for (const record of records) {
        record.hidden = !record.textContent.toLocaleLowerCase().includes(query);
        if (!record.hidden) shown++;
    }
    status.textContent = `${shown} of ${records.length} publisher records` + (shown ? '' : ' · No matching sources. Try a different term.');
}
document.addEventListener('input', e => {
    if (e.target.matches('#calculator [data-weight]')) updateCalculator();
    if (e.target.id === 'source-query') updateSourceFilter();
});
document.addEventListener('click', e => {
    if (e.target.closest('#calculator-reset')) {
        document.querySelectorAll('#calculator [data-weight]').forEach(input => input.value = '80');
        updateCalculator();
    }
});
document.addEventListener('keydown', e => {
    if (e.key === '/' && !e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey && !dialog.open && !e.target.closest('input,textarea,select,[contenteditable],#map')) {
        const field = $('#search input') || $('#filters input') || $('#picker-form input');
        if (field) { e.preventDefault(); field.focus(); return; }
    }
    if (e.target.id !== 'map')
        return;
    const delta = 45 / zoom;
    const d = { ArrowLeft: [-delta, 0], ArrowRight: [delta, 0], ArrowUp: [0, -delta], ArrowDown: [0, delta] }[e.key];
    if (d) {
        e.preventDefault();
        pan = pan.map((v, i) => Math.max(-1000, Math.min(1000, v + d[i])));
        drawMap();
    }
    else if (['+', '=', '-'].includes(e.key)) {
        e.preventDefault();
        zoom = Math.max(1, Math.min(64, zoom * (e.key === '-' ? 1 / 1.4 : 1.4)));
        drawMap();
    }
});
let mapResize;
window.addEventListener('resize', () => {
    clearTimeout(mapResize);
    mapResize = setTimeout(() => {
        if ($('#map-svg'))
            drawMap();
        if ($('#home-map-preview') && previewState && $('#home-map-preview').querySelector('svg'))
            boroughMap(previewState.borough, previewState.schools, previewState.showStreets);
    }, 160);
}, { passive: true });

// #endregion

