"""forbidden_packages: entries that are not package names are dropped with a warning; without the project's files
(no project_map) every import outside the project counts as external, so the pre-write check still reports
forbidden packages; in a src layout a local package that shares an entry's name is the project's own; and a JS/TS bare
specifier counts as the project's own only when it reaches a project file, not merely because a project directory has
the same name."""
import logging
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.dependency import DependencyChecker
from headrace.config import ConfigManager

INVALID = ["a//b", "a..b", ".x", "x."]


def _rules(root: Path, text: str) -> Path:
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    return root


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def _messages(violations):
    return [v.message for v in violations if v.type == "dependency"]


# ---------- entries that are not package names ----------

@pytest.mark.parametrize("bad", INVALID)
def test_invalid_top_level_entry_is_dropped_with_a_warning(tmp_path, caplog, bad):
    _rules(tmp_path, f"forbidden_packages: [requests, '{bad}']\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        config = ConfigManager(tmp_path).config
    assert "forbidden_packages" not in config  # a refusal (design K1, line A1): the built-in rules apply
    assert any("would loosen the gate" in m and "which holds what names no package: " in m
               for m in _warnings(caplog)), _warnings(caplog)


def test_invalid_layer_entries_are_dropped_with_one_warning(tmp_path, caplog):
    items = ", ".join(f"'{bad}'" for bad in INVALID)
    _rules(tmp_path, f"layers:\n  - name: views\n    pattern: 'src/views/**'\n    forbidden_packages: [{items}, lodash]\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).get_layers_config()
    warned = [m for m in _warnings(caplog) if "forbidden_packages" in m]  # one refusal (design K1, line A1)
    assert len(warned) == 1 and "(layers[1].forbidden_packages at line 4 is " in warned[0], warned


# ---------- without the project's files ----------

PROJECT_RULES = """forbidden_packages: [requests]
layers:
  - name: views
    pattern: "src/views/**"
    forbidden_packages: [sqlalchemy]
"""


def _project(root: Path, files=()) -> Headrace:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for rel, text in files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _rules(root, PROJECT_RULES)
    return Headrace(str(root))


def test_check_new_code_without_a_scan_reports_external_packages(tmp_path):
    guard = _project(tmp_path)
    assert not (guard.project_map or {}).get("files")
    assert _messages(guard.check_new_code("src/views/page.py", "import sqlalchemy.orm\nimport requests\n").violations) == [
        "layer 'views' must not import the package 'sqlalchemy' (imported as 'sqlalchemy.orm')",
        "no file may import the package 'requests' (imported as 'requests')"]


@pytest.mark.parametrize("project_map", [None, {}, {"files": []}])
def test_core_check_new_code_without_project_files_reports_external_packages(tmp_path, project_map):
    guard = _project(tmp_path)
    result = guard._checker.check_new_code("scripts/fetch.py", "import requests\n", project_map)
    assert _messages(result.violations) == ["no file may import the package 'requests' (imported as 'requests')"]


@pytest.mark.parametrize("project_map", [None, {}])
def test_dependency_checker_without_project_files_counts_every_bare_import_as_external(project_map):
    checker = DependencyChecker([], "javascript", forbidden_packages=["lodash"])
    assert _messages(checker.check("web/app.js", "import fp from 'lodash/fp';\n", project_map)) == [
        "no file may import the package 'lodash' (imported as 'lodash/fp')"]


# ---------- src layout ----------

def test_src_layout_local_package_with_an_entry_name_is_the_projects_own(tmp_path):
    guard = _project(tmp_path, [
        ("src/requests/__init__.py", "def get():\n    return 1\n"),
        ("src/views/page.py", "from requests import get\nimport sqlalchemy\n"),
    ])
    guard.scan_project()
    assert _messages(guard.check_file("src/views/page.py").violations) == [
        "layer 'views' must not import the package 'sqlalchemy' (imported as 'sqlalchemy')"]


def test_src_layout_local_module_with_an_entry_name_is_the_projects_own():
    paths = ["src/views/page.py", "src/sqlalchemy.py"]
    checker = DependencyChecker([{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": [],
                                  "forbidden_packages": ["sqlalchemy"]}], "python")
    assert checker.check("src/views/page.py", "import sqlalchemy\n", {"files": [{"path": p} for p in paths]}) == []


# ---------- JS/TS bare specifiers and project directories ----------

def _js(code, paths, entries=("lodash",), language="javascript", path="web/app.js"):
    checker = DependencyChecker([], language, forbidden_packages=list(entries))
    return _messages(checker.check(path, code, {"files": [{"path": p} for p in [path, *paths]]}))


@pytest.mark.parametrize("paths", [
    ["lodash/build.py"],                  # a project directory that holds no JS/TS module
    ["lodash/scripts/gen.py"],
    ["src/lodash/setup.py"],
    ["lodash/index.js"],                  # holds a module, but not the subpath the import names
])
def test_js_bare_specifier_named_like_a_project_directory_is_still_checked(paths):
    assert _js("import fp from 'lodash/fp';\n", paths) == [
        "no file may import the package 'lodash' (imported as 'lodash/fp')"]


def test_js_bare_package_named_like_a_project_directory_without_a_module_is_still_checked():
    assert _js("const _ = require('lodash');\n", ["lodash/build.py"]) == [
        "no file may import the package 'lodash' (imported as 'lodash')"]
    assert _js("import x from 'lodash';\n", ["lodash/docs/conf.py"], language="typescript", path="web/app.ts") == [
        "no file may import the package 'lodash' (imported as 'lodash')"]


@pytest.mark.parametrize("code, paths", [
    ("import x from 'lodash';\n", ["lodash/index.js"]),
    ("import x from 'lodash';\n", ["lodash.ts"]),
    ("import fp from 'lodash/fp';\n", ["lodash/fp.js"]),
    ("import fp from 'lodash/fp';\n", ["lodash/fp/index.ts"]),
    ("import fp from 'lodash/fp';\n", ["src/lodash/fp.js"]),
])
def test_js_bare_specifier_that_reaches_a_project_file_is_the_projects_own(code, paths):
    assert _js(code, paths) == []


@pytest.mark.parametrize("code", ["import sqlalchemy\n", "import sqlalchemy.engine\n", "from sqlalchemy import orm\n"])
def test_src_layout_namespace_package_with_an_entry_name_is_the_projects_own(code):
    # src/sqlalchemy has no __init__.py, so the import reaches no single file; its directory still makes it local
    paths = ["src/views/page.py", "src/sqlalchemy/orm.py"]
    checker = DependencyChecker([{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": [],
                                  "forbidden_packages": ["sqlalchemy"]}], "python")
    assert checker.check("src/views/page.py", code, {"files": [{"path": p} for p in paths]}) == []
