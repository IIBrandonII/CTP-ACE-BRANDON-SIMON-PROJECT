// NYC School Safety Map: everything that runs in the browser.
// APP (schools, trend, config) is written into the page by school_safety_map.py. Folium only provides the
// map, tiles and heatmap; school dots, popups (built on click), panels, charts and compare live here.
(function () {
  "use strict";
  const { schools: SCHOOLS, trend: TREND, config: CFG, zipAreas: ZIP_AREAS } = window.APP;
  const BY_DBN = Object.fromEntries(SCHOOLS.map(s => [s.dbn, s]));
  let map;

  // ---------------------------------------------------------------- helpers
  const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = n => Number(n).toLocaleString("en-US");
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const median = arr => { const a = arr.filter(v => v !== null).sort((x, y) => x - y); return a[Math.floor(a.length / 2)]; };
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} },
    del(k) { try { localStorage.removeItem(k); } catch (e) {} },
  };
  function milesBetween(lat1, lon1, lat2, lon2) {
    const r = Math.PI / 180;
    const a = Math.sin((lat2 - lat1) * r / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin((lon2 - lon1) * r / 2) ** 2;
    return 2 * 3958.8 * Math.asin(Math.sqrt(a));
  }
  // "P.S./I.S. 30" -> "ps is 30", "is30" -> "is 30", so people can type names loosely
  function normalize(t) {
    return String(t).toLowerCase().normalize("NFD").replace(/[.'’]/g, "")
      .replace(/([a-z])([0-9])/g, "$1 $2").replace(/([0-9])([a-z])/g, "$1 $2").replace(/[^a-z0-9]+/g, " ").trim();
  }
  const CITY = {
    zipRate: median(SCHOOLS.map(s => s.zipRate)),
    s311: median(SCHOOLS.map(s => s.s311t)),
    nearInv: median(SCHOOLS.map(s => s.nearInv)),
  };

  // plain-word ratings: scores are percentiles among schools, so these are fifths of all schools
  const WORDS = {
    traffic: ["Much less safe than most", "Less safe than most", "About average", "Safer than most", "Much safer than most"],
    food: ["Many more violations", "More violations than most", "About average", "Cleaner than most", "Much cleaner than most"],
  };
  function rating(score, kind) {
    if (score === null || score === undefined) return '<span class="pill na">No data</span>';
    const b = score >= 80 ? 5 : score >= 60 ? 4 : score >= 40 ? 3 : score >= 20 ? 2 : 1;
    return '<span class="pill r' + b + '">' + WORDS[kind][b - 1] + "</span>";
  }

  function scoreColor(v) {
    const stops = CFG.stops, i = v <= 50 ? 0 : 1, t = (v - i * 50) / 50;
    const hex = h => [1, 3, 5].map(k => parseInt(h.slice(k, k + 2), 16));
    const a = hex(stops[i]), b = hex(stops[i + 1]);
    return "rgb(" + a.map((x, k) => Math.round(x + (b[k] - x) * t)).join(",") + ")";
  }

  // ---------------------------------------------------------------- popups (built when opened)
  function popupHtml(s) {
    const academics = [];
    if (s.pass !== null) academics.push("<b>" + s.pass + "%</b> of students pass their courses");
    if (s.grad !== null) academics.push("<b>" + s.grad + "%</b> graduate in four years");
    if (s.classSize !== null) academics.push("Average class: <b>" + s.classSize + "</b> students");
    const overview =
      '<div class="row"><div class="lbl">Walk to school ' + rating(s.score, "traffic") + "</div>" +
      "<p>" + fmt(s.nearInv) + " young people were in crashes within a 5-minute walk over the last five years" +
      (s.nearCom ? ", " + fmt(s.nearCom) + " on school commutes" : "") + ". The typical school has " + fmt(CITY.nearInv) + ".</p></div>" +
      '<div class="row"><div class="lbl">Cafeteria ' + rating(s.food, "food") + "</div><p>" +
      (s.food === null ? "No health inspections found for this building."
        : fmt(s.insp) + " inspections, " + (s.crit ? fmt(s.crit) + " critical issue" + (s.crit === 1 ? "" : "s") : "no critical issues") + ".") +
      "</p></div>" +
      (academics.length ? '<div class="row"><div class="lbl">School</div><p>' + academics.join("<br>") + "</p></div>" : "");

    const groups = Object.entries(s.s311).sort((a, b) => b[1] - a[1]);
    const traffic =
      "<h4>Within " + CFG.radius + " mi, last five years</h4><dl>" +
      "<dt>Young people in crashes</dt><dd>" + fmt(s.nearInv) + "</dd>" +
      "<dt>Injured</dt><dd>" + fmt(s.nearInj) + "</dd>" +
      "<dt>Died</dt><dd>" + fmt(s.nearKill) + "</dd>" +
      "<dt>On school commutes</dt><dd>" + fmt(s.nearCom) + "</dd>" +
      "<dt>Rank (1 = lowest risk)</dt><dd>#" + s.rank + " of " + SCHOOLS.length + "</dd></dl>" +
      "<h4>ZIP " + s.zip + "</h4>" +
      (s.zipRate === null ? '<p class="note">Too few children live here for a fair per-child rate.</p>'
        : "<dl><dt>Young crash victims per 1,000 children</dt><dd>" + s.zipRate + "</dd><dt>City median</dt><dd>" + CITY.zipRate + "</dd></dl>") +
      "<h4>Street conditions (311, last 12 months)</h4><dl>" +
      groups.map(([g, n]) => "<dt>" + esc(g) + "</dt><dd>" + fmt(n) + "</dd>").join("") + "</dl>" +
      '<p class="note">' + fmt(s.s311t) + " complaints nearby; the typical school has " + fmt(CITY.s311) + ".</p>";

    let food;
    if (s.food === null) food = '<p class="note">No cafeteria inspections were found for this building.</p>';
    else {
      food = "<h4>Health inspections, " + esc(CFG.foodPeriod) + "</h4><dl>" +
        "<dt>Inspections</dt><dd>" + s.insp + "</dd><dt>Critical violations</dt><dd>" + s.crit + "</dd>" +
        "<dt>Other violations</dt><dd>" + s.gen + "</dd>" +
        "<dt>Latest inspection</dt><dd>" + esc(s.fLast) + "</dd>" +
        "<dt>Found then</dt><dd>" + (s.fLastV ? s.fLastV + " violation" + (s.fLastV === 1 ? "" : "s") : "Nothing") + "</dd></dl>" +
        (s.pest ? '<p class="warn">Mice, rats or roaches noted at ' + s.pest + " inspection" + (s.pest === 1 ? "" : "s") + "</p>" : "") +
        (s.fCrit ? '<p class="note">Latest critical issue (' + esc(s.fCritDate) + "): " + esc(s.fCrit) + "</p>" : "");
    }

    const tiles = [];
    const tile = (v, label) => v === null ? "" : '<div class="tile"><b>' + v + "%</b><span>" + label + "</span></div>";
    tiles.push(tile(s.pass, "pass their courses"), tile(s.ela, "proficient in English"), tile(s.math, "proficient in math"),
               tile(s.grad, "graduate in 4 years"), tile(s.college, "college or career ready"), tile(s.attend, "attendance"),
               tile(s.feelSafe ?? s.hsSafe, "students feel safe"));
    const facts = [["Students", s.students !== null ? fmt(s.students) : ""], ["Average class", s.classSize ?? ""],
                   ["Grades", s.grades], ["Hours", s.hours], ["Focus", s.focus]].filter(f => f[1] !== "");
    const school =
      (tiles.join("") ? '<div class="tiles">' + tiles.join("") + "</div>" : "") +
      "<h4>About</h4><dl>" + facts.map(([k, v]) => "<dt>" + k + "</dt><dd>" + esc(v) + "</dd>").join("") + "</dl>" +
      (s.hl ? '<p class="note">' + esc(s.hl) + "</p>" : "") +
      (s.ap ? "<h4>AP courses</h4><p class='note'>" + esc(s.ap) + "</p>" : "") +
      (s.lang ? "<h4>Languages</h4><p class='note'>" + esc(s.lang) + "</p>" : "") +
      (s.next.length ? "<h4>Where students go next</h4><ol>" + s.next.map(([n, d]) =>
        "<li>" + (d ? '<a href="#' + d + '" data-act="goto" data-dbn="' + d + '">' + esc(n) + "</a>" : esc(n)) + "</li>").join("") + "</ol>" : "");

    const tabs = [["overview", "Overview", overview], ["traffic", "Traffic", traffic], ["food", "Food", food], ["school", "School", school]];
    return '<div class="pop" data-dbn="' + s.dbn + '">' +
      '<span class="name">' + esc(s.name) + "</span>" +
      '<span class="meta">' + esc(s.level) + " school &middot; " + esc(s.borough) + (s.grades ? " &middot; grades " + esc(s.grades) : "") + "</span>" +
      '<div class="tabs" role="tablist">' + tabs.map(([id, label], i) =>
        '<button role="tab" data-act="tab" data-tab="' + id + '" aria-selected="' + (i === 0) + '">' + label + "</button>").join("") + "</div>" +
      tabs.map(([id, , body], i) => '<div class="panel" data-panel="' + id + '"' + (i ? " hidden" : "") + ">" + body + "</div>").join("") +
      '<div class="actions"><button class="btn ghost" data-act="compare" data-dbn="' + s.dbn + '">+ Compare</button>' +
      (s.web ? '<a class="btn ghost" style="text-decoration:none" href="' + esc(s.web) + '" target="_blank" rel="noopener">Website</a>' : "") +
      '<button class="btn ghost" data-act="copy" data-dbn="' + s.dbn + '">Copy link</button></div></div>';
  }

  const POPUP_OPTS = { maxWidth: 340, minWidth: 250, autoPanPadding: [12, 12] };
  let viewChosen = false;  // becomes true once the map is moved on purpose (see the startup code)
  function focusSchool(s) {
    viewChosen = true;
    document.querySelector(".folium-map").scrollIntoView({ behavior: "smooth", block: "nearest" });
    map.stop();  // cancel any running animation so its "moveend" can't open the popup early
    map.flyTo([s.lat, s.lon], 16, { duration: 1 });
    map.once("moveend", () => L.popup(POPUP_OPTS).setLatLng([s.lat, s.lon]).setContent(popupHtml(s)).openOn(map));
  }

  // ---------------------------------------------------------------- markers and map panel
  // ---------------------------------------------------------------- ZIP code areas
  // Outlines group the schools by ZIP code; clicking one lists its schools and its crash numbers.
  const ZIP_RATE_MEDIAN = median(ZIP_AREAS.features.map(f => f.properties.rate).filter(r => r !== null));
  const ZIP_STYLE = { color: "#5a6b80", weight: 1, opacity: 0.45, fillColor: "#10243e", fillOpacity: 0.02 };
  const ZIP_HOVER = { weight: 2.5, opacity: 0.9, fillOpacity: 0.08 };
  const ZIP_PICKED = { color: "#1c5cab", weight: 3, opacity: 1, fillColor: "#2a78d6", fillOpacity: 0.07 };
  let zipLayer, pickedZip = null;
  const zipStyle = f => f.properties.id === filter.zip ? ZIP_PICKED : ZIP_STYLE;

  function zipPopupHtml(p) {
    const schools = p.schools.map(d => BY_DBN[d]).filter(Boolean);
    const others = p.zips.filter(z => z !== p.id);
    return '<div class="pop zip-pop"><span class="name">ZIP ' + esc(p.id) + "</span>" +
      '<span class="meta">' + esc(p.borough || "New York City") + (others.length ? " &middot; also covers " + others.map(esc).join(", ") : "") + "</span>" +
      "<h4>Young people in crashes, last five years</h4><dl>" +
      "<dt>Crashes involving under-18s</dt><dd>" + fmt(p.crashes) + "</dd>" +
      "<dt>Share of the city's total</dt><dd>" + p.pctCity + "%</dd>" +
      "<dt>Per 1,000 children who live here</dt><dd>" + (p.rate === null ? "n/a" : p.rate) + "</dd>" +
      "<dt>City median per 1,000</dt><dd>" + ZIP_RATE_MEDIAN + "</dd></dl>" +
      (p.rate === null ? '<p class="note">Too few children live here for a fair per-child rate.</p>' : "") +
      "<h4>" + (schools.length ? schools.length + " school" + (schools.length === 1 ? "" : "s") + " in this ZIP" : "No mapped schools here") + "</h4>" +
      (schools.length ? '<ul class="school-list">' + schools.map(s =>
        '<li data-act="goto" data-dbn="' + s.dbn + '"><span class="nm">' + esc(s.name) + '<span class="where">' + esc(s.level) +
        "</span></span>" + rating(s.score, "traffic") + "</li>").join("") + "</ul>" : "") +
      (schools.length ? '<div class="actions"><button class="btn ghost" data-act="zip-only" data-zip="' + esc(p.id) + '">' +
        (filter.zip === p.id ? "Show all schools again" : "Show only these schools") + "</button></div>" : "") + "</div>";
  }
  function buildZipLayer() {
    zipLayer = L.geoJSON(ZIP_AREAS, {
      style: zipStyle,
      onEachFeature: (f, layer) => layer.on({
        mouseover: () => layer.setStyle(ZIP_HOVER),
        mouseout: () => zipLayer.resetStyle(layer),
        click: e => {
          if (map.getContainer().classList.contains("picking")) return;  // "pick a spot" uses this click instead
          L.popup(POPUP_OPTS).setLatLng(e.latlng).setContent(zipPopupHtml(f.properties)).openOn(map);
        },
      }),
    }).addTo(map);
  }
  function setZipFilter(zip) {
    filter.zip = zip;
    document.getElementById("f-zip").value = zip;
    document.getElementById("filters").open = true;
    applyFilters();
    zipLayer.setStyle(zipStyle);
    if (zip) {
      const area = zipLayer.getLayers().find(l => l.feature.properties.id === zip);
      if (area) { map.closePopup(); map.fitBounds(area.getBounds(), { padding: [30, 30] }); area.bringToBack(); }
    }
  }

  const levelLayers = {};
  let starLayer, radiusLayer = null, colorField = "score";

  function styleFor(s) {
    const v = s[colorField];
    return v === null || v === undefined
      ? { fillColor: "#ffffff", fillOpacity: 1, dashArray: "2 2", color: "#6b7685", opacity: 1 }
      : { fillColor: scoreColor(v), fillOpacity: 0.95, dashArray: null, color: "#3d4450", opacity: 0.55 };
  }
  function recolor() { SCHOOLS.forEach(s => s.marker.setStyle(styleFor(s))); }
  function sizeDots() {
    const z = map.getZoom(), r = z >= 15 ? 9 : z >= 13 ? 7 : z >= 12 ? 5.5 : 4.5;
    SCHOOLS.forEach(s => s.marker.setRadius(r));
  }

  function buildMarkers() {
    SCHOOLS.forEach(s => {
      const layer = levelLayers[s.level] = levelLayers[s.level] || L.layerGroup().addTo(map);
      s.marker = L.circleMarker([s.lat, s.lon], { radius: 4.5, weight: 1, ...styleFor(s) })
        .bindTooltip(esc(s.name))
        .bindPopup(() => popupHtml(s), POPUP_OPTS)
        .addTo(layer);
    });
    starLayer = L.layerGroup(SCHOOLS.filter(s => s.top).map(s =>
      L.marker([s.lat, s.lon], {
        icon: L.divIcon({ html: '<div class="top-star">&#9733;</div>', className: "", iconSize: [22, 22], iconAnchor: [11, 11] }),
        zIndexOffset: 1000, title: s.name,
      }).bindPopup(() => popupHtml(s), POPUP_OPTS))).addTo(map);
  }

  function addMapPanel() {
    const toggles = [
      ...Object.keys(levelLayers).sort().map(l => ({ key: "level:" + l, label: l + " schools", on: true })),
      { key: "stars", label: "&#9733; " + CFG.topN + " lowest traffic risk", on: true },
      { key: "zips", label: "ZIP code areas", on: true },
      { key: "heat", label: "Crash heatmap (under 18)", on: false },
      { key: "radius", label: CFG.radius + " mi around schools", on: false },
    ];
    const ctl = L.control({ position: "topright" });
    ctl.onAdd = function () {
      const div = L.DomUtil.create("div", "map-panel");
      div.innerHTML =
        '<h5 class="key-title">Traffic safety</h5>' +
        '<div class="ramp"></div><div class="ends"><span>Higher risk</span><span>Safer</span></div>' +
        "<details" + (window.innerWidth > 860 ? " open" : "") + "><summary>Options</summary>" +
        "<section><h5>Color schools by</h5>" +
        '<label><input type="radio" name="color-by" value="score" checked> Traffic safety</label>' +
        '<label><input type="radio" name="color-by" value="food"> Cafeteria food safety</label>' +
        '<div class="nodata"><i></i> No data for this school</div></section>' +
        "<section><h5>Show on map</h5>" + toggles.map(t =>
          '<label><input type="checkbox" data-layer="' + t.key + '"' + (t.on ? " checked" : "") + "> " + t.label + "</label>").join("") +
        "</section></details>";
      L.DomEvent.disableClickPropagation(div);
      L.DomEvent.disableScrollPropagation(div);
      div.addEventListener("change", e => {
        const t = e.target;
        if (t.name === "color-by") {
          colorField = t.value;
          recolor();
          div.querySelector(".key-title").textContent = t.parentNode.textContent.trim();
        } else if (t.dataset.layer) {
          const layer = layerFor(t.dataset.layer);
          if (t.checked) map.addLayer(layer); else map.removeLayer(layer);
        }
      });
      return div;
    };
    ctl.addTo(map);
  }
  function layerFor(key) {
    if (key.startsWith("level:")) return levelLayers[key.slice(6)];
    if (key === "stars") return starLayer;
    if (key === "heat") return window[CFG.heat];
    if (key === "zips") return zipLayer;
    if (!radiusLayer) {  // 830 circles: only built if someone asks for them
      radiusLayer = L.layerGroup(SCHOOLS.map(s => L.circle([s.lat, s.lon], {
        radius: CFG.radius * 1609.34, color: scoreColor(s.score), weight: 1, fillOpacity: 0.06, interactive: false })));
    }
    return radiusLayer;
  }

  // ---------------------------------------------------------------- filters + top list
  const filter = { borough: "", level: "", focus: "", zip: "", safer: false };
  let topShown = 5;
  function matches(s) {
    return (!filter.borough || s.borough === filter.borough) &&
      (!filter.level || s.level.includes(filter.level)) &&
      (!filter.focus || s.focus.includes(filter.focus)) &&
      (!filter.zip || s.area === filter.zip) &&
      (!filter.safer || s.score >= 60);
  }
  function setupFilters() {
    const opts = (id, all, values) => {
      document.getElementById(id).innerHTML = '<option value="">' + all + "</option>" +
        values.map(v => '<option value="' + esc(v) + '">' + esc(v) + "</option>").join("");
    };
    opts("f-borough", "All boroughs", [...new Set(SCHOOLS.map(s => s.borough))].sort());
    opts("f-level", "All levels", ["Middle", "High"]);
    opts("f-focus", "Any focus", [...new Set(SCHOOLS.flatMap(s => s.focus.split(", ")))].sort());
    opts("f-zip", "Any ZIP code", ZIP_AREAS.features.filter(f => f.properties.schools.length)
      .map(f => f.properties.id).sort());
    const read = () => {
      filter.borough = document.getElementById("f-borough").value;
      filter.level = document.getElementById("f-level").value;
      filter.focus = document.getElementById("f-focus").value;
      filter.safer = document.getElementById("f-safer").checked;
      if (filter.zip !== document.getElementById("f-zip").value) { setZipFilter(document.getElementById("f-zip").value); return; }
      topShown = 5;
      applyFilters();
    };
    document.getElementById("filters").addEventListener("change", read);
  }
  function applyFilters() {
    let shown = 0;
    SCHOOLS.forEach(s => {
      const layer = levelLayers[s.level], on = matches(s);
      if (on) { shown++; if (!layer.hasLayer(s.marker)) layer.addLayer(s.marker); }
      else layer.removeLayer(s.marker);
    });
    document.getElementById("f-count").textContent = "Showing " + fmt(shown) + " of " + fmt(SCHOOLS.length) + " schools";
    renderTopList();
  }
  function renderTopList() {
    const list = SCHOOLS.filter(matches).sort((a, b) => a.rank - b.rank);
    const where = filter.zip ? " in ZIP " + filter.zip : filter.borough ? " in " + filter.borough : "";
    document.getElementById("top-title").textContent = "Lowest traffic risk nearby" + where;
    document.getElementById("top-list").innerHTML = list.length ? list.slice(0, topShown).map(s =>
      '<li data-act="goto" data-dbn="' + s.dbn + '"><span class="nm">' + esc(s.name) +
      '<span class="where">' + esc(s.borough) + " &middot; " + esc(s.level) + "</span></span>" + rating(s.score, "traffic") + "</li>").join("")
      : '<li class="empty">No schools match these filters.</li>';
    const more = document.getElementById("top-more");
    more.hidden = list.length <= 5;
    more.textContent = topShown < list.length ? "Show more" : "Show fewer";
    more.onclick = () => { topShown = topShown < list.length ? topShown + 10 : 5; renderTopList(); };
  }

  // ---------------------------------------------------------------- schools near you
  // Location is only requested after the user clicks "Use my location". The cookie stores just that
  // choice, never the coordinates; typed addresses go to NYC Planning GeoSearch.
  const CONSENT = "location_consent";
  let youLayer = null, watchId = null, bestFix = null, userPlaced = false;
  const getConsent = () => (document.cookie.match(/(?:^|; )location_consent=(granted)/) || [])[1] || store.get(CONSENT);
  function setConsent() {
    document.cookie = CONSENT + "=granted; max-age=" + CFG.consentDays * 86400 + "; path=/; SameSite=Lax";
    store.set(CONSENT, "granted");
  }
  function forgetConsent() {
    document.cookie = CONSENT + "=; max-age=0; path=/; SameSite=Lax";
    store.del(CONSENT);
    stopWatching();
    if (youLayer) { youLayer.remove(); youLayer = null; }
    renderNearYou("ask");
  }
  const locationForm = () =>
    '<form id="addr-form"><input name="q" placeholder="Address, ZIP or place" aria-label="Address, ZIP or place">' +
    '<button class="btn">Go</button></form>' +
    '<div class="fine" style="margin-top:4px"><a href="#" data-act="pick">Or pick a spot on the map</a></div>' +
    '<details class="fine"><summary>How we use your location</summary>Your browser asks before sharing your location. ' +
    "It is only used on this page to find nearby schools and is never sent anywhere. If you say yes, a cookie remembers " +
    "that for " + CFG.consentDays + " days (not where you are). Typed addresses are looked up with NYC Planning GeoSearch.</details>";

  function renderNearYou(state, extra) {
    const box = document.getElementById("near-you");
    const forget = getConsent() ? '<div class="fine" style="margin-top:6px"><a href="#" data-act="forget">Forget my location choice</a></div>' : "";
    if (state === "ask") {
      box.innerHTML = '<div class="ny-title">Find schools near you</div>' +
        '<button class="btn use-loc" data-act="locate">&#10148; Use my location</button><div class="or">or</div>' + locationForm();
    } else if (state === "message") {
      box.innerHTML = extra;
    } else if (state === "error") {
      box.innerHTML = '<div class="ny-title">Couldn\'t get your location</div><p class="fine">' + esc(extra) + "</p>" + locationForm() + forget;
    } else if (state === "results") {
      box.innerHTML = extra + locationForm() + forget;
    }
  }
  function stopWatching() { if (watchId !== null) navigator.geolocation.clearWatch(watchId); watchId = null; }
  function locateUser() {
    if (!navigator.geolocation) { renderNearYou("error", "This browser doesn't support location."); return; }
    stopWatching(); bestFix = null; userPlaced = false;
    renderNearYou("message", "Finding your location...");
    // browsers often hand back a rough or cached fix first, so watch briefly and keep the most accurate one
    watchId = navigator.geolocation.watchPosition(pos => {
      if (userPlaced) return;
      const c = pos.coords;
      if (bestFix && c.accuracy >= bestFix.accuracy) return;
      const first = !bestFix;
      bestFix = { lat: c.latitude, lon: c.longitude, accuracy: c.accuracy };
      showNearby(bestFix.lat, bestFix.lon, bestFix.accuracy, first, null);
      if (c.accuracy <= 50) stopWatching();
    }, err => {
      if (bestFix) return;
      stopWatching();
      renderNearYou("error", err.code === 1 ? "Location is blocked for this page in your browser settings. You can type an address instead."
                                            : "Your browser couldn't tell where you are. You can type an address instead.");
    }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
    setTimeout(stopWatching, 20000);
  }
  function accuracyText(m, label) {
    if (m === null) return (label ? "Near " + esc(label) + "." : "Location set by you.") + " Drag the blue dot to adjust.";
    const shown = m < 1000 ? "about " + Math.round(m) + " m" : "about " + (m / 1609.34).toFixed(1) + " mi";
    return m > 500 ? "Your browser could only estimate your location (" + shown + "). If it's wrong, type your address below."
                   : "Accurate to " + shown + ". Not right? Drag the blue dot.";
  }
  function showNearby(lat, lon, accuracy, zoom, label) {
    const near = SCHOOLS.filter(matches).map(s => ({ s, d: milesBetween(lat, lon, s.lat, s.lon) }))
      .sort((a, b) => a.d - b.d).slice(0, CFG.nearN);
    if (!near.length || (near[0].d > 10 && accuracy !== null)) {
      renderNearYou("results", '<div class="ny-title">No schools nearby</div><p class="fine">' +
        (near.length ? "You seem to be outside NYC." : "No schools match your filters.") + "</p>");
      return;
    }
    if (youLayer) youLayer.remove();
    const dot = L.marker([lat, lon], { draggable: true, zIndexOffset: 2000, title: "You are here (drag to adjust)",
      icon: L.divIcon({ className: "you-dot", iconSize: [18, 18] }) });
    dot.on("dragend", () => { stopWatching(); userPlaced = true; const p = dot.getLatLng(); showNearby(p.lat, p.lng, null, false, null); });
    const parts = [L.circle([lat, lon], { radius: CFG.nearMiles * 1609.34, color: css("--accent"), weight: 1, dashArray: "4 4", fill: false, interactive: false }), dot];
    if (accuracy !== null) parts.unshift(L.circle([lat, lon], { radius: accuracy, stroke: false, fillColor: css("--accent"), fillOpacity: 0.15, interactive: false }));
    youLayer = L.layerGroup(parts).addTo(map);
    renderNearYou("results", '<div class="ny-title">Schools near you</div><p class="fine" style="margin:0 0 6px">' + accuracyText(accuracy, label) + "</p>" +
      '<ul class="school-list">' + near.map(({ s, d }) =>
        '<li data-act="goto" data-dbn="' + s.dbn + '"><span class="nm">' + esc(s.name) + '<span class="where">' + d.toFixed(2) +
        " mi &middot; " + esc(s.level) + "</span></span>" + rating(s.score, "traffic") + "</li>").join("") + "</ul>");
    if (zoom) viewChosen = true;
    if (zoom) map.fitBounds(L.latLngBounds([[lat, lon], ...near.map(({ s }) => [s.lat, s.lon])]).pad(0.2));
  }
  function setManual(lat, lon, label) { stopWatching(); userPlaced = true; showNearby(lat, lon, null, true, label); }
  function lookupAddress(q) {
    q = q.trim();
    if (!q) return;
    renderNearYou("message", "Looking up " + esc(q) + "...");
    fetch("https://geosearch.planninglabs.nyc/v2/search?size=1&text=" + encodeURIComponent(q))
      .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(data => {
        const f = data.features && data.features[0];
        if (!f) { renderNearYou("error", "No NYC match for \"" + q + "\". Try a street address, ZIP code or landmark."); return; }
        setManual(f.geometry.coordinates[1], f.geometry.coordinates[0], f.properties.label || q);
      })
      .catch(() => renderNearYou("error", "Address search isn't available right now."));
  }
  function pickOnMap() {
    const box = map.getContainer();
    box.classList.add("picking");
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
    renderNearYou("message", '<div class="ny-title">Click the map where you are</div><a href="#" class="fine" data-act="cancel-pick">Cancel</a>');
    map.off("click", pickHandler);
    map.once("click", pickHandler);
  }
  function pickHandler(e) { map.getContainer().classList.remove("picking"); setManual(e.latlng.lat, e.latlng.lng, null); }

  // ---------------------------------------------------------------- compare
  const COMPARE_MAX = CFG.compareMax;
  let compareList = [];
  try { compareList = JSON.parse(store.get("compare_schools") || "[]").filter(d => BY_DBN[d]); } catch (e) {}
  const METRICS = [  // [field, title, note, max (null = scale to largest), unit, higher is better]
    ["score", "Traffic safety score", "Higher is safer", 100, "", true],
    ["food", "Cafeteria food safety score", "Higher is cleaner", 100, "", true],
    ["nearInv", "Young people in crashes nearby", "Within a 5-minute walk, last 5 years", null, "", false],
    ["s311t", "Street-condition complaints nearby", "311, last 12 months", null, "", false],
    ["pass", "Course pass rate", "Middle schools", 100, "%", true],
    ["grad", "Graduation rate", "High schools", 100, "%", true],
    ["classSize", "Average class size", "Students per class", null, "", null],
  ];
  const TABLE_ROWS = [
    ["Level", "level"], ["Borough", "borough"], ["Traffic rating", "score", "rating"], ["Traffic rank", "rank", "low"],
    ["Young people in crashes nearby", "nearInv", "low"], ["Injured nearby", "nearInj", "low"], ["On school commutes", "nearCom", "low"],
    ["ZIP rate per 1,000 children", "zipRate", "low"], ["Street complaints nearby", "s311t", "low"],
    ["Food rating", "food", "frating"], ["Critical food violations", "crit", "low"], ["Inspections with pests", "pest", "low"],
    ["Course pass rate", "pass", "high", "%"], ["ELA proficient", "ela", "high", "%"], ["Math proficient", "math", "high", "%"],
    ["Graduation rate", "grad", "high", "%"], ["College & career rate", "college", "high", "%"],
    ["Attendance", "attend", "high", "%"], ["Students who feel safe", "feelSafe", "high", "%"],
    ["Students", "students"], ["Average class size", "classSize"],
  ];
  const saveCompare = () => store.set("compare_schools", JSON.stringify(compareList));
  function addCompare(dbn) {
    if (!compareList.includes(dbn)) {
      if (compareList.length >= COMPARE_MAX) compareList.shift();  // drop the oldest
      compareList.push(dbn);
      saveCompare();
    }
    renderCompare();
  }
  function renderCompare() {
    const colors = [1, 2, 3, 4].map(i => css("--c" + i));
    const picked = compareList.map(d => BY_DBN[d]);
    const pill = document.getElementById("compare-pill");
    pill.textContent = "Compare (" + picked.length + ") ↓";
    pill.style.display = picked.length ? "block" : "none";
    document.getElementById("chips").innerHTML = picked.map((s, i) =>
      '<span class="chip"><i style="background:' + colors[i] + '"></i>' + esc(s.name) +
      '<button data-act="rm-compare" data-dbn="' + s.dbn + '" aria-label="Remove ' + esc(s.name) + '">&times;</button></span>').join("");
    const metrics = document.getElementById("metrics"), all = document.getElementById("compare-all");
    all.hidden = !picked.length;
    if (!picked.length) {
      metrics.innerHTML = '<p class="empty">No schools yet. Use <b>+ Compare</b> in a school\'s popup or search above.</p>';
      return;
    }
    metrics.innerHTML = METRICS.map(([k, title, note, max, unit]) => {
      const vals = picked.map(s => s[k]);
      if (vals.every(v => v === null)) return "";
      const top = max || Math.max(1, ...vals.filter(v => v !== null));
      return '<div class="metric"><h3>' + title + '</h3><p class="dir">' + note + "</p>" + picked.map((s, i) => {
        const v = vals[i];
        return '<div class="bar-row" title="' + esc(s.name) + '"><div class="track">' +
          (v === null ? "" : '<div class="fill" style="width:' + Math.max(1, v / top * 100) + "%;background:" + colors[i] + '"></div>') +
          '</div><span class="val' + (v === null ? " na" : "") + '">' + (v === null ? "n/a" : fmt(v) + unit) + "</span></div>";
      }).join("") + "</div>";
    }).join("");
    document.getElementById("compare-table").innerHTML = "<table><thead><tr><th></th>" +
      picked.map((s, i) => '<th><span style="color:' + colors[i] + '">&#9679;</span> ' + esc(s.name) + "</th>").join("") +
      "</tr></thead><tbody>" + TABLE_ROWS.map(([label, k, better, unit]) => {
        const vals = picked.map(s => s[k]);
        const known = vals.filter(v => v !== null && typeof v === "number");
        let best = null;
        if ((better === "low" || better === "high") && known.length > 1 && new Set(known).size > 1)
          best = better === "low" ? Math.min(...known) : Math.max(...known);
        return "<tr><th>" + label + "</th>" + vals.map(v => {
          const shown = v === null ? "n/a" : better === "rating" ? rating(v, "traffic") : better === "frating" ? rating(v, "food")
            : typeof v === "number" ? fmt(v) + (unit || "") : esc(v);
          return "<td" + (v === best ? ' class="best"' : "") + ">" + shown + "</td>";
        }).join("") + "</tr>";
      }).join("") + "</tbody></table>";
  }
  function searchSchools(query, limit) {
    const q = normalize(query);
    if (!q) return [];
    const tokens = q.split(" ");
    const hits = [];
    SCHOOLS.forEach(s => {
      let score = 0;
      // the name counts more than borough/level/ID/ZIP; a whole word beats a prefix ("30" beats "303")
      for (const tok of tokens) {
        if (s.nameWords.includes(tok)) score += 3;
        else if (s.nameWords.some(w => w.startsWith(tok))) score += 2;
        else if (s.metaWords.includes(tok)) score += 1;
        else if (s.metaWords.some(w => w.startsWith(tok))) score += 0.5;
        else return;
      }
      const padded = " " + s.nameKey + " ";
      if (padded.startsWith(" " + q + " ")) score += 5;
      else if (padded.includes(" " + q + " ")) score += 4;
      else if (s.nameKey.startsWith(q)) score += 2;
      hits.push([score, s]);
    });
    hits.sort((a, b) => b[0] - a[0] || a[1].name.length - b[1].name.length);
    return hits.slice(0, limit).map(h => h[1]);
  }
  function setupSearch() {
    SCHOOLS.forEach(s => {
      s.nameKey = normalize(s.name);
      s.nameWords = s.nameKey.split(" ");
      s.metaWords = normalize(s.borough + " " + s.level + " " + s.dbn + " " + s.zip).split(" ");
    });
    const input = document.getElementById("compare-search"), list = document.getElementById("compare-results");
    let results = [], active = 0;
    const close = () => { list.style.display = "none"; input.setAttribute("aria-expanded", "false"); };
    function draw() {
      if (!input.value.trim()) { close(); return; }
      list.innerHTML = results.length ? results.map((s, i) => {
        const added = compareList.includes(s.dbn);
        return '<li role="option" data-i="' + i + '" class="' + (i === active ? "active " : "") + (added ? "added" : "") + '">' + esc(s.name) +
          '<br><span class="meta">' + esc(s.level) + " &middot; " + esc(s.borough) + " &middot; ZIP " + s.zip + (added ? " &middot; already added" : "") + "</span></li>";
      }).join("") : '<li class="none">No schools match "' + esc(input.value) + '"</li>';
      list.style.display = "block";
      input.setAttribute("aria-expanded", "true");
      const el = list.querySelector("li.active");
      if (el) el.scrollIntoView({ block: "nearest" });
    }
    const pick = i => { if (results[i]) { addCompare(results[i].dbn); input.value = ""; close(); } };
    input.addEventListener("input", () => { results = searchSchools(input.value, 12); active = 0; draw(); });
    input.addEventListener("focus", draw);
    input.addEventListener("keydown", e => {
      if (e.key === "ArrowDown") { active = Math.min(active + 1, results.length - 1); draw(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); draw(); e.preventDefault(); }
      else if (e.key === "Enter") { pick(active); e.preventDefault(); }
      else if (e.key === "Escape") close();
    });
    list.addEventListener("mousedown", e => { const li = e.target.closest("li[data-i]"); if (li) { e.preventDefault(); pick(+li.dataset.i); } });
    input.addEventListener("blur", close);
    document.getElementById("compare-pill").addEventListener("click", () => document.getElementById("compare").scrollIntoView({ behavior: "smooth" }));
  }

  // ---------------------------------------------------------------- charts
  let trendChart, scatterChart, trendView = "boro";
  const hiddenBoros = new Set();
  const BOROS = Object.keys(TREND.series);
  const monthLabel = m => { const [y, mo] = m.split("-"); return new Date(+y, +mo - 1).toLocaleString("en-US", { month: "short", year: "numeric" }); };
  const rolling = arr => arr.map((_, i) => i < 2 ? null : Math.round((arr[i] + arr[i - 1] + arr[i - 2]) / 3));
  const tooltip = () => ({ backgroundColor: css("--surface"), titleColor: css("--ink"), bodyColor: css("--ink-2"),
    borderColor: css("--line"), borderWidth: 1, padding: 10, cornerRadius: 8, boxPadding: 4 });

  function drawTrend() {
    if (!window.Chart) return;
    if (trendChart) trendChart.destroy();
    const colors = BOROS.map((_, i) => css("--c" + (i + 1)));
    const city = TREND.months.map((_, i) => BOROS.reduce((t, b) => t + TREND.series[b][i], 0));
    const datasets = trendView === "boro"
      ? BOROS.map((b, i) => ({ label: b, data: rolling(TREND.series[b]), borderColor: colors[i], backgroundColor: colors[i], hidden: hiddenBoros.has(b) }))
      : [{ label: "Citywide", data: rolling(city), borderColor: css("--accent"), backgroundColor: css("--accent"), fill: { target: "origin", above: css("--accent-soft") } }];
    datasets.forEach(d => Object.assign(d, { borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.25 }));
    trendChart = new Chart(document.getElementById("trendChart"), {
      type: "line",
      data: { labels: TREND.months.map(monthLabel), datasets },
      options: {
        maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: false }, tooltip: { ...tooltip(), itemSort: (a, b) => b.parsed.y - a.parsed.y,
          callbacks: { label: c => " " + c.dataset.label + ": " + fmt(c.parsed.y) + " per month" } } },
        scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 7, maxRotation: 0 } },
                  y: { beginAtZero: true, title: { display: true, text: "Per month" } } },
      },
    });
    document.getElementById("trend-legend").innerHTML = trendView === "boro" ? BOROS.map((b, i) =>
      '<button data-boro="' + b + '" aria-pressed="' + !hiddenBoros.has(b) + '"><i style="background:' + colors[i] + '"></i>' + b + "</button>").join("")
      : '<span class="meta">All five boroughs combined</span>';
  }
  function trendTakeaway() {
    const city = TREND.months.map((_, i) => BOROS.reduce((t, b) => t + TREND.series[b][i], 0));
    const yearSum = (arr, y) => TREND.months.reduce((t, m, i) => t + (m.startsWith(y) ? arr[i] : 0), 0);
    const years = [...new Set(TREND.months.map(m => m.slice(0, 4)))].filter(y => TREND.months.filter(m => m.startsWith(y)).length === 12);
    if (years.length < 2) return;
    const [y0, y1] = [years[0], years[years.length - 1]];
    const a = yearSum(city, y0), b = yearSum(city, y1), pct = (b / a - 1) * 100;
    document.getElementById("trend-takeaway").textContent = "Citywide, " + fmt(b) + " young people were in crashes in " + y1 + ", " +
      (pct >= 0 ? "up " : "down ") + Math.abs(pct).toFixed(0) + "% from " + y0 + ".";
  }

  const QUADS = [  // grid order: top-left, top-right, bottom-left, bottom-right
    { id: "tl", t: false, f: true, title: "Cleaner cafeteria, riskier streets" },
    { id: "tr", t: true, f: true, title: "Safer streets + cleaner cafeteria", cls: "best" },
    { id: "bl", t: false, f: false, title: "Riskier on both", cls: "worst" },
    { id: "br", t: true, f: false, title: "Safer streets, more violations" },
  ];
  const both = SCHOOLS.filter(s => s.food !== null);
  QUADS.forEach(q => { q.schools = both.filter(s => (s.score >= 50) === q.t && (s.food >= 50) === q.f).sort((a, b) => (b.score + b.food) - (a.score + a.food)); });
  let openQuad = "tr";
  function drawQuads() {
    document.getElementById("quad-takeaway").textContent = "The two are almost unrelated: only " + QUADS[1].schools.length + " of " +
      both.length + " schools score in the better half on both.";
    document.getElementById("quad-grid").innerHTML = QUADS.map(q =>
      '<button class="quad ' + (q.cls || "") + '" data-quad="' + q.id + '" aria-pressed="' + (q.id === openQuad) + '">' +
      '<span class="count">' + fmt(q.schools.length) + '</span><b>' + q.title + '</b><span class="pct">' +
      Math.round(q.schools.length / both.length * 100) + "% of schools</span></button>").join("");
    const q = QUADS.find(x => x.id === openQuad);
    document.getElementById("quad-list").innerHTML = '<div class="head"><b>' + q.title + '</b><span class="meta">best first</span></div><ol>' +
      q.schools.map(s => '<li data-act="goto" data-dbn="' + s.dbn + '">' + esc(s.name) + ' <span class="meta">' + esc(s.borough) + "</span></li>").join("") + "</ol>";
  }
  function drawScatter() {
    if (!window.Chart) return;
    if (scatterChart) scatterChart.destroy();
    const halves = { id: "halves", beforeDatasetsDraw(chart) {
      const { ctx, chartArea: a, scales: { x, y } } = chart, cx = x.getPixelForValue(50), cy = y.getPixelForValue(50);
      ctx.save(); ctx.fillStyle = css("--accent-soft"); ctx.fillRect(cx, a.top, a.right - cx, cy - a.top);
      ctx.setLineDash([4, 4]); ctx.strokeStyle = css("--ink-3"); ctx.beginPath();
      ctx.moveTo(cx, a.top); ctx.lineTo(cx, a.bottom); ctx.moveTo(a.left, cy); ctx.lineTo(a.right, cy); ctx.stroke(); ctx.restore();
    } };
    scatterChart = new Chart(document.getElementById("scatterChart"), {
      type: "scatter",
      data: { datasets: [{ data: both.map(s => ({ x: s.score, y: s.food, s })), backgroundColor: css("--accent") + "b3",
        borderColor: "#fff", borderWidth: 1, pointRadius: 3.5, pointHoverRadius: 7, pointHitRadius: 5 }] },
      options: {
        maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false }, tooltip: { ...tooltip(), displayColors: false,
          callbacks: { title: c => c[0].raw.s.name, label: c => "Traffic " + c.raw.x + " · Food " + c.raw.y } } },
        scales: { x: { min: 0, max: 100, title: { display: true, text: "Traffic safety score →" } },
                  y: { min: 0, max: 100, title: { display: true, text: "Food safety score →" } } },
        onClick: (_, els) => { if (els.length) focusSchool(els[0].element.$context.raw.s); },
      },
      plugins: [halves],
    });
  }
  function setupCharts() {
    if (window.Chart) {
      Chart.defaults.font.family = css("--font");
      Chart.defaults.color = css("--ink-3");
      Chart.defaults.borderColor = css("--grid");
    }
    trendTakeaway(); drawTrend(); drawQuads();
    const seg = (ids, onPick) => ids.forEach(([id, v]) => document.getElementById(id).addEventListener("click", () => {
      ids.forEach(([other]) => document.getElementById(other).setAttribute("aria-pressed", other === id));
      onPick(v);
    }));
    seg([["v-boro", "boro"], ["v-city", "city"]], v => { trendView = v; drawTrend(); });
    seg([["v-quad", "quad"], ["v-scatter", "scatter"]], v => {
      document.getElementById("quad-view").hidden = v !== "quad";
      document.getElementById("scatter-view").hidden = v !== "scatter";
      if (v === "scatter") drawScatter();
    });
    document.getElementById("trend-legend").addEventListener("click", e => {
      const b = e.target.closest("button[data-boro]");
      if (!b) return;
      hiddenBoros.has(b.dataset.boro) ? hiddenBoros.delete(b.dataset.boro) : hiddenBoros.add(b.dataset.boro);
      drawTrend();
    });
    document.getElementById("quad-grid").addEventListener("click", e => {
      const b = e.target.closest("button[data-quad]");
      if (b) { openQuad = b.dataset.quad; drawQuads(); }
    });
  }

  // ---------------------------------------------------------------- clicks, links and startup
  function handleAction(e) {
    // popups have their own listener and some clicks also bubble up to the document: handle each click once
    if (e.handledByMap) return;
    e.handledByMap = true;
    const el = e.target.closest("[data-act]");
    if (!el) return;
    const act = el.dataset.act, s = BY_DBN[el.dataset.dbn];
    if (el.tagName === "A") e.preventDefault();
    if (act === "goto" && s) focusSchool(s);
    else if (act === "compare" && s) { addCompare(s.dbn); el.textContent = "Added to compare"; }
    else if (act === "rm-compare") { compareList = compareList.filter(d => d !== el.dataset.dbn); saveCompare(); renderCompare(); }
    else if (act === "copy" && s) {
      const url = location.href.split("#")[0] + "#" + s.dbn;
      (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).then(
        () => { el.textContent = "Link copied"; }, () => { el.textContent = url; });
    } else if (act === "tab") {
      const pop = el.closest(".pop");
      pop.querySelectorAll("[data-act=tab]").forEach(b => b.setAttribute("aria-selected", b === el));
      pop.querySelectorAll("[data-panel]").forEach(p => { p.hidden = p.dataset.panel !== el.dataset.tab; });
    } else if (act === "locate") { setConsent(); locateUser(); }
    else if (act === "forget") forgetConsent();
    else if (act === "pick") pickOnMap();
    else if (act === "zip-only") setZipFilter(filter.zip === el.dataset.zip ? "" : el.dataset.zip);
    else if (act === "cancel-pick") { map.off("click", pickHandler); map.getContainer().classList.remove("picking"); renderNearYou("ask"); }
  }
  document.addEventListener("click", handleAction);
  document.addEventListener("submit", e => {
    if (e.target.id === "addr-form") { e.preventDefault(); lookupAddress(e.target.q.value); }
  });

  window.addEventListener("load", () => {
    map = window[CFG.map];
    map.options.zoomSnap = 0.25;
    // The map can load inside a hidden or zero-size box (a background tab, a panel that opens later); fitting
    // the city into that zooms all the way in. So re-fit whenever the box changes size, until the user or
    // the page moves the map on purpose.
    const fitCity = () => map.fitBounds(CFG.bounds, { padding: [10, 10], animate: false });
    const container = map.getContainer();
    ["mousedown", "wheel", "touchstart", "keydown"].forEach(ev => container.addEventListener(ev, () => { viewChosen = true; }, { passive: true }));
    new ResizeObserver(() => {
      if (!container.offsetWidth || !container.offsetHeight) return;
      map.invalidateSize();
      if (!viewChosen) fitCity();
    }).observe(container);
    map.invalidateSize();
    fitCity();
    buildZipLayer();
    buildMarkers();
    addMapPanel();
    map.on("zoomend", sizeDots);
    // shareable links: the address bar shows #<school ID> while a school's popup is open
    map.on("popupopen", e => {
      const pop = e.popup.getElement() && e.popup.getElement().querySelector(".pop");
      if (!pop) return;
      if (pop.dataset.dbn) history.replaceState(null, "", "#" + pop.dataset.dbn);
      // Leaflet stops clicks inside popups from reaching the document, so the popup gets its own listener
      pop.addEventListener("click", handleAction);
      // on phones, fold the map panel away so it doesn't cover the popup
      if (window.innerWidth <= 860) document.querySelectorAll(".map-panel details").forEach(d => { d.open = false; });
    });
    map.on("popupclose", () => history.replaceState(null, "", location.pathname + location.search));
    setupFilters();
    applyFilters();
    setupSearch();
    renderCompare();
    setupCharts();
    if (getConsent()) locateUser(); else renderNearYou("ask");
    const openLinked = () => { const s = BY_DBN[decodeURIComponent(location.hash.slice(1))]; if (s) focusSchool(s); };
    openLinked();
    window.addEventListener("hashchange", openLinked);
  });
})();
