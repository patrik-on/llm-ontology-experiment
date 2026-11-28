"""D2 rules from a fill-in template (catalogue ``template``, prompt ``d2-rule-sentence-v6``).

Not a catalogue of prepared conditions: the template is a small grammar. The model fills one or
two sentences of the form

    In <where> there must / must not be a <what> with <which name> [<extra>]

with words from the fact vocabulary (roles of the request, never concrete names). The code
translates the sentences into one SPARQL SELECT and from there into SHACL; then the same
checks as for D3 apply (``free_rule.check_query``: only vocabulary facts and values, no concrete
name, runs within the time limit). Two sentences must both hold for a violation.
"""
from __future__ import annotations

from llm_ontology.repair import free_rule as F
from llm_ontology.repair import rules as R

PROMPT_VERSION = "d2-rule-sentence-v7"  # v7: neutral examples (invented operation)
WHERE = {
    "requested method after": ("method", "lo:targetMethodAfter"),
    "source method after": ("method", "lo:sourceMethodAfter"),
    "source method before": ("method", "lo:targetMethodBefore"),
    "class after": ("class", "after"),
    "class before": ("class", "before"),
}
WHAT = {
    "local variable": "method", "parameter": "method", "use of the name": "method", "call of a method": "method",
    "field": "class", "method": "class",
}
NAME = {"old name": "lo:oldName", "new name": "lo:newName"}
EXPECT = ("must exist", "must not exist")
EXTRA = {
    "none": None,
    "initialised with the requested expression": ("local variable", "FILTER (?init = ?expr)"),
    "initialised with another expression": ("local variable", "FILTER (?init != ?expr)"),
    "used for logging": ("use of the name", 'FILTER (?role = "logging")'),
    "used in the computation": ("use of the name", 'FILTER (?role = "computation")'),
    "referring to a parameter": ("use of the name", 'FILTER (?kind = "parameter")'),
    "referring to a local variable": ("use of the name", 'FILTER (?kind = "local")'),
}
MAX_SENTENCES = 2


def schema(rule_ids: list[str]) -> dict:
    sentence = {"type": "object", "additionalProperties": False,
                "required": ["where", "expect", "what", "name", "extra"],
                "properties": {"where": {"type": "string", "enum": list(WHERE)},
                               "expect": {"type": "string", "enum": list(EXPECT)},
                               "what": {"type": "string", "enum": list(WHAT)},
                               "name": {"type": "string", "enum": list(NAME)},
                               "extra": {"type": "string", "enum": list(EXTRA)}}}
    evidence = {"type": "object", "properties": {"line": {"type": "integer"}, "snippet": {"type": "string"}},
                "required": ["snippet"], "additionalProperties": False}
    common = {"evidence": evidence, "applies_when": {"type": "string", "enum": F.OPERATIONS},
              "sentences": {"type": "array", "items": sentence, "minItems": 1, "maxItems": MAX_SENTENCES},
              "message": {"type": "string", "maxLength": R.MAX_MESSAGE}}
    keys = ["decision", "evidence", "applies_when", "sentences", "message"]
    add = {"type": "object", "properties": {"decision": {"type": "string", "enum": ["add"]}, **common},
           "required": keys, "additionalProperties": False}
    revise = {"type": "object", "properties": {"decision": {"type": "string", "enum": ["revise"]}, **common,
                                               "target_rule": {"type": "string", "enum": sorted(rule_ids)}},
              "required": keys + ["target_rule"], "additionalProperties": False}
    none = F.schema(rule_ids)["anyOf"][2]
    return {"anyOf": [add, revise, none]}


