"""The designer's answer of 2026-11-28, item 7: the primary language where no file of it exists, and the fallback.

(ii) A marker without files beside one other family: since Q12 of 2026-11-24 the project is a project of one family,
and the primary the reach of the shared file follows is that family (a repair): the composition of the rules of a
path, the shared test-file checker, the shared naming in effect and written by init, the loaders' levels, rules check
--families and enforcement_status's deviations all follow it. Several families left: as before (the detected primary).
(i) No marker (the detection's fallback to Python) stays; rules check gives one info line when the scan finds source
files of another family. Each test names the mutant it kills."""
import pytest

from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.cli_rules import lint_rules
from headrace.tools.enforcement_tools import EnforcementStatusTool
from test_cli_init_families import _init, _body, _write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)

GO_SNAKE = "package main\n\nfunc load_items() {}\n\nfunc LoadItems() {}\n"
RS_MIXED = "pub fn load_items() {}\n\npub fn loadItems() {}\n"
PYM = {"pyproject.toml": "[project]\nname = 'shell'\n"}
PKG = {"package.json": "{\"name\": \"shell\"}\n"}
GO_SUB = {"svc/go.mod": "module example.com/svc\n\ngo 1.21\n", "svc/items.go": GO_SNAKE}
RUST_SUB = {"core/Cargo.toml": "[package]\nname = \"core\"\nversion = \"0.1.0\"\n", "core/src/lib.rs": RS_MIXED}
SNAKE = {".headrace/rules.yaml": "naming:\n  functions: snake_case\n"}
# The trial of the measurement: two .js files without package.json (the detection falls back to Python)
JS_ONLY = {"src/app.js": "function load_items() { return 1; }\nfunction saveItems() { return 2; }\n",
           "src/util.js": "function run_app() { return 1; }\n"}
PY = {"app/main.py": "def load_items():\n    return 1\n"}
FALLBACK_LINE = ("no language marker: the primary language is taken as python; shared naming reaches python files "
                 "only; name the language in `language`")
MARKED = {"pyproject+go": (PYM, GO_SUB, "svc/items.go", "go"), "package.json+go": (PKG, GO_SUB, "svc/items.go", "go"),
          "package.json+rust": (PKG, RUST_SUB, "core/src/lib.rs", "rust")}


def _naming(guard, rel):
    return sorted(v.message for v in guard.check_file(rel).violations if v.type == "naming")


# ---------- (ii) the repair: the reach follows the one family with files ----------

@pytest.mark.parametrize("marker, family, rel, language", MARKED.values(), ids=list(MARKED))
def test_the_shared_naming_reaches_the_one_family_with_files(tmp_path, marker, family, rel, language):
    """Mutant: the reach follows the detected primary (the shared snake_case reaches no file)"""
    root = _write(tmp_path / "p", marker, family, SNAKE)
    guard = Headrace(str(root))
    assert guard.languages[1:] == (language,)  # the primary is the marker's, without a file
    other = "LoadItems" if language == "go" else "loadItems"
    assert _naming(guard, rel) == [f"function name '{other}' does not follow the naming convention"]
    assert guard.rules_for_language(language)["naming"]["functions"] == "snake_case"
    assert guard.rules_for(rel).sources["naming.functions"] == ".headrace/rules.yaml"


def test_several_families_left_keep_the_detected_primary(tmp_path):
    """Several families left after Q12 (no family is the primary's): as before, the reach follows the detected
    primary, so the shared naming reaches neither Go nor Rust. Mutant: the first family left takes the reach"""
    root = _write(tmp_path / "p", PYM, GO_SUB, RUST_SUB, {".headrace/rules.yaml": "naming:\n  functions: camelCase\n"})
    guard = Headrace(str(root))
    assert guard.languages == ("python", "go", "rust")
    assert _naming(guard, "svc/items.go") == ["function name 'load_items' does not follow the naming convention"]
    assert _naming(guard, "core/src/lib.rs") == ["function name 'loadItems' does not follow the naming convention"]


def test_a_primary_with_files_keeps_the_reach(tmp_path):
    """A Python project with a Go sub-project: the reach stays with python. Mutant: the reach moves whenever there is
    one other family"""
    root = _write(tmp_path / "p", PYM, PY, GO_SUB, SNAKE)
    guard = Headrace(str(root))
    assert _naming(guard, "svc/items.go") == ["function name 'load_items' does not follow the naming convention"]


def test_a_primary_whose_files_lie_below_the_detection_walk_keeps_the_reach(tmp_path):
    """The detection walk counts levels 0-5 only; the whole tree decides, as init reads it. Mutant: the walk's counts
    alone decide whether the primary has files"""
    deep = {"a/b/c/d/e/f/g/main.py": "def run():\n    return 1\n"}
    root = _write(tmp_path / "p", PYM, deep, GO_SUB, SNAKE)
    assert _naming(Headrace(str(root)), "svc/items.go") == [
        "function name 'load_items' does not follow the naming convention"]


