"""Every check of a file takes its settings from the effective rules of the file's language (headrace.core_languages;
rulings M2, L1, L2 and L4 of step D1 of rules per language): a project of Python, Go and JavaScript files whose rules
file sets family rules for Go and JavaScript"""
from pathlib import Path

import pytest
import yaml

from headrace import Headrace

GO_LONG = "package calc\n\nfunc compute_total(a int) int {\n" + "\ta = a + 1\n" * 6 + "\treturn a\n}\n"
PY_LONG = "def compute_total(a):\n" + "    a = a + 1\n" * 6 + "    return a\n"
JS_LONG = "function compute_total(a) {\n" + "  a = a + 1;\n" * 6 + "  return a;\n}\nmodule.exports = {compute_total};\n"


def _project(tmp_path: Path, rules: dict) -> Headrace:
    files = {"pyproject.toml": "[project]\nname = 'p'\n", "src/core.py": PY_LONG, "svc/go.mod": "module ex/svc\n",
             "svc/calc.go": GO_LONG, "web/app_main.js": JS_LONG}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return Headrace(str(tmp_path), language="python,go,javascript", baseline=False)


def _found(guard: Headrace, rel: str, kind: str):
    return [v.message for v in guard.check_file(rel).violations if v.type == kind]


# The file limits show without tree-sitter (Go's function lengths need it)
SHARED = {"naming": {"functions": "camelCase"}, "size": {"max_function_lines": 5, "max_file_lines": 6},
          "test_presence": {"severity": "warning", "patterns": ["{stem}.spec.{ext}"]}}
FAMILIES = {"go": {"naming": {"functions": "snake_case"}, "size": {"max_function_lines": 20, "max_file_lines": 60},
                   "test_presence": {"patterns": ["{stem}_check.go"]},
                   "forbidden_patterns": {"custom": [{"id": "no-total", "regex": "total"}]}},
            "js": {"naming": {"files": "kebab-case"}}}


@pytest.fixture
def guards(tmp_path):
    return (_project(tmp_path / "shared", SHARED),
            _project(tmp_path / "family", {**SHARED, "languages": FAMILIES}))


def test_naming_takes_the_family_s_styles_and_nothing_else_changes(guards):
    shared, family = guards
    assert _found(shared, "svc/calc.go", "naming") == ["function name 'compute_total' does not follow the naming "
                                                       "convention"]
    assert _found(family, "svc/calc.go", "naming") == []
    assert _found(family, "web/app_main.js", "naming") == [
        "file name 'app_main.js' does not follow the naming convention", *_found(shared, "web/app_main.js", "naming")]
    assert _found(family, "src/core.py", "naming") == _found(shared, "src/core.py", "naming")


def test_size_takes_the_family_s_limit_and_the_result_names_its_source(guards):
    shared, family = guards
    assert _found(shared, "svc/calc.go", "size") and not _found(family, "svc/calc.go", "size")
    assert _found(family, "src/core.py", "size") == _found(shared, "src/core.py", "size")
    go = family.check_file("svc/calc.go").thresholds
    assert (go["max_function_lines"], go["sources"]["max_function_lines"], go["source"]) == (
        20, ".headrace/rules.yaml: languages.go", ".headrace/rules.yaml")
    assert "sources" not in family.check_file("src/core.py").thresholds
    assert "sources" not in family.thresholds and family.thresholds["max_function_lines"] == 5


def test_the_test_file_check_takes_the_family_s_patterns(guards):
    shared, family = guards
    assert "calc.spec.go" not in " ".join(v.suggestion for v in shared.check_file("svc/calc.go").violations)
    go = [v for v in family.check_file("svc/calc.go").violations if v.type == "test_presence"]
    assert go and "calc_check.go" in go[0].suggestion and go[0].severity == "warning"


def test_the_patterns_take_the_family_s_custom_list(guards):
    shared, family = guards
    assert not _found(shared, "svc/calc.go", "pattern")
    assert _found(family, "svc/calc.go", "pattern") and not _found(family, "src/core.py", "pattern")


def test_check_naming_with_a_path_takes_the_file_s_family(guards):
    _, family = guards
    assert family.check_naming(GO_LONG, "svc/other.go") == []
    assert family.check_naming(GO_LONG)  # without a path: the primary language and its styles, as before