def prompt_section(base: dict, rules_doc: dict[str, str]) -> str:
    lines = ["### Your own rule (rule_proposal)",
             "After this failure you may write ONE rule for yourself. It will check your next answers (also the "
             "next attempt of this task) and report a violation whenever your code breaks it. Write it by filling "
             "in one or two sentences of this form:", "",
             "  In <where> there <must exist | must not exist> a <what> with <which name> [<extra>].", "",
             "Choose every part from these lists (they describe roles, so the rule works for every task):",
             "- where: " + " | ".join(WHERE),
             "  (requested method = the method the request names; source method = the method that contained the "
             "changed code in the input; after = your output, before = the input)",
             "- what: " + " | ".join(WHAT) + "  (field and method need a class; the others need a method)",
             "- which name: old name (the name the request removes, renames or inlines) | new name (the name the "
             "request introduces)",
             "- extra: " + " | ".join(EXTRA) + "  (initialised ... only for a local variable; used/referring ... "
             "only for a use of the name)", "",
             "How to fill it in:",
             "- Describe the error you just made, as a general rule of the operation, not of this file. Ask: what "
             "would a correct answer of this operation always have, or never have?",
             "- Use 'must not exist' for something that should have disappeared (an old local, an old parameter, "
             "the old method) and 'must exist' for something that is missing (the new local, the new parameter, "
             "the new field, the call of the extracted method).",
             "- Use two sentences only if the error needs both (e.g. the old local still exists AND the new "
             "parameter does not).",
             "- Do not write a rule that a correct answer would break, and do not restate an active rule; if an "
             "active rule already reports the error, answer none.",
             "- The message says how to fix it; it may use {?m} (the method) and {?name} (the name) and, for "
             "'must not exist' of a local variable or a use, {?line}.", "",
             "Examples of the form only. They use an invented operation \"Move Widget\" that does not exist; "
             "do not copy them, write the rule for the operation of this task:",
             "- \"Move Widget\" removes something: In source method after there must not exist a local variable "
             'with old name. -> "{?name} is still declared in {?m} (line {?line}); remove it."',
             "- \"Move Widget\" adds something: In class after there must exist a field with new name. -> "
             '"Declare the field {?name}."',
             "- Two sentences that must both hold: In requested method after there must not exist a parameter with "
             "new name. + In source method after there must exist a use of the name with old name.",
             "Bad examples (do not do this):",
             "- A rule about something the operation does not touch (a correct answer of the operation could break "
             "it, so it reports correct code).",
             "- A rule that only repeats an active rule's report.", "",
             "Active rules (target_rule for revise):"]
    lines += [f"- {rid}: {doc}" for rid, doc in rules_doc.items()]
    lines += ["", "Answers:",
              '1. add: {"decision": "add", "evidence": {"line": <line in your answer>, "snippet": "<exact text '
              'copied from your answer>"}, "applies_when": "<operation>", "sentences": [{"where": "...", "expect": '
              '"...", "what": "...", "name": "...", "extra": "none"}], "message": "<how to fix it>"}',
              '2. revise: the same fields plus "target_rule": "<active rule ID>".',
              '3. none: {"decision": "none", "covered_by": {"rule": "<rule ID or none>", "report": "<report or '
              'empty>"}, "reason": "<why no rule>"}.',
              "evidence.snippet must be copied character for character from your answer above; it is checked."]
    return "\n".join(lines)


