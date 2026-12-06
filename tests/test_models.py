"""Schema rules that keep a draft renderable and a rejection honest."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models import PrefillRequest, PrefillResult, json_schema


def test_schema_lists_the_contract_keys():
    schema = json_schema()
    for key in ("type", "category", "title", "description", "industry_tags", "expire_days", "confidence", "missing_fields"):
        assert key in schema["properties"]


def test_request_rejects_a_short_sentence():
    with pytest.raises(ValidationError):
        PrefillRequest(text="太短了")


def test_request_rejects_a_long_sentence():
    with pytest.raises(ValidationError):
        PrefillRequest(text="很长" * 120)


def test_request_strips_surrounding_space():
    assert PrefillRequest(text="  我们提供会员系统开发服务  ").text == "我们提供会员系统开发服务"


def test_null_type_needs_a_reason():
    with pytest.raises(ValidationError):
        PrefillResult(type=None, title="", description="")


def test_a_rejected_draft_must_not_carry_a_type():
    with pytest.raises(ValidationError):
        PrefillResult(type="supply", category="digital", title="x", reject_reason="chitchat")


def test_a_resource_draft_needs_a_category():
    with pytest.raises(ValidationError):
        PrefillResult(type="supply", title="x")


def test_title_over_thirty_characters_is_refused():
    with pytest.raises(ValidationError):
        PrefillResult(type="supply", category="digital", title="标" * 31)


def test_expire_days_only_accepts_the_three_values():
    with pytest.raises(ValidationError):
        PrefillResult(type="supply", category="digital", title="x", expire_days=45)


def test_degraded_draft_may_omit_the_reason():
    result = PrefillResult(type=None, title="输入", degraded=True)
    assert result.degraded is True


def test_confidence_is_bounded():
    with pytest.raises(ValidationError):
        PrefillResult(type="supply", category="digital", title="x", confidence=1.4)
