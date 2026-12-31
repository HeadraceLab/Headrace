"""Sources (design 0.3.3, section 6; rulings V6 with X6, decisions 13 to 15; tests 6, 12, 14): rules_for(path) gives
the effective rules of a file with the source of every value; thresholds.sources (a single file) and
thresholds.by_family (a directory) are given when, and only when, the rules of a family set a limit; the text lines
and the JSON come from one data set; a project without family rules keeps main's thresholds."""
import json
import sys

import pytest
import yaml

from headrace import Headrace
from headrace.config_family import BY_FAMILY, source_name
from headrace.config_keys import ROWS, THRESHOLD_KEYS

from _size_limits import CLASS, FILE, FUNCTION, limit

GO_GEN = "package gen\n\nfunc Make() int {\n\treturn 1\n}\n"
FILES = {"pyproject.toml": "[project]\nname = 'p'\n", "src/core.py": "def f():\n    return 1\n",
         "internal/gen/go.mod": "module ex/gen\n", "internal/gen/gen.go": GO_GEN,
         "internal/svc/svc.go": GO_GEN.replace("gen", "svc"), "web/app.js": "function f() { return 1; }\n"}
SHARED_FILE = ".headrace/rules.yaml"
EXAMPLE = {"size": {"overrides": [{"pattern": "internal/gen/**", "max_function_lines": 100,
                                   "reason": "generated code"}]},
           "languages": {"go": {"size": {"max_function_lines": 40, "max_file_lines": 400}}}}


def _guard(tmp_path, rules) -> Headrace:
    for rel, text in FILES.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    if rules is not None:
        (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return Headrace(str(tmp_path), language="python,go,javascript", baseline=False)


def test_the_source_strings_have_one_format():
    from headrace.config import BUILT_IN_RULES
    assert source_name(SHARED_FILE) == ".headrace/rules.yaml"
    assert source_name(SHARED_FILE, family="go") == ".headrace/rules.yaml: languages.go"
    assert source_name(SHARED_FILE, family="js") == ".headrace/rules.yaml: languages.js"
    assert source_name(SHARED_FILE, pattern="internal/gen/**") == "size.overrides 'internal/gen/**'"
    assert source_name(None) == BUILT_IN_RULES == "built-in defaults"


def test_the_provenance_column_names_where_a_result_reports_a_source():
    assert {key.path for key in ROWS if "thresholds.sources" in key.provenance} == {
        f"size.{name}" for name in THRESHOLD_KEYS}
    # every key a finding names as its rule reports its source there too (the designer's answer 2)
    # the range makes no finding of its own, so no finding names it as its rule (design A)
    assert {key.path: key.provenance for key in ROWS if "thresholds.sources" in key.provenance} == {
        f"size.{name}": ("thresholds.sources",) + (("violations[].rule_source",) if name != "range_percent" else ())
        for name in THRESHOLD_KEYS}
    assert THRESHOLD_KEYS == ("max_file_lines", "max_function_lines", "max_class_methods",
                              "max_nesting",  # answer 24: reported only where a nesting limit is in effect
                              "warn_file_lines", "warn_function_lines",
                              "range_percent")  # design A


def test_rules_for_a_path_composes_the_four_levels_with_a_source_for_every_value(tmp_path):
    """The example of the design's section 2.4 (test 6)"""
    guard = _guard(tmp_path, EXAMPLE)
    gen, svc, py = (guard.rules_for(path) for path in ("internal/gen/gen.go", "internal/svc/svc.go", "src/core.py"))
    assert (gen.rules["size"]["max_function_lines"], gen.rules["size"]["max_file_lines"]) == (100, 400)
    assert (svc.rules["size"]["max_function_lines"], svc.rules["size"]["max_file_lines"]) == (40, 400)
    assert (py.rules["size"].get("max_function_lines", 50), py.rules["size"].get("max_file_lines", 500)) == (50, 500)
    assert gen.sources["size.max_function_lines"] == "size.overrides 'internal/gen/**'"
    assert gen.sources["size.max_file_lines"] == svc.sources["size.max_file_lines"] == ".headrace/rules.yaml: languages.go"
    # a value rules_for does not give (a built-in value inside a checker) has no source (RR2)
    assert "size.max_function_lines" not in py.sources and "naming.files" not in gen.sources


def test_thresholds_of_a_file_whose_family_sets_a_limit_carry_every_value_s_source(tmp_path):
    guard = _guard(tmp_path, EXAMPLE)
    gen = guard.check_file("internal/gen/gen.go").thresholds
    assert gen["sources"] == {"max_file_lines": ".headrace/rules.yaml: languages.go",
                              "max_function_lines": "size.overrides 'internal/gen/**'",
                              "max_class_methods": "built-in defaults", "range_percent": "built-in defaults",
                              "warn_file_lines": "built-in defaults", "warn_function_lines": "built-in defaults"}
    assert (gen["max_function_lines"], gen["max_file_lines"], gen["override"]) == (100, 400, "internal/gen/**")
    assert not {"language_source", "language_sources"} & set(gen)


def test_a_family_that_repeats_the_shared_number_still_gives_sources(tmp_path):
    rules = {"size": {"max_file_lines": 300}, "languages": {"go": {"size": {"max_file_lines": 300}}}}
    thresholds = _guard(tmp_path, rules).check_file("internal/svc/svc.go").thresholds
    assert thresholds["sources"]["max_file_lines"] == ".headrace/rules.yaml: languages.go"


def test_a_file_that_only_meets_an_override_keeps_the_override_note_and_gets_no_sources(tmp_path):
    rules = {"size": EXAMPLE["size"], "languages": {"js": {"naming": {"files": "kebab-case"}}}}
    thresholds = _guard(tmp_path, rules).check_file("internal/gen/gen.go").thresholds
    assert thresholds["override"] == "internal/gen/**" and "sources" not in thresholds


def test_family_rules_that_set_no_limit_give_no_sources(tmp_path):
    rules = {"languages": {"go": {"size": {"severity": "error"}, "naming": {"functions": "snake_case"}}}}
    assert "sources" not in _guard(tmp_path, rules).check_file("internal/svc/svc.go").thresholds


def _check(tmp_path, rules, capsys, monkeypatch, *args):
    from headrace.cli import main
    _guard(tmp_path, rules)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args])
    try:
        main()
    except SystemExit:
        pass
    out = capsys.readouterr().out
    # the Analysis line of step 5b follows the Thresholds lines where a file is read without tree-sitter (tests/test_core_analysis_mode.py)
    return json.loads(out) if "json" in args else "".join(line for line in out.splitlines(True)
                                                          if not line.startswith("Analysis:"))


