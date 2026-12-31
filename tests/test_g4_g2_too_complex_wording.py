"""parse_isolation and checkers/base.py share the wording of the "code too complex" reasons.

checkers/base.py classifies a parse_error by the words of its reason: the opening "code too complex", and inside
it "nesting too deep", "in the worst case", "of memory in total" and "import statement". Each module used to
keep its own copy of these literals, so a change of wording on one side would silently move a reason into the
wrong suggestion. Now parse_isolation defines them once (TOO_COMPLEX, NESTED_TOO_DEEP, WORST_CASE_ESTIMATE,
FILE_TOTAL_ESTIMATE, IMPORT_STATEMENT), every reason it raises opens with TOO_COMPLEX and carries the words its
kind is classified by, and checkers/base.py imports the same objects. The reasons stay spelled out in full in the
source (and so does the general advice of checkers/base.py), because the documents quote them and a guard checks
those quotes against the string literals of the source.
"""
import ast
from pathlib import Path

import pytest

from headrace import parse_isolation as iso
from headrace.checkers import base

SRC_PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"

SHARED = {
    "TOO_COMPLEX": ("TOO_COMPLEX", "code too complex"),
    "NESTED_TOO_DEEP": ("NESTED_TOO_DEEP", "nesting too deep"),
    "WORST_CASE_ESTIMATE": ("_WORST_CASE_ESTIMATE", "in the worst case"),
    "FILE_TOTAL_ESTIMATE": ("_FILE_TOTAL_ESTIMATE", "of memory in total"),
    "IMPORT_STATEMENT": ("_IMPORT_STATEMENT", "import statement"),
}


@pytest.mark.parametrize("name", list(SHARED))
def test_base_uses_the_parse_isolation_constant(name):
    base_name, text = SHARED[name]
    assert getattr(iso, name) == text
    assert getattr(base, base_name) is getattr(iso, name)


def _row_words(row: str, kind: str) -> str:
    """The words of a row of budgets.TABLE that a reason says (the row "names" since the lead's ruling 5 of brief w76
    at line R-E: Python's refusal takes its words from the row), with the fields as {}"""
    import string
    from headrace import budgets
    words = budgets._NAMED[row].words
    words = words[kind] if isinstance(words, dict) else words
    return "".join(literal + ("{}" if field is not None else "") for literal, field, _, _ in string.Formatter().parse(words))


def _too_complex_reasons():
    """The message of every TooComplex(...) raised in parse_isolation and in the pre-screen split out of it, with the
    f-string fields as {}; a message made from a row of budgets.TABLE (over_budget_words) is that row's words"""
    reasons = []
    nodes = [node for module in ("parse_isolation.py", "prescreen.py")
             for node in ast.walk(ast.parse((SRC_PACKAGE / module).read_text(encoding="utf-8")))]
    for node in nodes:
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "TooComplex" and node.args:
            message = node.args[0]
            if isinstance(message, ast.BinOp) and isinstance(message.op, ast.Add):
                message = message.left  # the row's words and a clause of the site's own (the memory limit)
            if isinstance(message, ast.Constant):
                reasons.append(message.value)
            elif isinstance(message, ast.Call) and getattr(message.func, "id", None) == "over_budget_words":
                reasons.append(_row_words(*(argument.value for argument in message.args[:2])))
            else:
                assert isinstance(message, ast.JoinedStr)
                reasons.append("".join(part.value if isinstance(part, ast.Constant) else "{}" for part in message.values))
    return reasons


def test_every_reason_in_parse_isolation_opens_with_the_shared_words():
    reasons = _too_complex_reasons()
    assert len(reasons) >= 10
    assert all(reason.startswith(iso.TOO_COMPLEX + ": ") for reason in reasons), reasons
    assert any(reason.startswith(f"{iso.TOO_COMPLEX}: {iso.NESTED_TOO_DEEP}") for reason in reasons)


def _reason(source, monkeypatch):
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    with pytest.raises(iso.TooComplex) as info:
        iso.guard(source)
    return str(info.value)


def test_real_reasons_carry_the_shared_words(monkeypatch):
    long_name = _reason("import " + ".".join(["a"] * 301) + "\n", monkeypatch)
    heavy_name = _reason("import " + ".".join(["a" * 2000] * 64) + "\n", monkeypatch)
    heavy_file = _reason("".join(f"import x{j:04d}." + ".".join(["ab"] * 126) + ".c\n" for j in range(200)), monkeypatch)
    for reason in (long_name, heavy_name, heavy_file):
        assert reason.startswith(iso.TOO_COMPLEX + ": ")
    assert iso.IMPORT_STATEMENT in long_name
    assert iso.WORST_CASE_ESTIMATE in heavy_name and iso.FILE_TOTAL_ESTIMATE not in heavy_name
    assert iso.WORST_CASE_ESTIMATE in heavy_file and iso.FILE_TOTAL_ESTIMATE in heavy_file
    assert base._parse_error_kind(long_name, False, False) == "long_name"
    assert base._parse_error_kind(heavy_name, False, False) == "heavy_name"
    assert base._parse_error_kind(heavy_file, False, False) == "heavy_file"


def test_general_advice_opens_with_the_shared_words():
    assert base._ADVICE["general"].startswith(iso.TOO_COMPLEX + " ")
