import html
import json
import re
from pathlib import Path

import branca.colormap as cm
import folium
import numpy as np
import pandas as pd
from folium.plugins import HeatMap

RAW_DIR = Path(__file__).parent / "kraggle_data"
FILTERED_DIR = Path(__file__).parent / "filtered_data"
MAP_OUT = Path(__file__).parent / "school_safety_map.html"


RADIUS_MILES = 0.25  # "nearby" crashes shown in each school's popup
EARTH_RADIUS_MILES = 3958.8

# severity = every under-18 person involved counts 1, injuries and deaths count extra
W_INVOLVED = 1
W_INJURED = 3
W_KILLED = 20

# keep the map on the five boroughs
NYC_BOUNDS = {"min_lat": 40.47, "max_lat": 40.93, "min_lon": -74.28, "max_lon": -73.68}
TOP_N = 10  # safest schools highlighted with a star and listed in the side panel
NEAR_N = 8  # schools listed under "Schools near you"
NEAR_MILES = 1.0  # radius drawn around the user's location
COMPARE_MAX = 4  # schools side by side in the compare table

# cafeteria food safety (DOHMH inspections), scored separately from traffic safety
CRITICAL_LEVELS = {"C", "CH"}  # critical / critical-hazard violations
W_CRITICAL, W_GENERAL = 3, 1  # food severity per inspection = 3 x critical + 1 x other violations
CAFETERIA_MATCH_MILES = 0.025  # ~40 m: a school with no building-ID match uses a cafeteria this close
PEST_PATTERN = r"\bmice\b|\brats?\b|roach"
CONSENT_DAYS = 180  # how long the location-consent cookie lasts

# focus tags come from a school's name, program names and DOE school type (not the long blurbs,
# which mention nearly every subject as an elective)
FOCUS_KEYWORDS = {
    "Specialized HS": r"specialized high school",
    "Career & technical": r"\bcte\b|career|technical|vocational|p-tech",
    "STEM": r"science|technolog|engineer|math|stem\b|computer|coding|robotic|aviation",
    "Arts": r"\barts?\b|music|dance|theat|drama|film|media|design|fashion",
    "Dual language": r"dual language|bilingual",
    "College credit": r"early college|college now|p-tech",
    "Law & leadership": r"\blaw\b|justice|government|public service|leadership|civic",
    "Business & finance": r"business|financ|economic|entrepreneur",
    "Health & medicine": r"health|medic|nursing",
    "International": r"international|global|new arrivals|world",
}


def haversine(lat1, lon1, lat2, lon2):
    """Distance in miles; inputs in degrees, broadcastable numpy arrays."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(a))


def clean_zip(s):
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.strip(), errors="coerce").astype("Int64")


def focus_tags(text):
    tags = [tag for tag, pattern in FOCUS_KEYWORDS.items() if re.search(pattern, text, re.IGNORECASE)]
    return ", ".join(tags) or "General academics"


def first_highlight(text, limit=160):
    """First item/sentence of a directory blurb, with the CSV's mangled characters cleaned up."""
    if not isinstance(text, str):
        return ""
    text = re.sub(r"[\u0080-ÿ]{2,}", " - ", text)
    text = re.split(r";|(?<=[a-z]{2}[.!?])\s", text.strip(), maxsplit=1)[0].strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "..."


def name_key(name):
    """Loose school-name key so 'Law, The' and 'The Law' or 'I.S. 30' and 'IS 30' match."""
    key = re.sub(r"[^a-z0-9]+", " ", str(name).lower().replace(".", "")).strip()
    return re.sub(r"^the |( the)$", "", key).strip()


def website(url):
    if not isinstance(url, str) or not url.strip():
        return ""
    url = url.strip()
    return url if url.startswith("http") else "http://" + url


def hs_grades(lo, hi):
    lo, hi = pd.to_numeric(lo, errors="coerce"), pd.to_numeric(hi, errors="coerce")
    if pd.isna(hi):
        return ""
    return f"{lo:.0f}-{hi:.0f}" if pd.notna(lo) else f"{hi:.0f}"


def load_schools():
    hs = pd.read_csv(RAW_DIR / "2016_DOE_High_School_Directory_20261028.csv", low_memory=False)
    hs = pd.DataFrame({
        "dbn": hs["dbn"],
        "name": hs["school_name"],
        "level": "High",
        "borough": hs["borough"].str.title(),
        "address": hs["primary_address_line_1"],
        "zip": clean_zip(hs["Postcode"]),
        "lat": hs["Latitude"],
        "lon": hs["Longitude"],
        "focus": (hs["school_name"] + " " + hs["school_type"].fillna("")).map(focus_tags),
        "highlight": hs["program_highlights"].map(first_highlight),
        # the 2016 high school directory has no pass/graduation rates, only these
        "students": pd.to_numeric(hs["total_students"].str.replace(",", ""), errors="coerce"),
        "grades": [hs_grades(lo, hi) for lo, hi in zip(hs["grade_span_min"], hs["grade_span_max"])],
        "hours": (hs["start_time"].fillna("") + " - " + hs["end_time"].fillna("")).str.strip(" -"),
        "ap_courses": hs["advancedplacement_courses"].fillna(""),
        "languages": hs["language_classes"].fillna(""),
        "website": hs["website"].map(website),
    })

    ms = pd.read_csv(RAW_DIR / "2021_DOE_Middle_School_Directory_20261028.csv", low_memory=False)
    prog_names = ms.filter(regex=r"^name_prog\d+$").fillna("").agg(" ".join, axis=1)
    ms = pd.DataFrame({
        "dbn": ms["schooldbn"],
        "name": ms["name"],
        "level": "Middle",
        "borough": ms["Borough"].str.title().replace("Staten Is", "Staten Island"),
        "address": ms["address"],
        "zip": clean_zip(ms["Postcode"]),
        "lat": ms["Latitude"],
        "lon": ms["Longitude"],
        "focus": (ms["name"] + " " + prog_names).map(focus_tags),
        "highlight": ms["overview"].map(first_highlight),
        "pass_rate": ms["coursepassrate"],  # % of students passing their core courses
        "ela_prof": ms["elaprof"],  # % proficient on the state ELA test
        "math_prof": ms["mathprof"],
        "survey_safety": ms["surveysafety"],  # % of students who say they feel safe
        "students": ms["totalstudents"],
        "grades": ms["gradespan"].fillna(""),
        "hours": (ms["start_time"].fillna("") + " - " + ms["end_time"].fillna("")).str.strip(" -"),
        "next_hs": ms[["tophs1", "tophs2", "tophs3"]].apply(lambda r: [x for x in r if isinstance(x, str)], axis=1),
        "website": ms["independentwebsite"].map(website).where(ms["independentwebsite"].notna(), ms["url"]),
        "bin": pd.to_numeric(ms["BIN"], errors="coerce"),  # building ID (the high school directory has none)
    })

    schools = pd.concat([ms, hs], ignore_index=True).dropna(subset=["lat", "lon", "zip"])
    # 6-12 schools show up in both directories: keep one row (first non-empty value of each column,
    # so they get the middle school stats and the high school AP courses), mark both levels
    levels = schools.groupby("dbn")["level"].agg(lambda x: " & ".join(sorted(set(x), reverse=True)))
    for col in ["grades", "hours", "ap_courses", "languages", "website"]:
        schools[col] = schools[col].replace("", np.nan)
    schools = schools.groupby("dbn", sort=False).first()
    schools["level"] = levels
    schools = schools.reset_index()
    for col in ["grades", "hours", "ap_courses", "languages", "website"]:
        schools[col] = schools[col].fillna("")
    schools["next_hs"] = schools["next_hs"].map(lambda x: x if isinstance(x, list) else [])

    # link each middle school's "where students go next" to that high school on the map
    hs_by_name = {name_key(n): d for n, d, lvl in zip(schools["name"], schools["dbn"], schools["level"]) if "High" in lvl}
    schools["next_hs"] = schools["next_hs"].map(lambda names: [(n, hs_by_name.get(name_key(n), "")) for n in names])
    linked = sum(bool(d) for names in schools["next_hs"] for _, d in names)
    total = sum(len(names) for names in schools["next_hs"])
    print(f"next high schools linked to the map: {linked}/{total}")
    print(f"schools: {len(schools):,} ({schools['level'].value_counts().to_dict()})")
    return schools


def fill_missing_zips(crashes):
    """Give crashes with coords but no ZIP the ZIP of the nearest crash that has one."""
    known = crashes.dropna(subset=["zip", "lat"])
    missing = crashes["zip"].isna() & crashes["lat"].notna()
    k_lat, k_lon, k_zip = known["lat"].to_numpy(), known["lon"].to_numpy(), known["zip"].to_numpy()
    idx = np.flatnonzero(missing.to_numpy())
    filled = []
    for start in range(0, len(idx), 500):
        rows = crashes.iloc[idx[start:start + 500]]
        d = haversine(rows["lat"].to_numpy()[:, None], rows["lon"].to_numpy()[:, None], k_lat, k_lon)
        filled.append(k_zip[d.argmin(axis=1)])
    if filled:
        crashes.loc[missing, "zip"] = np.concatenate(filled)
    print(f"filled missing ZIP for {missing.sum():,} crashes from nearest neighbor")
    return crashes


