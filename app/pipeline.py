"""The prefill pipeline: request → model → schema → guardrails → draft.

Shape of a call, and why it is fail-closed:

1. the request is validated (10–200 characters) before any model call;
2. the model answer is checked against the strict JSON Schema built from the dictionary
   (``app/schema.py``); an answer that fails is retried **once**;
3. if the second answer fails too, the caller gets a degraded draft that contains only the
   member's first 30 characters as the title — never a half-parsed object;
4. a valid answer is passed through the output guardrails, which drop tags outside the
   dictionary, contact details and invented amounts, then the repaired draft is checked against
   the schema again (a repair that breaks the contract degrades instead of slipping through);
5. the degraded draft itself is stripped of contact details: the member's sentence can carry a
   phone number, and the fallback title must not republish it.

The draft is editable by the member and is never published by this code path.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import jsonschema
from pydantic import ValidationError

from .errors import ErrorCode, PrefillError
from .models import PrefillRequest, PrefillResult
from .schema import build_schema
from .taxonomy import Taxonomy, load_taxonomy
from .validate import (
    GuardReport,
    inspect_output,
    safe_title,
    sanitise,
)


@dataclass
class PipelineResult:
    draft: PrefillResult
    attempts: int
    degraded: bool
    guardrails: list[dict] = field(default_factory=list)
    schema_errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "draft": self.draft.model_dump(),
            "attempts": self.attempts,
            "degraded": self.degraded,
            "guardrails": self.guardrails,
            "schema_errors": self.schema_errors,
        }


def _degraded_draft(text: str) -> PrefillResult:
    title = safe_title(text)
    return PrefillResult(
        type=None,
        title=title,
        description="",
        industry_tags=[],
        expire_days=60,
        confidence=0.0,
        missing_fields=["type", "category", "description"],
        degraded=True,
    )


def _errors_of(validator: jsonschema.Draft202012Validator, candidate: dict) -> list[str]:
    errors = []
    for error in sorted(validator.iter_errors(candidate), key=lambda item: list(item.absolute_path)):
        location = "/".join(str(part) for part in error.absolute_path) or "$"
        errors.append(f"{location}: {error.message}")
        if len(errors) == 5:
            break
    return errors


def _drop_unknown_tags(candidate: dict, taxonomy: Taxonomy) -> tuple[dict, list[str]]:
    """Dictionary membership is a content rule: drop what it refuses, do not lose the draft."""

    if not isinstance(candidate, dict) or not isinstance(candidate.get("industry_tags"), list):
        return candidate, []
    allowed = set(taxonomy.tags)
    kept: list[str] = []
    dropped: list[str] = []
    for tag in candidate["industry_tags"]:
        if isinstance(tag, str) and tag in allowed:
            if tag not in kept:
                kept.append(tag)
        else:
            dropped.append(tag if isinstance(tag, str) else repr(tag))
    cleaned = dict(candidate)
    cleaned["industry_tags"] = kept
    return cleaned, dropped


def _with_dropped(report: GuardReport, dropped: list[str]) -> GuardReport:
    if dropped:
        report.tags_outside_dictionary = dropped + [
            tag for tag in report.tags_outside_dictionary if tag not in dropped
        ]
    return report


def prefill(request: PrefillRequest | dict, model, *, taxonomy: Taxonomy | None = None) -> PipelineResult:
    if isinstance(request, dict):
        try:
            request = PrefillRequest(**request)
        except ValidationError as exc:
            raise PrefillError(
                ErrorCode.INPUT_INVALID,
                "the request is not a valid prefill request",
                detail={"errors": exc.errors()},
            ) from exc
    dictionary = taxonomy or getattr(model, "taxonomy", None) or load_taxonomy()
    validator = jsonschema.Draft202012Validator(build_schema(dictionary))

    raw = model.generate(request.text, request.company_industry_tags)
    attempts = 1
    schema_errors: list[str] = []
    dropped_tags: list[str] = []
    draft: PrefillResult | None = None

    for attempt in (1, 2):
        try:
            candidate = _coerce(raw)
            candidate, dropped = _drop_unknown_tags(candidate, dictionary)
            dropped_tags.extend(tag for tag in dropped if tag not in dropped_tags)
            errors = _errors_of(validator, candidate)
            if errors:
                raise _SchemaViolation(errors)
            draft = PrefillResult(**candidate)
            attempts = attempt
            break
        except (ValidationError, TypeError, ValueError) as exc:
            schema_errors.append(f"attempt {attempt}: {exc}")
            attempts = attempt
            if attempt == 1:
                raw = model.generate(request.text, request.company_industry_tags)
                continue
            draft = None

    if draft is None:
        degraded = _degraded_draft(request.text)
        guardrails = [inspect_output(degraded, request.text, dictionary).as_dict()]
        return PipelineResult(
            draft=degraded,
            attempts=attempts,
            degraded=True,
            guardrails=guardrails,
            schema_errors=schema_errors,
        )

    # Always run the repair step: even a clean answer can carry a pasted newline or a control
    # character in the title, which the content guardrails do not look for.
    report = _with_dropped(inspect_output(draft, request.text, dictionary), dropped_tags)
    draft, report = sanitise(draft, request.text, dictionary)
    _with_dropped(report, dropped_tags)
    final_errors = _errors_of(validator, draft.model_dump())
    if final_errors or not report.clean_after:
        degraded = _degraded_draft(request.text)
        return PipelineResult(
            draft=degraded,
            attempts=attempts,
            degraded=True,
            guardrails=[report.as_dict()],
            schema_errors=schema_errors
            + [f"after guardrails: {error}" for error in final_errors]
            + ([] if report.clean_after else ["after guardrails: output still fails a content guardrail"]),
        )
    return PipelineResult(
        draft=draft,
        attempts=attempts,
        degraded=draft.degraded,
        guardrails=[report.as_dict()],
        schema_errors=schema_errors,
    )


class _SchemaViolation(ValueError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


def _coerce(raw) -> dict:
    if isinstance(raw, PrefillResult):
        return raw.model_dump()
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, dict):
        raise TypeError(f"model answer must be an object, got {type(raw).__name__}")
    return raw


def guard_as_dict(report: GuardReport) -> dict:  # pragma: no cover - convenience
    return report.as_dict()