def test_the_shared_test_file_patterns_reach_the_one_family_with_files(tmp_path):
    """test_presence.patterns (reach primary+py/js) find the Go test file the shared pattern names. Mutant: the shared
    test-file checker keeps the detected primary"""
    rules = {".headrace/rules.yaml": "test_presence:\n  severity: warning\n  patterns: [\"{stem}_check.go\"]\n"}
    root = _write(tmp_path / "p", PYM, GO_SUB, {"svc/items_check.go": "package main\n"}, rules)
    found = [v for v in Headrace(str(root)).check_file("svc/items.go").violations if v.type == "test_presence"]
    assert found == []


def test_the_shared_naming_in_effect_and_written_by_init_is_the_family_s(tmp_path, monkeypatch, capsys):
    """Without a rules file the shared naming in effect is that family's defaults, and init writes them (not the
    JavaScript defaults, which would now reach the Rust files). Mutant: the default naming keeps the detected primary"""
    root = _write(tmp_path / "p", PKG, RUST_SUB)
    guard = Headrace(str(root))
    assert _naming(guard, "core/src/lib.rs") == ["function name 'loadItems' does not follow the naming convention"]
    _init(monkeypatch, capsys, root, "--no-enforcement")
    written = _body(root / ".headrace" / "rules.yaml")["naming"]
    assert written == NamingChecker.default_naming("rust")
    assert _naming(Headrace(str(root)), "core/src/lib.rs") == [
        "function name 'loadItems' does not follow the naming convention"]


def test_init_infers_the_shared_naming_of_the_family_with_files(tmp_path, monkeypatch, capsys):
    """package.json without JavaScript beside a C++ library in snake_case: the shared file gets the C++ styles the code
    uses (init's inference for the shared file follows the reach). Mutant: the inference keeps the detected primary"""
    from test_cli_init_families import CPP
    root = _write(tmp_path / "p", PKG, CPP)
    assert Headrace(str(root)).languages == ("javascript", "cpp")
    _init(monkeypatch, capsys, root, "--no-enforcement")
    assert _body(root / ".headrace" / "rules.yaml")["naming"]["functions"] == "snake_case"


def test_rules_check_families_names_the_family_with_files(tmp_path):
    """The view's first line and the reach words name go. Mutant: the view keeps the detected primary"""
    root = _write(tmp_path / "p", PKG, GO_SUB, SNAKE)
    messages = [f["message"] for f in lint_rules(root, families=True)]
    assert ("primary family go: taken from the scan; a check started with --language or HEADRACE_LANGUAGE may take "
            "another") in messages
    assert ("go: naming.functions = snake_case (.headrace/rules.yaml; reach primary: the shared value reaches the files "
            "of go)") in messages
    assert any(m.startswith("family go (primary): ") for m in messages)


def test_a_wrong_family_value_is_a_refusal_and_the_shared_value_reaches_go(tmp_path):
    """A wrong naming value of the go family file was the loaders' example of a level that follows the reach (it fell
    back to the shared rules, which now reach go); a wrong style could check less, so it is a refusal of the family
    file (design K1, line A1). Without it, the shared rules reach go"""
    root = _write(tmp_path / "p", PYM, GO_SUB, SNAKE, {".headrace/rules.go.yaml": "naming:\n  functions: snakecase\n"})
    errors = [f["message"] for f in lint_rules(root) if f["level"] == "error"]
    assert len(errors) == 1 and errors[0].startswith(
        "rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.go.yaml (naming.functions "
        "at line 2 is 'snakecase'"), errors
    assert _naming(Headrace(str(_write(tmp_path / "q", PYM, GO_SUB, SNAKE))), "svc/items.go") == [
        "function name 'LoadItems' does not follow the naming convention"]


def test_enforcement_status_compares_the_shared_naming_with_the_family_s_style(tmp_path):
    """snake_case is Python's default but not Go's: with the reach on go it is a deviation. Mutant: the deviations
    compare with the detected primary's style"""
    root = _write(tmp_path / "p", PYM, GO_SUB, SNAKE)
    status = EnforcementStatusTool().execute_tool(Headrace(str(root)), {})
    assert {"key": "naming.functions", "source": ".headrace/rules.yaml", "value": "snake_case"} in status.get("deviations", [])


