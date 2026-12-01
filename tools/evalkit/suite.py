"""suite.yaml 读取。"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import yaml


class SuiteError(ValueError):
    """suite.yaml 结构不符合约定。"""


def load_suite(path: str | Path) -> Dict[str, Any]:
    p = Path(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SuiteError("suite.yaml 顶层必须是映射")
    for field in ("suite", "cases_file", "expected_total", "distribution"):
        if field not in data:
            raise SuiteError("suite.yaml 缺少字段: " + field)
    if not isinstance(data["distribution"], dict):
        raise SuiteError("suite.yaml.distribution 必须是映射")
    return data
