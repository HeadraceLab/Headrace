"""One wrong item of `scope`, `second_opinion.files` or `second_opinion.protect` refuses the rules file (the designer's
letter 7 (a) of 2026-12-22, "one wrong item refuses the rules file"), and the refusal says that rule and claims no effect of
the item (k1a3k-2). A mistake of the value as a whole, which widens what is covered, is an error with the file in force.
With his letter 11 (b), a file refused so lends no threshold either. The question's example, word for word
where the outputs are his to read."""
import json

from conformance.entry_calls import cli

# The question's example: a note after a colon makes the second item a mapping
RULES = "scope:\n  - src/**\n  - lib/**: the library\nsize:\n  max_function_lines: 10\n"
BIG = "def big():\n" + "".join(f"    x{i} = {i}\n" for i in range(199)) + "    return 0\n"
ANY_REFUSAL = "error: rules file cannot be loaded"
REFUSAL = ANY_REFUSAL + ": .headrace/rules.yaml ("  # by the rule: no claim of effect (k1a3k-2)


def _project(root, rules):
    for name, text in {".git/HEAD": "", "lib/x.py": BIG, "src/__init__.py": "", ".headrace/rules.yaml": rules}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def test_rules_check_names_the_item_its_place_and_a_right_value(tmp_path):
    code, out = cli(_project(tmp_path, RULES), "rules", "check")
    [line] = [line for line in out.splitlines() if line.startswith(REFUSAL)]
    assert code == 1, out
    assert line.startswith(REFUSAL + "scope[2] at line 3 is {lib/**: the library}, "), line
    assert line.endswith("; a right value is a glob, such as src/**)"), line
    assert "an item that is no glob, so the files it was to name cannot be known, and one wrong item refuses the rules file" in line, line


def test_check_fails_the_file_the_item_left_out_and_lends_no_threshold(tmp_path):
    """The file is checked (not "outside the scope"), fails with the rules_file error, and the limit of 10 of the
    refused file is not in effect: the thresholds are the built-in defaults', and say so"""
    code, out = cli(_project(tmp_path, RULES), "check", "lib/x.py", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100), answer
    assert [v["type"] for v in answer["violations"]].count("rules_file") == 1, answer["violations"]
    assert answer["risk_level"] != "not_checked" and "file outside scope" not in answer["skipped_checks"], answer
    thresholds = answer["thresholds"]
    assert thresholds["max_function_lines"] == 70, thresholds
    assert (thresholds.get("sources") or {}).get("max_function_lines", thresholds.get("source")) == \
        "built-in defaults", thresholds
    assert not [v for v in answer["violations"] if v["type"] == "size" and "exceeds 10 lines" in v["message"]]


def test_the_twin_a_right_item_takes_the_file_in_and_its_limit_runs(tmp_path):
    root = _project(tmp_path, RULES.replace("lib/**: the library", "lib/**"))
    code, out = cli(root, "rules", "check")
    assert not [line for line in out.splitlines() if line.startswith(ANY_REFUSAL)], out
    code, out = cli(root, "check", "lib/x.py", "--format", "json")
    answer = json.loads(out)
    assert "rules_file" not in [v["type"] for v in answer["violations"]], answer["violations"]
    assert [v for v in answer["violations"] if v["type"] == "size" and "exceeds 10 lines" in v["message"]], answer
    assert answer["thresholds"]["max_function_lines"] == 10, answer["thresholds"]


def test_a_whole_value_mistake_widens_and_warns(tmp_path):
    """The other side of the asymmetry: scope as a whole wrong is dropped and every file is checked, with a warning"""
    root = _project(tmp_path, "scope: 5\nsize:\n  max_function_lines: 10\n")
    code, out = cli(root, "rules", "check")
    assert not [line for line in out.splitlines() if line.startswith(ANY_REFUSAL)], out
    assert "scope should be a non-empty list of glob patterns, ignored" in out, out
    code, out = cli(root, "check", "lib/x.py", "--format", "json")
    answer = json.loads(out)
    assert "rules_file" not in [v["type"] for v in answer["violations"]], answer["violations"]
    assert [v for v in answer["violations"] if v["type"] == "size" and "exceeds 10 lines" in v["message"]], answer
