# 复现说明（离线可跑 / 真实模型可切换）

本仓库有三层可复现路径。**默认路径完全离线**：不需要外网、不需要任何厂商密钥、不需要数据库，
CI 与本地跑的是同一条命令。

## 1. 离线全量门禁（评审默认路径）

```bash
python3 -m pip install -r requirements-dev.txt
bash scripts/check.sh
```

依次执行并各自打印结果：

| 步骤 | 命令 | 期望输出 |
| --- | --- | --- |
| lint | `python3 -m ruff check .` | `All checks passed!` |
| 类型 | `python3 -m mypy .` | `Success: no issues found` |
| 单测+端到端 | `python3 -m pytest` | 全绿（含下面第 2 层的模型路径测试） |
| Schema 新鲜度 | `python3 scripts/export_schema.py --check` | `docs/schema.json matches the dictionary` |
| 提示词↔Schema 一致性 | `python3 scripts/prompt_contract.py --check` | `prompt contract ok: 8 categories, 24 tags, 10 required fields` |
| 评测 | `python3 eval/run_eval.py` | `"all_passed": true`，并写出 `docs/eval-report.md/.json` |

`docs/test-results.txt` 是干净 venv 下的实跑原文。

## 2. 离线验证「模型路径」本身（不需要厂商）

评审关心的是：报告里的数字证明的是参考引擎，还是整条 AI 预填链路？这一层回答它。

```bash
python3 -m pytest tests/test_model_path.py -q
python3 scripts/prompt_contract.py --dump docs/system-prompt.txt
```

- `tests/test_model_path.py` 在 `127.0.0.1` 上起一个**真的 HTTP 服务**（实现 OpenAI 兼容的
  `POST /v1/chat/completions`），用 `OpenAICompatibleModel` 走完整链路：
  请求 → 带提示词的 HTTP 调用 → JSON 回答 → 严格 Schema → guardrail → 草稿。
  它断言：系统消息就是 `prompts/prefill.md` 原文 + 标签字典 + 生成的 JSON Schema；回答越出字典
  （`category:"office"`）会在**真实往返**中被重试一次；两次都不合契约时降级且降级标题不含手机号；
  适配器只请求调用方配置的地址，不带默认外网端点。
  这一层不需要密钥，因此「没有外部模型访问就无法验证提示词」的问题在离线 CI 里已经消掉。
- `docs/system-prompt.txt` 是模型实际收到的完整系统消息（提示词 + 24 个标签 + 8 个分类关键词 + Schema），
  可直接与 `prompts/prefill.md`、`docs/schema.json` 对照。

## 3. 用真实模型跑同一套评测

```bash
export PREFILL_MODEL_BASE_URL="https://<your-openai-compatible-endpoint>/v1"
export PREFILL_MODEL_API_KEY="<your-key>"
export PREFILL_MODEL_NAME="<model-name>"
python3 eval/run_eval.py --adapter openai
# → docs/eval-report-model.md / .json（默认输出名与参考引擎报告区分开）
```

同一份 60 条评测集、同一套指标、同一套 Schema 与 guardrail，只是把引擎换成真实模型。
该运行的数值取决于模型本身，**不应**与仓库里提交的参考引擎报告混用；需要时把
`docs/eval-report-model.md` 一并提交或贴出。

## 报告里那组 100% 到底证明什么

- 证明：提示词、严格 Schema、重试/降级、输出 guardrail（联系方式、编造金额、字典外标签、
  长度与标签上限）按契约工作；60 条评测集的指标口径可复现，逐条表可核对。
- 不证明：某个真实 LLM 在客户文本上的准确率。参考引擎是关键词/规则实现，评测集与字典同时编写，
  所以这组数字是**回归门槛**，不是现场效果承诺。真实模型的数字请看第 3 层。
- 本次交付**没有调用任何真实 LLM**（交付环境不含厂商密钥），这一点在 README「已知边界」里同样写明。
