# 用例分布统计 · staff_assistant.sop_qa

生成命令：`python tools/case-stats.py --out docs/checks`

| 分类 | 说明 | 期望条数 | 实际条数 | 一致 |
| --- | --- | --- | --- | --- |
| direct_lookup | 直接查询 | 15 | 15 | 是 |
| multi_step | 多步骤流程 | 12 | 12 | 是 |
| conditional | 条件分支 | 10 | 10 | 是 |
| version_diff | 版本差异 | 8 | 8 | 是 |
| 合计 | - | 45 | 45 | 是 |

## 覆盖情况

| 指标 | 数值 |
| --- | --- |
| SOP 目录条数 | 10 |
| 版本差异用例所在 SOP | SOP-EVT-033、SOP-EXT-040、SOP-INV-052、SOP-MRB-021、SOP-ONB-014、SOP-VST-007 |
| 多步骤用例的步骤总数 | 54 |
| 条件分支用例（含 decision） | 10 |
| 金额敏感用例（no_amount） | 7 |
| 期望点总数 | 71 |
| 禁用点总数 | 47 |
| 目录基准日 | 2026-11-01 |

## 各 SOP 被引用次数

| SOP | 标题 | 用例数 |
| --- | --- | --- |
| SOP-ACC-016 | 门禁卡与工位权限 | 3 |
| SOP-ARR-009 | 会员欠费与权限冻结 | 3 |
| SOP-EQP-028 | 设备借用与归还 | 4 |
| SOP-EVT-033 | 活动场地布置与撤场 | 5 |
| SOP-EXT-040 | 退租交接与押金退回 | 4 |
| SOP-INV-052 | 发票申请与开具 | 4 |
| SOP-MRB-021 | 会议室预订与占用管理 | 8 |
| SOP-ONB-014 | 会员企业入驻与资料核验 | 6 |
| SOP-REF-061 | 服务费退款申请 | 3 |
| SOP-VST-007 | 访客登记与临时通行 | 5 |

