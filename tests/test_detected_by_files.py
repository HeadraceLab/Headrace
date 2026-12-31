"""The designer's answer 31 of 2026-11-27: scan.detect_by_files, the detection of a language by its own files (design
`design-nesting-and-detection-20261128.md` section 2, with the lead's rulings F1 to F7; F4: one source file is
evidence, there is no minimum). This file: the detection, the marks, the key's values and rules check. Its lines in rules check: test_config_lint_detection.py; the outputs
are in test_detected_by_files_outputs.py. Each test names the mutant it kills."""
import pytest

from headrace import Headrace
from headrace.cli_rules import lint_rules
from headrace.detected_languages import detect_languages
from headrace.gitignore import GitignoreIndex
from test_cli_init_families import _write

ON = "scan:\n  detect_by_files: true\n"
OFF = "scan:\n  detect_by_files: false\n"
GO3 = {f"tools/gen{i}.go": f"package main\n\nfunc Gen{i}() int {{ return {i} }}\n" for i in range(3)}
# The probe p1 of the design: pyproject.toml, a Python file, a Makefile, one .cpp and one .h, three Go files
P1 = {"pyproject.toml": "[project]\nname = 'x'\n", "app/a.py": "def load_items():\n    return 1\n",
      "Makefile": "all:\n\techo\n", "src/native/x.cpp": "int add(int a, int b) { return a + b; }\n",
      "src/native/x.h": "int add(int a, int b);\n", **GO3}
# The probe p2: two .js files and no marker
P2 = {"src/app.js": "function load_items() { return 1; }\nfunction saveItems() { return 2; }\n",
      "src/util.js": "function run_app() { return 1; }\n"}
SNAKE = "naming:\n  functions: snake_case\n"


def _rules(text: str) -> dict:
    return {".headrace/rules.yaml": text}


def _guard(tmp_path, *parts, **kwargs) -> Headrace:
    return Headrace(str(_write(tmp_path / "p", *parts)), **kwargs)


def _messages(root, **kwargs):
    return [f["message"] for f in lint_rules(root, **kwargs)]


# ---------- the key absent or false: the detection as today ----------

@pytest.mark.parametrize("project", [P1, P2], ids=["p1", "p2"])
def test_the_key_false_or_absent_detects_as_today(tmp_path, project):
    """Mutant: the key read as true by default, or false read as true"""
    absent = _guard(tmp_path / "a", project)
    off = _guard(tmp_path / "b", project, _rules(OFF))
    assert off.languages == absent.languages
    assert off._scanner.language_marks is None and absent._scanner.language_marks is None
    assert absent.languages == ("python",)


# ---------- the key true: another language by its own files ----------

def test_p1_detects_go_and_the_one_cpp_file(tmp_path):
    """F4: one source file is evidence, so p1's one .cpp is a project language as well as its three Go files; both are
    added after the confirmed ones in the detection order, marked detected. Mutants: a minimum of three files; the .h
    counted (it is no evidence, but changes nothing here); the order of the counts instead of the detection's"""
    guard = _guard(tmp_path, P1, _rules(ON))
    assert guard.languages == ("python", "cpp", "go")
    assert guard._scanner.language_marks == {"python": "named", "cpp": "detected", "go": "detected"}


@pytest.mark.parametrize("count, detected", [(0, False), (1, True), (2, True)])
def test_one_go_file_is_evidence(tmp_path, count, detected):
    """Mutant: a minimum (of three, or of two) files"""
    files = {f"tools/gen{i}.go": "package main\n" for i in range(count)}
    guard = _guard(tmp_path, {"pyproject.toml": "", "a.py": "x = 1\n"}, files, _rules(ON))
    assert ("go" in guard.languages) is detected


def test_python_and_js_files_are_never_added(tmp_path):
    """F3: their files are checked in every project. Mutant: every family with files is added"""
    guard = _guard(tmp_path, {"go.mod": "module m\n", "main.go": "package main\n", "a.py": "x = 1\n",
                              "b.js": "var x = 1;\n", "c.ts": "let y = 1;\n"}, _rules(ON))
    assert guard.languages == ("go",)
    assert guard._scanner.language_marks == {"go": "named"}


def test_headers_alone_are_no_evidence(tmp_path):
    """Sixteen .h files detect nothing. Mutant: the walk's C++ count (which holds .h) taken as the evidence"""
    headers = {f"include/h{i}.h": "int x;\n" for i in range(16)}
    guard = _guard(tmp_path, {"Package.swift": "// swift-tools-version:5.9\n", "Sources/A/a.swift": "let a = 1\n"},
                   headers, _rules(ON))
    assert guard.languages == ("swift",)


