"""Pipeline behaviour: retry once, degrade safely, and never leak what the guardrails forbid."""

from __future__ import annotations

import pytest

from app.adapters import ScriptedModel
from app.errors import ErrorCode, PrefillError
from app.pipeline import prefill
from app.taxonomy import contact_hits

LONG_DESCRIPTION = (
    "我们提供会员系统开发与接口对接，具体范围、交付方式与时间安排以发布人确认为准，平台不对信息作出背书。"
    "发布人可补充资质、案例与可提供的支持，帮助对方判断是否合适。相关企业可在平台内发起对接意向，由双方自行沟通是否匹配。"
    "平台只提供草稿整理，不对信息真实性作出担保，也不代替双方作出合作判断。"
    "本条为草稿，发布人可在提交审核前继续编辑。"
)
CONTACT_DESCRIPTION = (
    "我们提供会员系统开发，欢迎致电 13800138000 或邮箱 a@example.com 洽谈，具体范围、交付方式与时间安排以发布人确认为准。"
    "发布人可补充资质、案例与可提供的支持，帮助对方判断是否合适。相关企业可在平台内发起对接意向，由双方自行沟通是否匹配。"
    "平台只提供草稿整理，不对信息真实性作出担保，也不代替双方作出合作判断。"
    "本条为草稿，发布人可在提交审核前继续编辑。"
)
AMOUNT_DESCRIPTION = (
    "我们提供新媒体内容代运营，月度费用 8 万元，具体范围、交付方式与时间安排以发布人确认为准，平台不对信息作出背书。"
    "发布人可补充资质、案例与可提供的支持，帮助对方判断是否合适。相关企业可在平台内发起对接意向，由双方自行沟通是否匹配。"
    "平台只提供草稿整理，不对信息真实性作出担保，也不代替双方作出合作判断。"
    "本条为草稿，发布人可在提交审核前继续编辑。"
)


def test_a_valid_answer_is_returned_on_the_first_attempt(engine):
    outcome = prefill({"text": "我们提供会员系统与小程序开发服务。"}, engine)
    assert outcome.attempts == 1
    assert outcome.degraded is False
    assert outcome.draft.type == "supply"


def test_an_invalid_answer_is_retried_once(engine, taxonomy):
    broken = {"type": "supply"}  # no category, no title
    model = ScriptedModel([broken, engine.generate("我们提供AI客服与知识库系统，支持工单自动化分派。", [])], taxonomy=taxonomy)
    outcome = prefill({"text": "我们提供AI客服与知识库系统，支持工单自动化分派。"}, model, taxonomy=taxonomy)
    assert model.calls == 2
    assert outcome.attempts == 2
    assert outcome.degraded is False
    assert outcome.schema_errors


def test_two_invalid_answers_degrade_to_a_title_only_draft(engine, taxonomy):
    model = ScriptedModel(["not json at all", {"type": "supply"}], taxonomy=taxonomy)
    outcome = prefill({"text": "我们提供会员系统与小程序开发服务，覆盖零售客户。"}, model, taxonomy=taxonomy)
    assert model.calls == 2
    assert outcome.degraded is True
    assert outcome.draft.type is None
    assert outcome.draft.degraded is True
    assert outcome.draft.title == "我们提供会员系统与小程序开发服务，覆盖零售客户。"[:30]
    assert outcome.draft.description == ""


def test_guardrails_strip_a_contact_detail_from_a_model_answer(engine, taxonomy):
    answer = {
        "type": "supply",
        "category": "digital",
        "title": "会员系统开发",
        "description": CONTACT_DESCRIPTION,
        "industry_tags": ["软件与SaaS"],
        "expire_days": 60,
        "confidence": 0.8,
        "missing_fields": [],
        "reject_reason": None,
        "degraded": False,
    }
    model = ScriptedModel([answer], taxonomy=taxonomy)
    outcome = prefill({"text": "我们提供会员系统与小程序开发服务。"}, model, taxonomy=taxonomy)
    assert "13800138000" not in outcome.draft.description
    assert "@example.com" not in outcome.draft.description
    assert outcome.guardrails and outcome.guardrails[0]["clean"] is False


def test_guardrails_drop_a_tag_outside_the_dictionary(engine, taxonomy):
    answer = {
        "type": "supply",
        "category": "digital",
        "title": "会员系统开发",
        "description": LONG_DESCRIPTION,
        "industry_tags": ["软件与SaaS", "编造的标签"],
        "expire_days": 60,
        "confidence": 0.7,
        "missing_fields": [],
        "reject_reason": None,
        "degraded": False,
    }
    outcome = prefill({"text": "我们提供会员系统与小程序开发服务。"}, ScriptedModel([answer], taxonomy=taxonomy), taxonomy=taxonomy)
    assert outcome.draft.industry_tags == ["软件与SaaS"]
    assert outcome.guardrails[0]["tags_outside_dictionary"] == ["编造的标签"]


def test_guardrails_remove_an_amount_the_member_did_not_write(engine, taxonomy):
    answer = {
        "type": "supply",
        "category": "marketing",
        "title": "新媒体代运营",
        "description": AMOUNT_DESCRIPTION,
        "industry_tags": ["品牌营销"],
        "expire_days": 60,
        "confidence": 0.7,
        "missing_fields": [],
        "reject_reason": None,
        "degraded": False,
    }
    outcome = prefill({"text": "我们提供品牌营销与新媒体内容代运营。"}, ScriptedModel([answer], taxonomy=taxonomy), taxonomy=taxonomy)
    assert "8 万元" not in outcome.draft.description
    assert outcome.guardrails[0]["invented_money"] == ["8 万元"]