def test_a_named_primary_keeps_the_reach_as_on_main(tmp_path, monkeypatch, capsys):
    """The lead's ruling on question 1: a primary the project names (the language key here) is its own word and keeps
    the reach, as on main: python first, only Go files, so the shared snake_case reaches no Go file, the view says so,
    and init keeping the rules file infers nothing new for it. Mutant: a named set moves the reach like a marker"""
    rules = "language: [python, go]\nnaming:\n  functions: snake_case\n"
    root = _write(tmp_path / "p", GO_SUB, {".headrace/rules.yaml": rules})
    guard = Headrace(str(root))
    assert guard.reach_language == "python"
    assert _naming(guard, "svc/items.go") == ["function name 'load_items' does not follow the naming convention"]
    messages = [f["message"] for f in lint_rules(root, families=True)]
    assert ("primary family python: taken from the language key of .headrace/rules.yaml; a check started with --language "
            "or HEADRACE_LANGUAGE may take another") in messages
    assert ("go: naming.functions = MixedCaps (built-in defaults; reach primary: the shared value reaches the files of "
            "python)") in messages
    assert "deviations" not in EnforcementStatusTool().execute_tool(guard, {}) or {
        "key": "naming.functions", "source": ".headrace/rules.yaml", "value": "snake_case"} not in \
        EnforcementStatusTool().execute_tool(guard, {})["deviations"]
    assert Headrace(str(root), language="python,go").reach_language == "python"  # the argument alike


# ---------- (i) the fallback stays, with one info line ----------

def test_the_fallback_stays_and_rules_check_says_so_once(tmp_path):
    """The trial of the measurement: python, the shared snake_case does not reach the JS files, and rules check (plain
    and with --families) gives the line once, as an info. Mutant: no line"""
    root = _write(tmp_path / "p", JS_ONLY, SNAKE)
    guard = Headrace(str(root))
    assert guard.language == "python"
    assert _naming(guard, "src/util.js") == ["function name 'run_app' does not follow the naming convention"]
    for families in (False, True):
        found = [f for f in lint_rules(root, families=families) if f["message"] == FALLBACK_LINE]
        assert found == [{"level": "info", "message": FALLBACK_LINE, "file": None}]


@pytest.mark.parametrize("parts", [(JS_ONLY,), (PY, JS_ONLY)], ids=["no-rules-file", "python-and-js"])
def test_the_line_comes_whenever_the_fallback_meets_another_family(tmp_path, parts):
    root = _write(tmp_path / "p", *parts)
    assert [f["message"] for f in lint_rules(root)].count(FALLBACK_LINE) == 1


NO_LINE = {"package.json": (JS_ONLY, PKG, SNAKE), "language key": (JS_ONLY, {".headrace/rules.yaml": "language: python\n"}),
           "python only": (PY, SNAKE), "empty": ({"README.md": "x\n"},), "marker": (PYM, PY, JS_ONLY),
           "marked primary": (PYM, GO_SUB, SNAKE),
           "weak C++ step": ({"Makefile": "all:\n\ttrue\n", "native/run.cpp": "int run() { return 1; }\n",
                              "app/more.py": "def more():\n    return 2\n"}, PY, JS_ONLY)}


@pytest.mark.parametrize("parts", NO_LINE.values(), ids=list(NO_LINE))
def test_the_line_comes_only_for_a_project_in_that_state(tmp_path, parts):
    """Mutants: the line for every project whose primary is python; a weak C++ root step (a root Makefile with a C++
    source, which the Python files outweigh, so Python stays the primary) counts as no marker"""
    root = _write(tmp_path / "p", *parts)
    if "Makefile" in parts[0]:
        assert Headrace(str(root)).language == "python"
    assert FALLBACK_LINE not in [f["message"] for f in lint_rules(root)]


def test_with_package_json_the_shared_naming_reaches_the_js_files(tmp_path):
    root = _write(tmp_path / "p", JS_ONLY, PKG, SNAKE)
    guard = Headrace(str(root))
    assert guard.language == "javascript" and _naming(guard, "src/util.js") == []


def test_the_documents_say_it():
    """CONFIG.md: a project without a marker names its language, the line quoted as the program prints it, and the
    reach of a primary without files; the CHANGELOG announces the repair and the line"""
    from pathlib import Path
    from headrace.cli_rules_families import FALLBACK_LINE as PRINTED
    top = Path(__file__).resolve().parents[1]
    config, log = ((top / name).read_text(encoding="utf-8") for name in ("CONFIG.md", "docs/CHANGELOG.md"))
    assert PRINTED == FALLBACK_LINE
    assert "A project without a marker names its language, with this key or with the language's marker" in config
    assert config.count(f"``{FALLBACK_LINE} ``") == 1 and log.count(f"``{FALLBACK_LINE} ``") == 1
    assert "that family takes the project language's place" in config
    assert "The reach of the shared file now follows the one family with files" in log
