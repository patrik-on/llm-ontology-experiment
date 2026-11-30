"""D2 rules written entirely by the model (catalogue ``free``, prompt ``d2-model-rule-v5``).

People supply only the facts (a description of the code with roles taken from the request:
the requested method, the method around the target line, the old and the new name ...). The
model writes the check itself: one SPARQL SELECT over these facts, in the form of the
handwritten D1 rules, plus a message. The code only wraps it into a SHACL shape and checks it:

* read-only SELECT, no PREFIX/SERVICE/FROM/updates, ``$this`` is the request;
* only fact names of the vocabulary (``lo:...``), no full IRIs;
* no concrete names: every string constant must be a vocabulary value (kinds, roles,
  operations, modifiers), never a method/variable/class name of the task (``specific_name``);
* the message uses only variables the query selects;
* it runs within a time limit on the answer it came from.

Acceptance is then the same independent check as for every D2 proposal (``verify``): the rule
must flag the triggering answer, catch a real error on another task and flag no correct one.
"""
from __future__ import annotations

import multiprocessing as mp
import re

from rdflib import Graph

from llm_ontology.repair import rules as R
from llm_ontology.repair.java_facts import LO, VOCABULARY

PROMPT_VERSION = "d2-model-rule-v5"
MAX_SELECT = 2000
TIME_LIMIT_SECONDS = 20
OPERATIONS = ["Extract Method", "Extract Variable", "Inline Method", "Inline Variable", "Parameterize Variable",
              "Remove Parameter", "Rename Class", "Rename Method", "Rename Parameter", "Rename Variable",
              "Replace Variable With Attribute"]
# string constants a rule may use: values the extractor itself produces, never names from a task
ALLOWED_VALUES = frozenset({
    "parameter", "local", "field", "literal", "other", "unknown", "logging", "computation", "before", "after",
    "method", "constructor", "class", "interface", "enum", "(none)",
    "public", "private", "protected", "static", "final", "abstract", "synchronized", "default",
    *OPERATIONS})
FORBIDDEN = re.compile(r"\b(SERVICE|FROM|INSERT|DELETE|LOAD|CLEAR|DROP|CREATE|COPY|MOVE|ADD|PREFIX|BASE)\b", re.I)
STRING = re.compile(r"\"((?:[^\"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)'")
PNAME = re.compile(r"(?<![\w?$])([A-Za-z][\w-]*)?:([A-Za-z_][\w-]*)")

FACT_DOCS = {
    "lo:RefactoringRequest": "class of $this: the request (one per answer)",
    "lo:operation": "request: the operation, e.g. \"Rename Variable\"",
    "lo:oldName": "request: the name that is renamed, inlined or removed (role 'old name')",
    "lo:newName": "request: the new name / the extracted or new element (role 'new name')",
    "lo:oldType": "request: type that belongs to the old name", "lo:newType": "request: type of the new name",
    "lo:requestExpression": "request (Extract Variable): the expression to extract, whitespace-normalised",
    "lo:requestedSignature": "request: name and parameter types of the requested method, e.g. foo(int, String)",
    "lo:targetMethodInInput": "request: true if the input declares a method with the requested name",
    "lo:targetSignatureInOutput": "request: true if the output declares the requested name with the requested "
                                  "parameter types",
    "lo:targetMethodBefore": "request -> the method around the changed lines, in the input (role 'source method')",
    "lo:sourceMethodAfter": "request -> the same source method as found in the output",
    "lo:targetMethodAfter": "request -> the requested method as found in the output",
    "lo:Method": "class of the three method nodes above",
    "lo:name": "name of a method, member, parameter, local or use",
    "lo:hasParameter": "method -> a parameter (lo:name, lo:typeName, lo:position)",
    "lo:typeName": "type of a parameter", "lo:position": "0-based position of a parameter",
    "lo:declaresLocal": "method -> a local variable declaration (lo:name, lo:line, lo:initializer)",
    "lo:initializer": "initialiser of a local variable, whitespace-normalised ('' if none)",
    "lo:hasUse": "method -> one use of the old or the new name in its body (lo:name, lo:line, lo:resolvesKind, "
                 "lo:usageRole)",
    "lo:resolvesKind": "what a use refers to: \"parameter\", \"local\", \"field\", \"literal\", \"unknown\"",
    "lo:usageRole": "\"logging\" if the use is inside a logging call, else \"computation\"",
    "lo:line": "line number (in the input for input nodes, in the output for output nodes)",
    "lo:statementCount": "number of statements of a method body",
    "lo:expressionOccurrences": "method: how often the request's expression occurs in its body",
    "lo:callsMethod": "method: name of a method it calls in its body",
    "lo:Decl": "class of every member (class, field, method, constructor) of input and output",
    "lo:side": "member: \"before\" (input) or \"after\" (output)",
    "lo:kind": "member: \"class\", \"field\", \"method\", \"constructor\", \"interface\", \"enum\"",
    "lo:display": "member/method: readable name, e.g. method foo(int)",
    "lo:modifiers": "member: its modifiers, sorted and space separated, e.g. \"private static\" or \"(none)\"",
    "lo:checkScope": "input member: true if the request does not concern it (it must stay)",
    "lo:hasCounterpart": "input member -> the output member with the same name and parameter types",
    "lo:declaredIn": "method -> its class", "lo:isLoggingHelper": "method: true if every statement only logs",
    "lo:hasCounterpartUse": "",
}
FACT_DOCS.pop("lo:hasCounterpartUse")
assert set(FACT_DOCS) <= VOCABULARY | {"lo:RefactoringRequest", "lo:Method", "lo:Decl"}, set(FACT_DOCS) - VOCABULARY