def load_victims():
    people = pd.read_csv(FILTERED_DIR / "collisions_person_under18.csv", low_memory=False)
    crashes = pd.read_csv(FILTERED_DIR / "collisions_crashes_under18.csv", low_memory=False)
    crashes = pd.DataFrame({
        "COLLISION_ID": crashes["COLLISION_ID"],
        "zip": clean_zip(crashes["ZIP CODE"]),
        "lat": crashes["LATITUDE"],
        "lon": crashes["LONGITUDE"],
    })
    bad = (crashes["lat"] == 0) | (crashes["lon"] == 0)
    crashes.loc[bad, ["lat", "lon"]] = np.nan
    crashes = fill_missing_zips(crashes)

    victims = people[["COLLISION_ID", "PERSON_INJURY", "PERSON_TYPE", "CRASH_DATE"]].merge(crashes, on="COLLISION_ID")
    before = len(victims)
    victims = victims.dropna(subset=["zip"])
    victims["injured"] = (victims["PERSON_INJURY"] == "Injured").astype(int)
    victims["killed"] = (victims["PERSON_INJURY"] == "Killed").astype(int)
    victims["ped_or_bike"] = victims["PERSON_TYPE"].isin(["Pedestrian", "Bicyclist"]).astype(int)
    print(f"under-18 people in crashes: kept {len(victims):,}, dropped {before - len(victims):,} with no location")
    return victims


def severity(involved, injured, killed):
    return involved * W_INVOLVED + injured * W_INJURED + killed * W_KILLED


def load_cafeterias():
    """One row per public-school cafeteria building: inspection counts, violations and latest issues."""
    c = pd.read_csv(FILTERED_DIR / "cafeteria_inspections.csv", low_memory=False)
    c = c[c["Site Type"].str.contains("Public", na=False)].copy()
    c["date"] = pd.to_datetime(c["InspectionDate"], format="%m/%d/%Y")
    # rows with no violation code are clean inspections
    c["critical"] = c["Level"].isin(CRITICAL_LEVELS).astype(int)
    c["general"] = (c["Level"].notna() & ~c["Level"].isin(CRITICAL_LEVELS)).astype(int)
    c["pest"] = c["ViolationDescription"].str.contains(PEST_PATTERN, case=False, na=False)
    c["site"] = c["BIN"].map(lambda b: f"bin{b:.0f}" if pd.notna(b) else None)
    c["site"] = c["site"].fillna("xy" + c["LATITUDE"].round(4).astype(str) + c["LONGITUDE"].round(4).astype(str))

    visits = c.groupby(["site", "date"]).agg(critical=("critical", "sum"), general=("general", "sum"),
                                             pest=("pest", "any")).reset_index()
    sites = visits.groupby("site").agg(
        food_inspections=("date", "size"), food_critical=("critical", "sum"), food_general=("general", "sum"),
        food_pest_visits=("pest", "sum"), food_last_date=("date", "max"),
    )
    last = visits.sort_values("date").groupby("site").last()
    sites["food_last_violations"] = last["critical"] + last["general"]
    crit = c[c["critical"] == 1].sort_values("date").groupby("site").last()
    sites["food_last_critical"] = crit["ViolationDescription"].str.strip()
    sites["food_last_critical_date"] = crit["date"]
    coords = c.groupby("site")[["LATITUDE", "LONGITUDE", "BIN"]].first()
    sites = sites.join(coords)
    sites["food_severity"] = (W_CRITICAL * sites["food_critical"] + W_GENERAL * sites["food_general"]) \
        / sites["food_inspections"]
    sites["food_period"] = f"{visits['date'].min():%b %Y} - {visits['date'].max():%b %Y}"
    print(f"cafeterias: {len(sites):,} public school buildings, {len(visits):,} inspections "
          f"({visits['date'].min():%b %Y} - {visits['date'].max():%b %Y})")
    return sites


def page_stats(victims, sites):
    dates = pd.to_datetime(victims["CRASH_DATE"], format="mixed")
    return {"victims": len(victims), "crash_period": f"{dates.min():%b %Y} - {dates.max():%b %Y}",
            "inspections": int(sites["food_inspections"].sum()), "food_period": sites["food_period"].iloc[0]}


def match_cafeterias(schools, sites):
    """Building-ID match first, then the nearest inspected cafeteria within ~40 m (same building)."""
    by_bin = {int(b): site for site, b in sites["BIN"].dropna().items()}
    site_for = schools["bin"].map(lambda b: by_bin.get(int(b)) if pd.notna(b) else None)
    todo = site_for.isna()
    d = haversine(schools.loc[todo, "lat"].to_numpy()[:, None], schools.loc[todo, "lon"].to_numpy()[:, None],
                  sites["LATITUDE"].to_numpy(), sites["LONGITUDE"].to_numpy())
    nearest = d.argmin(axis=1)
    close = d[np.arange(len(nearest)), nearest] <= CAFETERIA_MATCH_MILES
    site_for.loc[todo] = np.where(close, sites.index.to_numpy()[nearest], None)
    print(f"cafeteria data matched: {(~todo).sum()} by building ID, {close.sum()} by location, "
          f"{site_for.isna().sum()} schools with none")

    cols = [c for c in sites.columns if c.startswith("food_")]
    schools = schools.join(sites[cols], on=site_for.rename("site"))
    # percentile like the traffic score, among schools that have cafeteria data; best = 100
    has = schools["food_severity"].notna()
    score = 100 * (1 - schools.loc[has, "food_severity"].rank(pct=True, method="max"))
    schools.loc[has, "food_score"] = (score + 100 - score.max()).round(1)
    return schools


def zip_scores(victims):
    z = victims.groupby("zip").agg(
        zip_involved=("COLLISION_ID", "size"),
        zip_injured=("injured", "sum"),
        zip_killed=("killed", "sum"),
        zip_ped_or_bike=("ped_or_bike", "sum"),
    )
    z["zip_severity"] = severity(z["zip_involved"], z["zip_injured"], z["zip_killed"])
    return z


def nearby_stats(schools, victims):
    v = victims.dropna(subset=["lat"])
    v_lat, v_lon = v["lat"].to_numpy(), v["lon"].to_numpy()
    inj, kil = v["injured"].to_numpy(), v["killed"].to_numpy()
    out = []
    for start in range(0, len(schools), 50):
        s = schools.iloc[start:start + 50]
        near = haversine(s["lat"].to_numpy()[:, None], s["lon"].to_numpy()[:, None], v_lat, v_lon) <= RADIUS_MILES
        out.append(np.column_stack([near.sum(axis=1), near @ inj, near @ kil]))
    stats = pd.DataFrame(np.vstack(out), columns=["near_involved", "near_injured", "near_killed"], index=schools.index)
    stats["near_severity"] = severity(stats["near_involved"], stats["near_injured"], stats["near_killed"])
    return schools.join(stats)


def rank(schools, zips):
    schools = schools.join(zips, on="zip")
    zip_cols = list(zips.columns)
    schools[zip_cols] = schools[zip_cols].fillna(0)  # ZIP with no under-18 crashes at all
    schools = schools.sort_values(["zip_severity", "near_severity"]).reset_index(drop=True)
    schools["safety_rank"] = np.arange(1, len(schools) + 1)  # 1 = safest
    # percentile-based so a few extreme ZIPs don't squash everyone else's color
    schools["safety_score"] = (100 * (1 - schools["zip_severity"].rank(pct=True, method="max"))).round(1)
    schools["safety_score"] += 100 - schools["safety_score"].max()  # safest ZIP = 100
    schools.to_csv(FILTERED_DIR / "school_safety_rank.csv", index=False)
    print(f"saved {FILTERED_DIR / 'school_safety_rank.csv'}")
    return schools