def test_the_suggestions_and_the_trend_take_each_file_s_limits(guards):
    shared, family = guards
    files = {item["file"] for item in family.suggest_refactoring() if item["type"] == "large_file"}
    assert "svc/calc.go" not in files and "src/core.py" in files
    assert "svc/calc.go" in {item["file"] for item in shared.suggest_refactoring() if item["type"] == "large_file"}
    assert family.file_sizes.for_path("svc/calc.go")[0].max_function_lines == 20
    assert family.file_sizes.for_path("web/app_main.js")[0].max_function_lines == 5


def test_the_public_checkers_are_the_primary_family_s(tmp_path):
    guard = _project(tmp_path, {**SHARED, "languages": {"python": {"size": {"max_file_lines": 99}}}})
    assert guard.size_checker.max_file_lines == 99
    assert guard.file_sizes.for_path("svc/calc.go")[0].max_file_lines == 6
    assert guard.thresholds["max_file_lines"] == 6  # the project's thresholds: the shared rules
    assert guard.check_file("src/core.py").thresholds["sources"]["max_file_lines"] == ".headrace/rules.yaml: languages.python"


def test_unused_imports_and_the_r_structure_read_their_family_s_rules(tmp_path):
    guard = _project(tmp_path, {"languages": {"python": {"unused_imports": {"enabled": True}}}})
    (tmp_path / "src" / "imports.py").write_text("import os\n", encoding="utf-8")
    assert _found(guard, "src/imports.py", "unused_import")


def test_a_family_without_rules_of_its_own_is_checked_by_the_shared_checkers(guards):
    _, family = guards
    core = family._checker
    assert core.checker_of("python", "size") is core.shared_size_checker
    assert core.checker_of("go", "size") is not core.shared_size_checker
    assert core.checker_of("typescript", "test") is core.checker_of(None, "test")


def test_a_file_that_does_not_parse_is_held_to_its_family_s_file_limit(tmp_path):
    guard = _project(tmp_path, {"languages": {"python": {"size": {"max_file_lines": 2}}}})
    (tmp_path / "src" / "broken.py").write_text("def f(:\n    pass\n    pass\n", encoding="utf-8")
    found = guard.check_file("src/broken.py")
    assert [v.type for v in found.violations][:2] == ["parse_error", "size"]
    assert found.thresholds["sources"]["max_file_lines"] == ".headrace/rules.yaml: languages.python"


def test_the_r_checks_read_the_r_family_s_rules(tmp_path):
    guard = _project(tmp_path, {"r": {"targets_file": True}, "languages": {"r": {"r": {"closure_writes": True}}}})
    settings = guard._checker._r_structure().settings
    assert (settings["targets_file"], settings["closure_writes"]) == (True, True)
    assert guard.rules_for_language("r")["r"]["closure_writes"] is True and guard.config["r"]["closure_writes"] is False


def test_invalidating_the_cache_refreshes_every_test_file_checker(guards, monkeypatch):
    _, family = guards
    go = family._checker.checker_of("go", "test")
    calls = []
    monkeypatch.setattr(go, "refresh", lambda: calls.append("go"))
    family.invalidate_cache()
    assert calls == ["go"]


def test_the_refactoring_tool_orders_by_each_file_s_limits(guards):
    from headrace.core_report import suggestion_order_key
    _, family = guards
    items = [{"type": "large_function", "file": "svc/calc.go", "lines": 30},
             {"type": "large_function", "file": "src/core.py", "lines": 10}]
    assert [item["file"] for item in sorted(items, key=suggestion_order_key(family.file_sizes))] == [
        "src/core.py", "svc/calc.go"]  # 10 over 5 lines before 30 over 20


def test_the_text_output_names_each_value_s_source_when_the_result_has_sources():
    from headrace.cli_check_output import _thresholds_line
    base = {"max_file_lines": 500, "max_function_lines": 20, "max_class_methods": 20, "source": ".headrace/rules.yaml"}
    sources = {"max_file_lines": "built-in defaults", "max_function_lines": ".headrace/rules.yaml: languages.go",
               "max_class_methods": "built-in defaults", "warn_file_lines": "built-in defaults",
               "warn_function_lines": "built-in defaults"}
    assert _thresholds_line({**base, "sources": sources}) == (
        "Thresholds: file 500 lines, function 20 lines, class 20 methods (file, class: built-in defaults; function: "
        ".headrace/rules.yaml: languages.go)")
    assert _thresholds_line(base).endswith("(.headrace/rules.yaml)")
