"""Deterministic reference engine.

This is the offline stand-in for the model: the same input always produces the same draft,
there is no network call, and every rule is visible. It exists so the pipeline, the guardrails
and the evaluation harness can be tested and reviewed without a vendor key. ``app.adapters``
puts a real model behind the same interface, and the evaluation script measures whichever
engine it is given.

The engine only rewrites and re-organises the member's sentence. It never adds a company name,
a number, a credential or a contact channel, and it never estimates an amount.
"""

from __future__ import annotations

import re
from typing import cast

from .models import CategoryKey, PrefillResult, RejectReason, ResourceType
from .taxonomy import Taxonomy, contact_hits, count_hits, tags_in_text

SENTENCE_END = re.compile(r"[。！？!?；;\n]")

OPENERS = (
    "我们有一批面向",
    "我们有一批",
    "我们有",
    "我方有",
    "我们提供",
    "我方提供",
    "我们可以提供",
    "可以提供",
    "我们公司",
    "我们",
    "我方",
    "公司",
)

REQUEST_OPENERS = (
    "我们想找",
    "我们正在寻找",
    "我们想对接",
    "想找",
    "寻找",
    "寻求",
    "需要",
    "求购",
    "求推荐",
    "希望对接",
    "想合作",
)


_CONTROL_OR_FORMAT = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_WHITESPACE_RUN = re.compile(r"\s+")


def sanitize(text: str) -> str:
    """Make one line of user text safe for a title and a description.

    Mini-program input can arrive with newlines (a pasted chat message), control
    characters, ANSI escapes or zero-width fillers.  They would otherwise land in
    ``title`` (a single-line field in the list UI) and be echoed back to every
    viewer.  Emoji and CJK are kept; only control/format characters and
    whitespace runs are normalised.
    """
    if not isinstance(text, str):
        return ""
    cleaned = _CONTROL_OR_FORMAT.sub("", text)
    return _WHITESPACE_RUN.sub(" ", cleaned).strip()


def _strip_openers(text: str) -> str:
    cleaned = text.strip()
    for opener in tuple(OPENERS) + tuple(REQUEST_OPENERS):
        if cleaned.startswith(opener):
            cleaned = cleaned[len(opener) :].strip("，, ")
            break
    return cleaned


def _first_sentence(text: str, limit: int) -> str:
    for match in SENTENCE_END.finditer(text):
        candidate = text[: match.start()].strip()
        if candidate:
            return candidate[:limit]
    return text.strip()[:limit]


def make_title(text: str) -> str:
    """A short, literal title: the member's own words, cut at 30 characters.

    The cut never lands inside a contact detail. A title that ends in the first four digits of a
    phone number is not a full contact, but it is still noise the member did not write as a
    title, and the guardrail cannot recognise the fragment.
    """

    candidate = _first_sentence(_strip_openers(text), 200)
    candidate = _safe_cut(candidate, 30)
    if len(candidate) < 4:
        candidate = text.strip()[:30]
    return candidate


def _safe_cut(candidate: str, limit: int) -> str:
    if len(candidate) <= limit:
        return candidate.rstrip("，、：； ")
    cut = limit
    for hit in contact_hits(candidate):
        start, end = hit["span"]
        if start < cut < end:
            cut = start
            break
    shortened = candidate[:cut].rstrip("，、：； ")
    shortened = re.sub(r"(?:联系电话|联系方式|电话|手机号|手机|微信号|微信|邮箱|QQ)\s*[:：]?$", "", shortened)
    return shortened.rstrip("，、：； ")


def _compose_description(text: str, category_label: str, resource_type: str) -> str:
    lead = text.strip().rstrip("。；; ")
    lines = [f"{lead}。"]
    if resource_type == "supply":
        lines.append(f"该条信息按「{category_label}」整理，说明可提供的资源与合作方式。")
    else:
        lines.append(f"该条信息按「{category_label}」整理，说明希望对接的资源与合作条件。")
    lines.append("具体范围、交付方式与时间安排以发布人确认为准，平台不对信息作出背书。")
    lines.append("相关企业可在平台内发起对接意向，由双方自行沟通是否匹配。")
    lines.append("发布人可补充资质、案例与可提供的支持，帮助对方判断是否合适。")
    description = "".join(lines)
    if len(description) < 150:
        description += "本条为草稿，发布人可在提交审核前继续编辑。"
    if len(description) > 400:
        description = description[:399] + "。"
    return description


