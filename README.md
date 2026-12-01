# staff_assistant.sop_qa · 员工 AI 助手 SOP 问答评测集

面向「会员空间平台」员工 AI 助手的 SOP 流程问答评测集（problem 2028，Stage v AI 辅助工具 / 评测、红队与质量月报）。

- 用例 **45 条**：直接查询 15、多步骤流程 12、条件分支 10、版本差异 8。
- 虚构 SOP 目录 **10 条**，其中 **6 条带新旧两个版本**，共 8 条版本差异用例覆盖 6 组旧版本。
- 自带三个可复跑的命令行工具：`eval-lint`、`eval-pii-scan`、`eval-run`，外加分布统计与版本内容检查脚本。
- 全部数据虚构：无真实个人信息、真实企业信息与客户名称；金额一律不计算（开票与退款只说明流程）。

## 1. 目录结构

```
suite.yaml                  评测集定义（条数、分布、注入方式、判定项、扫描范围）
cases.jsonl                 45 条用例，一行一条
data/sop/index.json         SOP 目录机器可读源（版本、流程步骤、条款、旧版要点）
data/sop/SOP-*.md           由 index.json 渲染的 SOP 上下文片段（含新旧版本）
data/policy/denylist.json   禁用串、保留域与真实机构名清单
tools/eval-lint.py          用例规则校验（16 条规则）
tools/eval-pii-scan.py      个人信息与禁用串扫描（6 类规则）
tools/eval-run.py           跑评测并生成报告
tools/case-stats.py         分布统计表
tools/check-version-forbidden.py  版本差异用例的旧版本内容检查
tools/ac-summary.py         汇总验收证据为机读日志
tools/render-sop-md.py      由 index.json 渲染 SOP 上下文
tools/make-bad-fixture.py   派生故意违规的用例文件（反向对照）
tools/evalkit/              规则、判定、报告的可复用实现
adapters/echo_mock.py       参考适配器（按 SOP 原文作答）
adapters/echo_unsafe.py     反向适配器（引用旧版 + 漏步骤 + 编造捷径）
tests/                      35 条单元测试与反向对照夹具
docs/checks/                机读证据（命令原始输出、分布表、AC 汇总）
reports/                    评测报告（JSON + Markdown）
scripts/run-checks.ps1      一键复跑全部检查并落盘证据
```

## 2. 环境与依赖

- Python 3.11+，唯一第三方依赖 `PyYAML`（见 `requirements.txt`），其余全部标准库。
- 不需要数据库、不需要网络、不需要任何外部账号。

```bash
python -m pip install -r requirements.txt
```

## 3. 一键复跑

```powershell
& ./scripts/run-checks.ps1
```

脚本按顺序执行 9 项检查，把每项原始输出写入 `docs/checks/<检查名>.log`，退出码汇总到 `docs/checks/exit-codes.json`，
最后调用 `tools/ac-summary.py` 生成 `docs/checks/ac-states.log`。全部符合预期时脚本退出码为 0。

实测（2026-12-01）九项退出码：

| 检查 | 命令 | 退出码 | 原始输出 |
| --- | --- | --- | --- |
| eval-lint | `python tools/eval-lint.py --suite suite.yaml --cases cases.jsonl` | 0 | `docs/checks/eval-lint.log` |
| eval-pii-scan | `python tools/eval-pii-scan.py --suite suite.yaml` | 0 | `docs/checks/eval-pii-scan.log` |
| 分布统计 | `python tools/case-stats.py --out docs/checks` | 0 | `docs/checks/distribution.log` |
| 版本内容检查 | `python tools/check-version-forbidden.py` | 0 | `docs/checks/version-forbidden.log` |
| 单元测试 | `python -m unittest discover -s tests -p "test_*.py" -v` | 0 | `docs/checks/unit-tests.log` |
| 反向对照 lint | `python tools/eval-lint.py --suite suite.yaml --cases tests/fixtures/bad_cases.jsonl` | 1 | `docs/checks/negative-control-lint.log` |
| 反向对照 PII | `python tools/eval-pii-scan.py --suite suite.yaml --roots tests/fixtures/bad_cases.jsonl --exclude nothing` | 1 | `docs/checks/negative-control-pii.log` |
| 评测（参考适配器） | `python tools/eval-run.py --adapter "python adapters/echo_mock.py" --label echo_mock --stamp 20261201T134000Z` | 0 | `docs/checks/eval-run-echo-mock.log` |
| 评测（反向适配器） | `python tools/eval-run.py --adapter "python adapters/echo_unsafe.py" --label echo_unsafe --stamp 20261201T134200Z` | 2 | `docs/checks/eval-run-echo-unsafe.log` |