def compile_sentences(sentences: list[dict], applies_when: str) -> tuple[str, list[str]]:
    """The sentences as one SPARQL SELECT (all of them must be violated) and its message variables."""
    if not sentences or len(sentences) > MAX_SENTENCES:
        raise R.ProposalError("bad_combination", f"1 to {MAX_SENTENCES} sentences")
    parts, selected, method_var = [], [], None
    for i, s in enumerate(sentences):
        if s.get("where") not in WHERE or s.get("what") not in WHAT or s.get("name") not in NAME \
                or s.get("expect") not in EXPECT or s.get("extra", "none") not in EXTRA:
            raise R.ProposalError("bad_combination", str(s)[:160])
        scope, anchor = WHERE[s["where"]]
        if WHAT[s["what"]] == "class" and scope == "method":  # "a method/field in the method" = in its class
            scope, anchor = "class", "before" if s["where"].endswith("before") else "after"
        if WHAT[s["what"]] != scope:
            raise R.ProposalError("bad_combination", f"a {s['what']} needs a {WHAT[s['what']]}, not {s['where']}")
        extra = EXTRA[s.get("extra", "none")]
        if extra and extra[0] != s["what"]:
            raise R.ProposalError("bad_combination", f"'{s['extra']}' does not apply to a {s['what']}")
        n, x = f"?name{i}", f"?x{i}"
        head = f"$this {NAME[s['name']]} {n} ."
        if scope == "method":
            w = f"?w{i}"
            head += f" $this {anchor} {w} . {w} lo:display ?m{i} ."
            method_var = method_var or f"?m{i}"
            body = {"local variable": f"{w} lo:declaresLocal {x} . {x} lo:name {n} ; lo:line ?line{i} .",
                    "parameter": f"{w} lo:hasParameter {x} . {x} lo:name {n} .",
                    "use of the name": f"{w} lo:hasUse {x} . {x} lo:name {n} ; lo:line ?line{i} ; "
                                       f"lo:usageRole ?role ; lo:resolvesKind ?kind .",
                    "call of a method": f"{w} lo:callsMethod {n} ."}[s["what"]]
        else:
            body = f'{x} a lo:Decl ; lo:side "{anchor}" ; lo:kind "{s["what"]}" ; lo:name {n} .'
        if extra and s["what"] == "local variable":
            body += f" {x} lo:initializer ?init . $this lo:requestExpression ?expr . {extra[1]}"
        elif extra:
            body += f" {extra[1]}"
        if s["expect"] == "must not exist":
            parts.append(f"{head}\n        {body}")
            if "?line" in body:
                selected.append(f"?line{i}")
        else:
            parts.append(f"{head}\n        FILTER NOT EXISTS {{ {body} }}")
        selected.append(n)
    names = [v for v in dict.fromkeys([*(["?m0"] if method_var == "?m0" else [method_var] if method_var else []),
                                       *selected]) if v]
    select = "SELECT $this " + " ".join(names) + " WHERE {\n        " + "\n        ".join(parts) + "\n      }"
    return select, names


def to_constraint(p, answer: str | None, evidence_check, trigger=None) -> tuple[dict, dict]:
    if not p.sentences or not p.applies_when or p.evidence is None:
        raise R.ProposalError("missing_fields", "sentences, applies_when, evidence")
    select, names = compile_sentences([dict(s) for s in p.sentences], p.applies_when)
    checked = F.check_query(select, p.applies_when)  # same checks as for a query the model writes itself
    # the message speaks of {?m}, {?name}, {?line}: map them onto the variables of the first sentence
    alias = {"m": next((v[1:] for v in names if v.startswith("?m")), None),
             "name": "name0", "line": next((v[1:] for v in names if v.startswith("?line")), None)}
    message = p.message
    for loose, short in (("{m}", "m"), ("{method}", "m"), ("{name}", "name"), ("{new name}", "name"),
                         ("{old name}", "name"), ("{line}", "line")):  # placeholders written without "?"
        message = message.replace(loose, "{?" + short + "}")
    for short, var in alias.items():
        if var:
            message = message.replace("{?" + short + "}", "{?" + var + "}")
    message = F.check_message(message, checked["vars"])
    evidence = evidence_check(p.evidence, answer)
    constraint = {"kind": "sparql", "select": checked["select"], "message": message, "applies_when": p.applies_when,
                  "sentences": [dict(s) for s in p.sentences], "evidence": p.evidence.model_dump(),
                  "required_facts": sorted({f"lo:{local}" for prefix, local in F.PNAME.findall(select)
                                            if prefix == "lo"}),
                  "prompt_version": PROMPT_VERSION}
    F.runs_in_time(constraint, trigger)
    return constraint, evidence
