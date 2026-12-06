"""The HTTP adapter fails closed and never invents an endpoint."""

from __future__ import annotations

import json

import httpx
import pytest

from app.adapters import OpenAICompatibleModel
from app.errors import ErrorCode, PrefillError


def build(client, taxonomy, **overrides):
    values = {
        "base_url": "https://model.invalid/v1",
        "api_key": "test-key",
        "model": "test-model",
        "taxonomy": taxonomy,
        "client": client,
    }
    values.update(overrides)
    return OpenAICompatibleModel(**values)


def test_missing_key_refuses_to_build(taxonomy):
    with pytest.raises(PrefillError) as error:
        OpenAICompatibleModel(base_url="https://model.invalid/v1", api_key="", model="m", taxonomy=taxonomy)
    assert error.value.code is ErrorCode.MODEL_NOT_CONFIGURED
    assert "api_key" in error.value.detail["missing"]


def test_environment_adapter_fails_closed_without_variables(monkeypatch, taxonomy):
    for name in ("PREFILL_MODEL_BASE_URL", "PREFILL_MODEL_API_KEY", "PREFILL_MODEL_NAME"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(PrefillError) as error:
        OpenAICompatibleModel.from_environment(taxonomy=taxonomy)
    assert error.value.code is ErrorCode.MODEL_NOT_CONFIGURED


def test_a_chat_answer_is_parsed(taxonomy):
    body = {"choices": [{"message": {"content": json.dumps({"type": "supply", "category": "digital"})}}]}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=body))
    model = build(httpx.Client(transport=transport), taxonomy)
    assert model.generate("我们提供会员系统", [])["type"] == "supply"


def test_the_key_travels_in_the_header_and_is_not_in_the_body(taxonomy):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = request.content.decode()
        body = {"choices": [{"message": {"content": "{}"}}]}
        return httpx.Response(200, json=body)

    model = build(httpx.Client(transport=httpx.MockTransport(handler)), taxonomy)
    model.generate("我们提供会员系统", [])
    assert seen["auth"] == "Bearer test-key"
    assert "test-key" not in seen["body"]


def test_a_non_200_answer_is_a_coded_failure(taxonomy):
    transport = httpx.MockTransport(lambda request: httpx.Response(429, json={"error": "rate"}))
    model = build(httpx.Client(transport=transport), taxonomy)
    with pytest.raises(PrefillError) as error:
        model.generate("我们提供会员系统", [])
    assert error.value.code is ErrorCode.MODEL_UNREACHABLE


def test_a_non_json_content_is_a_coded_failure(taxonomy):
    body = {"choices": [{"message": {"content": "not json"}}]}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=body))
    model = build(httpx.Client(transport=transport), taxonomy)
    with pytest.raises(PrefillError) as error:
        model.generate("我们提供会员系统", [])
    assert error.value.code is ErrorCode.OUTPUT_INVALID


def test_the_system_prompt_carries_the_dictionary(taxonomy):
    model = build(httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200))), taxonomy)
    prompt = model._system_prompt()
    assert "软件与SaaS" in prompt
    assert "supply_chain" in prompt
    assert "不生成联系方式" in prompt
    # the model is asked for exactly what the pipeline checks
    assert '"additionalProperties": false' in prompt
    assert '"degraded"' in prompt
    for tag in taxonomy.tag_names():
        assert tag in prompt