def food_html(s):
    if pd.isna(s["food_score"]):
        head = "<h4>Cafeteria food safety</h4>"
        return head + '<p class="note">No cafeteria inspections found for this building.</p>'
    head = f'<h4>Cafeteria food safety</h4><span class="meta">Health inspections, {s["food_period"]}</span><br>'
    last = ("no violations" if s["food_last_violations"] == 0
            else f"{s['food_last_violations']:.0f} violation{'s' if s['food_last_violations'] != 1 else ''}")
    out = (head + f'<div class="rank food">Food safety score {s["food_score"]:.0f}/100 &middot; '
           f'{s["food_inspections"]:.0f} inspections</div>'
           f'{s["food_critical"]:.0f} critical &middot; {s["food_general"]:.0f} other violations<br>'
           f'Latest inspection {s["food_last_date"]:%b %d, %Y}: {last}<br>')
    if s["food_pest_visits"]:
        out += f'<span class="warn">Mice, rats or roaches noted at {s["food_pest_visits"]:.0f} inspection(s)</span><br>'
    if isinstance(s["food_last_critical"], str):
        desc = s["food_last_critical"] if len(s["food_last_critical"]) <= 140 \
            else s["food_last_critical"][:140].rsplit(" ", 1)[0] + "..."
        out += f'<span class="meta">Latest critical issue ({s["food_last_critical_date"]:%b %Y}): ' \
               f'{html.escape(desc)}</span>'
    return out


def stat_tile(value, label):
    shown = f"{value:.0f}%" if pd.notna(value) else "n/a"
    return f'<div class="tile"><b>{shown}</b><span>{label}</span></div>'


def popup_html(s, total):
    e = lambda t: html.escape(str(t))
    highlight = f'<i>{e(s["highlight"])}</i><br>' if s["highlight"] else ""
    facts = [f"{s['students']:,.0f} students" if pd.notna(s["students"]) else "",
             f"Grades {e(s['grades'])}" if s["grades"] else "", e(s["hours"])]
    facts = " &middot; ".join(f for f in facts if f)

    if pd.notna(s["pass_rate"]):
        results = ('<div class="tiles">' + stat_tile(s["pass_rate"], "pass their courses")
                   + stat_tile(s["ela_prof"], "proficient in ELA") + stat_tile(s["math_prof"], "proficient in math")
                   + stat_tile(s["survey_safety"], "say they feel safe") + "</div>")
    else:
        results = '<p class="note">Pass rates aren\'t in the high school directory this map uses.</p>'

    extras = ""
    if s["ap_courses"]:
        n_ap = len([c for c in s["ap_courses"].split(",") if c.strip()])
        extras += f'<b>AP courses ({n_ap}):</b> {e(s["ap_courses"])}<br>'
    if s["languages"]:
        extras += f'<b>Languages:</b> {e(s["languages"])}<br>'

    next_hs = ""
    if s["next_hs"]:
        items = "".join(f'<li><a href="#" onclick="goToSchool(\'{d}\'); return false;">{e(n)}</a></li>' if d
                        else f"<li>{e(n)}</li>" for n, d in s["next_hs"])
        next_hs = f"<h4>Where students go next</h4><ol>{items}</ol>"

    site = f'<a href="{e(s["website"])}" target="_blank" rel="noopener">Website</a> &middot; ' if s["website"] else ""
    food = food_html(s)
    return f"""
    <div class="school-popup">
    <b class="name">{e(s['name'])}</b>
    {s['level']} school &middot; {s['borough']}<br>
    {e(s['address'])} ({s['zip']})<br>
    <span class="meta">{facts}</span>
    <div class="rank">Safety rank #{s['safety_rank']} of {total} &middot; score {s['safety_score']:.0f}/100</div>
    <h4>Key information</h4>
    {results}
    <b>Focus:</b> {s['focus']}<br>
    {highlight}{extras}
    {next_hs}
    <h4>Traffic safety (under 18, last 5 years)</h4>
    ZIP {s['zip']}: {s['zip_involved']:.0f} involved &middot; {s['zip_injured']:.0f} injured &middot;
    {s['zip_killed']:.0f} killed ({s['zip_ped_or_bike']:.0f} pedestrians or cyclists)<br>
    Within {RADIUS_MILES} mi: {s['near_involved']:.0f} involved &middot; {s['near_injured']:.0f} injured &middot;
    {s['near_killed']:.0f} killed
    {food}
    <div class="actions">{site}<button class="cmp-btn" onclick="addCompare('{s['dbn']}')">+ Compare</button></div>
    </div>
    """


MAP_HEIGHT = "640px"
# diverging score scale: red (higher risk) -> neutral gray (median) -> blue (safer); validated for color blindness
SCORE_COLORS = ["#e34948", "#d6d5d0", "#2a78d6"]

