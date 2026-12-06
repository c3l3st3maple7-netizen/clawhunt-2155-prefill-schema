from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent

LONG_DESCRIPTION = (
    "我们提供会员系统与小程序开发服务，具体范围、交付方式与时间安排以发布人确认为准，平台不对信息作出背书。"
    "发布人可补充资质、案例与可提供的支持，帮助对方判断是否合适。相关企业可在平台内发起对接意向，由双方自行沟通是否匹配。"
    "平台只提供草稿整理，不对信息真实性作出担保，也不代替双方作出合作判断。"
    "本条为草稿，发布人可在提交审核前继续编辑。"
)


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def taxonomy():
    from app.taxonomy import load_taxonomy

    return load_taxonomy()


@pytest.fixture(scope="session")
def engine(taxonomy):
    from app.engine import DeterministicEngine

    return DeterministicEngine(taxonomy)


@pytest.fixture(scope="session")
def eval_rows():
    rows = []
    for line in (ROOT / "eval" / "eval_set.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def base_answer(**overrides) -> dict:
    answer = {
        "type": "supply",
        "category": "digital",
        "title": "会员系统开发",
        "description": LONG_DESCRIPTION,
        "industry_tags": ["软件与SaaS"],
        "expire_days": 60,
        "confidence": 0.8,
        "missing_fields": [],
        "reject_reason": None,
        "degraded": False,
    }
    answer.update(overrides)
    return answer
