"""Build the NYC School Safety Map page (school_safety_map.html).

safety_data.py loads and scores the data; this file turns it into one self-contained HTML page:
a folium map (tiles + crash heatmap) plus the page template, styles and script from web/.
"""
import html
import json
from pathlib import Path

import folium
import pandas as pd
from folium.plugins import HeatMap

import safety_data as sd

WEB_DIR = Path(__file__).parent / "web"
MAP_OUT = sd.OUTPUT_DIR / "school_safety_map.html"

NYC_BOUNDS = {"min_lat": 40.47, "max_lat": 40.93, "min_lon": -74.28, "max_lon": -73.68}
TOP_N = 10  # lowest-risk schools marked with a star
NEAR_N = 8  # schools listed under "Schools near you"
NEAR_MILES = 1.0  # radius drawn around the user's location
COMPARE_MAX = 4
CONSENT_DAYS = 180  # how long the location-consent cookie lasts
# diverging score scale: red (higher risk) -> neutral gray (median) -> blue (safer); checked for color blindness
SCORE_COLORS = ["#e34948", "#d6d5d0", "#2a78d6"]
CHART_JS = "https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.js"

DATA_SOURCES = [  # (dataset name, where to find it, what it's used for)
    ("Motor Vehicle Collisions - Crashes", "NYC Open Data", "crash locations and times"),
    ("Motor Vehicle Collisions - Person", "NYC Open Data", "ages and injuries of people in crashes"),
    ("DOHMH School Cafeteria Inspections", "NYC Open Data", "cafeteria health inspections"),
    ("311 Service Requests from 2020 to Present", "NYC Open Data", "street-condition complaints"),
    ("2016 DOE High School Directory", "NYC Open Data", "high school details"),
    ("2021 DOE High School Directory", "NYC Open Data", "graduation, college and attendance rates"),
    ("2021 DOE Middle School Directory", "NYC Open Data", "middle school details, pass rates and next schools"),
    ("2021 - 2022 Average Class Size by School", "NYC Open Data", "class sizes"),
    ("Modified Zip Code Tabulation Areas (MODZCTA)", "NYC Open Data", "ZIP code boundaries"),
    ("American Community Survey 2022, table B09001", "US Census Bureau", "children living in each ZIP code"),
]


def num(v, digits=0):
    """JSON-friendly number: None for missing, int when no decimals are wanted."""
    if v is None or pd.isna(v):
        return None
    return int(round(v)) if digits == 0 else round(float(v), digits)


def text(v):
    return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)


def short(desc, limit=150):
    desc = text(desc).strip()
    return desc if len(desc) <= limit else desc[:limit].rsplit(" ", 1)[0] + "..."


def zip_areas(schools, victims):
    """ZIP code outlines (filtered_data/nyc_zip_areas.geojson) with each area's schools and crash numbers.

    NYC groups a few tiny one-building ZIPs into their neighbors, so an area can cover several ZIPs."""
    geo = json.loads((sd.FILTERED_DIR / "nyc_zip_areas.geojson").read_text())
    children = pd.read_csv(sd.FILTERED_DIR / "zip_under18_population.csv").set_index("zip")["under18"]
    by_zip = victims.groupby(victims["zip"].astype(int)).agg(crashes=("COLLISION_ID", "nunique"),
                                                               young=("COLLISION_ID", "size"))
    city_crashes = by_zip["crashes"].sum()
    area_for_zip = {}
    for f in geo["features"]:
        zips = [int(z) for z in f["properties"]["zips"]]
        area = f["properties"]["modzcta"]
        area_for_zip.update({z: area for z in zips})
        in_area = schools[schools["zip"].astype(int).isin(zips)]
        crashes = int(by_zip["crashes"].reindex(zips).fillna(0).sum())
        young = int(by_zip["young"].reindex(zips).fillna(0).sum())
        kids = int(children.reindex(zips).fillna(0).sum())
        boroughs = in_area["borough"].mode()
        f["properties"] = {
            "id": area, "zips": [str(z) for z in zips], "borough": boroughs.iloc[0] if len(boroughs) else "",
            "schools": in_area.sort_values("safety_rank")["dbn"].tolist(),
            "crashes": crashes, "young": young, "pctCity": round(100 * crashes / city_crashes, 2),
            "children": kids, "rate": round(1000 * young / kids) if kids >= sd.MIN_ZIP_CHILDREN else None,
        }
    return geo, area_for_zip


