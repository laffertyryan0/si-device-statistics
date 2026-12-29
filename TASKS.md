# Project backlog

## Goal

Build an appealing, static-first educational web application designed for graduate-level statisticians, biostatistics students, and regulatory professionals to learn the statistical methodologies, trial designs, and FDA regulatory frameworks needed to reproduce the validation studies behind FDA-authorized Super Intelligence (SI) / AI-enabled medical devices.

Each FDA SI submission will have a dedicated, pre-generated educational page that breaks down the exact statistical and clinical validation methods used in that submission—complete with expandable deep-dive accordions ("droppers") or reference links for advanced/non-standard techniques (e.g., MRMC reader studies, Obuchowski-Rockette models, FROC/JAFROC, sample size/power derivations, bootstrapping, calibration, subgroup/bias analysis, and PCCP protocols) and direct citations to relevant FDA guidance documents.

To keep hosting **100% free** with zero recurring server or runtime API costs, the site must be built as a **Static Site Generation (SSG)** application where AI content generation runs offline at build/ingestion time and compiles into static HTML/JSON assets deployable to free tiers (GitHub Pages, Cloudflare Pages, Vercel, or Netlify).

## Working rules

* Keep changes focused and maintainable.
* Add or update tests when useful.
* Never commit secrets or credentials (keep LLM API keys and optional openFDA tokens in local environment variables and `.env.example`, never bundled into client-side static assets).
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

## Tasks

* **Plan the initial implementation:**
  * Use a zero-cost static site stack (e.g., **Astro** or **Next.js with `output: 'export'`** + Tailwind CSS + **KaTeX** for mathematical formulas + client-side search like Pagefind or Fuse.js) so all pages compile into pure static files with zero backend hosting fees.
  * Design a two-stage pipeline:
    1. **Offline Ingestion & AI Generation Script:** Fetches FDA metadata/PDFs, extracts text, calls an LLM to generate structured JSON/Markdown study guides (saved/cached in the repo so pages aren't regenerated unnecessarily), and validates output schemas.
    2. **Static Site Build:** Compiles the cached JSON/Markdown into fast static pages with interactive expandable accordions ("droppers") for advanced statistical concepts.
  * Define the page schema for individual submission pages (Overview & Regulatory Pathway, Study Design & Cohort, Statistical Methods & Estimands, Interactive Deep-Dive Accordions for Advanced Methods, Reproducibility Checklist / Missing Data Audit, and Relevant FDA Guidance).
* **Build the first working version:**
  * Implement the automated FDA ingestion, PDF text-extraction, and cached AI generation pipeline, starting with a representative seed batch of submissions across 510(k), De Novo, and PMA pathways (and across specialties like Radiology and Cardiovascular).
  * Prompt the AI generator to write for a graduate-level statistician—rendering exact mathematical notation (LaTeX/KaTeX), explaining non-trivial methods inside expandable UI droppers (with formulas, assumptions, and R/Python replication notes), and linking relevant FDA guidance.
  * Create a clean, visually appealing UI featuring a searchable/filterable static index of submissions (by specialty, pathway, year, and statistical method) and dedicated submission study pages.
  * Configure one-click / zero-cost deployment (e.g., GitHub Actions workflow for **GitHub Pages** or **Cloudflare Pages** / **Vercel** static export) and write a simple step-by-step deployment guide at the top of `README.md` for the user.
* **Identify and implement further improvements:**
  * Scale ingestion to cover the broader FDA SI submission catalog with incremental update scripts that only process newly authorized devices.
  * Add cross-submission tagging by statistical method (e.g., "Browse all devices using MRMC studies" or "Browse all devices with PCCPs") and downloadable R/Python simulation templates for common validation designs.
  * Add automated validation checks to verify that extracted sample sizes, AUCs, sensitivity/specificity metrics, and citations match the source PDFs.

