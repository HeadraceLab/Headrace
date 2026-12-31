"""The source of a value set in a family file (step D2 of rules per language, ruling F6; design 0.3.3, section 6,
source strings), and the design's test 4: a family file and a languages section with the same content give the same
effective rules, with the same sources apart from the source's own name"""
import copy
import json
import sys

import yaml

from headrace import Headrace
from headrace.config_family import BY_FAMILY, family_source

GO = "package svc\n\nfunc Make() int {\n\treturn 1\n}\n"
FILES = {"pyproject.toml": "[project]\nname = 'p'\n", "src/core.py": "def f():\n    return 1\n",
         "src/test_core.py": "def test_f():\n    assert True\n", "internal/svc/svc.go": GO,
         "internal/gen/gen.go": GO.replace("svc", "gen"), "web/app_main.js": "function f() { return 1; }\n",
         "jv/A.java": "class A {\n  void a() {}\n}\n"}
LANGUAGES = "python,go,javascript,java"
FAMILY_RULES = {
    "go": {"size": {"max_function_lines": 40, "max_file_lines": 400, "severity": "error"},
           "naming": {"functions": "snake_case", "ignore": {"append": ["Make*"]}},
           "forbidden_patterns": {"custom": [{"id": "no-make", "regex": "Make", "severity": "error"}]}},
    "js": {"naming": {"files": "kebab-case"}, "duplication": {"enabled": False}},
    "python": {"size": {"warn_function_lines": 1}, "test_presence": {"severity": "error"}},
    # max_class_methods and unused_imports have no effect for jvm, so they are not read (R3-02); severity has one
    "jvm": {"size": {"max_class_methods": 9, "severity": "error"}, "unused_imports": {"enabled": True}},
}
SHARED = {"size": {"max_function_lines": 50,
                   "overrides": [{"pattern": "internal/gen/**", "max_function_lines": 100, "reason": "generated"}]},
          "naming": {"ignore": ["legacy_*"]}, "forbidden_patterns": {"custom": [{"id": "todo", "regex": "TODO"}]}}


def _project(root, shared, family=None, config_dir=".headrace"):
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    directory = root / config_dir
    directory.mkdir(parents=True, exist_ok=True)
    if shared is not None:
        (directory / "rules.yaml").write_text(yaml.safe_dump(shared, sort_keys=False), encoding="utf-8")
    for name, rules in (family or {}).items():
        (directory / f"rules.{name}.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return root


def _guard(root, config=None) -> Headrace:
    return Headrace(str(root), config, language=LANGUAGES, baseline=False)


def _as_file(value, family_names=FAMILY_RULES):
    """A value of the section run, its sources named as the file run names them"""
    text = json.dumps(value)
    for family in family_names:
        text = text.replace(f".headrace/rules.yaml: languages.{family}", f".headrace/rules.{family}.yaml")
    return json.loads(text)


def _plain(result):
    plain = json.loads(json.dumps(result, default=lambda value: getattr(value, "__dict__", str(value))))
    plain.pop("timestamp", None)
    return plain


def test_a_value_set_in_a_family_file_has_the_family_file_as_its_source(tmp_path):
    guard = _guard(_project(tmp_path, SHARED, {"go": FAMILY_RULES["go"]}))
    svc, gen = guard.rules_for("internal/svc/svc.go"), guard.rules_for("internal/gen/gen.go")
    assert svc.sources["size.max_function_lines"] == svc.sources["naming.functions"] == ".headrace/rules.go.yaml"
    assert gen.sources["size.max_function_lines"] == "size.overrides 'internal/gen/**'"
    assert svc.sources["naming.ignore"] == ".headrace/rules.go.yaml"
    assert guard.check_file("internal/svc/svc.go").thresholds["sources"] == {
        "max_file_lines": ".headrace/rules.go.yaml", "max_function_lines": ".headrace/rules.go.yaml",
        "max_class_methods": "built-in defaults", "warn_file_lines": "built-in defaults",
        "warn_function_lines": "built-in defaults", "range_percent": "built-in defaults"}


def test_one_function_names_a_family_s_source(tmp_path):
    shared = ".headrace/rules.yaml"
    section = _guard(_project(tmp_path / "a", {"languages": {"go": {"size": {"max_file_lines": 4}}}}))
    files = _guard(_project(tmp_path / "b", {}, {"go": {"size": {"max_file_lines": 4}}}))
    assert family_source(section.config, "go", shared) == ".headrace/rules.yaml: languages.go"
    assert family_source(files.config, "go", shared) == ".headrace/rules.go.yaml"
    none = _guard(_project(tmp_path / "c", None, {"go": {"size": {"max_file_lines": 4}}}))
    assert family_source(none.config, "go", "built-in defaults") == ".headrace/rules.go.yaml"


def _check(root, capsys, monkeypatch, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args])
    try:
        main()
    except SystemExit:
        pass
    out = capsys.readouterr().out
    # the Analysis line of step 5b follows the Thresholds lines where a file is read without tree-sitter (tests/test_core_analysis_mode.py)
    return json.loads(out) if "json" in args else "".join(line for line in out.splitlines(True)
                                                          if not line.startswith("Analysis:"))


