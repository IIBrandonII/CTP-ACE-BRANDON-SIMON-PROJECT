// #region 03 · HEADER & RESPONSIVE NAVIGATION
// Desktop links remain unchanged; the mobile dock is a separate fixed landmark.
const masthead = document.querySelector('header');
function setupNavigation() {
    const nav = masthead.querySelector('nav');
    const dock = document.querySelector('.mobile-dock');
    if (!nav || !dock) return;
    nav.id = 'main-navigation';
    // Retain the desktop text wrapper and count layout from the previous release.
    for (const link of nav.querySelectorAll('a')) {
        const count = link.querySelector('b');
        const title = link.firstChild.textContent.trim();
        const copy = document.createElement('span');
        copy.className = 'nav-destination-copy';
        const label = document.createElement('span');
        label.className = 'nav-destination-title';
        label.textContent = title;
        copy.append(label);
        link.replaceChildren(copy);
        if (count) link.append(count);
    }
    const compact = matchMedia('(max-width: 1150px)');
    // Transfer keyboard focus when a viewport resize swaps navigation landmarks.
    function syncNavigation() {
        const from = compact.matches ? nav : dock;
        const to = compact.matches ? dock : nav;
        const focused = document.activeElement;
        if (from.contains(focused)) {
            const href = focused.closest('a')?.getAttribute('href');
            ([...to.querySelectorAll('a')].find(a => a.getAttribute('href') === href) || to.querySelector('a[aria-current=page]') || to.querySelector('a'))?.focus({preventScroll:true});
        }
    }
    if (compact.addEventListener) compact.addEventListener('change', syncNavigation);
    else compact.addListener(syncNavigation);
    dock.addEventListener('click', e => {
        if (e.target.closest('a') && !e.defaultPrevented && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) {
            // Focus the page, not a link in the previously viewed section.
            main.focus({preventScroll:true});
        }
    });
}
setupNavigation();
function syncMasthead() {
    document.documentElement.style.setProperty('--masthead-height', masthead.getBoundingClientRect().height + 'px');
}
syncMasthead();
if (window.ResizeObserver)
    new ResizeObserver(syncMasthead).observe(masthead);
else
    window.addEventListener('resize', syncMasthead);
function enhance() {}

// One actual glyph; its inline layout slot stays reserved during motion.
function setupWordmarkMotion() {
    const word = masthead.querySelector('.wordmark');
    const glyph = word?.querySelector('.wordmark-final');
    const toggle = masthead.querySelector('.logo-motion-toggle');
    if (!word || !glyph || !toggle || !glyph.animate) return;
    const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
    const compactLogo = matchMedia('(max-width: 1150px)');
    let paused = false, orbit = null, lastGeometry = '';
    function cancelOrbit() { orbit?.cancel(); orbit = null; lastGeometry = ''; }
    function updateOrbit() {
        const page = (location.hash.slice(1).split('/')[0] || ({'/explore':'map','/compare':'compare','/methodology':'method'}[location.pathname] || 'home'));
        const enabled = !reducedMotion.matches && !compactLogo.matches && page === 'home' && !document.hidden;
        masthead.toggleAttribute('data-logo-orbit', enabled);
        toggle.hidden = !enabled;
        if (!enabled || paused) { cancelOrbit(); return; }
        const letters = [...word.querySelectorAll('.wordmark-letter:not(.wordmark-final)')];
        const box = word.getBoundingClientRect();
        const geometry = [box.width, box.height, getComputedStyle(word).letterSpacing].join(':');
        if (orbit && geometry === lastGeometry) return;
        cancelOrbit(); lastGeometry = geometry;
        const g = glyph.getBoundingClientRect();
        const a = letters.map(l => l.getBoundingClientRect());
        const cx = g.left + g.width/2, cy = g.top + g.height/2;
        const left = a[0].left - cx - g.width/2 - 2;
        const top = Math.min(...a.map(r=>r.top)) - cy - g.height/2 - 2;
        const bottom = Math.max(...a.map(r=>r.bottom)) - cy + g.height/2 + 3;
        const r = Math.min(3, bottom-1, -top-1);
        if (r <= 0) return;
        // Clockwise rounded rectangle; mathematical geometry only, no drawn path.
        const segments = []; let x=0,y=0,total=0;
        function line(nx,ny) {
            const sx=x,sy=y,d=Math.hypot(nx-x,ny-y);
            if(d>0){segments.push({d,at:t=>[sx+(nx-sx)*t,sy+(ny-sy)*t]});total+=d;}
            x=nx;y=ny;
        }
        function arc(ax,ay,start) {
            const d=r*Math.PI/2;segments.push({d,at:t=>[ax+r*Math.cos(start+t*Math.PI/2),ay+r*Math.sin(start+t*Math.PI/2)]});total+=d;
            x=ax+r*Math.cos(start+Math.PI/2);y=ay+r*Math.sin(start+Math.PI/2);
        }
        line(0,bottom-r);arc(-r,bottom-r,0);line(left+r,bottom);arc(left+r,bottom-r,Math.PI/2);
        line(left,top+r);arc(left+r,top+r,Math.PI);line(-r,top);arc(-r,top+r,3*Math.PI/2);line(0,0);
        function position(distance){for(const s of segments){if(distance<=s.d)return s.at(distance/s.d);distance-=s.d;}return [0,0];}
        const frames=Array.from({length:121},(_,i)=>{
            const t=i/120, eased=t*t*(3-2*t), [dx,dy]=position(total*eased);
            return {offset:t*2/3,transform:`translate(${i===120?0:dx}px,${i===120?0:dy}px)`};
        });
        frames.push({offset:1,transform:'translate(0px,0px)'});
        orbit=glyph.animate(frames,{duration:3000,iterations:Infinity,easing:'linear'});
    }
    toggle.addEventListener('click',()=>{
        paused=!paused;
        masthead.toggleAttribute('data-motion-paused',paused);
        const label=paused?'Resume logo animation':'Pause logo animation';
        toggle.setAttribute('aria-label',label);toggle.textContent=label;
        updateOrbit();
        if (paused) glyph.getAnimations().forEach(animation => animation.cancel());
    });
    reducedMotion.addEventListener('change',updateOrbit);
    compactLogo.addEventListener('change',updateOrbit);
    window.addEventListener('hashchange',updateOrbit);
    document.addEventListener('visibilitychange',updateOrbit);
    if(window.ResizeObserver) new ResizeObserver(updateOrbit).observe(word);
    else window.addEventListener('resize',updateOrbit);
    updateOrbit();
}
setupWordmarkMotion();
