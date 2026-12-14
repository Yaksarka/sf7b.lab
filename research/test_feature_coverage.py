"""Independent invariants and mutation tests for the published 3.5 snapshot."""
from collections import Counter
import json
from pathlib import Path
import runpy
import unittest

BUILD = runpy.run_path(str(Path(__file__).with_name("build-feature-coverage.py")))
RAW = BUILD["OUTPUT"].read_text(encoding="utf8")


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(RAW)
        self.units = self.doc["coverage_units"]

    def rejected(self):
        with self.assertRaises(AssertionError):
            BUILD["validate"](self.doc)

    def test_partition(self):
        self.assertEqual(BUILD["validate"](self.doc), 3125)
        for key, field in (("features", "members"), ("routes", "routes")):
            self.assertEqual(Counter(i for u in self.units for i in u[field]),
                             Counter(r["id"] for r in self.doc[key]))
        self.assertEqual(len(set(u["id"] for u in self.units)), 800)
        self.assertEqual(Counter(u["app"] for u in self.units), {"onelab": 479, "glitch": 321})
        self.assertEqual(sum(u["a51"]["card"] for u in self.units), 390)
        self.assertEqual(sum(r["inputs"] for r in self.doc["variant_families"]), 1857)

    def test_missing_task(self):
        next(r for r in self.doc["preset_declarations"] if r["task"])["task"] = None
        self.rejected()

    def test_missing_factory_input(self):
        self.doc["variant_inputs"].pop()
        self.rejected()

    def test_duplicate_route(self):
        self.units[0]["routes"].append("one.tools.crop")
        self.rejected()

    def test_false_observation(self):
        unit = next(u for u in self.units if not u["a51"]["card"])
        unit["a51"]["card"] = True
        self.rejected()

    def test_wrong_preview(self):
        next(r for r in self.doc["preset_declarations"] if r.get("archive_preview") is True)["preview"] = True
        next(r for r in self.doc["preset_declarations"] if r.get("archive_preview") is False)["preview"] = False
        self.rejected()

    def test_double_count_branch(self):
        self.units.append(next(u for u in self.units if len(u["members"]) == 2))
        self.doc["summary"]["known_scope_denominator"] += 1
        self.rejected()

    def test_mixed_denominator(self):
        self.doc["summary"]["runtime_feature_denominator"] = 619
        self.rejected()

    def test_missing_sparkle_member(self):
        self.doc["coverage_basis"]["sparkle_feature_refs"].pop()
        self.rejected()


if __name__ == "__main__":
    unittest.main()
