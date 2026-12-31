"""duplication.ignore: fnmatch patterns (case-sensitive) for function names that take no part in duplicate detection,
such as a module registration convention like register(app, io, deps) repeated in every route module. A matching name
is neither a source of duplicates nor reported; the option works alongside skip_common_names."""
import logging

import pytest

from headrace import Headrace
from headrace.checkers.duplication import DuplicationChecker

PY_MAP = {"files": [
    {"path": "routes/a.py", "top_level_functions": ["register", "handle_login", "shared_helper"]},
    {"path": "routes/b.py", "top_level_functions": ["register", "handle_login", "shared_helper"]},
]}
PY_CODE = ("def register(app):\n    pass\n\n\ndef handle_login():\n    pass\n\n\n"
           "def shared_helper():\n    pass\n")


def _names(violations):
    return sorted(v.message.split("'")[1] for v in violations if v.type == "duplication")


def test_without_ignore_every_shared_name_is_reported():
    checker = DuplicationChecker("python")
    assert _names(checker.check(PY_CODE, PY_MAP, "routes/a.py")) == ["handle_login", "register", "shared_helper"]


def test_exact_name_is_ignored():
    checker = DuplicationChecker("python", {"ignore": ["register"]})
    assert _names(checker.check(PY_CODE, PY_MAP, "routes/a.py")) == ["handle_login", "shared_helper"]


def test_wildcard_patterns_are_ignored():
    checker = DuplicationChecker("python", {"ignore": ["register", "handle_*"]})
    assert _names(checker.check(PY_CODE, PY_MAP, "routes/a.py")) == ["shared_helper"]


def test_single_string_is_one_pattern():
    checker = DuplicationChecker("python", {"ignore": "register"})
    assert _names(checker.check(PY_CODE, PY_MAP, "routes/a.py")) == ["handle_login", "shared_helper"]


def test_matching_is_case_sensitive():
    checker = DuplicationChecker("python", {"ignore": ["Register", "HANDLE_*"]})
    assert _names(checker.check(PY_CODE, PY_MAP, "routes/a.py")) == ["handle_login", "register", "shared_helper"]


def test_ignored_name_is_not_a_source_from_the_other_side():
    checker = DuplicationChecker("python", {"ignore": ["register"]})
    code = "def register(app):\n    pass\n"
    assert _names(checker.check(code, PY_MAP, "routes/b.py")) == []


def test_ignore_works_alongside_skip_common_names():
    project_map = {"files": [{"path": "x.py", "top_level_functions": ["main", "register"]},
                             {"path": "y.py", "top_level_functions": ["main", "register"]}]}
    code = "def main():\n    pass\n\n\ndef register():\n    pass\n"
    both_skip = DuplicationChecker("python", {"ignore": ["register"]})
    assert _names(both_skip.check(code, project_map, "x.py")) == []
    only_ignore = DuplicationChecker("python", {"ignore": ["register"], "skip_common_names": False})
    assert _names(only_ignore.check(code, project_map, "x.py")) == ["main"]
    only_ignore_main = DuplicationChecker("python", {"ignore": ["main", "register"], "skip_common_names": False})
    assert _names(only_ignore_main.check(code, project_map, "x.py")) == []


def test_js_names_are_ignored():
    project_map = {"files": [{"path": "lib/a.js", "functions": ["register", "walk"]},
                             {"path": "lib/b.js", "functions": ["register", "walk"]}]}
    code = "function register(app, io, deps) {}\nconst walk = () => {};\n"
    checker = DuplicationChecker("javascript", {"ignore": ["register"]})
    assert _names(checker.check(code, project_map, "lib/a.js")) == ["walk"]


@pytest.mark.parametrize("value", [3, {"register": True}, True])
def test_direct_construction_with_a_non_list_value_ignores_nothing(value):
    checker = DuplicationChecker("python", {"ignore": value})
    assert _names(checker.check(PY_CODE, PY_MAP, "routes/a.py")) == ["handle_login", "register", "shared_helper"]


def _project(tmp_path, rules):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for name in ("alpha.py", "beta.py"):
        (tmp_path / name).write_text("def register(app):\n    pass\n\n\ndef build_it():\n    pass\n", encoding="utf-8")
    return Headrace(str(tmp_path), language="python")


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def test_rules_file_duplication_ignore_reaches_check_file(tmp_path):
    guard = _project(tmp_path, "duplication:\n  ignore: [register]\n")
    assert _names(guard.check_file("alpha.py").violations) == ["build_it"]


def test_rules_file_non_string_items_are_dropped_with_a_warning(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, "duplication:\n  ignore: [register, 3, {a: 1}]\n")
        names = _names(guard.check_file("alpha.py").violations)
    assert guard.config["duplication"]["ignore"] == ["register"]
    assert names == ["build_it"]
    assert any("duplication.ignore" in m for m in _warnings(caplog)), _warnings(caplog)


@pytest.mark.parametrize("value", ["3", "{register: true}", "true"])
def test_rules_file_wrong_type_drops_the_key_with_a_warning(tmp_path, caplog, value):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, f"duplication:\n  severity: info\n  ignore: {value}\n")
        violations = [v for v in guard.check_file("alpha.py").violations if v.type == "duplication"]
    assert "ignore" not in guard.config["duplication"]
    assert guard.config["duplication"]["severity"] == "info"
    assert _names(violations) == ["build_it", "register"]
    assert any("duplication.ignore" in m for m in _warnings(caplog)), _warnings(caplog)


def test_rules_file_null_ignore_counts_as_not_written(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, "duplication:\n  ignore:\n")
        names = _names(guard.check_file("alpha.py").violations)
    assert "ignore" not in guard.config["duplication"]
    assert names == ["build_it", "register"]
    assert not any("duplication" in m for m in _warnings(caplog)), _warnings(caplog)
