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


def test_d3_author_is_recorded_and_used(tmp_path, monkeypatch):
    """--d3-author gives D3 its own analysis model; the plan and the report name it."""
    from llm_ontology.repair import runner

    monkeypatch.setattr(runner, "RUNS", tmp_path)
    args = ["--run-id", "d3a", "--mock", "--variants", "C,D3,D3o", "--d3-author", "gpt-oss:20b",
            "--rule-author", "openai/gpt-6.2-sol", "--rule-author-backend", "openrouter"]
    assert runner.main(args) == 0
    plan = json.loads((tmp_path / "d3a" / "loop_plan.json").read_text(encoding="utf-8"))
    assert plan["d3_author"] == "gpt-oss:20b" and plan["rule_author"] == "openrouter:openai/gpt-6.2-sol"
    report = (tmp_path / "d3a" / "loop_report.md").read_text(encoding="utf-8")
    assert "D3 `gpt-oss:20b`" in report and "D3o `openrouter:openai/gpt-6.2-sol`" in report


def test_repair_model_is_recorded_in_the_plan(tmp_path, monkeypatch, capsys):
    """--repair-model swaps the model of attempts 2-3 and names it in the plan; thinking is off by default."""
    from llm_ontology.repair import runner

    monkeypatch.setattr(runner, "RUNS", tmp_path)
    assert runner.main(["--run-id", "rm", "--mock", "--variants", "C,D1,D2,D3,D3o", "--repair-model", "qwen3.5:9b",
                        "--d3-author", "gpt-oss:20b", "--rule-author", "openai/gpt-6.2-sol", "--rule-author-backend", "openrouter",
                        "--dry-run"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["repair_model"] == "qwen3.5:9b" and plan["repair_think"] is False
    assert plan["provider"] == "scripted-mock"


def test_repair_provider_uses_chat_without_thinking(monkeypatch):
    from types import SimpleNamespace

    from llm_ontology.repair import refactoring_task, runner

    monkeypatch.setattr(refactoring_task.OllamaChatProvider, "_digest", lambda self: "sha256:x")
    args = SimpleNamespace(repair_model="qwen3.5:9b", repair_think=False, repair_think_budget=8192,
                           repair_model_temperature=None)
    provider = runner._repair_provider(args, {"context_window_tokens": 32768, "seed": 42})
    assert isinstance(provider, OllamaChatProvider) and provider.model == "qwen3.5:9b" and provider.think is False


def test_repair_model_with_thinking_and_temperature(monkeypatch):
    """Thinking adds its budget to the token limit and the context; the temperature holds for every call."""
    from types import SimpleNamespace

    from llm_ontology.repair import refactoring_task, runner

    monkeypatch.setattr(refactoring_task.OllamaChatProvider, "_digest", lambda self: "sha256:x")
    sent = {}

    def fake_request(self, path, payload=None):
        sent.update(payload or {})
        return {"message": {"content": "{}", "thinking": "hm"}, "prompt_eval_count": 1, "eval_count": 2}

    monkeypatch.setattr(refactoring_task.OllamaChatProvider, "_request", fake_request)
    args = SimpleNamespace(repair_model="qwen3.5:9b", repair_think=True, repair_think_budget=8192,
                           repair_model_temperature=0.6)
    provider = runner._repair_provider(args, {"context_window_tokens": 32768, "seed": 42})
    gen = provider.generate("p", {"type": "object"}, 1024, temperature=0.0)
    assert sent["think"] is True
    assert sent["options"]["num_predict"] == 1024 + 8192 and sent["options"]["num_ctx"] == 32768 + 8192
    assert sent["options"]["temperature"] == 0.6 and sent["options"]["top_k"] == 20
    assert gen.meta["temperature"] == 0.6
