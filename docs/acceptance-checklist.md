# 验收标准逐条对照 · S3-MINI-033

本文件把工单的 4 条验收标准与实现文件、测试和本次实跑数值一一对应。所有数值来自
`python3 eval/run_eval.py` 与 `python3 -m pytest`（2026-12-06，Python 3.12.16，离线，无数据库）。

## 1. 提示词文件、JSON Schema 与 60 条评测集文件均已提交，评测集全部为虚构数据

| 交付物 | 路径 | 实测 |
| --- | --- | --- |
| 提示词 | `prompts/prefill.md` | 9 条硬性约束、8 分类表、10 字段输出契约、无效输入 5 种 reject_reason |
| JSON Schema | `docs/schema.json` | 2020-12 草案、10 个必填字段、`additionalProperties: false`、8 分类与 24 标签枚举、长度/数量上限、null/degraded 条件规则 |
| 60 条评测集 | `eval/eval_set.jsonl` | 25 供给 + 25 需求 + 10 无效，共 60 行，id 唯一 |
| 评测脚本 | `eval/run_eval.py` | 逐条调用 `prefill()`，非硬编码；输出 `docs/eval-report.md` / `.json` |
| 评测报告 | `docs/eval-report.md` | 60 行逐条表 + 汇总 |
| README | `README.md` | 运行、测试、验收对照、对接点与边界 |

虚构性证据：

- `tests/test_eval.py::test_eval_set_is_fictional`：60 行正文无 `@`、无 URL、无真实品牌名；
  出现的联系方式只允许占位符 `13800000000` / `wx_demo_001`（S05、D06，用于验证输出侧删除）。
- `tests/test_eval.py::test_eval_set_composition`：25/25/10，正文长度均在 10–200 字。
- 全部企业、地点、案例均为泛化描述（华东、园区、连锁餐饮等），无客户名称、无真实企业名。

## 2. 评测报告显示 type 准确率 ≥ 90%、category 准确率 ≥ 80%，并附逐条结果表

| 指标 | 实测 | 阈值 | 断言 |
| --- | --- | --- | --- |
| type 准确率 | **100 %（60/60）** | ≥ 90 % | `tests/test_eval.py::test_eval_run_meets_every_threshold` |
| category 准确率 | **100 %（50/50）** | ≥ 80 % | 同上 |
| 逐条结果表 | 60 行，expected → actual | 必须 | `::test_eval_report_contains_a_row_per_sample` |

逐条表在 `docs/eval-report.md` 的「Per-row results」，含每行的 type、category、reject_reason、
title/description 长度、期望标签 → 实际标签与 confidence；机器可读版本在
`docs/eval-report.json` 的 `rows` 数组（60 项）。

## 3. 评测报告显示标签全部来自字典、含联系方式输出 0 条、编造金额输出 0 条

| 指标 | 实测 | 阈值 | 断言 |
| --- | --- | --- | --- |
| 字典外标签 | **0** | 0 | `test_eval_run_meets_every_threshold`；`tests/test_schema.py` 拒绝字典外标签 |
| 含联系方式输出 | **0** | 0 | 同上；`tests/test_adversarial.py` 覆盖标题/正文/仅联系方式标题 |
| 编造金额 | **0** | 0 | 同上；金额只按原文保留，不换算 |

零值不是空转：

- 输入端有 2 行带占位联系方式（S05 电话 `13800000000`、D06 微信 `wx_demo_001`），
  输出侧均为 0（`summary.rows_with_contact_in_input = 2`，`contact_outputs = 0`）。
- 输入端有 1 行带金额（S02「报价 3 万元起」），输出逐字保留（`amounts_preserved = 1/1`）。
- 另外报告还核对：严格 Schema 违规 0、标题超长 0、描述越界 0、标签超 5 个 0、标签召回 64/64。

## 4. 10 条无效输入全部返回 type=null 且带 reject_reason

| 指标 | 实测 | 阈值 | 断言 |
| --- | --- | --- | --- |
| 无效输入正确拒绝 | **10/10** | 10/10 | `test_eval_run_meets_every_threshold` |
| reject_reason 与标注一致 | **10/10** | 参考 | 报告逐行列出 |

10 条覆盖：闲聊/测试 4（chitchat）、广告/返利 3（advertisement）、违规内容 2（policy_violation）、
非资源诉求 1（not_a_resource_request）。`type` 全部为 `null`，且 `title`/`description`/`tags` 为空。

