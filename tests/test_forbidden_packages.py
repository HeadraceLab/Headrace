"""forbidden_packages: external packages a layer (layers[].forbidden_packages) or every file (top-level
forbidden_packages) must not import.

An entry matches an import by its first segment or a dotted (Python) / slash-separated (JS/TS) prefix: "sqlalchemy"
matches "import sqlalchemy.orm", "sqlalchemy.orm" matches "from sqlalchemy import orm", and "lodash" matches the JS
subpath "lodash/fp"; scoped JS packages are written "@scope/name". Only imports that resolve outside the project are
checked (files of the project are the business of forbidden_dependencies); relative imports never match. A violation is
an error-level "dependency" violation such as
"layer 'views' must not import the package 'sqlalchemy' (imported as 'sqlalchemy.orm')".
"""
import logging
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.dependency import DependencyChecker
from headrace.cli import main
from headrace.config import ConfigManager

VIEWS = {"name": "views", "pattern": "src/views/**", "forbidden_dependencies": [],
         "forbidden_packages": ["sqlalchemy"]}


def _project_map(*paths):
    return {"files": [{"path": p} for p in paths], "imports": {}}


def _packages(violations):
    return [v for v in violations if v.type == "dependency"]


def _check(code, entries, path="src/views/page.py", language="python", project_map=None, layers=None, top=None):
    if layers is None:
        layers = [dict(VIEWS, forbidden_packages=entries)]
    checker = DependencyChecker(layers, language, forbidden_packages=top)
    return _packages(checker.check(path, code, project_map or _project_map(path)))


# ---------- Python ----------

def test_python_import_of_a_forbidden_package_is_an_error():
    found = _check("import os\nimport sqlalchemy.orm\n", ["sqlalchemy"])
    assert len(found) == 1
    v = found[0]
    assert (v.type, v.severity, v.line, v.file) == ("dependency", "error", 2, "src/views/page.py")
    assert v.message == "layer 'views' must not import the package 'sqlalchemy' (imported as 'sqlalchemy.orm')"


def test_python_from_import_is_reported_once_per_line():
    found = _check("from sqlalchemy import create_engine, text\n", ["sqlalchemy"])
    assert [v.message for v in found] == [
        "layer 'views' must not import the package 'sqlalchemy' (imported as 'sqlalchemy')"]


@pytest.mark.parametrize("code, shown", [
    ("import sqlalchemy.orm\n", "sqlalchemy.orm"),
    ("import sqlalchemy.orm.session as s\n", "sqlalchemy.orm.session"),
    ("from sqlalchemy.orm import Session\n", "sqlalchemy.orm"),
    ("from sqlalchemy import orm\n", "sqlalchemy.orm"),
])
def test_python_dotted_prefix_matches(code, shown):
    found = _check(code, ["sqlalchemy.orm"])
    assert [v.message for v in found] == [
        f"layer 'views' must not import the package 'sqlalchemy.orm' (imported as '{shown}')"]


@pytest.mark.parametrize("code", [
    "import sqlalchemy\n",
    "from sqlalchemy import create_engine\n",
    "import sqlalchemy_utils\n",
    "import sqlalchemy.ormx\n",
])
def test_python_dotted_prefix_stops_at_segment_boundaries(code):
    assert _check(code, ["sqlalchemy.orm"]) == []


@pytest.mark.parametrize("code", [
    "from . import sqlalchemy\n",
    "from .sqlalchemy import orm\n",
    "from ..sqlalchemy.orm import Session\n",
])
def test_python_relative_imports_never_match(code):
    assert _check(code, ["sqlalchemy"]) == []


@pytest.mark.parametrize("own", ["sqlalchemy/__init__.py", "sqlalchemy.py", "src/sqlalchemy/orm.py"])
def test_python_import_of_a_project_module_is_left_to_forbidden_dependencies(own):
    project_map = _project_map("src/views/page.py", own)
    assert _check("import sqlalchemy.orm\n", ["sqlalchemy"], project_map=project_map) == []


def test_python_standard_library_modules_can_be_forbidden():
    found = _check("import subprocess\n", ["subprocess"])
    assert [v.message for v in found] == [
        "layer 'views' must not import the package 'subprocess' (imported as 'subprocess')"]


def test_layer_without_forbidden_dependencies_is_still_checked_for_packages():
    layers = [{"name": "views", "pattern": "src/views/**", "forbidden_packages": ["requests"]}]
    assert len(_check("import requests\n", None, layers=layers)) == 1


