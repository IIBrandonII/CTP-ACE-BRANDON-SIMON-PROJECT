"""Load the school, crash, cafeteria and 311 data and compute each school's scores.

school_safety_map.py turns the result into the web page; tests/test_safety_data.py covers the scoring.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent  # the project folder (this file is one level down)
RAW_DIR = ROOT / "kraggle_data"
FILTERED_DIR = ROOT / "filtered_data"
OUTPUT_DIR = ROOT / "output"
EARTH_RADIUS_MILES = 3958.8

# ---- traffic safety ----
# A school's traffic score uses young crash victims within RADIUS_MILES of the school (the same-sized
# area for every school, unlike ZIP codes). Each victim counts 1, injuries and deaths count extra,
# and crashes on the way to or from school count double.
RADIUS_MILES = 0.25
W_INVOLVED, W_INJURED, W_KILLED = 1, 3, 20
W_COMMUTE = 2
COMMUTE_WINDOWS = [("06:30", "09:00"), ("14:00", "17:30")]  # weekdays, September to June
SUMMER_MONTHS = {7, 8}
MIN_ZIP_CHILDREN = 1000  # below this, a per-child ZIP rate is too noisy to show

# ---- cafeteria food safety (DOHMH inspections), scored separately ----
CRITICAL_LEVELS = {"C", "CH"}  # critical / critical-hazard violations
W_CRITICAL, W_GENERAL = 3, 1  # food severity per inspection = 3 x critical + 1 x other violations
CAFETERIA_MATCH_MILES = 0.025  # ~40 m: a school with no building-ID match uses a cafeteria this close
PEST_PATTERN = r"\bmice\b|\brats?\b|roach"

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


# ---------------------------------------------------------------- helpers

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


def percentile_score(values, lower_is_better=True):
    """0-100 percentile score where the best value gets exactly 100; NaN stays NaN."""
    has = values.notna()
    ranked = values[has].rank(pct=True, method="max")
    score = 100 * (1 - ranked) if lower_is_better else 100 * ranked
    out = pd.Series(np.nan, index=values.index)
    out[has] = (score + 100 - score.max()).round(1)
    return out


def severity(involved, injured, killed):
    return involved * W_INVOLVED + injured * W_INJURED + killed * W_KILLED


def is_commute(dates, times):
    """True for crashes on school-day mornings and afternoons (weekdays, September to June)."""
    hhmm = times.astype(str).str.zfill(5)
    in_window = pd.Series(False, index=dates.index)
    for start, end in COMMUTE_WINDOWS:
        in_window |= (hhmm >= start) & (hhmm < end)
    return in_window & (dates.dt.day_of_week < 5) & ~dates.dt.month.isin(SUMMER_MONTHS)


def count_within(schools, lat, lon, radius, weights=None, chunk=50):
    """For each school, the (weighted) number of points within `radius` miles."""
    w = np.ones(len(lat)) if weights is None else np.asarray(weights, dtype=float)
    out = []
    for start in range(0, len(schools), chunk):
        s = schools.iloc[start:start + chunk]
        near = haversine(s["lat"].to_numpy()[:, None], s["lon"].to_numpy()[:, None], lat, lon) <= radius
        out.append(near @ w)
    return np.concatenate(out)


# ---------------------------------------------------------------- schools

def load_class_sizes():
    """Average size of regular classes (Gen Ed and ICT; small special classes would skew it)."""
    c = pd.read_csv(RAW_DIR / "2021_-_2022_Average_Class_Size_by_School_20261104.csv")
    c = c[c["Program Type"].isin(["Gen Ed", "ICT"])]
    g = c.groupby("DBN")[["Number of Students", "Number of Classes"]].sum()
    return (g["Number of Students"] / g["Number of Classes"]).round(0).rename("class_size")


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
    text_cols = ["grades", "hours", "ap_courses", "languages", "website"]
    for col in text_cols:
        schools[col] = schools[col].replace("", np.nan)
    schools = schools.groupby("dbn", sort=False).first()
    schools["level"] = levels
    schools = schools.reset_index()
    for col in text_cols:
        schools[col] = schools[col].fillna("")
    schools["next_hs"] = schools["next_hs"].map(lambda x: x if isinstance(x, list) else [])

    # link each middle school's "where students go next" to that high school on the map
    hs_by_name = {name_key(n): d for n, d, lvl in zip(schools["name"], schools["dbn"], schools["level"]) if "High" in lvl}
    schools["next_hs"] = schools["next_hs"].map(lambda names: [(n, hs_by_name.get(name_key(n), "")) for n in names])

    # newer high school outcomes (2021 directory) and class sizes, both by DBN
    outcomes = pd.read_csv(FILTERED_DIR / "hs_2021_outcomes.csv").set_index("dbn")
    schools = schools.join(outcomes, on="dbn").join(load_class_sizes(), on="dbn")
    print(f"schools: {len(schools):,} ({schools['level'].value_counts().to_dict()}); "
          f"{schools['graduation_rate'].notna().sum()} with graduation rates, "
          f"{schools['class_size'].notna().sum()} with class sizes")
    return schools


# ---------------------------------------------------------------- crashes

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
    raw = pd.read_csv(FILTERED_DIR / "collisions_crashes_under18.csv", low_memory=False)
    crashes = pd.DataFrame({
        "COLLISION_ID": raw["COLLISION_ID"],
        "zip": clean_zip(raw["ZIP CODE"]),
        "lat": raw["LATITUDE"],
        "lon": raw["LONGITUDE"],
    })
    bad = (crashes["lat"] == 0) | (crashes["lon"] == 0)
    crashes.loc[bad, ["lat", "lon"]] = np.nan
    crashes = fill_missing_zips(crashes)
    # borough of each ZIP (most common one the police reported), for the trend chart
    reported = pd.DataFrame({"zip": crashes["zip"], "borough": raw["BOROUGH"]}).dropna()
    zip_borough = reported.groupby("zip")["borough"].agg(lambda x: x.mode()[0].title())

    victims = people[["COLLISION_ID", "PERSON_INJURY", "PERSON_TYPE", "CRASH_DATE", "CRASH_TIME"]] \
        .merge(crashes, on="COLLISION_ID")
    before = len(victims)
    victims = victims.dropna(subset=["zip"]).copy()
    victims["date"] = pd.to_datetime(victims["CRASH_DATE"], format="mixed")
    victims["borough"] = victims["zip"].map(zip_borough)
    victims["injured"] = (victims["PERSON_INJURY"] == "Injured").astype(int)
    victims["killed"] = (victims["PERSON_INJURY"] == "Killed").astype(int)
    victims["ped_or_bike"] = victims["PERSON_TYPE"].isin(["Pedestrian", "Bicyclist"]).astype(int)
    victims["commute"] = is_commute(victims["date"], victims["CRASH_TIME"]).astype(int)
    victims["weight"] = severity(1, victims["injured"], victims["killed"]) * np.where(victims["commute"], W_COMMUTE, 1)
    print(f"under-18 people in crashes: kept {len(victims):,}, dropped {before - len(victims):,} with no location; "
          f"{victims['commute'].mean():.0%} on school commutes")
    return victims


def zip_stats(victims):
    """Per-ZIP context: young crash victims and the rate per 1,000 children who live there."""
    z = victims.groupby("zip").agg(
        zip_involved=("COLLISION_ID", "size"),
        zip_injured=("injured", "sum"),
        zip_killed=("killed", "sum"),
        zip_ped_or_bike=("ped_or_bike", "sum"),
    )
    pop = pd.read_csv(FILTERED_DIR / "zip_under18_population.csv").set_index("zip")["under18"]
    z = z.reindex(z.index.union(pop.index), fill_value=0)  # ZIPs with children but no young crash victims
    z["zip_children"] = pop.reindex(z.index)
    z["zip_rate"] = (1000 * z["zip_involved"] / z["zip_children"]).where(z["zip_children"] >= MIN_ZIP_CHILDREN).round(0)
    return z


def nearby_stats(schools, victims):
    v = victims.dropna(subset=["lat"])
    lat, lon = v["lat"].to_numpy(), v["lon"].to_numpy()
    stats = pd.DataFrame({
        "near_involved": count_within(schools, lat, lon, RADIUS_MILES),
        "near_injured": count_within(schools, lat, lon, RADIUS_MILES, v["injured"]),
        "near_killed": count_within(schools, lat, lon, RADIUS_MILES, v["killed"]),
        "near_commute": count_within(schools, lat, lon, RADIUS_MILES, v["commute"]),
        "near_weighted": count_within(schools, lat, lon, RADIUS_MILES, v["weight"]),
    }, index=schools.index)
    return schools.join(stats)


def rank(schools, zips):
    """Traffic score from crashes near the school; ties broken by the ZIP's per-child rate."""
    schools = schools.join(zips, on="zip")
    for c in ["zip_involved", "zip_injured", "zip_killed", "zip_ped_or_bike"]:
        schools[c] = schools[c].fillna(0)  # ZIP with no under-18 crashes at all
    schools = schools.sort_values(["near_weighted", "zip_rate"], na_position="last").reset_index(drop=True)
    schools["safety_rank"] = np.arange(1, len(schools) + 1)  # 1 = fewest young crash victims nearby
    schools["safety_score"] = percentile_score(schools["near_weighted"])
    return schools


