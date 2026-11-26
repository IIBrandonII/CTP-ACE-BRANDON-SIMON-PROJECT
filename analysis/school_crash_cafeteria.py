"""Crash and cafeteria numbers for every middle school, as one table. Calculation only (no map).

Combines the two calculations:
  zip_crash_percent.py  crashes involving people under 18 in the school's ZIP code
  cafeteria_check.py    the school's cafeteria inspections in the past year, and its cafeteria points

Columns in the output (output/school_crash_cafeteria.csv):
  schooldbn, name, borough, zip
  zip_crashes              crashes involving someone under 18 in the school's ZIP code (last 5 years)
  zip_pct_of_city_crashes  the ZIP's share of all those crashes in NYC
  zip_pct_injured          percent of the young people in those crashes who were injured or killed
  zip_pct_of_children      young people in crashes as a percent of children living there (needs the Census file)
  cafeteria_*              the results from cafeteria_check.checkCafeteria (past year, points out of 10)

Usage:
  python analysis/school_crash_cafeteria.py                              # every middle school -> CSV
  python analysis/school_crash_cafeteria.py --school "P.S. 034 Franklin D. Roosevelt"   # print one school
"""
import argparse
from pathlib import Path

import pandas as pd

import cafeteria_check
import zip_crash_percent

SCHOOL_DIRECTORY_FILE = cafeteria_check.SCHOOL_DIRECTORY_FILE
OUT = cafeteria_check.PROJECT_FOLDER / "output" / "school_crash_cafeteria.csv"


def zip_table():
    """The per-ZIP crash table from zip_crash_percent.py (with per-child percents if the Census file exists)."""
    young, _ = zip_crash_percent.load_young_people()
    population = zip_crash_percent.POPULATION
    children = pd.read_csv(population).set_index("zip")["under18"] if population.exists() else None
    return zip_crash_percent.zip_crash_percent(young, children)


def school_table(schoolDirectory, zips):
    """One row per school: its ZIP's crash numbers plus its cafeteria results."""
    schools = pd.DataFrame({
        "schooldbn": schoolDirectory["schooldbn"],
        "name": schoolDirectory["name"],
        "borough": schoolDirectory["Borough"].str.title().replace("Staten Is", "Staten Island"),
        "zip": zip_crash_percent.clean_zip(schoolDirectory["Postcode"]),
    })

    # crash numbers for the school's ZIP code (a ZIP with no crashes involving under-18s gets 0)
    zipColumns = {"crashes": "zip_crashes", "pct_of_city_crashes": "zip_pct_of_city_crashes",
                  "pct_injured": "zip_pct_injured", "pct_of_children": "zip_pct_of_children"}
    zipNumbers = zips[[c for c in zipColumns if c in zips]].rename(columns=zipColumns)
    schools = schools.join(zipNumbers, on="zip")
    schools[["zip_crashes", "zip_pct_of_city_crashes"]] = schools[["zip_crashes", "zip_pct_of_city_crashes"]].fillna(0)

    # cafeteria results, read the inspection file once for all schools
    inspections = cafeteria_check.loadCafeteriaInspections()
    cafeteria = [cafeteria_check.checkCafeteria(row, inspections) for _, row in schoolDirectory.iterrows()]
    cafeteria = pd.DataFrame(cafeteria, index=schools.index).add_prefix("cafeteria_")
    return pd.concat([schools, cafeteria], axis=1)


def main():
    parser = argparse.ArgumentParser(description="Crash and cafeteria numbers for every middle school (no map).")
    parser.add_argument("--school", help="print the numbers for one school (exact name from the directory)")
    args = parser.parse_args()

    schoolDirectory = pd.read_csv(SCHOOL_DIRECTORY_FILE, low_memory=False)
    if args.school:
        schoolDirectory = schoolDirectory[schoolDirectory["name"] == args.school]
        if schoolDirectory.empty:
            parser.error(f"no school named {args.school!r} in {SCHOOL_DIRECTORY_FILE.name}")

    table = school_table(schoolDirectory, zip_table())

    if args.school:
        print(table.iloc[0].to_string())
        return

    table.to_csv(OUT, index=False)
    onRecord = table[table["cafeteria_hasInspectionOnRecord"]]
    print(f"Middle schools: {len(table)}")
    print(f"  median share of city crashes in their ZIP: {table['zip_pct_of_city_crashes'].median():.2f}%")
    print(f"  with a cafeteria violation in the past year: {onRecord['cafeteria_hadViolationPastYear'].sum()}"
          f" of {len(onRecord)} with inspections")
    print(f"  average cafeteria points: {onRecord['cafeteria_cafeteriaPoints'].mean():.1f}"
          f" / {cafeteria_check.CAFETERIA_MAX_POINTS}")
    print(f"\nSaved every school to {OUT}")


if __name__ == "__main__":
    main()
