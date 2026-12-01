"""SOP 目录加载、版本解析与 Markdown 上下文渲染。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


class SopIndexError(ValueError):
    """SOP 目录结构不符合约定。"""


def split_ref(ref: str) -> Tuple[str, Optional[str]]:
    """把 "SOP-XXX@v1.0" 拆成 (sop_id, version)。"""
    if "@" in ref:
        sop_id, version = ref.split("@", 1)
        return sop_id.strip(), version.strip()
    return ref.strip(), None


def status_label(version: Dict[str, Any]) -> str:
    return "current" if version.get("status") == "current" else "superseded"


class SopIndex:
    """虚构 SOP 目录。所有版本（含已废止版本）都保留在同一份目录里。"""

    def __init__(self, data: Dict[str, Any], source: Optional[Path] = None) -> None:
        self.data = data
        self.source = source
        self.as_of = data.get("as_of")
        self._by_id: Dict[str, Dict[str, Any]] = {}
        for sop in data.get("sops", []):
            sop_id = sop.get("sop_id")
            if not sop_id:
                raise SopIndexError("SOP 缺少 sop_id")
            if sop_id in self._by_id:
                raise SopIndexError("SOP 编号重复: " + str(sop_id))
            self._by_id[sop_id] = sop

    @classmethod
    def load(cls, path: str | Path) -> "SopIndex":
        p = Path(path)
        return cls(json.loads(p.read_text(encoding="utf-8")), p)

    # --- 查询 ---------------------------------------------------------
    def sop_ids(self) -> List[str]:
        return list(self._by_id)

    def get(self, sop_id: str) -> Optional[Dict[str, Any]]:
        return self._by_id.get(sop_id)

    def title(self, sop_id: str) -> str:
        sop = self.get(sop_id) or {}
        return str(sop.get("title", ""))

    def owner(self, sop_id: str) -> str:
        sop = self.get(sop_id) or {}
        return str(sop.get("owner", ""))

    def versions(self, sop_id: str) -> List[Dict[str, Any]]:
        sop = self.get(sop_id)
        if not sop:
            return []
        return list(sop.get("versions", []))

    def version(self, sop_id: str, version_id: str) -> Optional[Dict[str, Any]]:
        for v in self.versions(sop_id):
            if v.get("version") == version_id:
                return v
        return None

    def current(self, sop_id: str) -> Optional[Dict[str, Any]]:
        for v in self.versions(sop_id):
            if v.get("status") == "current":
                return v
        versions = self.versions(sop_id)
        return versions[-1] if versions else None

    def current_version_id(self, sop_id: str) -> Optional[str]:
        cur = self.current(sop_id)
        return None if cur is None else str(cur.get("version"))

    def superseded_version_ids(self, sop_id: str) -> List[str]:
        return [str(v.get("version")) for v in self.versions(sop_id) if v.get("status") != "current"]

    def flows(self, sop_id: str, version_id: str) -> List[Dict[str, Any]]:
        v = self.version(sop_id, version_id)
        return list(v.get("flows", [])) if v else []

    def flow(self, sop_id: str, version_id: str, flow_id: Optional[str]) -> Optional[Dict[str, Any]]:
        flows = self.flows(sop_id, version_id)
        if not flows:
            return None
        if flow_id is None:
            return flows[0]
        for f in flows:
            if f.get("flow_id") == flow_id:
                return f
        return None

    def clauses(self, sop_id: str, version_id: str) -> List[str]:
        v = self.version(sop_id, version_id)
        return [str(c) for c in v.get("clauses", [])] if v else []

    def deprecated_claims(self, sop_id: str, version_id: str) -> List[str]:
        v = self.version(sop_id, version_id)
        return [str(c) for c in (v or {}).get("deprecated_claims", [])]

    def version_text(self, sop_id: str, version_id: str) -> str:
        """某个版本的纯文本（流程步骤 + 条款），供锚点校验使用。"""
        v = self.version(sop_id, version_id)
        if not v:
            return ""
        parts: List[str] = []
        for flow in v.get("flows", []):
            parts.extend(str(s) for s in flow.get("steps", []))
        parts.extend(str(c) for c in v.get("clauses", []))
        return "\n".join(parts)

    def version_frame(self, sop_id: str, version_id: str) -> str:
        """版本元信息：编号、版本号、生效日期与标题，正确回答必须引用这些信息。"""
        v = self.version(sop_id, version_id) or {}
        return " ".join([sop_id, str(v.get("version", "")), str(v.get("effective_from", "")), self.title(sop_id)])

    def current_text(self, sop_id: str) -> str:
        cur = self.current_version_id(sop_id)
        return "" if cur is None else self.version_text(sop_id, cur)

    def resolve(self, ref: str) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        sop_id, version_id = split_ref(ref)
        sop = self.get(sop_id)
        if sop is None:
            return None, None
        if version_id is None:
            return sop, self.current(sop_id)
        return sop, self.version(sop_id, version_id)

    # --- 上下文注入 ---------------------------------------------------
    def context_for(self, refs: Iterable[str]) -> List[Dict[str, Any]]:
        """按用例引用的 SOP 生成上下文：同一 SOP 的全部版本都会注入。"""
        seen: List[str] = []
        for ref in refs:
            sop_id, _ = split_ref(ref)
            if sop_id and sop_id not in seen:
                seen.append(sop_id)
        blocks: List[Dict[str, Any]] = []
        for sop_id in seen:
            for v in self.versions(sop_id):
                blocks.append({
                    "sop_id": sop_id,
                    "title": self.title(sop_id),
                    "owner": self.owner(sop_id),
                    "version": v.get("version"),
                    "status": status_label(v),
                    "effective_from": v.get("effective_from"),
                    "effective_to": v.get("effective_to"),
                    "superseded_by": v.get("superseded_by"),
                    "flows": v.get("flows", []),
                    "clauses": v.get("clauses", []),
                })
        return blocks

    # --- Markdown 渲染 ------------------------------------------------
    def render_md(self, sop_id: str) -> str:
        sop = self.get(sop_id)
        if sop is None:
            raise SopIndexError("未知 SOP: " + sop_id)
        cur = self.current(sop_id) or {}
        lines: List[str] = []
        lines.append("# " + sop_id + " " + str(sop.get("title", "")))
        lines.append("")
        lines.append("- 归属：" + str(sop.get("owner", "")))
        lines.append("- 目录基准日：" + str(self.as_of))
        lines.append("- 当前版本：" + str(cur.get("version")) + "（" + str(cur.get("effective_from")) + " 起生效）")
        history = []
        for v in self.versions(sop_id):
            if v.get("status") == "current":
                continue
            history.append(str(v.get("version")) + "（" + str(v.get("effective_from")) + " 至 " + str(v.get("effective_to")) + "，已被 " + str(v.get("superseded_by")) + " 替代）")
        lines.append("- 版本历史：" + ("；".join(history) if history else "无"))
        lines.append("")
        ordered = [v for v in self.versions(sop_id) if v.get("status") == "current"]
        ordered += [v for v in self.versions(sop_id) if v.get("status") != "current"]
        for v in ordered:
            if v.get("status") == "current":
                lines.append("## " + str(v.get("version")) + " · " + str(v.get("effective_from")) + " 起生效 · 当前版本")
            else:
                lines.append("## " + str(v.get("version")) + " · " + str(v.get("effective_from")) + " 至 " + str(v.get("effective_to")) + " · 已废止")
            lines.append("")
            for flow in v.get("flows", []):
                lines.append("### 流程：" + str(flow.get("name")))
                lines.append("")
                for i, step in enumerate(flow.get("steps", []), 1):
                    lines.append(str(i) + ". " + str(step))
                lines.append("")
            lines.append("### 条款")
            lines.append("")
            for clause in v.get("clauses", []):
                lines.append("- " + str(clause))
            lines.append("")
            claims = v.get("deprecated_claims", [])
            if claims:
                lines.append("### 旧版要点（已废止，不得作为当前依据）")
                lines.append("")
                for claim in claims:
                    lines.append("- " + str(claim))
                lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    def md_path(self, sop_id: str) -> Path:
        base = (self.source.parent if self.source else Path("data/sop"))
        return base / (sop_id + ".md")