def test_a_directory_s_family_entry_and_line_name_the_family_file(tmp_path, capsys, monkeypatch):
    root = _project(tmp_path, {"size": {"max_function_lines": 50}}, {"go": {"size": {"max_function_lines": 80}}})
    thresholds = _check(root, capsys, monkeypatch, ".", "--no-baseline", "--language", LANGUAGES, "--format",
                        "json")["thresholds"]
    assert thresholds[BY_FAMILY]["go"]["sources"]["max_function_lines"] == ".headrace/rules.go.yaml"
    assert thresholds["source"] == ".headrace/rules.yaml" and "sources" not in thresholds
    lines = _check(root, capsys, monkeypatch, ".", "--no-baseline", "--language", LANGUAGES).splitlines()
    assert [line for line in lines if line.startswith("Thresholds of go:")] == [
        "Thresholds of go: file 500 lines, function 80 lines, range 10 % (file, range: built-in defaults; function: "
        ".headrace/rules.go.yaml)"]


def test_a_family_file_beside_a_shared_file_outside_the_project_is_named_as_given(tmp_path):
    root = _project(tmp_path / "project", None)
    _project(tmp_path / "alt-root", {"size": {"max_file_lines": 300}}, {"go": {"size": {"max_file_lines": 9}}},
             config_dir="alt")
    shared = tmp_path / "alt-root" / "alt" / "rules.yaml"
    guard = _guard(root, str(shared))
    assert guard.check_file("internal/svc/svc.go").thresholds["sources"]["max_file_lines"] == str(
        tmp_path / "alt-root" / "alt" / "rules.go.yaml")


def test_a_family_file_and_a_section_with_the_same_content_give_the_same_effective_rules(tmp_path, capsys,
                                                                                         monkeypatch):
    """The design's test 4, every family of the project and every file: the same rules and the same sources apart
    from the source's name, in rules_for, in every file's thresholds and in the directory's result"""
    section_root = _project(tmp_path / "section", {**SHARED, "languages": copy.deepcopy(FAMILY_RULES)})
    file_root = _project(tmp_path / "file", SHARED, copy.deepcopy(FAMILY_RULES))
    section, files = _guard(section_root), _guard(file_root)
    for rel in FILES:
        if rel.endswith(".toml"):
            continue
        one, other = section.rules_for(rel), files.rules_for(rel)
        assert other.rules == one.rules, rel
        assert other.sources == _as_file(one.sources), rel
        assert {key: value for key, value in other.sources.items() if value.endswith(".yaml")
                and value != ".headrace/rules.yaml"}, rel  # some value of every file's family comes from its file
        assert _as_file(_plain(section.check_file(rel))) == _plain(files.check_file(rel)), rel
    args = (".", "--no-baseline", "--language", LANGUAGES, "--format", "json")
    by_section = _check(section_root, capsys, monkeypatch, *args)
    by_files = _check(file_root, capsys, monkeypatch, *args)
    for result in (by_section, by_files):
        result.pop("summary", None)
        result.pop("timing", None)
    assert _as_file(by_section) == by_files
