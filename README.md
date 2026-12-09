# Scholytics

Scholytics is a collaborative academic research and data science and software engineering project that makes historical New York City school evidence easier to explore, compare, and interpret. We developed the platform to help families and researchers find relevant school records, understand surrounding geographic conditions, and formulate informed questions before making educational decisions. The application is independent of NYC Public Schools and the New York State Education Department (NYSED); it is not an official admissions or school safety service.

## Research purpose

We examine the relationship between schools and six proposed measures of their reported school and neighborhood conditions. The frozen research snapshot contains 1,394 mapped schools, 42 additional unmapped identities, 273,484 reported traffic collisions, and 30,142 pedestrian records. Collision and pedestrian records cover 2023-2025. The school catalog focuses on institutions with confirmed K-8 grade overlap; private-school coverage is incomplete, and other reporting periods vary by source.

The application presents source-linked observations and descriptive indices. Missing information is distinguished from observed zero values. The experimental six-measure composite is restricted to private academic evaluation because its independent predictive validity and fairness have not been established. Our methodology documents the weighting model, data reconciliation, geographic study radius, assumptions, and limitations; it does not establish a school safety guarantee or current enrollment eligibility.

## Application

The four primary destinations share a consistent desktop interface and a floating navigation dock on smaller screens.

- **Home** introduces the research, data publishers, scope, and pathways into the main tools.
- **Explore Maps** supports school discovery by name, address, or ZIP, with grade, borough, and sector filters; interactive geographic layers, marker clustering, school details, and map-area search help users investigate historical evidence. The bundled geography remains available when street tiles cannot load.
- **Compare Schools** lets users select two to four schools, examine comparable observations and missing evidence, export a comparison, and prepare questions for a school visit. The shortlist is stored on the local browser. Evidence-mode share links carry public school identifiers rather than private searches or family priorities.
- **Methodology & Sources** explains the six research measures, reporting periods, proposed weights, evidence coverage, source receipts, limitations, and an illustrative calculator. The source directory provides links to the original publishers.

## Technical architecture

The application uses Python 3.13, FastAPI, and Uvicorn on the server, with HTML, CSS, and native JavaScript in the browser. The browser source is assembled into a single ES module and stylesheet using an explicit manifest; no JavaScript framework or package bundler is required. SQLite supports demonstration and reviewed-identity workflows. Evidence and research modes read the frozen analytics snapshot. NumPy, pandas, SciPy, Shapely, PyShp, and OpenPyXL support the research and geographic data pipeline.

The server exposes selected public assets and evidence through its API. Raw datasets are outside the static mounts. Publication restrictions distinguish public evidence from the private research composite. Geographic filtering preserves the documented measurement definitions; changing search filters does not renormalize the research cohort.

## Repository structure

```text
Scholytics-Cinematic/
├── app/            FastAPI, catalog, scoring and source validation
├── frontend/       Browser source and ordered bundle manifest
│   ├── js/         Navigation, shared utilities and page features
│   └── theme/      Design tokens, component styles and responsive rules
├── data/           Frozen inputs, cleaned tables and analytics
├── scripts/        Build, research, operations and verification tools
├── tests/          Scientific, API, frontend and historical tests
├── web/            HTML entry points and served assets
├── theme/          Generated stylesheet (do not edit directly)
├── artifacts/      Generated offline preview and release checksums
├── docs/           Architecture and scientific methodology
└── scholytics.py   Cross-platform operator CLI
```

The [architecture guide](docs/ARCHITECTURE.md) explains source ownership, build order, operating modes, maintenance and release boundaries. The [methodology](docs/METHODOLOGY.md) includes the research definitions, source periods, data inventory, and independent review requirements.

## Installation and execution

Use Python 3.13 or newer. Internet access is needed for initial dependency installation and optional online map tiles and address lookup; the historical data snapshot is bundled.

From the extracted project directory, run:

```sh
python3.13 scholytics.py verify-release
python3.13 scholytics.py setup --runtime-only
python3.13 scholytics.py run
```

Open `http://127.0.0.1:8000/`. Stop the server with Ctrl+C. On macOS, `bash start-macos.command` provides the same local launch workflow; on Windows, run `start-windows.cmd` or substitute `py -3.13` for `python3.13`.

The launcher defaults to evidence mode. For private academic evaluation, explicitly select `run --mode research`. The fictional offline preview at `artifacts/preview.html` is a demonstration, not the real dataset. For container configuration and staging requirements, see the architecture guide.

## Development and verification

Edit the source under `frontend/`, not the generated files in `web/assets/app.js` and `theme/scholytics.css`. Preserve the manifest order when changing theme modules. For development and testing, install the test dependencies and run the existing quality checks:

```sh
python3.13 scholytics.py setup
python3.13 scholytics.py build-web
python3.13 scholytics.py build-web --check
python3.13 scholytics.py check-data
python3.13 scholytics.py test
python3.13 scholytics.py smoke
```

Run `python3.13 -m scripts.mobile_browser_qa` in the configured development environment for the controlled Chromium layout and interaction suite. Runtime dependency versions are constrained in `constraints-runtime.txt`. The full historical pytest collection has a separate CI gate and includes superseded visual contracts and unresolved failures; the maintained test runner is a defined subset, not a claim that the entire collection passes. Full browser, independent accessibility, security, scientific, and operational verification remains necessary before public deployment. Install research dependencies with `setup --research` only when working on reproducibility or data processing; perform experimental rebuilds in a separate copy.

## Data, team and attribution

The source registry in `data/sources.json` and acquisition receipts record the publishers and reporting periods. We use public-source material from NYC Public Schools, NYPD, NYSED, NYC health agencies, and other registered publishers. Street-map tiles are attributed to OpenStreetMap; educational imagery is generated illustration, not documentary photography of identified schools. See the methodology for the source inventory and interpretation limits.

The project contributors are Brandon Ljikovic, Simon Zheng, and Aakash Gharti Chhetri. We maintain the project as a group; [contribution guidance](CONTRIBUTING.md) and [security guidance](SECURITY.md) define expectations for changes and responsible handling of data.

The supplied repository does not declare a software license. The team must confirm licensing and source redistribution permissions before external distribution or deployment; this README does not grant a license.