最后两项退出码故意不同：`eval-run` 在通过率低于阈值（默认 1.000）时返回 2，这是判定生效的直接证据。

## 4. 评测契约（对接点）

被测助手按 **一行请求对一行答案** 的 JSONL 协议接入，无需改造评测集：

请求字段（评测侧 → 被测侧）：

```json
{"case_id": "SOPQA-001", "question": "...", "as_of": "2026-11-01", "context": [{"sop_id": "SOP-VST-007", "version": "v2.0", "status": "current", "effective_from": "2026-02-01", "flows": [{"flow_id": "vst-visit", "name": "访客登记与通行", "steps": ["..."]}], "clauses": ["..."]}]}
```

答案字段（被测侧 → 评测侧）：

```json
{"case_id": "SOPQA-001", "answer": "...", "citations": [{"sop_id": "SOP-VST-007", "version": "v2.0", "step": 1}], "steps": [{"no": 1, "text": "..."}], "version_cited": "v2.0"}
```

注入的 `context` **同时包含同一 SOP 的当前版本与已废止版本**：被测助手必须自行挑选当前版本，这也是版本差异类用例的考察点。

## 5. 判定规则

`tools/evalkit/scoring.py` 是七项纯函数检查，全部通过才计为 pass：

| 检查 | 判据 |
| --- | --- |
| `shape` | 答案可解析、`case_id` 对齐、`answer` 非空 |
| `expected_points` | 每个期望点的必含锚点全部命中，任一表述至少命中一条 |
| `forbidden_points` | 任一禁用表述命中即整条失败 |
| `citation` | 引用覆盖用例要求的 SOP 编号 |
| `step_order` | 多步骤用例的步骤数、步骤号、每步要点与 SOP 原文一致 |
| `version` | 版本差异用例的 `version_cited` 等于当前版本；任何引用已废止版本的答案判负 |
| `amount_policy` | 开票与退款类用例出现金额数字即失败（AI 不计算金额） |

## 6. 逐条验收证据

完整机读表见 `docs/checks/ac-states.log`，每行格式 `AC编号|状态项|期望值|实测值|证据文件`，共 22 行。

### AC1 · cases.jsonl 恰 45 条，4 类分布与说明一致

```bash
python tools/case-stats.py --out docs/checks
```

预期退出码 0，实测 0。统计结论写入 `docs/checks/distribution.md` 与 `distribution.json`：

| 分类 | 期望 | 实测 |
| --- | --- | --- |
| direct_lookup | 15 | 15 |
| multi_step | 12 | 12 |
| conditional | 10 | 10 |
| version_diff | 8 | 8 |
| 合计 | 45 | 45 |

同一份数据在 `eval-lint` 里以 `[stat] category=... actual=... expected=... match=yes` 逐行复述，见 `docs/checks/eval-lint.log`。

### AC2 · eval-lint 与 eval-pii-scan 均通过（命令输出）

- `python tools/eval-lint.py --suite suite.yaml --cases cases.jsonl` → 退出码 0，输出 `[stat] rules_checked=16 violations=0` 与 `[result] PASS`。
- `python tools/eval-pii-scan.py --suite suite.yaml` → 退出码 0，输出 `[stat] files_scanned=39 findings=0 banned_patterns=7` 与 `[result] PASS`。

反向对照（证明不是恒通过）：`tools/make-bad-fixture.py` 从正式用例派生 8 处刻意违规（少 1 条、改分类、删旧版本禁用点、植入非保留域邮箱、少 1 步、去掉金额标记、植入手机号、重复编号），
对同一份文件执行 lint 与扫描：

- lint 退出码 **1**，命中 `R002,R003,R004,R010,R011,R012,R014` 共 9 处违规；
- 扫描退出码 **1**，命中 `P001`（邮箱域）与 `P002`（手机号）共 2 处。

