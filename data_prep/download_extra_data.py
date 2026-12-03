"""Download extra public datasets (no API keys needed) and save small filtered copies.

Raw downloads go to kraggle_data/ (git-ignored); the filtered files in filtered_data/ are what the other
scripts read, so teammates only need to run this when refreshing the data.
"""
import io
import json
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent  # the project folder (this file is one level down)
RAW_DIR = ROOT / "kraggle_data"
FILTERED_DIR = ROOT / "filtered_data"
SOCRATA = "https://data.cityofnewyork.us/resource"

# US Census ACS 5-year table B09001 (population under 18), all geographies; we keep NYC ZIP codes
ACS_URL = ("https://www2.census.gov/programs-surveys/acs/summary_file/2022/table-based-SF/data/"
           "5YRData/acsdt5y2022-b09001.dat")
ZIP_AREAS_ID = "pri4-ifjk"  # Modified Zip Code Tabulation Areas (MODZCTA): ZIP code boundaries
ZIP_AREA_TOLERANCE = 0.0002  # simplify outlines to about 20 m so the page stays small
HS_2021_ID = "8b6c-7uty"  # 2021 DOE High School Directory: graduation, college and attendance rates
SERVICE_311_ID = "erm2-nwe9"  # 311 Service Requests from 2020 to Present
SERVICE_311_SINCE = "2025-11-01"  # last 12 months

# 311 complaints about the street environment on the way to school, grouped for the popup
STREET_SAFETY_311 = {
    "Broken signals & signs": "complaint_type = 'Traffic Signal Condition' OR (complaint_type like 'Street Sign%' "
                              "AND descriptor in ('Stop', 'Speed Limit', 'One Way', 'Yield'))",
    "Street lights out": "complaint_type = 'Street Light Condition'",
    "Blocked crosswalks & sidewalks": "complaint_type = 'Illegal Parking' AND descriptor in ('Blocked Crosswalk', "
                                      "'Blocked Sidewalk', 'Blocked Bike Lane', 'Double Parked Blocking Traffic')",
    "Speeding & reckless driving": "complaint_type = 'Traffic' AND descriptor in ('Chronic Speeding', 'Drag Racing', "
                                   "'Chronic Stoplight Violation')",
    "Damaged sidewalks": "complaint_type = 'Sidewalk Condition'",
}


def is_nyc_zip(z):
    return 10001 <= z <= 10499 or 11001 <= z <= 11697


def download_under18_population():
    raw = RAW_DIR / "acsdt5y2022-b09001.dat"
    if not raw.exists():
        print("downloading Census ACS table B09001 (~26 MB)...")
        raw.write_bytes(requests.get(ACS_URL, timeout=300).content)
    acs = pd.read_csv(raw, sep="|", dtype=str)
    zcta = acs[acs["GEO_ID"].str.startswith("860Z200US")].copy()
    zcta["zip"] = zcta["GEO_ID"].str[-5:].astype(int)
    zcta["under18"] = pd.to_numeric(zcta["B09001_E001"], errors="coerce")
    out = zcta.loc[zcta["zip"].map(is_nyc_zip), ["zip", "under18"]].dropna()
    out.to_csv(FILTERED_DIR / "zip_under18_population.csv", index=False)
    print(f"under-18 population: {len(out)} NYC ZIP codes -> filtered_data/zip_under18_population.csv")


def download_hs_outcomes():
    csv = requests.get(f"{SOCRATA}/{HS_2021_ID}.csv", params={"$limit": 5000}, timeout=120).text
    (RAW_DIR / "2021_DOE_High_School_Directory.csv").write_text(csv)
    hs = pd.read_csv(io.StringIO(csv))
    cols = ["dbn", "graduation_rate", "college_career_rate", "attendance_rate", "pct_stu_safe"]
    out = hs[cols].copy()
    for c in cols[1:]:
        out[c] = (pd.to_numeric(out[c], errors="coerce") * 100).round(0)  # stored as fractions
    out.to_csv(FILTERED_DIR / "hs_2021_outcomes.csv", index=False)
    print(f"high school outcomes: {out['graduation_rate'].notna().sum()} schools with a graduation rate "
          "-> filtered_data/hs_2021_outcomes.csv")


def download_street_safety_311():
    frames = []
    for group, where in STREET_SAFETY_311.items():
        offset = 0
        while True:
            params = {"$select": "latitude, longitude",
                      "$where": f"({where}) AND created_date >= '{SERVICE_311_SINCE}' AND latitude IS NOT NULL",
                      "$order": "unique_key", "$limit": 50000, "$offset": offset}
            page = pd.read_csv(io.StringIO(requests.get(f"{SOCRATA}/{SERVICE_311_ID}.csv", params=params,
                                                        timeout=300).text))
            frames.append(page.assign(group=group))
            print(f"  311 {group}: {offset + len(page):,}")
            if len(page) < 50000:
                break
            offset += 50000
    out = pd.concat(frames, ignore_index=True)
    out["latitude"], out["longitude"] = out["latitude"].round(5), out["longitude"].round(5)
    out.to_csv(FILTERED_DIR / "street_safety_311.csv", index=False)
    print(f"311 street safety complaints: {len(out):,} -> filtered_data/street_safety_311.csv")


def simplify(points, tolerance):
    """Douglas-Peucker: drop points that sit within `tolerance` of the line between their neighbors."""
    if len(points) < 3:
        return points
    (x1, y1), (x2, y2) = points[0], points[-1]
    dx, dy = x2 - x1, y2 - y1
    length = (dx * dx + dy * dy) ** 0.5 or 1e-12
    far, far_i = 0.0, 0
    for i in range(1, len(points) - 1):
        d = abs(dy * points[i][0] - dx * points[i][1] + x2 * y1 - y2 * x1) / length
        if d > far:
            far, far_i = d, i
    if far <= tolerance:
        return [points[0], points[-1]]
    return simplify(points[:far_i + 1], tolerance)[:-1] + simplify(points[far_i:], tolerance)


def simplify_ring(ring):
    """A ring starts and ends on the same point, so simplify its two halves separately."""
    mid = len(ring) // 2
    return simplify(ring[:mid + 1], ZIP_AREA_TOLERANCE)[:-1] + simplify(ring[mid:], ZIP_AREA_TOLERANCE)


def download_zip_areas():
    """ZIP code boundary shapes, simplified to keep the file small."""
    raw = requests.get(f"{SOCRATA}/{ZIP_AREAS_ID}.geojson", params={"$limit": 500}, timeout=120).json()
    features = []
    for f in raw["features"]:
        polygons = []
        for polygon in f["geometry"]["coordinates"]:
            rings = [[[round(x, 5), round(y, 5)] for x, y in simplify_ring(ring)] for ring in polygon]
            rings = [r for r in rings if len(r) >= 4]  # a ring needs at least 3 corners plus the closing point
            if rings:
                polygons.append(rings)
        props = f["properties"]
        features.append({"type": "Feature",
                         "properties": {"modzcta": props["modzcta"],
                                        "zips": [z.strip() for z in props["zcta"].split(",")]},
                         "geometry": {"type": "MultiPolygon", "coordinates": polygons}})
    out = FILTERED_DIR / "nyc_zip_areas.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
    print(f"ZIP code areas: {len(features)} -> {out} ({out.stat().st_size / 1e3:.0f} KB)")


def main():
    RAW_DIR.mkdir(exist_ok=True)
    FILTERED_DIR.mkdir(exist_ok=True)
    download_under18_population()
    download_hs_outcomes()
    download_street_safety_311()
    download_zip_areas()


if __name__ == "__main__":
    main()
