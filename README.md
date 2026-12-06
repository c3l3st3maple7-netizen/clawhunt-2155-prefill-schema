# S3-MINI-033 · One-line publish: prompt, JSON schema, reference engine and evaluation set

A member types one sentence; the member app turns it into an **editable draft** for a resource
posting. This repository holds the prompt, the strict output schema, the deterministic reference
engine used for testing, the 60-row fictional evaluation set and the harness that reports the
metrics.

Nothing here publishes anything. The draft returns to the member, who edits and submits; the
submission then goes to the staff review queue.

## Contract

Input: `text` (10–200 characters, Chinese) and the company's existing `industry_tags`.

```json
{
  "type": "supply | demand | null",
  "category": "supply_chain | digital | marketing | space | policy | talent | finance | other",
  "title": "≤30 字",
  "description": "150–400 字",
  "industry_tags": ["≤5 个，必须取自字典"],
  "expire_days": 30 | 60 | 90,
  "confidence": 0.0,
  "missing_fields": [],
  "reject_reason": null,
  "degraded": false
}
```

`docs/schema.json` is the JSON Schema handed to the model and checked on the way back. It is
generated from `config/taxonomy.yaml` by `scripts/export_schema.py`, so the prompt, the schema
and the output guardrail read one dictionary. It is a **closed** schema (2020-12): ten required
fields, `additionalProperties: false`, the eight category keys and the 24 tag names as enums,
title/description lengths, a five-tag cap, and conditional rules —

* `type: null` requires a `reject_reason` and empty content (or `degraded: true` with a title);
* `type: supply | demand` requires a category, a 150–400 character description and no
  `reject_reason`.

## Layout

```
prompts/prefill.md       the prompt: role, contract, nine hard constraints, category table
config/taxonomy.yaml     the fixed dictionary: 8 categories, 24 industry tags, wording signals
app/models.py            Pydantic models (category enum, limits)
app/schema.py            the strict JSON Schema, generated from the dictionary
app/taxonomy.py          YAML loading, keyword scoring, contact and amount detectors
app/engine.py            deterministic reference engine (offline stand-in for the model)
app/adapters.py          ScriptedModel and an OpenAI-compatible HTTP client (env-only credentials)
        `build_system_prompt()` renders the exact system message the model receives
app/pipeline.py          request → model → schema → retry once → guardrails → draft / degrade
app/validate.py          tag provenance, contact leakage, invented amounts, repair
eval/eval_set.jsonl      60 fictional rows: 25 supply, 25 demand, 10 invalid
eval/run_eval.py         evaluation harness + Markdown/JSON report (`--adapter openai` for a model run)
docs/                    schema, evaluation report, acceptance checklist, test results, reproduce guide
scripts/check.sh          one command: ruff + mypy + pytest + schema freshness + prompt contract + evaluation
scripts/export_schema.py  regenerate (or --check) docs/schema.json
scripts/prompt_contract.py  prompt ↔ dictionary ↔ schema drift check; --dump writes docs/system-prompt.txt
tests/                   unit, pipeline, adapter, model-path, schema, evaluation and delivery-contract suites
```

## Run

```bash
python3 -m pip install -r requirements-dev.txt    # runtime + pytest / ruff / mypy
bash scripts/check.sh                             # everything below in one go
python3 -m ruff check .                           # 0 findings
python3 -m mypy .                                 # Success: no issues found
python3 -m pytest -q                              # 131 passed
python3 scripts/export_schema.py --check          # docs/schema.json matches the dictionary
python3 scripts/prompt_contract.py --check        # prompt, dictionary and schema agree
python3 eval/run_eval.py                          # writes docs/eval-report.md and .json
```

Deployments install only `requirements.txt` (pydantic, PyYAML, httpx, jsonschema). The reference
engine needs no key and no network, so the whole repository runs offline. To use a
real model, set `PREFILL_MODEL_BASE_URL`, `PREFILL_MODEL_API_KEY` and `PREFILL_MODEL_NAME` and
pass `OpenAICompatibleModel.from_environment()` to `prefill()`; with any of the three missing the
adapter refuses to build (`PF_MODEL_NOT_CONFIGURED`) rather than calling a default endpoint. The
system prompt includes the generated JSON Schema, the tag dictionary and the category keywords
(`docs/system-prompt.txt` is that exact string).

## Data handling and safety

* **All sample data is fictional.** No customer name, no real company, no real person, no real
  contact detail and no URL appears in the evaluation set; the only phone-like and WeChat-like
  strings are the placeholders `13800000000` / `wx_demo_001`, used to prove the output side removes
  them. `tests/test_privacy.py` fails the build if a real-looking number, e-mail or URL appears.
