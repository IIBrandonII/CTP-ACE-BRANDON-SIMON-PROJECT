// #region 07 · EXPLORE MAP PAGE
// School result cards, heading, filters, map controls, guidance and search results.

// Applied filters stay visible even when advanced filters are collapsed.
function appliedFilters() {
    const names = { q: 'Search', grade: 'Grade', borough: 'Borough', district: 'District', minimum: 'Minimum score', stem: 'STEM', sector: 'School type', grade_range: 'Grade range' };
    const chips = Object.entries(names).filter(([key]) => filters[key] != null && String(filters[key]) !== '').map(([key, title]) => {
        const value = key === 'grade' ? grade(Number(filters[key])) : key === 'sector' ? sectorName({sector: filters[key]}) : filters[key];
        return `<button type="button" class="filter-chip" data-clear-filter="${key}" aria-label="Remove ${esc(title)} filter"><span>${esc(title)}: ${esc(value)}</span><svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="m4 4 8 8m0-8-8 8" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg></button>`;
    });
    if (filters.lat && filters.lon && filters.radius) chips.push('<button type="button" class="filter-chip" data-clear-filter="proximity" aria-label="Remove proximity filter">Nearby search <span aria-hidden="true">×</span></button>');
    return chips.length ? `<div class="applied-filters" role="group" aria-label="Applied filters">${chips.join('')}</div>` : '';
}
function listCard(s) {
    // Use the authoritative per-measure field; composite research remains restricted.
    const index = listIndex(s);
    const showIndex = realMode() && s.display_measure !== 'name' && (s.display_measure !== 'research' || mode === 'research');
    const indexLabel = s.display_measure === 'research' ? 'Research index' : s.display_measure === 'survey' ? 'Survey %' : 'Relative index';
    return `<article class="school" data-school-id="${esc(s.id)}">
<div class="school-identity"><div class="school-title"><button data-detail="${esc(s.id)}">${s.research_rank ? '#' + s.research_rank + ' · ' : s.rank ? '#' + s.rank + ' · ' : ''}${displayEsc(s.name)}</button></div>
<p class="muted">${label(s)}</p>${realMode() ? `<p class="school-address">${displayEsc(s.address || 'Address unavailable')} · ${esc(s.zip)}</p>` : ''}<p class="muted">${realMode() ? 'Source-linked records' : displayEsc(s.band) + ' · ' + s.coverage + '/6 indicators'}</p>${realMode() && s.program_mentions?.length ? `<p class="mention-line">${esc(s.program_mentions.slice(0, 3).join(' · '))} <small>directory mentions</small></p>` : ''}</div>
<div class="school-evidence">${realMode() ? `${showIndex ? `<div class="school-evidence-item"><span>${esc(indexLabel)}:</span> <b>${index == null ? 'N/A' : Number(index).toFixed(1)}</b></div>` : ''}<div class="school-evidence-item"><span>Evidence coverage:</span> <b>${coverage(s)}/6</b></div>` : score(s)}</div>
<div class="school-actions">${compareButton(s)}<button class="secondary small" data-detail="${esc(s.id)}">Details</button>${Number.isFinite(s.lat) && Number.isFinite(s.lon) ? `<button type="button" class="secondary small" data-locate-school="${esc(s.id)}">Show on map</button>` : ''}</div></article>`;
}
let restoreMapCamera = false, mapWorkspaceView = 'both', mapListRequest = null, suggestionRequest = null, suggestionTimer, mapPanelWidth = 28, layersExpanded = true;

