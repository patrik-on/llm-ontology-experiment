"""D1 v3: rules R3-R9 for the other operations (synthetic examples only)."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pyshacl")
pytest.importorskip("tree_sitter_java")

from llm_ontology.repair import java_facts as J  # noqa: E402
from llm_ontology.repair import rules as R  # noqa: E402

D1 = Path(__file__).resolve().parents[2] / "configs/repair/rules_d1/refactoring.ttl"
BEFORE = """public class A {
    private int f;
    public int run(int x, int y) {
        int t = x + y;
        return t * 2;
    }
}
"""


def rules(after, request, line=4):
    d1 = R.load_d1("refactoring", D1)
    return sorted({r["rule"] for r in R.violations(R.findings(J.refactoring_graph(BEFORE, after, request, line), d1))})


EV = "Extract Variable\tsum : int in method public run(x int, y int) : int from class a.A\nExtract exactly this original expression: x + y"
IV = "Inline Variable\tt : int in method public run(x int, y int) : int from class a.A"
RV = "Rename Variable\tt : int to total : int in method public run(x int, y int) : int from class a.A"
RP = "Rename Parameter\ty : int to other : int in method public run(x int, other int) : int from class a.A"
RM = "Remove Parameter\ty : int in method public run(x int, y int) : int from class a.A"
RVA = "Replace Variable With Attribute\tt : int to total : int in method public run(x int, y int) : int from class a.A"
RMe = "Rename Method\tpublic run(x int, y int) : int renamed to public compute(x int, y int) : int in class a.A"


@pytest.mark.parametrize("request_, bad, good, rule", [
    (EV, BEFORE, BEFORE.replace("int t = x + y;", "int sum = x + y;\n        int t = sum;"), "R3"),
    (EV, BEFORE.replace("int t = x + y;", "int sum = x;\n        int t = sum + y;"),
     BEFORE.replace("int t = x + y;", "int sum = x + y;\n        int t = sum;"), "R3"),
    (IV, BEFORE, BEFORE.replace("int t = x + y;\n        return t * 2;", "return (x + y) * 2;"), "R4"),
    (RV, BEFORE, BEFORE.replace(" t ", " total ").replace("t * 2", "total * 2"), "R5"),
    (RP, BEFORE, BEFORE.replace("int y)", "int other)").replace("x + y", "x + other"), "R5"),
    (RM, BEFORE, BEFORE.replace(", int y)", ")").replace("x + y", "x"), "R6"),
    (RVA, BEFORE, BEFORE.replace("private int f;", "private int f;\n    private int total;")
     .replace("int t = x + y;\n        return t * 2;", "total = x + y;\n        return total * 2;"), "R7"),
    (RMe, BEFORE, BEFORE.replace("run(", "compute("), "R9"),
])
def test_rule_flags_the_error_and_not_the_correct_answer(request_, bad, good, rule):
    assert rule in rules(bad, request_)
    assert rule not in rules(good, request_)


def test_extract_method_must_call_the_new_method():
    request = ("Extract Method\tprivate add(x int, y int) : int extracted from public run(x int, y int) : int "
               "in class a.A")
    new_method = "\n    private int add(int x, int y) {\n        return x + y;\n    }\n}\n"
    not_called = BEFORE.rstrip()[:-1] + new_method
    called = not_called.replace("int t = x + y;", "int t = add(x, y);")
    assert "R8" in rules(not_called, request) and "R8" not in rules(called, request)