# the page is a normal scrolling document; the map is just one section of it
PAGE_CSS = f"""
<style>
  :root {{
    --ink: #1c2430; --ink-2: #4a5566; --ink-3: #6b7685; --line: #e3e6ea; --bg: #f3f5f7; --surface: #fff;
    --accent: #2a78d6; --accent-ink: #1c5cab; --accent-soft: #e8f1fc; --navy: #10243e;
    --risk: {SCORE_COLORS[0]}; --mid: {SCORE_COLORS[1]}; --safe: {SCORE_COLORS[2]}; --warn: #b3261e;
    --radius: 10px; --shadow: 0 1px 2px rgba(16,36,62,.06), 0 4px 16px rgba(16,36,62,.08);
  }}
  html, body {{ height: auto; }}
  body {{ display: grid; grid-template-columns: 330px minmax(0, 1fr); gap: 16px;
    grid-template-areas: "header header" "panel map" "compare compare" "about about" "footer footer";
    max-width: 1320px; margin: 0 auto; padding: 0 20px 24px; box-sizing: border-box;
    background: var(--bg); color: var(--ink); font: 14px/1.5 Inter, system-ui, -apple-system, sans-serif;
    -webkit-font-smoothing: antialiased; }}
  a {{ color: var(--accent-ink); }}
  h2 {{ font-size: 18px; font-weight: 700; margin: 0 0 4px; letter-spacing: -.01em; }}
  .sub {{ color: var(--ink-3); font-size: 12.5px; margin: 0 0 10px; }}
  .card-box {{ background: var(--surface); border-radius: var(--radius); box-shadow: var(--shadow); }}

  /* header */
  #page-header {{ grid-area: header; margin: 0 -20px; padding: 22px 20px 20px; background: var(--navy); color: #fff;
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px 32px; }}
  #page-header .brand {{ display: flex; align-items: center; gap: 14px; max-width: 640px; }}
  #page-header .logo {{ flex: none; width: 44px; height: 44px; border-radius: 10px; background: var(--accent);
    display: grid; place-items: center; }}
  #page-header h1 {{ font-size: 24px; font-weight: 700; margin: 0; letter-spacing: -.02em; }}
  #page-header p {{ margin: 2px 0 0; color: #c5d0de; font-size: 13.5px; }}
  #page-header .stats {{ display: flex; gap: 10px; margin: 0; flex-wrap: wrap; }}
  #page-header .stats div {{ background: rgba(255,255,255,.08); border-radius: 8px; padding: 8px 14px; min-width: 96px; }}
  #page-header dd {{ margin: 0; font-size: 20px; font-weight: 700; font-variant-numeric: tabular-nums; }}
  #page-header dt {{ font-size: 11.5px; color: #c5d0de; }}

  /* map */
  .folium-map {{ grid-area: map; height: {MAP_HEIGHT} !important; border-radius: var(--radius); box-shadow: var(--shadow); }}
  .leaflet-container {{ font-family: inherit; }}
  .map-panel {{ background: var(--surface); border-radius: 8px; box-shadow: 0 1px 6px rgba(16,36,62,.25);
    padding: 10px 12px; width: 210px; font-size: 12.5px; line-height: 1.45; color: var(--ink); }}
  .map-panel h5 {{ margin: 0 0 4px; font-size: 11px; font-weight: 700; text-transform: uppercase;
    letter-spacing: .05em; color: var(--ink-3); }}
  .map-panel label {{ display: flex; align-items: center; gap: 6px; cursor: pointer; }}
  .map-panel input {{ margin: 0; accent-color: var(--accent); }}
  .map-panel .ramp {{ height: 8px; border-radius: 4px; margin: 6px 0 2px;
    background: linear-gradient(90deg, var(--risk), var(--mid), var(--safe)); }}
  .map-panel .ends {{ display: flex; justify-content: space-between; color: var(--ink-2); font-size: 11.5px; }}
  .map-panel .nodata {{ display: flex; align-items: center; gap: 6px; color: var(--ink-3); font-size: 11.5px; margin-top: 4px; }}
  .map-panel .nodata i {{ width: 9px; height: 9px; border-radius: 50%; border: 1.5px dashed #6b7685; }}
  .map-panel details {{ margin-top: 8px; }}
  .map-panel details summary {{ cursor: pointer; font-weight: 600; color: var(--accent-ink); font-size: 12px; }}
  .map-panel details[open] summary {{ display: none; }}
  .map-panel details section {{ margin-top: 0; padding-top: 8px; border-top: 1px solid var(--line); }}
  .map-panel details section + section {{ margin-top: 10px; }}
  .top-star {{ width: 22px; height: 22px; border-radius: 50%; background: var(--navy); color: #ffd25e;
    display: grid; place-items: center; font-size: 13px; border: 2px solid #fff; box-sizing: border-box;
    box-shadow: 0 1px 4px rgba(0,0,0,.35); }}
  .you-dot {{ background: var(--accent); border: 3px solid #fff; border-radius: 50%; box-sizing: border-box;
    box-shadow: 0 0 0 1px var(--accent), 0 1px 4px rgba(0,0,0,.4); cursor: grab; }}
  .picking {{ cursor: crosshair !important; }}

  /* side panel */
  #safety-panel {{ grid-area: panel; height: {MAP_HEIGHT}; overflow-y: auto; box-sizing: border-box;
    background: var(--surface); border-radius: var(--radius); box-shadow: var(--shadow);
    padding: 14px 16px; font-size: 13px; line-height: 1.45; }}
  #safety-panel h3 {{ font-size: 11px; font-weight: 700; margin: 16px 0 6px; text-transform: uppercase;
    letter-spacing: .06em; color: var(--ink-3); }}
  #safety-panel .card {{ background: var(--accent-soft); border-radius: 8px; padding: 10px 12px; cursor: pointer; }}
  #safety-panel .card .title {{ display: block; font-size: 14px; font-weight: 700; }}
  #safety-panel .tags {{ color: var(--accent-ink); font-weight: 600; }}
  #safety-panel ol, #safety-panel ul {{ margin: 0; padding-left: 20px; }}
  #safety-panel li {{ margin: 4px 0; cursor: pointer; }}
  #safety-panel li:hover .nm {{ text-decoration: underline; }}
  .meta {{ color: var(--ink-3); font-size: 11.5px; }}

  /* near you */
  #near-you {{ border: 1px solid var(--line); border-radius: 8px; padding: 12px; }}
  #near-you .ny-title {{ font-weight: 700; font-size: 14px; margin-bottom: 8px; }}
  #near-you button, .btn {{ font: inherit; font-weight: 600; border: 0; border-radius: 6px; padding: 6px 12px;
    cursor: pointer; background: var(--accent); color: #fff; }}
  #near-you button:hover {{ background: var(--accent-ink); }}
  #near-you button.secondary {{ background: #e9edf1; color: var(--ink); }}
  #near-you .use-loc {{ width: 100%; display: flex; align-items: center; justify-content: center; gap: 6px; }}
  #near-you .or {{ text-align: center; color: var(--ink-3); font-size: 11.5px; margin: 6px 0; }}
  #near-you .fine {{ color: var(--ink-3); font-size: 11.5px; }}
  #near-you form {{ display: flex; gap: 6px; }}
  #near-you form input {{ flex: 1; min-width: 0; font: inherit; padding: 6px 8px; border: 1px solid #c9d0d8;
    border-radius: 6px; }}
  #near-you form input:focus, #compare-search:focus {{ outline: 2px solid var(--accent); outline-offset: -1px; border-color: transparent; }}
  #near-you details {{ margin-top: 8px; }}
  #near-you summary {{ cursor: pointer; color: var(--accent-ink); }}
  #near-you ol {{ margin: 6px 0 4px; }}

  /* popups */
  .leaflet-popup-content-wrapper {{ border-radius: 10px; }}
  .school-popup {{ max-height: 380px; overflow-y: auto; font-size: 13px; line-height: 1.45; padding-right: 4px; color: var(--ink); }}
  .school-popup .name {{ display: block; font-size: 15px; font-weight: 700; }}
  .school-popup .meta {{ font-size: 12px; }}
  .school-popup .rank {{ margin: 8px 0; padding: 5px 8px; background: var(--accent-soft); border-radius: 6px; font-weight: 600; }}
  .school-popup .rank.food {{ background: #f3f1ec; }}
  .school-popup h4 {{ margin: 12px 0 4px; font-size: 11px; font-weight: 700; text-transform: uppercase;
    letter-spacing: .06em; color: var(--ink-3); }}
  .school-popup .tiles {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; margin-bottom: 6px; }}
  .school-popup .tile {{ background: #f3f5f7; border-radius: 6px; padding: 5px 4px; text-align: center; }}
  .school-popup .tile b {{ display: block; font-size: 16px; color: var(--ink); font-variant-numeric: tabular-nums; }}
  .school-popup .tile span {{ display: block; font-size: 10.5px; color: var(--ink-2); line-height: 1.2; }}
  .school-popup .warn {{ color: var(--warn); font-weight: 600; }}
  .school-popup .note {{ color: var(--ink-3); font-style: italic; margin: 0 0 6px; }}
  .school-popup ol {{ margin: 0; padding-left: 18px; }}
  .school-popup .actions {{ margin-top: 10px; }}

  /* compare */
  #compare {{ grid-area: compare; padding: 18px 20px; }}
  #compare-search-wrap {{ position: relative; max-width: 440px; margin: 4px 0 12px; }}
  #compare-search {{ font: inherit; width: 100%; padding: 8px 10px; border: 1px solid #c9d0d8;
    border-radius: 6px; box-sizing: border-box; }}
  #compare-results {{ position: absolute; top: 100%; left: 0; right: 0; z-index: 1500; display: none;
    list-style: none; margin: 4px 0 0; padding: 4px 0; max-height: 320px; overflow-y: auto; background: var(--surface);
    border: 1px solid var(--line); border-radius: 8px; box-shadow: var(--shadow); }}
  #compare-results li {{ padding: 6px 10px; cursor: pointer; }}
  #compare-results li.active {{ background: var(--accent-soft); }}
  #compare-results li.added {{ color: var(--ink-3); }}
  #compare-results li.none {{ color: var(--ink-3); cursor: default; }}
  #compare-table {{ overflow-x: auto; }}
  #compare table {{ border-collapse: collapse; width: 100%; font-size: 13px; font-variant-numeric: tabular-nums; }}
  #compare th, #compare td {{ text-align: left; padding: 7px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }}
  #compare thead th {{ min-width: 170px; }}
  #compare tbody th {{ color: var(--ink-2); font-weight: 600; white-space: nowrap; }}
  #compare td.best {{ background: var(--accent-soft); color: var(--accent-ink); font-weight: 700; }}
  #compare .rm {{ border: 0; background: none; color: var(--warn); cursor: pointer; font: inherit; font-size: 12px; padding: 0; }}
  .cmp-btn {{ font: inherit; font-size: 12px; font-weight: 600; border: 1px solid var(--accent); color: var(--accent-ink);
    background: var(--surface); border-radius: 6px; padding: 2px 8px; cursor: pointer; }}
  .cmp-btn:hover {{ background: var(--accent-soft); }}
  #safety-panel li .cmp-btn {{ margin: 0 0 0 4px; padding: 0 6px; font-size: 11px; }}
  #compare-pill {{ position: fixed; right: 16px; bottom: 16px; z-index: 2000; display: none;
    background: var(--navy); color: #fff; border: 0; border-radius: 20px; padding: 9px 16px;
    font: inherit; font-weight: 600; cursor: pointer; box-shadow: 0 4px 14px rgba(16,36,62,.3); }}

  /* methodology + footer */
  #about {{ grid-area: about; padding: 18px 20px; }}
  #about .cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px 32px; }}
  #about h3 {{ font-size: 14px; margin: 8px 0 4px; }}
  #about p {{ margin: 0 0 8px; color: var(--ink-2); }}
  #page-footer {{ grid-area: footer; color: var(--ink-3); font-size: 12.5px; border-top: 1px solid #d9dee4;
    padding-top: 14px; display: grid; grid-template-columns: 2fr 1fr; gap: 12px 32px; }}
  #page-footer h4 {{ margin: 0 0 4px; font-size: 12px; color: var(--ink-2); }}
  #page-footer ul {{ margin: 0; padding-left: 18px; }}
  #page-footer p {{ margin: 0 0 6px; }}

  @media (max-width: 860px) {{
    body {{ grid-template-columns: minmax(0, 1fr); padding: 0 12px 20px;
      grid-template-areas: "header" "map" "panel" "compare" "about" "footer"; }}
    #page-header {{ margin: 0 -12px; padding: 16px 12px; }}
    .folium-map {{ height: 62vh !important; }}
    #safety-panel {{ height: auto; max-height: none; }}
    #about .cols, #page-footer {{ grid-template-columns: 1fr; }}
    .map-panel {{ width: 150px; padding: 8px 10px; }}
    .map-panel details[open] summary {{ display: block; }}
    #page-header {{ gap: 12px; }}
    #page-header h1 {{ font-size: 20px; }}
    #page-header .brand {{ align-items: flex-start; }}
    #page-header .logo {{ width: 36px; height: 36px; }}
    #page-header p {{ font-size: 12.5px; }}
    #page-header .stats {{ display: grid; grid-template-columns: repeat(3, 1fr); width: 100%; gap: 6px; }}
    #page-header .stats div {{ min-width: 0; padding: 6px 8px; }}
    #page-header dd {{ font-size: 16px; }}
    #page-header dt {{ font-size: 10.5px; line-height: 1.25; }}
  }}
</style>
"""


