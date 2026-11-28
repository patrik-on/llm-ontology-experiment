"""D2 rules from rule sentences (catalogue template) and immediate use of an accepted rule."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("pyshacl")
pytest.importorskip("tree_sitter_java")

from llm_ontology.repair import proposal as P  # noqa: E402
from llm_ontology.repair import rules as R  # noqa: E402
from llm_ontology.repair import template_rule as T  # noqa: E402
from llm_ontology.repair.loop import Loop  # noqa: E402
from llm_ontology.repair.mock import ScriptedProvider, SyntheticRefactoringTask, scripted  # noqa: E402
from llm_ontology.repair.replay import validate  # noqa: E402
from llm_ontology.repair.verify import load_pool  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
FIX = REPO / "data/repair/mechanism"
D1 = REPO / "configs/repair/rules_d1/refactoring.ttl"
LOCAL_KEPT = {"where": "requested method after", "expect": "must not exist", "what": "local variable",
              "name": "old name", "extra": "none"}


def proposal(sentences, **over):
    p = {"decision": "add", "evidence": {"snippet": "return Math.min(x, 10);"}, "applies_when": "Parameterize Variable",
         "sentences": sentences, "message": "{?name} is still a local variable in {?m} (line {?line})."}
    p.update(over)
    return p


@pytest.fixture
def env():
    task = SyntheticRefactoringTask.from_file(FIX / "loop_cases.json")
    case = task.cases()[0]
    return task, case, R.load_d1("refactoring", D1)


def test_sentence_compiles_to_a_general_query():
    select, names = T.compile_sentences([LOCAL_KEPT], "Inline Variable")
    assert "lo:oldName ?name0" in select and "lo:targetMethodAfter" in select and '"' not in select
    assert names == ["?m0", "?line0", "?name0"]
    must = dict(LOCAL_KEPT, expect="must exist", name="new name", extra="initialised with the requested expression")
    select, _ = T.compile_sentences([must], "Extract Variable")
    assert "FILTER NOT EXISTS" in select and "lo:requestExpression" in select


@pytest.mark.parametrize("sentences, code", [
    ([dict(LOCAL_KEPT, where="class after")], "bad_combination"),               # a local is not in a class
    ([dict(LOCAL_KEPT, extra="used for logging")], "bad_combination"),          # extra of a use, not a local
    ([LOCAL_KEPT, LOCAL_KEPT, LOCAL_KEPT], "bad_combination"),                   # at most two sentences
    ([dict(LOCAL_KEPT, where="the method foo")], "bad_combination"),             # only listed words
])
def test_rejections(env, sentences, code):
    task, case, d1 = env
    res = validate(proposal(sentences), d1, case["bad"], [], "template", task.facts(case, case["bad"]))
    assert (res["valid"], res["reason"]) == (False, code), res


def test_member_in_a_method_means_its_class_and_loose_placeholders():
    select, _ = T.compile_sentences([dict(LOCAL_KEPT, what="field", expect="must exist", name="new name")],
                                    "Replace Variable With Attribute")
    assert 'lo:side "after" ; lo:kind "field"' in select


def test_valid_sentence_rule(env):
    task, case, d1 = env
    trigger = task.facts(case, case["bad"])
    res = validate(proposal([dict(LOCAL_KEPT, name="new name", what="parameter", expect="must exist")],
                            message="{m} must declare the parameter {new name}."), d1, case["bad"], [], "template",
                   trigger)
    assert res["valid"], res


def test_own_rule_is_used_at_once_in_the_same_task(env, tmp_path):
    task, case, d1 = env
    rule = proposal([dict(LOCAL_KEPT, what="use of the name", name="new name", extra="used for logging",
                          expect="must not exist")],
                    message="{?name} is used for logging in {?m} (line {?line}); use it in the computation.",
                    evidence={"snippet": 'log.debug("limit=" + limit);'})
    base_script = scripted(task.cases(), {})

    def respond(prompt, schema):
        if prompt.startswith("You are analysing") and "rule_proposal" in schema.get("properties", {}):
            return json.dumps({"location": "run", "cause": "limit only logged", "rule_proposal": rule})
        return base_script(prompt, schema)

    loop = Loop(tmp_path / "run", task, ScriptedProvider(respond), d1=d1, pool=load_pool(FIX / "dev_pool.json"),
                max_new_tokens=512, analysis_tokens=256, variants=("D1", "D2"), catalogue="template",
                immediate_rules=["D2"], acceptance={"D2": "formal"})
    loop.run([case])
    entry = loop.states["D2"].proposals[case["id"]]
    assert entry["decision"] == "accepted", entry
    root = tmp_path / "run/cases" / case["id"]
    feedback = (root / "D2/attempt-2/feedback.txt").read_text()
    assert "Your own rule X1" in feedback and "is used for logging in method run" in feedback
    assert "X1" not in (root / "D1/attempt-2/feedback.txt").read_text()
    completion = json.loads((root / "D2/completion.json").read_text())
    assert completion["own_rule"]["rule"] == "X1"
    report = json.loads((root / "D2/attempt-2/rules.json").read_text())  # attempt 2 checked with the own rule
    assert any(f["rule"] == "X1" for f in report["findings"])
