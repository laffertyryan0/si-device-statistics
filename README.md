# FDA AI/SI Device Validation Atlas

A static-first educational web application exploring the statistical methodologies, trial designs, and FDA regulatory frameworks needed to understand and reproduce validation studies behind FDA-authorized Super Intelligence (SI) / AI-enabled medical devices.

Each FDA submission has a dedicated study-guide page with:
- **Overview & Regulatory Pathway** (510(k), De Novo, or PMA)
- **Study Design & Cohort**
- **Statistical Methods & Estimands** (rendered with KaTeX math notation, with graceful fallback to raw TeX offline)
- **Performance (as reported)**
- **Deep-Dive Droppers** (expandable `<details>` accordions covering formulas, assumptions, and R/Python replication notes for advanced methods such as MRMC / Obuchowski–Rockette, FROC/JAFROC, ROC/AUC enrichment, calibration, subgroup/bias analysis, and two-way cluster bootstrapping)
- **Reproducibility Checklist**
- **Missing Data Audit** (explicitly flagging omitted or not-yet-transcribed sample sizes, CIs, and margins)
- **Relevant FDA Guidance** links

**Grounding rule:** numerical sample sizes and performance estimates are displayed only after transcription from the linked FDA 510(k) Summary, De Novo Decision Summary, or PMA SSED PDF. Unverified numbers are explicitly audited rather than imputed.

## Features

- **100% static & zero recurring cost:** plain HTML/CSS/JS + cached `data/submissions.json`. No backend server, no database, and no runtime LLM or openFDA calls per visitor.
- **Full-catalog search, filtering & pagination:** precomputed full-text search, filters by coverage (`Detailed study guides` vs. `Catalog records`), specialty, regulatory pathway, decision year, and statistical method, sorting, clickable method tags, and incremental pagination built to stay responsive across 1,000+ FDA submissions.
- **Representative seed batch + FDA catalog sync:** ships with 7 detailed study-guide scaffolds spanning 510(k), De Novo, and PMA across 6 specialties, plus a stdlib-only offline sync pipeline to import the entire FDA AI-Enabled Medical Devices catalog (`.xlsx`, `.csv`, `.tsv`, `.xml`, `.json`, or HTML table fallback).
- **Offline ingestion & grounding validator:** Python 3 stdlib-only scripts (`scripts/fda_catalog.py`, `scripts/ingest.py`, `scripts/validate_data.py`) to fetch/parse FDA catalog files, optionally enrich 510(k) and PMA records via openFDA, and enforce schema + grounding rules.

## Quick start

```bash
python3 -m http.server 8000   # then open http://localhost:8000
python3 scripts/validate_data.py
python3 -m unittest discover -s tests -v
```

Opening `index.html` directly via `file://` will fail because browsers block `fetch()` of `data/submissions.json`; serve the directory over HTTP as shown above.

## Offline data pipeline

1. **Sync the full FDA AI-enabled medical devices catalog:**
   ```bash
   # Auto-discover and download the current FDA catalog into data/submissions.json
   python3 scripts/ingest.py --sync-catalog [--enrich-openfda] [--limit N] [--dry-run]

   # Or import from a locally downloaded FDA Excel/CSV/XML/JSON file
   python3 scripts/ingest.py --catalog-file path/to/fda_ai_devices.xlsx [--enrich-openfda] [--dry-run]

   # Or ingest a single 510(k) or PMA record from openFDA
   python3 scripts/ingest.py --openfda-510k K183182
   python3 scripts/ingest.py --openfda-pma P200003
   ```
   Optional `OPENFDA_API_KEY` is read from the environment only (see `env.example`; copy to `.env` locally and never commit `.env`).
2. **Ground in FDA PDFs:** retrieve the 510(k) Summary, De Novo Decision Summary, or PMA SSED PDF, transcribe study design, sample size, and performance estimates *with 95% CIs*, and document any omissions in `missingDataAudit`.
3. **Validate:** run `python3 scripts/validate_data.py` and `python3 -m unittest discover -s tests -v`.
4. **Publish:** commit `data/submissions.json`; no build step is required.

## Architecture

| Component | File(s) |
| --- | --- |
| Static UI (index, filters, pagination, hash-routed study pages, droppers, KaTeX) | `index.html`, `assets/app.js`, `assets/styles.css` |
| Version-controlled study-guide & catalog dataset | `data/submissions.json` |
| Stdlib FDA catalog discovery & multi-format parser (`.xlsx`/`.csv`/`.xml`/`.json`/HTML) | `scripts/fda_catalog.py` |
| Offline openFDA & catalog sync ingestion + schema/grounding validator (stdlib only) | `scripts/ingest.py`, `scripts/validate_data.py` |
| Automated tests (`unittest` / `pytest` compatible) | `tests/test_data.py` |
| Environment variable template & GitHub Pages marker | `env.example`, `.nojekyll` |

## Deployment (100% free static hosting)

- **GitHub Pages:** push to GitHub → **Settings → Pages** → deploy from the default branch root (`/`). `.nojekyll` is included.
- **Cloudflare Pages / Netlify / Vercel:** connect the repository with **no build command** and output/publish directory `.` (repository root).

## Limitations