def test_three_cpp_files_are_and_a_header_beside_them_follows_the_h_rule(tmp_path):
    """Three .cpp files detect C++; the .h beside them, outside every C++ root, is left out with today's note.
    Mutant: the detected family gets a sub-project root at its files"""
    cpp = {f"native/c{i}.cpp": f"int c{i}() {{ return {i}; }}\n" for i in range(3)}
    root = _write(tmp_path / "p", {"pyproject.toml": "", "a.py": "x = 1\n"}, cpp, {"native/c.h": "int c0();\n"},
                  _rules(ON))
    guard = Headrace(str(root))
    assert guard.languages == ("python", "cpp") and guard.cpp_roots == ()
    assert guard.check_file("native/c1.cpp").skipped_checks == [] or "all checks" not in " ".join(
        guard.check_file("native/c1.cpp").skipped_checks)
    assert any(".h outside every C++ sub-project root" in note for note in guard.check_file("native/c.h").skipped_checks)


@pytest.mark.parametrize("place", ["vendored", "scope", "ignored", "deep", "skipped"])
def test_files_that_are_no_evidence(tmp_path, place):
    """A C++ file in a vendored directory, a file outside scope (a ! entry), an ignored file, a file below level 5 and
    one under a directory the scan skips are no evidence. Mutant: each exclusion dropped in turn"""
    rules, files = ON, {"pyproject.toml": "", "a.py": "x = 1\n"}
    if place == "vendored":
        files["third_party/lib/v.cpp"] = "int v() { return 1; }\n"
    elif place == "scope":
        rules += "scope:\n  - '**'\n  - '!tools/**'\n"
        files["tools/gen.go"] = "package main\n"
    elif place == "ignored":
        files.update({".gitignore": "gen/\n", "gen/g.go": "package main\n"})
    elif place == "deep":
        files["a/b/c/d/e/f/deep.go"] = "package main\n"
    else:
        files["node_modules/x/y.go"] = "package main\n"
    guard = _guard(tmp_path, files, _rules(rules))
    assert guard.languages == ("python",)


def test_a_file_at_level_five_is_evidence(tmp_path):
    """The bound of the walk: level 5 counts. Mutant: the evidence walk stops one level higher"""
    guard = _guard(tmp_path, {"pyproject.toml": "", "a/b/c/d/e/deep.go": "package main\n"}, _rules(ON))
    assert guard.languages == ("python", "go")


def test_a_spent_budget_detects_nothing_by_files(tmp_path):
    """The counts are not whole: no family is added, today's warning. Mutant: a spent walk's partial counts used"""
    root = _write(tmp_path / "p", P1, _rules(ON))
    found = detect_languages(root, gitignore=GitignoreIndex(root), budget=3, by_files=True)
    assert found.truncated and found.languages == ("python",)
    whole = detect_languages(root, gitignore=GitignoreIndex(root), by_files=True)
    assert whole.languages == ("python", "cpp", "go")


def test_a_marker_below_the_root_keeps_the_mark_named(tmp_path):
    """A family with a marker below the root and loose files elsewhere is named (a marker wins over files). Mutant: the
    key's mark overrides a marker's"""
    go = {"svc/go.mod": "module m\n", "svc/main.go": "package main\n", "tools/loose.go": "package main\n"}
    guard = _guard(tmp_path, {"pyproject.toml": "", "a.py": "x = 1\n"}, go, _rules(ON))
    assert guard.languages == ("python", "go")
    assert guard._scanner.language_marks == {"python": "named", "go": "named"}


# ---------- the primary of a project no marker decides ----------

def test_p2_takes_javascript_from_its_files_and_the_shared_naming_reaches_them(tmp_path):
    """F5. Mutant: the primary stays the last-line Python"""
    guard = _guard(tmp_path, P2, _rules(SNAKE + ON))
    assert guard.languages == ("javascript",)
    assert guard._scanner.language_marks == {"javascript": "detected"}
    names = [v.message for v in guard.check_file("src/app.js").violations if v.type == "naming"]
    assert names == ["function name 'saveItems' does not follow the naming convention"]


@pytest.mark.parametrize("files, primary", [
    ({"a.py": "x = 1\n", "b.go": "package main\n"}, "python"),          # a tie: Python
    ({"README.md": "x\n"}, "python"),                                    # no file at all: Python
    # Python has a file: the primary without the key stands (the lead's ruling H1), go is added
    ({"a.py": "x = 1\n", "b.go": "package main\n", "c.go": "package main\n"}, "python"),
    ({"a.js": "var a;\n", "b.ts": "let b;\n", "c.ts": "let c;\n"}, "typescript"),
    ({"a.js": "var a;\n", "b.js": "var b;\n", "c.ts": "let c;\n"}, "javascript"),
    ({"A.java": "class A {}\n", "B.java": "class B {}\n", "K.kt": "class K\n"}, "kotlin"),
    ({"A.java": "class A {}\n"}, "java"),
])
def test_the_primary_is_the_family_with_the_most_files(tmp_path, files, primary):
    """The family with the most files only where the last-line Python has no file (the lead's ruling H1). Mutants:
    Python loses a tie; JS/TS always javascript; JVM always java; the files decide beside a Python file"""
    guard = _guard(tmp_path, files, _rules(ON))
    assert guard.language == primary
    assert guard._scanner.language_marks[primary] == "detected"