function setupMapSuggestions(){
    const field=$('#filters [name=q]'), box=$('#map-suggestions'), status=$('#map-suggestion-status');
    if(!field||!box||!status)return;
    function dismiss(){
        clearTimeout(suggestionTimer);suggestionRequest?.abort();
        box.hidden=true;status.textContent='';
    }
    function announce(text){status.textContent=text;}
    function options(){return [...box.querySelectorAll('button[data-suggest-school]')];}
    field.addEventListener('input',()=>{
        dismiss();box.replaceChildren();
        const q=field.value.trim();if(q.length<3)return;
        suggestionTimer=setTimeout(async()=>{
            const controller=new AbortController();suggestionRequest=controller;
            try{
                const r=await api('schools?'+new URLSearchParams({q,limit:'5',sort:'name'}),controller.signal);
                if(controller.signal.aborted||!box.isConnected||field.value.trim()!==q)return;
                if(!r.schools?.length){box.innerHTML='<p>No matching suggestions. Apply filters to see full results.</p>';box.hidden=false;announce('No matching school suggestions.');return;}
                box.innerHTML=r.schools.map(s=>`<button type="button" data-suggest-school="${esc(s.id)}">${displayEsc(s.name)} · ${esc(s.borough)}</button>`).join('');box.hidden=false;
                announce(`${r.schools.length} school suggestions available. Press Down Arrow to review.`);
            }catch{if(!controller.signal.aborted&&box.isConnected){box.innerHTML='<p>Suggestions unavailable. Apply filters to search.</p>';box.hidden=false;announce('School suggestions unavailable.');}}
        },250);
    });
    box.addEventListener('click',e=>{const button=e.target.closest('[data-suggest-school]');if(button){dismiss();field.focus({preventScroll:true});detail(button.dataset.suggestSchool);}});
    field.addEventListener('keydown',e=>{
        if(e.key==='Escape'){dismiss();return;}
        if(e.key==='ArrowDown'&&!box.hidden&&options().length){e.preventDefault();options()[0].focus();}
    });
    box.addEventListener('keydown',e=>{
        const buttons=options(), index=buttons.indexOf(document.activeElement);
        if(e.key==='Escape'){e.preventDefault();dismiss();field.focus();return;}
        if(index<0||!['ArrowUp','ArrowDown'].includes(e.key))return;
        e.preventDefault();
        if(e.key==='ArrowUp'&&index===0)field.focus();
        else buttons[Math.max(0,Math.min(buttons.length-1,index+(e.key==='ArrowDown'?1:-1)))].focus();
    });
    // Close on focus leaving the entire input/suggestions region, not when moving between them.
    field.closest('.map-search-control').addEventListener('focusout',e=>{
        if(e.relatedTarget&&!field.closest('.map-search-control').contains(e.relatedTarget))dismiss();
        else if(!e.relatedTarget)setTimeout(()=>{if(box.isConnected&&!field.closest('.map-search-control').contains(document.activeElement))dismiss();},0);
    });
}