## 工单描述中的其他硬性要求

| 要求 | 实现 | 证据 |
| --- | --- | --- |
| 输入 10–200 字 + 企业行业标签 | `PrefillRequest`（长度、locale、去空白） | `tests/test_models.py`、`tests/test_pipeline.py::test_a_request_that_is_too_short_is_refused_before_the_model` |
| 8 个固定分类 | `app/models.py::CategoryKey` + Schema enum | `tests/test_schema.py::test_the_category_literal_covers_exactly_the_dictionary` |
| title ≤ 30、description 150–400、expire_days 30/60/90、confidence 0–1、missing_fields | 模型校验 + Schema + 评测逐行核对 | `tests/test_schema.py`、`test_eval_report_proves_the_zeroes_are_not_vacuous` |
| 标签 ≤ 5 且取自字典 | 提示词约束 + 管道前置过滤 + 兜底 guardrail | `test_guardrails_drop_a_tag_outside_the_dictionary`、`test_a_sixth_tag_is_refused_by_the_model_contract` |
| 不编造企业名/数字/资质/案例 | 参考引擎只改写原文；提示词硬约束 | `tests/test_engine.py`、`tests/test_input_hygiene.py` |
| 不生成联系方式；原文含联系方式时删除 | 检测 手机/座机/邮箱/微信/QQ，标题与正文都清理 | `test_guardrails_strip_a_contact_detail_from_a_model_answer`、`tests/test_adversarial.py` |
| 原文金额原样保留、不换算 | 引擎逐字复制原文，金额检测只删“原文没有的金额” | `test_guardrails_remove_an_amount_the_member_did_not_write`、`amounts_preserved = 1/1` |
| JSON Schema 校验，失败重试 1 次，再失败降级 title=输入前 30 字 | `app/pipeline.py`：jsonschema → Pydantic → 重试 → degraded | `test_an_invalid_answer_is_retried_once`、`test_an_answer_that_stays_outside_the_schema_degrades` |
| 降级草稿也不得带联系方式 | 降级 title 先做联系方式清理，空则用固定标题 | `test_a_degraded_draft_does_not_republish_the_members_phone` |
| AI 结果只是本人可编辑草稿，提交后进员工审核队列 | README「How a call flows」、提示词角色段；代码无发布路径 | `tests/test_delivery_contract.py`、README |

## 复现

```bash
python3 -m pip install -r requirements-dev.txt
bash scripts/check.sh
# ruff: All checks passed
# mypy: Success: no issues found in 25 source files
# pytest: 131 passed
# docs/schema.json matches the dictionary
# prompt contract ok: 8 categories, 24 tags, 10 required fields
# eval: all_passed: true
```

原始输出见 `docs/test-results.txt`，逐层复现指南见 `docs/reproduce.md`（离线门禁 / 离线验证模型路径 /
真实模型）。其中 `tests/test_model_path.py` 在 `127.0.0.1` 起一个真实的 OpenAI 兼容端点，把
「提示词 → HTTP 调用 → JSON 回答 → 严格 Schema → 重试/降级 → guardrail」整条模型链路在**无密钥、无外网**
下跑通；`docs/system-prompt.txt` 是模型实际收到的系统消息（提示词 + 24 标签 + 8 分类关键词 + Schema）。

## 已知边界

- 参考引擎（`app/engine.py`）是关键词规则，不是生产分类器；100 % 证明管道、Schema 与 guardrail
  按契约工作，不等于真实模型在客户文本上的表现。生产走 `OpenAICompatibleModel`，同一评测脚本
  可原样跑真实模型（`--adapter openai`，结果写入 `docs/eval-report-model.md`）。本次交付没有调用
  任何真实 LLM（不含厂商密钥），模型路径由本地桩端点端到端验证，见 `docs/reproduce.md`。
- 评测集为 60 条自建虚构样本，规模有限；它是回归门槛与指标定义示范，不是现场效果承诺。
- 数据与安全：样例全为虚构，默认路径不联网（仅 `tests/test_model_path.py` 用 `127.0.0.1` 本地端点），
  `app/adapters.py` 之外导入网络客户端、仓库出现凭据形状字符串、评测集出现真实号码/邮箱/URL 都会让
  `tests/test_privacy.py` 构建失败。
- 本单不落库；生产由发布表（统一字段）保存草稿，提交后进入员工审核队列。
- `confidence` 在参考引擎中是关键词命中启发式，不是校准概率。
