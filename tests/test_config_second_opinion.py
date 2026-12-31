"""The keys of the second opinion (design 1.2; the designer's reply 9, section 5 row 1.2): the section second_opinion
of the shared rules with command (an argument list), required (a blocking switch), name and files; what a wrong value
of each does; and where the section is not allowed (rules check's line: tests/test_config_lint_second_opinion.py)."""
import json

import pytest
import yaml

from headrace.config import ConfigManager
from headrace.config_keys import KINDS, RULES_FILE, SHARED, children, row
from headrace.config_lint import lint_rules

COMMAND = ["tools/second-opinion", "--strict"]


def _project(tmp_path, rules, extra=None):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for rel, text in (extra or {}).items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "a.py").write_text("def fine_value():\n    return 1\n", encoding="utf-8")
    return tmp_path


def _section(tmp_path, section):
    return ConfigManager(_project(tmp_path, {"second_opinion": section})).config.get("second_opinion")


def _lines(tmp_path, rules, level=None, extra=None):
    found = lint_rules(_project(tmp_path, rules, extra))
    return [item["message"] for item in found if level is None or item["level"] == level]


# ---------- the table ----------

def test_the_table_holds_the_section_and_its_five_keys():
    assert children("second_opinion") == ("command", "required", "name", "files", "protect")  # protect: answer Q5
    assert row("second_opinion").kind == "mapping"
    for path in ("second_opinion", "second_opinion.command", "second_opinion.required", "second_opinion.name",
                 "second_opinion.files", "second_opinion.protect"):
        assert row(path).scope == SHARED and row(path).files == (RULES_FILE,)


def test_command_is_a_new_kind_of_value_and_required_a_blocking_switch():
    assert "argument list" in KINDS
    assert row("second_opinion.command").kind == "argument list"
    assert row("second_opinion.required").kind == "bool" and row("second_opinion.required").default is False
    assert row("second_opinion.required").blocking_switch
    assert row("second_opinion.files").kind == "globs with exclusions"
    assert not row("second_opinion.command").blocking_switch


# ---------- the values as they are read ----------

def test_a_section_as_the_design_writes_it(tmp_path):
    section = _section(tmp_path, {"command": COMMAND, "required": True, "name": "reviewer",
                                  "files": ["src/**", "!src/generated/**"]})
    assert section == {"command": COMMAND, "required": True, "name": "reviewer",
                       "files": ["src/**", "!src/generated/**"]}


def test_without_the_section_the_rules_hold_none(tmp_path):
    assert "second_opinion" not in ConfigManager(_project(tmp_path, {"size": {"max_file_lines": 40}})).config


def test_the_defaults(tmp_path):
    """required false; the name the file name of the command's first element; every file"""
    assert _section(tmp_path, {"command": COMMAND}) == {"command": COMMAND, "required": False,
                                                        "name": "second-opinion"}


def test_an_item_with_shell_characters_is_one_argument_unchanged(tmp_path):
    command = ["tools/so", "a; rm -rf x", "$(id)", "two words", "it's \"quoted\"", "`x`", "a|b", "~", "*"]
    assert _section(tmp_path, {"command": command})["command"] == command


@pytest.mark.parametrize("wrong", ["tools/second-opinion --strict", [], ["tools/x", 3], ["tools/x", ""], [""],
                                   {"program": "x"}, 7, True, ["x"] * 33, [["x"]]])
def test_a_wrong_command_is_named_and_unusable(wrong, tmp_path):
    """An error that says to write a list; the opinion is named and unusable, so that required still blocks"""
    lines = _lines(tmp_path, {"second_opinion": {"command": wrong, "required": True}}, "error")
    assert [line for line in lines if "second_opinion.command should be a list of 1 to 32 non-empty strings" in line
            and "write it as a list" in line], lines
    section = ConfigManager(tmp_path).config["second_opinion"]
    assert section["command"] is None and section["unusable"] is True and section["required"] is True


def test_thirty_two_arguments_are_a_command(tmp_path):
    assert _section(tmp_path, {"command": ["x"] * 32})["command"] == ["x"] * 32


@pytest.mark.parametrize("wrong", ["yes", 1, 0, "false", [], {"a": 1}])
def test_a_wrong_required_is_read_as_true_and_reported(wrong, tmp_path):
    """A blocking switch: a mistake in a gate setting never loosens the gate"""
    lines = _lines(tmp_path, {"second_opinion": {"command": COMMAND, "required": wrong}}, "error")
    assert [line for line in lines if "second_opinion.required should be true or false, treated as true" in line], lines
    assert ConfigManager(tmp_path).config["second_opinion"]["required"] is True


def test_required_without_a_command_is_a_named_unusable_opinion(tmp_path):
    section = _section(tmp_path, {"required": True})
    assert section["command"] is None and section["required"] is True and section["name"] == "second_opinion"


def test_a_section_without_command_and_required_is_no_opinion(tmp_path):
    for section in ({"name": "reviewer"}, {"files": ["src/**"]}, {"required": False}, {}):
        assert "second_opinion" not in ConfigManager(_project(tmp_path, {"second_opinion": section})).config


