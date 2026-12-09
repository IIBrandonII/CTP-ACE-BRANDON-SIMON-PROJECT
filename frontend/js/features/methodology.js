// #region 12 · METHODOLOGY & DATA SOURCES PAGE
// Research model, explanations, audit, calculator, governance and official source directory.

async function methodology() {
    let e = epoch;
    main.innerHTML = `<section class="wrap method-page">\
<div class="method-stage editorial-heading research-studio">\
<div class="landing-screen"><div class="heading stage-heading research-banner landing-hero landing-method" style="--landing-image:url('/assets/landing-method.webp')">\
<div class="research-intro landing-copy">\
<div class="eyebrow">The research behind the records</div>\
<h1>Methodology &amp; Sources<span>Evidence, explained.</span></h1>\
<p class="muted"><span class="landing-wide-copy">Follow the evidence from public records to six proposed measures. Understand source coverage, reporting periods, the geographic study area, how the model works and where its conclusions must stop.</span><span class="landing-phone-copy">Explore six proposed measures, their public sources, reporting periods, study area and research limitations.</span></p>\
<div class="research-banner-actions">\
<a class="button secondary" href="#sources" data-scroll="source-summary">View source status</a>\
<button class="secondary" data-scroll="calculator-section">Explore the model</button>\
</div>\
</div>\
</div>\
<div class="scene-facts landing-summary" aria-label="Research scope">\
<div>${homeIcon('source')}<div><strong>6</strong> <span>Proposed evidence measures</span></div></div>\
<div>${homeIcon('radius')}<div><strong>200 m</strong> <span>Geographic traffic buffer</span></div></div>\
<div>${homeIcon('people')}<div><strong>Group study</strong> <span>Independent research · not a public safety ranking</span></div></div>\
</div>\
<article class="panel research-weights"><nav class="method-contents" aria-label="Methodology contents"><strong>Research guide</strong><div><a href="#method/research-questions">Purpose &amp; scope</a> <a href="#method/calculator-section">Scoring model</a> <a href="#method/indicator-guide">Indicators</a> <a href="#method/research-limitations">Limitations</a>${realMode()?'<a href="#method/evidence-coverage-title">Evidence coverage</a>':''}<a href="#method/data-pipeline-title">Data governance</a> <a href="#method/source-heading">Source directory</a></div></nav>\
<div class="research-section-head">\
<div>\
<div class="eyebrow">Weighting framework · Six proposed weights</div>\
<h2>Six measures. One transparent method.</h2>\
<p class="muted">Each share is a proposed contribution to the composite, not a measure of school performance.</p>\
</div>\
<div class="method-formula">\
<strong>6 indicators · 100 points</strong> \
<span>Research scores are provisional; no public safety ranking is approved.</span>\
</div>\
</div>\
<div class="editorial-weight-band" aria-hidden="true">${weights.map((w,i)=>`<span style="flex:${w}" data-weight-band="${i}"></span>`).join('')}</div>\
<div class="method-weights">${metrics.map((m, i) => `<div class="metric">\
<div>\
<span>${m}</span> \
<b>${weights[i]}%</b>\
</div>\
<div class="bar"><i style="width:${weights[i]}%"></i>\
</div>\
</div>`).join('')}</div>\
</article>\
</div><div class="feature-grid research-board">\
<article class="panel research-principles">\
<div class="eyebrow">Interpretation</div>\
<h2>How indices work</h2>\
<div class="research-principles-grid">\
<article>\
<h3>Normalization</h3>\
<p>Citywide midrank percentiles normalize adverse measures: higher values mean fewer observed events, not proof of lower risk. Guardian agreement uses its reported positive percentage. Missing indicators suppress the composite.</p>\
</article>\
<article>\
<h3>Weighted evidence</h3>\
<p>Six normalized measures form the weighted research index. Exposure, normalization and reporting bias require independent validation. Evidence mode omits the composite.</p>\
</article>\
<article>\
<h3>Geographic scope</h3>\
<p>A 200-meter buffer measures geographic proximity, not walking distance or causal risk. STEM is not scored.</p>\
</article>\
<article>\
<h3>Comparability</h3>\
<p>Compare records only when reporting periods, survey instruments and denominators are compatible.</p>\
</article>\
</div>\
<details id="research-limitations">\
<summary>Reporting bias and validation</summary>\
<p>Incident reporting varies; survey response rates and instrument changes matter; traffic counts are not exposure-adjusted risk; cafeteria inspections can be shared across schools. No guarantee of safety.</p>\
</details>\
</article>\
</div>${realMode() ? '<div id="research-summary" class="snapshot-panel">Loading snapshot audit…</div>' : ''}</div>\
<div class="method-body research-documentation">\
<section class="panel" aria-labelledby="data-use-title"><h2 id="data-use-title">Privacy and responsible use</h2><p>No account is needed. Your shortlist contains public school identifiers stored on this browser. Clear it on Compare Schools. Search and address text are not saved by Scholytics in browser storage. A consented address lookup sends the entered address to NYC Planning; visible street tiles are requested from OpenStreetMap. The hosting operator must review server retention before public release.</p><p>For official admissions and enrollment information, use <a href="https://www.myschools.nyc/" target="_blank" rel="noopener noreferrer">NYC MySchools</a>. Scholytics is independent and does not determine eligibility.</p></section>\
<section class="panel" aria-labelledby="research-questions"><div class="eyebrow">Purpose and scope</div><h2 id="research-questions">Questions the evidence can help answer</h2><p>Image attribution: the site’s educational illustrations, including the four distinct landing-page scenes and everyday family and school scenarios, were AI-generated to depict generic school and research environments. They are not photographs of identified schools or evidence of actual conditions.</p><p>Which schools serve the intended grade? Which historical conditions are reported for each school and its 200-meter study area? Where do reporting periods, available observations and missing measures differ? These are exploratory questions, not predictions of individual safety or school quality.</p><details><summary>Exact research formulas and reporting periods</summary><p>Five adverse measures use reverse midrank percentile: 100 × (1 − (average rank − 0.5) / n), using ascending ranks over available mapped schools. Ties share average rank. Guardian agreement retains its actual reported percentage. Filters do not recalculate percentiles.</p><p>Composite = (25 × child + 20 × incidents + 20 × cafeteria + 15 × traffic + 10 × environment + 10 × perceived safety) / 100. All six inputs must be present; otherwise the composite is withheld. This experimental composite is available only in local research mode.</p><p>Periods: collisions and pedestrians 2023-25; incidents 2024-25; cafeteria latest permit visit January 2025 to December 5, 2026; PM2.5 2024; guardian survey 2026. Guardian survey requires at least 10 responses and a 20% response rate, an exploratory research threshold.</p></details></section>\
${realMode()?'<section class="panel" aria-labelledby="evidence-coverage-title"><div class="eyebrow">Reproducible evidence</div><h2 id="evidence-coverage-title">Coverage and data provenance</h2><p>Reporting completeness varies across measures and school sectors. These counts describe the frozen research catalog, not school quality or comparative safety.</p><div id="evidence-coverage" role="region" aria-label="Evidence coverage statistics">Loading coverage information…</div></section>':''}\
<section class="panel family-language-guide" aria-labelledby="family-language-title"><h2 id="family-language-title">A guide for families</h2><p>Search for a school, review what is reported, compare like with like and verify admissions with the school. Missing evidence is unknown, not zero.</p><details lang="es"><summary>Guía breve en español</summary><p>Busque una escuela por nombre, código postal o dirección. Revise los datos históricos y compare las mismas medidas y los mismos períodos. Un dato faltante no significa que no hubo incidentes. Los colores y los índices no predicen la seguridad de su hijo ni constituyen una clasificación oficial. Confirme los requisitos de admisión, los programas y los servicios con la escuela o en <a href="https://www.myschools.nyc/" target="_blank" rel="noopener noreferrer">MySchools</a>.</p><p>Esta guía breve está en español; el resto de la interfaz y las fuentes originales están en inglés.</p></details></section>\
<div class="panel method-explain" id="calculator-section">\
<div class="eyebrow">Try the model</div>\
<h2>Explore the scoring model</h2>\
<p>Move the sliders to see how the six fixed weights combine into a total. This is an illustrative calculation, not school data.</p>\
<div class="calculator-workbench"><div class="calculator-inputs"><div id="calculator">${metrics.map((m, i) => `<label class="calc-row">\
<span>${esc(m)} · ${weights[i]}%</span>\
<input type="range" data-category="${i}" min="0" max="100" value="80" data-weight="${weights[i]}" aria-label="${esc(m)}"><output>80</output>\
</label>`).join('')}<div class="calc-total" aria-live="polite">\
<span>Illustrative weighted score</span> <strong id="calc-score">80.0 / 100</strong>\
</div>\
</div>\
<div class="calculator-controls"><button type="button" class="secondary" id="calculator-reset">Reset to 80</button><span>All inputs range from 0 to 100.</span></div>\
</div>\
<aside class="contribution-figure" aria-labelledby="contribution-title"><div class="eyebrow">Live arithmetic</div><h3 id="contribution-title">Weighted contributions</h3><p>Each filled bar represents the points contributed out of that measure’s maximum weight.</p><div id="contribution-bars">${metrics.map((m,i)=>`<div class="contribution-row"><div><span>${esc(m)}</span> <strong data-contribution-value="${i}">${(weights[i]*.8).toFixed(1)} / ${weights[i]}</strong></div><div class="contribution-track" aria-hidden="true"><i data-contribution-bar="${i}" style="width:80%"></i></div></div>`).join('')}</div><p class="contribution-note">Illustrative inputs only. This instrument does not score real schools.</p></aside>\
</div></div>\
<section class="panel indicator-section" aria-labelledby="indicator-guide">\
<div class="eyebrow">Measure by measure</div>\
<h2 id="indicator-guide">What each indicator measures</h2><div class="indicator-directory">${metrics.map((m, i) => `<details class="indicator-guide">\
<summary><b class="indicator-weight">${weights[i]}%</b> <span>${esc(m)}</span></summary>\
<p>${esc(metricDescriptions[i])}</p>\
</details>`).join('')}</div><p class="notice">These are proposed measures. No real school safety score is approved for publication. ${realMode() ? 'The bundled evidence has undergone internal integrity and sensitivity checks, not independent predictive or equity validation.' : 'Source-specific normalization remains unapproved.'}</p>\
<details class="parent-evidence">\
<summary>\
<strong>For families: turn evidence into better questions</strong>\
</summary>\
<div class="parent-evidence-grid">\
<article>\
<h3>What can I learn?</h3>\
<p>Review reported school and neighborhood observations. Compare like with like, then identify questions to ask during a visit.</p>\
</article>\
<article>\
<h3>What can I not conclude?</h3>\
<p>Historical records cannot predict your child's safety. Missing information does not mean zero incidents. No public safety ranking is approved.</p>\
</article>\
<article>\
<h3>What should I do next?</h3>\
<p>Check reporting periods and sources. Confirm eligibility and programs, and ask schools how they support your child's needs.</p>\
</article>\
</div>\
</details>\
</section>\
<section class="panel method-governance" aria-labelledby="data-pipeline-title">\
<div class="eyebrow">From publisher to record</div>\
<h2 id="data-pipeline-title">Data governance and review</h2>\
<div class="steps pipeline">\
<article class="step">\
<b>01</b>\
<h3>Acquire</h3>\
<p>Record publisher, period, checksum and row counts.</p>\
</article>\
<article class="step">\
<b>02</b>\
<h3>Reconcile</h3>\
<p>Match school-year IDs, shared facilities and duplicate records.</p>\
</article>\
<article class="step">\
<b>03</b>\
<h3>Validate</h3>\
<p>Review coverage, exposure, uncertainty and bias.</p>\
</article>\
</div>\
<details>\
<summary>School identifiers and geographic calculations</summary>\
<p>Use the district-borough-number (DBN) and reporting year to match NYC school records. NYSED identifiers, building IDs and cafeteria permits require reviewed crosswalks. A 200-meter buffer is centered on a school location; overlapping buffers are not independent observations.</p>\
</details>\
<details>\
<summary>Normalization and missing data</summary>\
<p>Each proposed indicator must be transformed to a 0-100 scale with documented direction, denominator and reference period. The source-specific transformations have not been validated. If any indicator is missing, the overall score is suppressed rather than treating missing data as zero.</p>\
</details>\
<details>\
<summary>Reporting periods and update schedules</summary>\
<p>The proposed collision cohort covers 2023-2025. Other datasets have different release schedules. Use the publisher dates and record the actual snapshot date; there is no verified automated refresh schedule yet. The 2026 student survey uses a revised instrument and is not directly comparable with earlier years.</p>\
</details>\
<details>\
<summary>STEM verification and responsible use</summary>\
<p>Confirm program name, eligible grades, type, reporting year and official school or directory source. Unknown is different from confirmed unavailable. STEM does not contribute to the score. Do not use a ranking alone to make admissions or safety decisions.</p>\
</details>\
</section>\
<section class="panel method-sources" aria-labelledby="source-heading">\
<div class="eyebrow">Trace the evidence</div>\
<h2 id="source-heading">Official source directory</h2>\
<p class="muted">Trace information back to official publishers. A listed source does not establish acquisition, normalization or independent validation.</p>\
<div class="notice" id="source-summary" role="status">Checking acquisition receipts…</div>\
<div class="source-directory-caption">\
<span>Publisher records</span> \
<span>Read acquisition context, reporting periods and limitations.</span>\
</div>\
<details class="source-directory"><summary>Browse publisher records</summary><div class="source-search-tools"><label for="source-query">Find a publisher or measure</label><input id="source-query" type="search" placeholder="Search sources, e.g. traffic" maxlength="120"><p id="source-match-count" role="status">Loading source inventory…</p></div><div class="source-scroll" id="sources" role="region" aria-label="Official source directory">Loading source inventory…</div></details>\
</section>\
<section class="panel research-practice"><div class="eyebrow">Research into practice</div><h2>Use evidence to ask better questions.</h2><p>Review reporting periods, recognize unknowns and verify current school information directly. The research does not establish guaranteed safety, causal risk or a validated public ranking.</p><div class="next-step-actions"><a class="button" href="#map">Explore schools</a> <a class="button secondary" href="#compare">Compare schools</a></div></section>\
</div>\
</section>`;
    try {
        let data = await api('sources');
        if (e !== epoch)
            return;
        if (realMode()) {
            try {
                const a = await api('research-summary');
                if (e !== epoch)
                    return;
                const v = a.audit;
                const coverageTarget=$('#evidence-coverage');
                if(coverageTarget && a.eda && a.snapshot){
                    const labels={child:'Child pedestrian records',incidents:'School incident records',cafeteria:'Cafeteria inspection records',traffic:'Traffic collision records',air:'Environmental records',perception:'Guardian safety survey'};
                    const total=a.eda.rows, fmt=n=>Number(n).toLocaleString(), pct=(n,d)=>d?((n/d)*100).toFixed(1)+'%':'Not available';
                    const groups=(data)=>Object.entries(data).map(([key,r])=>`<tr><th scope="row">${esc(key==='public'?'Traditional public':key==='charter'?'Charter':key==='private'?'Private':key)}</th><td>${fmt(r.schools)}</td><td>${fmt(r.complete)}</td><td>${pct(r.complete,r.schools)}</td></tr>`).join('');
                    coverageTarget.innerHTML=`<h3>Reported measures</h3><div class="table-scroll" tabindex="0" role="region" aria-label="Measure reporting coverage"><table class="coverage-table"><thead><tr><th scope="col">Observation</th><th scope="col">Available</th><th scope="col">Missing</th><th scope="col">Reported share</th></tr></thead><tbody>${Object.entries(a.eda.distributions).map(([key,r])=>`<tr><th scope="row">${esc(labels[key]||key)}</th><td>${fmt(r.n)}</td><td>${fmt(r.missing)}</td><td>${pct(r.n,total)}</td></tr>`).join('')}</tbody></table></div><details><summary>Coverage by borough and school sector</summary><p>Complete means all six observations are available. It does not imply greater safety; different reporting and matching practices affect coverage.</p>${[['Borough',a.eda.coverage_by_borough],['Sector',a.eda.coverage_by_sector]].map(([label,data])=>`<h3>${label}</h3><div class="table-scroll" tabindex="0" role="region" aria-label="Coverage by ${label.toLowerCase()}"><table class="coverage-table"><thead><tr><th scope="col">${label}</th><th scope="col">Schools</th><th scope="col">All six reported</th><th scope="col">Reported share</th></tr></thead><tbody>${groups(data)}</tbody></table></div>`).join('')}<p>The single private-school record is a targeted supplement, not citywide private-sector representation.</p></details><details><summary>Snapshot receipt and reproducibility</summary><p>Identity periods in the catalog:</p><ul>${a.snapshot.identity_periods.map(r=>`<li>${displayEsc(r.period)} · ${fmt(r.schools)} school records</li>`).join('')}</ul><p>Aggregate evidence file SHA-256 (verified by the serving backend):</p><code class="snapshot-digest">${esc(a.snapshot.evidence_sha256)}</code><p>Schema version ${esc(a.snapshot.schema_version)}. The digest identifies the frozen evidence file; it is not a digital signature or independent validation.</p><a class="button secondary" href="/api/research-summary" download="scholytics-research-summary.json">Download audit receipt (JSON)</a></details>`;
                }
                $('#research-summary').innerHTML = `<h3>Snapshot audit</h3>\
<div class="history-grid snapshot-counts">\
<div>\
<strong>${v.identity.catalog.toLocaleString()}</strong> <span>reconciled schools</span>\
</div>\
<div>\
<strong>${v.traffic.crashes.toLocaleString()}</strong> <span>crash records</span>\
</div>\
<div>\
<strong>${v.traffic.pedestrians.toLocaleString()}</strong> <span>pedestrian records</span>\
</div>\
</div>\
<details>\
<summary>Snapshot validation and sensitivity</summary>\
<p>${v.spatial_check.independent_brute_force_checks} independent buffer cross-checks; ${v.spatial_check.mismatches} mismatches. ${v.traffic.invalid_crash_coordinates.toLocaleString()} crashes without usable coordinates and ${v.traffic.unknown_or_invalid_age.toLocaleString()} pedestrian records with unknown/invalid ages. Scores and rankings not approved.</p>${mode === 'research' && v.composite ? `<p>${v.composite.complete_cases} complete research composites. Equal weights change the composite by ${v.composite.equal_weight_sensitivity_mean_absolute_points} points on average; 100 m / 300 m buffer sensitivity is documented in the analytics report.</p>` : ''}</details>`;
            }
            catch {
                if (e === epoch && $('#research-summary'))
                    $('#research-summary').textContent = 'Snapshot audit unavailable';
            }
        }
        const retrieved = data.sources.filter(s => s.status === 'downloaded; not normalized or verified' || s.snapshot_included).length;
        $('#source-summary').textContent = `${retrieved} of ${data.sources.length} source families ${realMode() ? 'are included in the verified build snapshot' : 'have acquisition receipts and files present'}. Data validation and approval of public scores are separate requirements.`;
        $('.source-directory > summary').textContent = `Browse all ${data.sources.length} publisher records`;
        $('#sources').innerHTML = data.sources.map(s => `<article class="source">\
<div>\
<a href="${safeLink(s.url)}" target="_blank" rel="noopener noreferrer">${displayEsc(s.name)}</a> \
<small>${displayEsc(s.role)}</small> ${realMode() ? sourcePeriodNote(s.id) : ''}${s.review_note ? `<small>${displayEsc(s.review_note)}</small> ` : ''}${s.refresh_warning ? `<small>${displayEsc(s.refresh_warning)}</small>` : ''}${s.downloads ? `<details>\
<summary>Publisher files</summary>${Object.entries(s.downloads).map(([name, url]) => `<p>\
<a href="${safeLink(url)}" target="_blank" rel="noopener noreferrer">${displayEsc(name.replaceAll('_', ' '))}</a>\
</p>`).join('')}</details>` : ''}</div>\
<span class="source-state">${esc(s.snapshot_included ? 'Bundled snapshot · reviewed in analysis' : sourceLabel(s.status))}</span>\
</article>`).join('');
        updateSourceFilter();
    }
    catch {
        if (e === epoch) {
            $('#sources').textContent = 'Source inventory unavailable. Try again.';
            $('#source-summary').textContent = 'Acquisition status unavailable.';
        }
    }
}

// #endregion

