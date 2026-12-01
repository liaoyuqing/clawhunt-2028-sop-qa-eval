"""规则层单测：正向干净、反向能拦。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.cases import load_cases
from evalkit.lint_rules import run_lint, version_diff_evidence
from evalkit.sop import SopIndex
from evalkit.suite import load_suite


class LintRuleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(ROOT / "suite.yaml")
        cls.cases = load_cases(ROOT / "cases.jsonl")
        cls.bad = load_cases(ROOT / "tests/fixtures/bad_cases.jsonl")
        cls.index = SopIndex.load(ROOT / "data/sop/index.json")

    def test_clean_corpus_has_no_violation(self):
        self.assertEqual(run_lint(self.suite, self.cases, self.index, ROOT), [])

    def test_bad_fixture_is_rejected_with_expected_codes(self):
        violations = run_lint(self.suite, self.bad, self.index, ROOT)
        codes = {v.rule for v in violations}
        self.assertTrue(violations)
        for code in ["R002", "R003", "R004", "R010", "R012", "R014"]:
            self.assertIn(code, codes)

    def test_version_diff_evidence_covers_eight_cases(self):
        rows = [c for c in self.cases if c["category"] == "version_diff"]
        evidences = [version_diff_evidence(c, self.index) for c in rows]
        self.assertEqual(len(evidences), 8)
        self.assertTrue(all(e["ok"] for e in evidences))
        pairs = {(e["sop_id"], m["old_version"]) for e in evidences for m in e["matches"]}
        self.assertEqual(len(pairs), 6)

    def test_evidence_detects_missing_old_content(self):
        case = [c for c in self.cases if c["case_id"] == "SOPQA-042"][0]
        broken = {"case_id": case["case_id"], "sop_refs": case["sop_refs"], "forbidden_points": [
            {"id": "FP1", "text": "引用过时的条款", "forbidden_any": ["取消预订需提前 2 小时操作"]}]}
        self.assertFalse(version_diff_evidence(broken, self.index)["ok"])

    def test_evidence_requires_both_version_and_claim(self):
        case = [c for c in self.cases if c["case_id"] == "SOPQA-041"][0]
        only_claim = {"case_id": case["case_id"], "sop_refs": case["sop_refs"], "forbidden_points": [
            {"id": "FP1", "text": "会员欠费期间仍可预订会议室，只要在 7 个自然日内补缴欠费", "forbidden_any": ["欠费期间仍可预订会议室"]}]}
        self.assertFalse(version_diff_evidence(only_claim, self.index)["ok"])

    def test_cross_rule_catch_on_bad_category(self):
        violations = run_lint(self.suite, self.bad, self.index, ROOT)
        hit = [v for v in violations if v.case_id == "SOPQA-041" and v.rule == "R011"]
        self.assertTrue(hit, "改分类后应触发条件分支规则")


if __name__ == "__main__":
    unittest.main()