def test_a_directory_s_thresholds_have_an_entry_and_a_line_for_each_family_whose_rules_set_a_limit(
        tmp_path, capsys, monkeypatch):
    """And for a family whose limits differ from the project's without rules of its own (js: its built-in values,
    design A)"""
    rules = {"size": {"max_function_lines": 50},
             "languages": {"go": {"size": {"max_function_lines": 80, "max_file_lines": 400}},
                           "js": {"naming": {"files": "kebab-case"}},
                           "python": {"size": {"max_function_lines": 50}}}}
    thresholds = _check(tmp_path, rules, capsys, monkeypatch, ".", "--no-baseline", "--format", "json")["thresholds"]
    py_file, py_class, js_file = limit("python", FILE), limit("python", CLASS), limit("js", FILE)
    built_in = "built-in defaults"
    assert thresholds[BY_FAMILY] == {
        "python": {"max_file_lines": py_file, "max_function_lines": 50, "max_class_methods": py_class,
                   "warn_file_lines": None, "warn_function_lines": None, "range_percent": 10,
                   "sources": {"max_file_lines": built_in,
                               "max_function_lines": ".headrace/rules.yaml: languages.python",
                               "max_class_methods": built_in, "warn_file_lines": built_in,
                               "warn_function_lines": built_in, "range_percent": built_in}},
        "js": {"max_file_lines": js_file, "max_function_lines": 50, "max_class_methods": None,
               "warn_file_lines": None, "warn_function_lines": None, "range_percent": 10,
               "sources": {"max_file_lines": built_in, "max_function_lines": ".headrace/rules.yaml",
                           "max_class_methods": built_in, "warn_file_lines": built_in,
                           "warn_function_lines": built_in, "range_percent": built_in}},
        "go": {"max_file_lines": 400, "max_function_lines": 80, "warn_file_lines": None, "warn_function_lines": None,
               "range_percent": 10,
               "sources": {"max_file_lines": ".headrace/rules.yaml: languages.go",
                           "max_function_lines": ".headrace/rules.yaml: languages.go",
                           "warn_file_lines": built_in, "warn_function_lines": built_in, "range_percent": built_in}}}
    assert (thresholds["max_function_lines"], thresholds["source"]) == (50, ".headrace/rules.yaml")
    assert "sources" not in thresholds
    lines = _check(tmp_path, rules, capsys, monkeypatch, ".", "--no-baseline").splitlines()
    assert lines[-4:] == [
        f"Thresholds: file {py_file} lines, function 50 lines, class {py_class} methods, range 10 % "
        "(.headrace/rules.yaml)",
        f"Thresholds of python: file {py_file} lines, function 50 lines, class {py_class} methods, range 10 % "
        "(file, class, range: built-in defaults; function: .headrace/rules.yaml: languages.python)",
        f"Thresholds of js = JavaScript + TypeScript: file {js_file} lines, function 50 lines, range 10 % "
        "(file, range: built-in defaults; function: .headrace/rules.yaml)",
        "Thresholds of go: file 400 lines, function 80 lines, range 10 % (file, function: .headrace/rules.yaml: "
        "languages.go; range: built-in defaults)"]


