"""CONFIG.md, continued: the code behaviour, the facts behind the statements of the document.

Split out of tests/test_config_doc_accuracy.py, which checks the wording.
"""
import argparse
import logging
import re

import pytest

from _size_limits import FUNCTION, limit, over
from headrace import Headrace, cli, parse_isolation
from headrace import scanner as scanner_module
from headrace.checkers import base as base_module
from headrace.checkers.base import is_test_path
from headrace.checkers.dependency import DependencyChecker
from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import TestCoverageChecker
from headrace.config import ConfigManager, load_enforcement_config
from headrace.core import CoreChecker
from headrace.enforcement import EnforcementLayer
from headrace.scanner import ProjectScanner
from headrace.tree_sitter_parser import TSFileResult

from _config_doc_accuracy import DOC, _read, _project


# ---------- Code behavior: the facts behind the statements above ----------

VIEWS_REPOS = ("layers:\n"
               "  - {name: views, pattern: 'src/views/**', forbidden_dependencies: [repositories]}\n"
               "  - {name: repositories, pattern: 'src/repositories/**', forbidden_dependencies: []}\n")


def _dependency_messages(guard, rel):
    return [v.message for v in guard.check_file(rel).violations if v.type == "dependency"]


@pytest.mark.parametrize("rules, layered", [
    (None, True),                      # no rules file: the four built-in layers
    ("layers: foo\n", True),           # layers is not a list: also the four built-in layers
    ("layers:\n  name: x\n", True),    # a single layer written directly as a mapping: same
    ("naming: {}\n", False),           # layers omitted: no layers
    ("layers: null\n", False),         # value is null: treated as omitted
], ids=["no-file", "scalar", "mapping", "omitted", "null"])
def test_default_layers_also_apply_when_layers_is_not_a_list(tmp_path, rules, layered):
    """M02: the four built-in default layers are used when there is no rules file, the whole file falls back, or the
    layers section is not a list"""
    files = {"pyproject.toml": "", "src/repositories/user_repo.py": "def get_user():\n    return 1\n",
             "src/views/page.py": "from src.repositories.user_repo import get_user\n"}
    if rules is not None:
        files[".headrace/rules.yaml"] = rules
    guard = Headrace(str(_project(tmp_path, files)))
    names = [layer["name"] for layer in guard.dep_checker.layers]
    assert names == (["views", "services", "repositories", "models"] if layered else [])
    assert bool(_dependency_messages(guard, "src/views/page.py")) is layered


ENFORCEMENT_SECTION = ("enforcement:\n"
                       "  enabled: false\n"
                       "  rules:\n"
                       "    - {name: strict, check_type: pre-write, threshold: 10}\n"
                       "  ignore_patterns: ['*.py']\n")


def test_explicit_rules_file_is_not_an_enforcement_source(tmp_path, monkeypatch):
    """M03, L25: the enforcement section of a rules file given with check --config, HEADRACE_CONFIG or
    Headrace(config_path=...) has no effect; the only sources are the project's .headrace/enforcement.json, then the
    project's .headrace/rules.yaml.
    (The command-line check passes --config unchanged to Headrace(config_path=...); the MCP server reads HEADRACE_CONFIG
    through create_guard_from_env.)"""
    from headrace.mcp_server import create_guard_from_env
    root = _project(tmp_path / "proj", {"pyproject.toml": "", "src/app.py": "x = 1\n"})
    other = _project(tmp_path, {"other.yaml": ENFORCEMENT_SECTION}) / "other.yaml"
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.setenv("HEADRACE_CONFIG", str(other))
    default_rules = [(r.name, r.threshold) for r in EnforcementLayer.DEFAULT_RULES]
    for guard in (Headrace(str(root), config_path=str(other)), create_guard_from_env()):
        assert guard.go_ahead_threshold == 60
        assert guard.check_file("src/app.py").violations, "ignore_patterns has no effect; src/app.py is checked as usual"
        layer = EnforcementLayer(str(root), guard=guard)
        assert [(r.name, r.threshold) for r in layer.rules] == default_rules
        assert layer.enabled is True
    _project(root, {".headrace/rules.yaml": "enforcement:\n  rules:\n    - {name: s, check_type: pre-write, threshold: 20}\n"})
    guard = Headrace(str(root), config_path=str(other))
    assert guard.go_ahead_threshold == 20
    assert [r.threshold for r in EnforcementLayer(str(root), guard=guard).rules] == [20]


