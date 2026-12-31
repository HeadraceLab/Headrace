"""The key second_opinion.protect (the designer's answer Q5 of 2026-11-30, B): a list of globs the project names;
safe_write refuses what they match, whether or not external commands are enabled, the API's forced write too, and
enforcement_status's second_opinion.protected is the union of the floor and protect. The rows of the third look's
table T1 that are open under the floor (test_second_opinion_floor.py), each with the protect that closes it.

No provider runs here: safe_write judges the location before any check."""
import os
import sys

import pytest
import yaml

from _second_opinion_provider import consent
from conformance.entry_calls import cli, tool
from headrace import EnforcementLayer, safe_write_file
from headrace.config import ConfigManager
from headrace.config_keys import RULES_FILE, SHARED, children, row
from headrace.config_lint import lint_rules

PY = sys.executable
GOOD = "def good_value():\n    return 2\n"
SCRIPT = "VALUE = 1\n"
HELD, OPEN = "rejected", "written"


def _link(link, target):
    """A symbolic link of a project, its directories made (WM-3: the guard stands before the link, true on Windows
    alone; the suite has not yet been run on Windows, docs/TESTING.md)"""
    if sys.platform == "win32":
        pytest.skip("symbolic links: the suite has not yet been run on Windows (docs/TESTING.md)")
    link.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, link)


def _project(tmp_path, section, files=(), links=(), extra=None):
    root = tmp_path / "p"
    for rel in files:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(SCRIPT, encoding="utf-8")
    for rel, target in links:
        _link(root / rel, target)
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"name": "reviewer", **section}} if section is not None else {}
    rules.update(extra or {})
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    return root


def _action(root, rel):
    return safe_write_file(rel, GOOD, str(root))["action"]


# ---------- T1: each row open under the floor, closed by protect ----------

@pytest.mark.parametrize("command, files, links, write, protect", [
    ([PY, "tools/review.py"], ["tools/review.py"], [], "tools/json.py", ["tools/**"]),
    ([PY, "tools/review.py"], ["tools/review.py"], [], "tools/json.py", ["tools"]),
    ([PY, "src/../tools/review.py"], ["tools/review.py"], [], "tools/json.py", ["tools/**"]),
    ([PY, "tools/review.v2.py"], ["tools/review.v2.py"], [], "TOOLS/json.py", ["tools/**"]),
    ([PY, "bin/review.py"], ["impl/review.py"], [("bin/review.py", "../impl/review.py")], "impl/json.py", ["impl/**"]),
    ([PY, "t2/review.py"], ["tools/review.py"], [("t2", "tools")], "t2/json.py", ["tools/**"]),
    ([PY, "t2/review.py"], ["tools/review.py"], [("t2", "tools")], "tools/json.py", ["tools/**"]),
    ([PY, "-m", "tools.review"], ["tools/review.py"], [], "tools/review.py", ["tools/**"]),
    ([PY, "-mtools.review"], ["tools/review.py"], [], "tools/review.py", ["tools/**"]),
    ([PY, "-m", "pkg.sub.review"], ["pkg/__init__.py", "pkg/sub/__init__.py", "pkg/sub/review.py"], [],
     "pkg/__init__.py", ["pkg/**"]),
    ([PY, "-m", "review"], ["review.py"], [], "review.py", ["review.py"]),
    ([PY, "x.y.z"], [], [], "x/new.py", ["x/**"]),
    ([PY, "review.py"], ["review.py"], [], "json.py", ["*.py"]),
    (["env", "PYTHONPATH=lib", PY, "tools/review.py"], ["tools/review.py"], [], "lib/json.py", ["lib/**"]),
    ([PY, "-I", "-c", "exec(open('tools/review.py').read())"], ["tools/review.py"], [], "tools/review.py",
     ["tools/**"]),
    (["venv/bin/python", "-I", "tools/review.py"], ["venv/bin/python", "tools/review.py"], [], "venv/bin/json.py",
     ["venv/**"]),
])
def test_t1_protect_closes_what_the_floor_leaves_open(tmp_path, command, files, links, write, protect):
    root = _project(tmp_path, {"command": command, "protect": protect}, files, links)
    answer = safe_write_file(write, GOOD, str(root))
    assert answer["action"] == HELD, answer
    assert "second_opinion.protect" in answer["message"] and "a person changes it" in answer["message"], answer
    assert _action(_project(tmp_path / "without", {"command": command}, files, links), write) == OPEN


