"""D2 rules written by the model (catalogue free): checks of the query and acceptance on the pool."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pyshacl")
pytest.importorskip("tree_sitter_java")

from llm_ontology.repair import free_rule as F  # noqa: E402
from llm_ontology.repair import proposal as P  # noqa: E402
from llm_ontology.repair import rules as R  # noqa: E402
from llm_ontology.repair.mock import SyntheticRefactoringTask  # noqa: E402
from llm_ontology.repair.replay import validate  # noqa: E402
from llm_ontology.repair.state import RuleState  # noqa: E402
from llm_ontology.repair.verify import load_pool  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
FIX = REPO / "data/repair/mechanism"
D1 = REPO / "configs/repair/rules_d1/refactoring.ttl"

# "every use of the new parameter in the requested method is a logging use" - general, by roles only
LOGGING_ONLY = """SELECT $this ?m ?new WHERE {
  $this lo:newName ?new ; lo:targetMethodAfter ?ma .
  ?ma lo:display ?m ; lo:hasParameter ?p . ?p lo:name ?new .
  FILTER NOT EXISTS { ?ma lo:hasUse ?u . ?u lo:name ?new ; lo:resolvesKind "parameter" ; lo:usageRole "computation" }
}"""


def proposal(select=LOGGING_ONLY, **over):
    p = {"decision": "add", "evidence": {"snippet": 'log.info("rate " + rate);'}, "applies_when": "Parameterize Variable",
         "select": select, "message": "{?m} uses the new parameter '{?new}' only for logging; the computation must use it."}
    p.update(over)
    return p


@pytest.fixture
def env():
    task = SyntheticRefactoringTask.from_file(FIX / "loop_cases.json")
    case = task.cases()[1]  # Pricer: rate is only logged
    return task, case, R.load_d1("refactoring", D1), task.facts(case, case["bad"])


def test_general_rule_is_valid_and_flags_its_answer(env):
    task, case, d1, trigger = env
    res = validate(proposal(), d1, case["bad"], [], "free", trigger)
    assert res["valid"], res
    new, rid, _ = P.apply(d1, P.RuleProposal.model_validate(proposal()), "t", case["bad"], "free", trigger)
    rows = R.violations(R.findings(trigger, new), rid)
    assert rid == "X1" and rows and "only for logging" in rows[0]["message"]
    c = new["rules"][-1]["constraints"][0]
    assert c["kind"] == "sparql" and 'lo:operation "Parameterize Variable"' in c["select"]
    assert "lo:usageRole" in c["required_facts"]


@pytest.mark.parametrize("select, code", [
    (LOGGING_ONLY.replace("?p lo:name ?new", '?p lo:name "rate"'), "specific_name"),
    (LOGGING_ONLY.replace("lo:hasParameter", "lo:invokesMethod"), "unknown_fact"),
    ("PREFIX ex: <http://x/>\n" + LOGGING_ONLY, "bad_query"),
    (LOGGING_ONLY.replace("lo:display ?m", "<http://evil/p> ?m"), "bad_query"),
    ("SELECT ?m WHERE { ?x lo:display ?m }", "bad_query"),           # no $this
    ("DELETE WHERE { $this ?p ?o }", "bad_query"),
    ("SELECT $this WHERE { $this lo:newName ?n ", "bad_query"),      # does not parse
])
def test_query_rejections(env, select, code):
    _, case, d1, trigger = env
    res = validate(proposal(select), d1, case["bad"], [], "free", trigger)
    assert (res["valid"], res["reason"]) == (False, code), res


def test_message_must_use_selected_variables(env):
    _, case, d1, trigger = env
    res = validate(proposal(message="{?secret} is wrong"), d1, case["bad"], [], "free", trigger)
    assert (res["valid"], res["reason"]) == (False, "bad_message")


def test_free_rule_goes_through_the_same_verification(env, tmp_path):
    task, case, d1, trigger = env
    pool = load_pool(FIX / "dev_pool.json")
    state = RuleState(tmp_path / "d2", d1)
    state.begin_task("t", "g2")
    entry = state.propose(task="t", group="g2", proposal=proposal(), evidence={}, trigger=trigger, pool=pool,
                          answer=case["bad"], reports=[], catalogue="free")
    # without the logging-helper exception the rule also flags a correct helper in the pool
    assert entry["decision"] == "rejected" and entry["reason"] == "flags_correct_example", entry
    helper = LOGGING_ONLY.replace("\n}", "\n  FILTER NOT EXISTS { ?ma lo:isLoggingHelper true }\n}")
    state.begin_task("t2", "g2b")
    entry = state.propose(task="t2", group="g2", proposal=proposal(helper), evidence={}, trigger=trigger, pool=pool,
                          answer=case["bad"], reports=[], catalogue="free")
    assert entry["decision"] == "accepted", entry
    assert R.base_hash(R.load_d1("refactoring", D1)) == R.base_hash(state.load_version(0))


def test_prompt_and_schema(env):
    _, _, d1, _ = env
    text = P.prompt_section(d1, "free")
    assert "never put a concrete method" in text and "lo:targetMethodAfter" in text and "SELECT $this" in text
    add = P.schema(d1, "free")["anyOf"][0]
    assert add["properties"]["applies_when"]["enum"] == F.OPERATIONS and "select" in add["required"]


@pytest.mark.parametrize("cite, ok", [
    ("The modifiers of class Calc changed from 'public' to '(none)'. The requested operation does not change "
     "modifiers; restore them.", True),                                  # article instead of the rule ID
    ("r1 MODIFIERS of class Calc changed from 'public' to '(none)'. The requested operation does not change "
     "modifiers; restore them.", True),                                  # case
    ("The requested operation does not change modifiers; restore them.", False),  # no declaration named
])
def test_cited_report_variants(cite, ok):
    d1 = R.load_d1("refactoring", D1)
    report = ("R1 modifiers of class Calc changed from 'public' to '(none)'. The requested operation does not change "
              "modifiers; restore them.")
    res = validate({"decision": "none", "covered_by": {"rule": "R1", "report": cite}, "reason": "R1 already reports it"},
                   d1, "", [report], "free")
    assert res["valid"] is ok, res


def test_revision_must_add_a_report_on_its_trigger(env, tmp_path):
    """Revising R2 with a query that does not hold for the trigger is rejected even though R2 itself
    already flags the trigger for another reason."""
    task, case, d1, trigger = env
    never = LOGGING_ONLY.replace("lo:hasParameter ?p . ?p lo:name ?new .",
                                 "lo:hasParameter ?p . ?p lo:name ?new ; lo:position 99 .")
    state = RuleState(tmp_path / "d2", d1)
    state.begin_task("t", "g2")
    entry = state.propose(task="t", group="g2", proposal=proposal(never, decision="revise", target_rule="R2"),
                          evidence={}, trigger=trigger, pool=load_pool(FIX / "dev_pool.json"), answer=case["bad"],
                          reports=[], catalogue="free")
    assert (entry["decision"], entry["reason"]) == ("rejected", "does_not_flag_trigger"), entry


def test_formal_acceptance_takes_every_valid_rule(env, tmp_path):
    """D3/D3o: a formally valid rule is accepted even if the held-out check would reject it."""
    task, case, d1, trigger = env
    state = RuleState(tmp_path / "d3", d1)
    state.begin_task("t", "g2")
    entry = state.propose(task="t", group="g2", proposal=proposal(), evidence={}, trigger=trigger,
                          pool=load_pool(FIX / "dev_pool.json"), answer=case["bad"], reports=[], catalogue="free",
                          acceptance="formal")
    assert (entry["decision"], entry["version"], entry["acceptance"]) == ("accepted", 1, "formal")
    assert entry["verification"] == {"decision": "rejected", "reason": "flags_correct_example"}
    bad = RuleState(tmp_path / "d3b", d1)
    bad.begin_task("t", "g2")
    entry = bad.propose(task="t", group="g2", proposal=proposal(LOGGING_ONLY.replace("?new .", '"rate" .', 1)),
                        evidence={}, trigger=trigger, pool=[], answer=case["bad"], reports=[], catalogue="free",
                        acceptance="formal")
    assert (entry["decision"], entry["reason"]) == ("rejected", "specific_name")  # formal checks still apply


@pytest.mark.parametrize("message", [
    "Add a new local variable 'in' initialized with the requested expression 'new FileInputStream(fileName)'.",
    "Declare the field containersStateDir in the class.",
    "Call getName( from {?m}.",
    'Remove "file" from {?m}.',
])
def test_message_with_concrete_code_is_rejected(message):
    with pytest.raises(R.ProposalError) as err:
        F.check_message(message, ["m", "name0"])
    assert err.value.code == "specific_name"


@pytest.mark.parametrize("message", [
    "Declare {?name0} in {?m} with the requested expression.",
    "Local variable {?name0} is still declared in {?m}; inline it and remove it.",
    "Keep the modifier 'public' of {?m}.",
])
def test_general_message_is_accepted(message):
    assert F.check_message(message, ["m", "name0"]) == message


def test_rule_summary_tolerates_a_string_proposal(tmp_path):
    """Qwen3.5 once answered rule_proposal with a plain string; the report must still be built."""
    import json

    from llm_ontology.repair.report import rule_summary

    ledger = tmp_path / "rulebase_d2" / "ledger.jsonl"
    ledger.parent.mkdir()
    rows = [{"type": "task_start", "task": "t1", "group": "g", "version": 0},
            {"type": "proposal", "task": "t1", "group": "g", "proposal": "no rule needed",
             "decision": "rejected", "reason": "bad_combination"},
            {"type": "proposal", "task": "t2", "group": "h", "proposal": {"decision": "add"},
             "decision": "rejected", "reason": "evidence_not_found"}]
    ledger.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    summary = rule_summary(tmp_path, "D2")
    assert summary["proposals"] == 2 and summary["add_or_revise"] == 1
