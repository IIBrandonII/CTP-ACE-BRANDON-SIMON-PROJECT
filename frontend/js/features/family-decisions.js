// Family decision tools. Share only public identifiers, and only on explicit request.
// No family profile, search terms, address, dates or research composite are included.
function comparisonShareTools() {
    return `<button type="button" class="secondary small" id="share-evidence-comparison">Share comparison</button><button type="button" class="secondary small" id="print-evidence-comparison">Print report</button><button class="secondary small" data-scroll="family-visit-checklist">Prepare a visit</button>`;
}
function comparisonSharePanel() {
    return `<p class="decision-caption">Share school selections, not a rating. Reports include the snapshot's reporting periods.</p><div id="comparison-share-panel" hidden><label>Comparison link<input id="comparison-share-url" type="url" readonly></label><button type="button" class="secondary small" id="copy-evidence-link">Copy link</button><p class="decision-caption">Anyone with this link can see the selected schools. It works on this site's evidence-mode deployment, not across unrelated local servers.</p><p id="comparison-share-status" role="status"></p></div>`;
}
function sharedComparisonIds(hash) {
    if (!hash.startsWith('#compare/shared/evidence/')) return null;
    const text = hash.slice('#compare/shared/evidence/'.length);
    if (text.length > 256) return null;
    const ids = text.split(',');
    return ids.length >= 2 && ids.length <= 4 && new Set(ids).size === ids.length && ids.every(id => /^[A-Za-z0-9_-]{1,64}$/.test(id)) ? ids : null;
}
function comparisonLink(base,ids){
    if(!/^https?:$/.test(base.protocol))return null;
    const hash='#compare/shared/evidence/'+ids.join(',');
    return sharedComparisonIds(hash)?base.origin+base.pathname+hash:null;
}
async function showSharedComparison(hash) {
    const routeEpoch = epoch, ids = sharedComparisonIds(hash);
    const panel = document.createElement('section');
    panel.className = 'shared-comparison-notice'; panel.setAttribute('aria-labelledby','shared-comparison-title');
    panel.innerHTML = '<h2 id="shared-comparison-title">Shared school selection</h2><p role="status">Checking the link against this catalog…</p>';
    $('.compare-page').prepend(panel);
    if (mode !== 'evidence' || !ids) {
        panel.querySelector('p').textContent = 'This link is invalid or requires evidence mode. Your current selection has not changed.'; return;
    }
    try {
        const response = await api('compare?ids=' + encodeURIComponent(ids.join(',')));
        if (epoch !== routeEpoch || location.hash !== hash) return;
        if (response.mode !== 'evidence' || response.schools?.length !== ids.length || response.schools.some((s,i)=>s.id!==ids[i] || typeof s.name!=='string')) throw Error('Invalid records');
        panel.innerHTML = `<h2 id="shared-comparison-title">Open a shared comparison</h2><p>These schools were selected by the sender, not recommended by Scholytics. Loading them replaces your current comparison selection.</p><ul>${response.schools.map(s=>`<li>${displayEsc(s.name)}</li>`).join('')}</ul><div class="decision-actions"><button type="button" id="load-shared-selection">Load these schools</button><a class="button secondary" href="#compare">Keep my selection</a></div>`;
        panel.querySelector('#load-shared-selection').addEventListener('click',()=>{
            if(epoch!==routeEpoch || location.hash!==hash)return;
            chosen = [...ids]; persistShortlist();
            updateCount();go('compare');
        });
    } catch {
        if(epoch===routeEpoch && panel.isConnected)panel.querySelector('p').textContent='Some schools are unavailable in this snapshot, or the catalog could not be reached. Your selection has not changed.';
    }
}
function sourcePeriodNote(id){
    // Periods represented by the frozen analysis, not publication/retrieval timestamps.
    const periods={collisions:'2023-2025 collision cohort',persons:'2023-2025 pedestrian cohort',ssec:'2024-25 incident rate used in comparison',air:'2024 community district PM2.5',survey:'2026 guardian survey',directory:'Fall 2026 directory mentions',elementary_zones:'2024-25 zone boundaries',middle_zones:'2024-25 zone boundaries'};
    return periods[id]?`<small class="source-period-note">Evidence period: ${esc(periods[id])} · historical snapshot, not live status.</small>`:'';
}
document.addEventListener('click',async e=>{
    const b=e.target.closest('#share-evidence-comparison,#copy-evidence-link,#print-evidence-comparison');if(!b||mode!=='evidence')return;
    if(b.id==='print-evidence-comparison'){if($('#comparison table'))window.print();return;}
    const panel=$('#comparison-share-panel'), field=$('#comparison-share-url'), status=$('#comparison-share-status');if(!panel||!field)return;
    if(b.id==='share-evidence-comparison'){
        const url=comparisonLink(location,chosen);if(!url||!$('#comparison table'))return;
        field.value=url;panel.hidden=false;field.focus();field.select();return;
    }
    try {if(!navigator.clipboard?.writeText)throw Error('Clipboard unavailable');await navigator.clipboard.writeText(field.value);if(status.isConnected)status.textContent='Link copied.';}
    catch {if(field.isConnected){field.focus();field.select();status.textContent='Automatic copy unavailable. Copy the selected link manually.';}}
});

