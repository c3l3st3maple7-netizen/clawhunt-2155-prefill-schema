"""Dictionary loading and matching.

The dictionary is data, not code: categories, industry tags and the wording that hints at
supply versus demand all live in ``config/taxonomy.yaml``. Adding a tag is a YAML edit, and
the model prompt and the output guardrail read the same file, so they cannot drift apart.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .errors import ErrorCode, PrefillError

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "config" / "taxonomy.yaml"

CONTACT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("mobile", re.compile(r"(?<!\d)1[3-9]\d(?:[ -]?\d{4}){2}(?!\d)")),
    ("landline", re.compile(r"(?<!\d)0\d{2,3}-?\d{7,8}(?!\d)")),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("wechat", re.compile(r"(?i)(微信|wechat|vx|wx)\s*[:：]?\s*[A-Za-z][-_A-Za-z0-9]{4,19}")),
    ("qq", re.compile(r"(?i)qq\s*[:：]?\s*\d{5,12}")),
)

MONEY_PATTERN = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:元|万元|万|块|美元|美金|人民币|RMB|CNY|USD))"
    r"|(?:[¥$￥]\s*\d+(?:\.\d+)?)"
    r"|(?:[一二三四五六七八九十百千万亿两]+(?:万|千|百)?元)"
)


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Taxonomy:
    categories: tuple[Category, ...]
    tags: dict[str, tuple[str, ...]]
    type_signals: dict[str, tuple[str, ...]]
    refusal_signals: dict[str, tuple[str, ...]]
    version: str = ""

    def category_keys(self) -> tuple[str, ...]:
        return tuple(category.key for category in self.categories)

    def tag_names(self) -> tuple[str, ...]:
        return tuple(self.tags)

    def category_label(self, key: str) -> str:
        for category in self.categories:
            if category.key == key:
                return category.label
        return key


def load_taxonomy(path: str | Path | None = None) -> Taxonomy:
    source = Path(path) if path else DEFAULT_PATH
    if not source.exists():
        raise PrefillError(ErrorCode.TAXONOMY_NOT_FOUND, f"taxonomy file not found: {source}")
    try:
        payload = yaml.safe_load(source.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:  # pragma: no cover - exercised with a broken file in tests
        raise PrefillError(ErrorCode.CONFIG_INVALID, f"taxonomy is not valid YAML: {exc}") from exc
    if not isinstance(payload, dict):
        raise PrefillError(ErrorCode.CONFIG_INVALID, "taxonomy must be a mapping")
    categories_raw = payload.get("categories")
    tags_raw = payload.get("tags")
    if not isinstance(categories_raw, list) or not categories_raw:
        raise PrefillError(ErrorCode.CONFIG_INVALID, "taxonomy.categories must be a non-empty list")
    if not isinstance(tags_raw, dict) or not tags_raw:
        raise PrefillError(ErrorCode.CONFIG_INVALID, "taxonomy.tags must be a non-empty mapping")
    categories: list[Category] = []
    keys: set[str] = set()
    for entry in categories_raw:
        if not isinstance(entry, dict):
            raise PrefillError(ErrorCode.CONFIG_INVALID, "each category must be a mapping")
        key = str(entry.get("key", "")).strip()
        if not key or key in keys:
            raise PrefillError(ErrorCode.CONFIG_INVALID, f"category key {key!r} is empty or duplicated")
        keys.add(key)
        keywords = entry.get("keywords") or []
        if not isinstance(keywords, list):
            raise PrefillError(ErrorCode.CONFIG_INVALID, f"category {key!r} keywords must be a list")
        categories.append(
            Category(key=key, label=str(entry.get("label", key)), keywords=tuple(str(word) for word in keywords))
        )
    if "other" not in keys:
        raise PrefillError(ErrorCode.CONFIG_INVALID, "taxonomy needs an 'other' category as the fallback")
    tags: dict[str, tuple[str, ...]] = {}
    for name, words in tags_raw.items():
        if not isinstance(words, list) or not words:
            raise PrefillError(ErrorCode.CONFIG_INVALID, f"tag {name!r} must list at least one keyword")
        tags[str(name)] = tuple(str(word) for word in words)
    type_signals = {
        group: tuple(str(word) for word in words)
        for group, words in (payload.get("type_signals") or {}).items()
        if isinstance(words, list)
    }
    refusal_signals = {
        group: tuple(str(word) for word in words)
        for group, words in (payload.get("refusal_signals") or {}).items()
        if isinstance(words, list)
    }
    return Taxonomy(
        categories=tuple(categories),
        tags=tags,
        type_signals=type_signals,
        refusal_signals=refusal_signals,
        version=str(payload.get("version", "")),
    )


def count_hits(text: str, words: tuple[str, ...]) -> tuple[int, list[str]]:
    hits: list[str] = []
    for word in words:
        if word and word in text:
            hits.append(word)
    return len(hits), hits


def contact_hits(text: str) -> list[dict]:
    found: list[dict] = []
    for kind, pattern in CONTACT_PATTERNS:
        for match in pattern.finditer(text):
            found.append({"kind": kind, "span": [match.start(), match.end()]})
    return found


def money_hits(text: str) -> list[str]:
    return [match.group(0) for match in MONEY_PATTERN.finditer(text)]


def tags_in_text(text: str, taxonomy: Taxonomy, *, limit: int = 5) -> list[str]:
    scored: list[tuple[int, str]] = []
    for name, words in taxonomy.tags.items():
        score, _ = count_hits(text, words)
        if score:
            scored.append((score, name))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [name for _, name in scored[:limit]]
