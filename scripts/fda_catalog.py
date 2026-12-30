#!/usr/bin/env python3
"""Stdlib-only FDA AI-enabled medical devices catalog discovery and parsing.

Supports:
- discovering downloadable dataset links from the FDA AI-enabled medical
  devices page (including Drupal /media/<id>/download URLs);
- parsing .xlsx (pure stdlib zipfile + ElementTree), .csv, .tsv, .json, .xml,
  and embedded HTML <table> fallbacks;
- normalizing submission numbers, pathways, decision dates, and CDRH URLs;
- building openFDA URLs with optional env-only OPENFDA_API_KEY and redacting
  secrets from logs/errors/audit notes;
- diffing catalog entries against existing submissions for incremental sync.
"""
import csv
import datetime
import html.parser
import io
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

USER_AGENT = (
    "Mozilla/5.0 (compatible; FDA-AI-Device-Validation-Atlas/1.0; "
    "+https://www.fda.gov/medical-devices/software-medical-device-samd/"
    "artificial-intelligence-enabled-medical-devices)"
)
DEFAULT_FDA_LIST_PAGE = (
    "https://www.fda.gov/medical-devices/software-medical-device-samd/"
    "artificial-intelligence-enabled-medical-devices"
)
SUBMISSION_RE = re.compile(r"^(K|DEN|P)\d{4,7}(S\d{1,4})?$")
_API_KEY_PARAM_RE = re.compile(r"(api[_-]?key\s*[:=]\s*)([^\s&'\"`,;)}\]]+)", re.I)
_SK_TOKEN_RE = re.compile(r"\bsk-[A-Za-z0-9]{16,}\b")

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y%m%d",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%Y/%m/%d",
    "%m/%d/%y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
    "%d-%b-%Y",
    "%d-%b-%y",
)

_FIELD_ALIASES = {
    "submissionNumber": {
        "submission number",
        "submission_number",
        "submissionnumber",
        "submission #",
        "submission no",
        "submission id",
        "submission",
        "k_number",
        "k number",
        "pma_number",
        "pma number",
        "denovo_number",
        "denovo number",
        "510(k) number",
        "document number",
        "fda submission number",
    },
    "deviceName": {
        "device",
        "device name",
        "device_name",
        "devicename",
        "model",
        "trade name",
        "trade_name",
        "product name",
        "device / model",
        "device/model",
        "name",
    },
    "manufacturer": {
        "company",
        "manufacturer",
        "applicant",
        "sponsor",
        "company name",
        "firm",
        "organization",
    },
    "specialty": {
        "panel (lead)",
        "panel(lead)",
        "lead panel",
        "panel",
        "specialty",
        "medical specialty",
        "advisory_committee_description",
        "advisory committee",
        "review panel",
    },
    "decisionDate": {
        "date of final decision",
        "final decision date",
        "decision date",
        "decision_date",
        "decisiondate",
        "date of decision",
        "authorization date",
        "date",
    },
    "pathway": {
        "submission type",
        "pathway",
        "regulatory pathway",
        "review track",
        "type",
    },
}


def redact_api_key(text):
    if text is None:
        return ""
    cleaned = _API_KEY_PARAM_RE.sub(r"\1REDACTED", str(text))
    cleaned = _SK_TOKEN_RE.sub("sk-REDACTED", cleaned)
    return cleaned


def build_openfda_url(endpoint_url, search_expr, limit=1):
    params = {"search": str(search_expr), "limit": str(limit)}
    api_key = os.environ.get("OPENFDA_API_KEY", "").strip()
    if api_key:
        params["api_key"] = api_key
    sep = "&" if "?" in endpoint_url else "?"
    return f"{endpoint_url}{sep}{urllib.parse.urlencode(params)}"


def normalize_submission_number(raw):
    if raw is None:
        return ""
    s = str(raw).strip().upper()
    if not s:
        return ""
    s = re.sub(r"[\s/-]+(S\d{1,4})$", r"\1", s)
    s = re.sub(r"\s+", "", s)
    return s


def is_valid_submission_number(raw):
    return bool(SUBMISSION_RE.fullmatch(normalize_submission_number(raw)))


def infer_pathway(sub_num, raw_pathway=""):
    norm = normalize_submission_number(sub_num)
    if norm.startswith("DEN"):
        return "De Novo"
    if norm.startswith("K") and len(norm) > 1 and norm[1].isdigit():
        return "510(k)"
    if norm.startswith("P") and len(norm) > 1 and norm[1].isdigit():
        return "PMA"
    low = str(raw_pathway or "").strip().lower()
    if "510" in low:
        return "510(k)"
    if "de novo" in low or "denovo" in low:
        return "De Novo"
    if "pma" in low or "premarket approval" in low:
        return "PMA"
    return str(raw_pathway or "").strip()