# Location is only requested after the user clicks "Allow". The cookie stores just the choice
# ("granted"/"denied"), never the coordinates; nothing leaves the browser.
NEAR_YOU_JS = """
<script>
  const SCHOOLS = __SCHOOLS__;
  const CONSENT_COOKIE = "location_consent";
  let youLayer = null;

  function getConsent() {
    const m = document.cookie.match(/(?:^|; )location_consent=(granted|denied)/);
    if (m) return m[1];
    try { return localStorage.getItem(CONSENT_COOKIE); } catch (e) { return null; }  // file:// has no cookies
  }
  function setConsent(value) {
    document.cookie = CONSENT_COOKIE + "=" + value + "; max-age=" + (__DAYS__ * 86400) + "; path=/; SameSite=Lax";
    try { localStorage.setItem(CONSENT_COOKIE, value); } catch (e) {}
  }
  function forgetConsent() {
    document.cookie = CONSENT_COOKIE + "=; max-age=0; path=/; SameSite=Lax";
    try { localStorage.removeItem(CONSENT_COOKIE); } catch (e) {}
    stopWatching();
    if (youLayer) { youLayer.remove(); youLayer = null; }
    renderNearYou("ask");
  }

  function milesBetween(lat1, lon1, lat2, lon2) {
    const r = Math.PI / 180;
    const a = Math.sin((lat2 - lat1) * r / 2) ** 2 +
              Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin((lon2 - lon1) * r / 2) ** 2;
    return 2 * 3958.8 * Math.asin(Math.sqrt(a));
  }
  function esc(t) { const d = document.createElement("div"); d.textContent = t; return d.innerHTML; }

  // browser location can be miles off on laptops (it's guessed from the network), so always offer
  // typing an address or clicking the map instead; neither needs location permission
  function locationForm() {
    return '<form onsubmit="lookupAddress(this.q.value); return false;">' +
      '<input name="q" placeholder="Address, ZIP or place" aria-label="Address, ZIP or place">' +
      '<button>Go</button></form>' +
      '<div class="fine" style="margin-top:4px"><a href="#" onclick="pickOnMap(); return false;">Or pick a spot on the map</a></div>';
  }
  const PRIVACY = '<details class="fine"><summary>How we use your location</summary>' +
    'Your browser asks before sharing your location. It is only used on this page to find nearby schools and is ' +
    'never sent anywhere. If you say yes, a cookie remembers that for __DAYS__ days (not where you are). ' +
    'Typed addresses are looked up with NYC Planning GeoSearch.</details>';

  function renderNearYou(state, extra) {
    const box = document.getElementById("near-you");
    const forget = '<br><a href="#" class="fine" onclick="forgetConsent(); return false;">Forget my choice</a>';
    if (state === "ask" || state === "denied") {
      box.innerHTML = '<div class="ny-title">Find schools near you</div>' +
        '<button class="use-loc" onclick="allowLocation()">&#10148; Use my location</button>' +
        '<div class="or">or</div>' + locationForm() + PRIVACY;
    } else if (state === "loading") {
      box.innerHTML = 'Finding your location...';
    } else if (state === "message") {
      box.innerHTML = extra;
    } else if (state === "error") {
      box.innerHTML = '<b>Could not get your location.</b><br><span class="fine">' + esc(extra) + '</span><br>' +
        '<button class="secondary" onclick="locateUser()">Try again</button>' + locationForm() + forget;
    } else if (state === "results") {
      box.innerHTML = extra + locationForm() + PRIVACY + (getConsent() === "granted" ? forget : "");
    }
  }

  function allowLocation() { setConsent("granted"); locateUser(); }

  // Browsers often hand back a quick, rough or cached fix first (IP / Wi-Fi based on laptops), so watch
  // for a few seconds, keep the most accurate reading, and let the user drag the dot if it's still off.
  const WATCH_SECONDS = 20, GOOD_ENOUGH_METERS = 50;
  let watchId = null, bestFix = null, userPlaced = false;

  function stopWatching() {
    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
    watchId = null;
  }

  function locateUser() {
    if (!navigator.geolocation) { renderNearYou("error", "This browser doesn't support location."); return; }
    stopWatching();
    bestFix = null; userPlaced = false;
    renderNearYou("loading");
    watchId = navigator.geolocation.watchPosition(function (pos) {
      if (userPlaced) return;
      const c = pos.coords;
      if (bestFix && c.accuracy >= bestFix.accuracy) return;  // only ever improve
      const first = !bestFix;
      bestFix = {lat: c.latitude, lon: c.longitude, accuracy: c.accuracy};
      showNearby(bestFix.lat, bestFix.lon, bestFix.accuracy, first);
      if (c.accuracy <= GOOD_ENOUGH_METERS) stopWatching();
    }, function (err) {
      if (bestFix) return;  // keep the fix we already have
      stopWatching();
      const msg = err.code === 1 ? "Permission was blocked in the browser. Allow location for this page in your browser settings."
                                 : "Your browser couldn't determine where you are.";
      renderNearYou("error", msg);
    }, {enableHighAccuracy: true, timeout: WATCH_SECONDS * 1000, maximumAge: 0});
    setTimeout(stopWatching, WATCH_SECONDS * 1000);
  }

  function accuracyText(meters, label) {
    if (meters === null) {
      return (label ? "Showing schools near " + esc(label) + "." : "Location set by you.") +
             " Drag the blue dot to fine-tune.";
    }
    const shown = meters < 1000 ? "about " + Math.round(meters) + " m" : "about " + (meters / 1609.34).toFixed(1) + " mi";
    if (meters > 500) {
      return "Your browser could only estimate your location roughly (" + shown + "), probably from your network. " +
             "If it's wrong, type your address below or drag the blue dot.";
    }
    return "Accurate to " + shown + ". Not right? Type your address below or drag the blue dot.";
  }

  function setManualLocation(lat, lon, label) {
    stopWatching(); userPlaced = true;
    showNearby(lat, lon, null, true, label);
  }

  function lookupAddress(query) {
    query = query.trim();
    if (!query) return;
    renderNearYou("message", "Looking up " + esc(query) + "...");
    fetch("https://geosearch.planninglabs.nyc/v2/search?size=1&text=" + encodeURIComponent(query))
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) {
        const f = data.features && data.features[0];
        if (!f) {
          renderNearYou("message", "<b>No NYC match for " + esc(query) + ".</b><br>" +
                        "<span class='fine'>Try a street address, ZIP code or landmark.</span>" + locationForm());
          return;
        }
        setManualLocation(f.geometry.coordinates[1], f.geometry.coordinates[0], f.properties.label || query);
      })
      .catch(function () {
        renderNearYou("message", "<b>Address lookup isn't available right now.</b>" + locationForm());
      });
  }

  function pickOnMap() {
    const box = __MAP__.getContainer();
    box.classList.add("picking");
    box.scrollIntoView({behavior: "smooth", block: "nearest"});
    renderNearYou("message", "<b>Click the map where you are.</b><br>" +
                  "<a href='#' class='fine' onclick='cancelPick(); return false;'>Cancel</a>");
    __MAP__.off("click", pickHandler);
    __MAP__.once("click", pickHandler);
  }
  function pickHandler(e) {
    __MAP__.getContainer().classList.remove("picking");
    setManualLocation(e.latlng.lat, e.latlng.lng, null);
  }
  function cancelPick() {
    __MAP__.off("click", pickHandler);
    __MAP__.getContainer().classList.remove("picking");
    if (bestFix) showNearby(bestFix.lat, bestFix.lon, bestFix.accuracy, false);
    else renderNearYou(getConsent() === "granted" ? "error" : getConsent() || "ask", "No location yet.");
  }

  function showNearby(lat, lon, accuracy, zoom, label) {
    const near = SCHOOLS.map(function (s) { return Object.assign({d: milesBetween(lat, lon, s.lat, s.lon)}, s); })
                        .sort(function (a, b) { return a.d - b.d; }).slice(0, __NEAR_N__);
    if (near[0].d > 10 && accuracy !== null) {
      renderNearYou("results", "<b>You're outside NYC.</b><br><span class='fine'>The closest school in this map is " +
                    near[0].d.toFixed(0) + " miles away.</span>");
      return;
    }
    if (youLayer) youLayer.remove();
    const dot = L.marker([lat, lon], {
      draggable: true, zIndexOffset: 2000, title: "You are here (drag to adjust)",
      icon: L.divIcon({className: "you-dot", iconSize: [18, 18]}),
    });
    dot.on("dragend", function () {
      stopWatching(); userPlaced = true;
      const p = dot.getLatLng();
      showNearby(p.lat, p.lng, null, false, null);
    });
    const parts = [
      L.circle([lat, lon], {radius: __NEAR_MILES__ * 1609.34, color: "#2c7fb8", weight: 1, dashArray: "4 4",
                            fill: false, interactive: false}),
      dot,
    ];
    if (accuracy !== null) {
      parts.unshift(L.circle([lat, lon], {radius: accuracy, stroke: false, fillColor: "#2c7fb8", fillOpacity: 0.15,
                                          interactive: false}));
    }
    youLayer = L.layerGroup(parts).addTo(__MAP__);

    const items = near.map(function (s) {
      return '<li onclick="focusSchool(window.' + s.marker + ')"><span class="nm">' + esc(s.name) + '</span>' +
             compareButton(s.dbn) + '<br>' +
             '<span class="meta">' + s.d.toFixed(2) + ' mi &middot; #' + s.rank + ' &middot; score ' + s.score + '</span></li>';
    }).join("");
    renderNearYou("results", "<b>Schools near you</b><br><span class='fine'>" + accuracyText(accuracy, label) + "</span>" +
                             "<ol>" + items + "</ol>");
    if (zoom) {
      __MAP__.fitBounds(L.latLngBounds([[lat, lon]].concat(near.map(function (s) { return [s.lat, s.lon]; }))).pad(0.2));
    }
  }

  function goToSchool(dbn) {
    const s = SCHOOLS.find(function (x) { return x.dbn === dbn; });
    if (s) focusSchool(window[s.marker]);
  }

  // wait for folium's scripts (which create the map and markers) to run
  window.addEventListener("load", function () {
    const consent = getConsent();
    if (consent === "granted") locateUser();
    else renderNearYou(consent === "denied" ? "denied" : "ask");
  });
</script>
"""


