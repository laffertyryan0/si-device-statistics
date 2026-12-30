"""Stdlib unittest suite (also compatible with pytest).

Run: python3 -m unittest discover -s tests -v
"""
import copy
import importlib.util
import io
import json
import os
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parent.parent


def _load(name, rel_path):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate_data = _load("validate_data", "scripts/validate_data.py")
fda_catalog = _load("fda_catalog", "scripts/fda_catalog.py")
ingest = _load("ingest", "scripts/ingest.py")


def _build_minimal_xlsx_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="AI Devices" sheetId="1" r:id="rId1"/></sheets>'
            "</workbook>",
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet1.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "xl/sharedStrings.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<si><t>FDA AI-Enabled Medical Devices</t></si>"
            "<si><t>Submission Number</t></si>"
            "<si><t>Device</t></si>"
            "<si><t>Company</t></si>"
            "<si><t>Panel (lead)</t></si>"
            "<si><t>Date of Final Decision</t></si>"
            "<si><t>K240999</t></si>"
            "<si><t>NeuroScan AI</t></si>"
            "<si><t>BrainCo</t></si>"
            "<si><t>Radiology</t></si>"
            "<si><t>P230010/S002</t></si>"
            "</sst>",
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<sheetData>"
            '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
            '<row r="2">'
            '<c r="A2" t="s"><v>1</v></c>'
            '<c r="B2" t="s"><v>2</v></c>'
            '<c r="C2" t="s"><v>3</v></c>'
            '<c r="D2" t="s"><v>4</v></c>'
            '<c r="E2" t="s"><v>5</v></c>'
            "</row>"
            '<row r="3">'
            '<c r="A3" t="s"><v>6</v></c>'
            '<c r="B3" t="s"><v>7</v></c>'
            '<c r="C3" t="s"><v>8</v></c>'
            '<c r="D3" t="s"><v>9</v></c>'
            '<c r="E3"><v>45397</v></c>'
            "</row>"
            '<row r="4">'
            '<c r="A4" t="s"><v>10</v></c>'
            '<c r="B4" t="inlineStr"><is><t>CardioPMA</t></is></c>'
            '<c r="C4" t="inlineStr"><is><t>HeartLabs</t></is></c>'
            '<c r="D4" t="inlineStr"><is><t>Cardiovascular</t></is></c>'
            '<c r="E4" t="inlineStr"><is><t>06/01/2024</t></is></c>'
            "</row>"
            "</sheetData></worksheet>",
        )
    return buf.getvalue()


