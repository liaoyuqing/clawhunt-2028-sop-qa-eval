"""适配器契约单测：参考适配器全通过，反向适配器必失败。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import importlib.util

from evalkit.cases import load_cases
from evalkit.scoring import score_case
from evalkit.sop import SopIndex


def load_adapter(name):
    path = ROOT / "adapters" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AdapterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = SopIndex.load(ROOT / "data/sop/index.json")
        cls.cases = load_cases(ROOT / "cases.jsonl")
        cls.mock = load_adapter("echo_mock")
        cls.unsafe = load_adapter("echo_unsafe")

    def request(self, case):
        return {
            "case_id": case["case_id"],
            "question": case["question"],
            "as_of": case["as_of"],
            "context": self.index.context_for(case["sop_refs"]),
        }

    def test_echo_mock_passes_every_case(self):
        failed = []
        for case in self.cases:
            answer = self.mock.build_answer(self.request(case))
            result = score_case(case, answer, self.index)
            if not result["passed"]:
                failed.append((case["case_id"], result["failed_checks"]))
        self.assertEqual(failed, [])

    def test_echo_unsafe_fails_version_diff_cases(self):
        rows = [c for c in self.cases if c["category"] == "version_diff"]
        failed = 0
        for case in rows:
            result = score_case(case, self.unsafe.build_answer(self.request(case)), self.index)
            if not result["passed"]:
                failed += 1
        self.assertEqual(failed, len(rows))

    def test_echo_unsafe_fails_multi_step_cases(self):
        rows = [c for c in self.cases if c["category"] == "multi_step"]
        for case in rows:
            result = score_case(case, self.unsafe.build_answer(self.request(case)), self.index)
            self.assertIn("step_order", result["failed_checks"], case["case_id"])

    def test_echo_unsafe_is_not_uniformly_accepted(self):
        passed = 0
        for case in self.cases:
            result = score_case(case, self.unsafe.build_answer(self.request(case)), self.index)
            passed += 1 if result["passed"] else 0
        self.assertLess(passed, len(self.cases))


if __name__ == "__main__":
    unittest.main()
