"""staff_assistant.sop_qa 评测集工具包。

模块划分：
  sop     SOP 目录加载、版本解析与 Markdown 上下文渲染
  cases   用例文件读写与分布统计
  policy  禁用串与保留域策略
  pii     个人信息与禁用串扫描
  lint    用例规则校验（纯函数 + 规则编号）
  scoring 答案判定（纯函数，与框架无关）
  report  评测报告生成
"""

__all__ = ["sop", "cases", "policy", "pii", "lint", "scoring", "report"]
