"""A finding no rule makes carries neither key and shows nothing (design-finding-source section 1, tests 7, 8 and 10 as
strong as their sentences; review of feat/rule-source, L3 and L4): a parse error at every entry point and in every
output for a person; a baseline file written by main's code knows the same findings on this branch, also after the
rule moves to a family file; pre-commit prints as many lines as main for the same project."""
import json
import re
import shutil
from pathlib import Path

import pytest

from conformance.result_calls import DIRECTORY, ONE_FILE, read_sarif
from conformance.entry_calls import cli
from headrace import Headrace

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "rule_source"
BROKEN = "def broken(:\n    return 1\n"
NO_RULE_RULES = "layers: []\ntest_presence:\n  enabled: false\n"  # the parse error is the file's one finding


def _project(tmp_path, rules, files):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _violations(answer):
    if isinstance(answer, str):
        return None
    return answer.get("violations") or (answer.get("check") or {}).get("violations") or []


_FILE_ENTRIES = sorted(name for name in ONE_FILE if name != "mcp.check_dependency")


@pytest.mark.parametrize("entry", _FILE_ENTRIES)
def test_a_parse_error_carries_neither_key_and_shows_no_rule_at_every_entry_point_of_a_file(tmp_path, entry):
    root = _project(tmp_path, NO_RULE_RULES, {"src/broken.py": BROKEN})
    output = ONE_FILE[entry](root, "src/broken.py", BROKEN)
    found = _violations(output)
    if found is not None:
        assert found and {v["type"] for v in found} == {"parse_error"}, entry
        assert all("rule_id" not in v and "rule_source" not in v for v in found), entry
    else:
        _shows_no_rule(output, entry)


@pytest.mark.parametrize("entry", sorted(DIRECTORY))
def test_a_parse_error_shows_no_rule_in_a_directorys_outputs(tmp_path, entry):
    root = _project(tmp_path, NO_RULE_RULES, {"src/broken.py": BROKEN})
    output = DIRECTORY[entry](root)
    found = _violations(output)
    if entry == "mcp.check_project.summary":  # it lists no finding (detail full does): no rule anywhere in it
        assert "rule_id" not in json.dumps(output) and output["files"], entry
    elif found is not None:
        assert found and all("rule_id" not in v and "rule_source" not in v for v in found), entry
    else:
        _shows_no_rule(output, entry)


def _shows_no_rule(text, entry):
    assert "cannot parse Python code" in text, entry
    assert "Rule: " not in text and "[rule: " not in text, entry
    for row in (line for line in text.splitlines() if "cannot parse Python code" in line and line.startswith("| ")):
        assert row.endswith("|  |"), (entry, row)  # check's Markdown: the Rule cell is empty
    for cell in re.findall(r"<td>[^<]*</td>\n        </tr>", text):
        assert cell.startswith("<td></td>"), (entry, cell)  # the HTML report: the Rule cell is empty


def test_sarif_gives_a_parse_error_no_rule_properties(tmp_path):
    root = _project(tmp_path, NO_RULE_RULES, {"src/broken.py": BROKEN})
    log = json.loads(cli(root, "check", "src/broken.py", "--format", "sarif")[1])
    results = log["runs"][0]["results"]
    assert results and all("rule_id" not in item.get("properties", {}) for item in results)
    assert read_sarif(json.dumps(log))["violations"][0]["type"] == "parse_error"


# ---------- 8. A baseline written by main's code ----------

# tests/fixtures/rule_source/baseline_written_by_main.json was written by the baseline command of main c8e60ec8's code
# (run from that checkout's src) in the project BASELINE_PROJECT below, under the name the project had then; its key
# and the directory in its paths were renamed with the project
BASELINE_PROJECT = {".headrace/rules.yaml": "layers: []\nnaming:\n  functions: camelCase\nsize:\n  max_function_lines: 3\n",
                    "src/a.py": "def do_thing():\n    x = 1\n    x = 2\n    x = 3\n    return x\n"}


def _marks(root):
    return sorted((v.type, v.__dict__.get("baseline"), v.__dict__.get("rule_source"))
                  for v in Headrace(str(root)).check_file("src/a.py").violations)


def test_a_baseline_written_by_main_knows_the_same_findings_and_after_the_rules_move(tmp_path):
    root = _project(tmp_path, BASELINE_PROJECT[".headrace/rules.yaml"], {"src/a.py": BASELINE_PROJECT["src/a.py"]})
    shutil.copyfile(FIXTURES / "baseline_written_by_main.json", root / ".headrace" / "baseline.json")
    assert _marks(root) == [("naming", "known", ".headrace/rules.yaml"), ("size", "known", ".headrace/rules.yaml"),
                            ("test_presence", "known", "built-in defaults")]
    (root / ".headrace" / "rules.yaml").write_text(
        "layers: []\nlanguage: python\noverrides:\n  - pattern: 'src/a.py'\n    max_function_lines: 3\n",
        encoding="utf-8")
    (root / ".headrace" / "rules.python.yaml").write_text("naming:\n  functions: camelCase\n", encoding="utf-8")
    assert _marks(root) == [("naming", "known", ".headrace/rules.python.yaml"),
                            ("size", "known", "overrides 'src/a.py'"), ("test_presence", "known", "built-in defaults")]


# ---------- 10. pre-commit prints as many lines as main ----------

# The line counts of main c8e60ec8 for the project of tests/test_rule_source_outputs.py (its RULES and CODE), taken
# by calling the same conformance entries with main's code on PYTHONPATH
MAIN_LINES = {"cli.pre-commit": 11, "cli.pre-commit.worktree": 11, "cli.check.text": 16, "cli.report.markdown": 33}
RULED = 3  # the findings of that project that a rule makes: two naming findings and the test-file finding


@pytest.mark.parametrize("entry", sorted(MAIN_LINES))
def test_an_output_prints_as_many_lines_as_main_but_check_texts_rule_lines(tmp_path, entry):
    from test_rule_source_outputs import CODE, _project as outputs_project
    root = outputs_project(tmp_path)
    lines = ONE_FILE[entry](root, "src/a.py", CODE).splitlines()
    assert len(lines) == MAIN_LINES[entry] + (RULED if entry == "cli.check.text" else 0), entry