EXAMPLE = '''SELECT $this ?m ?old ?line WHERE {
  $this lo:oldName ?old ; lo:targetMethodAfter ?ma .
  ?ma lo:display ?m ; lo:declaresLocal ?l .
  ?l lo:name ?old ; lo:line ?line .
}'''


def prompt_section(base: dict, rules_doc: dict[str, str]) -> str:
    lines = ["### Rule proposal (rule_proposal)",
             "You may write ONE new rule yourself. A rule is a SPARQL SELECT query over the facts below; every row it "
             "returns is a violation reported to the model on later tasks. $this is the request. Write the rule in "
             "general terms of the roles (the requested method, the source method, the old name, the new name ...): "
             "never put a concrete method, variable, class or type name from this task into the query. String "
             "constants are allowed only for the fixed values listed with the facts.", "",
             "Active rules (target_rule for revise):"]
    lines += [f"- {rid}: {doc}" for rid, doc in rules_doc.items()]
    lines += ["", "Facts (prefix lo:, already declared):"]
    lines += [f"- {f}: {doc}" for f, doc in FACT_DOCS.items()]
    lines += ["", "Example (the handwritten rule \"the old local variable is still declared in the requested method\"):",
              EXAMPLE, "",
              "Answers:",
              '1. add: {"decision": "add", "evidence": {"line": <line in your answer>, "snippet": "<exact text '
              'copied from your answer>"}, "applies_when": "<operation>", "select": "<SPARQL SELECT with $this>", '
              '"message": "<message for the model; may use {?var} of the selected variables>"}',
              '2. revise: the same fields plus "target_rule": "<active rule ID>" (adds your query to that rule).',
              '3. none: {"decision": "none", "covered_by": {"rule": "<rule ID or none>", "report": "<report or '
              'empty>"}, "reason": "<why no change>"}.', "",
              "Rules for the answer:",
              "- evidence.snippet must be copied character for character from your answer above; it is checked.",
              "- The query must return a row for your failed answer and must not return rows for correct answers; "
              "it is tested on other tasks before it is used.",
              "- If an active rule already reports this error exactly, answer none and cite that report in covered_by; "
              'otherwise covered_by is {"rule": "none", "report": ""}.']
    return "\n".join(lines)


def schema(rule_ids: list[str]) -> dict:
    evidence = {"type": "object", "properties": {"line": {"type": "integer"}, "snippet": {"type": "string"}},
                "required": ["snippet"], "additionalProperties": False}
    common = {"evidence": evidence, "applies_when": {"type": "string", "enum": OPERATIONS},
              "select": {"type": "string", "maxLength": MAX_SELECT},
              "message": {"type": "string", "maxLength": R.MAX_MESSAGE}}
    keys = ["decision", "evidence", "applies_when", "select", "message"]
    add = {"type": "object", "properties": {"decision": {"type": "string", "enum": ["add"]}, **common},
           "required": keys, "additionalProperties": False}
    revise = {"type": "object", "properties": {"decision": {"type": "string", "enum": ["revise"]}, **common,
                                               "target_rule": {"type": "string", "enum": sorted(rule_ids)}},
              "required": keys + ["target_rule"], "additionalProperties": False}
    none = {"type": "object", "properties": {"decision": {"type": "string", "enum": ["none"]},
                                             "covered_by": {"type": "object", "additionalProperties": False,
                                                            "required": ["rule", "report"],
                                                            "properties": {"rule": {"type": "string",
                                                                                    "enum": sorted(rule_ids) + ["none"]},
                                                                           "report": {"type": "string"}}},
                                             "reason": {"type": "string"},
                                             "missing_facts": {"type": "array", "items": {"type": "string"}}},
            "required": ["decision", "covered_by", "reason"], "additionalProperties": False}
    return {"anyOf": [add, revise, none]}


def _strip_strings(text: str) -> str:
    return STRING.sub('""', text)