def test_enforcement_json_holds_the_enabled_switch(tmp_path):
    """L01: enforcement.json also holds the enforcement layer switch enforcement.enabled"""
    _project(tmp_path, {".headrace/enforcement.json": '{"enforcement": {"enabled": false}}'})
    assert load_enforcement_config(tmp_path / ".headrace" / "enforcement.json")["enabled"] is False
    assert EnforcementLayer(str(tmp_path)).enabled is False


def test_only_check_and_rules_take_a_config_option():
    """L03: on the command line, check has --config, and so does rules check, which lints the same rules file"""
    sub = next(a for a in cli.create_parser()._actions if isinstance(a, argparse._SubParsersAction))
    assert [name for name, parser in sub.choices.items()
            if any("--config" in action.option_strings for action in parser._actions)] == ["check", "rules"]


def test_no_rules_file_is_generated(tmp_path):
    """L04: without a rules file, no rules file is generated; the scan cache is still written to .headrace/cache/, so the
    document must not say that no file is generated"""
    root = _project(tmp_path, {"pyproject.toml": "", "src/views/user_view.py": "x = 1\n"})
    Headrace(str(root)).check_file("src/views/user_view.py")
    assert not (root / ".headrace" / "rules.yaml").exists()
    assert (root / ".headrace" / "cache").is_dir()


@pytest.mark.parametrize("text, warns", [
    ("", False),
    ("# comment only\n", False),
    ("layers: null\nnaming: null\nsize: null\nduplication: null\ntest_presence: null\n", False),
    ("layers: 5\n", True),
], ids=["empty", "comment", "null-sections", "wrong-type"])
def test_empty_file_and_null_sections_do_not_warn(tmp_path, caplog, text, warns):
    """L05: an empty file and sections whose value is null are handled per the table without a warning; other problems
    warn as usual"""
    _project(tmp_path, {".headrace/rules.yaml": text})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).config
    assert bool(caplog.records) is warns


def test_invalid_values_drop_only_that_key(tmp_path):
    """L06: an invalid value of a key that tightens (not only a wrong type) drops only that key; in a naming.ignore list
    only the items that are not strings are dropped (a key that loosens is a refusal: design K1, line A1)"""
    root = _project(tmp_path, {"pyproject.toml": "", ".headrace/rules.yaml": (
        "naming:\n  ignore: [1, 'getUser*']\nsize:\n  max_file_lines: 400\nduplication:\n  enabled: maybe\n")})
    guard = Headrace(str(root))
    assert guard.naming_checker.ignore == ["getUser*"]
    assert guard.size_checker.max_file_lines == 400
    assert guard.dup_checker.enabled is True


def test_unmatched_layer_warning_follows_first_match(tmp_path, caplog):
    """L07: a file belongs only to the first matching layer in configuration order; a later layer that is completely
    shadowed also warns"""
    root = _project(tmp_path, {"pyproject.toml": "", "src/api/handler.py": "x = 1\n", ".headrace/rules.yaml": (
        "layers:\n  - {name: app, pattern: 'src/**'}\n  - {name: api, pattern: 'src/api/**'}\n")})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(root)).check_file("src/api/handler.py")
    warned = [r.getMessage() for r in caplog.records if "matches none of the scanned files" in r.getMessage()]
    assert len(warned) == 1 and "'api'" in warned[0], warned
    assert base_module.glob_match("src/api/**", "src/api/handler.py"), "the api pattern itself matches this file"


@pytest.mark.parametrize("pattern, layered", [
    ("src/api, src/web", True), (["src/api", "src/web"], True), (["src/api, src/web"], False),
], ids=["string", "list", "comma-in-list-item"])
def test_commas_split_only_a_single_string(pattern, layered):
    """L09: a single string is split on commas; in a list each item is one pattern, and commas inside an item are not
    split"""
    checker = DependencyChecker([{"name": "edge", "pattern": pattern}])
    assert [checker.layer_of(p) == "edge" for p in ("src/api/a.py", "src/web/b.py")] == [layered, layered]


