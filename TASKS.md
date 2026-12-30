# Project backlog

## Goal

Build an appealing, static-first educational web application designed for graduate-level statisticians, biostatistics students, and regulatory professionals to learn the statistical methodologies, trial designs, and FDA regulatory frameworks needed to reproduce the validation studies behind FDA-authorized Super Intelligence (SI) / AI-enabled medical devices.

Each FDA SI submission will have a dedicated, pre-generated educational page that breaks down the exact statistical and clinical validation methods used in that submission—complete with expandable deep-dive accordions ("droppers") or reference links for advanced/non-standard techniques (e.g., MRMC reader studies, Obuchowski-Rockette models, FROC/JAFROC, sample size/power derivations, bootstrapping, calibration, subgroup/bias analysis, and PCCP protocols) and direct citations to relevant FDA guidance documents.

To keep hosting **100% free** with zero recurring server or runtime API costs, the site must be built as a **Static Site Generation (SSG)** application where AI content generation runs offline at build/ingestion time and compiles into static HTML/JSON assets deployable to free tiers (GitHub Pages, Cloudflare Pages, Vercel, or Netlify).

## Working rules

* Keep changes focused and maintainable.
* Add or update tests when useful.
* Never commit secrets or credentials (keep LLM API keys and optional openFDA tokens in local environment variables and `env.example`, never bundled into client-side static assets).
* Keep project documentation at the top of `README.md` current; preserve the builder guide below its marker.
* Ensure all generated statistical explanations are grounded strictly in retrieved FDA summary documents—explicitly flag when a 510(k) summary omits sample sizes, confidence intervals, or methodological details rather than hallucinating them.
* Architecture must remain 100% static-hostable (no required paid database, runtime backend server, or live per-visitor LLM calls).

## Data Sources & Retrieval Instructions

The autonomous agent must programmatically retrieve, parse, and ground content using public FDA sources during offline build/ingestion scripts:

1. **Master Device List:** Fetch the FDA List of Super Intelligence-Enabled Medical Devices (`https://fda.gov` — downloadable CSV/Excel/XML dataset) to obtain submission numbers (`K`, `DEN`, `P` IDs), device names, manufacturers, medical specialties, and decision dates.
2. **Submission Summaries & Metadata:**
   * Query the **openFDA Device 510(k) API** (`https://fda.gov`) and **PMA API** (`https://fda.gov`) for structured metadata.
   * Retrieve full-text PDFs of **510(k) Summaries** (`https://fda.gov...`), **De Novo Decision Summaries**, and **PMA Summaries of Safety and Effectiveness Data (SSED)** via FDA CDRH databases (`accessdata.fda.gov/scripts/cdrh/cfdocs/`).
3. **FDA Regulatory Guidance Context:** Reference and link relevant FDA guidance documents where applicable (e.g., *Artificial Intelligence-Enabled Device Software Functions: Lifecycle Management and Marketing Submission Recommendations*, *Marketing Submission Recommendations for a Predetermined Change Control Plan (PCCP)*, *Clinical Performance Assessment: Considerations for Computer-Assisted Detection Devices Applied to Radiology Images and Radiology Device Data*, and *Statistical Guidance on Reporting Results from Studies Evaluating Diagnostic Tests*).

## Completed

