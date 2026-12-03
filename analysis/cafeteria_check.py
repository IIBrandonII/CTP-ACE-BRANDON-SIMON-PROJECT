# CAFETERIA CHECK
# Uses the DOHMH School Cafeteria Inspections to answer, for each school:
#   1. Was there any inspection of the cafeteria on record?
#   2. Were there any violations in the past year? How many were critical (the serious kind)?
#   3. How many cafeteria points does the school keep? (part of the 25-point Health and Safety Score)
#
# Use it from scoring_system.py:
#     from cafeteria_check import checkCafeteria
#     cafeteriaReport = checkCafeteria(selectedSchoolRow)
#
# Or run this file by itself to check every middle school and save the results:
#     python analysis/cafeteria_check.py

from pathlib import Path

import numpy as np
import pandas as pd

# the project folder (this file is in analysis/, one level down)
PROJECT_FOLDER = Path(__file__).resolve().parent.parent
INSPECTIONS_FILE = PROJECT_FOLDER / "filtered_data" / "cafeteria_inspections.csv"
SCHOOL_DIRECTORY_FILE = PROJECT_FOLDER / "data" / "2021_DOE_Middle_School_Directory_20261107.csv"
RESULTS_FILE = PROJECT_FOLDER / "output" / "cafeteria_past_year.csv"

# ---------------------------------------------------------------------------
# SCORING RULES (change these numbers to change how much the cafeteria matters)
# ---------------------------------------------------------------------------
CAFETERIA_MAX_POINTS = 10       # out of the 25-point Health and Safety Score
CRITICAL_PENALTY = 3            # points lost for each critical violation in the past year
OTHER_PENALTY = 1               # points lost for each other violation in the past year
PEST_PENALTY = 2                # extra points lost for each inspection that found mice, rats or roaches
PAST_YEAR_DAYS = 365

# "C" = critical and "CH" = critical hazard (things that can make kids sick, like food kept at
# unsafe temperatures). Every other code is a less serious violation. A row with no code at all
# is an inspection where nothing was wrong.
CRITICAL_CODES = ["C", "CH"]
PEST_WORDS = r"\bmice\b|\brats?\b|roach"

# A school whose building ID doesn't match any cafeteria uses one within this many miles (~40 meters,
# about the same building).
SAME_BUILDING_MILES = 0.025


def loadCafeteriaInspections():
    """Read the inspection file once. Each row is one violation (or one clean inspection)."""
    inspections = pd.read_csv(INSPECTIONS_FILE, low_memory=False)

    # Only public school cafeterias (the file also has private schools).
    inspections = inspections[inspections["Site Type"].str.contains("Public", na=False)].copy()

    inspections["date"] = pd.to_datetime(inspections["InspectionDate"], format="%m/%d/%Y")
    inspections["isCritical"] = inspections["Level"].isin(CRITICAL_CODES)
    inspections["isOtherViolation"] = inspections["Level"].notna() & ~inspections["isCritical"]
    inspections["foundPests"] = inspections["ViolationDescription"].str.contains(PEST_WORDS, case=False, na=False)
    return inspections