def school_record(s):
    """Everything the browser needs for one school (popups are built from this when clicked)."""
    return {
        "dbn": s["dbn"], "name": s["name"], "level": s["level"], "borough": s["borough"],
        "address": text(s["address"]), "zip": int(s["zip"]), "lat": round(s["lat"], 5), "lon": round(s["lon"], 5),
        "focus": s["focus"], "hl": s["highlight"], "web": s["website"], "grades": s["grades"], "hours": s["hours"],
        "students": num(s["students"]), "classSize": num(s["class_size"]),
        "pass": num(s["pass_rate"]), "ela": num(s["ela_prof"]), "math": num(s["math_prof"]),
        "feelSafe": num(s["survey_safety"]), "hsSafe": num(s["pct_stu_safe"]),
        "grad": num(s["graduation_rate"]), "college": num(s["college_career_rate"]), "attend": num(s["attendance_rate"]),
        "ap": s["ap_courses"], "lang": s["languages"], "next": [list(x) for x in s["next_hs"]],
        "score": num(s["safety_score"]), "rank": int(s["safety_rank"]), "top": bool(s["safety_rank"] <= TOP_N),
        "nearInv": num(s["near_involved"]), "nearInj": num(s["near_injured"]), "nearKill": num(s["near_killed"]),
        "nearCom": num(s["near_commute"]), "zipInv": num(s["zip_involved"]), "zipRate": num(s["zip_rate"]),
        "food": num(s["food_score"]), "insp": num(s["food_inspections"]), "crit": num(s["food_critical"]),
        "gen": num(s["food_general"]), "pest": num(s["food_pest_visits"]), "fLastV": num(s["food_last_violations"]),
        "fLast": f"{s['food_last_date']:%b %d, %Y}" if pd.notna(s["food_last_date"]) else "",
        "fCrit": short(s["food_last_critical"]),
        "fCritDate": f"{s['food_last_critical_date']:%b %Y}" if pd.notna(s["food_last_critical_date"]) else "",
        "s311": s["street_311"], "s311t": int(s["street_311_total"]), "area": s["zip_area"],
    }


def page_html(schools, stats, trend):
    sources = "".join(
        f'<li><a href="https://data.cityofnewyork.us/browse?q={html.escape(name).replace(" ", "+")}" target="_blank" '
        f'rel="noopener">{html.escape(name)}</a>, {use}</li>' if where == "NYC Open Data"
        else f"<li>{html.escape(name)} ({where}), {use}</li>"
        for name, where, use in DATA_SOURCES)
    months = trend["months"]
    month = lambda m: pd.Period(m).strftime("%b %Y")
    values = {
        "SCHOOLS_N": f"{len(schools):,}", "VICTIMS": f"{stats['victims']:,}", "INSPECTIONS": f"{stats['inspections']:,}",
        "CRASH_PERIOD": stats["crash_period"].replace(" - ", " to "), "FOOD_PERIOD": stats["food_period"].replace(" - ", " to "),
        "TREND_RANGE": f"{month(months[0])} to {month(months[-1])}", "RADIUS": str(sd.RADIUS_MILES),
        "W_INVOLVED": str(sd.W_INVOLVED), "W_INJURED": str(sd.W_INJURED), "W_KILLED": str(sd.W_KILLED),
        "W_CRITICAL": str(sd.W_CRITICAL), "W_GENERAL": str(sd.W_GENERAL), "COMPARE_MAX": str(COMPARE_MAX),
        "SOURCES": sources,
    }
    page = (WEB_DIR / "page.html").read_text()
    for key, value in values.items():
        page = page.replace(f"__{key}__", value)
    return page


