"""Stdlib unittest suite (also compatible with pytest).

Run: python3 -m unittest discover -s tests -v
"""
import copy
import importlib.util
import json
import unittest
from pathlib import Path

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
        for entry in (s510, spma):
            self.assertIsNone(entry["studyDesign"]["sampleSize"])
            self.assertEqual(entry["performance"], [])
            self.assertTrue(entry["missingDataAudit"])
        self.assertEqual(validate_data.validate({"submissions": [s510, spma]}), [])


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
