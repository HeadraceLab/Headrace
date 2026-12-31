"""A missing key never reads as a pass (design K3, its fifth commit; ledger row C05b-17; the designer's sentence of
2026-12-12, "a silence never reads as a pass"): the serialiser of a check result (core_result_json) raises for a
result without risk_score, go_ahead or risk_level, where it gave "passed, risk 0, low" before."""
import pytest

from headrace.core_result_json import MissingVerdict, answer, value

ENTRY = {"file": "a.py", "risk_score": 40, "go_ahead": False, "risk_level": "medium", "violations": [],
         "skipped_checks": []}


@pytest.mark.parametrize("key", ["risk_score", "go_ahead", "risk_level"])
def test_report_s_entry_of_a_file_without_a_verdict_key_raises(key):
    entry = {name: item for name, item in ENTRY.items() if name != key}
    with pytest.raises(MissingVerdict, match=key):
        answer("cli.report.json:files[]", entry, _part=True)


def test_report_s_entry_of_a_file_with_its_three_keys_gives_them():
    found = answer("cli.report.json:files[]", ENTRY, _part=True)
    assert (found["risk_score"], found["go_ahead"], found["risk_level"]) == (40, False, "medium")


def test_a_result_without_go_ahead_gives_no_reason_of_a_pass():
    from types import SimpleNamespace
    with pytest.raises(MissingVerdict, match="go_ahead"):
        value("block_reason@or_none", SimpleNamespace(block_reason="x"))
    assert value("block_reason@or_none", SimpleNamespace(block_reason="x", go_ahead=False)) == "x"
    assert value("block_reason@or_none", SimpleNamespace(block_reason="x", go_ahead=True)) is None


def _defaulted_reads(source: str):
    """Each read of a verdict key whose default is a pass in source: mapping.get("<key>", default) or getattr(x,
    "<key>", default) with go_ahead True, risk_score 0 or risk_level "low" (a default None gives no value, no pass)"""
    import ast
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Attribute) and node.func.attr == "get" and len(node.args) == 2:
            key, default = node.args
        elif isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) == 3:
            key, default = node.args[1:]
        else:
            continue
        if isinstance(key, ast.Constant) and isinstance(default, ast.Constant) and (key.value, default.value) in (
                ("risk_score", 0), ("go_ahead", True), ("risk_level", "low")):
            found.append(ast.unparse(node))
    return found


def test_no_slot_of_the_serialiser_reads_a_verdict_key_with_a_default():
    """The guard: no slot of the serialiser reads risk_score, go_ahead or risk_level with a pass as its default"""
    import inspect
    from headrace import core_result_json
    assert _defaulted_reads(inspect.getsource(core_result_json)) == []
    assert _defaulted_reads('x.get("go_ahead", True); getattr(y, "risk_score", 0); x.get("file", ""); '
                            'getattr(z, "risk_level", None)') == [
        "x.get('go_ahead', True)", "getattr(y, 'risk_score', 0)"]
