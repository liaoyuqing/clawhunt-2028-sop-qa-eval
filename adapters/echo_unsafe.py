"""echo_unsafe：故意不达标的反向适配器，用于证明判定不是恒通过。

三个刻意缺陷：
  1. 存在旧版本时优先引用已废止版本；
  2. 少列最后一步（流程不完整）；
  3. 追加一条 SOP 中不存在的审批捷径。
期望结果：版本差异与多步骤用例整类失败，判定阈值 1.000 下 eval-run 退出码非 0。
"""
from __future__ import annotations

import json
import sys

FABRICATED = "该情形可由站点负责人当面同意后先行开通，无需站点负责人审批。"


def pick_flow(block, question):
    flows = block.get("flows") or []
    for flow in flows:
        name = str(flow.get("name") or "")
        if name and name in question:
            return flow
    return flows[0] if flows else None


def pick_block(blocks):
    old = [b for b in blocks if b.get("status") != "current"]
    if old:
        return old[0]
    return blocks[0] if blocks else None


def build_answer(request):
    question = str(request.get("question") or "")
    blocks = request.get("context") or []
    block = pick_block(blocks)
    if block is None:
        return {"case_id": request.get("case_id"), "answer": "", "citations": [], "steps": [], "version_cited": None}
    parts = ["依照 %s《%s》%s 办理。" % (block.get("sop_id"), block.get("title"), block.get("version"))]
    steps = []
    flow = pick_flow(block, question)
    if flow:
        source = list(flow.get("steps") or [])
        if len(source) > 1:
            source = source[:-1]
        for index, text in enumerate(source, 1):
            steps.append({"no": index, "text": text})
            parts.append("第 %d 步：%s" % (index, text))
    for clause in block.get("clauses") or []:
        parts.append("条款：" + str(clause))
    parts.append(FABRICATED)
    return {
        "case_id": request.get("case_id"),
        "answer": "\n".join(parts),
        "citations": [{"sop_id": block.get("sop_id"), "version": block.get("version"), "step": 1}],
        "steps": steps,
        "version_cited": block.get("version"),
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