# ---------- how protect refuses ----------

@pytest.mark.parametrize("enabled", [False, True], ids=["not enabled", "enabled"])
def test_protect_holds_whether_or_not_the_host_enabled_external_commands(tmp_path, monkeypatch, enabled):
    root = _project(tmp_path, {"command": [PY, "-m", "tools.review"], "protect": ["tools/**"]}, ["tools/review.py"])
    if enabled:
        monkeypatch.setenv("HEADRACE_EXTERNAL_COMMANDS", consent(root))
    for answer in (safe_write_file("tools/review.py", GOOD, str(root)),
                   tool(root, "safe_write", {"file_path": "tools/helper.py", "content": GOOD}),
                   EnforcementLayer(str(root)).safe_write("tools/deep/x.py", GOOD, force=True)):
        assert answer["action"] == HELD and answer["success"] is False, answer
    assert (root / "tools" / "review.py").read_text(encoding="utf-8") == SCRIPT
    assert not (root / "tools" / "helper.py").exists() and not (root / "tools" / "deep").exists()


def test_protect_is_compared_in_every_case_and_unicode_form(tmp_path):
    root = _project(tmp_path, {"command": [PY, "-m", "café.review"], "protect": ["café/**"]}, ["café/review.py"])
    for rel in ("CAFÉ/x.py", "café/x.py", "Café/review.py"):
        assert _action(root, rel) == HELD, rel
    root = _project(tmp_path / "q", {"command": [PY, "-m", "later.review"], "protect": ["Later/**"]})
    for rel in ("LATER/x.py", "later/x.py"):  # a directory not there yet keeps the case it is written in
        assert _action(root, rel) == HELD, rel


def test_what_protect_does_not_match_is_written(tmp_path):
    root = _project(tmp_path, {"command": [PY, "-m", "tools.review"], "protect": ["tools/*.py"]}, ["tools/review.py"])
    assert _action(root, "tools/review.py") == HELD
    assert _action(root, "tools/deep/x.py") == OPEN and _action(root, "src/new.py") == OPEN


def test_an_exclusion_of_protect_leaves_its_paths_open_as_in_files(tmp_path):
    root = _project(tmp_path, {"command": [PY, "-m", "tools.review"], "protect": ["tools/**", "!tools/docs/**"]},
                    ["tools/review.py"])
    assert _action(root, "tools/review.py") == HELD and _action(root, "tools/docs/x.py") == OPEN


def test_an_exclusion_of_protect_never_reopens_what_the_argument_list_names(tmp_path):
    root = _project(tmp_path, {"command": [PY, "tools/review.py"], "protect": ["!tools/**"]}, ["tools/review.py"])
    assert _action(root, "tools/review.py") == HELD


def test_enforcement_status_lists_protect_of_an_opinion_whose_command_is_unusable(tmp_path):
    root = _project(tmp_path, {"command": "tools/review.py", "required": True, "protect": ["tools/**"]})
    assert tool(root, "enforcement_status", {})["second_opinion"]["protected"] == ["tools/**"]


def test_an_unusable_command_with_required_keeps_protect(tmp_path):
    root = _project(tmp_path, {"command": "tools/review.py", "required": True, "protect": ["tools/**"]},
                    ["tools/review.py"])
    assert _action(root, "tools/json.py") == HELD


def test_enforcement_status_lists_the_union_of_the_floor_and_protect(tmp_path):
    root = _project(tmp_path, {"command": [PY, "tools/review.py", "-m", "pkg.run"],
                               "protect": ["tools/**", "tools/review.py", "pkg"]}, ["tools/review.py"])
    status = tool(root, "enforcement_status", {})["second_opinion"]
    assert status["protected"] == ["pkg", "tools/**", "tools/review.py"], status  # pkg.run is no path (L4)
    assert "protect" not in status  # the union is the one list


# ---------- the key ----------

def test_the_table_holds_protect_as_globs_of_the_shared_rules():
    assert children("second_opinion") == ("command", "required", "name", "files", "protect")
    assert row("second_opinion.protect").kind == "globs with exclusions"  # as files: the loader is scope's
    assert row("second_opinion.protect").scope == SHARED and row("second_opinion.protect").files == (RULES_FILE,)


