"""The strict JSON Schema is the contract: it is generated from the dictionary and it rejects
anything the prompt does not allow.

These tests are the second pair of eyes on `docs/schema.json`. They do not run the engine; they
feed hand-written wrong answers to the same validator the pipeline uses and assert that each one
is refused for the right reason.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, get_args

import jsonschema
import pytest

from app.models import CATEGORY_KEYS, REJECT_REASONS, CategoryKey
from app.schema import build_schema
from app.taxonomy import load_taxonomy

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = load_taxonomy()
SCHEMA = build_schema(TAXONOMY)


def valid_answer(**overrides: Any) -> dict:
    answer: dict[str, Any] = {
        "type": "supply",
        "category": "digital",
        "title": "会员系统开发",
        "description": "我们提供会员系统与小程序开发服务，具体范围以发布人确认为准。"
        "发布人可补充资质、案例与可提供的支持，帮助对方判断是否合适。"
        "相关企业可在平台内发起对接意向，由双方自行沟通是否匹配。"
        "平台只提供草稿整理，不对信息真实性作出担保，也不代替双方作出合作判断。"
        "发布人确认无误后再提交，提交后由员工审核队列复核。"
        "本条为草稿，发布人可在提交审核前继续编辑，平台不对信息作出背书。",
        "industry_tags": ["软件与SaaS"],
        "expire_days": 60,
        "confidence": 0.8,
        "missing_fields": [],
        "reject_reason": None,
        "degraded": False,
    }
    answer.update(overrides)
    return answer


def errors(answer: dict) -> list[jsonschema.ValidationError]:
    return list(jsonschema.Draft202012Validator(SCHEMA).iter_errors(answer))


def test_the_category_literal_covers_exactly_the_dictionary():
    assert set(CATEGORY_KEYS) == set(TAXONOMY.category_keys())
    assert set(get_args(CategoryKey)) == set(TAXONOMY.category_keys())


def test_the_schema_enums_come_from_the_dictionary():
    properties = SCHEMA["properties"]
    assert properties["category"]["anyOf"][0]["enum"] == list(TAXONOMY.category_keys())
    assert properties["industry_tags"]["items"]["enum"] == list(TAXONOMY.tag_names())
    assert properties["reject_reason"]["anyOf"][0]["enum"] == list(REJECT_REASONS)


def test_the_schema_is_closed_and_complete():
    assert SCHEMA["additionalProperties"] is False
    assert set(SCHEMA["required"]) == set(SCHEMA["properties"])
    assert len(SCHEMA["required"]) == 10


def test_the_committed_schema_file_matches_the_dictionary():
    on_disk = json.loads((ROOT / "docs" / "schema.json").read_text(encoding="utf-8"))
    assert on_disk == SCHEMA


def test_a_complete_valid_answer_is_accepted():
    assert errors(valid_answer()) == []


def test_a_degraded_draft_is_accepted():
    degraded = {
        "type": None,
        "category": None,
        "title": "资源发布草稿",
        "description": "",
        "industry_tags": [],
        "expire_days": 60,
        "confidence": 0.0,
        "missing_fields": ["type", "category"],
        "reject_reason": None,
        "degraded": True,
    }
    assert errors(degraded) == []


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        (lambda answer: answer.pop("expire_days"), "required"),
        (lambda answer: answer.update(vendor="x"), "Additional properties"),
        (lambda answer: answer.update(category="office"), "not valid under any of the given schemas"),
        (lambda answer: answer.update(industry_tags=["编造的标签"]), "is not one of"),
        (
            lambda answer: answer.update(
                industry_tags=["餐饮连锁", "零售", "制造业", "物流仓储", "电商", "教育培训"]
            ),
            "too long",
        ),
        (lambda answer: answer.update(industry_tags=["零售", "零售"]), "non-unique"),
        (lambda answer: answer.update(description="短"), "too short"),
        (lambda answer: answer.update(title="长" * 31), "too long"),
        (lambda answer: answer.update(type=None, category=None, reject_reason=None), "not valid"),
        (
            lambda answer: answer.update(type=None, category=None, reject_reason="chitchat", title="藏内容"),
            "not valid",
        ),
        (
            lambda answer: answer.update(
                type=None,
                category=None,
                reject_reason=None,
                degraded=True,
                description="降级草稿不许带描述",
            ),
            "not valid",
        ),
    ],
)
def test_an_answer_outside_the_contract_is_refused(mutate, fragment):
    answer = copy.deepcopy(valid_answer())
    mutate(answer)
    caught = errors(answer)
    assert caught, "the schema accepted an answer it must refuse"
    assert any(fragment in error.message for error in caught), [error.message for error in caught]