COMPARE_JS = """
<script>
  const BY_DBN = Object.fromEntries(SCHOOLS.map(function (s) { return [s.dbn, s]; }));
  // [label, field, which value is better: "low", "high" or null for text]
  const COMPARE_ROWS = [
    ["Safety rank", "rank", "low"], ["Safety score", "score", "high"],
    ["Level", "level", null], ["Borough", "borough", null], ["ZIP", "zip", null], ["Focus", "focus", null],
    ["Students", "students", null], ["Course pass rate", "pass_rate", "high", "%"],
    ["ELA proficient", "ela_prof", "high", "%"], ["Math proficient", "math_prof", "high", "%"],
    ["Students who feel safe", "survey_safety", "high", "%"],
    ["Food safety score", "food_score", "high", "/100"], ["Cafeteria inspections", "food_inspections", null],
    ["Critical food violations", "food_critical", "low"], ["Inspections with pests noted", "food_pest_visits", "low"],
    ["Under-18 in crashes (ZIP, 5 yrs)", "zip_involved", "low"], ["Injured (ZIP)", "zip_injured", "low"],
    ["Killed (ZIP)", "zip_killed", "low"], ["Pedestrians / cyclists (ZIP)", "zip_ped_or_bike", "low"],
    ["Under-18 in crashes within __RADIUS__ mi", "near_involved", "low"],
    ["Injured within __RADIUS__ mi", "near_injured", "low"], ["Killed within __RADIUS__ mi", "near_killed", "low"],
  ];
  let compareList = [];
  try { compareList = JSON.parse(localStorage.getItem("compare_schools") || "[]").filter(function (d) { return BY_DBN[d]; }); }
  catch (e) {}

  function compareButton(dbn) {
    return ' <button class="cmp-btn" title="Add to compare" onclick="event.stopPropagation(); addCompare(\\'' +
           dbn + '\\')">+</button>';
  }
  function saveCompare() { try { localStorage.setItem("compare_schools", JSON.stringify(compareList)); } catch (e) {} }

  function addCompare(dbn) {
    if (compareList.includes(dbn)) { renderCompare(); return; }
    if (compareList.length >= __MAX__) {
      alert("You can compare up to __MAX__ schools. Remove one from the compare table first.");
      return;
    }
    compareList.push(dbn);
    saveCompare(); renderCompare();
  }
  function removeCompare(dbn) {
    compareList = compareList.filter(function (d) { return d !== dbn; });
    saveCompare(); renderCompare();
  }

  function renderCompare() {
    const box = document.getElementById("compare-table");
    const pill = document.getElementById("compare-pill");
    pill.textContent = "Compare (" + compareList.length + ") \u2193";
    pill.style.display = compareList.length ? "block" : "none";
    if (!compareList.length) {
      box.innerHTML = '<p class="sub">No schools yet. Use <b>+ Compare</b> in a map popup, the <b>+</b> next to a ' +
                      'school in the lists, or search above.</p>';
      return;
    }
    const picked = compareList.map(function (d) { return BY_DBN[d]; });
    let rows = "";
    COMPARE_ROWS.forEach(function (row) {
      const vals = picked.map(function (s) { return s[row[1]]; });
      const known = vals.filter(function (v) { return v !== null && v !== undefined; });
      let best = null;
      if (row[2] && known.length > 1) {
        const target = row[2] === "low" ? Math.min.apply(null, known) : Math.max.apply(null, known);
        if (known.some(function (v) { return v !== target; })) best = target;  // no highlight if all tie
      }
      rows += "<tr><th>" + row[0] + "</th>" + vals.map(function (v) {
        const shown = v === null || v === undefined ? "n/a" : row[1] === "score" ? v + "/100" :
                      row[1] === "rank" ? "#" + v + " of " + SCHOOLS.length : v + (row[3] || "");
        return "<td" + (v === best ? ' class="best"' : "") + ">" + esc(String(shown)) + "</td>";
      }).join("") + "</tr>";
    });
    const head = picked.map(function (s) {
      return '<th><a href="#" onclick="focusSchool(window.' + s.marker + '); return false;">' + esc(s.name) + '</a><br>' +
             '<button class="rm" onclick="removeCompare(\\'' + s.dbn + '\\')">Remove</button></th>';
    }).join("");
    box.innerHTML = "<table><thead><tr><th></th>" + head + "</tr></thead><tbody>" + rows + "</tbody></table>" +
                    '<p class="sub">Green = best among the schools compared. ' +
                    '<a href="#" onclick="compareList = []; saveCompare(); renderCompare(); return false;">Clear all</a></p>';
  }

  // "P.S./I.S. 30" -> "ps is 30", "is30" -> "is 30", so people can type names loosely
  function normalize(t) {
    return String(t).toLowerCase().normalize("NFD").replace(/[.'’]/g, "")
      .replace(/([a-z])([0-9])/g, "$1 $2").replace(/([0-9])([a-z])/g, "$1 $2")
      .replace(/[^a-z0-9]+/g, " ").trim();
  }
  SCHOOLS.forEach(function (s) {
    s.nameKey = normalize(s.name);
    s.nameWords = s.nameKey.split(" ");
    s.metaWords = normalize(s.borough + " " + s.level + " " + s.dbn + " " + s.zip).split(" ");
  });

  function searchSchools(query, limit) {
    const q = normalize(query);
    if (!q) return [];
    const tokens = q.split(" ");
    const hits = [];
    const prefixOf = function (tok) { return function (w) { return w.startsWith(tok); }; };
    SCHOOLS.forEach(function (s) {
      let score = 0;
      // the name counts more than borough/level/ID/ZIP; a whole word beats a prefix ("30" beats "303")
      for (const tok of tokens) {
        if (s.nameWords.includes(tok)) score += 3;
        else if (s.nameWords.some(prefixOf(tok))) score += 2;
        else if (s.metaWords.includes(tok)) score += 1;
        else if (s.metaWords.some(prefixOf(tok))) score += 0.5;
        else return;  // every word typed has to match something
      }
      const padded = " " + s.nameKey + " ";
      if (padded.startsWith(" " + q + " ")) score += 5;
      else if (padded.includes(" " + q + " ")) score += 4;
      else if (s.nameKey.startsWith(q)) score += 2;
      hits.push([score, s]);
    });
    hits.sort(function (a, b) { return b[0] - a[0] || a[1].name.length - b[1].name.length; });
    return hits.slice(0, limit).map(function (h) { return h[1]; });
  }

  function setupSearch() {
    const input = document.getElementById("compare-search");
    const list = document.getElementById("compare-results");
    let results = [], active = 0;

    function close() { list.style.display = "none"; input.setAttribute("aria-expanded", "false"); }
    function draw() {
      if (!input.value.trim()) { close(); return; }
      list.innerHTML = results.length ? results.map(function (s, i) {
        const added = compareList.includes(s.dbn);
        return '<li role="option" data-i="' + i + '" class="' + (i === active ? "active " : "") + (added ? "added" : "") + '">' +
               esc(s.name) + '<br><span class="meta">' + s.level + ' &middot; ' + s.borough + ' &middot; ZIP ' + s.zip +
               ' &middot; #' + s.rank + (added ? ' &middot; already added' : '') + '</span></li>';
      }).join("") : '<li class="none">No schools match "' + esc(input.value) + '"</li>';
      list.style.display = "block";
      input.setAttribute("aria-expanded", "true");
      const el = list.querySelector("li.active");
      if (el) el.scrollIntoView({block: "nearest"});
    }
    function pick(i) {
      if (!results[i]) return;
      addCompare(results[i].dbn);
      input.value = ""; close();
    }

    input.addEventListener("input", function () { results = searchSchools(input.value, 12); active = 0; draw(); });
    input.addEventListener("focus", draw);
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") { active = Math.min(active + 1, results.length - 1); draw(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); draw(); e.preventDefault(); }
      else if (e.key === "Enter") { pick(active); e.preventDefault(); }
      else if (e.key === "Escape") close();
    });
    // mousedown fires before the input loses focus, so the click isn't lost
    list.addEventListener("mousedown", function (e) {
      const li = e.target.closest("li[data-i]");
      if (li) { e.preventDefault(); pick(+li.dataset.i); }
    });
    input.addEventListener("blur", close);
  }

  function setupCompare() {
    setupSearch();
    document.getElementById("compare-pill").addEventListener("click", function () {
      document.getElementById("compare").scrollIntoView({behavior: "smooth"});
    });
    renderCompare();
  }
  window.addEventListener("load", setupCompare);
</script>
"""


