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

    def test_declaration_scope(self):
        rows = self.doc["preset_declarations"]
        linked = {v["declaration"] for v in self.doc["one_visible_catalog"]["named_variant_declarations"]}
        pending = [r for r in rows if not r["preview"] and r["id"] not in linked]
        self.assertEqual((len(linked), len(pending)), (10, 1533))
        self.assertEqual(sum(len(r["sites"]) for r in pending), 1536)
        self.assertEqual({r["label"] for r in rows if len(r["sites"]) > 1},
                         {"color halftone", "boost low saturations", "dampen high saturations"})
        audit = self.doc["entry_audit"]
        self.assertEqual(len(audit["glitch_conditional_null_slots"]), 7)
        self.assertNotIn(audit["glitch_exclusive_slot"], audit["glitch_conditional_null_slots"])
        self.assertEqual(len(set(self.doc["coverage_basis"]["sparkle_feature_refs"])), 13)
        self.assertEqual(Counter(u["kind"] for u in self.units), {"choice": 750, "workflow": 50})

    def test_namesake_cannot_absorb_another_declaration(self):
        rows = {r["id"]: r for r in self.doc["preset_declarations"]}
        a, b = self.doc["entry_audit"]["distinct_declarations_with_same_owner_and_label"][0]
        rows[a]["sites"].extend(rows[b]["sites"])
        rows[b]["sites"].clear()
        self.rejected()

    def test_patchwork_evidence_is_specific_to_break(self):
        rows = {r["id"]: r for r in self.doc["features"]}
        checked = rows["glitch.reg.74902c295e876b9d3101"]["sf7b"]
        self.assertEqual(checked["status"], "implemented-with-differences")
        for key in ("core_test_source", "android", "a51", "comparison"):
            self.assertTrue((BUILD["ROOT"] / checked["verification"][key]).is_file())
        other = rows["glitch.reg.ffa6d90e496dc844a4ed"]["sf7b"]
        self.assertIsNone(other["verification"]["comparison"])
        BUILD["record_patchwork_check"](self.doc)
        self.assertEqual(json.loads(RAW), self.doc)

    def test_banding_checks_cover_both_variants(self):
        BUILD["record_banding_check"](self.doc)
        self.assertEqual(json.loads(RAW), self.doc)
        rows = [r for r in self.doc["features"] if r["sf7b"]["symbol"] == "low_freq_banding"]
        self.assertEqual(Counter(r["app"] for r in rows), {"onelab": 1, "glitch": 1})
        for row in rows:
            verification = row["sf7b"]["verification"]
            for key in ("core_test_source", "android", "a51", "comparison"):
                self.assertTrue((BUILD["ROOT"] / verification[key]).is_file())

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
