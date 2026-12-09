// #region 10 · COMPARE SCHOOLS - FILMSTRIP & SELECTION
// Catalog navigation, search, shortlist, selected school cards and focus.

let pickerEpoch = 0, pickerQuery = '', pickerFocus = null;
// Preserve catalog position when a school is selected or removed.
let filmstripOffset = 0, filmstripObserver;
function bindFilmstrip(results) {
    const previous = $('[data-filmstrip-step="-1"]'), next = $('[data-filmstrip-step="1"]');
    if (!previous || !next)
        return;
    const update = () => {
        const closed = !results.closest("details")?.open;
        previous.disabled = closed || results.scrollLeft <= 2;
        next.disabled = closed || results.scrollLeft + results.clientWidth >= results.scrollWidth - 2;
    };
    results.scrollLeft = filmstripOffset;
    results.onscroll = () => {
        filmstripOffset = results.scrollLeft;
        update();
    };
    for (const button of [previous, next])
        button.onclick = () => {
            const card = results.querySelector('.picker-option');
            const stride = card ? card.getBoundingClientRect().width + parseFloat(getComputedStyle(results).columnGap || 0) : results.clientWidth;
            const count = Math.max(1, Math.floor(results.clientWidth / Math.max(1, stride)));
            results.scrollBy({ left: Number(button.dataset.filmstripStep) * stride * count, behavior: reduced() ? 'instant' : 'smooth' });
        };
    requestAnimationFrame(update);
    filmstripObserver?.disconnect();
    if (window.ResizeObserver) {
        filmstripObserver = new ResizeObserver(update);
        filmstripObserver.observe(results);
    }
    $('#picker-search').ontoggle = update;
}
async function loadPicker(q = pickerQuery) {
    if (arguments.length)
        filmstripOffset = 0;
    pickerQuery = q;
    const e = epoch, req = ++pickerEpoch;
    const results = $('#picker-results');
    if (!results)
        return;
    results.onscroll = null;
    filmstripObserver?.disconnect();
    if (arguments.length) {
        $('#picker-search').open = true;
        results.scrollLeft = 0;
    }
    results.setAttribute('aria-busy','true');
    results.textContent = 'Searching schools…';
    $('#picker-result-count').textContent = 'Searching…';
    for (const button of document.querySelectorAll('[data-filmstrip-step]'))
        button.disabled = true;
    try {
        const [catalog, selected] = await Promise.all([api('schools?' + new URLSearchParams({ q, limit: '24', ...(realMode() ? {sort:'name'} : {}) })), Promise.all(chosen.map(id => api('schools/' + encodeURIComponent(id)).catch(() => null)))]);
        if (e !== epoch || req !== pickerEpoch || !$('#picker-results'))
            return;
        $('#picker-slots').innerHTML = Array.from({ length: 4 }, (_, i) => {
            const school = selected[i];
            return chosen[i] && !school ? `<div class="picker-slot filled">\
<b>School details unavailable</b>\
<button class="secondary small" data-picker="${esc(chosen[i])}">Remove</button>\
</div>` : school ? `<div class="picker-slot filled">\
<b>${displayEsc(school.name)}</b>\
<button class="secondary small" data-picker="${esc(school.id)}">Remove</button>\
</div>` : `<div class="picker-slot">\
<button type="button" class="slot-add" data-open-picker aria-label="Add school ${i + 1} (${i < 2 ? 'required' : 'optional'})">\
<span class="slot-add-copy">\
<span class="slot-plus">Add school</span> \
<small class="slot-requirement">${i < 2 ? 'Required' : 'Optional'}</small>\
</span>\
<svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M10 4v12M4 10h12"/>\
</svg>\
</button>\
</div>`;
        }).join('');
        $('#picker-result-count').textContent = `${catalog.schools.length} loaded${Number.isFinite(catalog.total) ? ' · ' + catalog.total.toLocaleString() + ' matching' : ''}`;
        results.innerHTML = catalog.schools.length ? catalog.schools.map(r => `<article class="picker-option">\
<div>\
<b>${displayEsc(r.name)}</b> \
<small>${label(r)}</small>\
</div>\
<button class="secondary small" data-picker="${esc(r.id)}" aria-pressed="${chosen.includes(r.id)}" ${chosen.length >= 4 && !chosen.includes(r.id) ? 'disabled' : ''}>${chosen.includes(r.id) ? 'Remove' : 'Add school'}</button>\
</article>`).join('') : '<p class="notice">No matching schools. Try another search.</p>';
        $('#filmstrip-hint').textContent = catalog.total > catalog.schools.length ? 'Browse the first 24 matches, or narrow your search.' : catalog.schools.length ? 'Browse the school cards horizontally.' : 'Try a different school name or ZIP.';
        results.setAttribute('aria-busy','false');
        bindFilmstrip(results);
        if (pickerFocus) {
            Array.from(results.querySelectorAll('[data-picker]')).find(b => b.dataset.picker === pickerFocus)?.focus({ preventScroll: true });
            pickerFocus = null;
        }
    }
    catch {
        if (e === epoch && req === pickerEpoch) {
            results.setAttribute('aria-busy','false');
            results.textContent = 'School catalog unavailable. Search again to retry.';
            $('#picker-result-count').textContent = 'Catalog unavailable';
        }
    }
}

// #endregion