def test_relative_imports_of_missing_files_still_get_a_layer(tmp_path):
    """L11: a relative import that resolves to no file gets candidate paths formed from the importing file's directory,
    and a layer from them"""
    root = _project(tmp_path, {"pyproject.toml": "", ".headrace/rules.yaml": VIEWS_REPOS,
                               "src/repositories/user_repo.py": "x = 1\n",
                               "src/views/a.py": "from ..repositories import missing_mod\n",
                               "src/views/b.js": "import m from '../repositories/missing.js';\n"})
    guard = Headrace(str(root))
    assert _dependency_messages(guard, "src/views/a.py") == [
        "dependency from the 'views' layer on the 'repositories' layer is forbidden (from ..repositories import missing_mod)"]
    assert _dependency_messages(guard, "src/views/b.js") == [
        "dependency from the 'views' layer on the 'repositories' layer is forbidden (../repositories/missing.js)"]


JSON_LAYERS = ("layers:\n"
               "  - {name: views, pattern: 'views/**', forbidden_dependencies: [jsonl]}\n"
               "  - {name: jsonl, pattern: 'json/**', forbidden_dependencies: []}\n")


def test_bare_js_module_names_matching_project_directories_get_a_layer(tmp_path):
    """L12: the standard library rule applies to Python imports; a bare JS/TS module name that matches a top-level
    project directory gets a layer as usual"""
    root = _project(tmp_path, {"package.json": "{}", ".headrace/rules.yaml": JSON_LAYERS,
                               "json/index.js": "export const b = 1;\n", "views/a.js": "import j from 'json';\n"})
    assert _dependency_messages(Headrace(str(root)), "views/a.js") == ["dependency from the 'views' layer on the 'jsonl' layer is forbidden (json)"]


def test_python_standard_library_imports_are_not_project_files(tmp_path):
    """L12: a Python import whose top-level name belongs to the standard library is not resolved to a project file,
    even when the project has a top-level directory with the same name"""
    root = _project(tmp_path, {"pyproject.toml": "", ".headrace/rules.yaml": JSON_LAYERS,
                               "json/helpers.py": "x = 1\n", "views/b.py": "import json\n"})
    assert _dependency_messages(Headrace(str(root)), "views/b.py") == []


@pytest.mark.parametrize("statement, reported", [
    ("import repositories", True),                  # top-level name matches a directory under src/: the project's own code
    ("import src.repositories.user_repo", True),
    ("import thirdparty.repositories", False),      # a module in a third-party package named like a layer
    ("from thirdparty import repositories", False),
    ("import repositories_v2.x", False),            # a directory named repositories_v2
    ("import src.repositories_v2.x", False),
])
def test_layer_of_imports_named_like_a_layer(tmp_path, statement, reported):
    """M06: a third-party module with a layer's name gets no layer; an import whose top-level name matches a directory at
    the project root or under src/ is the project's own code"""
    root = _project(tmp_path, {"pyproject.toml": "", ".headrace/rules.yaml": VIEWS_REPOS,
                               "src/repositories/user_repo.py": "x = 1\n", "src/views/a.py": statement + "\n"})
    assert bool(_dependency_messages(Headrace(str(root)), "src/views/a.py")) is reported


def test_dunder_exemption_covers_python_functions_and_constants():
    """M07: Python dunder function names and constant names are not checked; Python class names and JS/TS function and
    class names are checked as usual"""
    python = NamingChecker({}, "python")
    assert python.check("def __foo__():\n    pass\n__version__ = '1'\n", "src/a.py") == []
    assert [v.message for v in python.check("class __Meta__:\n    pass\n", "src/a.py")] == ["class name '__Meta__' does not follow the naming convention"]
    js = NamingChecker({}, "javascript")
    assert [v.message for v in js.check("function __init__() {}\nclass __Meta__ {}\n", "src/a.js")] == [
        "function name '__init__' does not follow the naming convention", "class name '__Meta__' does not follow the naming convention"]