def test_a_family_of_two_languages_is_named_with_what_it_holds_in_its_line(tmp_path, capsys, monkeypatch):
    (tmp_path / "jv").mkdir()
    (tmp_path / "jv" / "A.java").write_text("class A {}\n", encoding="utf-8")
    rules = {"language": ["python", "go", "javascript", "java"],
             "languages": {"jvm": {"size": {"max_file_lines": 70}}}}
    lines = _check(tmp_path, rules, capsys, monkeypatch, ".", "--no-baseline").splitlines()
    assert lines[-1] == ("Thresholds of jvm = Java + Kotlin: file 70 lines, function 50 lines, range 10 % "
                         "(file: .headrace/rules.yaml: languages.jvm; function, range: built-in defaults)")


def test_without_a_family_that_sets_a_limit_a_directory_has_no_entry_and_no_line(tmp_path, capsys, monkeypatch):
    """No family's rules set a limit and the shared rules write every limit, so no family's limits differ from the
    project's (design A: a built-in that differs gives an entry)"""
    rules = {"size": {"max_file_lines": 90, "max_function_lines": 50, "max_class_methods": 20},
             "languages": {"js": {"naming": {"files": "kebab-case"}}}}
    thresholds = _check(tmp_path, rules, capsys, monkeypatch, ".", "--no-baseline", "--format", "json")["thresholds"]
    assert BY_FAMILY not in thresholds
    assert not [line for line in _check(tmp_path, rules, capsys, monkeypatch, ".", "--no-baseline").splitlines()
                if line.startswith("Thresholds of")]


def test_a_single_file_s_text_line_gives_its_family_s_limits_and_sources(tmp_path, capsys, monkeypatch):
    out = _check(tmp_path, EXAMPLE, capsys, monkeypatch, "internal/gen/gen.go").splitlines()
    assert out[-1] == ("Thresholds: file 400 lines, function 100 lines, class 20 methods, range 10 % (file: "
                       ".headrace/rules.yaml: languages.go; function: size.overrides 'internal/gen/**'; range: built-in "
                       "defaults)")


def test_a_single_file_s_parenthesis_names_only_the_limits_with_an_effect_for_its_family(tmp_path, capsys,
                                                                                         monkeypatch):
    """The designer's second reply (E-f widened): for a Go file the class part goes, for a Python file it stays; the
    JSON of the file keeps all five sources"""
    rules = {**EXAMPLE, "languages": {**EXAMPLE["languages"], "python": {"size": {"max_file_lines": 300}}}}
    py = _check(tmp_path, rules, capsys, monkeypatch, "src/core.py").splitlines()[-1]
    assert py == (f"Thresholds: file 300 lines, function {limit('python', FUNCTION)} lines, class "
                  f"{limit('python', CLASS)} methods, range 10 % (file: .headrace/rules.yaml: languages.python; "
                  "function, class, range: built-in defaults)")
    go = _check(tmp_path, rules, capsys, monkeypatch, "internal/svc/svc.go").splitlines()[-1]
    assert go.endswith("(file, function: .headrace/rules.yaml: languages.go; range: built-in defaults)")
    sources = _check(tmp_path, rules, capsys, monkeypatch, "internal/svc/svc.go", "--format", "json")["thresholds"][
        "sources"]
    assert sources["max_class_methods"] == "built-in defaults"


