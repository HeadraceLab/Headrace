"""allowed_dependencies in a layer entry (the designer's answer 39; design-rules-forms section 1): the loader
(config_layers), explain_violation, enforcement_status, the MCP instructions and the schema (tests 3, 4 and 9 of the
design, and the first three rows of its table of cases); rules check's lint of the entries the loader keeps is in
tests/test_config_lint_layers.py. A mistake in an entry never allows anything (the designer's principle: a mistake
in a gate setting never loosens the gate). The check itself is in tests/test_allowed_dependencies.py."""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli_rules import lint_rules
from headrace.tools import get_all_tools

from conformance.schema_subset import errors
from test_allowed_dependencies import PYTHON, REASON, _dependency

RULES = ".headrace/rules.yaml"


def _layers(allowed, forbidden=("repositories",)) -> dict:
    views = {"name": "views", "pattern": "views/**", "forbidden_dependencies": list(forbidden)}
    if allowed is not ...:
        views["allowed_dependencies"] = allowed
    return {"layers": [views, {"name": "services", "pattern": "services/**"},
                       {"name": "repositories", "pattern": "repositories/**"}]}


def _entry(source="views/report.py", to="repositories", reason=REASON, **more) -> dict:
    entry = {"from": source, "to": to, "reason": reason}
    entry.update(more)
    return {key: value for key, value in entry.items() if value is not ...}


def _project(root: Path, rules: dict, files=PYTHON) -> Path:
    for rel, text in {**files, RULES: json.dumps(rules)}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _findings(root: Path, levels=("error", "warning", "info")):
    return [(f["level"], f["message"]) for f in lint_rules(root) if f["level"] in levels
            and not f["message"].startswith(("rules file:", "enforcement configuration", "no enforcement"))]


def _allowed(root: Path) -> bool:
    return _dependency(Headrace(str(root)), "views/report.py") == []


# ---------- test 3 and the first row: a reason missing, empty, blank or no string ----------

@pytest.mark.parametrize("reason", [..., "", "   ", 5, ["why"], None], ids=["missing", "empty", "blank", "int", "list",
                                                                           "null"])
def test_3_an_entry_without_a_reason_is_skipped_and_the_import_reported(reason, tmp_path):
    """Mutant: the reason not required (the import allowed)"""
    root = _project(tmp_path, _layers([_entry(reason=reason)]))
    assert _findings(root, ("error",)) == [
        ("error", f"rules file {RULES}: layer 'views': allowed dependency views/report.py on 'repositories' has no "
                  "reason, skipped")]
    assert not _allowed(root)
    assert "allowed_dependencies" not in Headrace(str(root)).config["layers"][0]


# ---------- the second row: the shape of the value and of an entry ----------

LIST_WORDS = "allowed_dependencies should be a list of entries with from (one file), to (one layer name) and reason"
ENTRY_WORDS = "should be a mapping with from (one file), to (one layer name) and reason"


@pytest.mark.parametrize("value", ["views/report.py", {"from": "views/report.py"}, 5, True],
                         ids=["string", "mapping", "int", "bool"])
def test_a_value_that_is_no_list_is_ignored_whole(value, tmp_path):
    root = _project(tmp_path, _layers(value))
    assert _findings(root, ("error",)) == [("error", f"rules file {RULES}: layer 'views': {LIST_WORDS}, ignored")]
    assert not _allowed(root)


def test_a_null_value_counts_as_not_written(tmp_path):
    root = _project(tmp_path, _layers(None))
    assert _findings(root, ("error", "warning")) == []
    assert not _allowed(root)


@pytest.mark.parametrize("entry", [
    "views/report.py", ["views/report.py", "repositories"],
    _entry(source=...), _entry(source=""), _entry(source="  "), _entry(source=5), _entry(source="./"),
    _entry(source="/views/report.py"), _entry(source="../views/report.py"), _entry(source="views/../../report.py"),
    _entry(source="C:" + "/views/report.py"),  # split: no machine path in the repository
    _entry(to=...), _entry(to=""), _entry(to=7), _entry(to=["repositories"]), _entry(to={"name": "repositories"}),
], ids=["string", "list", "from-missing", "from-empty", "from-blank", "from-int", "from-dot", "from-absolute",
        "from-parent", "from-leaves", "from-drive", "to-missing",
        "to-empty", "to-int", "to-list", "to-mapping"])
def test_an_entry_of_the_wrong_shape_is_skipped_with_the_three_keys_named(entry, tmp_path):
    """The good entry beside it stays in effect; nothing is allowed by the wrong one. Mutant: a list in to read as
    each of its names"""
    root = _project(tmp_path, _layers([entry, _entry(source="views/other.py")]))
    assert _findings(root, ("error",)) == [
        ("error", f"rules file {RULES}: layer 'views': allowed_dependencies item 1 {ENTRY_WORDS}, skipped")]
    assert not _allowed(root)
    assert _dependency(Headrace(str(root)), "views/other.py") == []


# ---------- test 4 and the third row: to names no layer ----------