@pytest.mark.parametrize("code, constant", [
    ("bad = 1\n", True),
    ("bad = 1\nwhile False:\n    bad = 2\n", False),
    ("bad = 1\nif True:\n    bad = 2\n", False),
    ("bad = 1\nbad += 1\n", False),
], ids=["once", "while", "if", "augmented"])
def test_module_level_reassignments_count(code, constant):
    """L14: assignments in a module-level while also count; a reassigned name is not checked as a constant"""
    messages = [v.message for v in NamingChecker({}, "python").check(code, "")]
    assert ("constant name 'bad' does not follow the naming convention" in messages) is constant


@pytest.mark.parametrize("path, reported", [
    ("src/good_name.py.", False), ("src/good_name.py ", False), ("src/good_name.py::$DATA", False),
    ("src/BadName.py::$DATA", True), ("src/good.name.py", True),
])
def test_windows_file_name_forms_are_judged_on_every_platform(path, reported):
    """H01: on every platform (whether or not this machine runs Windows), the file name is judged with trailing dots,
    spaces and ::$DATA removed"""
    messages = [v.message for v in NamingChecker({}, "python").check("", path)]
    assert any(m.startswith("file name ") for m in messages) is reported


def _long_body(indent, count=over("python", FUNCTION) - 2):  # a function past the range of Python's limit (design A)
    return "\n".join(f"{indent}v{i} = {i}" for i in range(count))


def test_long_function_suggestions_are_made_file_by_file(tmp_path):
    """M08: every file's functions are judged on their own, as check_file judges them, so the long process() in b.py is
    listed although a.py sorts first; methods are also counted by name"""
    root = _project(tmp_path, {
        "pyproject.toml": "",
        "a.py": "def process():\n    return 1\n",
        "b.py": "def process():\n" + _long_body("    ") + "\n    return 0\n",
        "c.py": "class K:\n    def run(self):\n" + _long_body("        ") + "\n        return 0\n",  # a method as long
    })
    guard = Headrace(str(root))
    found = [(s["function"], s["file"], s["lines"]) for s in guard.suggest_refactoring() if s["type"] == "large_function"]
    n = over("python", FUNCTION)
    assert found == [("process", "b.py", n), ("run", "c.py", n)]
    assert [v.message for v in guard.check_file("b.py").violations if v.type == "size"] == [
        f"function 'process' exceeds {limit('python', FUNCTION)} lines ({n} lines)"]


class _FakeTreeSitter:
    """Recognizes a 61-line big, which tells apart a line count from tree-sitter and a count of 0"""

    def is_available(self):
        return True

    def supports_file(self, path):
        return True

    def parse_file(self, path, content):
        return TSFileResult(path=path, language="javascript", functions=[{"name": "big", "line": 1, "length": 61}])