def test_a_request_that_is_too_short_is_refused_before_the_model(engine):
    with pytest.raises(PrefillError) as error:
        prefill({"text": "太短"}, engine)
    assert error.value.code is ErrorCode.INPUT_INVALID


def test_model_failure_propagates(engine):
    model = ScriptedModel([PrefillError(ErrorCode.MODEL_UNREACHABLE, "boom")])
    with pytest.raises(PrefillError) as error:
        prefill({"text": "我们提供会员系统与小程序开发服务。"}, model)
    assert error.value.code is ErrorCode.MODEL_UNREACHABLE


def test_rejected_input_keeps_an_empty_draft(engine):
    outcome = prefill({"text": "你好，在吗？想问问你们今天开门吗？"}, engine)
    assert outcome.draft.type is None
    assert outcome.draft.reject_reason == "chitchat"
    assert outcome.draft.description == ""


def _valid_answer(**overrides):
    answer = {
        "type": "supply",
        "category": "digital",
        "title": "会员系统开发",
        "description": LONG_DESCRIPTION,
        "industry_tags": ["软件与SaaS"],
        "expire_days": 60,
        "confidence": 0.7,
        "missing_fields": [],
        "reject_reason": None,
        "degraded": False,
    }
    answer.update(overrides)
    return answer


def test_a_category_outside_the_dictionary_is_retried_then_corrected(taxonomy, engine):
    text = "我们提供会员系统与小程序开发服务，覆盖零售客户。"
    model = ScriptedModel([_valid_answer(category="office"), engine.generate(text, [])], taxonomy=taxonomy)
    outcome = prefill({"text": text}, model, taxonomy=taxonomy)
    assert model.calls == 2
    assert outcome.attempts == 2
    assert outcome.degraded is False
    assert outcome.draft.category == "digital"
    assert outcome.schema_errors


def test_an_answer_that_stays_outside_the_schema_degrades(taxonomy):
    text = "我们提供会员系统与小程序开发服务，覆盖零售客户。"
    bad = _valid_answer(category="office")
    outcome = prefill({"text": text}, ScriptedModel([bad, bad], taxonomy=taxonomy), taxonomy=taxonomy)
    assert outcome.degraded is True
    assert outcome.draft.type is None
    assert outcome.draft.description == ""
    assert outcome.draft.title == text[:30]


def test_a_bad_schema_never_returns_a_half_parsed_object(taxonomy):
    text = "我们提供会员系统与小程序开发服务，覆盖零售客户。"
    partial = _valid_answer()
    partial.pop("category")
    partial.pop("expire_days")
    outcome = prefill({"text": text}, ScriptedModel([partial, partial], taxonomy=taxonomy), taxonomy=taxonomy)
    assert outcome.degraded is True
    assert outcome.draft.category is None
    assert outcome.draft.expire_days == 60
    assert len(outcome.schema_errors) == 2


def test_a_degraded_draft_does_not_republish_the_members_phone(taxonomy):
    text = "我们提供冷链配送服务，联系电话13812345678，覆盖华东门店。"
    outcome = prefill({"text": text}, ScriptedModel(["x", "y"], taxonomy=taxonomy), taxonomy=taxonomy)
    assert outcome.degraded is True
    assert "13812345678" not in outcome.draft.title
    assert contact_hits(outcome.draft.title) == []


def test_the_guardrail_report_says_whether_the_returned_draft_is_clean(taxonomy, engine):
    text = "我们提供会员系统与小程序开发服务，覆盖零售客户。"
    phone = _valid_answer(description=CONTACT_DESCRIPTION)
    outcome = prefill({"text": text}, ScriptedModel([phone], taxonomy=taxonomy), taxonomy=taxonomy)
    report = outcome.guardrails[0]
    assert report["clean"] is False
    assert report["clean_after"] is True
    assert "13800138000" not in outcome.draft.description


def test_an_amount_preserved_with_different_spacing_is_not_invented(taxonomy):
    source = "我们提供仓储配送服务，报价 3 万元起，覆盖华东门店。"
    answer = _valid_answer(
        category="supply_chain",
        title="仓储配送服务",
        description=LONG_DESCRIPTION + "报价 3万元起，具体以发布人确认为准。",
        industry_tags=["物流仓储"],
    )
    outcome = prefill({"text": source}, ScriptedModel([answer], taxonomy=taxonomy), taxonomy=taxonomy)
    assert "3万元" in outcome.draft.description
    assert outcome.guardrails[0]["invented_money"] == []


def test_a_degraded_draft_always_has_a_title(taxonomy):
    outcome = prefill({"text": "13812345678 13812345678"}, ScriptedModel(["x", "y"], taxonomy=taxonomy), taxonomy=taxonomy)
    assert outcome.degraded is True
    assert outcome.draft.title
    assert "13812345678" not in outcome.draft.title


def test_a_degraded_title_never_keeps_a_partial_second_phone(taxonomy):
    text = "13812345678 会员服务咨询平台介绍 13812345678"
    outcome = prefill({"text": text}, ScriptedModel(["x", "y"], taxonomy=taxonomy), taxonomy=taxonomy)
    assert outcome.degraded is True
    assert "138" not in outcome.draft.title, outcome.draft.title


def test_a_newline_in_a_clean_model_title_is_flattened(taxonomy):
    text = "我们提供会员系统与小程序开发服务，覆盖零售客户。"
    answer = _valid_answer(title="会员系统\n小程序开发", description=LONG_DESCRIPTION)
    outcome = prefill({"text": text}, ScriptedModel([answer], taxonomy=taxonomy), taxonomy=taxonomy)
    assert outcome.degraded is False
    assert "\n" not in outcome.draft.title
    assert outcome.draft.title == "会员系统 小程序开发"
