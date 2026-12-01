"""个人信息与禁用串扫描单测。敏感样例在运行期拼接，避免测试文件自身命中规则。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.pii import scan_paths, scan_text
from evalkit.policy import Policy


class PiiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = Policy.load(ROOT / "data/policy/denylist.json")

    def rules(self, text):
        return [f.rule for f in scan_text(text, self.policy)]

    def test_reserved_domain_is_allowed(self):
        text = "联系人邮箱 " + "member" + "@" + "example.com"
        self.assertEqual(self.rules(text), [])

    def test_non_reserved_domain_is_flagged(self):
        text = "联系人邮箱 " + "member" + "@" + "qq" + ".com"
        self.assertIn("P001", self.rules(text))

    def test_mobile_is_flagged(self):
        text = "备用手机 " + "138" + "0000" + "1234"
        self.assertIn("P002", self.rules(text))

    def test_id_card_is_flagged(self):
        text = "证件号 " + "110101" + "19900101" + "1234"
        self.assertIn("P003", self.rules(text))

    def test_banned_token_is_flagged(self):
        token = "loc" + "alhost"
        self.assertIn("P005", self.rules("地址 " + token + " 不可出现"))

    def test_banned_filler_token_is_flagged(self):
        token = "place" + "holder"
        self.assertIn("P005", self.rules("这里写了 " + token))

    def test_real_org_is_flagged(self):
        org = self.policy.real_org_denylist[0]
        self.assertIn("P006", self.rules("对标 " + org + " 的做法"))

    def test_repository_scan_is_clean(self):
        findings, scanned = scan_paths(ROOT, ["cases.jsonl", "data", "adapters", "tools", "tests"],
                                       ["tests/fixtures"], self.policy)
        self.assertGreater(len(scanned), 20)
        self.assertEqual([f.as_line() for f in findings], [])

    def test_bad_fixture_is_flagged(self):
        findings, _ = scan_paths(ROOT, ["tests/fixtures/bad_cases.jsonl"], [], self.policy)
        rules = {f.rule for f in findings}
        self.assertIn("P001", rules)
        self.assertIn("P002", rules)


if __name__ == "__main__":
    unittest.main()
