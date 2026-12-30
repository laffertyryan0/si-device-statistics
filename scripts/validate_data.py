#!/usr/bin/env python3
"""Validate data/submissions.json against the study-guide schema.

Stdlib only. Grounding rules enforced:
- required fields present; pathways, dates, submission numbers, and https URLs valid;
- a null sampleSize requires at least one missingDataAudit entry;
- a performance estimate omitting its CI must explicitly note that the CI is not transcribed;
- no secret/API key patterns anywhere in the published JSON.

Run: python3 scripts/validate_data.py [path]
"""
import json
import re
import sys
from pathlib import Path

PATHWAYS = {"510(k)", "De Novo", "PMA"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SUBMISSION_RE = re.compile(r"^(K|DEN|P)\d{4,7}(S\d{1,4})?$")
SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9]{16,}|api[_-]?key\s*[:=]\s*(?!REDACTED\b)\S+)", re.I
)
REQUIRED = [
    "id",
    "submissionNumber",
    "deviceName",
    "manufacturer",
    "specialty",
    "pathway",
    "decisionDate",
    "summaryUrl",
    "fdaListingUrl",
    "indications",
    "studyDesign",
    "statisticalMethods",
    "performance",
    "deepDives",
    "reproducibilityChecklist",
    "missingDataAudit",
    "guidance",
]


def validate(data):
    errors = []
    subs = data.get("submissions")
    if not isinstance(subs, list) or not subs:
        return ["'submissions' must be a non-empty list"]

    seen = set()
    for i, d in enumerate(subs):
        where = d.get("id", f"index {i}")
        for field in REQUIRED:
            if field not in d:
                errors.append(f"{where}: missing field '{field}'")

        sub_id = d.get("id")
        if sub_id in seen:
            errors.append(f"{where}: duplicate id")
        seen.add(sub_id)

        if d.get("pathway") not in PATHWAYS:
            errors.append(f"{where}: pathway must be one of {sorted(PATHWAYS)}")
        if not DATE_RE.match(str(d.get("decisionDate", ""))):
            errors.append(f"{where}: decisionDate must be YYYY-MM-DD")
        if not SUBMISSION_RE.match(str(d.get("submissionNumber", ""))):
            errors.append(
                f"{where}: submissionNumber must look like K123456, DEN123456, P123456, or P123456S001"
            )
        for field in ("summaryUrl", "fdaListingUrl"):
            if not str(d.get(field, "")).startswith("https://"):
                errors.append(f"{where}: {field} must be an https URL")

        design = d.get("studyDesign") or {}
        for field in ("design", "cohort", "referenceStandard"):
            if not design.get(field):
                errors.append(f"{where}: studyDesign.{field} is required")
        if design.get("sampleSize") is None and not d.get("missingDataAudit"):
            errors.append(
                f"{where}: null sampleSize requires at least one missingDataAudit entry"
            )

        methods = d.get("statisticalMethods") or []
        if not methods:
            errors.append(f"{where}: at least one statistical method is required")
        for m in methods:
            if not m.get("slug") or not m.get("name") or not m.get("description"):
                errors.append(f"{where}: each method needs slug, name, and description")

        for p in d.get("performance") or []:
            if (
                p.get("estimate") is not None
                and p.get("ci") is None
                and "not" not in str(p.get("note", "")).lower()
            ):
                errors.append(
                    f"{where}: estimate without CI must explicitly note that the CI is not transcribed"
                )

        for v in d.get("deepDives") or []:
            repl = v.get("replication") or {}
            if (
                not v.get("title")
                or not v.get("assumptions")
                or not repl.get("r")
                or not repl.get("python")
            ):
                errors.append(
                    f"{where}: each deep dive needs title, assumptions, and R + Python replication notes"
                )

        for g in d.get("guidance") or []:
            if not str(g.get("url", "")).startswith("https://"):
                errors.append(f"{where}: guidance URLs must be https")

    if SECRET_RE.search(json.dumps(data)):
        errors.append("data appears to contain a secret/API key; never commit secrets")

    return errors


def main(argv):
    path = (
        Path(argv[1])
        if len(argv) > 1
        else Path(__file__).parent.parent / "data" / "submissions.json"
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    errors = validate(data)
    if errors:
        print("\n".join(f"ERROR: {e}" for e in errors))
        return 1
    print(f"OK: {len(data['submissions'])} submissions valid in {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
