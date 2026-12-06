"""Output guardrails.

The schema says what shape the draft has; these checks say what it may contain. They are run
after every model answer and again in the evaluation harness, so a violation cannot slip
through because one call path forgot to check.

* every industry tag must exist in the dictionary (and at most five are kept);
* the draft must not introduce a phone number, landline, e-mail, WeChat id or QQ number;
* the draft must not introduce an amount that was not in the member's sentence.

``sanitise`` removes what it finds instead of rejecting the whole draft, and then repairs the
damage the removal can do: a description shortened below the 150-character floor is padded with
neutral sentences (never new facts), a title emptied by contact removal falls back to the
member's own sentence, and the result is checked again before it is returned.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import MAX_DESCRIPTION, MAX_TAGS, MAX_TITLE, MIN_DESCRIPTION, PrefillResult
from .taxonomy import CONTACT_PATTERNS, Taxonomy, contact_hits, money_hits

_WHITESPACE = re.compile(r"\s+")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_BEFORE_PUNCT = re.compile(r"\s+([，。；、：])")
_REPEATED_PUNCT = re.compile(r"([，；、])\1+")

# Labels left dangling once the number after them is removed ("电话 ，").
_ORPHAN_LABEL = re.compile(
    r"(?:联系电话|联系方式|电话|手机号码|手机号|手机|微信号|微信|邮箱|QQ)\s*[:：]?\s*"
    r"(?=[，。；、]|咨询|沟通|联系|$)"
)

# Neutral, fact-free padding. It never adds a company, a number, a credential or a case.
_PADDING = (
    "具体范围、交付方式与时间安排以发布人确认为准，平台不对信息作出背书。",
    "发布人可补充资质、案例与可提供的支持，帮助对方判断是否合适。",
    "相关企业可在平台内发起对接意向，由双方自行沟通是否匹配。",
    "本条为草稿，发布人可在提交审核前继续编辑。",
)

FALLBACK_TITLE = "资源发布草稿"


@dataclass
class GuardReport:
    tags_outside_dictionary: list[str] = field(default_factory=list)
    contacts: list[dict] = field(default_factory=list)
    invented_money: list[str] = field(default_factory=list)
    clean_after: bool = True

    @property
    def clean(self) -> bool:
        return not (self.tags_outside_dictionary or self.contacts or self.invented_money)

    def as_dict(self) -> dict:
        return {
            "tags_outside_dictionary": self.tags_outside_dictionary,
            "contacts": self.contacts,
            "invented_money": self.invented_money,
            "clean": self.clean,
            "clean_after": self.clean_after,
        }


def inspect_output(result: PrefillResult, source_text: str, taxonomy: Taxonomy) -> GuardReport:
    report = GuardReport()
    allowed = set(taxonomy.tags)
    report.tags_outside_dictionary = [tag for tag in result.industry_tags if tag not in allowed]
    rendered = " ".join([result.title, result.description])
    report.contacts = contact_hits(rendered)
    # "原样保留" is about the value, not the spacing: "3 万元" and "3万元" are the same amount.
    source_money = {amount.replace(" ", "") for amount in money_hits(source_text)}
    report.invented_money = [
        amount for amount in money_hits(rendered) if amount.replace(" ", "") not in source_money
    ]
    report.clean_after = report.clean
    return report


def strip_contact_text(text: str) -> str:
    """Remove contact strings from one field and tidy the punctuation around them."""

    cleaned = _WHITESPACE.sub(" ", text)
    for _, pattern in CONTACT_PATTERNS:
        cleaned = pattern.sub("", cleaned)
    cleaned = _ORPHAN_LABEL.sub("", cleaned)
    cleaned = _BEFORE_PUNCT.sub(r"\1", cleaned)
    cleaned = _REPEATED_PUNCT.sub(r"\1", cleaned)
    cleaned = cleaned.lstrip("，。；、： ").rstrip("，；、： ")
    if not cleaned.strip("。"):
        return ""
    return cleaned


def single_line(text: str) -> str:
    """Titles are a single-line list field: never render a pasted newline or control char."""

    cleaned = _CONTROL.sub("", text.replace("\u3000", " "))
    return _WHITESPACE.sub(" ", cleaned).strip()


def safe_title(text: str) -> str:
    """A single-line title of at most 30 characters that never cuts into a contact detail."""

    line = single_line(text)
    cut = min(MAX_TITLE, len(line))
    for hit in contact_hits(line):
        start, end = hit["span"]
        if start < cut < end:
            cut = start
            break
    candidate = strip_contact_text(line[:cut])[:MAX_TITLE]
    return candidate or FALLBACK_TITLE


def pad_description(text: str) -> str:
    """Keep a valid draft inside 150–400 characters without inventing facts."""

    if len(text) > MAX_DESCRIPTION:
        text = text[: MAX_DESCRIPTION - 1] + "。"
    index = 0
    while len(text) < MIN_DESCRIPTION and index < len(_PADDING):
        text += _PADDING[index]
        index += 1
    while len(text) < MIN_DESCRIPTION:  # pragma: no cover - only for a tiny dictionary
        text += _PADDING[-1]
    return text


def sanitise(result: PrefillResult, source_text: str, taxonomy: Taxonomy) -> tuple[PrefillResult, GuardReport]:
    """Drop what the guardrails refuse, keeping the rest of the draft usable."""

    report = inspect_output(result, source_text, taxonomy)
    payload = result.model_dump()
    allowed = set(taxonomy.tags)
    payload["industry_tags"] = [tag for tag in result.industry_tags if tag in allowed][:MAX_TAGS]
    for field_name in ("title", "description"):
        text = single_line(payload[field_name])
        text = strip_contact_text(text)
        for amount in report.invented_money:
            text = text.replace(amount, "")
        payload[field_name] = single_line(text)
    payload["title"] = payload["title"][:MAX_TITLE]
    if result.type is not None:
        if not payload["title"]:
            payload["title"] = safe_title(source_text)
        payload["description"] = pad_description(payload["description"])
    final = PrefillResult(**payload)
    after = inspect_output(final, source_text, taxonomy)
    report.clean_after = after.clean
    return final, report
