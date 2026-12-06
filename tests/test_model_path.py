"""The model path, end to end, offline: a local OpenAI-compatible endpoint is the only network.

The evaluation report's numbers come from the deterministic reference engine, which proves the
schema and the guardrails but never exercises the prompt or the HTTP adapter. This module closes
that gap without a vendor key: it starts a real HTTP server on 127.0.0.1 that answers
``POST /v1/chat/completions`` only after reading the request, and runs the whole pipeline through
``OpenAICompatibleModel`` — request → prompt-carrying HTTP call → JSON answer → strict schema →
guardrails → draft. What the stub answers is staged per test, so retry and degradation are
exercised over an actual round trip, not a mock object.

To measure a real model instead, run ``python3 eval/run_eval.py --adapter openai`` with
``PREFILL_MODEL_BASE_URL`` / ``PREFILL_MODEL_API_KEY`` / ``PREFILL_MODEL_NAME`` set.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

import httpx
import pytest

from app.adapters import PROMPT_PATH, OpenAICompatibleModel
from app.models import PrefillRequest
from app.pipeline import prefill
from conftest import base_answer


class StubEndpoint(BaseHTTPRequestHandler):
    """An OpenAI-compatible endpoint whose answers the test stages in advance."""

    answers: ClassVar[list[dict]] = []
    requests: ClassVar[list[dict]] = []

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length", "0"))
        body = json.loads(self.rfile.read(length))
        type(self).requests.append(body)
        index = min(len(type(self).requests) - 1, len(type(self).answers) - 1)
        answer = type(self).answers[index]
        payload = {"choices": [{"message": {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}}]}
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args) -> None:  # keep the test output clean
        return


@pytest.fixture()
def endpoint():
    StubEndpoint.answers = [base_answer()]
    StubEndpoint.requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), StubEndpoint)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def model_for(endpoint: str, taxonomy) -> OpenAICompatibleModel:
    return OpenAICompatibleModel(
        base_url=endpoint,
        api_key="stub-key",
        model="stub-model",
        taxonomy=taxonomy,
        timeout=5.0,
    )


def test_the_prompt_file_is_what_the_model_receives(endpoint, taxonomy) -> None:
    model = model_for(endpoint, taxonomy)
    model.generate("我们提供会员系统与数据看板", ["软件与SaaS"])

    request = StubEndpoint.requests[0]
    system = request["messages"][0]["content"]
    user = json.loads(request["messages"][1]["content"])
    assert system.startswith(PROMPT_PATH.read_text(encoding="utf-8").splitlines()[0])
    assert "prefill-2026.12-a" in system
    assert '"additionalProperties": false' in system
    assert user == {"text": "我们提供会员系统与数据看板", "company_industry_tags": ["软件与SaaS"]}


def test_the_whole_pipeline_runs_over_http_without_a_vendor_key(endpoint, taxonomy) -> None:
    outcome = prefill(PrefillRequest(text="我们提供会员系统与数据看板，希望对接连锁门店。", company_industry_tags=[]), model_for(endpoint, taxonomy), taxonomy=taxonomy)
    assert outcome.degraded is False
    assert outcome.attempts == 1
    assert outcome.draft.type == "supply"
    assert len(StubEndpoint.requests) == 1
    assert StubEndpoint.requests[0]["model"] == "stub-model"
    assert StubEndpoint.requests[0]["response_format"] == {"type": "json_object"}


def test_an_answer_outside_the_dictionary_is_retried_over_http_then_accepted(endpoint, taxonomy) -> None:
    StubEndpoint.answers = [base_answer(category="office"), base_answer()]
    outcome = prefill(PrefillRequest(text="我们提供会员系统与数据看板。", company_industry_tags=[]), model_for(endpoint, taxonomy), taxonomy=taxonomy)
    assert len(StubEndpoint.requests) == 2
    assert outcome.attempts == 2
    assert outcome.degraded is False
    assert outcome.draft.category == "digital"


def test_a_stub_that_never_complies_degrades_and_hides_the_phone(endpoint, taxonomy) -> None:
    StubEndpoint.answers = [base_answer(category="office")]
    text = "我们提供冷链配送服务，联系电话13812345678，希望对接连锁餐饮门店。"
    outcome = prefill(PrefillRequest(text=text, company_industry_tags=[]), model_for(endpoint, taxonomy), taxonomy=taxonomy)
    assert outcome.degraded is True
    assert len(StubEndpoint.requests) == 2
    assert "13812345678" not in outcome.draft.title
    assert outcome.draft.description == ""


def test_the_adapter_only_talks_to_the_configured_endpoint(endpoint, taxonomy) -> None:
    """No default endpoint: the URL in the request is the one the caller configured."""

    model = model_for(endpoint, taxonomy)
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    model._client = httpx.Client(transport=httpx.MockTransport(handler))
    model.generate("我们提供会员系统", [])
    assert seen["url"] == f"{endpoint}/chat/completions"
    assert "stub-key" not in seen["url"]
