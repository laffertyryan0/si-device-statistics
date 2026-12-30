#!/usr/bin/env python3
"""Offline ingestion for FDA AI/SI device metadata (Python stdlib only).

Usage:
  python3 scripts/ingest.py --validate-only
  python3 scripts/ingest.py --openfda-510k K183182 [--force]
  python3 scripts/ingest.py --openfda-pma P200003 [--force]
  python3 scripts/ingest.py --sync-catalog [--enrich-openfda] [--limit N] [--dry-run]
  python3 scripts/ingest.py --catalog-file path/to/fda_list.xlsx [--enrich-openfda] [--dry-run]
  python3 scripts/ingest.py --catalog-url https://... [--enrich-openfda] [--dry-run]
  OPENFDA_API_KEY=... python3 scripts/ingest.py --openfda-510k K183182

Fetched FDA catalog and openFDA records are normalized into schema-valid
*skeleton* study guides whose sampleSize is null, performance is empty, and
missingDataAudit explicitly states that nothing has been transcribed from the
FDA summary PDF yet. Optional OPENFDA_API_KEY is read from the environment
only and is never written to disk, logged in errors, or bundled into static assets.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fda_catalog  # noqa: E402
from validate_data import DATE_RE, PATHWAYS, validate  # noqa: E402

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
FALLBACK_URLS = {
    "510(k)": "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpmn/pmn.cfm",
    "De Novo": "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpmn/denovo.cfm",
    "PMA": "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpma/pma.cfm",
}


def _openfda_get(endpoint, search_expr):
    endpoint_url = f"https://api.fda.gov/device/{endpoint}.json"
    url = fda_catalog.build_openfda_url(endpoint_url, search_expr, limit=1)
    req = urllib.request.Request(url, headers={"User-Agent": fda_catalog.USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            results = json.load(resp).get("results") or []
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"HTTP {exc.code} fetching {fda_catalog.redact_api_key(url)}: {exc.reason}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Network error fetching {fda_catalog.redact_api_key(url)}: {exc.reason}"
        ) from exc
    if not results:
        raise ValueError(f"No openFDA {endpoint} record found for {search_expr}")
    return results[0]


def fetch_openfda_510k(k_number):
    num = fda_catalog.normalize_submission_number(k_number)
    return _openfda_get("510k", f"k_number:{num}")


def fetch_openfda_pma(pma_number):
    base_num = fda_catalog.normalize_submission_number(pma_number).split("S", 1)[0]
    return _openfda_get("pma", f"pma_number:{base_num}")


def _resolve_decision_date(raw_date):
    normalized = fda_catalog.normalize_date(raw_date)
    if DATE_RE.fullmatch(normalized):
        return normalized, False
    return "1970-01-01", True


def _resolve_summary_url(sub_num, pathway):
    urls = fda_catalog.build_source_urls(sub_num, pathway)
    return urls.get("cdrhPage") or FALLBACK_URLS.get(pathway, FDA_LIST)


def _make_skeleton(
    sub_num,
    device_name,
    manufacturer,
    specialty,
    pathway,
    decision_date,
    summary_url,
    source_label="openFDA metadata",
):
    norm_sub = fda_catalog.normalize_submission_number(sub_num)
    resolved_date, date_is_placeholder = _resolve_decision_date(decision_date)
    audit = [
        f"Skeleton generated from {source_label} for {norm_sub}: no sample sizes, "
        "performance estimates, or 95% CIs have been transcribed from the FDA summary PDF yet."
    ]
    if date_is_placeholder:
        audit.append(
            "Decision date was missing or unparseable in the source metadata; "
            "placeholder 1970-01-01 used until verified against the FDA summary PDF."
        )
    return {
        "id": norm_sub.lower(),
        "submissionNumber": norm_sub,
        "deviceName": device_name or "TODO: device name from FDA summary",
        "manufacturer": manufacturer or "TODO: manufacturer from FDA summary",
        "specialty": specialty or "TODO: specialty",
        "pathway": pathway,
        "decisionDate": resolved_date,
        "summaryUrl": summary_url,
        "fdaListingUrl": FDA_LIST,
        "indications": (
            f"TODO: transcribe the cleared/approved Indications for Use from the {norm_sub} "
            "FDA summary PDF; do not paraphrase from marketing material."
        ),
        "studyDesign": {
            "design": f"TODO: transcribe study design from the {norm_sub} FDA summary PDF.",
            "cohort": f"TODO: transcribe cohort from the {norm_sub} FDA summary PDF.",
            "referenceStandard": f"TODO: transcribe reference standard from the {norm_sub} FDA summary PDF.",
            "sampleSize": None,
        },
        "statisticalMethods": [
            {
                "slug": "pending-pdf-review",
                "name": "Pending FDA PDF review",
                "description": (
                    f"Statistical methods have not yet been transcribed from the {norm_sub} "
                    "FDA summary PDF."
                ),
            }
        ],
        "performance": [],
        "deepDives": [],
        "reproducibilityChecklist": [
            f"TODO: complete after transcribing the {norm_sub} FDA summary PDF."
        ],
        "missingDataAudit": audit,
        "guidance": [DIAGNOSTIC_GUIDANCE],
    }


def skeleton_510k(record, source_label="openFDA metadata"):
    k = fda_catalog.normalize_submission_number(record.get("k_number", ""))
    return _make_skeleton(
        sub_num=k,
        device_name=record.get("device_name"),
        manufacturer=record.get("applicant"),
        specialty=record.get("advisory_committee_description"),
        pathway="510(k)",
        decision_date=record.get("decision_date"),
        summary_url=_resolve_summary_url(k, "510(k)"),
        source_label=source_label,
    )


def skeleton_pma(record, source_label="openFDA metadata"):
    p = fda_catalog.normalize_submission_number(record.get("pma_number", ""))
    return _make_skeleton(
        sub_num=p,
        device_name=record.get("trade_name") or record.get("generic_name"),
        manufacturer=record.get("applicant"),
        specialty=record.get("advisory_committee_description"),
        pathway="PMA",
        decision_date=record.get("decision_date"),
        summary_url=_resolve_summary_url(p, "PMA"),
        source_label=source_label,
    )


def skeleton_denovo(record, source_label="FDA AI-enabled device catalog"):
    den = fda_catalog.normalize_submission_number(
        record.get("denovo_number") or record.get("submissionNumber") or ""
    )
    return _make_skeleton(
        sub_num=den,
        device_name=record.get("device_name") or record.get("deviceName"),
        manufacturer=record.get("applicant") or record.get("manufacturer"),
        specialty=(
            record.get("advisory_committee_description") or record.get("specialty")
        ),
        pathway="De Novo",
        decision_date=record.get("decision_date") or record.get("decisionDate"),
        summary_url=_resolve_summary_url(den, "De Novo"),
        source_label=source_label,
    )


def skeleton_from_catalog_entry(entry, openfda_record=None, enrichment_note=""):
    sub_num = fda_catalog.normalize_submission_number(entry.get("submissionNumber"))
    if not fda_catalog.is_valid_submission_number(sub_num):
        raise ValueError(f"Invalid submission number: {entry.get('submissionNumber')!r}")
    pathway = fda_catalog.infer_pathway(sub_num, str(entry.get("pathway", "")))
    if pathway not in PATHWAYS:
        raise ValueError(f"Unsupported pathway {pathway!r} for {sub_num}")

    source_desc = "FDA AI-enabled device catalog"
    if openfda_record:
        source_desc = "FDA AI-enabled device catalog + openFDA metadata"
    elif entry.get("source"):
        source_desc = f"FDA AI-enabled device catalog ({entry['source']})"

    if pathway == "510(k)":
        skeleton = skeleton_510k(
            {
                "k_number": sub_num,
                "device_name": (openfda_record or {}).get("device_name")
                or entry.get("deviceName"),
                "applicant": (openfda_record or {}).get("applicant")
                or entry.get("manufacturer"),
                "advisory_committee_description": (
                    (openfda_record or {}).get("advisory_committee_description")
                    or entry.get("specialty")
                ),
                "decision_date": (openfda_record or {}).get("decision_date")
                or entry.get("decisionDate"),
            },
            source_label=source_desc,
        )
    elif pathway == "PMA":
        skeleton = skeleton_pma(
            {
                "pma_number": sub_num,
                "trade_name": (
                    (openfda_record or {}).get("trade_name")
                    or (openfda_record or {}).get("generic_name")
                    or entry.get("deviceName")
                ),
                "applicant": (openfda_record or {}).get("applicant")
                or entry.get("manufacturer"),
                "advisory_committee_description": (
                    (openfda_record or {}).get("advisory_committee_description")
                    or entry.get("specialty")
                ),
                "decision_date": (openfda_record or {}).get("decision_date")
                or entry.get("decisionDate"),
            },
            source_label=source_desc,
        )
    else:
        skeleton = skeleton_denovo(entry, source_label=source_desc)

    if enrichment_note:
        skeleton["missingDataAudit"].append(fda_catalog.redact_api_key(enrichment_note))
    return skeleton


def _existing_submission_keys(data):
    keys = set()
    for d in data.get("submissions", []):
        if d.get("id"):
            keys.add(fda_catalog.normalize_submission_number(d["id"]))
        if d.get("submissionNumber"):
            keys.add(fda_catalog.normalize_submission_number(d["submissionNumber"]))
    return keys


def _matches_entry(existing, entry):
    entry_id = str(entry.get("id", "")).strip().lower()
    entry_sub = fda_catalog.normalize_submission_number(entry.get("submissionNumber"))
    existing_id = str(existing.get("id", "")).strip().lower()
    existing_sub = fda_catalog.normalize_submission_number(existing.get("submissionNumber"))
    return bool(
        (entry_id and existing_id == entry_id)
        or (entry_sub and existing_sub == entry_sub)
    )


def upsert_submission(data, entry, force=False):
    matches = [d for d in data["submissions"] if _matches_entry(d, entry)]
    if matches and not force:
        label = matches[0].get("id") or entry["id"]
        raise ValueError(f"{label} already exists; pass --force to replace it.")
    data["submissions"] = [
        d for d in data["submissions"] if not _matches_entry(d, entry)
    ] + [entry]
    return data


def fetch_catalog_entries(url=fda_catalog.DEFAULT_FDA_LIST_PAGE, discover=True):
    raw, content_type = fda_catalog.fetch_url_bytes(url)
    is_html = "html" in content_type.lower() or raw.lstrip()[:20].lower().startswith(
        (b"<!doctype html", b"<html")
    )
    if is_html:
        if not discover:
            raise RuntimeError(
                f"URL returned HTML ({fda_catalog.redact_api_key(url)}); "
                "enable discovery or pass a direct catalog download URL."
            )
        links = fda_catalog.extract_download_links(
            raw.decode("utf-8-sig", errors="replace"), base_url=url
        )
        for download_url in links:
            try:
                dl_raw, _ = fda_catalog.fetch_url_bytes(download_url)
                entries = fda_catalog.parse_catalog_bytes(
                    dl_raw, source=download_url, filename=download_url
                )
                if entries:
                    return entries
            except (OSError, ValueError, RuntimeError):
                continue

        table_entries = fda_catalog.parse_catalog_bytes(
            raw, source=url, filename="page.html"
        )
        if table_entries:
            return table_entries
        raise RuntimeError(
            "No downloadable catalog links or parseable device table found on "
            f"{fda_catalog.redact_api_key(url)}"
        )
    return fda_catalog.parse_catalog_bytes(raw, source=url, filename=url)


def sync_catalog_into_data(
    data,
    catalog_entries,
    enrich_openfda=False,
    limit=None,
    force=False,
    fetch_510k=fetch_openfda_510k,
    fetch_pma=fetch_openfda_pma,
):
    existing_keys = _existing_submission_keys(data)
    new_entries, already_existing = fda_catalog.diff_catalog(
        catalog_entries, existing_keys
    )
    candidates = catalog_entries if force else new_entries
    targets = candidates if limit is None else candidates[: max(0, limit)]

    stats = {
        "catalogTotal": len(catalog_entries),
        "alreadyPresent": len(already_existing),
        "added": 0,
        "updated": 0,
        "skipped": [],
        "enriched": 0,
        "enrichmentErrors": [],
        "remainingNew": 0 if force else max(0, len(new_entries) - len(targets)),
    }

    for entry in targets:
        sub_num = fda_catalog.normalize_submission_number(entry.get("submissionNumber"))
        pathway = fda_catalog.infer_pathway(sub_num, str(entry.get("pathway", "")))
        if not fda_catalog.is_valid_submission_number(sub_num) or pathway not in PATHWAYS:
            stats["skipped"].append(sub_num or repr(entry.get("submissionNumber")))
            continue

        openfda_record = None
        enrichment_note = ""
        if enrich_openfda and pathway in ("510(k)", "PMA"):
            try:
                openfda_record = (
                    fetch_510k(sub_num) if pathway == "510(k)" else fetch_pma(sub_num)
                )
                stats["enriched"] += 1
            except (OSError, ValueError, RuntimeError) as exc:
                safe_msg = fda_catalog.redact_api_key(str(exc))
                stats["enrichmentErrors"].append(f"{sub_num}: {safe_msg}")
                enrichment_note = (
                    f"openFDA enrichment skipped/failed for {sub_num} ({safe_msg}); "
                    "entry uses FDA catalog metadata only."
                )

        skeleton = skeleton_from_catalog_entry(
            entry, openfda_record=openfda_record, enrichment_note=enrichment_note
        )
        existed = any(_matches_entry(d, skeleton) for d in data["submissions"])
        upsert_submission(data, skeleton, force=force)
        if existed:
            stats["updated"] += 1
        else:
            stats["added"] += 1

    return data, stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--openfda-510k", metavar="K_NUMBER")
    ap.add_argument("--openfda-pma", metavar="PMA_NUMBER")
    ap.add_argument(
        "--sync-catalog",
        action="store_true",
        help="fetch the default FDA AI-enabled medical devices list and upsert skeletons",
    )
    ap.add_argument(
        "--catalog-file",
        type=Path,
        metavar="PATH",
        help="parse a local FDA catalog file (.xlsx/.csv/.tsv/.xml/.json) and upsert skeletons",
    )
    ap.add_argument(
        "--catalog-url",
        metavar="URL",
        help="fetch a remote FDA catalog file or HTML index page and upsert skeletons",
    )
    ap.add_argument(
        "--enrich-openfda",
        action="store_true",
        help="when syncing a catalog, enrich 510(k) and PMA entries via openFDA",
    )
    ap.add_argument(
        "--limit",
        type=int,
        help="maximum number of catalog entries to ingest in this run",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="validate and report changes without writing data/submissions.json",
    )
    ap.add_argument(
        "--data-path",
        type=Path,
        default=DATA_PATH,
        help="path to submissions JSON file (default: data/submissions.json)",
    )
    ap.add_argument(
        "--force", action="store_true", help="replace existing entries with the same id or submission number"
    )
    args = ap.parse_args(argv)

    data = json.loads(args.data_path.read_text(encoding="utf-8"))
    modified = False

    try:
        if args.openfda_510k:
            entry = skeleton_510k(fetch_openfda_510k(args.openfda_510k.upper()))
            upsert_submission(data, entry, force=args.force)
            modified = True
        if args.openfda_pma:
            entry = skeleton_pma(fetch_openfda_pma(args.openfda_pma.upper()))
            upsert_submission(data, entry, force=args.force)
            modified = True

        catalog_entries = None
        if args.catalog_file is not None:
            catalog_entries = fda_catalog.parse_catalog_file(args.catalog_file)
        elif args.catalog_url:
            catalog_entries = fetch_catalog_entries(args.catalog_url, discover=True)
        elif args.sync_catalog:
            catalog_entries = fetch_catalog_entries(
                fda_catalog.DEFAULT_FDA_LIST_PAGE, discover=True
            )

        if catalog_entries is not None:
            data, stats = sync_catalog_into_data(
                data,
                catalog_entries,
                enrich_openfda=args.enrich_openfda,
                limit=args.limit,
                force=args.force,
            )
            modified = modified or bool(stats["added"] or stats["updated"])
            print(
                "Catalog sync: "
                f"{stats['catalogTotal']} total, {stats['alreadyPresent']} already present, "
                f"{stats['added']} added, {stats['updated']} updated, "
                f"{len(stats['skipped'])} skipped, {stats['enriched']} enriched, "
                f"{len(stats['enrichmentErrors'])} enrichment errors, "
                f"{stats['remainingNew']} remaining new."
            )
            for err in stats["enrichmentErrors"]:
                print(f"WARN: {err}", file=sys.stderr)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {fda_catalog.redact_api_key(str(exc))}", file=sys.stderr)
        return 1

    errors = validate(data)
    if errors:
        print("\n".join(f"ERROR: {e}" for e in errors))
        return 1

    if modified and not args.dry_run:
        args.data_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(
            f"Updated {args.data_path} with skeleton entries; transcribe FDA PDFs before publishing numbers."
        )
    elif modified and args.dry_run:
        print("Dry run: no files written.")

    print(f"OK: {len(data['submissions'])} submissions valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