@pytest.mark.parametrize("wrong", ["", "a" * 41, "has blank", "headrace", "Headrace", "né", 5, ["x"], "a/b", "x:y"])
def test_a_wrong_name_is_reported_and_the_default_used(wrong, tmp_path):
    lines = _lines(tmp_path, {"second_opinion": {"command": COMMAND, "name": wrong}}, "error")
    assert [line for line in lines if "second_opinion.name should be 1 to 40 letters, digits, '.', '_' or '-'" in line
            and "using 'second-opinion'" in line], lines
    assert ConfigManager(tmp_path).config["second_opinion"]["name"] == "second-opinion"


@pytest.mark.parametrize("name", ["reviewer", "a", "A.b_c-9", "x" * 40])
def test_a_name_of_the_allowed_characters(name, tmp_path):
    assert _section(tmp_path, {"command": COMMAND, "name": name})["name"] == name


def test_the_default_name_of_a_script_run_by_an_interpreter_is_the_interpreter_s(tmp_path):
    """R3: which is why the key name exists"""
    assert _section(tmp_path, {"command": ["/usr/bin/python3", "tools/review.py"]})["name"] == "python3"


def test_a_first_element_whose_file_name_is_no_name_gives_the_fallback(tmp_path):
    assert _section(tmp_path, {"command": ["tools/my reviewer!"]})["name"] == "second_opinion"


def test_a_wrong_item_of_files_that_leaves_files_out_refuses_the_rules_file(tmp_path):
    """The designer's letter 7 (a) of 2026-12-22: the item 5, dropped beside src/**, would leave the files it was to
    name out of the files the opinion is asked of: the rules file cannot be loaded, the item's place named"""
    lines = _lines(tmp_path, {"second_opinion": {"command": COMMAND, "files": ["src/**", 5, " ", "!gen/**"]}}, "error")
    assert [line for line in lines if "rules file cannot be loaded: " in line
            and "(second_opinion.files[2] at line " in line], lines
    assert "second_opinion" not in ConfigManager(tmp_path).config


def test_an_item_of_files_that_names_no_file_refuses_the_rules_file_as_in_scope(tmp_path):
    lines = _lines(tmp_path, {"second_opinion": {"command": COMMAND, "files": ["src/**", " ", "!gen/**"]}}, "error")
    assert [line for line in lines if "rules file cannot be loaded: " in line
            and "(second_opinion.files[2] at line " in line], lines


@pytest.mark.parametrize("wrong", [5, {}, [], True, [{"!gen/**": "made"}]])
def test_files_without_a_glob_is_dropped_and_every_file_is_asked_about(wrong, tmp_path):
    lines = _lines(tmp_path, {"second_opinion": {"command": COMMAND, "files": wrong}}, "error")
    assert [line for line in lines if "second_opinion.files should be a non-empty list of glob patterns, ignored"
            in line], lines
    assert "files" not in ConfigManager(tmp_path).config["second_opinion"]


def test_a_section_that_is_no_mapping_is_reported_and_is_no_opinion(tmp_path):
    lines = _lines(tmp_path, {"second_opinion": COMMAND}, "error")
    # it holds a blocking switch: a refusal (design K1, line A1)
    assert [line for line in lines if "(second_opinion at line 1 is " in line], lines
    assert "second_opinion" not in ConfigManager(tmp_path).config


def test_a_null_section_counts_as_not_written(tmp_path):
    assert _lines(tmp_path, {"second_opinion": None}, "error") == []
    assert "second_opinion" not in ConfigManager(tmp_path).config


# ---------- where the section is not allowed ----------

def test_in_a_family_s_rules_the_section_is_a_refusal(tmp_path):
    lines = _lines(tmp_path, {"languages": {"python": {"second_opinion": {"command": COMMAND, "required": True}}}},
                   "error")
    assert [line for line in lines if "(languages.python.second_opinion at line " in line], lines  # a refusal (A1)
    assert "second_opinion" not in ConfigManager(tmp_path).config


def test_in_a_family_file_the_section_is_a_refusal(tmp_path):
    family = yaml.safe_dump({"second_opinion": {"command": COMMAND}})
    lines = _lines(tmp_path, {"size": {"max_file_lines": 40}}, "error", {".headrace/rules.python.yaml": family})
    assert [line for line in lines if ".headrace/rules.python.yaml (second_opinion at line 1 is " in line], lines  # (A1)
    assert "second_opinion" not in ConfigManager(tmp_path).config


def test_in_the_enforcement_file_the_section_is_an_unknown_key(tmp_path):
    enforcement = json.dumps({"second_opinion": {"command": COMMAND, "required": True}})
    lines = _lines(tmp_path, {"size": {"max_file_lines": 40}}, "error", {".headrace/enforcement.json": enforcement})
    assert [line for line in lines if "second_opinion" in line and ".headrace/enforcement.json" in line
            and "has no effect" in line], lines
    assert "second_opinion" not in ConfigManager(tmp_path).config


def test_an_unknown_key_of_the_section_is_named(tmp_path):
    lines = _lines(tmp_path, {"second_opinion": {"command": COMMAND, "blocking": True}}, "warning")
    assert "unknown key 'blocking' in the second_opinion section of .headrace/rules.yaml has no effect" in lines


def test_a_known_section_is_no_unknown_top_level_key(tmp_path):
    lines = _lines(tmp_path, {"second_opinion": {"command": COMMAND}})
    assert not [line for line in lines if "unknown top-level key" in line], lines
