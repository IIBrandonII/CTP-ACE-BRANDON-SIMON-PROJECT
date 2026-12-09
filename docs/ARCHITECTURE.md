# Architecture and maintenance

## Responsibilities

Scholytics is a four-page native JavaScript application backed by FastAPI. The HTML entry points in `web/` are served by `app/main.py`. `app/store.py` owns mode-specific catalog access and SQLite initialization; `app/research_store.py` loads and serializes frozen evidence, `app/scoring.py` implements the proposed score and geographic helpers, `app/search.py` shares pure text normalization with the research pipeline, `app/inventory.py` checks source receipts, and `app/geocode.py` handles the consent-based publisher lookup. `scripts/research.py` transforms bundled inputs into clean and analytical outputs. `scripts/data.py` handles source acquisition and reviewed-data operations. The [methodology](METHODOLOGY.md) is authoritative for research definitions and limitations.

The browser modules under `frontend/js/` own shared catalog state, search, navigation and route handling, page-specific rendering and interactions, map operations, comparison and source presentation. `frontend/bundles.json` defines the lexical order of a single browser ES module; individual sections are not independently loaded ES modules. `scripts/build_web.py` verifies that each source section appears exactly once and generates `web/assets/app.js`, `theme/scholytics.css`, and the fictional offline preview. Generated artifacts are shipped for local execution and the existing container build. Do not edit them manually.

Public routes are `/`, `/explore`, `/compare`, and `/methodology`, with existing hash navigation and school/shortlist deep links. `/docs` is the technical API reference. API endpoints are `GET /api/health`, `/api/readiness`, `/api/sources`, `/api/schools`, `/api/schools/{school_id}`, `/api/compare`, `/api/research-summary`, and `POST /api/geocode`. `/assets` and `/theme` serve designated public files, not the raw data directories. No account system or scheduled background service is required.

## Theme and source ownership

The editable theme lives in `frontend/theme/`; the root `theme/` contains only the served build artifact. The manifest preserves the CSS cascade in this order:

| Module | Responsibility |
|---|---|
| `tokens.css` | Initial colors, theme aliases, responsive gutter and base type |
| `foundations.css` | Common typography, inputs, buttons, focus, panels and utility styles |
| `navigation.css` | Header, desktop navigation and footer foundations |
| `home.css` | Home hero, capabilities, photography, process and statistics |
| `maps.css` | Geographic workspace, filters, results and map controls |
| `comparison-methodology.css` | Comparison catalog, tables and research panels |
| `dialogs.css` | School details, address choices and status feedback |
| `responsive-print.css` | Shared responsive, reduced-motion and print cascade |
| `component-layout.css` | Later component alignment, evidence cards, statistics and controls |
| `brand-motion.css` | Current tapered wordmark and motion refinements |
| `workspace-refinements.css` | Later design tokens, type, footer, map and research workspace rules |
| `landing.css` | Four photographic landing compositions |
| `mobile-dock.css` | Final mobile layouts, floating dock and viewport clearance |

Some selectors recur intentionally at later cascade positions. This modularization retains their order rather than moving overriding declarations across media queries. Use the existing local font fallback, dark surfaces, cyan accents, clear focus, meaningful icons, and readable research typography. Scientific colors communicate the documented measures rather than branding. Retain the four-destination dock, reduced-motion behavior, desktop Home-only final-S animation, source attribution and non-color evidence indicators. No external fonts or tracking are needed. The primary and monochrome SVG symbols are in `web/assets/`.

## Operating modes and data flow

Publisher exports and acquisition receipts → `data/row-data/` → clean and analytics tables → the catalog and scoring service → browser evidence and maps. The historical directory spelling `row-data` is part of the existing pipeline. Preserve the raw inputs, source receipts, clean and derived artifacts, geographic assets, population definitions and scoring weights. Never silently replace missing observations with zero or publish an unapproved composite.

`SCHOLYTICS_MODE` selects `demo`, `live`, `research`, or `evidence`. The operator launcher and container default to evidence; direct ASGI initialization defaults to demo. The launcher restricts demo and research to local loopback. `SCHOLYTICS_DB` sets the SQLite path for writable modes. `SCHOLYTICS_RAW_DIR` identifies the acquisition receipt directory; the frozen research builder uses its bundled `data/row-data` inputs. Legacy `GRAVITY_*` values are accepted only when the current variables are unset. Back up existing writable databases before migration; no database is required for reading frozen evidence.

Address lookup sends the entered address to NYC Planning GeoSearch only after explicit consent. It does not locally persist the address. Street tiles are requested from OpenStreetMap, with a bundled geography fallback. Local shortlist storage is plaintext public school IDs, not synchronized account data. Comparison links are limited to evidence mode; map sharing uses broad filters and omits precise coordinates and query text. Downloaded visit guides are plaintext. Avoid logging queries or family notes. See [security guidance](../SECURITY.md).

## Maintainer workflows

Use the commands in the [README](../README.md). The maintained regression selector is `scripts/test_cinematic.py`; `scripts/mobile_browser_qa.py` exercises actual frontend source using a controlled FastAPI response bridge, not a direct browser origin. `scripts/institutional_http_audit.py` runs bounded local HTTP checks, and `scripts/institutional_origin_qa.py --base URL` tests the deployed origin with available browser engines. The older typography guard (`tests/legacy_typography.py`) and historical tests remain for traceability; they refer to earlier design contracts and are not current acceptance checks. Do not remove legitimate failing tests or weaken assertions. Original historical screenshots, reports, and retired browser harnesses are preserved separately from this source repository in the previous OMEGA archive and historical-materials archive. New local QA output belongs in `artifacts/qa/`, ignored by Git.

For private staging, Docker Engine/Desktop with Compose is supported by the existing configuration: `docker compose up --build` binds the service to `127.0.0.1:8000`; `docker compose down` stops it. Preserve the `scholytics-data` named volume and back up any writable database. The container build copies only the serving snapshot and required assets, not the full research raw inputs. Run the integrity check before modifying the distributed project; after authorized modifications, a newly trusted release manifest is needed.

## Release requirements

The supplied release is a local release candidate, not unconditional production approval. The full historical suite remains unresolved. Before public deployment, obtain team authorization, verify source licensing and freshness, complete independent scientific review, and retain the closed public-composite gate. Execute clean dependency resolution and vulnerability scanning, all applicable historical test triage, real-origin Chromium/Firefox/WebKit checks, physical mobile/assistive-technology checks, independent WCAG 2.2 AA evaluation, container build and smoke tests, and representative load/recovery tests. The pinned direct dependencies and `constraints-runtime.txt` fix the observed Linux serving dependency versions; Windows-specific dependencies, test/research transitive dependencies and wheel hashes are not locked. CI configuration includes a separate full historical regression job whose failures remain visible; hosted execution must be verified separately. Unversioned geographic JSON assets revalidate using HTTP conditional requests, preventing a stale map layer from being reused across releases.

Use an operator-controlled HTTPS origin with a reverse proxy, trusted forwarded headers, query-redacted logs, request limits, health/readiness monitoring, documented rollback, and provider arrangements for tiles and geocoding. Establish support, correction and security-reporting channels. Do not expose the raw datasets or private research mode. Verify actual-origin sharing, clipboard and print behavior before launch. Keep previous immutable distributions for rollback.

Any family usability study requires appropriate academic ethics approval and consenting adults; use fictional scenarios, avoid collecting addresses, student identifiers or family priorities, and record task completion and comprehension without identifying information. No such study or independent approval has yet been established.
