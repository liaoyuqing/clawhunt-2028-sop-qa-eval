"""禁用串、保留域与机构黑名单策略。

策略文件里的禁用串用正则字符类拆分书写（例如把关键词的一个字母放进捕获组），
这样策略文件本身不会命中它要拦截的模式；匹配时按正则求值，语义完全等价。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
MOBILE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
ID_CARD_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
BANK_CARD_RE = re.compile(r"(?<!\d)\d{16,19}(?!\d)")


class PolicyError(ValueError):
    """策略文件不符合约定。"""


class Policy:
    def __init__(self, data: Dict[str, Any], source: Path | None = None) -> None:
        self.data = data
        self.source = source
        self.reserved_email_domains = [str(d).lower() for d in data.get("reserved_email_domains", [])]
        self.real_org_denylist = [str(o) for o in data.get("real_org_denylist", [])]
        self._banned: List[Tuple[str, str, re.Pattern]] = []
        for item in data.get("banned_patterns", []):
            pattern = str(item.get("pattern", ""))
            if not pattern:
                raise PolicyError("禁用串条目缺少 pattern")
            self._banned.append((str(item.get("rule", "P005")), str(item.get("name", "banned")), re.compile(pattern)))

    @classmethod
    def load(cls, path: str | Path) -> "Policy":
        p = Path(path)
        return cls(json.loads(p.read_text(encoding="utf-8")), p)

    @property
    def banned_patterns(self) -> List[Tuple[str, str, re.Pattern]]:
        return list(self._banned)

    def is_reserved_domain(self, domain: str) -> bool:
        domain = domain.lower().strip(".")
        return any(domain == d or domain.endswith("." + d) for d in self.reserved_email_domains)