Synced catalog entries and seed scaffolds await PDF transcription of exact sample sizes and performance estimates (flagged in each entry's Missing Data Audit). Educational resource only; not regulatory advice.

<!-- AUTONOMOUS_BUILDER_GUIDE: Keep this marker and the guide below intact. -->

---

## Autonomous Builder v4

A repository that improves itself every hour using GitHub Actions, Aider, and OpenRouter. The AI implements tasks, maintains its own backlog, and automatically merges its pull requests by default. No local agent installation, server, or manually configured test commands are needed. Git and GitHub CLI are used for initial setup.

### Initial setup

Install [Git](https://git-scm.com/) and the [GitHub CLI](https://cli.github.com/). Create an [OpenRouter API key](https://openrouter.ai/keys). For paid models, add credits, configure a key spending limit, and disable automatic refill if desired. OpenRouter account and billing settings are not changed by the script.

1. Edit `TASKS.md` to describe your project goal. The builder will maintain the backlog itself.
2. If desired, edit `AI_MODEL` in `.github/workflows/autonomous-builder.yml`. The free OpenRouter router is the default. To use paid automatic coding routing, comment out the free line, uncomment the Auto Code line, and select Low on OpenRouter's workspace Routing page if you want to prioritize cost.
3. From the extracted starter directory, run:

   ```bash
   bash setup.sh
   ```

   Enter a repository name when prompted, sign in to GitHub if needed, and paste your OpenRouter key. The script creates a private repository, pushes the starter, enables Actions PR creation and squash merging, enables head-branch cleanup, and stores the key as `OPENROUTER_API_KEY`. GitHub labels its PR-creation permission “Allow GitHub Actions to create and approve pull requests”; the builder only creates and merges PRs, not approval reviews. It asks whether to launch the first run immediately; hourly scheduling is enabled either way.

   If you already have a repository, copy the builder files into it, commit and push them to the default branch, then run the same script from its root. It configures the existing origin instead of creating another repository and keeps an existing API key unchanged. Use `gh secret set OPENROUTER_API_KEY` to replace a key later.

Only one repository secret (`OPENROUTER_API_KEY`) is needed. GitHub supplies the workflow credential automatically. No repository variables are needed. Your GitHub account must have administrative access to the repository. Existing organization policies, branch protections, and rulesets are not removed; if they require approving reviews or other checks, they may prevent unattended merging. Private repositories may incur GitHub Actions charges. Make the repository public only if you intend to share its code and logs.

### Configuration

The only two settings you normally edit are at the top of `.github/workflows/autonomous-builder.yml`:

```yaml
env:
  AI_MODEL: openrouter/openrouter/free
  # AI_MODEL: openrouter/openrouter/auto-code # Paid coding router
  AUTO_MERGE: 'true'
```

- **AI_MODEL:** Choose any compatible model from [OpenRouter](https://openrouter.ai/models). Prefix the OpenRouter model ID with `openrouter/`. The default `openrouter/openrouter/free` routes to available free models; `openrouter/openrouter/auto-code` routes among coding models and can incur charges. Activate only one `AI_MODEL` line. A specific free or paid model can also be selected. The same API key and workflow work with either, subject to model availability and privacy requirements.
- **AUTO_MERGE:** Leave `'true'` for autonomous operation. Set `'false'` to leave pull requests open for manual review and merging.

To change how often it runs, edit the cron schedule in the same file. No separate configuration service is required.

### How it works

Each run first attempts to finish an outstanding builder PR when automatic merging is enabled. Otherwise, Aider reads the backlog, implements an improvement, updates the backlog and the project-specific README section as appropriate, and proposes the resulting changes in a pull request. The reusable guide below the README marker is intended to remain intact. The workflow detects common npm and pytest suites and reports the results if available. A separate job attempts automatic squash merging.

Tests are advisory: missing, failed, or timed-out tests do not prevent automatic merging. Automatically merged changes receive no independent code review. The builder may introduce bugs; use a separate deployment process for production systems. The built-in GitHub token cannot publish workflow-file changes, so edit the workflow yourself. Merges made with this token do not normally trigger other push-based workflows or GitHub Pages builds.

### Cost and privacy

The workflow requests no provider data collection, zero data retention, and provider fallback through OpenRouter. Confirm that the selected endpoint honors these settings before sending confidential code. Keep prompt logging and training opt-ins disabled in [OpenRouter privacy settings](https://openrouter.ai/settings/privacy). Aider output is visible in GitHub Actions logs, and `.aiderignore` is not a security boundary. Never commit secrets or sensitive datasets.

Free models may be rate-limited. Paid models require credits and can also encounter capacity limits. Monitor [OpenRouter activity](https://openrouter.ai/activity) and GitHub Actions usage; private repositories may incur runner charges. Use a separate budget-limited API key for each project if desired.

### Troubleshooting

| Problem | What to check |
| --- | --- |
| Workflow is not listed | The YAML file is under `.github/workflows/` on the default branch, and Actions are enabled. |
| API error 429 | Free quota or provider capacity. Try again on the next run, or select another compatible model. |
| API error 402 | OpenRouter credits or the API key's spending limit. |
| No files changed | Inspect the Aider output for API or model errors. |
| No eligible endpoints | Check whether the model has a provider that meets the configured privacy restrictions. |
| PR stays open | Check the merge job, squash-merge setting, and repository merge requirements. |
| Workflow push rejected | Check whether the agent attempted to modify a protected workflow file. |

To stop the automation, open **Actions → Autonomous Builder → … → Disable workflow**.

For CLI control from the repository root:

```bash
gh workflow run autonomous-builder.yml
gh run list --workflow autonomous-builder.yml
gh workflow disable autonomous-builder.yml
```
