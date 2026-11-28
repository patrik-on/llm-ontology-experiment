"""OpenRouter rule author: request shape and answer parsing (no network)."""
from __future__ import annotations

import json

import pytest

from llm_ontology.repair.refactoring_task import OllamaChatProvider, OpenRouterProvider, rule_author


def test_needs_a_key(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(OpenRouterProvider, "_supported", lambda self: set())
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        OpenRouterProvider("openai/gpt-oss-20b", seed=42)


def test_request_and_answer(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    sent = {}

    def fake(self, payload):
        sent.update(payload)
        return {"model": "openai/gpt-oss-20b", "provider": "X", "id": "gen-1",
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"location": "a", "cause": "b"})}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0001,
                          "completion_tokens_details": {"reasoning_tokens": 2}}}

    monkeypatch.setattr(OpenRouterProvider, "_request", fake)
    monkeypatch.setattr(OpenRouterProvider, "_supported", lambda self: {"max_tokens", "response_format", "seed",
                                                                       "temperature", "top_p", "reasoning"})
    provider = rule_author("openrouter:openai/gpt-oss-20b", context_window_tokens=32768, seed=42)
    assert isinstance(provider, OpenRouterProvider) and provider.name == "openrouter:openai/gpt-oss-20b"
    schema = {"type": "object", "properties": {"location": {"type": "string"}}}
    gen = provider.generate("prompt", schema, 1024)
    assert json.loads(gen.text) == {"location": "a", "cause": "b"}
    assert (gen.prompt_tokens, gen.output_tokens, gen.meta["cost"], gen.meta["reasoning_tokens"]) == (10, 5, 0.0001, 2)
    assert sent["response_format"]["json_schema"]["schema"] == schema and sent["max_tokens"] == 1024
    assert sent["seed"] == 42 and sent["temperature"] == 0.0 and sent["provider"] == {"require_parameters": True}
    assert sent["reasoning"] == {"effort": "low"}
    assert "test-key" not in json.dumps(gen.meta)


def test_unsupported_parameters_are_not_sent(monkeypatch):
    """Reasoning models (e.g. openai/gpt-6.2-sol) take no temperature/top_p; sending them leaves no endpoint."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    sent = {}
    monkeypatch.setattr(OpenRouterProvider, "_supported", lambda self: {"max_tokens", "response_format", "seed",
                                                                       "reasoning", "structured_outputs"})
    monkeypatch.setattr(OpenRouterProvider, "_request", lambda self, payload: sent.update(payload) or {
        "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}], "usage": {}})
    gen = OpenRouterProvider("openai/gpt-6.2-sol", seed=42).generate("p", {"type": "object"}, 1024)
    assert "temperature" not in sent and "top_p" not in sent and sent["seed"] == 42
    assert gen.meta["not_supported_by_model"] == ["temperature", "top_p"]


def test_local_author_stays_ollama(monkeypatch):
    monkeypatch.setattr(OllamaChatProvider, "_digest", lambda self: "d")
    assert isinstance(rule_author("gpt-oss:20b", context_window_tokens=32768, seed=42), OllamaChatProvider)