# One control panel on the map: color-by switch, legend and layer toggles (replaces folium's
# LayerControl and branca legend). Also re-fits the map after layout so it never opens zoomed in.
MAP_CONTROLS_JS = """
<script>
  const SCORE_STOPS = __STOPS__;
  function hexRgb(h) { return [1, 3, 5].map(function (i) { return parseInt(h.slice(i, i + 2), 16); }); }
  function scoreColor(v) {
    const i = v <= 50 ? 0 : 1, t = (v - i * 50) / 50;
    const a = hexRgb(SCORE_STOPS[i]), b = hexRgb(SCORE_STOPS[i + 1]);
    return "rgb(" + a.map(function (x, k) { return Math.round(x + (b[k] - x) * t); }).join(",") + ")";
  }
  let colorField = "score";
  function colorSchools(field) {
    colorField = field;
    SCHOOLS.forEach(function (s) {
      const m = window[s.circle];
      if (!m) return;
      const v = s[field];
      m.setStyle(v === null || v === undefined
        ? {fillColor: "#ffffff", fillOpacity: 1, dashArray: "2 2", color: "#6b7685", opacity: 1}
        : {fillColor: scoreColor(v), fillOpacity: 0.95, dashArray: null, color: "#3d4450", opacity: 0.55});
    });
  }
  // dots grow as you zoom in so the citywide view isn't a solid mass
  function sizeDots() {
    const z = __MAP__.getZoom(), r = z >= 15 ? 9 : z >= 13 ? 7 : z >= 12 ? 5.5 : 4.5;
    SCHOOLS.forEach(function (s) { const m = window[s.circle]; if (m) m.setRadius(r); });
  }

  window.addEventListener("load", function () {
    const map = __MAP__, layers = __LAYERS__;
    map.options.zoomSnap = 0.25;
    map.invalidateSize();
    map.fitBounds(__BOUNDS__, {padding: [10, 10]});
    map.on("zoomend", sizeDots);
    sizeDots();
    colorSchools("score");

    const ctl = L.control({position: "topright"});
    ctl.onAdd = function () {
      const div = L.DomUtil.create("div", "map-panel");
      const toggles = layers.map(function (l, i) {
        return '<label><input type="checkbox" data-layer="' + i + '"' + (l.on ? " checked" : "") + '> ' + l.label + '</label>';
      }).join("");
      // on phones only the color key shows; the options fold away so they don't cover the map
      const wide = window.innerWidth > 860;
      div.innerHTML =
        '<h5 class="key-title">Traffic safety</h5>' +
        '<div class="ramp"></div><div class="ends"><span>Higher risk</span><span>Safer</span></div>' +
        '<details' + (wide ? " open" : "") + '><summary>Options</summary>' +
        '<section><h5>Color schools by</h5>' +
        '<label><input type="radio" name="color-by" value="score" checked> Traffic safety</label>' +
        '<label><input type="radio" name="color-by" value="food_score"> Cafeteria food safety</label>' +
        '<div class="nodata"><i></i> No data for this school</div></section>' +
        '<section><h5>Show on map</h5>' + toggles + '</section></details>';
      L.DomEvent.disableClickPropagation(div);
      L.DomEvent.disableScrollPropagation(div);
      div.addEventListener("change", function (e) {
        if (e.target.name === "color-by") {
          colorSchools(e.target.value);
          div.querySelector(".key-title").textContent = e.target.parentNode.textContent.trim();
        }
        if (e.target.dataset.layer !== undefined) {
          const layer = window[layers[+e.target.dataset.layer].name];
          if (e.target.checked) map.addLayer(layer); else map.removeLayer(layer);
          if (e.target.checked) colorSchools(colorField);
        }
      });
      return div;
    };
    ctl.addTo(map);
  });
</script>
"""


def near_you_js(schools, markers, circles, layer_toggles, map_name):
    stat_cols = ["zip_involved", "zip_injured", "zip_killed", "zip_ped_or_bike",
                 "near_involved", "near_injured", "near_killed"]
    data = [{"dbn": s["dbn"], "name": s["name"], "lat": round(s["lat"], 5), "lon": round(s["lon"], 5),
             "rank": int(s["safety_rank"]), "score": round(s["safety_score"]), "marker": markers[s["dbn"]],
             "level": s["level"], "borough": s["borough"], "zip": int(s["zip"]), "focus": s["focus"],
             **{c: int(s[c]) for c in stat_cols},
             "circle": circles[s["dbn"]],
             **{c: None if pd.isna(s[c]) else round(s[c]) for c in ["students", "pass_rate", "ela_prof",
                                                                      "math_prof", "survey_safety", "food_score",
                                                                      "food_inspections", "food_critical",
                                                                      "food_pest_visits"]}}
            for _, s in schools.iterrows()]
    return (NEAR_YOU_JS.replace("__SCHOOLS__", json.dumps(data)).replace("__MAP__", map_name)
            .replace("__NEAR_N__", str(NEAR_N)).replace("__NEAR_MILES__", str(NEAR_MILES))
            .replace("__DAYS__", str(CONSENT_DAYS))
            + COMPARE_JS.replace("__MAX__", str(COMPARE_MAX)).replace("__RADIUS__", str(RADIUS_MILES))
            + MAP_CONTROLS_JS.replace("__MAP__", map_name).replace("__STOPS__", json.dumps(SCORE_COLORS))
            .replace("__LAYERS__", json.dumps(layer_toggles))
            .replace("__BOUNDS__", json.dumps([[schools["lat"].min(), schools["lon"].min()],
                                                [schools["lat"].max(), schools["lon"].max()]])))


def panel_item(s, marker_name):
    return (f'<li onclick="focusSchool({marker_name})">'
            f'<span class="nm">{html.escape(s["name"])}</span>'
            f'<button class="cmp-btn" title="Add to compare" onclick="event.stopPropagation(); addCompare(\'{s["dbn"]}\')">+</button><br>'
            f'<span class="meta">{s["borough"]} &middot; score {s["safety_score"]:.0f} &middot; {s["focus"]}</span></li>')


PAGE_HEAD = """
<title>NYC School Safety Map</title>
<meta name="description" content="Compare NYC middle and high schools by traffic crashes involving young people
  and cafeteria health inspections.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Crect
  width='24' height='24' rx='6' fill='%232a78d6'/%3E%3Cpath d='M12 4 6 6.5v4c0 3.4 2.5 5.9 6 6.8 3.5-.9 6-3.4
  6-6.8v-4z' fill='%23fff'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap" rel="stylesheet">
"""
LOGO_SVG = ('<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round"><path d="M12 2 3 6v6c0 5 3.8 8.7 9 10 5.2-1.3 9-5 9-10V6z"/>'
            '<path d="m8.5 12 2.5 2.5 4.5-5"/></svg>')
DATA_SOURCES = [  # (dataset name on NYC Open Data, what it's used for)
    ("Motor Vehicle Collisions - Crashes", "crash locations"),
    ("Motor Vehicle Collisions - Person", "ages and injuries of people in crashes"),
    ("DOHMH School Cafeteria Inspections", "cafeteria health inspections"),
    ("2016 DOE High School Directory", "high school details"),
    ("2021 DOE Middle School Directory", "middle school details, pass rates and next schools"),
]


