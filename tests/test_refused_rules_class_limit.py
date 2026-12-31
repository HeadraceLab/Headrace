"""A rules file the loader refuses is in force nowhere (the designer's letter 11 (b) of 2026-12-22; the look k1a1-4
(a)): the limit of methods per class written in it is not the limit in effect, it falls to the built-in state, including
where that is off, and the thresholds a result states name their true source (the built-in defaults). His sentence of
2026-12-05 ("A wrong value does not switch the check off") was written of a wrong value in a file that is read; it does
not reach a refused file (his letter 11 (b): "I do not stretch the sentence to a refused file")."""
import pytest

from headrace import tree_sitter_parser
from headrace.skip_notes import CLASS_METHODS_OFF_NOTE

SIX = "class Six:\n" + "".join(f"    def m{i}(self):\n        return {i}\n\n" for i in range(6))
SIX_JS = ("class Six {\n" + "".join(f"  m{i}() {{\n    return {i};\n  }}\n" for i in range(6))
          + "}\nmodule.exports = Six;\n")
# The question's example: a right limit beside a wrong level, which refuses the file
REFUSED = "size:\n  max_class_methods: 5\n  severity: loud\n"
HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()


def _answer(tmp_path, name, rules, source, text):
    from conformance.entry_calls import cli_json
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / source).write_text(text, encoding="utf-8")
    if rules is not None:
        (root / ".headrace" / name).write_text(rules, encoding="utf-8")
    return cli_json(root, "check", source, "--format", "json")


def _source_of(thresholds, key):
    """The source the thresholds name for key: its own where they give one per key, else the one of them all"""
    return (thresholds.get("sources") or {}).get(key, thresholds.get("source"))


@pytest.mark.parametrize("where", ["shared", "family"])
def test_the_class_limit_of_a_refused_file_is_not_in_effect(tmp_path, where):
    name = "rules.yaml" if where == "shared" else "rules.python.yaml"
    answer = _answer(tmp_path, name, REFUSED, "app.py", SIX)
    assert answer["thresholds"]["max_class_methods"] == 30, answer["thresholds"]
    assert [v for v in answer["violations"] if v["type"] == "size"] == [], answer["violations"]
    assert [v["type"] for v in answer["violations"]].count("rules_file") == 1, answer["violations"]


def test_the_thresholds_of_a_refused_shared_file_state_a_true_source(tmp_path):
    """The source the thresholds name is the built-in defaults, and so is every value they give: no value of the
    refused file, the class limit included"""
    answer = _answer(tmp_path, "rules.yaml", REFUSED + "  max_function_lines: 3\n", "app.py", SIX)
    thresholds = answer["thresholds"]
    assert _source_of(thresholds, "max_class_methods") == "built-in defaults", thresholds
    assert thresholds["max_class_methods"] == 30 and thresholds["max_function_lines"] == 70, thresholds
    assert answer["go_ahead"] is False and answer["risk_score"] == 100, answer


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the class records come from the tree-sitter tree")
def test_where_the_built_in_state_is_off_the_check_is_off_and_said_as_in_the_control_case(tmp_path):
    """The question's app.js: the size finding at limit 5 disappears (announced), the thresholds give null, and the
    result says the check is off in the control case's words; the verdict does not move (the rules_file error)"""
    control = _answer(tmp_path / "control", "rules.yaml", None, "app.js", SIX_JS)
    answer = _answer(tmp_path / "refused", "rules.yaml", REFUSED, "app.js", SIX_JS)
    assert [v for v in answer["violations"] if v["type"] == "size"] == [], answer["violations"]
    assert answer["thresholds"]["max_class_methods"] is None, answer["thresholds"]
    assert control["thresholds"]["max_class_methods"] is None, control["thresholds"]
    assert CLASS_METHODS_OFF_NOTE in control["skipped_checks"], control["skipped_checks"]
    assert CLASS_METHODS_OFF_NOTE in answer["skipped_checks"], answer["skipped_checks"]
    assert _source_of(answer["thresholds"], "max_class_methods") == "built-in defaults", answer["thresholds"]
    assert answer["go_ahead"] is False and [v["type"] for v in answer["violations"]].count("rules_file") == 1


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the class records come from the tree-sitter tree")
def test_a_rules_file_that_is_read_still_runs_the_check_at_its_limit(tmp_path):
    """The twin: the same limit in a file that is read is the limit in effect"""
    answer = _answer(tmp_path, "rules.yaml", "size:\n  max_class_methods: 5\n", "app.js", SIX_JS)
    assert [v["message"] for v in answer["violations"] if v["type"] == "size"] == [
        "class 'Six' exceeds 5 methods (6 methods)"], answer["violations"]
    assert answer["thresholds"]["max_class_methods"] == 5, answer["thresholds"]
    assert CLASS_METHODS_OFF_NOTE not in answer["skipped_checks"], answer["skipped_checks"]
