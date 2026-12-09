# Scholytics — Evidence methodology and scientific limitations

Frozen user-supplied official exports, 2026 LCGMS identity snapshot (export date, reporting year unconfirmed), 2024 GIS locations, and reviewed private/early-childhood supplements. See `validation_report.json` and `eda_report.json` in `data/analytics-data` for authoritative counts and sensitivity measures. No independent live publisher counts or current census certification.

## Population and reconciliation

Open DOE and charter locations with a confirmed contiguous regular-grade span overlapping K–8 and geographic district 1–32. Retain upper grade extensions and PK labels. Exact DBN, location and building GIS keys; unresolved identities are listed separately without map points or scores. A targeted private-school supplement adds one confirmed school in 11374; a related early-childhood record is distinct from K–8 results. See the private catalog seed in `data/row-data/private_catalog_seed.json` for supplemental coverage and source evidence. The citywide private sector is incomplete. No synthetic school identities.

## Six proposed weights and measures

| Measure / weight | Definition | Period |
|---|---|---|
| Child pedestrian / 25% | Count of injured or killed pedestrian records aged 0–17 linked to coordinate-valid crashes within 200 m of the school point | 2023–25 |
| Incidents / 20% | Sum of six reported NYSED incident categories per 100 BEDS enrollment; exact BEDS linkage; duplicate/suppressed IDs excluded | 2024–25; history 2022–25 |
| Cafeteria / 20% | Distinct coded violations per latest dated permit visit. Public facility match by BBL; charter/private named permit match by exact normalized name, physical address and ZIP, with coordinates within 100 m; explicitly reviewed Valence alias. Shared facility evidence is not a direct school pass rate. | Jan 2025–Dec 5 2026 |
| Traffic / 15% | All coordinate-valid reported crashes within 200 m | 2023–25 |
| Environmental / 10% | Community-district annual mean PM2.5 (µg/m³), based on LCGMS district or exact supplied NTA polygon containment for private point | 2024 |
| Perceived safety / 10% | Guardian q27 positive percentage, at least 10 responses and 20% response rate (research threshold, not publisher threshold) | 2026 |

No school receives a zero adverse count because a source is absent. A zero count within the observed and geocoded subset does not imply no risk. Directory STEM keyword mentions are separate; not current guaranteed offerings. Historical attendance zones do not establish present-day admission eligibility. SCA school code linkage not established, so no school-level metric is inferred.

## Geographic evidence and map

Spherical cKDTree spatial index using chord distance `2 sin(r/(2R))` with R=6,371,008.8m; independently cross-checked 21 sample schools against vectorized haversine sets. Nested 100, 200 and 300 m buffers and annual counts. 17,851 crashes lack valid coordinates; 1,175 pedestrian records have invalid/unknown ages; 155 of 3,843 known child injury/fatality records lack a valid linked crash point. Buffers overlap. No route or current entrance guarantee.

Map markers use real school coordinates and fixed index bands (85–100 dark green, 70–<85 green, 55–<70 amber/yellow, 40–<55 orange, 0–<40 red; grey missing). These are descriptive research colors, not verified school-safety classes. Public evidence mode defaults to neutral school locations and omits composites; an explicitly selected observed measure displays its index; local research mode defaults to exploratory complete-case composite. Sort/filter changes never renormalize the underlying cohort. ZIP matching is exact on the source address ZIP; ZCTA outline is contextual, not a zoning guarantee. School clusters represent counts, not risk scores. The independent crash layer aggregates geocoded reports into approximately 250m fixed lat/lon grid cells (0.00225° latitude × 0.003° longitude) with count bands 1–4, 5–14, 15–29, 30–59, and 60+. Blank cells are not scored; no interpolation or exposure denominator. Total cell counts reconcile to the valid crash subset. No individual pedestrian locations served.

## Research composite and statistical audit

Five adverse measures normalized by reverse midrank percentile among available mapped catalog schools: `100 × (1 − (average_rank − 0.5)/n)` where ascending rank is used for adverse raw values. Ties receive the same average rank. Guardian agreement uses its actual percent. Composite = (25 child + 20 incident + 20 cafeteria + 15 traffic + 10 air + 10 perceived safety)/100. Only complete cases receive a composite; missing indices remain grey and sort last. No reweighting, imputation, guaranteed pass rate or approved public ranking. Research mode is intended for private academic evaluation, not admissions decisions. Public evidence mode exposes individual observations/indices only.