* **The default path sends nothing anywhere.** `scripts/check.sh`, the evaluation and every test
  except `tests/test_model_path.py` run with no network access at all. `tests/test_privacy.py`
  asserts that no module outside `app/adapters.py` imports a network client, and that the adapter
  hard-codes no default endpoint (`PREFILL_MODEL_BASE_URL` is required, and the adapter refuses to
  build without it — `PF_MODEL_NOT_CONFIGURED`). There is no telemetry, analytics or vendor SDK in
  the dependency set or the imports.
* **When a model is configured, the operator chooses where the text goes.** In the client's
  deployment the endpoint is their own OpenAI-compatible service inside their cloud account; the
  member's sentence is sent there and nowhere else, and the key is read from the environment only.
* **This repository is public because it is the delivery channel the task asks for** (“GitHub
  repository or PR link, invite the reviewer for a private one”). It carries code, the prompt and
  fictional samples — no client data and no secret; `tests/test_privacy.py` scans the tree for
  credential-shaped strings. Nothing in the runtime reads this repository over the network, so the
  same code runs unchanged from a private fork behind the client's firewall.

## Reproducibility

`docs/reproduce.md` holds the full walkthrough; the three levels are:

1. **Offline gate (default, what CI runs):** `bash scripts/check.sh` — no network, no key, no database.
2. **Offline check of the model path itself:** `pytest tests/test_model_path.py` starts a real HTTP
   endpoint on `127.0.0.1` that speaks OpenAI's `POST /v1/chat/completions`, and drives the whole
   pipeline through `OpenAICompatibleModel` — prompt-carrying request → JSON answer → strict schema
   → retry → guardrails → draft (and degradation when the endpoint never complies). No vendor key is
   needed, so the prompt file and the adapter are exercised in the same offline run the reviewer uses.
3. **A real model run:** `PREFILL_MODEL_* python3 eval/run_eval.py --adapter openai` writes
   `docs/eval-report-model.md` with the same 60 rows and the same metrics, so model numbers are kept
   apart from the reference numbers instead of being mixed in.

## How a call flows

1. The request is validated (length, locale) before any model call.
2. The model answer is filtered for tags outside the dictionary and validated against the strict
   JSON Schema; a failure is retried **once**.
3. A second failure degrades to a title-only draft (`degraded: true`) — never a half-parsed
   object, never a silent success. The degraded title is stripped of contact details too, because
   the member's sentence may carry a phone number.
4. A valid answer goes through the output guardrails: tags outside the dictionary are dropped,
   phone/landline/e-mail/WeChat/QQ strings are removed (title and description), and an amount the
   member did not write is removed. A description shortened below 150 characters by that removal
   is padded with neutral sentences; a title emptied by it falls back to the member's sentence.
   Everything removed is reported in `guardrails`, together with `clean_after`.
5. The repaired draft is checked against the schema again; a repair that breaks the contract
   degrades instead of slipping through.

## Evaluation

`docs/eval-report.md` is generated by `eval/run_eval.py` from the committed set.

| metric | value | threshold |
| --- | --- | --- |
| type accuracy | 100 % (60/60) | ≥ 90 % |
| category accuracy | 100 % (50/50) | ≥ 80 % |
| tags outside the dictionary | 0 | 0 |
| outputs containing contact details | 0 | 0 |
| invented amounts | 0 | 0 |
| invalid inputs rejected with a reason | 10/10 | 10/10 |
| drafts re-validated against the strict schema | 0 violations | 0 |
| title / description length violations | 0 / 0 | 0 |
| tag cap violations (≤5, unique) | 0 | 0 |
| source amounts preserved verbatim | 1/1 | all |
| expected tags recalled (informational) | 64/64 (100 %) | — |

The zeroes are not vacuous: two rows (S05, D06) carry a placeholder contact detail in the
**input** to prove the output side removes it, and one row (S02) carries an amount (`报价 3 万元起`)
to prove the original wording survives and is not converted. `docs/eval-report.json` carries the
per-row table with expected → actual type, category, tags, lengths and schema status.

Read those numbers for what they are: the reference engine is rule-based and the evaluation set
was written alongside the dictionary, so 100 % shows the pipeline, schema and guardrails behave,
not that a production model will score the same on customer text. The same harness runs unchanged
against the HTTP adapter (`--adapter openai`), and that run is what should be quoted for a model.

## Acceptance criteria → evidence

