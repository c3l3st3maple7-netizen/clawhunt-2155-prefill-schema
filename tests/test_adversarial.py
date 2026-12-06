"""Third-party adversarial checks for the output guardrails.

The guardrails are the last line before a draft reaches the member's publish page. These tests
attack the places where a "clean" report and a dirty draft could disagree: a contact in the
title, a contact-only title, a description shortened below the 150-character floor by the
removal itself, a pasted newline and more than five tags.
"""

from __future__ import annotations

from typing import Any

from app.models import PrefillResult
from app.taxonomy import contact_hits, load_taxonomy
from app.validate import inspect_output, sanitise

TAXONOMY = load_taxonomy()
SOURCE = "我有三百平办公室要转租，位置在浦东，随时可以看房，希望尽快找到合适的客户。"
LONG = (
    "浦东三百平办公室转租，位置在浦东，随时可以看房，希望尽快找到合适的客户。"
    "办公室可容纳二十人办公，配套会议室与前台，租金与租期面议。"
    "发布人可补充装修情况、交付时间与可提供的支持，帮助对方判断是否合适。"
    "本条为草稿，发布人可在提交审核前继续编辑，平台不对信息作出背书。"
)


def _draft(**overrides: Any) -> PrefillResult:
    payload: dict[str, Any] = {
        "type": "supply",
        "category": "space",
        "title": "浦东三百平办公室转租",
        "description": LONG,
        "industry_tags": ["空间运营"],
        "expire_days": 60,
        "confidence": 0.7,
        "missing_fields": [],
        "reject_reason": None,
        "degraded": False,
    }
    payload.update(overrides)
    return PrefillResult(**payload)


def _sanitise(draft: PrefillResult):
    return sanitise(draft, SOURCE, TAXONOMY)


def test_a_phone_number_in_the_title_is_removed_not_just_reported() -> None:
    draft = _draft(title="浦东办公楼 13812345678")
    result, report = _sanitise(draft)
    assert report.contacts, "guardrail did not detect the phone in the title"
    assert "13812345678" not in result.title, result.title
    assert inspect_output(result, SOURCE, TAXONOMY).clean, "the draft still fails the guardrail"


def test_a_wechat_id_in_the_title_is_removed() -> None:
    draft = _draft(title="办公楼 微信: zhangwei88")
    result, report = _sanitise(draft)
    assert report.contacts
    assert "zhangwei88" not in result.title, result.title


def test_a_contact_in_the_description_is_still_removed() -> None:
    draft = _draft(description="详情加微信: zhangwei88 面谈。" * 5)
    result, report = _sanitise(draft)
    assert report.contacts
    assert "zhangwei88" not in result.description


def test_removing_a_contact_does_not_push_the_description_below_150() -> None:
    description = LONG + "联系电话 13812345678，欢迎来电。"
    draft = _draft(description=description)
    result, report = _sanitise(draft)
    assert "13812345678" not in result.description
    assert 150 <= len(result.description) <= 400, len(result.description)
    assert report.clean_after is True


def test_a_title_that_was_only_a_phone_falls_back_to_the_member_sentence() -> None:
    draft = _draft(title="13812345678")
    result, _ = _sanitise(draft)
    assert result.title, "the title became empty"
    assert "13812345678" not in result.title
    assert contact_hits(result.title) == []


def test_a_tag_outside_the_dictionary_is_dropped() -> None:
    draft = _draft(industry_tags=["空间运营", "企业服务", "零售", "制造业", "编造的标签"])
    result, report = _sanitise(draft)
    assert result.industry_tags == ["空间运营", "企业服务", "零售", "制造业"]
    assert report.tags_outside_dictionary == ["编造的标签"]


def test_a_sixth_tag_is_refused_by_the_model_contract() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="at most 5"):
        _draft(industry_tags=["空间运营", "企业服务", "零售", "制造业", "物流仓储", "教育培训"])


def test_a_pasted_newline_never_reaches_the_title_or_description() -> None:
    draft = _draft(title="办公室转租\n第二行", description=LONG + "\n电话 13812345678")
    result, _ = _sanitise(draft)
    assert "\n" not in result.title
    assert "\n" not in result.description
    assert "13812345678" not in result.description


def test_an_orphan_contact_label_is_cleaned_up() -> None:
    draft = _draft(title="办公室转租，电话 13812345678", description=LONG + "，电话 13812345678。")
    result, _ = _sanitise(draft)
    assert "电话 ，" not in result.title
    assert "电话 ，" not in result.description
    assert result.title.endswith("办公室转租") or result.title.endswith("办公室转租，"), result.title


def test_a_mobile_number_with_separators_is_still_a_contact() -> None:
    from app.taxonomy import contact_hits

    assert contact_hits("手机 138-1234-5678") and contact_hits("手机 138 1234 5678")
    draft = _draft(title="办公室 138-1234-5678")
    result, report = _sanitise(draft)
    assert report.contacts
    assert "138" not in result.title


def test_an_invented_amount_written_in_chinese_numerals_is_removed() -> None:
    from app.adapters import ScriptedModel
    from app.pipeline import prefill

    answer = _draft(description=LONG + "办公室可容纳二十人办公，配套会议室与前台。" + "月租金三万元。")
    outcome = prefill(
        {"text": "浦东三百平办公室转租，随时可以看房。"},
        ScriptedModel([answer.model_dump()], taxonomy=TAXONOMY),
        taxonomy=TAXONOMY,
    )
    assert "三万元" not in outcome.draft.description
    assert outcome.guardrails[0]["invented_money"] == ["三万元"]


def test_the_engine_title_does_not_cut_into_a_phone_number() -> None:
    from app.engine import build_result

    text = "我方提供小程序开发与会员系统接口，已有零售客户在使用，电话 13800000000。"
    draft = build_result(text, [], TAXONOMY)
    assert "138" not in draft.title, draft.title
    assert "电话" not in draft.title, draft.title