def test_js_function_lines_follow_the_default_tree_sitter_limit(tmp_path, monkeypatch):
    """M08: JS/TS function line counts come from tree-sitter only when the UTF-8 encoded file is within the limit
    (default 256 KB); in larger files they are all 0"""
    monkeypatch.delenv(scanner_module.TREE_SITTER_MAX_KB_ENV, raising=False)
    assert scanner_module.tree_sitter_max_bytes() == 256 * 1024
    code = "function big() {\n  return 1;\n}\n"
    _project(tmp_path, {"small.js": code, "large.js": code + "//" + "x" * (256 * 1024 + 100) + "\n"})
    scanner = ProjectScanner(tmp_path, "javascript", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = _FakeTreeSitter(), True
    lines = {entry["path"]: entry["function_lines"] for entry in scanner.scan()["files"]}
    assert lines == {"large.js": {"big": 0}, "small.js": {"big": 61}}


JS_PAIR = {"web/x.js": "function shared() {}\nfunction outer() {\n  function inner() {}\n}\n",
           "web/y.ts": "export function shared() {}\nexport function inner() {}\n"}


@pytest.mark.parametrize("marker", ["pyproject.toml", "package.json"], ids=["python", "js"])
def test_duplicates_are_found_among_files_of_the_same_language_family(tmp_path, marker):
    """M09, M12: the files compared come from the scan results, which hold the Python and JS/TS files of every project, so
    JS/TS duplicates are found in a Python project too; nested JS/TS functions take part"""
    root = _project(tmp_path, {marker: "{}" if marker == "package.json" else "", **JS_PAIR})
    guard = Headrace(str(root))
    found = {path: sorted(v.message for v in guard.check_file(path).violations if v.type == "duplication")
             for path in JS_PAIR}
    expected = {"web/x.js": ["function name 'inner' is already defined in other files: web/y.ts", "function name 'shared' is already defined in other files: web/y.ts"],
                "web/y.ts": ["function name 'inner' is already defined in other files: web/x.js", "function name 'shared' is already defined in other files: web/x.js"]}
    assert found == expected


@pytest.mark.parametrize("path, expected", [
    ("tests/x.py", True), ("a/Spec/x.py", True), ("test_foo.py", True), ("foo_test.py", True), ("conftest.py", True),
    ("Button.test.tsx", True), ("a.spec.js", True), ("foo.test.pyw", True),
    ("foo.test.py", False), ("foo.spec.py", False), ("x/foo.test.py", False),
])
def test_test_file_names(path, expected):
    """M10: *.test.<extension> and *.spec.<extension> count as test files only when the extension is not .py"""
    assert is_test_path(path) is expected


def test_test_file_stem_drops_only_the_last_extension():
    """M11: the stem of the matching test file name is everything before the last extension; in the file name rules of
    section 3, the JS/TS stem is everything before the first dot"""
    names = TestCoverageChecker.expected_test_names("Button.stories.tsx")
    assert "Button.stories.test.tsx" in names and "Button.test.tsx" not in names
    # the file name rules compare user-card (kebab-case); comparing user-card.stories would not conform
    assert NamingChecker({"files": "kebab-case"}, "javascript").check("", "src/user-card.stories.tsx") == []


SINGLE_NAME_REASON = ("code too complex: the name in the import statement is estimated, in the worst case, to take N MB of "
                      "memory, not below the built-in budget of 1 MB")
FILE_TOTAL_REASON = ("code too complex: the names in the import statements are estimated, in the worst case, to take N MB "
                     "of memory in total, not below the built-in budget of 16 MB")


@pytest.mark.parametrize("source, reason", [
    ("import " + ".".join(["a"] * 201) + "\n", SINGLE_NAME_REASON),                  # one name of about 1.2 MB
    ("import " + ", ".join(f"m{i}.x.x" for i in range(2400)) + "\n", FILE_TOTAL_REASON),  # more than 16 MB in total
], ids=["single-name", "file-total"])
def test_import_budget_reasons_are_quoted_verbatim(source, reason, monkeypatch):
    """L18: the reasons for both budget rejections match the text quoted in the document. Only the estimate runs; the
    source is not parsed"""
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "suspicious")
    monkeypatch.setenv("HEADRACE_PARSE_MEMORY_MB", "1024")
    monkeypatch.setattr(parse_isolation, "trial_parse", lambda *a, **k: None)
    with pytest.raises(parse_isolation.TooComplex) as exc:
        parse_isolation.guard(source)
    assert re.fullmatch(re.escape(reason).replace("N", r"\d+"), str(exc.value)), str(exc.value)
    assert reason in _read(), f"{DOC} is missing {reason!r}"


def test_generated_file_note_kinds():
    """L19: the suggestions for syntax and encoding, import names that are too long, import name estimates over a budget
    and unexpected exits of the parse thread do not carry the "generated files can be exempted" sentence; the suggestion
    for import name estimates over a budget says "exempt this file" instead"""
    without = {kind for kind, advice in base_module._ADVICE.items() if base_module._IGNORE_GENERATED not in advice}
    assert without == {"syntax", "long_name", "heavy_name", "heavy_file", "thread_died"}
    assert "exempt this file with enforcement.ignore_patterns" in base_module._ADVICE["heavy_name"]


PATHS = ("migrations/x.py", "migrations/sub/x.py", "a/migrations/x.py", "a/migrations/sub/x.py")