def normalize_date(raw_date, date1904=False):
    if raw_date is None:
        return ""
    if isinstance(raw_date, (datetime.datetime, datetime.date)):
        return raw_date.strftime("%Y-%m-%d")
    s = str(raw_date).strip()
    if not s:
        return ""

    iso_match = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[T\s].*)?$", s)
    if iso_match:
        try:
            return datetime.datetime.strptime(
                iso_match.group(1), "%Y-%m-%d"
            ).strftime("%Y-%m-%d")
        except ValueError:
            return ""

    if re.fullmatch(r"\d{5}(?:\.\d+)?", s):
        serial = int(float(s))
        if 20000 <= serial <= 80000:
            epoch = (
                datetime.date(1904, 1, 1)
                if date1904
                else datetime.date(1899, 12, 30)
            )
            return (epoch + datetime.timedelta(days=serial)).strftime("%Y-%m-%d")

    for fmt in _DATE_FORMATS:
        try:
            return datetime.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return ""


def build_source_urls(sub_num, pathway=""):
    norm = normalize_submission_number(sub_num)
    resolved = infer_pathway(norm, pathway)
    urls = {"fdaList": DEFAULT_FDA_LIST_PAGE}
    if not norm:
        return urls

    if resolved == "510(k)":
        urls["cdrhPage"] = (
            f"https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpmn/pmn.cfm?ID={norm}"
        )
        if len(norm) >= 3 and norm[1:3].isdigit():
            yy = int(norm[1:3])
            pdf_dir = f"pdf{yy}" if yy >= 2 else "pdf"
            urls["summaryPdfGuess"] = (
                f"https://www.accessdata.fda.gov/cdrh_docs/{pdf_dir}/{norm}.pdf"
            )
    elif resolved == "PMA":
        urls["cdrhPage"] = (
            f"https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpma/pma.cfm?id={norm}"
        )
    elif resolved == "De Novo":
        urls["cdrhPage"] = (
            f"https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpmn/denovo.cfm?ID={norm}"
        )
        urls["summaryPdfGuess"] = (
            f"https://www.accessdata.fda.gov/cdrh_docs/reviews/{norm}.pdf"
        )
    return urls


def fetch_url_bytes(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return resp.read(), str(resp.headers.get("Content-Type", ""))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"HTTP {exc.code} fetching {redact_api_key(url)}: {exc.reason}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Network error fetching {redact_api_key(url)}: {exc.reason}"
        ) from exc


