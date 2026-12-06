"""The deterministic engine: classification, draft shape and the hard constraints."""

from __future__ import annotations

from app.engine import build_result, make_title
from app.taxonomy import contact_hits, money_hits


def test_supply_sentence_is_classified_as_supply(engine):
    result = build_result("我们提供面向中小企业的进销存软件与数据看板，支持门店与仓库同步。", [], engine.taxonomy)
    assert result.type == "supply"
    assert result.category == "digital"
    assert result.reject_reason is None


def test_demand_sentence_is_classified_as_demand(engine):
    result = build_result("我们想找能做会员系统和小程序开发的团队。", [], engine.taxonomy)
    assert result.type == "demand"
    assert result.category == "digital"


def test_company_tags_are_merged_but_never_invented(engine):
    result = build_result("我们提供园区内的多功能厅与会议室场地租赁。", ["空间运营", "不存在的标签"], engine.taxonomy)
    assert "空间运营" in result.industry_tags
    assert "不存在的标签" not in result.industry_tags


def test_title_is_at_most_thirty_characters(engine):
    result = build_result("我们提供连锁餐饮门店的采购与集采服务，覆盖生鲜、包材与设备供应商管理。", [], engine.taxonomy)
    assert 0 < len(result.title) <= 30


def test_title_falls_back_to_the_original_sentence():
    assert make_title("我们有资源") == "我们有资源"
    assert len(make_title("我们提供" + "很长的一句话" * 10)) <= 30


def test_description_is_between_150_and_400_characters(engine):
    result = build_result("我们提供AI客服与知识库系统，支持工单自动化分派。", [], engine.taxonomy)
    assert 150 <= len(result.description) <= 400


def test_description_does_not_add_an_amount_or_a_contact(engine):
    text = "我们提供品牌营销与新媒体内容代运营，服务过餐饮与零售客户。"
    result = build_result(text, [], engine.taxonomy)
    assert contact_hits(" ".join([result.title, result.description])) == []
    assert money_hits(result.description) == []


def test_an_amount_in_the_sentence_is_kept_as_written(engine):
    text = "我们提供单价 3.5 元的包装材料，起订量面谈。"
    result = build_result(text, [], engine.taxonomy)
    assert "3.5 元" in result.description


def test_chitchat_is_rejected(engine):
    result = build_result("你好，在吗？想问问你们今天开门吗？", [], engine.taxonomy)
    assert result.type is None
    assert result.reject_reason == "chitchat"


def test_advertisement_is_rejected(engine):
    result = build_result("加微信领免费资料，秒到账返利，名额有限。", [], engine.taxonomy)
    assert result.type is None
    assert result.reject_reason == "advertisement"


def test_policy_violation_is_rejected(engine):
    result = build_result("可以代考各类证书，假证当天出，价格好谈。", [], engine.taxonomy)
    assert result.type is None
    assert result.reject_reason == "policy_violation"


def test_small_talk_without_a_business_signal_is_not_a_resource_request(engine):
    result = build_result("今天下午三点在园区门口见，记得带上合同。", [], engine.taxonomy)
    assert result.type is None
    assert result.reject_reason == "not_a_resource_request"


def test_missing_tags_are_reported(engine):
    result = build_result("我们提供一种很少见的定制服务。", [], engine.taxonomy)
    assert result.missing_fields
    assert "industry_tags" in result.missing_fields


def test_confidence_is_bounded_and_lower_when_the_category_is_other(engine):
    vague = build_result("我们提供一种很少见的定制服务。", [], engine.taxonomy)
    clear = build_result("我们提供AI客服与知识库系统，支持工单自动化分派。", [], engine.taxonomy)
    assert 0.0 <= vague.confidence <= 1.0
    assert vague.confidence < clear.confidence


def test_the_same_input_produces_the_same_draft(engine):
    text = "我们提供农产品集采与冷链配送，服务过连锁餐饮与商超。"
    assert build_result(text, [], engine.taxonomy).model_dump() == build_result(text, [], engine.taxonomy).model_dump()


def test_long_term_wording_changes_the_validity(engine):
    result = build_result("我们提供长期的企业内训课程与讲师资源。", [], engine.taxonomy)
    assert result.expire_days == 90
