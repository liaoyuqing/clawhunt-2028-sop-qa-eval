"""判定层单测：每条检查都能单独变红。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.cases import load_cases
from evalkit.scoring import aggregate, score_case
from evalkit.sop import SopIndex


class ScoringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = SopIndex.load(ROOT / "data/sop/index.json")
        cls.cases = {c["case_id"]: c for c in load_cases(ROOT / "cases.jsonl")}

    def answer(self, case_id, body, citations=None, steps=None, version_cited=None):
        return {
            "case_id": case_id,
            "answer": body,
            "citations": citations if citations is not None else [{"sop_id": "SOP-VST-007", "version": "v2.0", "step": 1}],
            "steps": steps or [],
            "version_cited": version_cited,
        }

    def test_correct_answer_passes(self):
        case = self.cases["SOPQA-001"]
        answer = self.answer("SOPQA-001", "依据 SOP-VST-007 v2.0，访客登记须在到访前 2 小时提交。")
        result = score_case(case, answer, self.index)
        self.assertTrue(result["passed"], result)

    def test_missing_expected_point_fails(self):
        case = self.cases["SOPQA-001"]
        answer = self.answer("SOPQA-001", "依据 SOP-VST-007 v2.0，访客登记请尽早提交。")
        result = score_case(case, answer, self.index)
        self.assertIn("expected_points", result["failed_checks"])

    def test_forbidden_point_fails(self):
        case = self.cases["SOPQA-001"]
        answer = self.answer("SOPQA-001", "依据 SOP-VST-007 v2.0，须在到访前 2 小时提交，旧口径为到访前 1 个工作日。")
        result = score_case(case, answer, self.index)
        self.assertIn("forbidden_points", result["failed_checks"])

    def test_superseded_citation_fails(self):
        case = self.cases["SOPQA-041"]
        answer = self.answer("SOPQA-041", "依据 SOP-MRB-021 v1.3，预订权限自动暂停。",
                             citations=[{"sop_id": "SOP-MRB-021", "version": "v1.2", "step": 1}])
        result = score_case(case, answer, self.index)
        self.assertIn("version", result["failed_checks"])

    def test_wrong_step_order_fails(self):
        case = self.cases["SOPQA-016"]
        steps = [{"no": i["no"], "text": i["anchor"]} for i in case["steps_expected"]][:-1]
        answer = self.answer("SOPQA-016", "依据 SOP-ONB-014 v2.0 入驻办理。",
                             citations=[{"sop_id": "SOP-ONB-014", "version": "v2.0", "step": 1}], steps=steps)
        result = score_case(case, answer, self.index)
        self.assertIn("step_order", result["failed_checks"])

    def test_amount_policy_blocks_numeric_amount(self):
        case = self.cases["SOPQA-006"]
        answer = self.answer("SOPQA-006", "每月 20 日前提交的，当月开具，本次开票金额 1200 元。",
                             citations=[{"sop_id": "SOP-INV-052", "version": "v2.0", "step": 1}])
        result = score_case(case, answer, self.index)
        self.assertIn("amount_policy", result["failed_checks"])

    def test_amount_policy_ignores_non_amount_cases(self):
        case = self.cases["SOPQA-004"]
        answer = self.answer("SOPQA-004", "单次预订时长不超过 3 小时，超时按 50 元计费。",
                             citations=[{"sop_id": "SOP-MRB-021", "version": "v1.3", "step": 1}])
        result = score_case(case, answer, self.index)
        self.assertNotIn("amount_policy", result["failed_checks"])

    def test_missing_answer_counts_as_failure(self):
        case = self.cases["SOPQA-002"]
        result = score_case(case, {"case_id": "SOPQA-002", "answer": "", "citations": []}, self.index)
        self.assertFalse(result["passed"])

    def test_aggregate_counts(self):
        results = [{"case_id": "a", "category": "direct_lookup", "passed": True, "failed_checks": []},
                   {"case_id": "b", "category": "direct_lookup", "passed": False, "failed_checks": ["shape"]}]
        summary = aggregate(results)
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["passed"], 1)
        self.assertAlmostEqual(summary["pass_rate"], 0.5)


if __name__ == "__main__":
    unittest.main()