class _LinkExtractor(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self._href = None
        self._meta = ""
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        attr_map = dict(attrs)
        href = (attr_map.get("href") or "").strip()
        if href:
            self._href = href
            self._meta = " ".join(
                filter(
                    None,
                    [attr_map.get("title"), attr_map.get("aria-label")],
                )
            )
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            label = " ".join("".join(self._text).split())
            self.links.append((self._href, f"{label} {self._meta}".strip()))
            self._href = None
            self._meta = ""
            self._text = []


def extract_download_links(html_text, base_url=DEFAULT_FDA_LIST_PAGE):
    parser = _LinkExtractor()
    parser.feed(html_text or "")

    scored = []
    seen = set()
    for href, label in parser.links:
        if href.startswith(("#", "mailto:", "javascript:")):
            continue
        full_url = urllib.parse.urljoin(base_url, href)
        if full_url in seen:
            continue
        path_low = urllib.parse.urlsplit(full_url).path.lower()
        label_low = label.lower()

        if path_low.endswith(".pdf") or (
            "pdf" in label_low
            and not any(
                ext in path_low or ext in label_low
                for ext in (".xlsx", "xlsx", "excel", ".csv", "csv", ".xml", ".json")
            )
        ):
            continue

        score = 0
        if path_low.endswith(".xlsx"):
            score = 100
        elif path_low.endswith(".csv"):
            score = 90
        elif path_low.endswith(".tsv"):
            score = 85
        elif path_low.endswith(".json"):
            score = 80
        elif path_low.endswith(".xml"):
            score = 75
        elif "/media/" in path_low and "/download" in path_low:
            if any(k in label_low for k in ("xlsx", "excel", "spreadsheet")):
                score = 95
            elif "csv" in label_low:
                score = 88
            elif any(k in label_low for k in ("xml", "json")):
                score = 74
            elif any(
                k in label_low
                for k in ("download", "list", "device", "dataset", "ai", "ml")
            ):
                score = 65
        elif any(k in label_low for k in ("download excel", "download csv", "xlsx")):
            score = 70

        if score > 0:
            if any(
                k in label_low or k in path_low
                for k in ("ai", "artificial", "device", "list", "ml")
            ):
                score += 5
            seen.add(full_url)
            scored.append((score, len(scored), full_url))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [url for _, _, url in scored]


def _local_tag(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _norm_header(header):
    return re.sub(r"\s+", " ", str(header or "")).strip().lower()


def _match_field(header):
    norm = _norm_header(header)
    for field, aliases in _FIELD_ALIASES.items():
        if norm in aliases:
            return field
    return None


def _col_to_index(cell_ref):
    match = re.match(r"^([A-Za-z]+)", str(cell_ref or ""))
    if not match:
        return None
    col = 0
    for ch in match.group(1).upper():
        col = col * 26 + (ord(ch) - ord("A") + 1)
    return col - 1


def _rows_to_dicts(matrix):
    if not matrix:
        return []
    header_idx = None
    best_matches = 0
    for idx, row in enumerate(matrix[:25]):
        matched = {_match_field(cell) for cell in row if _match_field(cell)}
        if "submissionNumber" in matched and len(matched) > best_matches:
            best_matches = len(matched)
            header_idx = idx
            if len(matched) >= 3:
                break
    if header_idx is None:
        header_idx = 0

    headers = [str(cell or "").strip() for cell in matrix[header_idx]]
    records = []
    for row in matrix[header_idx + 1 :]:
        if not any(str(c or "").strip() for c in row):
            continue
        rec = {}
        for i, h in enumerate(headers):
            if not h:
                continue
            rec[h] = row[i] if i < len(row) else ""
        records.append(rec)
    return records


def _normalize_records(records, source="", date1904=False):
    normalized = []
    by_sub = {}
    for rec in records:
        if not isinstance(rec, dict):
            continue
        mapped = {}
        for k, v in rec.items():
            field = _match_field(k)
            if field and not mapped.get(field):
                val = str(v).strip() if v is not None else ""
                if val:
                    mapped[field] = val

        sub_num = normalize_submission_number(mapped.get("submissionNumber", ""))
        if not sub_num:
            continue

        entry = {
            "submissionNumber": sub_num,
            "pathway": infer_pathway(sub_num, mapped.get("pathway", "")),
            "deviceName": mapped.get("deviceName", ""),
            "manufacturer": mapped.get("manufacturer", ""),
            "specialty": mapped.get("specialty", ""),
            "decisionDate": normalize_date(
                mapped.get("decisionDate", ""), date1904=date1904
            ),
            "source": source,
        }
        if sub_num in by_sub:
            existing = by_sub[sub_num]
            for field in (
                "pathway",
                "deviceName",
                "manufacturer",
                "specialty",
                "decisionDate",
            ):
                if not existing.get(field) and entry.get(field):
                    existing[field] = entry[field]
        else:
            by_sub[sub_num] = entry
            normalized.append(entry)
    return normalized


def _parse_xlsx_bytes(raw, source=""):
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = set(zf.namelist())
        shared_strings = []
        if "xl/sharedStrings.xml" in names:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root:
                if _local_tag(si.tag) != "si":
                    continue
                text = "".join(
                    el.text or "" for el in si.iter() if _local_tag(el.tag) == "t"
                )
                shared_strings.append(text)

        date1904 = False
        sheet_path = None
        if "xl/workbook.xml" in names:
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            first_rid = None
            for el in wb_root.iter():
                tag = _local_tag(el.tag)
                if tag == "workbookPr" and el.attrib.get("date1904") in ("1", "true"):
                    date1904 = True
                elif tag == "sheet" and first_rid is None:
                    for ak, av in el.attrib.items():
                        if ak == "id" or ak.endswith("}id"):
                            first_rid = av
                            break
            if first_rid and "xl/_rels/workbook.xml.rels" in names:
                rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
                for rel in rels_root:
                    if (
                        _local_tag(rel.tag) == "Relationship"
                        and rel.attrib.get("Id") == first_rid
                    ):
                        target = rel.attrib.get("Target", "").lstrip("/")
                        sheet_path = (
                            target if target.startswith("xl/") else f"xl/{target}"
                        )
                        break

        if not sheet_path or sheet_path not in names:
            candidates = sorted(
                n
                for n in names
                if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
            )
            if not candidates:
                raise ValueError("XLSX archive contains no worksheets")
            sheet_path = candidates[0]

        sheet_root = ET.fromstring(zf.read(sheet_path))
        matrix = []
        for row_el in sheet_root.iter():
            if _local_tag(row_el.tag) != "row":
                continue
            row_map = {}
            next_col = 0
            for cell in row_el:
                if _local_tag(cell.tag) != "c":
                    continue
                col_idx = _col_to_index(cell.attrib.get("r"))
                if col_idx is None:
                    col_idx = next_col
                next_col = col_idx + 1

                cell_type = cell.attrib.get("t", "")
                val = ""
                if cell_type == "s":
                    v_el = next((ch for ch in cell if _local_tag(ch.tag) == "v"), None)
                    if v_el is not None and v_el.text is not None:
                        try:
                            val = shared_strings[int(v_el.text.strip())]
                        except (ValueError, IndexError):
                            val = ""
                elif cell_type == "inlineStr":
                    val = "".join(
                        el.text or ""
                        for el in cell.iter()
                        if _local_tag(el.tag) == "t"
                    )
                else:
                    v_el = next((ch for ch in cell if _local_tag(ch.tag) == "v"), None)
                    if v_el is not None and v_el.text is not None:
                        val = v_el.text.strip()
                row_map[col_idx] = val

            if row_map:
                width = max(row_map) + 1
                matrix.append([row_map.get(i, "") for i in range(width)])

    return _normalize_records(_rows_to_dicts(matrix), source=source, date1904=date1904)


def _decode_text(raw):
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace")


def _parse_delimited_bytes(raw, source="", delimiter=None):
    text = _decode_text(raw)
    if delimiter is None:
        sample_lines = [ln for ln in text.splitlines()[:10] if ln.strip()]
        sample = "\n".join(sample_lines)
        delimiter = "\t" if sample.count("\t") > sample.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    matrix = [row for row in reader if any(cell.strip() for cell in row)]
    return _normalize_records(_rows_to_dicts(matrix), source=source)


def _parse_json_bytes(raw, source=""):
    payload = json.loads(_decode_text(raw))
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        records = None
        for key in ("submissions", "devices", "results", "data", "items", "records"):
            if isinstance(payload.get(key), list):
                records = payload[key]
                break
        if records is None:
            records = [payload]
    else:
        records = []
    return _normalize_records(records, source=source)


def _parse_xml_bytes(raw, source=""):
    root = ET.fromstring(_decode_text(raw))
    records = []
    for elem in root.iter():
        children = list(elem)
        if not children and not elem.attrib:
            continue
        rec = dict(elem.attrib)
        has_leaf_child = False
        for child in children:
            if not list(child):
                has_leaf_child = True
                rec[_local_tag(child.tag)] = (child.text or "").strip()
        if (has_leaf_child or elem.attrib) and any(
            _match_field(k) == "submissionNumber" for k in rec
        ):
            records.append(rec)
    return _normalize_records(records, source=source)


class _TableExtractor(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self._table = None
        self._row = None
        self._cell = None

    def handle_starttag(self, tag, attrs):
        low = tag.lower()
        if low == "table":
            self._table = []
        elif low == "tr" and self._table is not None:
            self._row = []
        elif low in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        low = tag.lower()
        if low in ("td", "th") and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif low == "tr" and self._row is not None:
            if any(self._row):
                self._table.append(self._row)
            self._row = None
        elif low == "table" and self._table is not None:
            if self._table:
                self.tables.append(self._table)
            self._table = None


def _parse_html_table_bytes(raw, source=""):
    parser = _TableExtractor()
    parser.feed(_decode_text(raw))
    best = []
    for table in parser.tables:
        parsed = _normalize_records(_rows_to_dicts(table), source=source)
        if len(parsed) > len(best):
            best = parsed
    return best


def parse_catalog_bytes(raw, source="", filename=""):
    if not raw:
        return []
    path_low = urllib.parse.urlsplit(str(filename or source)).path.lower()
    head = raw.lstrip()[:64]
    head_low = head.lower()

    if raw[:4] == b"PK\x03\x04" or path_low.endswith(".xlsx"):
        return _parse_xlsx_bytes(raw, source=source)
    if path_low.endswith(".json") or head.startswith((b"{", b"[")):
        return _parse_json_bytes(raw, source=source)
    if path_low.endswith((".html", ".htm")) or head_low.startswith(
        (b"<!doctype html", b"<html")
    ):
        return _parse_html_table_bytes(raw, source=source)
    if path_low.endswith(".xml") or head_low.startswith((b"<?xml", b"<")):
        if b"<table" in raw.lower() and b"<tr" in raw.lower():
            return _parse_html_table_bytes(raw, source=source)
        return _parse_xml_bytes(raw, source=source)
    if path_low.endswith(".tsv"):
        return _parse_delimited_bytes(raw, source=source, delimiter="\t")
    return _parse_delimited_bytes(raw, source=source)


def parse_catalog_file(path):
    file_path = Path(path)
    return parse_catalog_bytes(
        file_path.read_bytes(), source=file_path.name, filename=str(file_path)
    )


def diff_catalog(catalog_entries, existing_keys):
    norm_existing = {
        normalize_submission_number(k) for k in (existing_keys or []) if k
    }
    new_entries = []
    already_existing = []
    for entry in catalog_entries or []:
        norm = normalize_submission_number(entry.get("submissionNumber"))
        if norm and norm in norm_existing:
            already_existing.append(entry)
        else:
            new_entries.append(entry)
    return new_entries, already_existing
