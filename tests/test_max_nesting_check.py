"""The nesting finding of size.max_nesting in a check (the designer's answer 24; design design-nesting-and-detection
section 1, tests 2 to 5, 10, 11 and the table of cases): type size, one per function over its limit, at the function's
line; depth N passes at limit N and N+1 gives the one finding; a nested named function is measured alone; the
baseline's subject is the nesting of the function with the depth as its measure; points under size.max_score."""
import pytest

from _nesting_shapes import FOR, IF, LANGUAGES, WHILE, build

from headrace import Headrace, tree_sitter_parser

MESSAGE = "function '{}' exceeds {} of nesting ({})"
SUGGESTION = "consider returning early, or moving the inner block into a function of its own"
PY_DEPTH_3 = "def f(x):\n    if x:\n        for i in x:\n            while i:\n                return i\n    return 0\n"
_TREE_SITTER_NAME = {"csharp": "c_sharp"}
_LANGUAGE_KEY = {"javascript": "javascript", "typescript": "typescript", "csharp": "csharp", "cpp": "cpp"}


def _levels(count):
    return f"{count} level" + ("" if count == 1 else "s")


def _project(tmp_path, rules, files):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text("layers: []\n" + rules, encoding="utf-8")
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _nesting(root, path):
    return [(v.message, v.line, v.severity, v.suggestion) for v in Headrace(str(root)).check_file(path).violations
            if v.type == "size" and "nesting" in v.message]


# ---------- test 2: Python, depth N passes at limit N ----------

def test_python_depth_n_passes_at_limit_n_and_n_plus_one_gives_one_finding(tmp_path):
    passing = _project(tmp_path / "a", "size:\n  max_nesting: 3\n", {"a.py": PY_DEPTH_3})
    assert _nesting(passing, "a.py") == []
    failing = _project(tmp_path / "b", "size:\n  max_nesting: 2\n", {"a.py": PY_DEPTH_3})
    assert _nesting(failing, "a.py") == [(MESSAGE.format("f", "2 levels", "3 levels"), 1, "warning", SUGGESTION)]