def monthly_trend(victims):
    """Young crash victims per full calendar month and borough, for the trend chart."""
    v = victims.dropna(subset=["borough"])
    first, last = v["date"].min(), v["date"].max()
    start = first.to_period("M") + (0 if first.day == 1 else 1)
    end = last.to_period("M") - (0 if last.is_month_end else 1)
    t = v.groupby([v["date"].dt.to_period("M"), "borough"]).size().unstack(fill_value=0).loc[start:end]
    return {"months": [str(m) for m in t.index], "series": {b: t[b].astype(int).tolist() for b in t.columns}}


# ---------------------------------------------------------------- cafeterias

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
    sites = sites.join(c.groupby("site")[["LATITUDE", "LONGITUDE", "BIN"]].first())
    sites["food_severity"] = (W_CRITICAL * sites["food_critical"] + W_GENERAL * sites["food_general"]) \
        / sites["food_inspections"]
    sites["food_period"] = f"{visits['date'].min():%b %Y} - {visits['date'].max():%b %Y}"
    print(f"cafeterias: {len(sites):,} public school buildings, {len(visits):,} inspections")
    return sites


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
    schools["food_score"] = percentile_score(schools["food_severity"])
    return schools


# ---------------------------------------------------------------- 311

def street_safety_311(schools):
    """311 street-safety complaints within RADIUS_MILES of each school (last 12 months), by group."""
    c = pd.read_csv(FILTERED_DIR / "street_safety_311.csv")
    counts = {}
    for group, g in c.groupby("group"):
        counts[group] = count_within(schools, g["latitude"].to_numpy(), g["longitude"].to_numpy(), RADIUS_MILES)
    out = pd.DataFrame(counts, index=schools.index).astype(int)
    schools = schools.copy()
    schools["street_311"] = out.to_dict("records")
    schools["street_311_total"] = out.sum(axis=1)
    print(f"311 street-safety complaints: median {int(schools['street_311_total'].median())} near a school")
    return schools


def build_dataset():
    """Everything the page needs: one scored row per school, plus summary numbers and the trend."""
    schools = load_schools()
    victims = load_victims()
    schools = nearby_stats(schools, victims)
    sites = load_cafeterias()
    schools = match_cafeterias(schools, sites)
    schools = street_safety_311(schools)
    schools = rank(schools, zip_stats(victims))
    stats = {
        "victims": len(victims),
        "crash_period": f"{victims['date'].min():%b %Y} - {victims['date'].max():%b %Y}",
        "inspections": int(sites["food_inspections"].sum()),
        "food_period": sites["food_period"].iloc[0],
    }
    return schools, victims, stats, monthly_trend(victims)
