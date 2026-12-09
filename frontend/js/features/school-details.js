// #region 09 · SCHOOL DETAILS & EVIDENCE DRAWER
// Observed evidence, STEM mentions, admissions, individual school details.

// One definition of reported evidence for the detail guide, coverage and comparison.
// Availability is a data property, not a judgment about school quality.
function evidenceMeasures(s) {
    const e=s.evidence || {}, t=e.traffic || {}, c=e.cafeteria, a=e.air, g=e.survey?.guardian_q27;
    const inc=e.incidents?.annual?.find(r=>r.year==='2024-2025');
    return [
        {key:'child',name:'Child pedestrian injuries / deaths',short:'Child pedestrian',value:t.child_injured_or_killed_200m,scope:'Under 18 · 200 m · 2023-25',question:'Which crossings and arrival routes do families use, and how are they supervised?'},
        {key:'traffic',name:'Traffic crashes',short:'Nearby traffic',value:t.crashes_200m,scope:'200 m · 2023-25 · not exposure-adjusted',question:'What is the typical drop-off and pick-up arrangement, including busy intersections?'},
        {key:'incidents',name:'Reported incident categories per 100 enrolled',short:'School incidents',value:inc?.rate_per_100,scope:'NYSED 2024-25 · not unique incidents',question:'How are incidents reported, addressed and communicated to families today?'},
        {key:'cafeteria',name:'Coded violations per latest permit visit',short:'Cafeteria inspections',value:c?.codes_per_latest_visit,scope:[c?.scope || '2025-26 · permit-level evidence',c?.latest_inspection_dates?.length?'Latest visit(s): '+c.latest_inspection_dates.join(', '):''].filter(Boolean).join(' · '),question:'Which food facility serves this school, and what were its latest inspection findings?'},
        {key:'air',name:'Annual PM2.5 (µg/m³)',short:'Area air quality',value:present(a?.pm25_ug_m3)?Number(a.pm25_ug_m3).toFixed(2):null,scope:'Community district · 2024 · area-level',question:'What ventilation, filtration and outdoor activity practices does the school use?'},
        {key:'survey',name:'Guardian agreement that their child feels safe (%)',short:'Guardian survey',value:g?.positive_pct,scope:'2026 survey · minimum 10 responses and 20% response rate',question:'What recent family feedback is available, and how does the school act on it?'}
    ];
}
const observedCount=s=>evidenceMeasures(s).filter(m=>present(m.value)).length;
function coverageStrip(s) {
    const measures=evidenceMeasures(s);
    return `<span class="evidence-strip" role="img" aria-label="${esc(measures.map(m=>m.short+': '+(present(m.value)?'reported':'not reported')).join('; '))}">${measures.map(m=>`<i class="${present(m.value)?'reported':'unreported'}" aria-hidden="true" title="${esc(m.short+': '+(present(m.value)?'reported':'not reported'))}"></i>`).join('')}</span>`;
}
function evidenceCompass(s) {
    const measures=evidenceMeasures(s), count=observedCount(s);
    return `<section class="evidence-compass" aria-labelledby="compass-heading"><div class="compass-heading"><div><p class="compass-kicker">EVIDENCE COVERAGE</p><h3 id="compass-heading">Know what to ask.</h3></div><div class="compass-count"><strong>${count}<small>/6</small></strong> <span>reported</span></div></div>${coverageStrip(s)}<p class="compass-description">${count===6?'All six observations are present. Their scope and reporting dates still matter.':`${6-count} of six observations are not reported in this snapshot. Missing evidence is not zero.`} Coverage is not a safety score. Solid segments are reported; striped segments are missing.</p><details class="compass-details"><summary>Explore evidence &amp; questions</summary><div class="compass-list">${measures.map((m,i)=>`<article class="compass-item" data-measure="${m.key}" data-reported="${present(m.value)}"><div class="compass-index" aria-hidden="true">0${i+1}</div><div><h4>${displayEsc(m.short)}</h4><p class="compass-observation"><span class="compass-state">${present(m.value)?'Reported':'Not reported'}</span>${present(m.value)?` · ${displayEsc(m.name)}: ${esc(m.value)}`:''}</p><p class="compass-scope">${displayEsc(m.scope)}</p><p class="compass-question">${displayEsc(m.question)}</p></div></article>`).join('')}</div><button type="button" class="secondary" data-export-compass>Download visit guide</button><p class="compass-footnote">Includes all six questions and the evidence limits. No private notes included.</p><p id="compass-feedback" role="status"></p></details></section>`;
}
function exportCompass(s) {
    const lines=['Scholytics | School visit guide',s.name,dataModeLabel(),'Reporting snapshot; not a safety score, ranking or admissions recommendation. Missing means unknown, not zero. Confirm current conditions directly.',''];
    for(const m of evidenceMeasures(s)) lines.push(m.short, m.name+': '+(present(m.value)?String(m.value):'Not reported'),m.scope,'Ask: '+m.question,'');
    const url=URL.createObjectURL(new Blob([displayText(lines.join('\n'))],{type:'text/plain;charset=utf-8'}));
    const a=document.createElement('a');a.href=url;a.download='scholytics-visit-guide.txt';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
    $('#compass-feedback').textContent='Visit guide downloaded.';
}
function evidenceMarkup(s) {
    const e = s.evidence || {}, t = e.traffic || {}, c = e.cafeteria, g = e.survey?.guardian_q27;
    const sourceNames={child:'NYPD collision and person records',traffic:'NYPD collision records',incidents:'NYSED SSEC incident records',cafeteria:'NYC DOHMH cafeteria inspections',air:'NYC air quality and health impacts',survey:'NYC School Survey'};
    const boxes=evidenceMeasures(s).filter(m=>present(m.value)).map(m=>[m.name,m.value,m.scope,sourceNames[m.key]]);
    const normalized = s.research?.values || [];
    const histories = (e.incidents?.annual || []).filter(r => present(r.rate_per_100)).map(r => `<p>\
<b>${displayEsc(r.year)}</b> · ${esc(r.reported_category_sum)} category count / ${esc(r.enrollment)} enrolled · ${esc(r.rate_per_100)} per 100</p>`).join('');
    const otherSurvey = [['Student', e.survey?.student_q39_43], ['Teacher (elementary items)', e.survey?.teacher_q129_132]].map(([n, r]) => present(r?.positive_pct) ? `<p>${esc(n)}: ${esc(r.positive_pct)}% average positive across ${esc(r.questions)} selected questions; ${esc(r.responses)} respondents. Not directly comparable to guardian q27.</p>` : '').join('');
    const inspection = c ? `<p>${esc(c.facilities)} permit(s); dates ${esc(c.latest_inspection_dates.join(', '))}; ${esc(c.distinct_coded_violations)} distinct coded violations. ${c.shared_lot_catalog_schools == null ? displayEsc(c.scope || 'Named permit match') : esc(c.shared_lot_catalog_schools) + ' catalog schools share the tax lot.'}</p>` : '';
    const guardian = present(g?.positive_pct) ? `<p>Guardian survey: ${esc(g.responses)} respondents, ${esc(g.response_rate_pct)}% response rate; ${esc(g.positive_pct)}% agreement.</p>` : '';
    const history = t.annual?.length ? `<details open>\
<summary>Traffic history and reporting coverage</summary>\
<div class="history-grid traffic-history">${t.annual.map(r => `<div>\
<b class="history-year">${displayEsc(r.year)}</b> \
<div class="history-count"><strong>${esc(r.crashes)}</strong> <span>reported crashes</span></div> \
<small><b>${esc(r.child_injured_or_killed)}</b> injured or killed pedestrians under 18</small>\
</div>`).join('')}</div>${present(t.unknown_age_injured_or_killed_200m) ? `<p>${esc(t.unknown_age_injured_or_killed_200m)} injured or killed pedestrian records with unknown age in buffer.</p>` : ''}${present(t.crashes_100m) && present(t.crashes_300m) ? `<p>Reported counts at 100 m / 300 m: ${esc(t.crashes_100m)} / ${esc(t.crashes_300m)}.</p>` : ''}<a href="https://data.cityofnewyork.us/d/h9gi-nx95" target="_blank" rel="noopener noreferrer">NYPD crash data</a>\
</details>` : '';
    return `<section class="research-evidence">\
<h3>Observed evidence</h3>\
<p class="muted">${boxes.length} of 6 measures reported. Only available observations are shown; omitted measures are unknown, not zero. Counts describe reported observations, not a guarantee of safety.</p>${boxes.length ? `<div class="evidence-grid">${boxes.map(([label, v, scope, sourceName]) => `<div>\
<b class="evidence-label">${displayEsc(label)}</b> \
<strong class="evidence-value">${esc(v)}</strong> \
<small class="evidence-context">${displayEsc(scope)}</small> <a class="evidence-source-link" href="#method/source-heading">${displayEsc(sourceName)} · sources</a>\
</div>`).join('')}</div>` : ''}${mode === 'research' && normalized.some(present) ? `<details class="research-index">\
<summary>Exploratory normalization${present(s.research.composite) ? ' and composite' : ''} - not a safety ranking</summary>\
<p>Relative research indices use adverse-measure midrank percentiles, except guardian agreement (actual percentage). Weights are provisional; incomplete evidence suppresses the composite. Do not use this index for admissions or safety decisions.</p>${present(s.research.composite) ? `<p>\
<b>${esc(s.research.composite)} / 100 exploratory index</b> · ${esc(s.research.coverage)}/6</p>` : ''}${metrics.map((m, i) => present(normalized[i]) ? `<div class="metric">\
<div>\
<span>${esc(m)} · ${weights[i]}%</span> \
<b>${esc(normalized[i])}</b>\
</div>\
<div class="bar"><i style="width:${normalized[i]}%;background:var(--ch-border-strong)"></i>\
</div>\
</div>` : '').join('')}</details>` : ''}${history}${histories || inspection || guardian || otherSurvey ? `<details>\
<summary>Additional reported evidence</summary>${histories}${inspection}${guardian}${otherSurvey}</details>` : ''}</section>`;
}
function directoryMarkup(s) {
    const matches = programs.filter(p => hasProgram(s, p));
    const admissions = (s.admissions || []).filter(r => present(r.program) || present(r.method) || present(r.first_priority));
    const enrollment = (s.evidence?.enrollment || []).filter(r => present(r.students));
    const quality = s.evidence?.quality_safety_2024_25;
    return `${matches.length ? `<section class="stem-evidence">\
<h3>STEM directory mentions</h3>\
<p class="muted">Reported in Fall 2026 NYCPS directory text. Confirm current offerings with the school.</p>\
<div class="program-grid">${matches.map(p => `<div>\
<b>${esc(p)}</b> \
<span class="program-state">Directory mention</span> ${present(s.program_evidence[p].excerpt) ? `<small>${displayEsc(s.program_evidence[p].excerpt)}</small>` : ''}</div>`).join('')}</div>\
</section>` : ''}${admissions.length ? `<details>\
<summary>Admissions and eligibility</summary>${admissions.map(r => `<article class="directory-entry">${present(r.program) ? `<b>${displayEsc(r.program)}</b>` : ''}${present(r.method) ? `<p>${displayEsc(r.method)}</p>` : ''}${present(r.first_priority) ? `<p>${displayEsc(r.first_priority)}</p>` : ''}<small>${displayEsc(r.period)} · ${displayEsc(r.directory)}</small>\
</article>`).join('')}<p>Verify the current cycle and address eligibility with <a href="https://www.schools.nyc.gov/enrollment" target="_blank" rel="noopener noreferrer">NYC Public Schools</a>.</p>\
</details>` : ''}${enrollment.length || present(quality) ? `<details>\
<summary>Enrollment and school quality records</summary>${enrollment.map(r => `<p>${displayEsc(r.year)}: ${esc(r.students)} enrolled</p>`).join('')}${present(quality) ? `<p>School Quality Report 2024-25 safety-positive field: ${esc(quality)}.</p>` : ''}<a href="https://infohub.nyced.org/reports/admissions-and-enrollment/directory-data" target="_blank" rel="noopener noreferrer">Official directory snapshot</a>\
</details>` : ''}<p class="muted">Only reported school information is displayed. An omitted program or measure is not evidence of absence. <a href="#method">Review methodology and coverage</a>.</p>`;
}
function metricBars(s) {
    return metrics.map((m, i) => `<div class="metric">\
<div>\
<span>${esc(m)} · ${weights[i]}%</span> \
<b>${val(s.metrics[i])}</b>\
</div>\
<div class="bar"><i style="width:${s.metrics[i] ?? 0}%;background:${color(s.metrics[i])}"></i>\
</div>\
</div>`).join('');
}
let currentDetailSchool = null;
async function detail(id) {
    const e = epoch, req = ++detailEpoch;
    try {
        let s = await api('schools/' + encodeURIComponent(id));
        if (e !== epoch || req !== detailEpoch)
            return;
        currentDetailSchool = s;
        dialog.innerHTML = `<div class="drawer-head">\
<div>\
<div class="eyebrow">School intelligence</div>\
<h2 id="detail-title">${displayEsc(s.name)}</h2>\
<p class="muted">${label(s)} · ${displayEsc(s.address || 'Address not available')}</p>\
</div>\
<button class="secondary" id="close" aria-label="Close school details">×</button>\
</div>${schoolProfileActions(s)}${realMode() ? `<div class="notice">${mode === 'research' ? 'Local research snapshot' : 'Official-source evidence snapshot'} · Safety rankings not approved · ${displayEsc(s.period)}${s.coordinate_source ? ` · <a href="${safeLink(s.coordinate_source)}" target="_blank" rel="noopener noreferrer">Coordinate source</a>` : ''} · <a href="${safeLink(s.sector === 'private' ? s.source : 'https://www.schools.nyc.gov/schools/' + s.id.slice(2))}" target="_blank" rel="noopener noreferrer">School information</a>\
</div>${evidenceCompass(s)}${evidenceMarkup(s)}${directoryMarkup(s)}` : `<div class="notice">${mode === 'demo' ? 'Fictional demonstration record' : 'Reviewed identity only; safety evidence not yet validated'} · ${displayEsc(s.period)}</div>\
<div class="scorebig" style="color:${color(s.score)}">${s.score == null ? '<span class="unscored">Not scored</span>' : `${val(s.score)} <small class="metric-unit">/100</small>`}</div>\
<p>\
<b>${displayEsc(s.band)}</b> · ${s.coverage}/6 indicators</p>${all.find(r => r.id === s.id)?.rank ? `<p class="muted">Rank ${all.find(r => r.id === s.id).rank} within the current filtered results; not a citywide ranking.</p>` : ''}<h3>Understanding the score</h3>\
<p>${s.score == null ? 'Incomplete evidence prevents an overall score.' : `This demo combines six weighted indicators. Strongest measure: ${esc(metrics[s.metrics.indexOf(Math.max(...s.metrics))])}. Lowest measured indicator: ${esc(metrics[s.metrics.indexOf(Math.min(...s.metrics))])}.`}</p>${metricBars(s)}<h3>Supporting evidence</h3>\
<div class="evidence-grid">${['Child pedestrian collisions', 'General traffic collisions', 'Cafeteria inspections', 'Reported school incidents', 'Environmental observations', 'Safety survey responses'].map(t => `<div>\
<b>${t}</b> \
<span>Source records not available</span>\
</div>`).join('')}</div>\
<p class="muted">Illustrative indicator values are not incident counts. A missing record must not be interpreted as zero incidents.</p>\
<h3>STEM opportunities</h3>\
<p class="muted">${mode === 'demo' ? 'Program availability is fictional in this demonstration.' : 'Program availability has not been independently verified.'} Unknown information does not establish that a program is absent.</p>\
<div class="program-grid">${programs.map(p => `<div>\
<b>${esc(p)}</b> \
<span class="program-state ${esc(s.programs?.[p] || 'unknown')}">${esc(programLabel(s.programs?.[p]))}</span>\
</div>`).join('')}</div>\
<details>\
<summary>Admissions and eligibility</summary>\
<p>Admissions priority has not been verified. Confirm eligibility using the <a href="https://www.schools.nyc.gov/enrollment" target="_blank" rel="noopener noreferrer">NYC Public Schools enrollment guidance</a>.</p>\
</details>\
<details>\
<summary>Historical evidence and improvement opportunities</summary>\
<p>Historical trends and causal improvement estimates are not validated. Investigate the lowest measured indicator using source evidence before proposing an intervention. Individual indicator values are not evidence that an intervention will improve safety.</p>\
</details>\
<details>\
<summary>Data provenance and coverage</summary>\
<p>Reporting period: ${displayEsc(s.period)}. ${s.coverage} of 6 proposed indicators are populated. ${s.source ? `<a href="${safeLink(s.source)}" rel="noopener noreferrer" target="_blank">Identity source</a>` : 'No official school record is attached to this demonstration.'}</p>\
</details>`}<p>${compareButton(s)} <a class="button" href="#compare" id="compare-link">Compare schools</a>\
</p>`;
        if (!dialog.open)
            dialog.showModal();
        dialog.scrollTop = 0;
        motion(dialog, [{ transform: 'translateX(100%)', opacity: 1 }, { transform: 'translateX(0)', opacity: 1 }], { duration: 380, easing: 'cubic-bezier(.2,.8,.2,1)' });
    }
    catch {
        if (e === epoch && req === detailEpoch)
            toast('School details unavailable. Try again.');
    }
}

// #endregion