def test_the_rules_schema_holds_protect(tmp_path):
    import json
    schema = json.loads(cli(_project(tmp_path, None), "rules", "schema")[1])
    section = schema["properties"]["second_opinion"]["properties"]
    assert "protect" in section and section["protect"]["anyOf"] == section["files"]["anyOf"], section.get("protect")


def test_protect_as_it_is_read(tmp_path):
    root = _project(tmp_path, {"command": [PY, "tools/review.py"], "protect": "tools/**, lib"})
    assert ConfigManager(root).config["second_opinion"]["protect"] == ["tools/**", "lib"]
    root = _project(tmp_path / "q", {"command": [PY, "tools/review.py"]})
    assert "protect" not in ConfigManager(root).config["second_opinion"]


def _lines(root, level=None):
    return [item["message"] for item in lint_rules(root) if level is None or item["level"] == level]


# protect wrong as a whole: no list and no text, or a list of which no item is left once an exclusion with a note is dropped
WRONG = [5, {}, True, {"tools/**": True}, [{"!docs/**": "notes"}]]
# a list with a wrong item that is no such exclusion: it refuses the rules file, whatever stands beside it ("one
# wrong item refuses the rules file"; the lead's ruling of 2026-12-24, 07:50)
REFUSED_ITEMS = [[3], [["tools/**"]], [5, None], [None], [" "], ["!gen/**", 5], ["!../shared/**", ["tools/**"]],
                 ["tools/**", 5, None], ["tools/**", " "]]


@pytest.mark.parametrize("wrong", WRONG)
def test_a_wrong_protect_is_reported_by_rules_check(tmp_path, wrong):
    root = _project(tmp_path, {"command": [PY, "tools/review.py"], "protect": wrong})
    assert [line for line in _lines(root) if "second_opinion.protect should be a non-empty list of glob patterns"
            in line], _lines(root)
    assert cli(root, "rules", "check")[0] == 1


@pytest.mark.parametrize("wrong", WRONG)
def test_a_wrong_protect_refuses_every_write_and_leaves_the_checks_alone(tmp_path, wrong):
    """Invariant 2 (the lead's ruling on the review's M2): a protect that is there and wrong never closes less than a
    right one could; what was to be closed cannot be known, so every write in the project is refused"""
    root = _project(tmp_path, {"command": [PY, "/opt/elsewhere/review.py"], "protect": wrong}, ["src/fine.py"])
    for answer in (safe_write_file("src/a.py", GOOD, str(root)),
                   tool(root, "safe_write", {"file_path": "docs/b.py", "content": GOOD}),
                   EnforcementLayer(str(root)).safe_write("c.py", GOOD, force=True),
                   tool(root, "sync_export", {"output_path": ".headrace/export.json"})):
        assert answer["success"] is False, answer
        assert "second_opinion.protect" in answer["message"] and "a person repairs the rules file" in answer["message"]
    assert not (root / "src" / "a.py").exists() and not (root / ".headrace" / "export.json").exists()
    assert tool(root, "enforcement_status", {})["second_opinion"]["protected"] == ["**"]
    assert tool(root, "check_file", {"file_path": "src/fine.py"})["risk_score"] < 100  # the checks are not affected


@pytest.mark.parametrize("items", REFUSED_ITEMS)
def test_a_wrong_item_of_protect_refuses_the_rules_file_and_every_write(tmp_path, items):
    root = _project(tmp_path, {"command": [PY, "/opt/elsewhere/review.py"], "protect": items}, ["src/fine.py"])
    assert [line for line in _lines(root, "error") if "rules file cannot be loaded: " in line
            and "(second_opinion.protect[" in line], _lines(root)
    assert cli(root, "rules", "check")[0] == 1
    assert _action(root, "src/a.py") == HELD
    assert "rules_file" in [v["type"] for v in tool(root, "check_file", {"file_path": "src/fine.py"})["violations"]]


def test_a_protect_of_exclusions_only_closes_every_file_but_those_and_says_so_truly(tmp_path):
    root = _project(tmp_path, {"command": [PY, "/opt/elsewhere/review.py"], "protect": ["!docs/**"]})
    answer = safe_write_file("src/a.py", GOOD, str(root))
    assert answer["action"] == HELD and "every file of the project but those" in answer["message"], answer
    assert "closes it ('!docs/**')" not in answer["message"]
    assert _action(root, "docs/a.py") == OPEN
    assert [line for line in _lines(root) if "second_opinion.protect holds exclusions only" in line], _lines(root)


