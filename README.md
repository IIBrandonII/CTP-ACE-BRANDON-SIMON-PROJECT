# NYC School Safety Map

An interactive map of New York City's middle and high schools that answers two questions for families:
**how safe is the walk to school**, and **how clean is the cafeteria**. It is built entirely from public data.

The output is one self-contained web page, `school_safety_map.html`, with:

- a map of 830 schools colored by traffic safety or cafeteria food safety
- school popups with an overview plus Traffic, Food and School tabs
- "Find schools near you" (browser location, typed address or a spot picked on the map)
- filters by borough, level, focus and rating
- charts of crash trends and of traffic vs. food safety
- a side-by-side comparison of up to four schools
- shareable links to a school, such as `school_safety_map.html#02M425`

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

No API keys are needed. The map tiles come from Esri's free basemap and address search uses NYC Planning
GeoSearch.

## Running it

1. **Download the raw data** (Kaggle; about 1.8 GB, saved to `kraggle_data/`, which git ignores):
   ```bash
   python kraggle_data.py
   ```
2. **Filter the crash data** to people under 18 over the last 5 years (writes `filtered_data/`):
   ```bash
   python filter_data.py
   ```
3. **Download the extra datasets**: Census children per ZIP code, the 2021 high school directory and 311
   street complaints. These are already committed in `filtered_data/`, so only run this to refresh them:
   ```bash
   python download_extra_data.py
   ```
4. **Build the page**:
   ```bash
   python school_safety_map.py
   ```
5. **View it**. Open it through a local server so location and cookies work:
   ```bash
   python -m http.server 8000
   ```
   Then go to <http://localhost:8000/school_safety_map.html>.

Run the tests with:

```bash
python -m pytest
```

## How the ratings work

**Traffic safety.** For each school we count people under 18 hurt or involved in crashes within 0.25 miles
(about a 5-minute walk) over the last 5 years. Each person counts 1, an injury adds 3 and a death adds 20.
Crashes on school-day mornings (6:30-9:00) and afternoons (2:00-5:30), September to June, count double.
Schools are ranked by that total, with ties broken by their ZIP code's crash rate per 1,000 children (US
Census). The score is a percentile, so 100 is the lowest risk, and the page shows it in words: "much safer
than most" means the top 20% of schools.

**Cafeteria food safety.** From NYC Health Department inspections: 3 points per critical violation (mice,
unsafe food temperatures, contamination risk) and 1 per other violation, divided by the number of
inspections. Also a percentile. Schools that share a building share a cafeteria.

**Street conditions.** 311 complaints from the last 12 months within 0.25 miles (broken signals and signs,
street lights out, blocked crosswalks and sidewalks, speeding, damaged sidewalks). Shown for context only.

These are estimates to help compare schools, not official ratings from the Department of Education or the
Health Department.

## Project layout

| File | What it does |
|---|---|
| `kraggle_data.py` | Downloads the raw data from Kaggle |
| `filter_data.py` | Filters crashes to people under 18, last 5 years |
| `download_extra_data.py` | Downloads Census, 2021 high school directory and 311 data |
| `safety_data.py` | Loads everything and computes the scores (tested in `tests/`) |
| `school_safety_map.py` | Builds `school_safety_map.html` |
| `web/page.html`, `web/map.css`, `web/map.js` | The page's sections, styles and browser code |
| `filtered_data/school_safety_rank.csv` | Every school with all its scores, for your own analysis |

## Data sources

All from [NYC Open Data](https://opendata.cityofnewyork.us/) unless noted: Motor Vehicle Collisions (Crashes
and Person), DOHMH School Cafeteria Inspections, 311 Service Requests from 2020 to Present, the 2016 and 2021
DOE High School Directories, the 2021 DOE Middle School Directory, and 2021-2022 Average Class Size by School.
Children per ZIP code come from the US Census Bureau's American Community Survey 2022 (table B09001).

A CTP project by Brandon and Simon.