def page_sections(schools, markers, circles, layer_toggles, map_name, stats):
    best = schools.iloc[0]
    top = "".join(panel_item(s, markers[s["dbn"]]) for _, s in schools.head(TOP_N).iterrows())
    per_borough = schools.groupby("borough").head(1).sort_values("borough")
    boroughs = "".join(panel_item(s, markers[s["dbn"]]) for _, s in per_borough.iterrows())
    highlight = f'<br><i>{html.escape(best["highlight"])}</i>' if best["highlight"] else ""
    return f"""
    {PAGE_CSS}
    <script>
      function focusSchool(marker) {{
        document.querySelector(".folium-map").scrollIntoView({{behavior: "smooth", block: "nearest"}});
        {map_name}.flyTo(marker.getLatLng(), 16);
        {map_name}.once("moveend", function () {{ if (marker._map) marker.openPopup(); }});
      }}
    </script>
    {near_you_js(schools, markers, circles, layer_toggles, map_name)}
    <header id="page-header">
      <div class="brand">
        <div class="logo">{LOGO_SVG}</div>
        <div>
          <h1>NYC School Safety Map</h1>
          <p>How safe are the streets and cafeterias around New York City's middle and high schools?
            Compare schools by traffic crashes involving young people and by health inspection results.</p>
        </div>
      </div>
      <dl class="stats">
        <div><dd>{len(schools):,}</dd><dt>schools mapped</dt></div>
        <div><dd>{stats['victims']:,}</dd><dt>under-18 crash records</dt></div>
        <div><dd>{stats['inspections']:,}</dd><dt>cafeteria inspections</dt></div>
      </dl>
    </header>
    <aside id="safety-panel">
        <div id="near-you"></div>
        <p class="sub" style="margin-top:10px">Click any school below to zoom to it on the map.</p>
        <h3>Safest school</h3>
        <div class="card" onclick="focusSchool({markers[best['dbn']]})">
          <span class="title">{html.escape(best['name'])}</span>
          {best['level']} school &middot; {best['borough']} &middot; score {best['safety_score']:.0f}/100<br>
          <span class="tags">Focus: {best['focus']}</span>{highlight}
        </div>
        <h3>Top {TOP_N} safest &#9733;</h3>
        <ol>{top}</ol>
        <h3>Safest in each borough</h3>
        <ul>{boroughs}</ul>
    </aside>
    <section id="compare" class="card-box">
      <h2>Compare schools</h2>
      <p class="sub">Pick up to {COMPARE_MAX} schools to see their safety numbers side by side.</p>
      <div id="compare-search-wrap">
        <input id="compare-search" placeholder="Search by name, number (e.g. is 30), borough or ZIP..."
          autocomplete="off" role="combobox" aria-expanded="false" aria-controls="compare-results">
        <ul id="compare-results" role="listbox"></ul>
      </div>
      <div id="compare-table"></div>
    </section>
    <button id="compare-pill"></button>
    <section id="about" class="card-box">
      <h2>How the scores work</h2>
      <div class="cols">
        <div>
          <h3>Traffic safety</h3>
          <p>Every person under 18 involved in a crash counts {W_INVOLVED}, each one injured adds {W_INJURED}, and
            each one killed adds {W_KILLED}. Schools are ranked by that total for their ZIP code
            ({stats['crash_period']}), with ties broken by crashes within {RADIUS_MILES} mi of the school.
            The score is a percentile: 100 means the ZIP code with the fewest young crash victims.</p>
        </div>
        <div>
          <h3>Cafeteria food safety</h3>
          <p>Scored separately; it doesn't change the traffic rank. Each critical violation (like mice, food at
            unsafe temperatures, or food not protected from contamination) counts {W_CRITICAL}, every other
            violation counts {W_GENERAL}, divided by the number of inspections ({stats['food_period']}).
            Also a percentile, so 100 is the cleanest record. Schools sharing a building share a cafeteria.</p>
        </div>
      </div>
    </section>
    <footer id="page-footer">
      <div>
        <h4>Data sources</h4>
        <ul>{"".join(f'<li><a href="https://data.cityofnewyork.us/browse?q={html.escape(name).replace(' ', '+')}" '
                     f'target="_blank" rel="noopener">{html.escape(name)}</a>, {use}</li>' for name, use in DATA_SOURCES)}</ul>
        <p style="margin-top:6px">All data from NYC Open Data. Address search by NYC Planning GeoSearch.
          Map tiles &copy; OpenStreetMap contributors &copy; CARTO.</p>
      </div>
      <div>
        <h4>About this project</h4>
        <p>A CTP project by Brandon and Simon.</p>
        <p>Scores are estimates built from public records to help compare schools. They are not official
          ratings from the NYC Department of Education or the Health Department.</p>
      </div>
    </footer>
    """


def build_map(schools, victims, stats):
    m = folium.Map(location=[40.7128, -73.95], zoom_start=11, tiles=None, height=MAP_HEIGHT, min_zoom=10,
                   max_bounds=True, **NYC_BOUNDS)
    # CARTO's public basemap needs no API key, so nothing secret ends up in the published HTML
    folium.TileLayer(
        tiles="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", subdomains="abcd",
        attr="&copy; OpenStreetMap contributors &copy; CARTO",
        name="CARTO light",
    ).add_to(m)
    m.get_root().header.add_child(folium.Element(PAGE_HEAD))
    colormap = cm.LinearColormap(SCORE_COLORS, vmin=0, vmax=100)  # legend lives in the map panel

    heat = victims.dropna(subset=["lat"])
    heatmap = HeatMap(heat[["lat", "lon"]].to_numpy().tolist(), name="Under-18 crash victims (heatmap)",
                      radius=8, blur=10, min_opacity=0.3, show=False)
    heatmap.add_to(m)

    radius_layer = folium.FeatureGroup(name=f"{RADIUS_MILES} mi radius", show=False)
    layers = {lvl: folium.FeatureGroup(name=f"{lvl} schools") for lvl in sorted(schools["level"].unique())}
    top_layer = folium.FeatureGroup(name=f"&#9733; Top {TOP_N} safest")
    markers = {}  # dbn -> JS variable name, so the side panel can zoom to a school
    circles = {}  # dbn -> the school's dot, recolored by "Color schools by"
    total = len(schools)
    for _, s in schools.iterrows():
        color = colormap(s["safety_score"])
        marker = folium.CircleMarker(
            [s["lat"], s["lon"]], radius=4.5, color="#3d4450", weight=1, opacity=0.55, fill=True,
            fill_color=color, fill_opacity=0.95,
            tooltip=f"#{s['safety_rank']} {s['name']}",
            popup=folium.Popup(popup_html(s, total), max_width=360),
        ).add_to(layers[s["level"]])
        markers[s["dbn"]] = circles[s["dbn"]] = marker.get_name()
        folium.Circle([s["lat"], s["lon"]], radius=RADIUS_MILES * 1609.34, color=color,
                      weight=1, fill=True, fill_opacity=0.08).add_to(radius_layer)

    for _, s in schools.head(TOP_N).iterrows():
        star = folium.Marker(
            [s["lat"], s["lon"]],
            icon=folium.DivIcon(html='<div class="top-star">&#9733;</div>', icon_size=(22, 22), icon_anchor=(11, 11),
                                class_name=""),
            tooltip=f"#{s['safety_rank']} safest: {s['name']}",
            popup=folium.Popup(popup_html(s, total), max_width=360),
            z_index_offset=1000,
        ).add_to(top_layer)
        markers[s["dbn"]] = star.get_name()

    radius_layer.add_to(m)
    for layer in layers.values():
        layer.add_to(m)
    top_layer.add_to(m)
    layer_toggles = [{"name": layers[lvl].get_name(), "label": f"{lvl} schools", "on": True} for lvl in layers]
    layer_toggles += [
        {"name": top_layer.get_name(), "label": f"&#9733; Top {TOP_N} (traffic)", "on": True},
        {"name": heatmap.get_name(), "label": "Crash heatmap (under 18)", "on": False},
        {"name": radius_layer.get_name(), "label": f"{RADIUS_MILES} mi around schools", "on": False},
    ]
    m.fit_bounds([[schools["lat"].min(), schools["lon"].min()], [schools["lat"].max(), schools["lon"].max()]],
                 padding=(20, 20))
    m.get_root().html.add_child(folium.Element(page_sections(schools, markers, circles, layer_toggles, m.get_name(), stats)))
    m.save(MAP_OUT)
    print(f"saved {MAP_OUT}")


def main():
    schools = load_schools()
    victims = load_victims()
    schools = nearby_stats(schools, victims)
    sites = load_cafeterias()
    schools = match_cafeterias(schools, sites)
    schools = rank(schools, zip_scores(victims))
    build_map(schools, victims, page_stats(victims, sites))

    cols = ["safety_rank", "name", "borough", "zip", "zip_severity", "near_severity"]
    print("\nsafest 5:\n", schools[cols].head().to_string(index=False))
    print("\nleast safe 5:\n", schools[cols].tail().to_string(index=False))


if __name__ == "__main__":
    main()