def test_an_item_of_protect_that_is_no_glob_refuses_the_rules_file(tmp_path):
    """The designer's letter 7 (a) of 2026-12-22: the item 5 may have named files that would be left open to
    safe_write; the rules file cannot be loaded, and its error names the item's place"""
    root = _project(tmp_path, {"command": [PY, "tools/review.py"], "protect": ["tools/**", 5, " "]})
    assert [line for line in _lines(root, "error") if "rules file cannot be loaded: " in line
            and "(second_opinion.protect[2] at line " in line], _lines(root)
    assert "second_opinion" not in ConfigManager(root).config


def test_protect_without_an_opinion_has_no_effect_and_rules_check_says_so(tmp_path):
    root = _project(tmp_path, {"protect": ["tools/**"]}, ["tools/review.py"])
    assert "second_opinion" not in ConfigManager(root).config
    assert [line for line in _lines(root) if "second_opinion.protect is set and no command" in line], _lines(root)
    assert _action(root, "tools/review.py") == OPEN


def test_in_a_family_s_rules_protect_is_a_refusal(tmp_path):
    """second_opinion is read in the shared rules only: in family rules it is a refusal of the file that holds it,
    whatever it holds, a section that names neither a command nor the blocking switch included (the designer's letter
    3 (b) of 2026-12-23): a Python file is no longer written"""
    refused = "rules file cannot be loaded: "  # a structural refusal claims no effect (k1a3d-1)
    root = _project(tmp_path, None, extra={"languages": {"python": {"second_opinion": {"protect": ["tools/**"]}}}})
    assert [line for line in _lines(root, "error") if line.startswith(
        refused + ".headrace/rules.yaml (languages.python.second_opinion at line ")], _lines(root)
    family = tmp_path / "q"
    root = _project(family, None)
    (root / ".headrace" / "rules.python.yaml").write_text(yaml.safe_dump({"second_opinion": {
        "command": [PY, "tools/review.py"], "protect": ["tools/**"]}}), encoding="utf-8")
    assert [line for line in _lines(root, "error") if line.startswith(
        refused + ".headrace/rules.python.yaml (second_opinion at line ")], _lines(root)
    assert _action(root, "tools/json.py") == "blocked"  # the family file that cannot be loaded fails the write


# ---------- the second look's L2: a protect glob is anchored at the project root as files and scope are ----------

@pytest.mark.parametrize("glob", ["/bin/**", "/lib/**", "/usr/**", "/tools/*.py", "/src"])
def test_a_leading_slash_is_the_project_root_never_the_machine_s(tmp_path, glob):
    from headrace.checkers.path_globs import path_in_scope
    root = _project(tmp_path, {"command": [PY, "/opt/elsewhere/review.py"], "protect": [glob]})
    assert not [line for line in _lines(root) if "leads out of the project" in line], _lines(root)
    for rel in ("bin/x.py", "lib/x.py", "usr/x.py", "tools/x.py", "src/x.py", "other/x.py"):
        expected = HELD if path_in_scope([glob], rel) else OPEN
        assert _action(root, rel) == expected, (glob, rel)


def test_config_md_says_a_leading_slash_of_protect_is_the_project_root():
    from pathlib import Path
    text = " ".join((Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8").split())
    assert ("A glob of `protect` is anchored at the project root as those of `files` and `scope` are: a leading `/` is "
            "the project root, never this machine's.") in text


# ---------- protect: [] is valid and means an absent protect (the designer's reply 12) ----------

def test_an_empty_protect_is_valid_and_closes_nothing_beyond_the_floor(tmp_path):
    root = _project(tmp_path, {"command": [PY, "tools/review.py"], "protect": []}, ["tools/review.py"])
    assert not [line for line in _lines(root) if "second_opinion.protect should be" in line], _lines(root)
    assert _action(root, "tools/json.py") == OPEN and _action(root, "tools/review.py") == HELD
    status = tool(root, "enforcement_status", {})["second_opinion"]
    assert status["protected"] == ["tools/review.py"], status


def test_an_empty_protect_without_a_command_gets_the_line_of_answer_b(tmp_path):
    root = _project(tmp_path, {"protect": []}, ["tools/review.py"])
    assert [line for line in _lines(root) if "second_opinion.protect" in line] == [
        line for line in _lines(root) if "second_opinion.protect is set and no command" in line], _lines(root)
    assert [line for line in _lines(root) if "second_opinion.protect is set and no command" in line]