def test_most_specific_entry_is_named():
    found = _check("import sqlalchemy.orm\n", ["sqlalchemy", "sqlalchemy.orm"])
    assert [v.message for v in found] == [
        "layer 'views' must not import the package 'sqlalchemy.orm' (imported as 'sqlalchemy.orm')"]


def test_layer_dependency_and_package_violations_are_both_reported():
    layers = [
        {"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"],
         "forbidden_packages": ["sqlalchemy"]},
        {"name": "repositories", "pattern": "src/repositories/**"},
    ]
    project_map = _project_map("src/views/page.py", "src/repositories/users.py")
    code = "from src.repositories.users import load\nimport sqlalchemy\n"
    found = _check(code, None, layers=layers, project_map=project_map)
    assert [v.line for v in found] == [1, 2]
    assert "'repositories' layer is forbidden" in found[0].message
    assert found[1].message.startswith("layer 'views' must not import the package 'sqlalchemy'")


# ---------- JavaScript / TypeScript ----------

@pytest.mark.parametrize("code, shown", [
    ("import _ from 'lodash';\n", "lodash"),
    ("import fp from 'lodash/fp';\n", "lodash/fp"),
    ("const _ = require('lodash');\n", "lodash"),
    ("export { map } from 'lodash/map';\n", "lodash/map"),
    ("const m = await import('lodash');\n", "lodash"),
])
def test_js_bare_specifiers_match_the_package_name(code, shown):
    found = _check(code, ["lodash"], path="src/views/page.js", language="javascript")
    assert [v.message for v in found] == [
        f"layer 'views' must not import the package 'lodash' (imported as '{shown}')"]
    assert found[0].severity == "error"


@pytest.mark.parametrize("code", [
    "import debounce from 'lodash.debounce';\n",
    "import x from 'lodash-es';\n",
    "import x from './lodash';\n",
    "import x from '../lodash/fp';\n",
    "import x from '/abs/lodash';\n",
])
def test_js_other_packages_and_relative_paths_do_not_match(code):
    assert _check(code, ["lodash"], path="src/views/page.js", language="javascript") == []


@pytest.mark.parametrize("entry, code, shown", [
    ("@prisma/client", "import { PrismaClient } from '@prisma/client';\n", "@prisma/client"),
    ("@prisma/client", "import r from '@prisma/client/runtime';\n", "@prisma/client/runtime"),
    ("@prisma", "import { PrismaClient } from '@prisma/client';\n", "@prisma/client"),
    ("fs", "import fs from 'node:fs';\n", "node:fs"),
])
def test_js_scoped_packages_and_node_builtins(entry, code, shown):
    found = _check(code, [entry], path="src/views/page.ts", language="typescript")
    assert [v.message for v in found] == [
        f"layer 'views' must not import the package '{entry}' (imported as '{shown}')"]


def test_js_scoped_package_does_not_match_another_package_of_the_scope():
    code = "import x from '@prisma/engines';\n"
    assert _check(code, ["@prisma/client"], path="src/views/page.ts", language="typescript") == []


@pytest.mark.parametrize("code", ["import x from 'lodash';\n", "import fp from 'lodash/fp';\n"])
def test_js_import_of_a_project_directory_is_left_to_forbidden_dependencies(code):
    project_map = _project_map("src/views/page.js", "lodash/index.js", "lodash/fp.js")
    assert _check(code, ["lodash"], path="src/views/page.js", language="javascript", project_map=project_map) == []


def test_js_subpath_imports_of_the_package_itself_never_match():
    assert _check("import db from '#db';\n", ["#db"], path="src/views/page.js", language="javascript") == []


# ---------- top-level forbidden_packages ----------

def test_top_level_entries_apply_to_files_in_no_layer():
    checker = DependencyChecker([VIEWS], "python", forbidden_packages=["requests"])
    found = _packages(checker.check("scripts/fetch.py", "import requests\n", _project_map("scripts/fetch.py")))
    assert [(v.severity, v.message) for v in found] == [
        ("error", "no file may import the package 'requests' (imported as 'requests')")]
    assert found[0].suggestion == "remove the import of 'requests' or replace it with a package the rules allow"