class TestSubmissionsData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(
            (ROOT / "data" / "submissions.json").read_text(encoding="utf-8")
        )
        cls.subs = cls.data["submissions"]

    def test_schema_valid(self):
        self.assertEqual(validate_data.validate(self.data), [])

    def test_seed_covers_all_pathways(self):
        self.assertEqual(
            {d["pathway"] for d in self.subs}, {"510(k)", "De Novo", "PMA"}
        )

    def test_seed_covers_multiple_specialties(self):
        self.assertGreaterEqual(len({d["specialty"] for d in self.subs}), 4)

    def test_every_page_has_deep_dive_audit_and_guidance(self):
        detailed_guides = 0
        for d in self.subs:
            self.assertTrue(d["missingDataAudit"], d["id"])
            self.assertTrue(d["reproducibilityChecklist"], d["id"])
            self.assertTrue(d["guidance"], d["id"])
            is_catalog_skeleton = any(
                m.get("slug") == "pending-pdf-review"
                for m in d.get("statisticalMethods", [])
            )
            if not is_catalog_skeleton:
                self.assertTrue(d["deepDives"], d["id"])
                detailed_guides += 1
        self.assertGreaterEqual(detailed_guides, 7)

    def test_validator_rejects_unflagged_missing_ci(self):
        bad = copy.deepcopy(self.data)
        bad["submissions"][0]["performance"] = [
            {"metric": "AUC", "estimate": "0.95", "ci": None, "note": "high accuracy"}
        ]
        self.assertTrue(validate_data.validate(bad))

    def test_validator_allows_explicitly_flagged_missing_ci(self):
        ok = copy.deepcopy(self.data)
        ok["submissions"][0]["performance"] = [
            {
                "metric": "AUC",
                "estimate": "0.95",
                "ci": None,
                "note": "CI not reported in 510(k) summary — see audit.",
            }
        ]
        self.assertEqual(validate_data.validate(ok), [])

    def test_validator_rejects_null_sample_size_without_audit(self):
        bad = copy.deepcopy(self.data)
        bad["submissions"][0]["studyDesign"]["sampleSize"] = None
        bad["submissions"][0]["missingDataAudit"] = []
        self.assertTrue(validate_data.validate(bad))

    def test_validator_rejects_secret_like_token_and_allows_redacted(self):
        bad = copy.deepcopy(self.data)
        bad["submissions"][0]["indications"] = "api_key=supersecret123456"
        self.assertTrue(validate_data.validate(bad))

        ok = copy.deepcopy(self.data)
        ok["submissions"][0]["missingDataAudit"].append(
            "Fetched https://api.fda.gov/device/pma.json?api_key=REDACTED"
        )
        self.assertEqual(validate_data.validate(ok), [])

    def test_validator_accepts_pma_supplement_and_rejects_invalid_number(self):
        ok = copy.deepcopy(self.data)
        ok["submissions"][0]["submissionNumber"] = "P200003S001"
        self.assertEqual(validate_data.validate(ok), [])

        bad = copy.deepcopy(self.data)
        bad["submissions"][0]["submissionNumber"] = "X123456"
        self.assertTrue(validate_data.validate(bad))

    def test_ingest_skeletons_pass_validation(self):
        s510 = ingest.skeleton_510k(
            {
                "k_number": "K210001",
                "device_name": "Example CADt",
                "applicant": "Example Medical Inc.",
                "advisory_committee_description": "Radiology",
                "decision_date": "2021-05-01",
            }
        )
        spma = ingest.skeleton_pma(
            {
                "pma_number": "P210002",
                "trade_name": "Example PMA AI",
                "applicant": "Example Diagnostics",
                "advisory_committee_description": "Cardiovascular",
                "decision_date": "2022-03-15",
            }
        )
        sden = ingest.skeleton_denovo(
            {
                "denovo_number": "DEN220010",
                "device_name": "Example De Novo AI",
                "applicant": "Example Bio",
                "specialty": "Pathology",
                "decision_date": "",
            }
        )
        for entry in (s510, spma, sden):
            self.assertIsNone(entry["studyDesign"]["sampleSize"])
            self.assertEqual(entry["performance"], [])
            self.assertTrue(entry["missingDataAudit"])
            self.assertEqual(
                entry["statisticalMethods"][0]["slug"], "pending-pdf-review"
            )
        self.assertIn("pmn.cfm?ID=K210001", s510["summaryUrl"])
        self.assertIn("pma.cfm?id=P210002", spma["summaryUrl"])
        self.assertIn("denovo.cfm?ID=DEN220010", sden["summaryUrl"])
        self.assertTrue(any("1970-01-01" in note for note in sden["missingDataAudit"]))
        self.assertEqual(validate_data.validate({"submissions": [s510, spma, sden]}), [])

    def test_upsert_deduplicates_by_submission_number(self):
        data = copy.deepcopy(self.data)
        dup_entry = ingest.skeleton_denovo(
            {
                "denovo_number": "DEN180001",
                "device_name": "IDx-DR",
                "applicant": "IDx",
                "specialty": "Ophthalmology",
                "decision_date": "2018-04-11",
            }
        )
        with self.assertRaises(ValueError):
            ingest.upsert_submission(data, dup_entry, force=False)

        before_len = len(data["submissions"])
        ingest.upsert_submission(data, dup_entry, force=True)
        self.assertEqual(len(data["submissions"]), before_len)
        self.assertFalse(any(d["id"] == "idx-dr" for d in data["submissions"]))
        self.assertTrue(any(d["id"] == "den180001" for d in data["submissions"]))

    def test_sync_catalog_incremental_enrichment_and_fallback(self):
        data = copy.deepcopy(self.data)
        catalog = [
            {
                "submissionNumber": "DEN180001",
                "pathway": "De Novo",
                "deviceName": "IDx-DR",
                "manufacturer": "IDx",
                "specialty": "Ophthalmology",
                "decisionDate": "2018-04-11",
                "source": "test.csv",
            },
            {
                "submissionNumber": "K230001",
                "pathway": "510(k)",
                "deviceName": "Catalog Name",
                "manufacturer": "Catalog Co",
                "specialty": "Radiology",
                "decisionDate": "2023-05-01",
                "source": "test.csv",
            },
            {
                "submissionNumber": "P220005S001",
                "pathway": "PMA",
                "deviceName": "Supplement AI",
                "manufacturer": "SupCo",
                "specialty": "Cardiovascular",
                "decisionDate": "2024-02-02",
                "source": "test.csv",
            },
            {
                "submissionNumber": "DEN230099",
                "pathway": "De Novo",
                "deviceName": "Novel AI",
                "manufacturer": "Novel Inc",
                "specialty": "Neurology",
                "decisionDate": "2023-10-12",
                "source": "test.csv",
            },
            {
                "submissionNumber": "BADID",
                "pathway": "Unknown",
                "deviceName": "Noise",
            },
        ]

        def fake_510k(k_num):
            return {
                "k_number": k_num,
                "device_name": "Enriched Device Name",
                "applicant": "Enriched Co",
                "advisory_committee_description": "Radiology",
                "decision_date": "20230502",
            }

        def failing_pma(_pma_num):
            raise RuntimeError(
                "HTTP 429 fetching https://api.fda.gov/device/pma.json?api_key=TOPSECRET"
            )

        updated, stats = ingest.sync_catalog_into_data(
            data,
            catalog,
            enrich_openfda=True,
            limit=3,
            fetch_510k=fake_510k,
            fetch_pma=failing_pma,
        )
        self.assertEqual(stats["catalogTotal"], 5)
        self.assertEqual(stats["alreadyPresent"], 1)
        self.assertEqual(stats["added"], 3)
        self.assertEqual(stats["updated"], 0)
        self.assertEqual(stats["enriched"], 1)
        self.assertEqual(len(stats["enrichmentErrors"]), 1)
        self.assertNotIn("TOPSECRET", stats["enrichmentErrors"][0])
        self.assertIn("REDACTED", stats["enrichmentErrors"][0])
        self.assertEqual(stats["remainingNew"], 1)

        by_id = {d["id"]: d for d in updated["submissions"]}
        self.assertEqual(by_id["k230001"]["deviceName"], "Enriched Device Name")
        self.assertEqual(by_id["k230001"]["decisionDate"], "2023-05-02")
        self.assertIn("p220005s001", by_id)
        self.assertTrue(
            any("REDACTED" in note for note in by_id["p220005s001"]["missingDataAudit"])
        )
        self.assertIn("den230099", by_id)
        self.assertEqual(validate_data.validate(updated), [])

    def test_openfda_get_redacts_api_key_on_error(self):
        err = urllib.error.HTTPError(
            "https://api.fda.gov/device/510k.json?api_key=secret-xyz",
            429,
            "Too Many Requests",
            hdrs=None,
            fp=io.BytesIO(),
        )
        with mock.patch.dict(os.environ, {"OPENFDA_API_KEY": "secret-xyz"}, clear=False):
            with mock.patch("urllib.request.urlopen", side_effect=err):
                with self.assertRaises(RuntimeError) as ctx:
                    ingest.fetch_openfda_510k("K183182")
        self.assertNotIn("secret-xyz", str(ctx.exception))
        self.assertIn("api_key=REDACTED", str(ctx.exception))

    def test_cli_catalog_file_dry_run_and_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data_path = tmp_path / "submissions.json"
            data_path.write_text(
                json.dumps(self.data, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            catalog_path = tmp_path / "catalog.csv"
            catalog_path.write_text(
                "Submission Number,Device Name,Company,Specialty,Date of Final Decision\n"
                "DEN180001,IDx-DR,IDx,Ophthalmology,2018-04-11\n"
                "K240123,ChestAI,ExampleCorp,Radiology,04/15/2024\n",
                encoding="utf-8",
            )

            rc = ingest.main(
                [
                    "--catalog-file", str(catalog_path),
                    "--data-path", str(data_path),
                    "--dry-run",
                ]
            )
            self.assertEqual(rc, 0)
            after_dry = json.loads(data_path.read_text(encoding="utf-8"))
            self.assertEqual(len(after_dry["submissions"]), len(self.subs))

            rc = ingest.main(
                [
                    "--catalog-file", str(catalog_path),
                    "--data-path", str(data_path),
                ]
            )
            self.assertEqual(rc, 0)
            after_write = json.loads(data_path.read_text(encoding="utf-8"))
            self.assertEqual(len(after_write["submissions"]), len(self.subs) + 1)
            self.assertTrue(
                any(d["submissionNumber"] == "K240123" for d in after_write["submissions"])
            )
            self.assertEqual(validate_data.validate(after_write), [])


class TestFdaCatalogParser(unittest.TestCase):
    def test_parse_xlsx_with_shared_strings_inline_str_and_serial_dates(self):
        raw = _build_minimal_xlsx_bytes()
        entries = fda_catalog.parse_catalog_bytes(
            raw,
            source="https://www.fda.gov/media/178541/download?attachment",
            filename="https://www.fda.gov/media/178541/download?attachment",
        )
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["submissionNumber"], "K240999")
        self.assertEqual(entries[0]["pathway"], "510(k)")
        self.assertEqual(entries[0]["deviceName"], "NeuroScan AI")
        self.assertEqual(entries[0]["decisionDate"], "2024-04-15")
        self.assertEqual(entries[1]["submissionNumber"], "P230010S002")
        self.assertEqual(entries[1]["pathway"], "PMA")
        self.assertEqual(entries[1]["decisionDate"], "2024-06-01")

    def test_extract_download_links_prefers_excel_and_drupal_media(self):
        html = """
        <html><body>
          <a href="/media/111111/download">Guidance Document (PDF)</a>
          <a href="/media/178541/download?attachment">Download AI-Enabled Devices List (Excel / XLSX)</a>
          <a href="/files/ai_devices.csv">CSV export</a>
        </body></html>
        """
        links = fda_catalog.extract_download_links(html)
        self.assertEqual(len(links), 2)
        self.assertIn("/media/178541/download?attachment", links[0])
        self.assertTrue(links[1].endswith("/files/ai_devices.csv"))

    def test_parse_json_xml_and_html_table_fallbacks(self):
        json_raw = json.dumps(
            {
                "devices": [
                    {
                        "Submission Number": "DEN240011",
                        "Device": "RetinaNova",
                        "Company": "NovaMed",
                        "Panel (lead)": "Ophthalmic",
                        "Date of Final Decision": "April 15, 2024",
                    }
                ]
            }
        ).encode("utf-8")
        j_entries = fda_catalog.parse_catalog_bytes(json_raw, filename="list.json")
        self.assertEqual(j_entries[0]["submissionNumber"], "DEN240011")
        self.assertEqual(j_entries[0]["pathway"], "De Novo")
        self.assertEqual(j_entries[0]["decisionDate"], "2024-04-15")

        xml_raw = (
            "<catalog><device>"
            "<SubmissionNumber>K241001</SubmissionNumber>"
            "<DeviceName>LungCAD</DeviceName>"
            "<Company>PulmoAI</Company>"
            "<Specialty>Radiology</Specialty>"
            "<DecisionDate>20240520</DecisionDate>"
            "</device></catalog>"
        ).encode("utf-8")
        x_entries = fda_catalog.parse_catalog_bytes(xml_raw, filename="list.xml")
        self.assertEqual(x_entries[0]["submissionNumber"], "K241001")
        self.assertEqual(x_entries[0]["decisionDate"], "2024-05-20")

        html_raw = (
            "<html><body><table>"
            "<tr><th>Submission Number</th><th>Device</th><th>Company</th>"
            "<th>Panel (lead)</th><th>Date of Final Decision</th></tr>"
            "<tr><td>K241234</td><td>BoneAI</td><td>OrthoLabs</td>"
            "<td>Radiology</td><td>05/02/2024</td></tr>"
            "</table></body></html>"
        ).encode("utf-8")
        h_entries = fda_catalog.parse_catalog_bytes(html_raw, filename="page.html")
        self.assertEqual(h_entries[0]["submissionNumber"], "K241234")
        self.assertEqual(h_entries[0]["decisionDate"], "2024-05-02")


class TestSiteCopy(unittest.TestCase):
    def test_index_avoids_explicit_audience_labeling(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8").lower()
        for phrase in (
            "written for",
            "graduate-level statisticians",
            "biostatistics students",
            "regulatory professionals",
        ):
            self.assertNotIn(phrase, html)


if __name__ == "__main__":
    unittest.main()