function currentMapBounds(){
    const svg=$('#map-svg');if(!svg)return null;
    const v=svg.viewBox.baseVal;
    const coord=(x,y)=>{const mx=origin[0]+(x-400)/2,my=origin[1]+(y-400)/2;return [Math.max(-180,Math.min(180,mx/world*360-180)),Math.max(-85.0511,Math.min(85.0511,Math.atan(Math.sinh(Math.PI*(1-2*my/world)))*180/Math.PI))];};
    const [west,north]=coord(v.x,v.y),[east,south]=coord(v.x+v.width,v.y+v.height);
    if(!(west<east&&south<north))return null;
    return [west,south,east,north].map(x=>x.toFixed(6)).join(',');
}
function applyViewportResults(){
    const button=$('#viewport-results');if(button)button.disabled=!$('#map-svg')||workspaceInList();
}
function workspaceInList(){return $('.workspace')?.dataset.mobileView==='list';}
function setExpandedWorkspace(enabled){
    const shell=$('#map-workspace-shell'),button=$('#expand-workspace');if(!shell||!button)return;
    shell.classList.toggle('map-workspace-expanded',enabled);button.setAttribute('aria-pressed',String(enabled));button.textContent=enabled?'Close expanded view':'Expand workspace';
    // The header remains available. Disable controls behind the workspace while expanded.
    for(let node=shell;node&&node!==main;node=node.parentElement){for(const peer of node.parentElement.children){if(peer!==node){if(enabled&&!peer.inert){peer.inert=true;peer.dataset.workspaceInert='true';}else if(!enabled&&peer.dataset.workspaceInert){peer.inert=false;delete peer.dataset.workspaceInert;}}}}
    const footer=document.querySelector('footer');if(footer){if(enabled&&!footer.inert){footer.inert=true;footer.dataset.workspaceInert='true';}else if(!enabled&&footer.dataset.workspaceInert){footer.inert=false;delete footer.dataset.workspaceInert;}}
    document.body.classList.toggle('workspace-open',enabled);
    if($('#map-svg'))requestAnimationFrame(()=>{if($('#map-svg'))drawMap();});
}
function closeExpandedWorkspace(){
    if($('#map-workspace-shell')?.classList.contains('map-workspace-expanded'))setExpandedWorkspace(false);
}
function mapScreen() {
    restoreMapCamera = previousPage !== 'map' && mapRecords.length > 0;
    main.innerHTML = `<section class="wrap map-page">\
<div class="map-stage editorial-heading">\
<div class="landing-screen"><div class="heading stage-heading landing-hero landing-map" style="--landing-image:url('/assets/landing-map.webp')">\
<div class="landing-copy">\
<div class="eyebrow">The city as your classroom</div>\
<h1>Explore maps.<span>New York City school evidence.</span>\
</h1>\
<p class="muted"><span class="landing-wide-copy">Find schools by name, ZIP or address. Filter by grade, borough or school type, explore source-linked neighborhood evidence, and build a shortlist. Confirm enrollment eligibility with official sources.</span><span class="landing-phone-copy">Find and filter NYC schools, review nearby evidence and build a shortlist. Confirm eligibility with official sources.</span></p>\
<div class="map-landing-actions"><a class="button" href="#filters" data-scroll="filters">Start exploring</a> <a class="button secondary" href="#compare">Compare selected schools</a></div>\
</div>\
</div>\
<section class="landing-summary" aria-label="Map workspace overview"><div>${homeIcon('school')}<div><strong>Find schools</strong> <span>Search and filter across all five boroughs.</span></div></div><div>${homeIcon('radius')}<div><strong>Explore local evidence</strong> <span>Study areas, school records and reporting coverage.</span></div></div><div>${homeIcon('compare')}<div><strong>Build a shortlist</strong> <span>Select up to four schools for comparison.</span></div></div></section>\
<section class="map-filter-panel" aria-labelledby="map-filter-title">\
<div class="map-filter-head">\
<h2 id="map-filter-title">Refine your search</h2>\
<span>Start with location or grade.</span>\
</div>\
<form class="filters" id="filters">\
<div class="map-search-control"><label>Search<input name="q" value="${esc(filters.q || '')}" maxlength="150" placeholder="School name, address or ZIP" aria-describedby="map-suggestion-hint" autocomplete="off">\
<span id="map-suggestion-hint" class="sr-only">Type at least three characters for school suggestions. Use Down Arrow to review suggestions and Escape to close.</span></label><span id="map-suggestion-status" class="sr-only" role="status"></span><div class="map-suggestions" id="map-suggestions" hidden aria-label="School suggestions"></div></div>\
<label>Entering grade<select name="grade">${grades(filters.grade ?? '')}</select>\
</label>\
<label>Borough<select name="borough">${opt('', 'All boroughs', filters.borough)}${['Bronx', 'Brooklyn', 'Manhattan', 'Queens', 'Staten Island'].map(v => opt(v, v, filters.borough)).join('')}</select>\
</label>\
<label>District<select name="district">${opt('', 'All districts', filters.district)}${Array.from({ length: 32 }, (_, i) => opt(i + 1, i + 1, filters.district)).join('')}</select>\
</label>\
<label ${realMode() ? 'hidden' : ''}>${realMode() ? 'Safety ranking' : 'Minimum score'}<select name="minimum" ${realMode() ? 'disabled aria-label="Safety rankings are not published"' : ''}>${opt('', realMode() ? 'Not approved' : 'Any score', filters.minimum)}${realMode() ? '' : [40, 55, 70, 85].map(v => opt(v, v + '+', filters.minimum)).join('')}</select>\
</label>\
<label>${realMode() ? 'STEM directory mention' : 'STEM program'}<select name="stem">${opt('', 'Any program', filters.stem)}${programs.map(p => opt(p, p, filters.stem)).join('')}</select>\
</label>${realMode() ? `<label>School type<select name="sector">${opt('', 'All types', filters.sector)}${['public', 'charter', 'private'].map(v => opt(v, sectorName({ sector: v }), filters.sector)).join('')}</select>\
</label>\
<label>Sort by<select name="sort">${opt('name', 'School name (A-Z)', filters.sort || (mode === 'research' ? 'research' : 'name'))}${measureOptions().map(([v, l]) => opt(v, l, filters.sort || (mode === 'research' ? 'research' : 'name'))).join('')}</select>\
</label>` : ''}<label>School grade range<select name="grade_range">${opt('', 'Any range', filters.grade_range)}${(realMode() ? ['0-5', '0-6', '0-8', '0-12', '5-8', '6-8', '6-9', '6-12'] : ['0-5', '0-6', '0-8', '6-8']).map(v => opt(v, v.replace(/^0-/, 'K-'), filters.grade_range)).join('')}</select>\
</label>\
<div class="filter-actions">\
<button>Apply filters</button>\
<button type="button" class="secondary" id="reset">Reset</button>\
</div>${realMode() ? `<button type="button" class="secondary map-more-filters" id="map-more-filters" aria-expanded="${Boolean(homeStemFocus || filters.district || filters.stem || filters.grade_range || (filters.sort && filters.sort !== (mode === 'research' ? 'research' : 'name')))}">${(homeStemFocus || filters.district || filters.stem || filters.grade_range || (filters.sort && filters.sort !== (mode === 'research' ? 'research' : 'name'))) ? 'Fewer filters' : 'More filters'}</button>` : ''}</form>${realMode() ? `<div class="address-action map-address-action">\
<button class="secondary small" type="button" data-near-address="filters">Search near an address</button>${filters.lat && activeOrigin ? `<span>Within 1 km of ${displayEsc(activeOrigin.label)} · straight-line distance</span>` : `<span>Address lookup sends the entered address to NYC Planning.</span>`}</div>` : ''}</section>\
</div><div id="map-workspace-shell"><div class="map-workspace-toolbar"><div class="map-view-switch" role="group" aria-label="Workspace view"><button type="button" data-map-view="both" aria-pressed="true">Both</button><button type="button" data-map-view="map" aria-pressed="false">Map</button><button type="button" data-map-view="list" aria-pressed="false">List</button></div><div class="map-workspace-tools"><button type="button" class="secondary small" id="expand-workspace" aria-pressed="false">Expand workspace</button><button type="button" class="secondary small" id="viewport-results">Search this map area</button><button type="button" class="secondary small" id="clear-map-area" ${filters.bbox?'':'hidden'}>Clear area</button><button type="button" class="secondary small" id="share-map-view" ${mode==='evidence'&&/^https?:$/.test(location.protocol)?'':'hidden'}>Share filters</button></div><label class="map-panel-resize">Results width <input id="results-width" type="range" min="25" max="45" value="${mapPanelWidth}" aria-label="Results panel width percentage"></label><a href="#compare" class="map-shortlist-link"><span id="map-shortlist-count" aria-live="polite">${chosen.length} of 4 selected</span> · Compare</a></div>\
<div class="workspace" data-mobile-view="${mapWorkspaceView}" style="--results-width:${mapPanelWidth}%">\
<section class="results" aria-label="School results" tabindex="0" id="results" aria-live="polite">\
<p class="notice">Loading schools…</p>\
</section>\
<section class="mapbox" aria-label="Interactive geographic overview">\
<div class="map-label">\
<b>${/^\d{5}$/.test(String(filters.q || '').trim()) ? 'ZIP ' + esc(filters.q.trim()) : 'New York City'}</b><br>\
<span id="basemap-status" role="status">${streetEnabled ? 'Loading street map…' : 'Offline location preview'}</span>\
</div>\
<div id="map" tabindex="0" aria-label="Map: arrow keys to pan, plus or minus to zoom">\
</div>\
<div class="map-tools">\
<button id="zin" aria-label="Zoom in">Zoom in</button>\
<button id="zout" aria-label="Zoom out">Zoom out</button>\
<button id="center" aria-label="Reset map">Reset map</button>\
<button id="fit" aria-label="Fit matching schools">Fit schools</button>\
<button id="buffers" aria-pressed="${showBuffers}" aria-label="Toggle 200 meter buffers">200 m</button>\
</div>${realMode() ? `<details class="map-layer-manager" ${layersExpanded?'open':''}><summary>Map layers and evidence</summary><div class="layer-control">\
<label for="layer-select">Map layer</label>\
<select id="layer-select">${opt('', 'Street map only', mapLayer)}${Object.entries(layerChoices).map(([v, l]) => opt(v, l, mapLayer)).join('')}</select>\
<label for="measure-select">Evidence</label>\
<select id="measure-select">${opt('', 'School locations (no index)', mapMeasure)}${measureOptions().map(([v, l]) => opt(v, l, mapMeasure)).join('')}</select>\
<small id="layer-status" role="status">\
</small>\
</div></details>` : ''}<div class="map-credit">\
<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors</a> · <a href="https://www.openstreetmap.org/#map=11/40.71/-73.97" target="_blank" rel="noopener noreferrer">Open full map</a>\
</div>\
<div class="legend">${realMode() ? '<span id="measure-legend">' + indexLegend() + '</span> <span id="grid-legend" hidden>Crash cells: green 1-4 · yellow-green 5-14 · yellow 15-29 · orange 30-59 · red 60+ (2023-25; no exposure adjustment).</span>' : bands.map(b => `<span><i class="dot" style="background:${b[1]}"></i>${esc(b[2])}</span>`).join('') + '<span><i class="dot" style="background:#666"></i>Insufficient data</span>'}</div>\
</section>\
</div></div>\
<div class="scene-facts" aria-label="Discovery scope">\
<div><strong>${catalogTotal.toLocaleString()}</strong> <span>${realMode() ? 'School records in the evidence snapshot' : 'School records in this mode'}</span></div>\
<div><strong>5</strong> <span>NYC boroughs</span></div>\
<div><strong>200 m</strong> <span>Traffic study radius · not walking distance</span></div>\
</div>\
</div>\
<details class="map-notes">\
<summary>Geographic layers and limitations</summary>\
<p>200-meter buffers are approximate screening buffers, not route distances. Markers remain at their coordinates; zoom in to separate nearby schools. The street basemap is supplied by OpenStreetMap when available. Street tiles are requested directly from OpenStreetMap; only the visible map area is requested, not school search text. Map coverage and availability depend on the provider. ${realMode() ? 'District, ZIP, historical attendance-zone and neighborhood polygons are available. Private-sector citywide coverage is incomplete; schools without reconciled map points are not mapped. Switch the evidence selector to see aggregated school observations. Cluster numbers are counts of schools, not metric values. Zoom to separate. The crash-density grid shows reported geocoded events in approximately 250 m cells. Blank cells are not scored; colored cells are not exposure-adjusted risk predictions. No individual collision locations are served.' : 'District, ZIP, attendance-zone, neighborhood, traffic and environmental layers require verified imports.'} Offline preview is not a street map.</p>\
</details>\
<section class="map-guide" aria-label="Reading the map">\
<div class="map-guide-intro"><div class="eyebrow">Geography is context</div><h2>Read the map with confidence.</h2><p>Use locations to find possibilities, and observations to ask better questions.</p></div>\
<article class="feature">\
<div class="eyebrow">Location</div>\
<h3>Start with where you live</h3>\
<p>ZIP search uses the school's listed postal code. Address search covers a one-kilometer straight-line radius. Confirm school zones and travel routes separately.</p>\
</article>\
<article class="feature">\
<div class="eyebrow">Evidence</div>\
<h3>Understand the map</h3>\
<p>Marker colors show relative indices, not predicted safety. Clusters count schools; the crash layer counts reported events with usable locations.</p>\
</article>\
<article class="feature">\
<div class="eyebrow">Next step</div>\
<h3>Build your shortlist</h3>\
<p>Open a school to read its records. Add options to Compare Schools, then confirm admission, travel and programs with official school sources.</p>\
<a href="#method">Review methodology</a>\
</article>\
</section>\
</section>`;
    const workspace = $('.workspace');
    setupMapSuggestions();
    $('#results-width').addEventListener('input',e=>{mapPanelWidth=Number(e.target.value);workspace.style.setProperty('--results-width',mapPanelWidth+'%');if($('#map-svg'))drawMap();});
    $('.map-layer-manager')?.addEventListener('toggle',e=>{layersExpanded=e.target.open;if($('#map-svg'))drawMap();});
    const expand = $('#expand-workspace'), shell=$('#map-workspace-shell'), viewport=$('#viewport-results');
    expand.addEventListener('click',()=>setExpandedWorkspace(expand.getAttribute('aria-pressed')!=='true'));
    shell.addEventListener('keydown',e=>{if(e.key==='Escape'&&shell.classList.contains('map-workspace-expanded')&&!dialog.open){setExpandedWorkspace(false);expand.focus();}});
    viewport.addEventListener('click',()=>{const bbox=currentMapBounds();if(!bbox)return;filters.bbox=bbox;pageOffset=0;restoreMapCamera=true;$('#clear-map-area').hidden=false;loadSchools();});
    $('#clear-map-area').addEventListener('click',()=>{delete filters.bbox;pageOffset=0;$('#clear-map-area').hidden=true;loadSchools();});
    $('#share-map-view').addEventListener('click',()=>{
        const params=new URLSearchParams();for(const key of ['borough','sector','grade'])if(filters[key])params.set(key,filters[key]);if(mapMeasure&&mapMeasure!=='research')params.set('measure',mapMeasure);if(mapLayer)params.set('layer',mapLayer);
        const url=new URL(location.href);url.pathname='/';url.search='';url.hash='map/view/'+params.toString();
        const existing=$('#map-share-panel');if(existing)existing.remove();
        const panel=document.createElement('div');panel.id='map-share-panel';panel.className='notice';panel.innerHTML='<p>Share public filters and the active evidence layer. Searches, addresses, coordinates and school selections are excluded.</p><label>Shareable map link<input type="url" readonly></label><button type="button" class="secondary small">Copy link</button><span role="status"></span>';
        shell.querySelector('.map-workspace-toolbar').after(panel);const input=panel.querySelector('input');input.value=url.href;input.focus();input.select();panel.querySelector('button').onclick=async()=>{try{await navigator.clipboard.writeText(input.value);panel.querySelector('[role=status]').textContent=' Link copied.';}catch{input.focus();input.select();panel.querySelector('[role=status]').textContent=' Copy the selected link manually.';}};
    });
    document.querySelectorAll('[data-map-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mapView===mapWorkspaceView)));

    workspace.addEventListener('click', event => {
        const locate = event.target.closest('[data-locate-school]');
        if (!locate) return;
        const school = [...all, ...mapRecords].find(record => record.id === locate.dataset.locateSchool);
        if (!school || !Number.isFinite(school.lat) || !Number.isFinite(school.lon)) return;
        if (workspace.dataset.mobileView === 'list') $('[data-map-view="map"]')?.click();
        focusMapSchool(school.id);
        const [x,y] = project(school.lon, school.lat);
        zoom = Math.max(zoom,12); pan = [x-400,y-400]; drawMap();
        $('#map')?.scrollIntoView({block:'center',behavior:reduced()?'instant':'smooth'});
        $('#map')?.focus({preventScroll:true});
    });
    document.querySelectorAll('[data-map-view]').forEach(button => button.addEventListener('click', () => {
        workspace.dataset.mobileView = mapWorkspaceView = button.dataset.mapView;
        applyViewportResults();
        document.querySelectorAll('[data-map-view]').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
        if (button.dataset.mapView !== 'list' && $('#map-svg')) requestAnimationFrame(drawMap);
    }));
    const more = $('#map-more-filters');
    if (more) {
        const extra = ['district', 'stem', 'sort', 'grade_range'];
        const ids = extra.map(name => {
            const label = $(`#filters [name="${name}"]`)?.closest('label');
            if (!label)
                return null;
            label.classList.add('map-extra-filter');
            label.id = 'map-filter-' + name;
            return label.id;
        }).filter(Boolean);
        more.setAttribute('aria-controls', ids.join(' '));
        more.addEventListener('click', () => {
            const open = more.getAttribute('aria-expanded') !== 'true';
            more.setAttribute('aria-expanded', String(open));
            more.textContent = open ? 'Fewer filters' : 'More filters';
            if ($('#map-svg'))
                drawMap();
        });
    }
    loadSchools();
}
async function loadSchools() {
    const e = epoch, req = ++requestEpoch;
    mapListRequest?.abort(); const request=new AbortController();mapListRequest=request;
    try {
        const params = new URLSearchParams(Object.entries(filters).filter(([, v]) => v !== ''));
        params.set('limit', String(pageSize));
        params.set('offset', String(pageOffset));
        if (realMode())
            params.set('map_points', 'true');
        const res = await api('schools?' + params,request.signal);
        if (e !== epoch || req !== requestEpoch || !$('#results'))
            return;
        all = res.schools;
        mapRecords = realMode() ? (res.map_points || all) : [];
        if (realMode() && res.sort && !restoreMapCamera) {
            mapMeasure = res.sort === 'name' ? '' : res.sort;
            $('#measure-select').value = mapMeasure;
        }
        const related = res.related || [];
        relatedRecords = related;
        const unmapped = res.unmapped || [];
        zipGeometry = null;
        const zip = String(filters.q || '').trim();
        if (realMode() && /^\d{5}$/.test(zip)) {
            try {
                const d = await requestJSON('/assets/layers/zip_code_boundaries.geojson',request.signal);
                if (e !== epoch || req !== requestEpoch)
                    return;
                zipGeometry = { features: d.features.filter(f => f.properties?.zip === zip) };
            }
            catch { }
        }
        if (e !== epoch || req !== requestEpoch)
            return;
        const title = $('.map-label b');
        if (title)
            title.textContent = /^\d{5}$/.test(zip) ? 'ZIP ' + zip : 'New York City';
        $('#results').innerHTML = `<div class="listhead">\
<b>${res.total.toLocaleString()} matching ${res.total === 1 ? 'school' : 'schools'}</b><p class="muted result-range">${filters.bbox?'Filtered to selected map area · ':''}${all.length ? `Showing ${(pageOffset + 1).toLocaleString()}-${(pageOffset + all.length).toLocaleString()} of ${res.total.toLocaleString()}.` : 'No results to display.'}</p><div class="muted">${realMode() ? `<span class="map-sector-summary">${(res.sector_counts?.public || 0).toLocaleString()} public · ${(res.sector_counts?.charter || 0).toLocaleString()} charter · ${(res.sector_counts?.private || 0).toLocaleString()} private</span> <span class="map-sort-summary">${res.sort === 'name' ? 'Alphabetical' : res.sort === 'research' ? 'Exploratory index, highest first; missing values last' : res.sort === 'survey' ? 'Descending reported guardian agreement percentage (not school quality)' : 'Descending observed-measure index (not school quality)'}</span> <span class="map-evidence-caution">Private-school coverage is incomplete. No public safety ranking is approved.</span>` : 'Sorted by score within your results; unscored records appear last. The map shows the current page of results.'}</div>
${appliedFilters()}</div>${all.length ? all.map(listCard).join('') : '<p class="notice">No matching records. Change filters or check data availability.</p>'}${unmapped.length ? `<section class="related-list">\
<h3>${unmapped.length} additional catalog ${unmapped.length === 1 ? 'record' : 'records'} - map point pending</h3>\
<details>\
<summary>Review schools without reconciled coordinates</summary>${unmapped.map(r => `<article>\
<b>${displayEsc(r.name)}</b>\
<p>${esc(sectorName(r))} · ${displayEsc(r.grade_label)} · ${displayEsc(r.address)} · ${esc(r.zip)}</p>\
<p>${displayEsc(r.note)}</p>\
<a href="${safeLink(r.source)}" target="_blank" rel="noopener noreferrer">Source</a>\
</article>`).join('')}</details>\
</section>` : ''}${related.length ? `<section class="related-list">\
<h3>Related early-childhood option</h3>${related.map(r => `<article>\
<b>${displayEsc(r.name)}</b>\
<p>${displayEsc(r.address)} · ${displayEsc(r.grade_label)}</p>\
<p>${displayEsc(r.note)}</p>\
<a href="${safeLink(r.source)}" target="_blank" rel="noopener noreferrer">Official record</a>\
</article>`).join('')}</section>` : ''}${res.total > pageSize ? `<div class="pagination">\
<button id="prev-results" ${pageOffset === 0 ? 'disabled' : ''}>Previous</button>\
<button id="next-results" ${pageOffset + all.length >= res.total ? 'disabled' : ''}>Next</button>\
</div>` : ''}`;
        if (restoreMapCamera) { restoreMapCamera = false; drawMap(); }
        else if ((activeOrigin && filters.lat) || (plotted().length && (plotted().length <= 40 || (realMode() && (filters.q || filters.borough || filters.district || filters.radius)))))
            fitResults();
        else {
            zoom = 1;
            pan = [0, 0];
            drawMap();
        }
        if (realMode() && mapLayer && !layerGeometry)
            setLayer(mapLayer);
        if (realMode() && $('#grid-legend'))
            $('#grid-legend').hidden = mapLayer !== 'traffic_grid.geojson';
        enhance();
    }
    catch (err) {
        if (!request.signal.aborted && e === epoch && req === requestEpoch && $('#results')) {
            all = [];
            mapRecords = [];
            relatedRecords = [];
            zipGeometry = null;
            drawMap();
            $('#results').innerHTML = '<p class="notice" role="alert">Unable to load schools. <button id="retry">Retry</button></p>';
        }
    }
}

// #endregion

