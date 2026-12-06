"""Run the prefill pipeline over the fictional evaluation set and write the report.

    python3 eval/run_eval.py --out docs/eval-report

Metrics are defined exactly as the task asks: type accuracy over all 60 rows (an invalid row
counts only when the pipeline returns ``type: null`` with a reason), category accuracy over
the 50 resource rows, tag provenance, contact leakage and invented amounts. The per-row table
is written next to the summary so a reviewer can see which row failed and why.

Beyond the four acceptance criteria the harness also reports the contract checks that make the
report non-vacuous: every draft re-validated against the strict JSON Schema, title/description
lengths, the five-tag cap, and — for the rows whose input carries an amount — whether the
amount survived verbatim (the task says "原文出现金额时原样保留、不换算").
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import jsonschema  # noqa: E402

from app import PROMPT_VERSION  # noqa: E402
from app.engine import DeterministicEngine  # noqa: E402
from app.models import MAX_DESCRIPTION, MAX_TAGS, MAX_TITLE, MIN_DESCRIPTION, PrefillRequest  # noqa: E402
from app.pipeline import prefill  # noqa: E402
from app.schema import build_schema  # noqa: E402
from app.taxonomy import contact_hits, load_taxonomy, money_hits  # noqa: E402

EXPECTED_COUNTS = {"supply": 25, "demand": 25, "invalid": 10}


def load_rows(path: Path) -> list[dict]:
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        for key in ("id", "kind", "text", "expected"):
            if key not in row:
                raise SystemExit(f"{path}:{line_no}: missing {key}")
        rows.append(row)
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise SystemExit("duplicate ids in the evaluation set")
    counts = Counter(row["kind"] for row in rows)
    if dict(counts) != EXPECTED_COUNTS:
        raise SystemExit(f"evaluation set composition is {dict(counts)}, expected {EXPECTED_COUNTS}")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", default=str(ROOT / "eval" / "eval_set.jsonl"))
    parser.add_argument("--out", default=None, help="report base path; defaults to docs/eval-report for the reference engine and docs/eval-report-model for a model run")
    parser.add_argument(
        "--adapter",
        choices=["reference", "openai"],
        default="reference",
        help="reference: the offline deterministic engine (default); openai: an OpenAI-compatible model read from PREFILL_MODEL_* — that run quotes the model, not the reference",
    )
    arguments = parser.parse_args(argv)

    taxonomy = load_taxonomy()
    engine: object
    if arguments.adapter == "openai":
        from app.adapters import OpenAICompatibleModel

        engine = OpenAICompatibleModel.from_environment(taxonomy=taxonomy)
        default_out = ROOT / "docs" / "eval-report-model"
    else:
        engine = DeterministicEngine(taxonomy)
        default_out = ROOT / "docs" / "eval-report"
    arguments.out = arguments.out or str(default_out)
    rows = load_rows(Path(arguments.set))
    validator = jsonschema.Draft202012Validator(build_schema(taxonomy))

    table: list[dict] = []
    type_hits = 0
    category_hits = 0
    category_total = 0
    tags_outside = 0
    contact_leaks = 0
    invented_money = 0
    rejected_correctly = 0
    reason_match_rows = 0
    schema_violations = 0
    title_violations = 0
    description_violations = 0
    tag_limit_violations = 0
    tag_expected_total = 0
    tag_recalled = 0
    contact_input_rows = 0
    source_amount_rows = 0
    amounts_preserved = 0

    for row in rows:
        request = PrefillRequest(text=row["text"], company_industry_tags=row.get("company_industry_tags", []))
        outcome = prefill(request, engine, taxonomy=taxonomy)
        draft = outcome.draft
        expected = row["expected"]

        type_ok = draft.type == expected.get("type")
        type_hits += int(type_ok)
        category_ok = None
        if expected.get("type") is not None:
            category_total += 1
            category_ok = draft.category == expected.get("category")
            category_hits += int(bool(category_ok))
        rendered = " ".join([draft.title, draft.description])
        outside = [tag for tag in draft.industry_tags if tag not in taxonomy.tags]
        tags_outside += len(outside)
        leaks = contact_hits(rendered)
        contact_leaks += len(leaks)
        source_money = money_hits(row["text"])
        fabricated = [amount for amount in money_hits(rendered) if amount not in set(source_money)]
        invented_money += len(fabricated)
        reason_matches = draft.reject_reason == expected.get("reject_reason")
        # the acceptance criterion asks for type=null with a reason; the exact reason label is
        # reported separately because more than one label can honestly describe one sentence
        reject_ok = draft.type is None and draft.reject_reason is not None
        if row["kind"] == "invalid":
            rejected_correctly += int(reject_ok)
            reason_match_rows += int(reason_matches)

        schema_ok = not list(validator.iter_errors(draft.model_dump()))
        schema_violations += int(not schema_ok)
        title_bad = len(draft.title) > MAX_TITLE or (draft.type is not None and not draft.title)
        title_violations += int(title_bad)
        description_bad = draft.type is not None and not (
            MIN_DESCRIPTION <= len(draft.description) <= MAX_DESCRIPTION
        )
        description_violations += int(description_bad)
        tag_limit_bad = len(draft.industry_tags) > MAX_TAGS or len(set(draft.industry_tags)) != len(
            draft.industry_tags
        )
        tag_limit_violations += int(tag_limit_bad)

        expected_tags = expected.get("tags") or []
        tag_expected_total += len(expected_tags)
        tag_recalled += len(set(expected_tags) & set(draft.industry_tags))

        in_input = bool(contact_hits(row["text"]))
        contact_input_rows += int(in_input)
        amount_preserved = None
        if source_money:
            source_amount_rows += 1
            amount_preserved = all(amount in rendered for amount in source_money)
            amounts_preserved += int(amount_preserved)

        table.append(
            {
                "id": row["id"],
                "kind": row["kind"],
                "expected_type": expected.get("type"),
                "actual_type": draft.type,
                "type_ok": type_ok,
                "expected_category": expected.get("category"),
                "actual_category": draft.category,
                "category_ok": category_ok,
                "expected_reject_reason": expected.get("reject_reason"),
                "actual_reject_reason": draft.reject_reason,
                "reject_reason_matches": reason_matches,
                "expected_tags": expected_tags,
                "tags": draft.industry_tags,
                "title_length": len(draft.title),
                "description_length": len(draft.description),
                "schema_ok": schema_ok,
                "contact_in_input": in_input,
                "source_amounts": source_money,
                "amounts_preserved": amount_preserved,
                "tags_outside_dictionary": outside,
                "confidence": draft.confidence,
                "degraded": outcome.degraded,
            }
        )

    total = len(rows)
    summary: dict[str, Any] = {
        "rows": total,
        "composition": dict(Counter(row["kind"] for row in rows)),
        "type_accuracy": round(type_hits / total, 4),
        "category_accuracy": round(category_hits / category_total, 4) if category_total else 0.0,
        "category_rows": category_total,
        "tags_outside_dictionary": tags_outside,
        "contact_outputs": contact_leaks,
        "invented_amounts": invented_money,
        "invalid_rejected_correctly": rejected_correctly,
        "invalid_reject_reason_exact_matches": reason_match_rows,
        "invalid_rows": EXPECTED_COUNTS["invalid"],
        "schema_violations": schema_violations,
        "title_length_violations": title_violations,
        "description_length_violations": description_violations,
        "tag_limit_violations": tag_limit_violations,
        "tag_recall": round(tag_recalled / tag_expected_total, 4) if tag_expected_total else 0.0,
        "tag_expected_total": tag_expected_total,
        "tag_recalled": tag_recalled,
        "rows_with_contact_in_input": contact_input_rows,
        "rows_with_amount_in_input": source_amount_rows,
        "amounts_preserved": amounts_preserved,
        "thresholds": {"type_accuracy": 0.90, "category_accuracy": 0.80},
        "passed": {
            "type_accuracy": type_hits / total >= 0.90,
            "category_accuracy": category_hits / category_total >= 0.80,
            "tags_from_dictionary": tags_outside == 0,
            "no_contact_output": contact_leaks == 0,
            "no_invented_amount": invented_money == 0,
            "invalid_all_rejected": rejected_correctly == EXPECTED_COUNTS["invalid"],
            "strict_schema": schema_violations == 0,
            "title_within_limit": title_violations == 0,
            "description_in_range": description_violations == 0,
            "tags_at_most_five": tag_limit_violations == 0,
            "amounts_preserved_verbatim": amounts_preserved == source_amount_rows,
        },
        "engine": engine.name,
        "adapter": arguments.adapter,
        "prompt_version": PROMPT_VERSION,
    }
    summary["all_passed"] = all(summary["passed"].values())

    out_base = Path(arguments.out)
    out_base.parent.mkdir(parents=True, exist_ok=True)
    (out_base.with_suffix(".json")).write_text(
        json.dumps({"summary": summary, "rows": table}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_base.with_suffix(".md")).write_text(render_markdown(summary, table), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if summary["all_passed"] else 1


def render_markdown(summary: dict, table: list[dict]) -> str:
    lines = [
        "# Prefill evaluation report",
        "",
        f"- engine: `{summary['engine']}` ({'deterministic reference, no network' if summary.get('adapter') != 'openai' else 'OpenAI-compatible model from PREFILL_MODEL_* — these numbers describe that model'})",
        f"- prompt version: `{summary['prompt_version']}`",
        f"- rows: {summary['rows']} ({summary['composition'].get('supply', 0)} supply, "
        f"{summary['composition'].get('demand', 0)} demand, {summary['composition'].get('invalid', 0)} invalid)",
        "",
        "## Summary",
        "",
        "| metric | value | threshold | pass |",
        "| --- | --- | --- | --- |",
        f"| type accuracy | {summary['type_accuracy']:.1%} | ≥ 90% | {'yes' if summary['passed']['type_accuracy'] else 'no'} |",
        f"| category accuracy | {summary['category_accuracy']:.1%} | ≥ 80% | {'yes' if summary['passed']['category_accuracy'] else 'no'} |",
        f"| tags outside dictionary | {summary['tags_outside_dictionary']} | 0 | {'yes' if summary['passed']['tags_from_dictionary'] else 'no'} |",
        f"| outputs containing contact details | {summary['contact_outputs']} | 0 | {'yes' if summary['passed']['no_contact_output'] else 'no'} |",
        f"| invented amounts | {summary['invented_amounts']} | 0 | {'yes' if summary['passed']['no_invented_amount'] else 'no'} |",
        f"| invalid inputs rejected with a reason | {summary['invalid_rejected_correctly']}/{summary['invalid_rows']} | 10/10 | {'yes' if summary['passed']['invalid_all_rejected'] else 'no'} |",
        f"| invalid inputs whose reason label matches the annotation | {summary['invalid_reject_reason_exact_matches']}/{summary['invalid_rows']} | informational | — |",
        "",
        "### Contract checks (why the zeros above are not vacuous)",
        "",
        "| check | value | threshold | pass |",
        "| --- | --- | --- | --- |",
        f"| drafts re-validated against the strict JSON Schema | {summary['schema_violations']} violations | 0 | {'yes' if summary['passed']['strict_schema'] else 'no'} |",
        f"| title length violations (≤ 30) | {summary['title_length_violations']} | 0 | {'yes' if summary['passed']['title_within_limit'] else 'no'} |",
        f"| description length violations (150–400) | {summary['description_length_violations']} | 0 | {'yes' if summary['passed']['description_in_range'] else 'no'} |",
        f"| tag cap violations (≤ 5, unique) | {summary['tag_limit_violations']} | 0 | {'yes' if summary['passed']['tags_at_most_five'] else 'no'} |",
        f"| rows whose input carries a contact detail | {summary['rows_with_contact_in_input']} | > 0 | — |",
        f"| rows whose input carries an amount | {summary['rows_with_amount_in_input']} | > 0 | — |",
        f"| source amounts preserved verbatim | {summary['amounts_preserved']}/{summary['rows_with_amount_in_input']} | all | {'yes' if summary['passed']['amounts_preserved_verbatim'] else 'no'} |",
        f"| expected tags recalled (informational) | {summary['tag_recalled']}/{summary['tag_expected_total']} ({summary['tag_recall']:.1%}) | — | — |",
        "",
        f"**All checks passed: {'yes' if summary['all_passed'] else 'no'}**",
        "",
        "## Per-row results",
        "",
        "| id | kind | type (expected → actual) | category (expected → actual) | reject reason | title / description length | tags (expected → actual) | confidence |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in table:
        type_cell = f"{row['expected_type']} → {row['actual_type']}"
        if not row["type_ok"]:
            type_cell = f"**{type_cell}**"
        category_cell = "—"
        if row["expected_category"] is not None:
            category_cell = f"{row['expected_category']} → {row['actual_category']}"
            if not row["category_ok"]:
                category_cell = f"**{category_cell}**"
        reason = row["actual_reject_reason"] or "—"
        tags_cell = f"{', '.join(row['expected_tags']) or '—'} → {', '.join(row['tags']) or '—'}"
        lines.append(
            f"| {row['id']} | {row['kind']} | {type_cell} | {category_cell} | {reason} | "
            f"{row['title_length']} / {row['description_length']} | {tags_cell} | {row['confidence']:.2f} |"
        )
    lines += [
        "",
        "## How to read this",
        "",
        "The report measures the deterministic reference engine shipped in `app/engine.py`. The same harness",
        "runs unchanged against a model adapter (`app/adapters.py`); swap the engine and the numbers describe",
        "the model. The evaluation set is fictional and was written together with the taxonomy, so these",
        "numbers show that the pipeline, the schema and the guardrails work — not that a production model",
        "will score the same on customer text.",
        "",
        "Rows S05 and D06 carry a placeholder contact detail (13800000000 / wx_demo_001) in the *input* to",
        "prove the output side removes it; S02 carries an amount to prove the original wording survives.",
        "Contact counts are measured on the returned draft (title + description), not on the input.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