def test_one_level_is_worded_in_the_singular(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 1\n", {"a.py": PY_DEPTH_3})
    assert _nesting(root, "a.py")[0][0] == "function 'f' exceeds 1 level of nesting (3 levels)"


# ---------- test 4: a nested named function is measured alone ----------

def test_a_nested_named_function_is_measured_alone(tmp_path):
    code = ("def outer(x):\n    def inner(y):\n        if y:\n            for i in y:\n                if i:\n"
            "                    return i\n    return inner\n")
    root = _project(tmp_path, "size:\n  max_nesting: 2\n", {"a.py": code})
    assert [found[:2] for found in _nesting(root, "a.py")] == [(MESSAGE.format("inner", "2 levels", "3 levels"), 2)]


def test_comprehensions_conditional_expressions_and_lambdas_add_nothing(tmp_path):
    code = ("def f(xs):\n    if xs:\n        return [y for y in xs if y] + [(lambda v: v)(1 if xs else 2)]\n"
            "    return [x and x or 0 for x in (z for z in xs)]\n")
    root = _project(tmp_path, "size:\n  max_nesting: 1\n", {"a.py": code})
    assert _nesting(root, "a.py") == []


# ---------- test 3: the grammar languages and R ----------

def _grammar(language):
    pytest.importorskip("tree_sitter")
    supported = set(tree_sitter_parser.get_tree_sitter_parser().get_supported_languages())
    if _TREE_SITTER_NAME.get(language, language) not in supported:
        pytest.skip(f"the tree-sitter grammar for {language} is not installed")


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_each_grammar_language_gives_the_finding_at_its_limit(tmp_path, language):
    _grammar(language)
    name = LANGUAGES[language][0]
    code = build(language, (IF, FOR, WHILE, "call")) or build(language, (IF, IF, IF, "call"))
    rules = f"language: [{language}]\nsize:\n  max_nesting: {{}}\n"
    assert _nesting(_project(tmp_path / "a", rules.format(3), {name: code}), name) == []
    found = _nesting(_project(tmp_path / "b", rules.format(2), {name: code}), name)
    assert [message for message, *_ in found] == [MESSAGE.format("f", "2 levels", "3 levels")]


def test_r_counts_braced_bodies_only(tmp_path):
    code = ("f <- function(x) {\n  if (x) {\n    for (i in x) {\n      while (i) {\n        g()\n      }\n    }\n  }\n"
            "  if (x) for (i in x) while (i) g()\n}\n")
    rules = "language: [r]\nsize:\n  max_nesting: {}\n"
    assert _nesting(_project(tmp_path / "a", rules.format(3), {"R/a.R": code}), "R/a.R") == []
    found = _nesting(_project(tmp_path / "b", rules.format(2), {"R/a.R": code}), "R/a.R")
    assert [message for message, *_ in found] == [MESSAGE.format("f", "2 levels", "3 levels")]


def test_an_r_markdown_chunk_is_measured(tmp_path):
    code = ("---\ntitle: t\n---\n\n```{r}\nf <- function(x) {\n  if (x) {\n    if (x) {\n      g()\n    }\n  }\n}\n"
            "```\n")
    root = _project(tmp_path, "language: [r]\nsize:\n  max_nesting: 1\n", {"doc.Rmd": code})
    assert [message for message, *_ in _nesting(root, "doc.Rmd")] == [MESSAGE.format("f", "1 level", "2 levels")]


# ---------- the table of cases: two findings; points (test 11) ----------

def test_a_function_over_both_limits_gets_two_findings(tmp_path):
    code = PY_DEPTH_3.replace("    return 0\n", "    x = 1\n" * 10 + "    return 0\n")
    root = _project(tmp_path, "size:\n  max_nesting: 2\n  max_function_lines: 5\n", {"a.py": code})
    sizes = [v.message for v in Headrace(str(root)).check_file("a.py").violations if v.type == "size"]
    assert sizes == ["function 'f' exceeds 5 lines (16 lines)", MESSAGE.format("f", "2 levels", "3 levels")]


def _six_deep():
    return "".join(PY_DEPTH_3.replace("def f", f"def f{index}") for index in range(6))


def test_six_findings_at_warning_fail_the_file(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 2\n", {"a.py": _six_deep()})
    result = Headrace(str(root)).check_file("a.py")
    assert len([v for v in result.violations if "nesting" in v.message]) == 6
    assert result.score_points["size"] == 60 and not result.go_ahead


def test_size_max_score_caps_the_nesting_findings_with_the_length_findings(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 2\n  max_score: 20\n", {"a.py": _six_deep()})
    result = Headrace(str(root)).check_file("a.py")
    assert result.score_points["size"] == 20 and result.go_ahead


# ---------- test 10: the baseline and the exemption ----------

def test_the_subject_is_the_nesting_of_the_function_with_the_depth(tmp_path):
    from headrace.baseline import fingerprint
    root = _project(tmp_path, "size:\n  max_nesting: 2\n", {"a.py": PY_DEPTH_3})
    found = [v for v in Headrace(str(root)).check_file("a.py").violations if "nesting" in v.message]
    assert fingerprint(found[0]) == ("nesting of function 'f'", 3)


def test_known_at_three_worsened_at_four(tmp_path):
    from headrace.baseline import finding_entry, marks, render
    root = _project(tmp_path, "size:\n  max_nesting: 2\n", {"a.py": PY_DEPTH_3})
    guard = Headrace(str(root))
    guard._checker.baseline_enabled = False
    entries = [finding_entry(v, "a.py") for v in guard.check_file("a.py").violations]
    (root / ".headrace" / "baseline.json").write_text(render(entries, {}, "2026-11-29T00:00:00Z"), encoding="utf-8")
    result = Headrace(str(root)).check_file("a.py")
    assert [(marks(v), v.message) for v in result.violations if "nesting" in v.message] == [
        ({"baseline": "known"}, MESSAGE.format("f", "2 levels", "3 levels"))]
    deeper = PY_DEPTH_3.replace("                return i\n", "                if i:\n                    return i\n")
    (root / "a.py").write_text(deeper, encoding="utf-8")
    result = Headrace(str(root)).check_file("a.py")
    assert [(marks(v), v.message) for v in result.violations if "nesting" in v.message] == [
        ({"baseline": "worsened", "was": 3}, MESSAGE.format("f", "2 levels", "4 levels"))]


def test_an_exemption_of_size_covers_the_finding(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 2\nexemptions:\n  - {pattern: 'a.py', reason: r, checks: [size]}\n",
                    {"a.py": PY_DEPTH_3})
    assert _nesting(root, "a.py") == []