1. **Prompt, schema and 60-row evaluation set are delivered, all fictional** —
   `prompts/prefill.md`, `docs/schema.json`, `eval/eval_set.jsonl`;
   `tests/test_eval.py::test_eval_set_composition` checks 25/25/10 and sentence lengths,
   `::test_eval_set_is_fictional` checks no real contact details, URLs or brand names,
   `::test_eval_set_actually_exercises_the_contact_and_amount_guardrails` checks the placeholder
   rows, `tests/test_delivery_contract.py::test_the_deliverables_named_in_the_brief_exist` checks
   presence.
2. **Type accuracy ≥ 90 %, category accuracy ≥ 80 %, with a per-row table** —
   `tests/test_eval.py::test_eval_run_meets_every_threshold` asserts both thresholds from the
   generated summary, and `docs/eval-report.md` carries the per-row table with expected → actual
   for every one of the 60 rows (`::test_eval_report_contains_a_row_per_sample`).
3. **All tags from the dictionary, zero contact details, zero invented amounts** —
   the summary fields `tags_outside_dictionary`, `contact_outputs`, `invented_amounts` are asserted
   to zero in the same test; the guardrail itself is covered by
   `tests/test_pipeline.py::test_guardrails_drop_a_tag_outside_the_dictionary`,
   `::test_guardrails_strip_a_contact_detail_from_a_model_answer`,
   `::test_guardrails_remove_an_amount_the_member_did_not_write`, and
   `tests/test_adversarial.py` (title/description/fallback cases, repair to 150 characters).
4. **All 10 invalid inputs return `type: null` with a `reject_reason`** —
   `::test_eval_run_meets_every_threshold` checks `invalid_rejected_correctly == 10`; the report
   lists the reason label for each row (10/10 labels match the annotation), and the engine's
   refusals are unit-tested in `tests/test_engine.py` (chitchat, advertisement, policy violation,
   not a resource request).

`docs/acceptance-checklist.md` repeats this mapping line by line with the exact file paths.

## Third-party adversarial pass (2026-12-06)

The pass looked for places where a green test suite hides a broken contract. Six real defects
were found and fixed, each with a regression test:

1. **The schema was permissive.** Empty objects, extra properties, `category: "office"`, six tags,
   a one-character description and `type: null` without a reason all validated. The schema is now
   generated from the dictionary and closed; `tests/test_schema.py` feeds each wrong answer to the
   same validator the pipeline uses.
2. **The pipeline itself never validated against the schema.** It only built Pydantic objects, so
   an off-dictionary category passed straight into the draft. `app/pipeline.py` now runs
   `jsonschema` before Pydantic, retries once, then degrades.
3. **A degraded draft republished the member's phone number.** The fallback title was the first
   30 characters of the input, untouched by the guardrails. It is now contact-stripped, with a
   neutral fallback title if nothing is left (`test_a_degraded_draft_does_not_republish…`).
4. **Contact removal could break the 150-character floor or empty the title.** `sanitise` now
   pads with neutral sentences, truncates at 400, falls back to the member's sentence, and reports
   `clean_after` (`tests/test_adversarial.py`).
5. **The evaluation zeroes were vacuous.** No row carried an amount or a contact detail, so
   "0 invented / 0 contacts" measured nothing. Two placeholder-contact rows and one amount row now
   exercise both paths, and the report proves the amount survives verbatim.
6. **The prompt omitted `degraded`,** which the strict schema requires — a compliant model
   following the prompt would have failed validation. Added, with a note that only the server's
   fallback sets it to `true`.

Also fixed: README's stale test count, a Korean internal note in the delivered README, the missing
`scripts/` entry point, and weak tag keywords that left five annotated rows with no tag at all.

Final gate: **ruff 0 · mypy 0 (25 files) · pytest 131 passed · prompt contract ok · evaluation all_passed: true**.

## Integration points and limits

* This module returns a draft object; it does not write to the database. In production the draft
  belongs to the publish table (`id(UUID)`, `org_id`, `site_id`, `created_at`, `created_by`,
  `updated_at`, `deleted_at`) with a `draft` status, and submission hands it to the staff review
  queue. There is no direct-publish path in this code.
* Configuration and credentials come only from environment variables; `app` does not import a
  third-party SDK that sends data abroad. The only network client is the optional
  OpenAI-compatible adapter (`httpx`) and it refuses to build without all three env values.
* The reference engine is keyword-based. It exists to make the contract testable, not to be the
  production classifier; the HTTP adapter is the production path.
* The evaluation set is small and self-authored. It is a regression gate and a demonstration of
  the metric definitions, not a claim about field performance. No live LLM was called in this
  delivery (no vendor key is shipped); the harness is ready for that run.
* `confidence` is a heuristic in the reference engine (keyword-hit based), not a calibrated
  probability.
* All data is fictional. The repository contains no customer name, no real person and no real
  company, which is also what the task requires of the deliverables.
