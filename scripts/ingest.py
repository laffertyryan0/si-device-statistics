#!/usr/bin/env python3
"""Offline ingestion for FDA AI/SI device metadata (Python stdlib only).

Usage:
  python3 scripts/ingest.py --validate-only
  python3 scripts/ingest.py --openfda-510k K183182 [--force]
  python3 scripts/ingest.py --openfda-pma P200003 [--force]
  OPENFDA_API_KEY=... python3 scripts/ingest.py --openfda-510k K183182

Fetched openFDA records are normalized into schema-valid *skeleton* study guides
whose sampleSize is null, performance is empty, and missingDataAudit explicitly
states that nothing has been transcribed from the FDA summary PDF yet.
Optional OPENFDA_API_KEY is read from the environment only and is never written
to disk or bundled into static assets.
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from validate_data import validate  # noqa: E402

ROOT = Path(__file__).parent.parent
DATA_PATH = ROOT / "data" / "submissions.json"
FDA_LIST = (
    "https://www.fda.gov/medical-devices/software-medical-device-samd/"
    "artificial-intelligence-enabled-medical-devices"
)
DIAGNOSTIC_GUIDANCE = {
    "title": "FDA: Statistical Guidance on Reporting Results from Studies Evaluating Diagnostic Tests",
    "url": (
        "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/"
        "statistical-guidance-reporting-results-studies-evaluating-diagnostic-tests"
    ),
}


def _openfda_get(endpoint, search_expr):
    query = urllib.parse.urlencode({"search": search_expr, "limit": 1})
    url = f"https://api.fda.gov/device/{endpoint}.json?{query}"
    key = os.environ.get("OPENFDA_API_KEY")
    if key:
        url += "&api_key=" + urllib.parse.quote(key)
    with urllib.request.urlopen(url, timeout=30) as resp:  # noqa: S310
        results = json.load(resp).get("results") or []
    if not results:
        raise ValueError(f"No openFDA {endpoint} record found for {search_expr}")
    return results[0]


def fetch_openfda_510k(k_number):
    return _openfda_get("510k", f"k_number:{k_number}")


def fetch_openfda_pma(pma_number):
    return _openfda_get("pma", f"pma_number:{pma_number}")


def _make_skeleton(sub_num, device_name, manufacturer, specialty, pathway, decision_date, summary_url):
    return {
        "id": sub_num.lower(),
        "submissionNumber": sub_num,
        "deviceName": device_name or "TODO: device name from FDA summary",
        "manufacturer": manufacturer or "TODO: manufacturer from FDA summary",
        "specialty": specialty or "TODO: specialty",
        "pathway": pathway,
        "decisionDate": decision_date or "1970-01-01",
        "summaryUrl": summary_url,
        "fdaListingUrl": FDA_LIST,
        "indications": (
            f"TODO: transcribe the cleared/approved Indications for Use from the {sub_num} "
            "FDA summary PDF; do not paraphrase from marketing material."
        ),
        "studyDesign": {
            "design": f"TODO: transcribe study design from the {sub_num} FDA summary PDF.",
            "cohort": f"TODO: transcribe cohort from the {sub_num} FDA summary PDF.",
            "referenceStandard": f"TODO: transcribe reference standard from the {sub_num} FDA summary PDF.",
            "sampleSize": None,
        },
        "statisticalMethods": [
            {
                "slug": "roc-auc",
                "name": "ROC / AUC",
                "description": "TODO: replace with the statistical methods actually reported in the FDA summary.",
                "formula": "\\mathrm{AUC}=P(S_{+} > S_{-})",
            }
        ],
        "performance": [],
        "deepDives": [],
        "reproducibilityChecklist": [
            f"TODO: complete after transcribing the {sub_num} FDA summary PDF."
        ],
        "missingDataAudit": [
            f"Skeleton generated from openFDA metadata for {sub_num}: no sample sizes, "
            "performance estimates, or 95% CIs have been transcribed from the FDA summary PDF yet."
        ],
        "guidance": [DIAGNOSTIC_GUIDANCE],
    }


def skeleton_510k(record):
    k = str(record.get("k_number", "")).upper()
    return _make_skeleton(
        sub_num=k,
        device_name=record.get("device_name"),
        manufacturer=record.get("applicant"),
        specialty=record.get("advisory_committee_description"),
        pathway="510(k)",
        decision_date=record.get("decision_date"),
        summary_url="https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfPMN/pmn.cfm",
    )


def skeleton_pma(record):
    p = str(record.get("pma_number", "")).upper()
    return _make_skeleton(
        sub_num=p,
        device_name=record.get("trade_name") or record.get("generic_name"),
        manufacturer=record.get("applicant"),
        specialty=record.get("advisory_committee_description"),
        pathway="PMA",
        decision_date=record.get("decision_date"),
        summary_url="https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfPMA/pma.cfm",
    )


def upsert_submission(data, entry, force=False):
    existing_ids = {d["id"] for d in data["submissions"]}
    if entry["id"] in existing_ids and not force:
        raise ValueError(f"{entry['id']} already exists; pass --force to replace it.")
    data["submissions"] = [
        d for d in data["submissions"] if d["id"] != entry["id"]
    ] + [entry]
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--openfda-510k", metavar="K_NUMBER")
    ap.add_argument("--openfda-pma", metavar="PMA_NUMBER")
    ap.add_argument(
        "--force", action="store_true", help="replace an existing entry with the same id"
    )
    args = ap.parse_args(argv)

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    modified = False

    if args.openfda_510k:
        entry = skeleton_510k(fetch_openfda_510k(args.openfda_510k.upper()))
        upsert_submission(data, entry, force=args.force)
        modified = True
    if args.openfda_pma:
        entry = skeleton_pma(fetch_openfda_pma(args.openfda_pma.upper()))
        upsert_submission(data, entry, force=args.force)
        modified = True

    errors = validate(data)
    if errors:
        print("\n".join(f"ERROR: {e}" for e in errors))
        return 1

    if modified:
        DATA_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print("Updated data/submissions.json with skeleton entry; transcribe FDA PDF before publishing numbers.")

    print(f"OK: {len(data['submissions'])} submissions valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