@pytest.mark.parametrize("pattern, exempt", [
    ("migrations/*", {"migrations/x.py"}),
    ("**/migrations/*", {"migrations/x.py", "a/migrations/x.py"}),
    ("**/migrations/**", set(PATHS)),
])
def test_migrations_examples(tmp_path, pattern, exempt):
    """L21: migrations/* covers only the files directly inside the migrations directory at the root; **/migrations/**
    includes subdirectories"""
    checker = CoreChecker(tmp_path, "python", {}, ignore_patterns=[pattern], gitignore=None)
    assert {path for path in PATHS if checker._should_ignore(path)} == exempt


def test_negation_in_file_name_patterns(tmp_path):
    """L22: in a pattern without /, [!...] means negation both when matching the path and when matching the file name"""
    checker = CoreChecker(tmp_path, "python", {}, ignore_patterns=["[!t]*.py"], gitignore=None)
    assert {path: checker._should_ignore(path) for path in ("app.py", "sub/app.py", "test_r.py", "sub/test_a.py")} == {
        "app.py": True, "sub/app.py": True, "test_r.py": False, "sub/test_a.py": False}


@pytest.mark.parametrize("value, patterns, warns", [
    ("null", [], False), ("5", [], True), ('[" a ", "", 3, "b"]', ["a", "b"], False), ('"x, y"', ["x", "y"], False),
], ids=["null", "number", "list", "string"])
def test_ignore_patterns_values(tmp_path, caplog, value, patterns, warns):
    """L23: ignore_patterns set to null is the same as omitting it, with no warning; other types are ignored with a
    warning"""
    _project(tmp_path, {".headrace/enforcement.json": '{"enforcement": {"ignore_patterns": %s}}' % value})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert load_enforcement_config(tmp_path / ".headrace" / "enforcement.json")["ignore_patterns"] == patterns
    assert bool(caplog.records) is warns


def test_exempt_file_that_does_not_exist_is_still_a_file_error(tmp_path):
    """L24: an exempt file passes as usual; a file to be checked that does not exist still gets a file violation (risk
    score 100)"""
    root = _project(tmp_path, {"pyproject.toml": "", "sub/test_ok.py": "x = 1\n",
                               ".headrace/enforcement.json": '{"enforcement": {"ignore_patterns": ["test_*.py"]}}'})
    guard = Headrace(str(root))
    exempt = guard.check_file("sub/test_ok.py")
    assert (exempt.go_ahead, exempt.risk_score, exempt.violations) == (True, 0, [])
    missing = guard.check_file("sub/test_missing.py")
    assert (missing.go_ahead, missing.risk_score) == (False, 100)
    assert [(v.type, v.message) for v in missing.violations] == [("file", "file does not exist: sub/test_missing.py")]


@pytest.mark.parametrize("rules", ['{"name": "solo", "check_type": "pre-write", "threshold": 20}', '"strict"', "null"],
                         ids=["mapping", "string", "null"])
def test_rules_that_are_not_a_list_fall_back_to_default_rules(tmp_path, rules):
    """X12: when enforcement.rules itself is not a list it counts as omitted: the default rules are used and the pass
    threshold is 60"""
    _project(tmp_path, {".headrace/enforcement.json": '{"enforcement": {"rules": %s}}' % rules})
    layer = EnforcementLayer(str(tmp_path))
    assert [(r.name, r.threshold) for r in layer.rules] == [(r.name, r.threshold) for r in EnforcementLayer.DEFAULT_RULES]
    assert ConfigManager(tmp_path).get_go_ahead_threshold() == 60


def test_changelog_windows_spelling_sentence_is_unambiguous():
    """Same kind as H01: "on Windows, forms that refer to the same file" reads as if the check ran only on Windows;
    the implementation does not depend on the platform."""
    from pathlib import Path as _Path
    text = (_Path(__file__).resolve().parents[1] / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert not re.search(r"on Windows,? (?:forms|spellings) that (?:refer|point) to the same file", text, re.I)
    assert not re.search(r"(?:forms|spellings) that (?:refer|point) to the same file on Windows", text, re.I)
    assert "that Windows treats as the same file" in text
