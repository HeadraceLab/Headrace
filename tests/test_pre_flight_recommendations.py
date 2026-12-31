"""pre_flight_check's recommendations come from the violations (end-to-end campaign 1, P-010): each violation's own
suggestion, once, after the parse-failure advice and the line that asks to fix the violations of a file that does not
pass; "consider adding tests" only when the test-file check reported a missing test. Code that passes at low risk
still gets none.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
from pathlib import Path

from headrace import Headrace
from headrace.tools.check_tools import PreFlightCheckTool

import _changelog

FIX_ALL = "fix all error-level and warning-level violations before committing"
ADD_TESTS = "consider adding tests"
DECOUPLE = "consider decoupling through an interface or dependency injection"
RULES = ("layers:\n  - name: presentation\n    pattern: 'src/shop/views/**'\n    forbidden_dependencies: [repositories]\n"
         "  - name: services\n    pattern: 'src/shop/services/**'\n"
         "  - name: repositories\n    pattern: 'src/shop/repositories/**'\n")
FILES = {
    "pyproject.toml": "[project]\nname = 'shop'\n",
    ".headrace/rules.yaml": RULES,
    "src/shop/__init__.py": "",
    "src/shop/views/__init__.py": "",
    "src/shop/views/catalog_view.py": "def render_catalog():\n    return ''\n",
    "src/shop/services/__init__.py": "",
    "src/shop/services/catalog_service.py": "def list_items():\n    return []\n",
    "src/shop/repositories/__init__.py": "",
    "src/shop/repositories/item_repository.py": "def fetch_items():\n    return []\n",
    "tests/test_catalog_view.py": "def test_render():\n    assert True\n",
}
SHORTCUT = ("from shop.repositories.item_repository import fetch_items\n\n\ndef render_catalog():\n"
            "    return fetch_items()\n")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _gate(root: Path, path: str, code: str):
    return PreFlightCheckTool().execute(Headrace(str(root)), {"file_path": path, "code": code})


def test_a_layer_violation_in_a_tested_file_gets_its_own_suggestion(tmp_path):
    """P-010's M2: the view has its test, so the recommendations are the fix line and the violation's suggestion,
    without "consider adding tests". Mutant: "consider adding tests" for every result that is not low risk"""
    result = _gate(_write(tmp_path, FILES), "src/shop/views/catalog_view.py", SHORTCUT)
    assert result["go_ahead"] is False
    assert result["recommendations"] == [FIX_ALL, DECOUPLE]


def test_a_missing_test_adds_the_test_line(tmp_path):
    """The same view without its test: the test-file check reports it, so its suggestion and "consider adding tests"
    follow. Mutant: the test line left out"""
    files = {key: value for key, value in FILES.items() if key != "tests/test_catalog_view.py"}
    result = _gate(_write(tmp_path, files), "src/shop/views/catalog_view.py", SHORTCUT)
    assert result["recommendations"] == [FIX_ALL, DECOUPLE, "consider adding a test file (for example "
                                         "test_catalog_view.py), or name the project's test files in "
                                         "test_presence.patterns", ADD_TESTS]


def test_each_suggestion_is_given_once(tmp_path):
    """Two imports of the forbidden layer give two violations with one suggestion: it is listed once. Mutant: the
    suggestions not de-duplicated"""
    code = ("from shop.repositories.item_repository import fetch_items\nimport shop.repositories.item_repository\n\n\n"
            "def render_catalog():\n    return fetch_items()\n")
    result = _gate(_write(tmp_path, FILES), "src/shop/views/catalog_view.py", code)
    assert len([v for v in result["violations"] if v["type"] == "dependency"]) == 2
    assert result["recommendations"] == [FIX_ALL, DECOUPLE]


def test_passing_code_at_low_risk_gets_none(tmp_path):
    """A clean view with an info-level missing test passes at low risk: no recommendation, as before. Mutant: the
    suggestions listed whatever the risk"""
    files = {key: value for key, value in FILES.items() if key != "tests/test_catalog_view.py"}
    result = _gate(_write(tmp_path, files), "src/shop/views/catalog_view.py", "def render_catalog():\n    return ''\n")
    assert result["go_ahead"] is True and result["risk_level"] == "low"
    assert result["violations"] and result["recommendations"] == []


def _long_functions(count: int) -> str:
    """count functions of 82 lines each, past the range of Python's 70-line limit, with bodies of different shapes (no duplicate)"""
    return "\n\n".join(f"def step_{n}():\n" + "".join(f"    value_{i} = {i} {'+-*%'[n]} {n}\n" for i in range(80))
                       + "    return value_0\n" for n in range(count))


def test_passing_code_at_medium_risk_gets_its_suggestions(tmp_path):
    """Final check K5: a service with three over-long functions passes at medium risk with warnings alone. With its
    test file it gets its violations' own suggestion and no "consider adding tests"; without it, the test-file
    suggestion and "consider adding tests" follow, as 79fd735a gave it "consider adding tests". Mutant C15:
    `if level != "low" or not result.go_ahead:` changed to `if not result.go_ahead:`"""
    files = {**FILES, "tests/test_big_service.py": "def test_big():\n    assert True\n"}
    result = _gate(_write(tmp_path / "tested", files), "src/shop/services/big_service.py", _long_functions(3))
    assert (result["go_ahead"], result["risk_level"]) == (True, "medium")
    assert {v["type"] for v in result["violations"]} == {"size"}
    advice = "look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"
    assert result["recommendations"] == [advice]
    result = _gate(_write(tmp_path / "untested", FILES), "src/shop/services/big_service.py", _long_functions(3))
    assert (result["go_ahead"], result["risk_level"]) == (True, "medium")
    assert result["recommendations"] == [advice, "consider adding a test file "
                                         "(for example test_big_service.py), or name the project's test files in "
                                         "test_presence.patterns", ADD_TESTS]


def test_a_parse_error_keeps_its_advice_first(tmp_path):
    """A syntax error gives the parse advice first, then the fix line, and not its own long suggestion again. Mutant:
    the parse_error suggestion listed among the violations' suggestions"""
    result = _gate(_write(tmp_path, FILES), "src/shop/views/broken.py", "def broken(:\n")
    assert result["recommendations"][:2] == ["the code cannot be parsed; fix the syntax errors first", FIX_ALL]
    parse = next(v for v in result["violations"] if v["type"] == "parse_error")
    assert parse["suggestion"] not in result["recommendations"]


def test_the_documents_describe_the_recommendations():
    """The GUIDE's tool row and the CHANGELOG say where the recommendations come from. Mutant: the row left as it
    was"""
    root = Path(__file__).resolve().parents[1]
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "| `pre_flight_check` | Gives the same verdict as `check_new_code` (with `file`, `violations_count`, " \
           "`baseline` with a baseline, and `analysis_mode`) and also returns `recommendations` (the " \
           "advice for a parse failure, \"fix all error-level and warning-level violations before committing\" when " \
           "the file does not pass, then each violation's own suggestion once, and \"consider adding tests\" when the " \
           "test-file check reports a missing test; none for code that passes at low risk), `skipped_checks`, " \
           "`thresholds`, `score_points`, and `block_reason` when the file does not pass |" in readme
    unreleased = _changelog.since("internal 0.1.1")
    assert "- `pre_flight_check` takes its `recommendations` from the violations" in unreleased
