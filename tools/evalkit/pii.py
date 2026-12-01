"""个人信息与禁用串扫描。"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

from .policy import BANK_CARD_RE, EMAIL_RE, ID_CARD_RE, MOBILE_RE, Policy

TEXT_SUFFIXES = {".md", ".json", ".jsonl", ".yaml", ".yml", ".py", ".txt", ".log", ".ps1", ".sh", ".cfg", ".ini"}


@dataclass(frozen=True)
class Finding:
    rule: str
    name: str
    path: str
    line: int
    excerpt: str

    def as_line(self) -> str:
        return "|".join([self.rule, self.name, self.path, str(self.line), self.excerpt])


def mask(value: str) -> str:
    if len(value) <= 4:
        return value[:1] + "*" * max(len(value) - 1, 1)
    return value[:3] + "*" * (len(value) - 5) + value[-2:]


def scan_text(text: str, policy: Policy, path: str = "<memory>") -> List[Finding]:
    findings: List[Finding] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        # P001 邮箱必须落在保留域
        for m in EMAIL_RE.finditer(line):
            address = m.group(0)
            domain = address.split("@", 1)[1]
            if not policy.is_reserved_domain(domain):
                findings.append(Finding("P001", "email-domain", path, lineno, mask(address)))
        # P002 手机号
        for m in MOBILE_RE.finditer(line):
            findings.append(Finding("P002", "mobile-number", path, lineno, mask(m.group(0))))
        # P003 证件号
        id_spans: List[Tuple[int, int]] = []
        for m in ID_CARD_RE.finditer(line):
            id_spans.append(m.span())
            findings.append(Finding("P003", "id-card-number", path, lineno, mask(m.group(0))))
        # P004 银行卡号（跳过与证件号重合的位置）
        for m in BANK_CARD_RE.finditer(line):
            if any(start <= m.start() < end for start, end in id_spans):
                continue
            findings.append(Finding("P004", "bank-card-number", path, lineno, mask(m.group(0))))
        # P005 禁用串
        for rule, name, pattern in policy.banned_patterns:
            m = pattern.search(line)
            if m:
                findings.append(Finding(rule, name, path, lineno, mask(m.group(0))))
        # P006 真实机构名
        for org in policy.real_org_denylist:
            if org and org in line:
                findings.append(Finding("P006", "real-organization", path, lineno, org))
    return findings


def iter_scan_files(repo_root: Path, roots: Sequence[str], exclude: Sequence[str]) -> List[Path]:
    root = Path(repo_root).resolve()
    files: List[Path] = []
    excluded = [str(Path(e).as_posix()).strip("/") for e in exclude]

    def is_excluded(rel: str) -> bool:
        rel = rel.replace("\\", "/")
        return any(rel == e or rel.startswith(e + "/") for e in excluded)

    for entry in roots:
        target = (root / entry).resolve()
        if not target.exists():
            continue
        if target.is_file():
            files.append(target)
            continue
        for path in sorted(target.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if is_excluded(rel):
                continue
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            files.append(path)
    return files


def scan_paths(repo_root: Path, roots: Iterable[str], exclude: Iterable[str], policy: Policy) -> Tuple[List[Finding], List[str]]:
    root = Path(repo_root).resolve()
    findings: List[Finding] = []
    scanned: List[str] = []
    policy_file = policy.source.resolve() if policy.source else None
    for path in iter_scan_files(root, list(roots), list(exclude)):
        rel = path.relative_to(root).as_posix()
        scanned.append(rel)
        text = path.read_text(encoding="utf-8", errors="ignore")
        for finding in scan_text(text, policy, rel):
            # P006 的机构名清单定义在策略文件自身，跳过该文件避免自指误报
            if finding.rule == "P006" and policy_file is not None and path.resolve() == policy_file:
                continue
            findings.append(finding)
    return findings, scanned
