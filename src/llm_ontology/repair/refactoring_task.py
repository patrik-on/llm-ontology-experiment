"""Refactoring adapter for the repair loop (WSL: Ollama, Java 17, RefactoringMiner 3.0.10).

Cases, the detector identity and the stored outputs come from the finished matrix run
``refactoring-matrix-20261121`` (``selection.json``, ``cases/<id>/predictions/<arm>/``).
The first attempt uses the prompt of the ``onto_project`` arm (instruction + the per-case
project-ontology block), so all three variants start from the same facts.

Public checker (in the loop): parse ``FileAnswer``, valid Java, not a no-op, and RefactoringMiner
must report an event whose description equals the request text the model received. It never
reads ``target_event`` or the reference. The final score is the existing
``refactoring_structural.evaluate`` (it does use ``target_event``), run after the loop.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from time import perf_counter

from llm_ontology.repair.loop import Check, Generation
from llm_ontology.repair import java_facts


def _norm(text: str) -> str:
    return " ".join(str(text).split())


def order(cases: list[dict], seed: str) -> list[dict]:
    """Fixed, recorded task order: sha256(seed + id)."""
    return sorted(cases, key=lambda c: hashlib.sha256((seed + c["id"]).encode()).hexdigest())


class RefactoringTask:
    kind = "refactoring"

    def __init__(self, source_run: Path, operation: str):
        from llm_ontology.benchmarks import matrix_support as shared

        self.source_run = Path(source_run)
        selected = shared.read(self.source_run / "selection.json")
        self.tool = selected["tool"]
        if operation == "all-structural":  # every file-level task of the matrix (the SWE project tasks need a build)
            self._cases = [c for c in selected["cases"] if c.get("evaluation_level") == "structural"]
        else:
            self._cases = [c for c in selected["cases"] if c["operation"] == operation]
        if not self._cases:
            raise ValueError("No cases for operation " + operation)

    def cases(self) -> list[dict]:
        return self._cases

    def group(self, case: dict) -> str:
        return case["id"]

    def prompt(self, case: dict) -> str:
        from llm_ontology import ontology
        from llm_ontology.benchmarks.refactoring_matrix import render

        block, _ = ontology.refactoring_context(case)
        return render(case, block=block)

    def schema(self) -> dict:
        from llm_ontology.benchmarks.refactoring_execution import FileAnswer
        return FileAnswer.model_json_schema()

    def check(self, case: dict, raw: str, workdir: Path) -> Check:
        from llm_ontology.benchmarks import refactoring_execution as ex
        from llm_ontology.benchmarks import refactoring_structural as structural

        start = perf_counter()
        try:
            source = ex.parse_answer(raw, case["file_path"])
        except Exception as exc:
            return Check("INVALID_OUTPUT", False, True, "parser", [str(exc)[:300]], None, perf_counter() - start)
        if not structural.valid_java(source):
            return Check("INVALID_JAVA", False, True, "parser", ["The returned code does not parse as Java."],
                         source, perf_counter() - start)
        if ex.normalize_java_for_hash(source) == ex.normalize_java_for_hash(case["before"]):
            return Check("NO_OP", False, True, "parser", ["The returned code is identical to the input."],
                         source, perf_counter() - start)
        if Path(workdir).exists():  # resumed after a crash inside the detector
            import shutil
            shutil.rmtree(workdir)
        detected = ex.detect(case, source, Path(workdir), self.tool)
        if detected["status"] == "detector_error":
            return Check("DETECTOR_ERROR", False, False, "RefactoringMiner", ["detector error"], source,
                         perf_counter() - start)
        events = detected.get("events", [])
        # the RefactoringMiner description is the request's first line (Extract Variable adds a second
        # line with the expression to extract, which no detected event contains)
        wanted = _norm(case["request"].splitlines()[0])
        matching = [e for e in events if _norm(e.get("description", "")) == wanted]
        expression = case.get("extraction_expression")  # Extract Variable: stated in the request itself
        if matching and expression:
            found = [structural.extracted_initializer(source, e) for e in matching]
            if not any(ex.normalize_java_for_hash(f or "") == ex.normalize_java_for_hash(expression) for f in found):
                got = next((f for f in found if f), None)
                return Check("WRONG_EXPRESSION", False, True, "RefactoringMiner",
                             ["Requested: " + _norm(case["request"]),
                              f"The extracted variable is initialised with '{_norm(got or '(unknown)')}', but the "
                              f"request asks to extract exactly '{_norm(expression)}'."], source, perf_counter() - start)
        if matching:
            return Check("PASSED", True, True, "RefactoringMiner", [], source, perf_counter() - start)
        others = [_norm(e.get("description", "")) for e in events][:5]
        messages = ["Requested: " + _norm(case["request"])] + ["Detected instead: " + o for o in others]
        if not others:
            messages.append("RefactoringMiner detected no refactoring in your output.")
        return Check("OPERATION_MISSING", False, True, "RefactoringMiner", messages, source, perf_counter() - start)

    def source(self, case: dict, raw: str) -> str:
        from llm_ontology.benchmarks import refactoring_execution as ex
        return ex.parse_answer(raw, case["file_path"])

    def facts(self, case: dict, source: str):
        return java_facts.refactoring_graph(case["before"], source, case["request"], int(case["target"]["start"]))

    def score(self, case: dict, raw: str, workdir: Path) -> dict:
        from llm_ontology.benchmarks import refactoring_execution as ex
        from llm_ontology.benchmarks import refactoring_structural as structural

        try:
            source = ex.parse_answer(raw, case["file_path"])
        except Exception as exc:
            return {"success": False, "status": "model_output_failure", "error": str(exc)[:300]}
        if Path(workdir).exists():
            import shutil
            shutil.rmtree(workdir)
        result = structural.evaluate(case, source, Path(workdir), self.tool)
        return {"success": bool(result["structural_success"]), "status": result["status"]}

    # ----- checks on the stored matrix outputs (no model calls) -------------------------
    def stored_outputs(self, arms: list[str]):
        for case in self._cases:
            for arm in arms:
                out = self.source_run / "cases" / case["id"] / "predictions" / arm
                generated, evaluation = out / "generated.java", out / "evaluation" / "evaluation.json"
                if generated.exists() and evaluation.exists():
                    yield case, arm, generated.read_text(encoding="utf-8"), json.loads(evaluation.read_text())

    def checker_agreement(self, arms: list[str], workdir: Path) -> dict:
        """L5: the public checker must give the same verdict as ``structural_success``."""
        rows = []
        for case, arm, source, evaluation in self.stored_outputs(arms):
            raw = json.dumps({"file_path": case["file_path"], "refactored_code": source})
            check = self.check(case, raw, Path(workdir) / case["id"] / arm)
            rows.append({"case": case["id"], "arm": arm, "public": check.success,
                         "final": bool(evaluation.get("structural_success")), "status": check.status})
        disagree = [r for r in rows if r["public"] != r["final"]]
        return {"outputs": len(rows), "disagreements": disagree, "agreement": not disagree and bool(rows)}

    def build_pool(self, arms: list[str], manual: dict[str, dict] | None = None) -> list[dict]:
        """Labelled development examples from stored outputs: label = final evaluator, unless a
        manual label (``{"<case>/<arm>": {"defective": bool, "note": str}}``) overrides it."""
        manual = manual or {}
        pool = []
        for case, arm, source, evaluation in self.stored_outputs(arms):
            key = f"{case['id']}/{arm}"
            label = manual.get(key)
            pool.append({"id": key, "group": case["id"], "task": "refactoring", "operation": case["operation"],
                         "before": case["before"], "after": source, "request": case["request"],
                         "target_start": int(case["target"]["start"]),
                         "defective": (bool(label["defective"]) if label
                                       else not bool(evaluation.get("structural_success"))),
                         "label_source": "manual" if label else "final_evaluator",
                         "note": (label or {}).get("note", "")})
        return pool


class OllamaLoopProvider:
    """Ollama with the frozen matrix settings: temperature 0, top_p 0.9, seed 42, schema JSON."""
    name = "ollama:qwen2.5-coder:7b"

    def __init__(self, *, context_window_tokens: int, seed: int):
        from llm_ontology.benchmarks import matrix_support as shared
        self.shared, self.config = shared, shared.runtime()
        self.context, self.seed = context_window_tokens, seed

    def generate(self, prompt: str, schema: dict, max_tokens: int, temperature: float = 0.0) -> Generation:
        provider = self.shared.OllamaProvider(model_name="qwen2.5-coder:7b", max_tokens=max_tokens,
                                              context_window_tokens=self.context, temperature=temperature, top_p=.9,
                                              seed=self.seed, timeout_seconds=self.config.generation_timeout_seconds)
        if provider.resolve_model_digest() != self.config.generation_model_digest:
            raise RuntimeError("Model digest changed")
        start = perf_counter()
        result = provider.generate_result(prompt, json_schema=schema)
        if result.model_digest != self.config.generation_model_digest or result.done is not True:
            raise RuntimeError("Incomplete response or model digest mismatch")
        return Generation(result.response, result.prompt_eval_count, result.eval_count, perf_counter() - start,
                          {"done_reason": result.done_reason, "model_digest": result.model_digest,
                           "temperature": temperature})


class OllamaChatProvider:
    """Another Ollama model as rule author (variant D3o), via /api/chat: gpt-oss returns an empty answer
    on /api/generate when a JSON schema is given. Same seed, top_p and token limit as the analysis of
    the other variants; ``think`` sets the reasoning effort (its tokens count toward the limit)."""

    def __init__(self, model: str, *, context_window_tokens: int, seed: int, think: str | bool = "low",
                 host: str = "http://localhost:11434", timeout: int = 1800, think_budget: int = 0,
                 sampling: dict | None = None):
        self.model, self.context, self.seed, self.think, self.host, self.timeout = \
            model, context_window_tokens, seed, think, host, timeout
        # think_budget: extra tokens for the thinking (they count toward num_predict and the context);
        # sampling: fixed temperature/top_p/top_k for every call (a thinking model should not decode greedily)
        self.think_budget, self.sampling = think_budget, dict(sampling or {})
        self.name = "ollama-chat:" + model
        self.digest = self._digest()

    def _request(self, path: str, payload: dict | None = None) -> dict:
        import urllib.request
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(self.host + path, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode())

    def _digest(self) -> str:
        models = self._request("/api/tags")["models"]
        found = next((m for m in models if m["name"] == self.model), None)
        if found is None:
            raise RuntimeError(f"Ollama model {self.model} is not available")
        return found["digest"]

    def generate(self, prompt: str, schema: dict, max_tokens: int, temperature: float = 0.0) -> Generation:
        if self._digest() != self.digest:
            raise RuntimeError("Model digest changed: " + self.model)
        start = perf_counter()
        out = self._request("/api/chat", {
            "model": self.model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "format": schema, "think": self.think,
            "options": {"num_ctx": self.context + self.think_budget, "num_predict": max_tokens + self.think_budget,
                        "temperature": temperature, "top_p": 0.9, "seed": self.seed, **self.sampling}})
        message = out.get("message") or {}
        return Generation(message.get("content", ""), out.get("prompt_eval_count"), out.get("eval_count"),
                          perf_counter() - start, {"done_reason": out.get("done_reason"), "model": self.model,
                                                   "model_digest": self.digest, "think": self.think,
                                                   "temperature": self.sampling.get("temperature", temperature),
                                                   "thinking_chars": len(message.get("thinking") or "")})


class OpenRouterProvider:
    """Rule author through OpenRouter (``--rule-author openrouter:<model>``), e.g. openai/gpt-oss-20b.

    The key is read from ``OPENROUTER_API_KEY`` and never written anywhere. The answer must follow the
    JSON schema (``response_format``); ``provider.require_parameters`` routes only to providers that
    support it. Same seed, temperature and token limit as the other analyses; ``think`` maps to the
    reasoning effort of reasoning models (its tokens count toward the limit)."""

    URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(self, model: str, *, seed: int, think: str | bool = "low", timeout: int = 600, retries: int = 4):
        import os
        self.model, self.seed, self.think, self.timeout, self.retries = model, seed, think, timeout, retries
        self.key = os.environ.get("OPENROUTER_API_KEY")
        if not self.key:
            raise RuntimeError("Set OPENROUTER_API_KEY to use an OpenRouter rule author")
        self.name = "openrouter:" + model
        self.supported = self._supported()

    def _supported(self) -> set[str]:
        """Parameters at least one endpoint of the model supports (reasoning models take no temperature
        or top_p; sending them with require_parameters would leave no endpoint)."""
        import urllib.request
        url = "https://openrouter.ai/api/v1/models/" + self.model + "/endpoints"
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                endpoints = json.loads(resp.read().decode())["data"]["endpoints"]
        except Exception:  # unknown: send only what every chat model accepts
            return {"max_tokens", "response_format", "seed"}
        return {p for e in endpoints for p in (e.get("supported_parameters") or [])}

    def _request(self, payload: dict) -> dict:
        import time
        import urllib.error
        import urllib.request
        last = None
        for attempt in range(self.retries):
            req = urllib.request.Request(self.URL, data=json.dumps(payload).encode(), headers={
                "Content-Type": "application/json", "Authorization": "Bearer " + self.key,
                "X-Title": "llm-ontology-experiment repair loop"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:  # 429 / 5xx: wait and retry; other codes are final
                last = f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}"
                if exc.code not in (408, 429, 500, 502, 503, 504):
                    break
            except (urllib.error.URLError, TimeoutError) as exc:
                last = str(exc)[:300]
            time.sleep(2 ** attempt * 5)
        raise RuntimeError("OpenRouter request failed: " + str(last))

    def generate(self, prompt: str, schema: dict, max_tokens: int, temperature: float = 0.0) -> Generation:
        payload = {"model": self.model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
                   "response_format": {"type": "json_schema",
                                       "json_schema": {"name": "analysis", "strict": False, "schema": schema}},
                   "provider": {"require_parameters": True}, "usage": {"include": True}}
        optional = {"temperature": temperature, "top_p": 0.9, "seed": self.seed}
        dropped = sorted(k for k in optional if k not in self.supported)  # recorded: not settable for this model
        payload.update({k: v for k, v in optional.items() if k in self.supported})
        if self.think and "reasoning" in self.supported:
            payload["reasoning"] = {"effort": self.think if isinstance(self.think, str) else "low"}
        start = perf_counter()
        out = self._request(payload)
        choice = (out.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        usage = out.get("usage") or {}
        return Generation(message.get("content") or "", usage.get("prompt_tokens"), usage.get("completion_tokens"),
                          perf_counter() - start,
                          {"done_reason": choice.get("finish_reason"), "model": out.get("model", self.model),
                           "provider": out.get("provider"), "id": out.get("id"), "cost": usage.get("cost"),
                           "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                           "think": self.think, "not_supported_by_model": dropped})


def rule_author(spec: str, *, context_window_tokens: int, seed: int, think: str | bool = "low"):
    """``openrouter:<model>`` -> OpenRouter, otherwise a local Ollama model."""
    if spec.startswith("openrouter:"):
        return OpenRouterProvider(spec.split(":", 1)[1], seed=seed, think=think)
    return OllamaChatProvider(spec, context_window_tokens=context_window_tokens, seed=seed, think=think)
