"""Review round 2, W3-10: the duplication check compares top-level functions only, results are symmetric, private/test functions are skipped, and each finding carries file and line."""

import pytest

from headrace import Headrace
from headrace.checkers.duplication import DuplicationChecker

SHARED = "def shared():\n    return 1\n"


def dups(code, project_map, current, config=None, language="python"):
    return [v for v in DuplicationChecker(language, config).check(code, project_map, current) if v.type == "duplication"]


def entry(path, top, functions=None, with_top=True):
    data = {"path": path, "functions": functions if functions is not None else list(top), "classes": []}
    if with_top:
        data["top_level_functions"] = list(top)
    return data


@pytest.mark.parametrize("with_top", [True, False], ids=["scanner-with-top-level", "older-scanner"])
def test_result_is_symmetric(with_top):
    project_map = {"files": [entry("a.py", ["shared"], with_top=with_top), entry("b.py", ["shared"], with_top=with_top)],
                   "functions": {"shared": {"file": "a.py"}}}
    from_a = dups(SHARED, project_map, "a.py")
    from_b = dups(SHARED, project_map, "b.py")
    assert len(from_a) == 1 and "b.py" in from_a[0].message
    assert len(from_b) == 1 and "a.py" in from_b[0].message
    assert from_a[0].file == "a.py" and from_a[0].line == 1


def test_lists_all_other_files():
    project_map = {"files": [entry(p, ["shared"]) for p in ("a.py", "b.py", "c.py")], "functions": {}}
    violation = dups(SHARED, project_map, "a.py")[0]
    assert "b.py" in violation.message and "c.py" in violation.message


def test_methods_and_closures_are_not_compared():
    other = entry("other.py", ["helper"], functions=["helper", "save", "wrapper", "to_dict"])
    project_map = {"files": [other], "functions": {"save": {"file": "other.py"}, "wrapper": {"file": "other.py"}}}
    code = ("class Order:\n    def save(self):\n        pass\n    def to_dict(self):\n        return {}\n"
            "def decorator(fn):\n    def wrapper(*args):\n        return fn(*args)\n    return wrapper\n")
    assert dups(code, project_map, "orders.py") == []


@pytest.mark.parametrize("code", ["def _helper():\n    pass\n", "def __getattr__(name):\n    pass\n",
                                  "def test_thing():\n    pass\n"])
def test_private_dunder_and_test_functions_skipped(code):
    name = code.split("(")[0][4:]
    project_map = {"files": [entry("other.py", [name])], "functions": {}}
    assert dups(code, project_map, "mine.py") == []


def test_test_files_are_skipped_on_both_sides():
    project_map = {"files": [entry("tests/test_a.py", ["shared"]), entry("src/b_test.py", ["shared"])], "functions": {}}
    assert dups(SHARED, project_map, "src/mod.py") == []
    project_map = {"files": [entry("src/mod.py", ["shared"])], "functions": {}}
    assert dups(SHARED, project_map, "tests/test_mod.py") == []


def test_skip_common_names_is_honoured():
    project_map = {"files": [entry("other.py", ["main"])], "functions": {"main": {"file": "other.py"}}}
    code = "def main():\n    pass\n"
    assert dups(code, project_map, "x.py") == []
    assert len(dups(code, project_map, "x.py", {"skip_common_names": False})) == 1


def test_javascript_is_symmetric_and_carries_lines():
    project_map = {"files": [entry("src/a.js", ["formatDate"]), entry("src/b.js", ["formatDate"])], "functions": {}}
    code = "// util\n\nexport function formatDate(d) { return d; }\n"
    from_a = dups(code, project_map, "src/a.js", language="javascript")
    from_b = dups(code, project_map, "src/b.js", language="javascript")
    assert len(from_a) == 1 and len(from_b) == 1
    assert from_a[0].line == 3 and from_a[0].file == "src/a.js"


def test_python_and_javascript_files_are_not_compared():
    project_map = {"files": [entry("web/util.js", ["shared"])], "functions": {}}
    assert dups(SHARED, project_map, "pkg/util.py") == []


def test_windows_paths_in_project_map():
    project_map = {"files": [entry("pkg\\a.py", ["shared"]), entry("pkg\\b.py", ["shared"])], "functions": {}}
    violations = dups(SHARED, project_map, "pkg\\a.py")
    assert len(violations) == 1 and "pkg/b.py" in violations[0].message and "pkg/a.py" not in violations[0].message


def test_guard_end_to_end(tmp_path):
    (tmp_path / "app").mkdir()
    methods = "class {0}:\n    def save(self):\n        pass\n    def to_dict(self):\n        return {{}}\n"
    (tmp_path / "app" / "orders.py").write_text(methods.format("Order") + SHARED, encoding="utf-8")
    (tmp_path / "app" / "users.py").write_text(methods.format("User") + SHARED, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    for path, other in (("app/orders.py", "app/users.py"), ("app/users.py", "app/orders.py")):
        found = [v for v in guard.check_file(path).violations if v.type == "duplication"]
        assert [(v.message.split("'")[1], v.line, v.file) for v in found] == [("shared", 6, path)]
        assert other in found[0].message
