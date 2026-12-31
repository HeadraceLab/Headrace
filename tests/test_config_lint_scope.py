"""`!pattern` entries in `scope` at the entry points and in `headrace rules check` (design-rules-forms-20261128.md
section 3, tests 1, 5, 6 and 7).

A file an exclusion takes out is outside the scope at check, check <dir>, the scan and the MCP check tools (the note
"file outside scope"), while imports still reach it and its layer classifies them. rules check warns of a `!` entry
that takes no file out, with a hint when the scan or the .gitignore files leave its directory out already, names a
comma in a `!` list item as for any item, and keeps today's warning when the exclusions take every file out. A scope
without `!` gives the outputs it gave before.
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.cli_rules import lint_rules
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool

OUTSIDE = "file outside scope"
BAD = "class bad_name:\n    pass\n"
LAYERS = ("layers:\n  - name: views\n    pattern: 'src/views/**'\n    forbidden_dependencies: [services]\n"
          "  - name: services\n    pattern: 'src/services/**'\n")


def _project(root: Path, rules: str, files=("src/app/core.py", "src/gen/pb.py", "scripts/tool.py")) -> Path:
    (root / "pyproject.toml").parent.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for rel in files:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(BAD, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


def _warnings(root):
    return [f["message"] for f in lint_rules(root) if f["level"] == "warning"]


# ---------- test 1: an excluded file is outside the scope at every entry point ----------

EXCLUDING = 'scope: ["src/**", "!src/gen/**"]\n'


def test_the_scan_leaves_an_excluded_file_out(tmp_path):
    root = _project(tmp_path, EXCLUDING)
    assert sorted(entry["path"] for entry in Headrace(str(root)).scan_project()["files"]) == ["src/app/core.py"]


def test_check_of_an_excluded_file_passes_with_the_note(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, EXCLUDING)
    code, out = _cli(["check", "src/gen/pb.py", "--format", "json"], monkeypatch, capsys, root)
    data = json.loads(out.out)
    assert (code, data["violations"], data["skipped_checks"]) == (0, [], [OUTSIDE])


def test_check_of_a_directory_checks_only_the_files_left_in(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, EXCLUDING)
    _, out = _cli(["check", ".", "--format", "json"], monkeypatch, capsys, root)
    files = json.loads(out.out)["files"]  # the files the scope leaves out are listed as not checked (scope-empty)
    assert [f["file"] for f in files if f["risk_level"] != "not_checked"] == ["src/app/core.py"]
    assert sorted(f["file"] for f in files if f["skipped_checks"] == [OUTSIDE]) == ["scripts/tool.py", "src/gen/pb.py"]


def test_the_mcp_check_tools_answer_file_outside_scope(tmp_path):
    guard = Headrace(str(_project(tmp_path, EXCLUDING)))
    assert CheckFileTool().execute(guard, {"file_path": "src/gen/pb.py"})["skipped_checks"] == [OUTSIDE]
    new = CheckNewCodeTool().execute(guard, {"file_path": "src/gen/new.py", "code": BAD})
    assert new["skipped_checks"] == [OUTSIDE] and new["violations"] == []
    assert any(v["type"] == "naming" for v in CheckFileTool().execute(guard, {"file_path": "src/app/core.py"})
               ["violations"])


def test_exclusions_that_take_every_file_out_leave_nothing_checked(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, 'scope: ["!src/**", "!scripts/**"]\n')
    assert _warnings(root) == []  # an error now (scope-empty)
    assert [f["message"] for f in lint_rules(root) if f["level"] == "error"] == [
        "the '!' entries of scope '!src/**, !scripts/**' take out every source file the scan found (3 files), so no "
        "file is checked"]
    code, out = _cli(["check", "."], monkeypatch, capsys, root)
    assert "not checked: no file under . was checked" in out.out + out.err


# ---------- test 5: a `!` entry that takes no file out ----------

def test_an_exclusion_that_takes_no_file_out_is_a_warning(tmp_path):
    root = _project(tmp_path, 'scope: ["src/**", "!src/gen/**", "!scripts/**", "!lib/**"]\n')
    # scripts/** matches a file, but no file the positive globs keep: it takes nothing out either
    assert _warnings(root) == ["scope item '!scripts/**' takes no file out of the scope"]
    # lib/ is not there: an exclusion that names nothing excludes nothing, an info (the lead's ruling of 06:20)
    assert ("info", "scope '!lib/**' names nothing in the project: lib is not in the project") in [
        (f["level"], f["message"]) for f in lint_rules(root)]


def test_the_warning_names_the_directory_the_scan_skips_already(tmp_path):
    root = _project(tmp_path, 'scope: ["!vendor/**"]\n', files=("src/a.py", "vendor/lib/x.py"))
    assert _warnings(root) == ["scope item '!vendor/**' takes no file out of the scope "
                               "(the scan skips the directory vendor already)"]


def test_the_warning_says_the_gitignore_files_may_leave_the_files_out(tmp_path):
    root = _project(tmp_path, 'scope: ["!generated/**"]\n', files=("src/a.py", "generated/x.py"))
    (root / ".gitignore").write_text("generated/\n", encoding="utf-8")
    assert _warnings(root) == ["scope item '!generated/**' takes no file out of the scope "
                               "(the files may be ignored by .gitignore)"]


def test_an_exclusion_with_a_comma_is_one_glob_with_today_s_finding(tmp_path):
    root = _project(tmp_path, 'scope: ["src/**", "!src/gen/**,scripts/**"]\n')
    assert _warnings(root) == ["scope item '!src/gen/**,scripts/**': pattern contains a comma; list items are not split",
                               "scope item '!src/gen/**,scripts/**' takes no file out of the scope"]


def test_a_comma_in_an_exclusion_of_a_literal_sign_is_named(tmp_path):
    root = _project(tmp_path, 'scope: ["src/**", "!!src/a,b/**"]\n')
    assert "scope item '!!src/a,b/**': pattern contains a comma; list items are not split" in _warnings(root)


@pytest.mark.parametrize("item", ["!vendor", "!vendor/", "!vendor/**", "!/vendor/lib"])
def test_the_hint_names_the_skipped_directory_in_every_form_of_it(tmp_path, item):
    root = _project(tmp_path, f'scope: ["{item}"]\n', files=("src/a.py", "vendor/lib/x.py"))
    assert _warnings(root) == [f"scope item '{item}' takes no file out of the scope "
                               "(the scan skips the directory vendor already)"]


def test_a_workspace_package_in_an_excluded_directory_still_resolves(tmp_path):
    from _js_workspace_cases import LIST_FORM
    from _js_workspace_projects import write_project
    root = write_project(LIST_FORM, tmp_path / "ws")
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + 'scope: ["!packages/**"]\n', encoding="utf-8")
    guard = Headrace(str(root))
    scanned = [entry["path"] for entry in guard.scan_project()["files"]]
    assert "apps/web/src/main.ts" in scanned and not [path for path in scanned if path.startswith("packages/")]
    assert ("dependency from the 'apps' layer on the 'utils' layer is forbidden (shared-utils)"
            in [str(v.message) for v in guard.check_file("apps/web/src/main.ts").violations])
    assert guard.dep_checker.layer_of_import("apps/web/src/main.ts", "@acme/ui", guard.project_map) == "ui"


def test_an_exclusion_that_takes_files_out_gets_no_warning(tmp_path):
    assert _warnings(_project(tmp_path, EXCLUDING)) == []
    assert _warnings(_project(tmp_path / "b", 'scope: "!src/gen/**"\n')) == []


# ---------- test 6: an excluded layer still classifies the imports that reach it ----------

def test_a_layer_whose_files_are_all_excluded_still_classifies_an_import(tmp_path):
    root = _project(tmp_path, LAYERS + 'scope: ["src/**", "!src/services/**"]\n', files=())
    (root / "src" / "services").mkdir(parents=True)
    (root / "src" / "services" / "__init__.py").write_text("", encoding="utf-8")
    (root / "src" / "services" / "user.py").write_text("def load():\n    return 1\n", encoding="utf-8")
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "views" / "page.py").write_text("from services.user import load\n", encoding="utf-8")
    guard = Headrace(str(root))
    assert [v.type for v in guard.check_file("src/views/page.py").violations if v.type == "dependency"] == [
        "dependency"]
    assert guard.check_file("src/services/user.py").skipped_checks == [OUTSIDE]
    infos = [f["message"] for f in lint_rules(root) if f["level"] == "info"]
    assert ("layer 'services' lies outside scope; imports of its files still count for layer dependencies"
            in infos)


# ---------- test 7: a scope without `!` reads as before ----------

@pytest.mark.parametrize("scope, expected", [
    ('scope: ["src/**", "lib/**"]\n', ["scope 'lib/**' names nothing in the project: lib is not in the project"]),
    ('scope: "src/**, scripts/*.py"\n', []),
    ('scope: ["lib/**"]\n', ["scope 'lib/**' names nothing in the project: lib is not in the project"]),  # and an error
    ('scope: ["src/**", "lib/a,b/**"]\n', ["scope 'lib/a,b/**' names nothing in the project: lib is not in the project",
                                          "scope item 'lib/a,b/**': pattern contains a comma; list items are not "
                                          "split"]),
    ("", []),
], ids=["list", "string", "nothing", "comma", "none"])
def test_a_scope_without_a_sign_gives_today_s_warnings(tmp_path, scope, expected):
    assert _warnings(_project(tmp_path, scope)) == expected
