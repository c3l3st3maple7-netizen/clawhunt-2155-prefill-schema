"""Output contract.

``PrefillResult`` is what the model must return and what the publish page renders as an
editable draft. ``type`` is ``null`` for input that is not a resource request, and then a
``reject_reason`` is mandatory. Everything else is filled or left empty; the page never
publishes the draft itself.

The eight category keys are repeated here so the model itself can reject an answer that names a
category outside the dictionary; ``tests/test_schema.py`` asserts that this tuple never drifts
from ``config/taxonomy.yaml``. The full, strict JSON Schema (tag enums, lengths, required
fields and the null/degraded rules) is built from the taxonomy in ``app/schema.py``.
"""

from __future__ import annotations

from typing import Literal, get_args

from pydantic import BaseModel, Field, model_validator

ResourceType = Literal["supply", "demand"]
CategoryKey = Literal[
    "supply_chain",
    "digital",
    "marketing",
    "space",
    "policy",
    "talent",
    "finance",
    "other",
]
RejectReason = Literal[
    "chitchat",
    "advertisement",
    "policy_violation",
    "not_a_resource_request",
    "too_little_information",
]

CATEGORY_KEYS: tuple[str, ...] = get_args(CategoryKey)
REJECT_REASONS: tuple[str, ...] = get_args(RejectReason)

MAX_TITLE = 30
MAX_DESCRIPTION = 400
MIN_DESCRIPTION = 150
MAX_TAGS = 5


class PrefillRequest(BaseModel):
    text: str = Field(min_length=10, max_length=200)
    company_industry_tags: list[str] = Field(default_factory=list)
    locale: Literal["zh-CN"] = "zh-CN"

    @model_validator(mode="after")
    def _strip(self) -> PrefillRequest:
        object.__setattr__(self, "text", self.text.strip())
        return self


class PrefillResult(BaseModel):
    type: ResourceType | None = None
    category: CategoryKey | None = None
    title: str = ""
    description: str = ""
    industry_tags: list[str] = Field(default_factory=list)
    expire_days: Literal[30, 60, 90] = 60
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    missing_fields: list[str] = Field(default_factory=list)
    reject_reason: RejectReason | None = None
    degraded: bool = False

    @model_validator(mode="after")
    def _contract(self) -> PrefillResult:
        if self.type is None and self.reject_reason is None and not self.degraded:
            raise ValueError("a null type requires a reject_reason")
        if self.type is None and self.degraded and self.reject_reason is not None:
            raise ValueError("a degraded draft carries no reject_reason")
        if self.type is not None and self.reject_reason is not None:
            raise ValueError("a rejected draft must not carry a resource type")
        if self.type is not None and not self.category:
            raise ValueError("a resource draft requires a category")
        # "其余字段留空": a rejection must not smuggle content into the draft.
        if self.type is None and not self.degraded and (
            self.title or self.description or self.industry_tags or self.category is not None
        ):
            raise ValueError("a rejected draft carries no title, description, tags or category")
        if self.degraded and (self.description or self.industry_tags or self.category is not None):
            raise ValueError("a degraded draft carries only a title")
        if self.degraded and not self.title:
            raise ValueError("a degraded draft needs a title")
        if len(self.title) > MAX_TITLE:
            raise ValueError("title must be at most 30 characters")
        if len(self.description) > MAX_DESCRIPTION:
            raise ValueError("description must be at most 400 characters")
        if len(self.industry_tags) > MAX_TAGS:
            raise ValueError("at most 5 industry tags are allowed")
        if len(set(self.industry_tags)) != len(self.industry_tags):
            raise ValueError("industry tags must be unique")
        return self


def json_schema() -> dict:
    """The Pydantic view of the contract (kept for callers that prefer it)."""

    return PrefillResult.model_json_schema()