VARIANTS = {
    "none": None, "shared only": {"size": {"max_file_lines": 90}},
    "naming only": {"languages": {"js": {"naming": {"files": "kebab-case"}}}},
    "two families": {"languages": {"go": {"size": {"max_file_lines": 400}}, "python": {"size": {"warn_file_lines": 10}}}},
    "repeats the shared number": {"size": {"max_file_lines": 300}, "languages": {"go": {"size": {"max_file_lines": 300}}}},
    "the design's example": EXAMPLE,
    "a bad family value": {"languages": {"go": {"size": {"max_file_lines": -3}}}},
}


@pytest.mark.parametrize("name", sorted(VARIANTS))
def test_the_text_and_the_json_of_one_result_agree(tmp_path, capsys, monkeypatch, name):
    """Test 14: the family lines and the entries of the key come from one data set and agree; a family whose rules
    repeat the shared number has its line and its entry; without family rules that set a limit neither appears"""
    from headrace.cli_check_output import family_lines
    rules = VARIANTS[name]
    thresholds = _check(tmp_path, rules, capsys, monkeypatch, ".", "--no-baseline", "--format", "json")["thresholds"]
    lines = [line for line in _check(tmp_path, rules, capsys, monkeypatch, ".", "--no-baseline").splitlines()
             if line.startswith("Thresholds of")]
    assert lines == family_lines(thresholds)
    # a written value counts, valid or not (answer G5); js and go have built-in limits of their own (design A), so
    # each has its entry wherever the rules write nothing that makes its limits the project's
    expected = {"two families": 3}.get(name, 2)
    assert len(lines) == len(thresholds.get(BY_FAMILY) or {}) == expected
    assert (BY_FAMILY in thresholds) == bool(expected)


def test_the_output_description_marks_sources_and_by_family_optional():
    """Test 12 and 14 of the design: the tools' output is described in docs/API.md (the thresholds of a result) and in
    GUIDE's table of MCP tools; both say that sources is optional and what its absence means, API.md the same of
    by_family"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    api = " ".join((root / "docs" / "API.md").read_text(encoding="utf-8").split())
    readme = " ".join((root / "docs/GUIDE.md").read_text(encoding="utf-8").split())
    assert ("Two keys are optional; `source` names the rules file the run read and is not the source of any one value; "
            "where a value comes from another level, `sources` or `override` names it") in api  # the later third version, section 3, part 1
    assert "`by_family` is present exactly when the rules of a family set a limit" in api
    assert "with the optional `sources`" in readme and "without it `source` applies to every value" in readme


SOFT_PAIRS = {"size": {"max_function_lines": 30, "warn_file_lines": 450,
                       "overrides": [{"pattern": "internal/gen/**", "max_function_lines": 50},
                                     {"pattern": "src/**", "warn_function_lines": 28}]},
              "languages": {"go": {"size": {"max_function_lines": 80, "warn_function_lines": 60,
                                            "max_file_lines": 400}},
                            "python": {"size": {"max_function_lines": 20}}}}


def test_rules_for_a_path_gives_exactly_what_the_check_of_the_file_uses(tmp_path):
    """RR2 (review findings 2 and 10): over every file of a project with the three pairs of a soft threshold against a
    limit of another level, rules_for(path) gives the five values the check reports, and a source only for a value
    it gives"""
    from headrace.config_keys import UNSET, row
    from headrace.languages import family_of_path

    def built_in(key, rel):  # the file's family's built-in value (design A), None where none is
        value = row(f"size.{key}").default_for(family_of_path(rel))
        return None if value is UNSET else value
    guard = _guard(tmp_path, SOFT_PAIRS)
    (tmp_path / "internal" / "gen" / "made.py").write_text("X = 1\n", encoding="utf-8")
    for rel in ("internal/gen/gen.go", "internal/svc/svc.go", "src/core.py", "web/app.js", "internal/gen/made.py"):
        effective, thresholds = guard.rules_for(rel), guard.check_file(rel).thresholds
        size = effective.rules.get("size") or {}
        # max_nesting: given and reported only where a nesting limit is in effect (answer 24, ruling N6)
        given = {key: size.get(key, built_in(key, rel)) for key in THRESHOLD_KEYS
                 if key != "max_nesting" or key in size}
        assert given == {key: thresholds[key] for key in THRESHOLD_KEYS if key in thresholds}, rel
        assert all(path.split(".", 1)[1] in (effective.rules.get(path.split(".")[0]) or {})
                   for path in effective.sources), rel
        if "sources" in thresholds:
            assert all(thresholds["sources"][key] == effective.sources.get(f"size.{key}", "built-in defaults")
                       for key in THRESHOLD_KEYS if key in thresholds), rel