def distanceInMiles(lat1, lon1, lat2, lon2):
    """Straight-line distance between points on the Earth (the haversine formula)."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 3958.8 * np.arcsin(np.sqrt(a))


def findSchoolCafeteria(selectedSchoolRow, inspections):
    """All inspection rows for this school's cafeteria.

    First try the building ID (BIN). If that finds nothing, use the cafeteria at the same spot.
    Schools that share a building share a cafeteria, so they get the same rows."""
    buildingId = selectedSchoolRow.get("BIN")
    if pd.notna(buildingId):
        sameBuilding = inspections[inspections["BIN"] == buildingId]
        if not sameBuilding.empty:
            return sameBuilding

    lat, lon = selectedSchoolRow.get("Latitude"), selectedSchoolRow.get("Longitude")
    if pd.isna(lat) or pd.isna(lon):
        return inspections.iloc[0:0]  # no location, so no match
    distances = distanceInMiles(lat, lon, inspections["LATITUDE"], inspections["LONGITUDE"])
    return inspections[distances <= SAME_BUILDING_MILES]


def checkCafeteria(selectedSchoolRow, inspections=None, today=None):
    """Takes ONE school's row from the school directory and returns its cafeteria results.

    cafeteriaPoints is None when there is no inspection on record, so the school isn't
    punished (or rewarded) for missing data."""
    if inspections is None:
        inspections = loadCafeteriaInspections()
    today = pd.Timestamp.today().normalize() if today is None else pd.Timestamp(today)
    oneYearAgo = today - pd.Timedelta(days=PAST_YEAR_DAYS)

    cafeteriaRows = findSchoolCafeteria(selectedSchoolRow, inspections)
    if cafeteriaRows.empty:
        return {"hasInspectionOnRecord": False, "inspectionsPastYear": 0, "criticalPastYear": 0,
                "otherViolationsPastYear": 0, "pestInspectionsPastYear": 0, "hadViolationPastYear": False,
                "lastInspectionDate": None, "latestCriticalIssue": None, "cafeteriaPoints": None}

    pastYear = cafeteriaRows[cafeteriaRows["date"] >= oneYearAgo]
    # One inspection can have several violation rows, so count inspections by their date.
    inspectionsPastYear = pastYear["date"].nunique()
    criticalPastYear = int(pastYear["isCritical"].sum())
    otherViolationsPastYear = int(pastYear["isOtherViolation"].sum())
    pestInspectionsPastYear = pastYear.loc[pastYear["foundPests"], "date"].nunique()

    # Start with full points and take some away for each problem found in the past year.
    pointsLost = (criticalPastYear * CRITICAL_PENALTY
                  + otherViolationsPastYear * OTHER_PENALTY
                  + pestInspectionsPastYear * PEST_PENALTY)
    cafeteriaPoints = max(0, CAFETERIA_MAX_POINTS - pointsLost)

    criticalRows = pastYear[pastYear["isCritical"]].sort_values("date")
    latestCriticalIssue = None
    if not criticalRows.empty:
        latest = criticalRows.iloc[-1]
        latestCriticalIssue = f"{latest['date']:%b %d, %Y}: {str(latest['ViolationDescription']).strip()}"

    return {
        "hasInspectionOnRecord": True,
        "inspectionsPastYear": int(inspectionsPastYear),
        "criticalPastYear": criticalPastYear,
        "otherViolationsPastYear": otherViolationsPastYear,
        "pestInspectionsPastYear": int(pestInspectionsPastYear),
        "hadViolationPastYear": criticalPastYear + otherViolationsPastYear > 0,
        "lastInspectionDate": f"{cafeteriaRows['date'].max():%b %d, %Y}",
        "latestCriticalIssue": latestCriticalIssue,
        "cafeteriaPoints": cafeteriaPoints,
    }


def checkAllSchools(schoolDirectory, today=None):
    """Run checkCafeteria for every school in the directory and return one table."""
    inspections = loadCafeteriaInspections()  # read the file once, not once per school
    results = []
    for _, schoolRow in schoolDirectory.iterrows():
        report = checkCafeteria(schoolRow, inspections, today)
        results.append({"schooldbn": schoolRow["schooldbn"], "name": schoolRow["name"], **report})
    return pd.DataFrame(results)


if __name__ == "__main__":
    schoolDirectory = pd.read_csv(SCHOOL_DIRECTORY_FILE, low_memory=False)
    results = checkAllSchools(schoolDirectory)
    results.to_csv(RESULTS_FILE, index=False)

    onRecord = results[results["hasInspectionOnRecord"]]
    print(f"Middle schools: {len(results)}")
    print(f"  with a cafeteria inspection on record: {len(onRecord)}")
    print(f"  inspected in the past year: {(onRecord['inspectionsPastYear'] > 0).sum()}")
    print(f"  with any violation in the past year: {onRecord['hadViolationPastYear'].sum()}")
    print(f"  with a critical violation in the past year: {(onRecord['criticalPastYear'] > 0).sum()}")
    print(f"  with mice, rats or roaches found in the past year: {(onRecord['pestInspectionsPastYear'] > 0).sum()}")
    print(f"\nCafeteria points (out of {CAFETERIA_MAX_POINTS}):")
    print(onRecord["cafeteriaPoints"].value_counts().sort_index(ascending=False).to_string())
    print(f"\nSaved every school's results to {RESULTS_FILE}")