// Public school profiles use only a catalog identifier; no search or family state.
function publicProfileId(hash) {
    const match = /^#map\/school\/([A-Za-z0-9_-]{1,64})$/.exec(hash);
    return match ? match[1] : null;
}
function publicProfileLink(base, id) {
    const hash = '#map/school/' + id;
    return /^https?:$/.test(base.protocol) && publicProfileId(hash) ? base.origin + base.pathname + hash : null;
}
function schoolProfileActions(s) {
    if (mode !== 'evidence') return '';
    return `<div class="profile-actions"><button type="button" class="secondary" id="download-school-evidence">Download evidence summary</button>${publicProfileLink(location,s.id) ? '<button type="button" class="secondary" id="share-school-profile">Share school profile</button>' : ''}<div id="school-profile-share" hidden><label>School profile link<input id="school-profile-url" type="url" readonly></label><button type="button" class="secondary" id="copy-school-profile">Copy link</button><p class="decision-caption">Includes only the public school identifier. The recipient needs access to this site's evidence-mode deployment.</p></div><p id="school-profile-status" role="status"></p></div>`;
}
function schoolEvidenceSummary(s) {
    const clean = value => String(value ?? 'Not reported').replace(/[\r\n]+/g, ' ');
    const lines = ['SCHOLYTICS | School evidence summary',clean(s.name),'School identifier: '+clean(s.id),'Borough: '+clean(s.borough),'Address: '+clean(s.address),'Snapshot: '+clean(s.period),'','Independent academic research. Historical observations are not a safety rating, prediction or admissions recommendation. Missing means unknown, not zero. Confirm current information with the school.',''];
    const measures = evidenceMeasures(s);
    lines.push(`${observedCount(s)} of ${measures.length} evidence measures reported. Coverage is not a measure of school quality.`,'');
    for (const m of measures) lines.push(m.name+': '+(present(m.value)?clean(m.value):'Not reported'),m.scope,'Ask: '+m.question,'');
    lines.push('Official sources:','NYC Public Schools: https://www.schools.nyc.gov/','NYC Open Data: https://opendata.cityofnewyork.us/','New York State Education Department: https://www.nysed.gov/','Consult the Scholytics Methodology & Data Sources for full source records and limitations.','');
    return displayText(lines.join('\n'));
}
document.addEventListener('click', async e => {
    const button=e.target.closest('#download-school-evidence,#share-school-profile,#copy-school-profile');
    if (!button || mode !== 'evidence' || !dialog.open || !currentDetailSchool) return;
    const school=currentDetailSchool, status=$('#school-profile-status');
    if (button.id==='download-school-evidence') {
        const url=URL.createObjectURL(new Blob([schoolEvidenceSummary(school)],{type:'text/plain;charset=utf-8'}));
        const a=document.createElement('a');a.href=url;a.download='scholytics-school-evidence.txt';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
        status.textContent='Evidence summary downloaded.';return;
    }
    const field=$('#school-profile-url'),panel=$('#school-profile-share');
    const link=publicProfileLink(location,school.id);if(!link||!field||!panel)return;
    if (button.id==='share-school-profile') {field.value=link;panel.hidden=false;field.focus();field.select();return;}
    try {if(!navigator.clipboard?.writeText)throw Error('Clipboard unavailable');await navigator.clipboard.writeText(link);if(status.isConnected)status.textContent='Link copied.';}
    catch {if(field.isConnected){field.focus();field.select();status.textContent='Automatic copy unavailable. Copy the selected link manually.';}}
});