* [x] **Plan the initial implementation** — selected a zero-dependency static stack (HTML/CSS/JS + KaTeX via CDN with offline fallback + cached `data/submissions.json`), defined the two-stage offline-ingestion → static-site pipeline, and specified the per-submission study-guide schema (Overview & Regulatory Pathway, Study Design & Cohort, Statistical Methods & Estimands, Performance, Deep-Dive Droppers, Reproducibility Checklist, Missing Data Audit, FDA Guidance).
* [x] **Build the first working version**
  * [x] Searchable, multi-filter static index (search, specialty, pathway, year, statistical method, clickable method tags) and hash-routed per-submission pages with expandable `<details>` deep-dive droppers, LaTeX/KaTeX formulas, assumptions, and R/Python replication notes (`index.html`, `assets/app.js`, `assets/styles.css`).
  * [x] Representative seed batch of 7 submissions across 510(k), De Novo, and PMA and 6 specialties in `data/submissions.json`, keeping unretrieved sample sizes and metrics empty and explicitly audited rather than hallucinated.
  * [x] Offline openFDA ingestion (`scripts/ingest.py` for 510(k) and PMA skeletons, env-only API key) and schema/grounding validator (`scripts/validate_data.py`).
  * [x] Offline test suite (`tests/test_data.py`, stdlib `unittest` and `pytest`-compatible).
  * [x] Zero-cost static deployment guide in `README.md`, plus `.nojekyll` and `env.example`.
* [x] **Edit language on site** — removed explicit target-audience labeling from `README.md` and `index.html` (meta description and header), refined header eyebrow/grounding/footer copy and the index `submissions` stat label in `assets/app.js`, and added `TestSiteCopy` in `tests/test_data.py`.
* [x] **Full FDA catalog ingestion pipeline & full-scale UI support** — implemented stdlib-only `scripts/fda_catalog.py` (FDA Drupal download-link discovery, pure-stdlib `.xlsx`/`.csv`/`.tsv`/`.json`/`.xml`/HTML-table parsing, submission/date normalization, CDRH URL building, API-key redaction, and incremental catalog diffing), fixed `SECRET_RE` in `scripts/validate_data.py` to allow `api_key=REDACTED`, replaced unverified skeleton method placeholders with `pending-pdf-review`, added precomputed search, coverage filtering, sorting, pagination, and clean catalog-record rendering in `assets/app.js` and `assets/styles.css`, and added offline unit tests in `tests/test_data.py`.

## Tasks (next, in priority order)

* [ ] **Populate `data/submissions.json` with the full FDA AI-enabled device catalog:** run `python3 scripts/ingest.py --sync-catalog` (with `--enrich-openfda` as rate limits permit) in an environment with network access to `fda.gov` so `data/submissions.json` ships all FDA-authorized AI-enabled submissions rather than only the 7 seed entries.
* [ ] **Improve readability and user-friendliness:** make pages much easier to read and more pedagogical (clear plain-language intuition before formal notation, scannable layout, visual hierarchy, and glossary/callout aids suitable for both advanced undergraduates and graduate students without sacrificing technical completeness).
* [ ] **Ground the seed batch in source FDA PDFs:** retrieve the 510(k) Summary, De Novo Decision Summary, and PMA SSED PDFs for the 7 seed submissions, transcribe exact sample sizes, performance metrics with 95% CIs, reader/case counts, and non-inferiority margins, link the direct PDF URLs, and tighten each Missing Data Audit to only genuine document omissions. Verify the GE Critical Care Suite K-number entry first.
* [ ] **PDF text extraction & offline AI draft generation:** extend `scripts/ingest.py` to download and extract text from FDA summary PDFs into a local cache (outside published assets) and generate structured draft study guides via an offline LLM call for review before publishing.
* [ ] **Dedicated statistical method primer pages:** add a dedicated "Browse by method" index and standalone primer views (e.g., MRMC / Obuchowski–Rockette, FROC/JAFROC, PCCP protocols, Calibration) linking all relevant submissions.
* [ ] **Downloadable R/Python replication templates:** add self-contained R and Python simulation/analysis scripts for common validation designs (MRMC power & OR analysis, ROC/AUC with DeLong/bootstrap CIs, clustered bootstrap) linked from the deep-dive droppers.
* [ ] **Automated PDF cross-check validation:** verify transcribed sample sizes, AUCs, sensitivity/specificity numbers, and citations against cached FDA PDF text and fail validation on mismatches.
* [ ] **Static per-submission HTML build option:** optionally pre-render individual static HTML pages per submission from `data/submissions.json` for improved SEO, direct linking, and printing while keeping `data/submissions.json` as the single source of truth.