EDA includes coverage by sector, borough and grade span; distributions; quantiles; pairwise Spearman associations; equal weights; 100m/300m sensitivity; and extreme unknown-age treatment. Source differences and sector-specific missingness are material. These calculations do not establish construct or predictive validity. Traffic exposure denominators, reporting bias, different survey instruments, shared cafeterias, geographic and time mismatch, nonrandom missingness, overlapping buffers and differences between sectors limit interpretation. No causal inference or independently validated risk estimate. Independent outcome validity, fairness and equity review remains required before public composite rankings.

## Data inventory and contracts

`data/row-data/manifest.json` registers 16 source families; `official_acquisition.json`, `missing_months_acquisition.json` and `derivation.json` preserve acquisition and recovery provenance. The 2024 GIS point components are an additional ancillary source. `private_catalog_seed.json` preserves reviewed supplemental school identity, coordinate and grade evidence; not a private census. `release_manifest.json` hashes raw inputs, clean outputs, analytics and served map layers. The source-file manifest counts are not equivalent to scientific validation.

### Retained inputs

- `school_locations.csv`: minimal LCGMS projection of the supplied HTML export; excludes unnecessary staff and contact columns, preserves identifiers, grade fields and location matching fields. The original source hashes are recorded in derivation receipt.
- `SchoolPoints_APS_2024_08_28.*`: necessary GIS components and metadata; spatial index files omitted because the analysis does not use them.
- `collisions_YYYY-MM.csv`: 36 monthly filtered CSVs, 16 columns; October 2025 recovered from overlapping provided crash export, 7,538 rows, provenance documented.
- `persons_YYYY-MM.csv`: 36 monthly pedestrian-only CSVs, 7 columns; missing ages retained. No irrelevant person attributes or other road-user rows included.
- Three NYC SSEC workbooks (2022–23, 2023–24, 2024–25); no rest-of-state workbooks or blank forms.
- Fifteen verified official files: cafeteria, air, five boundary datasets, SCA, three survey workbooks, enrollment, two directories and school quality. Periods are shown in the source files and methodology. Duplicate exports and incomplete alternative downloads omitted.

### Clean tables (reproducible)

| File | Grain / join |
|---|---|
| school_identities.json | Unique reconciled school; sector, grade span, source identity, geographic coordinates (sensitive linkage keys withheld from served records) |
| crashes_with_pedestrian_aggregates.csv | One crash, joined pedestrian counts; missing coordinates preserved |
| pedestrians.csv | One filtered pedestrian record; link by collision_id |
| school_year_incidents.csv | School × year, six categories and enrollment, rate |
| cafeteria_lot_matches.csv | School × permit evidence summary; public lot or exact named/address/ZIP match, scope flags |
| community_district_pm25_2024.csv | Community district annual mean |
| school_survey_measures.csv | School × respondent group/question measure, response evidence |
| school_enrollment.csv | School enrollment/demographic evidence |
| directory_admissions.csv | School-specific directory information |
| directory_stem_mentions.csv | School/program text mention, not availability |
| demo/schools.json | Isolated fictional legacy test fixture only |

### Analytics and serving

`school_evidence.json`: real school rows with display identity, observed evidence, admissions, program evidence and local experimental indices. `school_indicators.csv`: one school per row, raw measures and research components/composite, blank means unavailable. `eda_report.json`: distributions, missingness, correlations and sensitivity. `validation_report.json`: exact audit counts, join checks, exclusions, coverage and gate. `release_manifest.json`: file checksums. `web/assets/layers/`: simplified display geography, derived from provided official source boundaries; original geometry retained for reproducibility. `related_catalog.json` lists the reviewed early-childhood record separately; `unmapped_catalog.json` holds unresolved geographic identities (no pins/scores). `traffic_grid.geojson` contains only aggregate geocoded crash counts per approximately 250 m cell. ZIP display polygons preserve ZCTA IDs. All dates/units are documented in methodology and evidence objects. No raw person or internal identifier tables are served through the API.

## Independent research review (proposed, not completed)
Keep the public composite gate closed. Have independent education, statistics, GIS, and equity reviewers evaluate the frozen data and methodology. Document conflicts of interest. Reproduce the source reconciliation, verify periods and units, identify false matches, review the single private-school supplement, and check missingness by borough and sector. Assess exposure/enrollment denominators, correlation, model sensitivity to 100/200/300m buffers and weighting, survey response thresholds, uncertainty, and appropriate interpretation. Do not invent missing observations or claim predictive validity from descriptive records.

Current methodology exposes actual source receipts, availability tables, and snapshot SHA-256. These establish reproducibility and limitations, not external validation. Any revised score model must be a separate versioned research release, with preregistered criteria, independent evidence and documented decisions; it must not alter the frozen public record silently. Consult institutional ethics review if new human-subject research is proposed.
