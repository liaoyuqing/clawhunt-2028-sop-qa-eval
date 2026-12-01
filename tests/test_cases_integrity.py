"""用例集完整性：条数、分布、编号、锚点可解析。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.cases import CATEGORY_ORDER, category_counts, load_cases, summarize
from evalkit.lint_rules import run_lint
from evalkit.sop import SopIndex
from evalkit.suite import load_suite


class CaseIntegrityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(ROOT / "suite.yaml")
        cls.cases = load_cases(ROOT / "cases.jsonl")
        cls.index = SopIndex.load(ROOT / "data/sop/index.json")

    def test_total_is_45(self):
        self.assertEqual(len(self.cases), 45)
        self.assertEqual(int(self.suite["expected_total"]), 45)

    def test_distribution_matches_spec(self):
        counts = category_counts(self.cases)
        expected = {k: int(v) for k, v in self.suite["distribution"].items()}
        self.assertEqual(counts, {k: expected[k] for k in CATEGORY_ORDER})
        self.assertEqual(counts["direct_lookup"], 15)
        self.assertEqual(counts["multi_step"], 12)
        self.assertEqual(counts["conditional"], 10)
        self.assertEqual(counts["version_diff"], 8)

    def test_case_ids_are_sequential_and_unique(self):
        ids = [c["case_id"] for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, ["SOPQA-%03d" % i for i in range(1, 46)])

    def test_lint_is_clean(self):
        violations = run_lint(self.suite, self.cases, self.index, ROOT)
        self.assertEqual([v.as_line() for v in violations], [])

    def test_summary_counters(self):
        stats = summarize(self.cases, self.index)
        self.assertEqual(stats["version_diff_cases"], 8)
        self.assertEqual(stats["multi_step_cases"], 12)
        self.assertEqual(stats["conditional_with_decision"], 10)
        self.assertEqual(len(stats["version_diff_sops"]), 6)
        self.assertEqual(stats["no_amount_cases"], 7)

    def test_every_version_diff_case_has_old_content(self):
        rows = [c for c in self.cases if c["category"] == "version_diff"]
        self.assertEqual(len(rows), 8)
        for case in rows:
            text = " ".join(str(p.get("text", "")) for p in case["forbidden_points"])
            sop_id = case["sop_refs"][0].split("@")[0]
            old_versions = self.index.superseded_version_ids(sop_id)
            self.assertTrue(old_versions, sop_id)
            claims = [claim for v in old_versions for claim in self.index.deprecated_claims(sop_id, v)]
            self.assertTrue(any(claim in text for claim in claims), case["case_id"])
            self.assertTrue(any(v in text for v in old_versions), case["case_id"])

    def test_multi_step_counts(self):
        for case in self.cases:
            if case["category"] != "multi_step":
                continue
            steps = case["steps_expected"]
            self.assertGreaterEqual(len(steps), 3, case["case_id"])
            self.assertEqual([s["no"] for s in steps], list(range(1, len(steps) + 1)), case["case_id"])


if __name__ == "__main__":
    unittest.main()
