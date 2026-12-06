"""The evaluation harness itself: composition, thresholds, contract checks and the report."""

from __future__ import annotations

import json
import re

from app.taxonomy import contact_hits, load_taxonomy
from eval import run_eval

TAXONOMY = load_taxonomy()
PLACEHOLDER_CONTACTS = {"13800000000", "wx_demo_001"}
REAL_BRANDS = ("阿里巴巴", "腾讯", "字节跳动", "华为", "京东", "美团", "滴滴", "小米", "百度")


def test_eval_set_composition(eval_rows):
    kinds = [row["kind"] for row in eval_rows]
    assert len(eval_rows) == 60
    assert kinds.count("supply") == 25
    assert kinds.count("demand") == 25
    assert kinds.count("invalid") == 10
    assert all(10 <= len(row["text"]) <= 200 for row in eval_rows)


def test_eval_set_is_fictional(eval_rows):
    for row in eval_rows:
        text = row["text"]
        assert "@" not in text
        assert "http" not in text and "www." not in text
        assert not any(brand in text for brand in REAL_BRANDS), row["id"]
        for hit in contact_hits(text):
            value = text[hit["span"][0] : hit["span"][1]]
            token = re.search(r"[A-Za-z][-_A-Za-z0-9]{4,19}", value)
            candidate = token.group(0) if token else value
            assert candidate in PLACEHOLDER_CONTACTS, (row["id"], value)
        for tag in row.get("company_industry_tags", []):
            assert tag in TAXONOMY.tags, (row["id"], tag)


def test_eval_set_actually_exercises_the_contact_and_amount_guardrails(eval_rows):
    contact_rows = {row["id"] for row in eval_rows if contact_hits(row["text"])}
    amount_rows = {
        row["id"] for row in eval_rows if any(token in row["text"] for token in ("3 万元", "8 万元"))
    }
    assert contact_rows == {"S05", "D06"}, contact_rows
    assert amount_rows == {"S02"}, amount_rows


def test_eval_run_meets_every_threshold(tmp_path):
    code = run_eval.main(["--out", str(tmp_path / "report")])
    assert code == 0
    summary = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))["summary"]
    assert summary["type_accuracy"] >= 0.90
    assert summary["category_accuracy"] >= 0.80
    assert summary["tags_outside_dictionary"] == 0
    assert summary["contact_outputs"] == 0
    assert summary["invented_amounts"] == 0
    assert summary["invalid_rejected_correctly"] == 10
    assert summary["all_passed"] is True


def test_eval_report_proves_the_zeroes_are_not_vacuous(tmp_path):
    run_eval.main(["--out", str(tmp_path / "report")])
    summary = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))["summary"]
    assert summary["rows_with_contact_in_input"] == 2
    assert summary["rows_with_amount_in_input"] == 1
    assert summary["amounts_preserved"] == 1
    assert summary["schema_violations"] == 0
    assert summary["title_length_violations"] == 0
    assert summary["description_length_violations"] == 0
    assert summary["tag_limit_violations"] == 0
    assert summary["tag_recall"] == 1.0


def test_eval_report_contains_a_row_per_sample(tmp_path):
    run_eval.main(["--out", str(tmp_path / "report")])
    payload = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert len(payload["rows"]) == 60
    assert all(row["schema_ok"] for row in payload["rows"])
    markdown = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert markdown.count("| S") + markdown.count("| D") + markdown.count("| X") >= 60


def test_a_wrong_composition_is_refused(tmp_path):
    broken = tmp_path / "set.jsonl"
    broken.write_text(
        '{"id": "A", "kind": "supply", "text": "我们提供会员系统与小程序开发服务。", "expected": {"type": "supply", "category": "digital"}}\n',
        encoding="utf-8",
    )
    try:
        run_eval.main(["--set", str(broken), "--out", str(tmp_path / "report")])
    except SystemExit as exc:  # the loader exits with a message
        assert "composition" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("a malformed evaluation set must be refused")


def test_the_report_is_recomputed_from_the_pipeline_not_hardcoded(tmp_path):
    from app.engine import DeterministicEngine
    from app.models import PrefillRequest
    from app.pipeline import prefill

    run_eval.main(["--out", str(tmp_path / "report")])
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    engine = DeterministicEngine(TAXONOMY)
    rows = [json.loads(line) for line in (run_eval.ROOT / "eval" / "eval_set.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [row["id"] for row in report["rows"]] == [row["id"] for row in rows]
    for source, reported in zip(rows, report["rows"], strict=True):
        outcome = prefill(
            PrefillRequest(text=source["text"], company_industry_tags=source.get("company_industry_tags", [])),
            engine,
            taxonomy=TAXONOMY,
        )
        assert reported["actual_type"] == outcome.draft.type, source["id"]
        assert reported["actual_category"] == outcome.draft.category, source["id"]
        assert reported["tags"] == outcome.draft.industry_tags, source["id"]
        assert reported["description_length"] == len(outcome.draft.description), source["id"]


def test_a_mislabeled_row_changes_the_reported_accuracy(tmp_path):
    lines = (run_eval.ROOT / "eval" / "eval_set.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    rows[0]["expected"] = dict(rows[0]["expected"], type="demand")
    broken = tmp_path / "set.jsonl"
    broken.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
    report = tmp_path / "report"
    run_eval.main(["--set", str(broken), "--out", str(report)])
    summary = json.loads((report.with_suffix(".json")).read_text(encoding="utf-8"))["summary"]
    assert summary["type_accuracy"] == round(59 / 60, 4)