def test_top_level_entries_apply_without_any_layers():
    checker = DependencyChecker([], "javascript", forbidden_packages=["moment"])
    found = _packages(checker.check("src/a.js", "import m from 'moment';\n", _project_map("src/a.js")))
    assert [v.message for v in found] == ["no file may import the package 'moment' (imported as 'moment')"]


def test_top_level_and_layer_entries_report_one_violation_per_import():
    checker = DependencyChecker([VIEWS], "python", forbidden_packages=["sqlalchemy"])
    found = _packages(checker.check("src/views/page.py", "import sqlalchemy\n", _project_map("src/views/page.py")))
    assert [v.message for v in found] == [
        "layer 'views' must not import the package 'sqlalchemy' (imported as 'sqlalchemy')"]


def test_layer_entry_takes_precedence_over_a_broader_top_level_entry():
    layers = [dict(VIEWS, forbidden_packages=["sqlalchemy.orm"])]
    checker = DependencyChecker(layers, "python", forbidden_packages=["sqlalchemy"])
    found = _packages(checker.check("src/views/page.py", "import sqlalchemy.orm\n", _project_map("src/views/page.py")))
    assert [v.message for v in found] == [
        "layer 'views' must not import the package 'sqlalchemy.orm' (imported as 'sqlalchemy.orm')"]


# ---------- suggestions ----------

def test_suggestion_names_a_layer_that_may_import_the_package():
    layers = [
        VIEWS,
        {"name": "services", "pattern": "src/services/**", "forbidden_packages": ["sqlalchemy"]},
        {"name": "repositories", "pattern": "src/repositories/**"},
    ]
    found = _check("import sqlalchemy\n", None, layers=layers)
    assert found[0].suggestion == "move the code that uses 'sqlalchemy' into the 'repositories' layer"


def test_suggestion_lists_the_layers_when_several_may_import_the_package():
    # co-20: the first layer in configuration order was named (here 'repositories', or 'services' as the one the
    # importing layer may depend on); with several layers that may import the package, the suggestion lists them
    layers = [
        dict(VIEWS, forbidden_dependencies=["repositories"]),
        {"name": "repositories", "pattern": "src/repositories/**"},
        {"name": "services", "pattern": "src/services/**"},
    ]
    found = _check("import sqlalchemy\n", None, layers=layers)
    assert found[0].suggestion == ("move the code that uses 'sqlalchemy' out of the 'views' layer, into one of the "
                                   "layers that may use it: 'repositories', 'services'")


def test_config_md_describes_the_suggestion_of_a_layer_entry():
    text = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert ("The suggestion of a layer entry names a target layer only when exactly one other layer may import the "
            "package (`move the code that uses 'sqlalchemy' into the 'repositories' layer`); when several may, it "
            "lists them, in configuration order; with the rules above it reads `move the code that uses 'sqlalchemy' "
            "out of the 'views' layer, into one of the layers that may use it: 'services', 'repositories'`."
            ) in " ".join(text.split())


def test_suggestion_without_another_layer_is_generic():
    found = _check("import sqlalchemy\n", ["sqlalchemy"])
    assert found[0].suggestion == "move the code that uses 'sqlalchemy' out of the 'views' layer, behind an interface"


def test_suggestion_skips_layers_when_the_top_level_forbids_the_package():
    layers = [VIEWS, {"name": "repositories", "pattern": "src/repositories/**"}]
    checker = DependencyChecker(layers, "python", forbidden_packages=["sqlalchemy"])
    found = _packages(checker.check("src/views/page.py", "import sqlalchemy\n", _project_map("src/views/page.py")))
    assert found[0].suggestion == "move the code that uses 'sqlalchemy' out of the 'views' layer, behind an interface"


# ---------- rules file ----------