def test_the_primary_by_files_keeps_the_other_families(tmp_path):
    """Mutant: the families beside the primary taken from the files are not added"""
    guard = _guard(tmp_path, {"a.go": "package main\n", "b.go": "package main\n", "c.rs": "fn c() {}\n"}, _rules(ON))
    assert guard.languages == ("go", "rust")
    assert guard._scanner.language_marks == {"go": "detected", "rust": "detected"}


def test_a_weak_cpp_step_and_r_scripts_are_marked_detected(tmp_path):
    """F1: the scan took them from the files. Mutant: every language of a detection marked named"""
    weak = _guard(tmp_path / "w", {"Makefile": "all:\n", "main.cpp": "int main() { return 0; }\n"}, _rules(ON))
    assert weak._scanner.language_marks == {"cpp": "detected"}
    named = _guard(tmp_path / "n", {"CMakeLists.txt": "", "main.cpp": "int main() { return 0; }\n"}, _rules(ON))
    assert named._scanner.language_marks == {"cpp": "named"}


# ---------- named languages: the exact set ----------

@pytest.mark.parametrize("way", ["key", "argument", "environment"])
def test_named_languages_stay_the_exact_set(tmp_path, monkeypatch, way):
    """F2. Mutant: the key adds to a named set"""
    rules = ON + ("language: python\n" if way == "key" else "")
    root = _write(tmp_path / "p", P1, _rules(rules))
    if way == "environment":
        monkeypatch.setenv("HEADRACE_LANGUAGE", "python")
        from headrace.config_infer import env_languages
        guard = Headrace(str(root), language=env_languages("python"))
    else:
        guard = Headrace(str(root), language="python" if way == "argument" else None)
    assert guard.languages == ("python",)
    assert guard._scanner.language_marks == {"python": "named"}


# ---------- the key's values ----------

WRONG = "scan.detect_by_files should be true or false, using the default value (false)"


@pytest.mark.parametrize("value", ['"true"', "1", "[true]"])
def test_a_wrong_value_is_a_refusal_and_detection_runs_as_off(tmp_path, value):
    """Mutant: a wrong value read as true, or no message. Its fallback, off, can detect fewer languages than meant, so
    it is a refusal of the rules file (design K1, line A1)"""
    root = _write(tmp_path / "p", P1, _rules(f"scan:\n  detect_by_files: {value}\n"))
    errors = [f["message"] for f in lint_rules(root) if f["level"] == "error"]
    assert len(errors) == 1 and "a mistake in it would loosen the gate" in errors[0] and \
        "(scan.detect_by_files at line " in errors[0], errors
    assert Headrace(str(root)).languages == ("python",)


def test_null_counts_as_not_written(tmp_path):
    root = _write(tmp_path / "p", P1, _rules("scan:\n  detect_by_files: null\n"))
    assert WRONG not in _messages(root) and Headrace(str(root)).languages == ("python",)


def test_the_key_in_family_rules_is_not_read_there(tmp_path):
    """The key decides the families: shared only (as scan.js_workspaces). Mutant: a family's scan section read"""
    root = _write(tmp_path / "p", P1, _rules("languages:\n  python:\n    scan:\n      detect_by_files: true\n"))
    assert Headrace(str(root)).languages == ("python",)
    assert any("scan" in m and "python" in m for m in _messages(root))


def test_a_spent_budget_marks_the_last_line_language_detected(tmp_path):
    """With the key on and the walk stopped, the last-line Python is still taken from the files (F1). Mutant: it is
    marked named"""
    root = _write(tmp_path / "p", P2, _rules(ON))
    found = detect_languages(root, gitignore=GitignoreIndex(root), budget=1, by_files=True)
    assert found.truncated and found.marks == {"python": "detected"}




def test_a_tie_without_python_files_goes_to_the_first_family_in_the_detection_order_as_config_md_says():
    """The second look at q31: with no Python file and two families of equal counts, the primary is the first of them
    in the detection order; CONFIG.md says so, and names the order (tests/test_choice_by_counts_tie_docs.py holds the
    order it names to the program, pair by pair)"""
    from pathlib import Path as _Path
    from headrace.detected_by_files import FAMILY_ORDER, Evidence
    first, second = [family for family in FAMILY_ORDER if family not in ("python", "js")][:2]
    for order in ((first, second), (second, first)):
        evidence = Evidence()
        for family in order:
            evidence._families[family] = 2
        assert evidence.most() == first
    config = (_Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert "the primary is the family with the most evidence files; at a tie, the first of them in this order: " \
           "Python, " in config
