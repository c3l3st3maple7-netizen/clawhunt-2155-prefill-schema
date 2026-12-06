"""Stable error codes for the prefill pipeline."""

from __future__ import annotations

from enum import Enum


class ErrorCode(str, Enum):
    CONFIG_INVALID = "PF_CONFIG_INVALID"
    TAXONOMY_NOT_FOUND = "PF_TAXONOMY_NOT_FOUND"
    INPUT_INVALID = "PF_INPUT_INVALID"
    MODEL_NOT_CONFIGURED = "PF_MODEL_NOT_CONFIGURED"
    MODEL_UNREACHABLE = "PF_MODEL_UNREACHABLE"
    OUTPUT_INVALID = "PF_OUTPUT_INVALID"
    GUARDRAIL_HIT = "PF_GUARDRAIL_HIT"
    EVAL_SET_INVALID = "PF_EVAL_SET_INVALID"


class PrefillError(Exception):
    def __init__(self, code: ErrorCode, message: str, *, detail: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail or {}

    def as_dict(self) -> dict:
        return {"error": {"code": self.code.value, "message": self.message, "detail": self.detail}}
