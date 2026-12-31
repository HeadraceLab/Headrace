"""headrace rules check on a scope that keeps no source file (the designer's answer 1.1 B of 2026-11-29, the lead's
rulings on milestone 0 of stream scope-empty): an error (exit 1) when the project has at least one source file and the
scope keeps none, worded by state, in this order: the `!` entries take out every file the other entries match; an
entry names a place that does not exist (with "did you mean" only when exactly one existing, non-hidden directory of
the project is that close); the entries match no source file. A project without source files keeps the warning.
check and pre-commit keep exit 0."""
import json
import os
import sys

import pytest

from test_scope_empty import project, run

RULES = ".headrace/rules.yaml"


def _problems(root):
    code, out, _ = run(root, "rules", "check", "--format", "json")
    return code, [item for item in json.loads(out) if item["file"] == RULES and "scope" in item["message"]]


@pytest.mark.parametrize("scope, message", [
    ('["!src/**"]', "the '!' entries of scope '!src/**' take out every source file the scan found (2 files), so no "
                    "file is checked"),
    ('["src/**", "!src/**"]', "the '!' entries of scope 'src/**, !src/**' take out every source file the other "
                              "entries match (2 files), so no file is checked"),
    ('["scr/**"]', "scope 'scr/**' matches no source file of the project (it has 2), so no file is checked"),
    ('["lib/**"]', "scope 'lib/**' matches no source file of the project (it has 2), so no file is checked"),
    ('["docs/**"]', "scope 'docs/**' matches no source file of the project (it has 2), so no file is checked"),
], ids=["only-exclusions", "exclusions-take-all", "misspelt", "missing", "no-source-there"])
def test_a_scope_that_keeps_no_source_file_is_an_error(tmp_path, scope, message):
    root = project(tmp_path / "p", f"scope: {scope}\n")
    (root / "docs").mkdir()
    (root / "docs" / "guide.md").write_text("g\n", encoding="utf-8")
    code, found = _problems(root)
    assert code == 1, found
    assert {"level": "error", "message": message, "file": RULES} in found, found
    text = run(root, "rules", "check")[1]
    assert f"error: {message}" in text, text


def test_the_takes_nothing_out_warning_stays_beside_it(tmp_path):
    code, found = _problems(project(tmp_path / "p", 'scope: ["!src/app/*.py", "!README.md"]\n'))
    assert code == 1 and [item["level"] for item in found] == ["error", "warning"], found
    assert found[1]["message"] == "scope item '!README.md' takes no file out of the scope", found


@pytest.mark.parametrize("names", [("srx", "sry"), (".srd",), ("source",)], ids=["two-close", "hidden", "far"])
def test_no_hint_without_exactly_one_close_visible_directory(tmp_path, names):
    root = tmp_path / "p"
    for name in names:
        (root / name).mkdir(parents=True)
        (root / name / "x.md").write_text("x\n", encoding="utf-8")
    (root / "app").mkdir()
    (root / "app" / "a.py").write_text("A = 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text('scope: ["srd/**"]\n', encoding="utf-8")
    code, found = _problems(root)
    assert code == 1 and found[0]["message"] == ("scope 'srd/**' names nothing in the project: srd is not in the "
                                                 "project"), found


def test_the_hint_names_the_nested_directory_relative_to_the_project(tmp_path):
    root = project(tmp_path / "p", 'scope: ["src/apq/**"]\n')
    code, found = _problems(root)
    assert found[0]["message"].endswith("src/apq is not in the project (did you mean 'src/app/**'?)"), found


def test_a_project_without_source_files_keeps_the_warning(tmp_path):
    root = tmp_path / "qnew"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text('scope: ["src/**"]\n', encoding="utf-8")
    (root / "README.md").write_text("r\n", encoding="utf-8")
    code, found = _problems(root)
    warning = "scope 'src/**' names nothing in the project: src is not in the project"
    assert code == 0 and found == [{"level": "warning", "message": warning, "file": RULES}], found  # one warning


def test_check_keeps_exit_0_and_go_ahead(tmp_path):
    root = project(tmp_path / "p", 'scope: ["lib/**"]\n')
    code, out, _ = run(root, "check", ".", "--format", "json")
    assert code == 0 and json.loads(out)["go_ahead"] is True


def test_enforcement_status_carries_the_error(tmp_path):
    from conformance.entry_calls import tool
    answer = tool(project(tmp_path / "p", 'scope: ["lib/**"]\n'), "enforcement_status", {})
    assert any(item.get("level") == "error" and "matches no source file of the project" in item.get("message", "")
               for item in answer["rules_problems"]), answer["rules_problems"]


# ---------- the hint's rules (the review's L3) ----------

def _hinted(tmp_path, entry, make):
    root = tmp_path / "p"
    (root / "app").mkdir(parents=True)
    (root / "app" / "a.py").write_text("A = 1\n", encoding="utf-8")
    make(root)
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(f'scope: ["{entry}/**"]\n', encoding="utf-8")
    return _problems(root)[1][0]["message"]


def _directory(name):
    def make(root):
        (root / name).mkdir()
        (root / name / "x.md").write_text("x\n", encoding="utf-8")
    return make


def test_a_short_name_takes_one_edit_only(tmp_path):
    assert _hinted(tmp_path, "srd", _directory("sxyd")).endswith("srd is not in the project")


def test_a_name_of_six_characters_or_more_takes_two_edits(tmp_path):
    assert _hinted(tmp_path, "libxaxy", _directory("library")).endswith(
        "libxaxy is not in the project (did you mean 'library/**'?)")


def test_a_file_is_not_suggested(tmp_path):
    assert _hinted(tmp_path, "srx", lambda root: (root / "srv").write_text("x\n", encoding="utf-8")).endswith(
        "srx is not in the project")


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_a_link_is_not_suggested(tmp_path):
    def make(root):
        if sys.platform == "win32":
            pytest.skip("symbolic links")
        _directory("real")(root)
        os.symlink("real", root / "srv")
    assert _hinted(tmp_path, "srx", make).endswith("srx is not in the project")


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_a_link_that_leads_nowhere_is_something_named(tmp_path):
    message = _hinted(tmp_path, "dang", lambda root: os.symlink("nothere", root / "dang"))
    assert message == "scope 'dang/**' matches no source file of the project (it has 1), so no file is checked", message


@pytest.mark.parametrize("entry, reason", [("scr/**", "scr is not in the project (did you mean 'src/**'?)"),
                                           ("lib/**", "lib is not in the project")])
def test_the_entry_that_names_nothing_is_said_by_the_one_warning_with_its_hint(tmp_path, entry, reason):
    """the lead's ruling of 2026-12-01 18:35: the error keeps its consequence, the glob layer says what names nothing"""
    code, found = _problems(project(tmp_path / "p", f'scope: ["{entry}"]\n'))
    assert {"level": "warning", "message": f"scope '{entry}' names nothing in the project: {reason}",
            "file": RULES} in found, found
