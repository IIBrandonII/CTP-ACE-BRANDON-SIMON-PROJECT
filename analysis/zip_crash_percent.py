"""Crashes involving people under 18, per NYC ZIP code, as a percent of the citywide total.

For each ZIP code this works out:
  crashes              crashes involving at least one person under 18
  pct_of_city_crashes  that ZIP's share of all those crashes (every ZIP together adds up to 100%)
  young_people         people under 18 involved in those crashes
  injured, killed      how many of them were hurt or killed
  pct_injured          percent of those young people who were injured or killed

If filtered_data/zip_under18_population.csv exists (US Census, made by download_extra_data.py), it also adds:
  children             people under 18 living in the ZIP
  pct_of_children      young people in crashes as a percent of the children living there; fairer than raw
                       counts when comparing big and small ZIPs

Usage:
  python analysis/zip_crash_percent.py                        # top 15 ZIPs by share of city crashes
  python analysis/zip_crash_percent.py --top 30
  python analysis/zip_crash_percent.py --sort pct_of_children
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent  # the project folder (this file is one level down)
FILTERED_DIR = ROOT / "filtered_data"
OUT = ROOT / "output" / "zip_crash_percent.csv"
POPULATION = FILTERED_DIR / "zip_under18_population.csv"
MIN_CHILDREN = 1000  # below this (mostly office districts and parks), a per-child percent is meaningless


def clean_zip(s):
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.strip(), errors="coerce").astype("Int64")


def fill_missing_zips(crashes):
    """About a third of crashes have map coordinates but no ZIP; give them the ZIP of the nearest crash that has one."""
    known = crashes.dropna(subset=["zip", "lat"])
    missing = crashes["zip"].isna() & crashes["lat"].notna()
    k_lat, k_lon, k_zip = np.radians(known["lat"].to_numpy()), np.radians(known["lon"].to_numpy()), known["zip"].to_numpy()
    idx = np.flatnonzero(missing.to_numpy())
    filled = []
    for start in range(0, len(idx), 500):
        rows = crashes.iloc[idx[start:start + 500]]
        lat, lon = np.radians(rows["lat"].to_numpy())[:, None], np.radians(rows["lon"].to_numpy())[:, None]
        # nearest by haversine distance (the constant Earth radius doesn't change which one is nearest)
        a = np.sin((k_lat - lat) / 2) ** 2 + np.cos(lat) * np.cos(k_lat) * np.sin((k_lon - lon) / 2) ** 2
        filled.append(k_zip[a.argmin(axis=1)])
    if filled:
        crashes.loc[missing, "zip"] = np.concatenate(filled)
    return crashes, int(missing.sum())


def load_young_people():
    """One row per person under 18 in a crash, with that crash's ZIP code and borough."""
    people = pd.read_csv(FILTERED_DIR / "collisions_person_under18.csv", low_memory=False,
                         usecols=["COLLISION_ID", "PERSON_INJURY", "CRASH_DATE"])
    crashes = pd.read_csv(FILTERED_DIR / "collisions_crashes_under18.csv", low_memory=False,
                          usecols=["COLLISION_ID", "ZIP CODE", "BOROUGH", "LATITUDE", "LONGITUDE"])
    crashes["zip"] = clean_zip(crashes["ZIP CODE"])
    crashes["lat"] = crashes["LATITUDE"].where(crashes["LATITUDE"] != 0)  # 0,0 means "no location"
    crashes["lon"] = crashes["LONGITUDE"].where(crashes["LONGITUDE"] != 0)
    crashes, filled = fill_missing_zips(crashes)
    # borough of each ZIP as police reported it most often (filled-in crashes have no borough of their own)
    zip_borough = crashes.dropna(subset=["zip", "BOROUGH"]).groupby("zip")["BOROUGH"].agg(lambda b: b.mode()[0])
    crashes["BOROUGH"] = crashes["zip"].map(zip_borough)
    young = people.merge(crashes[["COLLISION_ID", "zip", "BOROUGH"]], on="COLLISION_ID")
    young["date"] = pd.to_datetime(young["CRASH_DATE"], format="mixed")
    return young, filled


def zip_crash_percent(young, children=None):
    """The per-ZIP table, sorted by share of city crashes. `children` is under-18 population by ZIP."""
    z = young.dropna(subset=["zip"]).groupby("zip").agg(
        borough=("BOROUGH", lambda b: b.mode()[0].title() if b.notna().any() else ""),
        crashes=("COLLISION_ID", "nunique"),
        young_people=("COLLISION_ID", "size"),
        injured=("PERSON_INJURY", lambda x: (x == "Injured").sum()),
        killed=("PERSON_INJURY", lambda x: (x == "Killed").sum()),
    )
    z["pct_of_city_crashes"] = (100 * z["crashes"] / z["crashes"].sum()).round(2)
    z["pct_injured"] = (100 * (z["injured"] + z["killed"]) / z["young_people"]).round(1)
    if children is not None:
        z["children"] = children.reindex(z.index)
        z["pct_of_children"] = (100 * z["young_people"] / z["children"]).where(z["children"] >= MIN_CHILDREN).round(2)
    z.index = z.index.astype(int)
    return z.sort_values("pct_of_city_crashes", ascending=False)


def main():
    parser = argparse.ArgumentParser(description="Crashes involving people under 18, per NYC ZIP code.")
    parser.add_argument("--top", type=int, default=15, help="how many ZIP codes to print (default 15)")
    parser.add_argument("--sort", default="pct_of_city_crashes",
                        help="column to sort by, e.g. pct_of_city_crashes, pct_of_children, crashes, killed")
    args = parser.parse_args()

    young, filled = load_young_people()
    children = pd.read_csv(POPULATION).set_index("zip")["under18"] if POPULATION.exists() else None
    table = zip_crash_percent(young, children)
    if args.sort not in table.columns:
        parser.error(f"can't sort by {args.sort!r}; choose from: {', '.join(table.columns)}")
    table = table.sort_values(args.sort, ascending=False)
    table.to_csv(OUT, index_label="zip")

    no_zip = young.loc[young["zip"].isna(), "COLLISION_ID"].nunique()
    print(f"Crashes involving people under 18, {young['date'].min():%b %Y} to {young['date'].max():%b %Y}: "
          f"{table['crashes'].sum():,} with a ZIP code in {len(table)} ZIPs "
          f"({filled:,} had no ZIP and were given the nearest crash's ZIP; {no_zip:,} with no location at all "
          "aren't counted)")
    if children is None:
        print("(Census file not found, so pct_of_children is skipped. Run download_extra_data.py to add it.)")
    print(f"\nTop {args.top} ZIP codes by {args.sort}:\n")
    print(table.head(args.top).to_string())
    print(f"\nSaved all {len(table)} ZIP codes to {OUT}")


if __name__ == "__main__":
    main()
