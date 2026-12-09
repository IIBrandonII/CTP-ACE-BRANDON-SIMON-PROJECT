// #region 11 · COMPARE SCHOOLS PAGE
// Main headline, comparison workspace, practical guidance, visit questions and comparison table.

// Export only displayed evidence; guard spreadsheet formula prefixes.
function csvField(value) {
    let text = String(value ?? '').replace(/\r?\n/g, ' ').trim();
    if (/^[=+@-]/.test(text) && !/^-?\d+(?:\.\d+)?$/.test(text)) text = "'" + text;
    return '"' + text.replace(/"/g, '""') + '"';
}
function exportComparison() {
    const table = $('#comparison table');
    if (!table) return;
    const lines = [
        ['Scholytics comparison', mode === 'demo' ? 'FICTIONAL DEMONSTRATION DATA' : mode === 'research' ? 'LOCAL EXPLORATORY RESEARCH' : 'SOURCE-LINKED EVIDENCE'],
        ['Limitations', 'Public safety rankings are not approved. Missing evidence is not zero. Verify current admissions and programs with schools.'],
        ['Source', 'Scholytics bundled snapshot; reporting periods are listed in the comparison.']
    ];
    for (const row of table.rows) {
        lines.push(Array.from(row.cells, cell => {
            const copy = cell.cloneNode(true);
            copy.querySelectorAll('button,svg,.bar,[aria-hidden="true"]').forEach(node => node.remove());
            return displayText(copy.textContent).replace(/\s+/g, ' ').trim();
        }));
    }
    const blob = new Blob(['\ufeff' + lines.map(row => row.map(csvField).join(',')).join('\r\n')], {type:'text/csv;charset=utf-8'});
    const url = URL.createObjectURL(blob), link = document.createElement('a');
    link.href = url;
    link.download = 'scholytics-comparison.csv';
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast('Comparison downloaded.');
}
async function compareScreen() {
    let e = epoch;
    main.innerHTML = `<section class="wrap compare-page">\
<div class="compare-stage editorial-heading filmstrip-stage">\
<div class="landing-screen"><div class="filmstrip-banner landing-hero landing-compare" style="--landing-image:url('/assets/landing-compare.webp')">\
<div class="compare-hero-copy landing-copy">\
<div class="eyebrow">A thoughtful shortlist</div>\
<h1>Compare schools.<span>Understand the differences.</span>\
</h1>\
<p class="muted"><span class="landing-wide-copy">Bring two to four schools together. Examine the six evidence measures side by side, identify missing information, and prepare better questions for school visits.</span><span class="landing-phone-copy">Compare two to four schools across six measures, check missing evidence and prepare visit questions.</span></p>\
<div class="action-row landing-actions"><button type="button" data-scroll="picker-form">Build a comparison</button><a class="button secondary" href="#map">Explore maps</a></div>\
</div>\
</div>\
<section class="landing-summary" aria-label="Comparison overview"><div>${homeIcon('compare')}<div><strong>Two to four schools</strong> <span>Review records side by side.</span></div></div><div>${homeIcon('source')}<div><strong>Evidence coverage</strong> <span>See what is reported and what is missing.</span></div></div><div>${homeIcon('people')}<div><strong>Prepare for visits</strong> <span>Use observations to ask informed questions.</span></div></div></section>\
<section id="compare-picker" class="panel compare-picker landing-picker" aria-label="Choose schools">\
<div class="filmstrip-catalog-head">\
<h2>Find schools to compare</h2>\
<form id="picker-form">\
<label><span class="sr-only">School name, address or ZIP</span><input name="picker-q" value="${esc(pickerQuery)}" placeholder="Name, address or ZIP" maxlength="150">\
</label>\
<button>Find school</button>\
</form>\
</div>\
<div class="picker-slot-group">\
<div class="premiere-shortlist-title">\
<h3>Your shortlist</h3>\
<div class="shortlist-status" role="status">\
<span class="picker-count">${chosen.length} / 4 selected</span>\
<div class="shortlist-progress" aria-hidden="true">${Array.from({ length: 4 }, (_, i) => `<i class="${i < chosen.length ? 'selected' : ''}"></i>`).join('')}</div>\
</div>\
</div>\
<div class="picker-slots" id="picker-slots">${Array.from({ length: 4 }, (_, i) => `<div class="picker-slot">\
<button type="button" class="slot-add" data-open-picker aria-label="Add school ${i + 1} (${i < 2 ? 'required' : 'optional'})">\
<span class="slot-add-copy">\
<span class="slot-plus">Add school</span> \
<small class="slot-requirement">${i < 2 ? 'Required' : 'Optional'}</small>\
</span>\
<svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M10 4v12M4 10h12"/>\
</svg>\
</button>\
</div>`).join('')}</div>\
<div class="compare-picker-footer">\
<p class="shortlist-help compare-next-help" role="status">${chosen.length < 2 ? `Add ${2 - chosen.length} more ${chosen.length === 1 ? 'school' : 'schools'} to compare.` : 'Your comparison is ready.'}</p>\
<button type="button" class="compare-review-button" data-scroll="comparison" ${chosen.length < 2 ? 'disabled' : ''}>Review comparison</button>\
</div>\
</div>\
</section>\
</div>\
<section class="panel compare-picker catalog-panel" aria-label="School catalog">\
<div class="filmstrip-catalog">\
<div class="filmstrip-controls">\
<span id="filmstrip-hint" class="sr-only">Browse the loaded school cards.</span>\
<div class="filmstrip-arrows">\
<button type="button" class="secondary small" data-filmstrip-step="-1" aria-label="Previous school cards" disabled>Previous</button>\
<button type="button" class="secondary small" data-filmstrip-step="1" aria-label="Next school cards" disabled>Next</button>\
</div>\
</div>\
<details id="picker-search" open>\
<summary>\
<span>Browse school catalog</span> \
<span id="picker-result-count" role="status">Loading…</span>\
<svg class="catalog-chevron" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="m4 6 4 4 4-4"/>\
</svg>\
</summary>\
<div id="picker-results" aria-live="polite" tabindex="0" role="region" aria-label="School search results" aria-describedby="filmstrip-hint">Loading schools…</div>\
</details>\
</div>\
</section>\
<div class="compare-hero-footer comparison-reading-note">\
<p><strong>Compare observations, not school rankings.</strong> Six evidence measures help you prepare questions. Reporting periods and missing information matter.</p>\
</div>\
</div>\
<div id="compare-overview" class="panel">Preparing comparison…</div>\
<div id="comparison" class="panel" ${chosen.length < 2 ? 'hidden' : ''}>Loading comparison…</div>\
<section class="compare-resources" aria-label="Preparing for school visits">\
<div class="comparison-next-chapter"><div class="eyebrow">From evidence to action</div><h2>Take the next step in person.</h2><p>Use your comparison to plan what to verify with each school.</p></div>\
<article>\
<h3>Prepare for your school visit</h3>\
<p>Take your shortlist to each school. Confirm eligibility, available seats, current programs and support.</p>\
<a href="https://www.myschools.nyc/" target="_blank" rel="noopener noreferrer">NYC MySchools</a> · <a href="https://www.schools.nyc.gov/enrollment/enrollment-help/family-welcome-centers" target="_blank" rel="noopener noreferrer">Family Welcome Centers</a>\
</article>\
<article>\
<h3>Read the evidence in context</h3>\
<p>Check reporting periods and denominators. Missing records are unknown, not zero; historical evidence does not guarantee safety.</p>\
<a href="#method">Read the research methodology</a>\
</article>\
<details class="family-visit-checklist" id="family-visit-checklist">\
<summary>Questions to take on a school visit</summary>\
<div class="family-question-grid">\
<div>\
<h3>Admissions and access</h3>\
<p>What grades are served? What are the current eligibility rules and available seats?</p>\
</div>\
<div>\
<h3>Daily life</h3>\
<p>What would the school journey look like? What transportation and arrival arrangements are available?</p>\
</div>\
<div>\
<h3>Learning and support</h3>\
<p>Which programs are running now? How does the school support language, disability and individual learning needs?</p>\
</div>\
<div>\
<h3>School environment</h3>\
<p>How does the school respond to concerns, communicate with families and explain its current practices?</p>\
</div>\
</div>\
<p class="family-checklist-note">Use these questions as a starting point, not a ranking or a recommendation. Your family decides what matters most.</p>\
</details>\
</section>\
</section>`;
    let target = $('#comparison');
    loadPicker();
    if (chosen.length < 2) {
        target.innerHTML = `<p>Choose at least two schools to compare.</p>`;
        $('#compare-overview').innerHTML = `<div class="compare-welcome">\
<div class="comparison-intro">\
<div class="eyebrow">Your evidence workspace</div>\
<h2>The side-by-side view</h2>\
<p>Select ${chosen.length === 0 ? 'at least two schools' : 'one more school'} to see their recorded evidence together.</p>\
<button type="button" data-open-picker>Choose ${chosen.length === 0 ? 'schools' : 'another school'}</button>\
<p class="comparison-state-note">${chosen.length} of 2 required schools selected · up to 4 total.</p>\
</div>\
<div class="comparison-preview" aria-label="Preview of comparison structure, no school data shown">\
<div class="preview-label">How your comparison will look</div>\
<div class="preview-matrix"><span>Evidence</span> <strong>School 1</strong> <strong>School 2</strong>${['School information','Reported measures','Reporting periods'].map(label=>`<span>${label}</span> <span class="preview-value">${chosen.length ? "Selected" : "Not selected"}</span> <span class="preview-value">Not selected</span>`).join('')}</div>\
<p class="preview-caption">Structure preview only. Actual records appear after you select schools.</p>\
</div>\
</div>`;
        return;
    }
    try {
        let { schools } = await api('compare?ids=' + encodeURIComponent(chosen.join(',')));
        if (e !== epoch)
            return;
        $('#compare-overview').innerHTML = `<div class="overview-head">\
<div class="eyebrow">AT A GLANCE</div>\
<h2>Your school comparison</h2>\
<p class="muted">${mode === 'demo' ? 'Illustrative scores only.' : realMode() ? 'Solid segments = reported; striped = missing. Coverage is not a safety rating.' : 'Reviewed identities only; scores are not available.'}</p>\
<div class="studio-comparison-actions"><button type="button" class="secondary small" id="highlight-differences" aria-pressed="false">Highlight differences</button><button type="button" class="secondary small" id="export-comparison"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/></svg>Download CSV</button>${mode === 'evidence' && /^https?:$/.test(location.protocol) ? comparisonShareTools() : ''}</div>\
${mode === 'evidence' && /^https?:$/.test(location.protocol) ? comparisonSharePanel() : ''}\
</div><div class="comparison-display-controls"><label class="inline-check"><input type="checkbox" id="differences-only"> Show differing rows only</label><button type="button" class="secondary small" id="clear-shortlist">Clear shortlist</button></div>\
<div class="overview-schools" style="--columns:${schools.length}">${schools.map(s => `<article>\
<b>${displayEsc(s.name)}</b> ${realMode()?`<span class="evidence-count"><b>${observedCount(s)}/6</b> <small>reported</small></span>${coverageStrip(s)} `:`${score(s)}<div class="bar"><i style="width:${s.score ?? 0}%;background:${color(s.score)}"></i></div>`}\
<span class="muted">${realMode()?`${6-observedCount(s)} not reported · not a rating`:`${coverage(s)}/6 indicators available`}</span>\
</article>`).join('')}</div>`;
        let row = (name, fn) => `<tr>\
<th scope="row">${esc(name)}</th>${schools.map(s => `<td>${fn(s)}</td>`).join('')}</tr>`;
        const reportedRow = (name, fn) => schools.some(s => present(fn(s))) ? row(name, s => countVal(fn(s))) : '';
        const measureRow = (name, fn) => row(name, s => countVal(fn(s)));
        const stemRows = programs.filter(p => schools.some(s => hasProgram(s, p)));
        target.innerHTML = `<div class="tablewrap" tabindex="0" role="region" aria-label="School comparison table, scroll horizontally">\
<table><caption class="sr-only">Selected schools: safety indicators and STEM opportunities</caption>\
<thead>\
<tr>\
<th scope="col">Indicator</th>${schools.map(s => `<th scope="col">${displayEsc(s.name)} <div class="muted">${label(s)}</div>\
<button class="secondary small" data-remove="${esc(s.id)}">Remove</button>\
</th>`).join('')}</tr>\
</thead>\
<tbody>${realMode() ? '' : row('Overall score', score)}${row('Data completeness', s => `${realMode() ? observedCount(s) : s.coverage}/6`)}${realMode() ? '' : row('Local rank', () => 'Depends on current map filters')}${row('Grade range', s => range(s))}${row('School type', s => esc(sectorName(s)))}${row('District', s => esc(s.district))}${row('Reporting period', s => displayEsc(s.period))}<tr class="section">\
<th colspan="${schools.length + 1}">${realMode() ? 'Six observed evidence measures' : 'Six weighted safety indicators'}</th>\
</tr>${realMode() ? [
            ['Child pedestrians injured / killed (200 m)', s => s.evidence?.traffic?.child_injured_or_killed_200m], ['Reported incident categories per 100 (2024-25)', s => s.evidence?.incidents?.annual?.find(r => r.year === '2024-2025')?.rate_per_100], ['Coded violations per latest permit visit', s => s.evidence?.cafeteria?.codes_per_latest_visit], ['Crashes (200 m, 2023-25)', s => s.evidence?.traffic?.crashes_200m], ['Community district PM2.5 (2024, µg/m³)', s => s.evidence?.air?.pm25_ug_m3?.toFixed(2)], ['Guardian agreement (2026, %)', s => s.evidence?.survey?.guardian_q27?.positive_pct]
        ].map(([n, fn]) => measureRow(n, fn)).join('') + (mode === 'research' ? reportedRow('Exploratory composite - not a safety score', s => s.research?.composite) : '') : metrics.map((m, i) => row(m + ' · ' + weights[i] + '%', s => `${val(s.metrics[i])}<div class="bar"><i style="width:${s.metrics[i] ?? 0}%"></i>\
</div>`)).join('')}${realMode() ? (stemRows.length ? `<tr class="section">\
<th colspan="${schools.length + 1}">STEM directory mentions · confirm with school</th>\
</tr>${stemRows.map(p => row(p, s => hasProgram(s, p) ? 'Directory mention' : 'Not reported')).join('')}` : '') + reportedRow('Admissions (verify current eligibility)', s => (s.admissions || []).map(a => a.method || a.program).filter(present).slice(0, 3).join('; ')) + reportedRow('Historical crashes', s => (s.evidence?.traffic?.annual || []).map(r => r.year + ': ' + r.crashes).join(' · ')) + reportedRow('Cafeteria inspection dates', s => s.evidence?.cafeteria?.latest_inspection_dates?.join(', ')) : `<tr class="section">\
<th colspan="${schools.length + 1}">STEM opportunities (not scored)</th>\
</tr>${programs.map(p => row(p, s => esc(programLabel(s.programs?.[p])))).join('')}${row('Admissions', () => 'Not verified')}${row('Historical crashes', () => 'Not validated')}${row('Cafeteria inspection dates', () => 'Not retrieved')}${row('Environmental observations', () => 'Not retrieved')}`}</tbody>\
</table>\
</div>\
<section class="comparison-insights" aria-labelledby="difference-title">\
<h2 id="difference-title">Understand the differences</h2>\
<p class="muted">${realMode() ? 'All six evidence measures appear above, including unavailable observations. Not reported means unknown, not zero. Mixed periods, shared lots and differences in exposure limit comparisons; this is not a validated safety ranking.' : 'The weighted contributions explain the arithmetic difference between illustrative scores, not its causes. No recommendation or guarantee of safety is implied.'}</p>${realMode() ? '' : schools.flatMap((a, i) => schools.slice(i + 1).map(b => {
            if (a.score == null || b.score == null)
                return `<article class="notice">\
<b>${displayEsc(a.name)} and ${displayEsc(b.name)}</b>\
<p>Insufficient evidence to compare overall scores.</p>\
</article>`;
            const diff = a.score - b.score, contrib = metrics.map((m, k) => ({ name: m, points: (a.metrics[k] - b.metrics[k]) * weights[k] / 100 })).sort((x, y) => Math.abs(y.points) - Math.abs(x.points));
            return `<article class="notice">\
<b>${displayEsc(a.name)} and ${displayEsc(b.name)}</b>\
<p>${diff === 0 ? 'Equal displayed scores.' : `${displayEsc(diff > 0 ? a.name : b.name)} has a ${Math.abs(diff).toFixed(1)} point higher illustrative score.`}</p>\
<details>\
<summary>View weighted indicator differences</summary>${contrib.map(c => `<div class="difference-row">\
<span>${displayEsc(c.name)}</span> \
<strong>${c.points > 0 ? '+' : ''}${c.points.toFixed(2)} pts</strong>\
</div>`).join('')}<small>Positive values favor the first school; negative values favor the second. Rounding can affect the total.</small>\
</details>\
</article>`;
        })).join('')}</section>`;
    }
    catch {
        if (e === epoch) {
            target.innerHTML = '<p role="alert">Comparison could not load. Check your connection or review the selected schools.</p><button type="button" class="secondary" id="retry-comparison">Retry comparison</button>';
            $('#retry-comparison').addEventListener('click',()=>render({ preserveScroll: true }),{once:true});
            $('#compare-overview').textContent = 'Comparison unavailable. Review the selected schools.';
        }
    }
}

// #endregion