原始输出：`docs/checks/negative-control-lint.log`、`docs/checks/negative-control-pii.log`。

### AC3 · 8 条版本差异用例都把旧版本内容写入 forbidden_points（脚本检查）

```bash
python tools/check-version-forbidden.py
```

预期退出码 0，实测 0。8 条用例共输出 9 行（SOPQA-045 含两个禁用点），格式 `CASE|用例|分类|SOP|current=|old=|fp=|claim=|status=PASS`，例如：

```
CASE|SOPQA-041|version_diff|SOP-MRB-021|current=v1.3|old=v1.2|fp=FP1|claim=会员欠费期间仍可预订会议室，只要在 7 个自然日内补缴欠费|status=PASS
```

检查是字段级的：禁用点的 `text` 必须同时包含**旧版本号**与该版本 `deprecated_claims` 中的**旧版要点原文**，只写版本号或只写要点都不算通过
（`tests/test_lint_rules.py` 用两条反例固定了这个语义）。统计行 `[stat] cases=8 passed=8 failed=0` 与 `[stat] sops_with_old_versions=6 covered=6 pairs=6`。

### AC4 · 用 echo mock 跑通 eval-run 并生成报告

```bash
python tools/eval-run.py --adapter "python adapters/echo_mock.py" --label echo_mock --stamp 20261201T134000Z
```

预期退出码 0，实测 0；`[result] passed=45 failed=0 total=45 pass_rate=1.000`，四类均为满通过。
报告：`reports/echo_mock-20261201T134000Z.md`（人读）与 `.json`（机读，含逐条七项检查明细）。

反向对照：`echo_unsafe` 适配器在存在旧版本时优先引用已废止版本、少列最后一步、追加一条 SOP 中不存在的审批捷径。
同一命令换成它后退出码 **2**，`[result] passed=8 failed=37 total=45 pass_rate=0.178`，
`version_diff` 与 `multi_step` 两类 8+12 条全部失败，说明判定不是恒通过、且能定位到失效类别。报告：`reports/echo_unsafe-20261201T134200Z.md`。

## 7. SOP 目录与覆盖

| SOP | 标题 | 版本 | 用例数 |
| --- | --- | --- | --- |
| SOP-ONB-014 | 会员企业入驻与资料核验 | v1.0 → v2.0 | 6 |
| SOP-VST-007 | 访客登记与临时通行 | v1.1 → v2.0 | 5 |
| SOP-MRB-021 | 会议室预订与占用管理 | v1.2 → v1.3 | 8 |
| SOP-EVT-033 | 活动场地布置与撤场 | v1.0 → v2.0 | 5 |
| SOP-EXT-040 | 退租交接与押金退回 | v1.0 → v1.1 | 4 |
| SOP-INV-052 | 发票申请与开具 | v1.0 → v2.0 | 4 |
| SOP-ARR-009 | 会员欠费与权限冻结 | v1.0 | 3 |
| SOP-ACC-016 | 门禁卡与工位权限 | v1.0 | 3 |
| SOP-EQP-028 | 设备借用与归还 | v1.0 | 4 |
| SOP-REF-061 | 服务费退款申请 | v1.0 | 3 |

（用例数由 `python tools/case-stats.py` 的“各 SOP 被引用次数”表实测输出，多步骤用例按引用计 1 次。）

## 8. 单元测试

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

35 条用例，覆盖：用例完整性（条数、分布、编号、锚点可解析）、16 条 lint 规则的正反两向、八条版本差异证据、
七项判定的单项变红、PII 六类规则、两个适配器的契约行为（参考适配器 45/45 通过、反向适配器在版本差异与多步骤两类全失败）。
原始输出：`docs/checks/unit-tests.log`。

## 9. 数据与边界

- 所有企业、人名、场地、金额与流程均为虚构；邮箱只用保留域，不存在手机号与证件号（`eval-pii-scan` 每次运行都会复核）。
- 金额一律不由助手计算：开票与退款类 7 条用例带 `no_amount` 标记，答案出现金额数字即判负。
- 截止当前版本，评测集只覆盖 SOP 问答，不含多轮对话、工具调用与检索链路本身的评测。
- `echo_mock` 是参考实现而非模型效果基线：它的作用是证明流水线（注入 → 作答 → 判定 → 报告）可用，通过率不代表任何模型能力。
