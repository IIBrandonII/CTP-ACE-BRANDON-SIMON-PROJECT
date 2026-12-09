function dataModeLabel() { return mode === 'demo' ? 'Fictional demonstration' : mode === 'research' ? 'Local exploratory research' : mode === 'evidence' ? 'Source-linked evidence' : 'Reviewed identities'; }
// #region 02 · SHARED UTILITIES & ACCESSIBILITY
// Pagination, motion preferences, source status and safe links.

let pageOffset = 0;
let pageSize = 250;
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
let idleTimer;
function activity() {
    document.body.classList.add('motion-idle-wait');
    clearTimeout(idleTimer);
    if (!document.hidden)
        idleTimer = setTimeout(() => document.body.classList.remove('motion-idle-wait'), 1400);
}
for (const event of ['scroll', 'wheel', 'touchstart', 'pointerdown', 'pointermove', 'keydown'])
    window.addEventListener(event, activity, { passive: true });
document.addEventListener('visibilitychange', activity);
activity();
const sourceLabel = v => ({ 'bundled snapshot': 'Bundled · integrity checked', 'download failed': 'Retrieval unsuccessful', 'manual download required': 'Manual retrieval required', 'downloaded; not normalized or verified': 'Retrieved; validation pending', 'not downloaded': 'Not retrieved', 'acquisition manifest invalid': 'Manifest needs repair', 'invalid acquisition receipt': 'Invalid receipt', 'incomplete acquisition receipt': 'Incomplete receipt', 'downloaded file missing or unavailable': 'Source file missing', 'downloaded file checksum mismatch': 'Checksum mismatch', 'downloaded file unreadable': 'Source file unreadable' }[v] || 'Status unavailable');
const programLabel = v => ({ available: 'Available (demo)', unavailable: 'Not offered (demo)', unknown: 'Not verified' }[v] || 'Not verified');
const safeLink = u => {
    try {
        const a = new URL(u);
        return a.protocol === 'https:' ? esc(a.href) : '#';
    }
    catch {
        return '#';
    }
};
function motion(el, frames, options) {
    if (!reduced() && el?.animate)
        el.animate(frames, options);
}

// #endregion