@pytest.mark.parametrize("to", ["repositoris", "unknown", "cache"], ids=["misspelt", "unknown", "skipped-at-load"])
def test_4_to_naming_no_layer_skips_the_entry_and_rules_check_lists_the_layers(to, tmp_path):
    rules = _layers([_entry(to=to)], forbidden=("repositories", to))
    rules["layers"].append({"name": "cache"})  # no pattern: skipped at load
    root = _project(tmp_path, rules)
    errors_found = [message for level, message in _findings(root, ("error",))
                    if "allowed dependency" in message]
    assert errors_found == [f"rules file {RULES}: layer 'views': allowed dependency views/report.py on '{to}' names "
                            "no layer (layers: views, services, repositories), skipped"]
    from headrace.cli_rules import rules_check
    assert rules_check(root) == 1
    assert "allowed_dependencies" not in Headrace(str(root)).config["layers"][0]


def _unknown_layer_warnings(layers: int, entries: int):
    """The warnings of normalize_allowances for layers layers and entries allowances whose to names no layer"""
    from headrace.config_layers import normalize_allowances
    read = [{"name": f"layer_number_{i:04d}", "pattern": "src/**"} for i in range(layers)]
    read[0]["allowed_dependencies"] = [_entry(to=f"missing_{i:04d}") for i in range(entries)]
    said = []
    normalize_allowances(read, said.append)
    return said


def test_the_layer_names_are_listed_in_the_first_warning_of_a_load_only():
    """Repair line R-E, the lead's ruling 7 as changed on 2026-12-12 (ledger N-5): the warnings of entries whose to
    names no layer grow with the layers plus the entries, never with their product; the first one still lists the
    layers. Characters counted at two sizes"""
    small, large = (sum(map(len, _unknown_layer_warnings(n, n))) for n in (50, 100))
    assert large < 3 * small, f"characters of the warnings at 50 and 100 layers and entries: {small}, {large}"
    said = _unknown_layer_warnings(3, 2)
    assert said[0].endswith("names no layer (layers: layer_number_0000, layer_number_0001, layer_number_0002), "
                            "skipped"), said[0]
    assert said[1].endswith("on 'missing_0001' names no layer, skipped"), said[1]


def test_a_misspelt_reason_key_ends_in_the_first_row(tmp_path):
    entry = {"from": "views/report.py", "to": "repositories", "reasn": REASON}
    root = _project(tmp_path, _layers([entry]))
    assert [level for level, message in _findings(root, ("error",))] == ["error"]
    assert "has no reason, skipped" in _findings(root, ("error",))[0][1]
    assert not _allowed(root)


# ---------- the outputs: explain_violation, enforcement_status, the instructions ----------

def _tool(name: str):
    return next(t for t in get_all_tools() if t.get_name() == name)


def test_explain_violation_names_the_allowance(tmp_path):
    guard = Headrace(str(_project(tmp_path, _layers(...))))
    found = _tool("explain_violation").execute_tool(guard, {"violation_type": "dependency", "message": "x"})
    assert "allowed_dependencies" in found["explanation"]
    assert [fix for fix in found["fixes"] if "allowed_dependencies" in fix] == [
        "for one file that must keep a forbidden dependency for now, allow it in its layer's allowed_dependencies "
        "with from (the file), to (the layer) and a reason"]


def test_enforcement_status_lists_the_layers_whole_with_their_allowances(tmp_path):
    root = _project(tmp_path, _layers([_entry(reason=" " + REASON + " ")]))
    status = _tool("enforcement_status").execute_tool(Headrace(str(root)), {})
    layers = [item for item in status["deviations"] if item["key"] == "layers"]
    assert layers[0]["value"][0]["allowed_dependencies"] == [
        {"from": "views/report.py", "to": "repositories", "reason": REASON}]
    assert [item["key"] for item in status["deviations"]] == ["layers"]


def test_d3_the_instructions_are_unchanged_by_an_allowance(tmp_path):
    from headrace.mcp_server import server_instructions
    root = _project(tmp_path, _layers([_entry()]))
    with_it = server_instructions(Headrace(str(root)))
    (root / RULES).write_text(json.dumps(_layers(...)), encoding="utf-8")
    assert server_instructions(Headrace(str(root))) == with_it


# ---------- test 9: without the key nothing changes; the schema ----------

def test_9_without_the_key_the_layers_hold_no_new_key(tmp_path):
    guard = Headrace(str(_project(tmp_path, _layers(...))))
    assert all("allowed_dependencies" not in layer for layer in guard.config["layers"])
    assert [message for level, message in _findings(tmp_path) if "allowed" in message] == []


def _rules_schema():
    from headrace.config_schema import rules_schema
    return rules_schema()


def test_9_the_schema_accepts_the_example_and_refuses_an_entry_without_reason():
    assert errors(_rules_schema(), _layers([_entry()])) == []
    refused = errors(_rules_schema(), _layers([_entry(reason=...)]))
    assert refused and all("reason" in problem for problem in refused)
    assert errors(_rules_schema(), _layers([_entry(note="x")]))
    assert errors(_rules_schema(), _layers([_entry(to=["repositories"])]))


def test_9_the_schema_copy_is_the_generated_schema():
    from headrace.config_schema import schema_text
    copy = Path(__file__).resolve().parent.parent / "schemas" / "rules.schema.v1.json"
    assert copy.read_text(encoding="utf-8") == schema_text("rules")
