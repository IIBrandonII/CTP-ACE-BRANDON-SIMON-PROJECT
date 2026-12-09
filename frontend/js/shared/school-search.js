// #region 04 · SHARED SCHOOL & SEARCH HELPERS
// Saved comparison selections, API requests, grade labels and buttons.

function tryReadShortlist(){try{return localStorage.getItem('scholytics-compare-v1');}catch{return null;}}
function persistShortlist(){try{sessionStorage.setItem('scholytics-compare',JSON.stringify(chosen));}catch{} try{localStorage.setItem('scholytics-compare-v1',JSON.stringify(chosen));}catch{}}
try {
    chosen = JSON.parse((tryReadShortlist() || sessionStorage.getItem('scholytics-compare') || sessionStorage.getItem('gravity-compare')) || '[]');
    if (!Array.isArray(chosen))
        chosen = [];
    chosen = [...new Set(chosen.filter(v => typeof v === 'string' && /^[A-Za-z0-9_-]{1,64}$/.test(v)))].slice(0, 4);
}
catch {
    chosen = [];
}
function toast(t) {
    $('#toast').textContent = t;
    clearTimeout(timer);
    timer = setTimeout(() => $('#toast').textContent = '', 3200);
}
async function requestJSON(path, signal, timeout=15000) {
    const controller = new AbortController();
    const deadline = setTimeout(() => controller.abort(), timeout);
    const abort = () => controller.abort();
    if(signal?.aborted) controller.abort(); else signal?.addEventListener('abort',abort,{once:true});
    try {
        const r = await fetch(path, {signal:controller.signal});
        if (!r.ok) throw Error(`Request failed (${r.status})`);
        return await r.json();
    } finally { clearTimeout(deadline); signal?.removeEventListener('abort',abort); }
}
function api(path, signal) { return requestJSON('/api/' + path, signal); }
function score(s) {
    if (realMode()) {
        if (s.display_measure === 'name')
            return `<span class="evidence-count">\
<b>${coverage(s)}/6</b> \
<small>evidence</small>\
</span>`;
        const v = listIndex(s);
        const what = s.display_measure === 'name' ? 'Evidence' : (s.display_measure === 'research' || (!s.display_measure && mode === 'research')) ? 'Research index' : (s.display_measure === 'survey' ? 'Survey %' : 'Relative index');
        return `<span class="evidence-count index-badge" style="--index-color:${color(v)}" aria-label="${esc(mapMeasures[s.display_measure] || what)}; ${esc(what)} ${v == null ? 'unavailable' : v}; ${coverage(s)} of six evidence measures">\
<small>${esc(what)}</small> \
<b>${v == null ? 'N/A' : Number(v).toFixed(1)}</b> \
<small>${coverage(s)}/6 evidence</small>\
</span>`;
    }
    return `<span class="score" style="color:${color(s.score)}" aria-label="${s.score == null ? 'No score' : s.score + ' out of 100'}, ${displayEsc(s.band)}">${val(s.score)}<small>${s.score == null ? ' N/A' : ' /100'}</small>\
</span>`;
}
const opt = (v, l, selected) => `<option value="${esc(v)}" ${String(v) === String(selected) ? 'selected' : ''}>${displayEsc(l)}</option>`;
const grades = v => opt('', 'Any grade', v) + Array.from({ length: 9 }, (_, i) => opt(i, i ? 'Grade ' + i : 'Kindergarten', v)).join('');
const go = p => {
    if (location.hash === '#' + p)
        render();
    else
        location.hash = p;
};
const label = (s) => `${realMode() ? esc(sectorName(s)) + ' · ' : ''}${displayEsc(s.borough)} · District ${esc(s.district || 'unknown')} · ${range(s)}`;
function add(id) {
    if (chosen.includes(id)) {
        chosen = chosen.filter(x => x !== id);
        toast('Removed from comparison');
    }
    else if (chosen.length === 4) {
        toast('Compare up to four schools. Remove one first.');
        return;
    }
    else {
        chosen.push(id);
        toast('Added to comparison');
    }
    try {
        persistShortlist();
    }
    catch { }
    ;
    updateCount();
    document.querySelectorAll('[data-add]').forEach(b => {
        b.textContent = chosen.includes(b.dataset.add) ? '✓ Added / remove' : 'Compare';
        b.setAttribute('aria-pressed', String(chosen.includes(b.dataset.add)));
    });
}
function compareButton(s) {
    return `<button class="secondary small" data-add="${esc(s.id)}" aria-pressed="${chosen.includes(s.id)}">${chosen.includes(s.id) ? '✓ Added / remove' : 'Compare'}</button>`;
}

// #endregion

