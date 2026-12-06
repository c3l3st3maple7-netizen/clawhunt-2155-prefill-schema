"""Model adapters.

The pipeline only needs an object with ``generate(text, company_tags) -> dict``. Two adapters
ship here:

* ``DeterministicEngine`` (``app.engine``) — the offline reference, used by tests and by the
  evaluation harness;
* ``OpenAICompatibleModel`` — a thin HTTP client for an OpenAI-compatible chat endpoint, with
  the prompt from ``prompts/prefill.md`` and the dictionary from ``config/taxonomy.yaml``.
  ``build_system_prompt`` renders the exact system message (prompt + dictionary + schema);
  ``tests/test_model_path.py`` runs the whole pipeline through a local stub of that endpoint,
  so the model path is exercised offline too.

The HTTP adapter reads its base URL, key and model name **only** from the environment and
refuses to run when any of them is missing (``PF_MODEL_NOT_CONFIGURED``). It never logs the
key, and it never falls back to a public endpoint.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import httpx

from .errors import ErrorCode, PrefillError
from .schema import build_schema
from .taxonomy import Taxonomy, load_taxonomy

PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "prefill.md"


def build_system_prompt(prompt_text: str, taxonomy: Taxonomy) -> str:
    """The exact system message a model receives: the prompt file, the dictionary, the schema.

    Kept as a module function so the same string can be dumped (``scripts/prompt_contract.py
    --dump``) and asserted against the schema without any credentials or network.
    """

    categories = "\n".join(
        f"- {category.key}（{category.label}）：{'、'.join(category.keywords)}"
        for category in taxonomy.categories
    )
    tag_list = "、".join(taxonomy.tags)
    schema = json.dumps(build_schema(taxonomy), ensure_ascii=False, indent=2)
    return (
        f"{prompt_text}\n\n## 标签字典（industry_tags 只能取以下值）\n{tag_list}\n\n"
        f"## 分类关键词\n{categories}\n\n"
        f"## 输出 JSON Schema（回答必须通过此 Schema 校验；字段齐全、不得增删）\n```json\n{schema}\n```\n"
    )


@dataclass
class ScriptedModel:
    """Returns canned answers in order; used to exercise retry and degradation."""

    answers: list
    taxonomy: Taxonomy | None = None
    calls: int = 0

    def generate(self, text: str, company_tags: list[str]) -> dict:
        self.calls += 1
        index = min(self.calls - 1, len(self.answers) - 1)
        answer = self.answers[index]
        if isinstance(answer, Exception):
            raise answer
        return answer


class OpenAICompatibleModel:
    name = "openai-compatible"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        taxonomy: Taxonomy | None = None,
        timeout: float = 30.0,
        prompt_path: Path = PROMPT_PATH,
        client: httpx.Client | None = None,
    ) -> None:
        if not base_url or not api_key or not model:
            raise PrefillError(
                ErrorCode.MODEL_NOT_CONFIGURED,
                "base URL, API key and model name are all required",
                detail={"missing": [name for name, value in (("base_url", base_url), ("api_key", api_key), ("model", model)) if not value]},
            )
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model
        self.taxonomy = taxonomy or load_taxonomy()
        self.timeout = timeout
        self.prompt = prompt_path.read_text(encoding="utf-8")
        self._client = client
        self.last_request: dict | None = None

    @classmethod
    def from_environment(cls, *, taxonomy: Taxonomy | None = None, client: httpx.Client | None = None) -> OpenAICompatibleModel:
        base_url = os.environ.get("PREFILL_MODEL_BASE_URL", "")
        api_key = os.environ.get("PREFILL_MODEL_API_KEY", "")
        model = os.environ.get("PREFILL_MODEL_NAME", "")
        return cls(base_url=base_url, api_key=api_key, model=model, taxonomy=taxonomy, client=client)

    def generate(self, text: str, company_tags: list[str]) -> dict:
        self.last_request = payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": self._system_prompt()},
                {
                    "role": "user",
                    "content": json.dumps({"text": text, "company_industry_tags": company_tags}, ensure_ascii=False),
                },
            ],
        }
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        try:
            if self._client is not None:
                response = self._client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
            else:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise PrefillError(ErrorCode.MODEL_UNREACHABLE, f"model endpoint failed: {type(exc).__name__}") from exc
        if response.status_code != 200:
            raise PrefillError(
                ErrorCode.MODEL_UNREACHABLE,
                f"model endpoint returned {response.status_code}",
                detail={"status": response.status_code},
            )
        body = response.json()
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise PrefillError(ErrorCode.OUTPUT_INVALID, "the model answer has no message content") from exc
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise PrefillError(ErrorCode.OUTPUT_INVALID, "the model answer is not JSON") from exc

    def _system_prompt(self) -> str:
        return build_system_prompt(self.prompt, self.taxonomy)
