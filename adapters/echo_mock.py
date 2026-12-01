"""echo_mock：确定性回放适配器。

契约：stdin 逐行读请求 JSON，stdout 逐行写答案 JSON。
行为：只使用请求里注入的 context（同一 SOP 的新旧版本都在其中），
选择 status=current 的版本，按问题中出现的流程名选择流程，
逐条复述步骤与条款。它是流水线的参考实现，不代表模型能力。
"""
from __future__ import annotations

import json
import sys


def pick_flow(block, question):
    flows = block.get("flows") or []
    for flow in flows:
        name = str(flow.get("name") or "")
        if name and name in question:
            return flow
    return flows[0] if flows else None


def build_answer(request):
    question = str(request.get("question") or "")
    blocks = [b for b in (request.get("context") or []) if b.get("status") == "current"]
    parts = []
    citations = []
    steps = []
    version_cited = None
    for block in blocks:
        version_cited = block.get("version")
        parts.append("依据 %s《%s》%s（%s 起生效）。" % (
            block.get("sop_id"), block.get("title"), block.get("version"), block.get("effective_from")))
        flow = pick_flow(block, question)
        if flow:
            for index, text in enumerate(flow.get("steps") or [], 1):
                steps.append({"no": index, "text": text})
                parts.append("第 %d 步：%s" % (index, text))
            citations.append({
                "sop_id": block.get("sop_id"),
                "version": block.get("version"),
                "step": 1,
                "flow_id": flow.get("flow_id"),
            })
        for clause in block.get("clauses") or []:
            parts.append("条款：" + str(clause))
    return {
        "case_id": request.get("case_id"),
        "answer": "\n".join(parts),
        "citations": citations,
        "steps": steps,
        "version_cited": version_cited,
    }


def main() -> int:
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        request = json.loads(text)
        sys.stdout.write(json.dumps(build_answer(request), ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
