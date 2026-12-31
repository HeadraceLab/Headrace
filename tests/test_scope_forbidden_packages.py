"""With a scope, forbidden_packages tells the project's own code from external packages by every source file.

Imports resolve against every source file of the project whatever the scope, so a package name that reaches a project
file outside the scope is the project's own code (governed by forbidden_dependencies), and one that reaches no project
file is checked against forbidden_packages.
"""
from headrace import Headrace

RULES = """scope: ['app/**']
forbidden_packages: [left-pad]
layers:
  - name: app
    pattern: 'app/**'
    forbidden_packages: [lodash, requests]
"""


def _project(tmp_path, with_own_packages):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "a.js").write_text("const l = require('lodash');\nmodule.exports = l;\n", encoding="utf-8")
    (tmp_path / "app" / "b.py").write_text("import requests\nprint(requests.x)\n", encoding="utf-8")
    (tmp_path / "app" / "c.js").write_text("const p = require('left-pad');\nmodule.exports = p;\n", encoding="utf-8")
    if with_own_packages:
        (tmp_path / "lodash").mkdir()
        (tmp_path / "lodash" / "index.js").write_text("module.exports = 1;\n", encoding="utf-8")
        (tmp_path / "requests").mkdir()
        (tmp_path / "requests" / "__init__.py").write_text("x = 1\n", encoding="utf-8")
        (tmp_path / "left-pad").mkdir()
        (tmp_path / "left-pad" / "index.js").write_text("module.exports = 1;\n", encoding="utf-8")
    return Headrace(str(tmp_path))


def _package_messages(guard, tmp_path, rel):
    result = guard.check_file(str(tmp_path / rel))
    return [v.message for v in result.violations if v.type == "dependency"]


def test_a_package_that_reaches_a_project_file_outside_scope_is_the_projects_own(tmp_path):
    guard = _project(tmp_path, with_own_packages=True)
    assert _package_messages(guard, tmp_path, "app/a.js") == []
    assert _package_messages(guard, tmp_path, "app/b.py") == []
    assert _package_messages(guard, tmp_path, "app/c.js") == []


def test_a_package_that_reaches_no_project_file_is_checked_with_a_scope(tmp_path):
    guard = _project(tmp_path, with_own_packages=False)
    assert _package_messages(guard, tmp_path, "app/a.js") == [
        "layer 'app' must not import the package 'lodash' (imported as 'lodash')"]
    assert _package_messages(guard, tmp_path, "app/b.py") == [
        "layer 'app' must not import the package 'requests' (imported as 'requests')"]
    assert _package_messages(guard, tmp_path, "app/c.js") == [
        "no file may import the package 'left-pad' (imported as 'left-pad')"]