def check_query(select: str, applies_when: str) -> dict:
    """Static checks of a model-written SELECT; returns {"select": wrapped query, "vars": [...]}."""
    from rdflib.plugins.sparql import prepareQuery

    text = select.strip()
    if not text or len(text) > MAX_SELECT or '"""' in text:
        raise R.ProposalError("bad_query", "empty or too long")
    if applies_when not in OPERATIONS:
        raise R.ProposalError("wrong_operation", applies_when)
    code = _strip_strings(text)
    if FORBIDDEN.search(code) or re.search(r"<[^>\s]*[:/#][^>\s]*>", code):
        raise R.ProposalError("bad_query", "only a plain SELECT over lo: facts is allowed (no PREFIX, IRIs, updates)")
    if not re.match(r"(?is)^SELECT\s", text) or "$this" not in code:
        raise R.ProposalError("bad_query", "must be SELECT ... with $this")
    for prefix, local in PNAME.findall(code):
        if prefix in ("", "lo"):
            if f"lo:{local}" not in VOCABULARY | {"lo:RefactoringRequest", "lo:Method", "lo:Decl"} or prefix == "":
                raise R.ProposalError("unknown_fact", f"{prefix}:{local}")
        else:
            raise R.ProposalError("unknown_fact", f"{prefix}:{local}")
    for a, b in STRING.findall(text):
        value = a or b
        if value and value not in ALLOWED_VALUES:
            raise R.ProposalError("specific_name", value[:80])
    # $this is a request of the stated operation (the shape targets every request)
    brace = text.index("{", re.search(r"(?i)\bWHERE\b", text).end() if re.search(r"(?i)\bWHERE\b", text) else 0)
    wrapped = text[:brace + 1] + f'\n        $this lo:operation "{applies_when}" .' + text[brace + 1:]
    try:
        query = prepareQuery(wrapped.replace("$this", "?this"), initNs={"lo": LO})
    except Exception as exc:
        raise R.ProposalError("bad_query", str(exc)[:200])
    names = [str(v) for v in query.algebra.get("PV", [])]
    if "this" not in names:
        raise R.ProposalError("bad_query", "$this must be selected")
    return {"select": wrapped, "vars": [n for n in names if n != "this"]}


# Concrete code in a message: a quoted fragment, a camelCase identifier or a call such as foo(...). Names must
# come from message variables ({?name}), or the message misleads on every other task (it was found to say
# 'in' / 'new FileInputStream(fileName)' from the task where the rule was written).
QUOTED = re.compile(r"'([^']+)'|\"([^\"]+)\"|`([^`]+)`")
CODE_TOKEN = re.compile(r"\b[a-z]+[A-Z]\w*\b|\b[A-Za-z_]\w*\(")


def check_message(message: str, variables: list[str]) -> str:
    message = message.strip()
    used = set(re.findall(r"\{\?(\w+)\}", message))
    if not message or "\n" in message or len(message) > R.MAX_MESSAGE or used - set(variables) \
            or re.search(r"[{}]", re.sub(r"\{\?\w+\}", "", message)):
        raise R.ProposalError("bad_message", message[:80])
    plain = re.sub(r"\{\?\w+\}", "", message)
    for parts in QUOTED.findall(plain):
        value = next(p for p in parts if p).strip()
        if value and value not in ALLOWED_VALUES:
            raise R.ProposalError("specific_name", "message: " + value[:70])
    token = CODE_TOKEN.search(plain)
    if token:
        raise R.ProposalError("specific_name", "message: " + token.group(0)[:70])
    return message


def _run(ttl: str, data: str, out) -> None:
    try:
        from pyshacl import validate
        validate(Graph().parse(data=data, format="turtle"), shacl_graph=Graph().parse(data=ttl, format="turtle"),
                 advanced=True, allow_warnings=True)
        out.put(("ok", ""))
    except Exception as exc:  # noqa: BLE001 - any failure of the model's query is a rejection reason
        out.put(("error", str(exc)[:300]))


def runs_in_time(constraint: dict, trigger: Graph | None) -> None:
    """Execute the shape once on the triggering facts in a separate process with a time limit."""
    if trigger is None:
        return
    base = {"rules": [{"id": "X0", "origin": "check", "constraints": [constraint]}], "handwritten_ttl": ""}
    ttl = R.render(base)
    ctx = mp.get_context("fork")
    out = ctx.Queue()
    proc = ctx.Process(target=_run, args=(ttl, trigger.serialize(format="turtle"), out))
    proc.start()
    proc.join(TIME_LIMIT_SECONDS)
    if proc.is_alive():
        proc.terminate()
        proc.join()
        raise R.ProposalError("timeout", f"query did not finish within {TIME_LIMIT_SECONDS} s")
    status, detail = out.get() if not out.empty() else ("error", "no result")
    if status != "ok":
        raise R.ProposalError("query_error", detail)


def to_constraint(p, answer: str | None, evidence_check, trigger: Graph | None = None) -> tuple[dict, dict]:
    if not p.select or not p.applies_when or p.evidence is None:
        raise R.ProposalError("missing_fields", "select, applies_when, evidence")
    checked = check_query(p.select, p.applies_when)
    message = check_message(p.message, checked["vars"])
    evidence = evidence_check(p.evidence, answer)
    used = sorted({f"lo:{local}" for prefix, local in PNAME.findall(_strip_strings(p.select)) if prefix == "lo"})
    constraint = {"kind": "sparql", "select": checked["select"], "required_facts": used, "message": message, "applies_when": p.applies_when,
                  "model_select": p.select, "evidence": p.evidence.model_dump(), "prompt_version": PROMPT_VERSION}
    runs_in_time(constraint, trigger)
    return constraint, evidence