def classify_type(text: str, taxonomy: Taxonomy) -> tuple[ResourceType | None, int, int]:
    supply_hits, _ = count_hits(text, taxonomy.type_signals.get("supply", ()))
    demand_hits, _ = count_hits(text, taxonomy.type_signals.get("demand", ()))
    if supply_hits > demand_hits:
        return "supply", supply_hits, demand_hits
    if demand_hits > supply_hits:
        return "demand", supply_hits, demand_hits
    if supply_hits and demand_hits:
        # a sentence that both offers and asks is treated as a request for a partner
        return "demand", supply_hits, demand_hits
    if "希望" in text or "想" in text or "求" in text:
        return "demand", supply_hits, demand_hits
    if "我们" in text or "我方" in text:
        return "supply", supply_hits, demand_hits
    return None, supply_hits, demand_hits


def classify_category(text: str, taxonomy: Taxonomy) -> tuple[CategoryKey, int]:
    best_key: CategoryKey = "other"
    best_score = 0
    for category in taxonomy.categories:
        if category.key == "other":
            continue
        score, _ = count_hits(text, category.keywords)
        if score > best_score:
            best_key, best_score = cast(CategoryKey, category.key), score
    return best_key, best_score


def refusal_reason(text: str, taxonomy: Taxonomy) -> RejectReason | None:
    for reason in ("policy_violation", "advertisement"):
        hits, _ = count_hits(text, taxonomy.refusal_signals.get(reason, ()))
        if hits:
            return reason
    compact = text.strip()
    chitchat_hits, _ = count_hits(compact, taxonomy.refusal_signals.get("chitchat", ()))
    if chitchat_hits and len(compact) <= 30:
        return "chitchat"
    if len(compact) < 10:
        return "too_little_information"
    return None


def build_result(request_text: str, company_tags: list[str], taxonomy: Taxonomy) -> PrefillResult:
    text = sanitize(request_text)
    reason = refusal_reason(text, taxonomy)
    if reason:
        return PrefillResult(type=None, title="", description="", industry_tags=[], confidence=0.0, reject_reason=reason)

    resource_type, supply_hits, demand_hits = classify_type(text, taxonomy)
    if resource_type is None:
        return PrefillResult(
            type=None,
            title="",
            description="",
            industry_tags=[],
            confidence=0.0,
            reject_reason="not_a_resource_request",
        )

    category_key, category_hits = classify_category(text, taxonomy)
    category_label = taxonomy.category_label(category_key)

    tags: list[str] = []
    for tag in tags_in_text(text, taxonomy):
        if tag not in tags:
            tags.append(tag)
    for tag in company_tags:
        if tag in taxonomy.tags and tag not in tags:
            tags.append(tag)
    tags = tags[:5]

    missing: list[str] = []
    if not tags:
        missing.append("industry_tags")
    if category_key == "other":
        missing.append("category")
    if len(text) < 20:
        missing.append("description")

    confidence = 0.55
    if supply_hits + demand_hits >= 2:
        confidence += 0.15
    if category_hits >= 2:
        confidence += 0.2
    elif category_hits == 1:
        confidence += 0.1
    if tags:
        confidence += 0.05
    if category_key == "other":
        confidence -= 0.2
    confidence = max(0.05, min(0.95, round(confidence, 2)))

    return PrefillResult(
        type=resource_type,
        category=category_key,
        title=make_title(text),
        description=_compose_description(text, category_label, resource_type),
        industry_tags=tags,
        expire_days=90 if "长期" in text else 30 if "短期" in text else 60,
        confidence=confidence,
        missing_fields=missing,
        reject_reason=None,
    )


class DeterministicEngine:
    """The model-shaped wrapper around ``build_result``."""

    name = "deterministic-reference"

    def __init__(self, taxonomy: Taxonomy) -> None:
        self.taxonomy = taxonomy

    def generate(self, text: str, company_tags: list[str]) -> dict:
        return build_result(text, company_tags, self.taxonomy).model_dump()