def head_html():
    icon = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Crect width='24' "
            "height='24' rx='6' fill='%232a78d6'/%3E%3Cpath d='M12 4 6 6.5v4c0 3.4 2.5 5.9 6 6.8 3.5-.9 6-3.4 6-6.8v-4z' "
            "fill='%23fff'/%3E%3C/svg%3E")
    return f"""
<title>NYC School Safety Map</title>
<meta name="description" content="Compare NYC middle and high schools by traffic crashes involving young people, street
  conditions and cafeteria health inspections.">
<link rel="icon" href="{icon}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap" rel="stylesheet">
<style>{(WEB_DIR / "map.css").read_text()}</style>
<script src="{CHART_JS}"></script>
"""


def build_page(schools, victims, stats, trend):
    m = folium.Map(location=[40.7128, -73.95], zoom_start=11, tiles=None, min_zoom=10, max_bounds=True, **NYC_BOUNDS)
    # Esri's light gray basemap (plus its street-name layer) needs no API key, so nothing secret ends up in the
    # published HTML. CARTO's tiles now require a key and show a watermark without one.
    esri = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/{}/MapServer/tile/{{z}}/{{y}}/{{x}}"
    attribution = "Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors"
    folium.TileLayer(tiles=esri.format("World_Light_Gray_Base"), attr=attribution, max_native_zoom=16).add_to(m)
    folium.TileLayer(tiles=esri.format("World_Light_Gray_Reference"), attr=attribution, max_native_zoom=16,
                     overlay=True).add_to(m)
    heat = victims.dropna(subset=["lat"])
    heatmap = HeatMap(heat[["lat", "lon"]].round(4).to_numpy().tolist(), radius=8, blur=10, min_opacity=0.3, show=False)
    heatmap.add_to(m)

    areas, area_for_zip = zip_areas(schools, victims)
    schools = schools.assign(zip_area=schools["zip"].astype(int).map(area_for_zip).fillna(schools["zip"].astype(str)))
    app = {
        "schools": [school_record(s) for _, s in schools.iterrows()],
        "zipAreas": areas,
        "trend": trend,
        "config": {
            "map": m.get_name(), "heat": heatmap.get_name(), "stops": SCORE_COLORS, "topN": TOP_N,
            "bounds": [[schools["lat"].min(), schools["lon"].min()], [schools["lat"].max(), schools["lon"].max()]],
            "radius": sd.RADIUS_MILES, "nearN": NEAR_N, "nearMiles": NEAR_MILES, "compareMax": COMPARE_MAX,
            "consentDays": CONSENT_DAYS, "foodPeriod": stats["food_period"].replace(" - ", " to "),
        },
    }
    data = json.dumps(app, separators=(",", ":")).replace("</", "<\\/")  # safe inside <script>
    root = m.get_root()
    root.header.add_child(folium.Element(head_html()))
    root.html.add_child(folium.Element(page_html(schools, stats, trend)))
    root.html.add_child(folium.Element(f"<script>window.APP = {data};</script>\n"
                                       f"<script>{(WEB_DIR / 'map.js').read_text()}</script>"))
    m.save(MAP_OUT)
    print(f"saved {MAP_OUT} ({MAP_OUT.stat().st_size / 1e6:.1f} MB)")


def main():
    schools, victims, stats, trend = sd.build_dataset()
    out = schools.drop(columns=["next_hs", "street_311"]).assign(
        next_hs=schools["next_hs"].map(lambda x: "; ".join(n for n, _ in x)))
    sd.OUTPUT_DIR.mkdir(exist_ok=True)
    out.to_csv(sd.OUTPUT_DIR / "school_safety_rank.csv", index=False)
    print(f"saved {sd.OUTPUT_DIR / 'school_safety_rank.csv'}")
    build_page(schools, victims, stats, trend)

    cols = ["safety_rank", "name", "borough", "near_involved", "near_commute", "safety_score"]
    print("\nlowest traffic risk:\n", schools[cols].head().to_string(index=False))


if __name__ == "__main__":
    main()