def _rules(root: Path, text: str) -> Path:
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    return root


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_packages: {value}
"""


@pytest.mark.parametrize("value, expected", [
    ("[sqlalchemy, '@prisma/client', lodash/fp]", ["sqlalchemy", "@prisma/client", "lodash/fp"]),
    ("'sqlalchemy, requests'", ["sqlalchemy", "requests"]),
    ("[' sqlalchemy.orm ']", ["sqlalchemy.orm"]),
])
def test_layer_forbidden_packages_are_read(tmp_path, caplog, value, expected):
    _rules(tmp_path, LAYER_RULES.format(value=value))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        layers = ConfigManager(tmp_path).get_layers_config()
    assert layers[0]["forbidden_packages"] == expected
    assert _warnings(caplog) == []


@pytest.mark.parametrize("value", ["5", "{a: b}", "true"])
def test_layer_forbidden_packages_of_the_wrong_type_is_dropped_with_a_warning(tmp_path, caplog, value):
    _rules(tmp_path, LAYER_RULES.format(value=value))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).get_layers_config()
    assert any("would loosen the gate" in m and "forbidden_packages at line " in m for m in _warnings(caplog)), \
        _warnings(caplog)  # a refusal (design K1, line A1)


def test_layer_forbidden_packages_null_counts_as_omitted(tmp_path, caplog):
    _rules(tmp_path, LAYER_RULES.format(value="null"))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        layers = ConfigManager(tmp_path).get_layers_config()
    assert "forbidden_packages" not in layers[0]
    assert _warnings(caplog) == []


def test_invalid_layer_package_names_are_dropped_with_a_warning(tmp_path, caplog):
    _rules(tmp_path, LAYER_RULES.format(value="[sqlalchemy, 3, '', './local', '/abs', 'a b', 'pkg.', requests]"))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).get_layers_config()
    assert any("would loosen the gate" in m and "forbidden_packages at line " in m for m in _warnings(caplog)), \
        _warnings(caplog)  # a refusal (design K1, line A1)


@pytest.mark.parametrize("value, expected", [
    ("[requests, moment]", ["requests", "moment"]),
    ("'requests, moment'", ["requests", "moment"]),
])
def test_top_level_forbidden_packages_are_read(tmp_path, caplog, value, expected):
    _rules(tmp_path, f"forbidden_packages: {value}\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        config = ConfigManager(tmp_path).config
    assert config["forbidden_packages"] == expected
    assert _warnings(caplog) == []


@pytest.mark.parametrize("value", ["5", "{a: b}"])
def test_top_level_forbidden_packages_of_the_wrong_type_is_dropped_with_a_warning(tmp_path, caplog, value):
    _rules(tmp_path, f"forbidden_packages: {value}\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).config
    assert any("would loosen the gate" in m and "forbidden_packages at line " in m for m in _warnings(caplog)), \
        _warnings(caplog)  # a refusal (design K1, line A1)


def test_top_level_forbidden_packages_null_counts_as_omitted(tmp_path, caplog):
    _rules(tmp_path, "forbidden_packages: null\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        config = ConfigManager(tmp_path).config
    assert "forbidden_packages" not in config
    assert _warnings(caplog) == []


def test_invalid_top_level_package_names_are_dropped_with_a_warning(tmp_path, caplog):
    _rules(tmp_path, "forbidden_packages: [requests, 7, '../x']\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).config
    assert any("would loosen the gate" in m and "forbidden_packages at line " in m for m in _warnings(caplog)), \
        _warnings(caplog)  # a refusal (design K1, line A1)


# ---------- end to end ----------

PROJECT_RULES = """forbidden_packages: [requests]
layers:
  - name: views
    pattern: "src/views/**"
    forbidden_packages: [sqlalchemy]
  - name: repositories
    pattern: "src/repositories/**"
"""


def _project(root: Path) -> Path:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    files = {
        "src/views/page.py": "import sqlalchemy.orm\n",
        "src/repositories/users.py": "import sqlalchemy\n",
        "scripts/fetch.py": "import requests\n",
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return _rules(root, PROJECT_RULES)


def _messages(result):
    return [v.message for v in result.violations if v.type == "dependency"]


def test_check_file_applies_layer_and_top_level_entries(tmp_path):
    guard = Headrace(str(_project(tmp_path)))
    assert _messages(guard.check_file("src/views/page.py")) == [
        "layer 'views' must not import the package 'sqlalchemy' (imported as 'sqlalchemy.orm')"]
    assert _messages(guard.check_file("src/repositories/users.py")) == []
    assert _messages(guard.check_file("scripts/fetch.py")) == [
        "no file may import the package 'requests' (imported as 'requests')"]


def test_check_new_code_applies_top_level_entries_to_another_language(tmp_path):
    guard = Headrace(str(_project(tmp_path)))
    result = guard.check_new_code("web/app.js", "const r = require('requests');\n")
    assert _messages(result) == ["no file may import the package 'requests' (imported as 'requests')"]


def test_rules_check_knows_the_top_level_key(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(root)])
    assert main() == 0
    out = capsys.readouterr().out
    assert "forbidden_packages" not in out
