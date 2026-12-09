// #region 14 · APPLICATION STARTUP & SHARED FINISHING BEHAVIOR
// Load application mode and data, render the initial page, measure the header and animate controls.

async function startApplication(event) {
    main.innerHTML='<div class="wrap service-state"><p role="status">Connecting to the school catalog…</p></div>';
    try {
        let h = await api('health');
        if (!['demo','live','research','evidence'].includes(h.mode) || !Number.isInteger(h.schools) || h.schools<0) throw Error('Invalid catalog response');
        mode = h.mode;
        catalogTotal = h.schools;
        if (realMode()) {
            pageSize = 60;
            mapMeasure = mode === 'research' ? 'research' : '';
        }
        document.body.dataset.mode = mode;
        $('#status').textContent = realMode() ? `${mode === 'research' ? 'Local research' : 'Evidence snapshot'} · ${h.schools.toLocaleString()} real school records · Exploratory evidence · Public safety rankings not approved` : mode === 'demo' ? 'DEMONSTRATION DATA · Fictional schools and scores · Not for admissions decisions' : `PUBLIC DATA MODE · ${h.schools} reviewed school ${h.schools === 1 ? 'identity' : 'identities'} · Safety scores not approved`;
        try {
            geo = mode === 'live' ? null : await requestJSON(realMode() ? '/assets/layers/borough_outlines.json' : '/assets/geometry.json');
            if (mode === 'demo' && !Array.isArray(geo?.boroughs))
                throw Error('Invalid map geometry');
        }
        catch {
            geo = null;
            toast('Map background unavailable; school search is still available.');
        }
        ;
        chosen = chosen.filter(id => mode === 'demo' ? id.startsWith('DEMO-') : !id.startsWith('DEMO-'));
        updateCount();
        render();
        if(event) main.focus({preventScroll:true});
    }
    catch {
        $('#status').textContent = 'Data service unavailable';
        mode='unknown';
        main.innerHTML = '<section class="wrap service-state"><div class="eyebrow">Connection interrupted</div><h1>School catalog unavailable</h1><p role="alert">The service could not be reached. Try again to reconnect.</p><button id="retry-start" type="button">Try again</button></section>';
        $('#retry-start').addEventListener('click',startApplication,{once:true});
        if(event) $('#retry-start').focus();
    }
}
// Inter is optional; the system fallback remains usable immediately.
const typographySheet = document.querySelector('link[data-typography-provider]');
if (typographySheet) {
    const applyTypography = () => { typographySheet.media = 'all'; };
    typographySheet.addEventListener('load', applyTypography, {once:true});
    if (typographySheet.sheet) applyTypography();
}
startApplication();
function measureChrome() {
    const header = document.querySelector('header'), status = $('#status');
    const headerHeight = header.getBoundingClientRect().height;
    document.documentElement.style.setProperty('--chrome-height', `${headerHeight + status.getBoundingClientRect().height}px`);
    document.documentElement.style.setProperty('--header-height', `${headerHeight}px`);
}
measureChrome();
if (window.ResizeObserver) {
    const ro = new ResizeObserver(measureChrome);
    ro.observe(document.querySelector('header'));
    ro.observe($('#status'));
}
window.addEventListener('resize', measureChrome, { passive: true });
