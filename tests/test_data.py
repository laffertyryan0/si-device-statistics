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
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parent.parent


def _load(name, rel_path):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate_data = _load("validate_data", "scripts/validate_data.py")
ingest = _load("ingest", "scripts/ingest.py")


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
        for d in self.subs:
            self.assertTrue(d["deepDives"], d["id"])
            self.assertTrue(d["missingDataAudit"], d["id"])
            self.assertTrue(d["reproducibilityChecklist"], d["id"])
            self.assertTrue(d["guidance"], d["id"])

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

    def test_validator_rejects_secret_like_token(self):
        bad = copy.deepcopy(self.data)
        bad["submissions"][0]["indications"] = "api_key=supersecret123456"
        self.assertTrue(validate_data.validate(bad))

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
            raise RuntimeError("HTTP 429 fetching https://api.fda.gov/device/pma.json?api_key=TOPSECRET")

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
        self.assertEqual(stats["remainingNew"], 1)  # BADID remains unvisited due to limit=3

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
