"""Review round 2, W3-1 / W3-2 / W3-12 / W3-13 and contract C4: parse failures, path normalization, consistent gate decisions."""
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.core import CoreChecker, Violation, decide
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool

LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: ["repositories"]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: []
"""

BAD_NAMES = "".join(f"def BadName{i}():\n    pass\n\n" for i in range(3))


def _project(root: Path) -> Path:
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(LAYER_RULES, encoding="utf-8")
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "repositories").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "src" / "repositories" / "user_repo.py").write_text("def load():\n    return 1\n", encoding="utf-8")
    (root / "tests" / "test_user_view.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
    (root / "tests" / "test_user_repo.py").write_text("def test_y():\n    pass\n", encoding="utf-8")
    return root


VIEW_CODE = "from src.repositories.user_repo import load\n\n" + "".join(
    f"def handler_{i}():\n    return load()\n\n" for i in range(6))


# ---------- C4 decisions ----------

def _v(severity):
    return Violation(type="naming", severity=severity, message="m")


@pytest.mark.parametrize("severities, go_ahead, level", [
    ([], True, "low"),
    (["info"], True, "low"),
    (["warning"] * 3, True, "medium"),
    (["warning"] * 6, False, "high"),
    (["error"], False, "high"),
    (["info", "error"], False, "high"),
])
def test_decide_follows_contract(severities, go_ahead, level):
    risk, ok, risk_level = decide([_v(s) for s in severities], 60)
    assert (ok, risk_level) == (go_ahead, level)
    assert 0 <= risk <= 100


def test_decide_uses_threshold():
    assert decide([_v("warning")] * 3, 100)[1:] == (True, "low")
    assert decide([_v("warning")] * 3, 20)[1:] == (False, "high")


def test_single_error_blocks_even_with_low_score(tmp_path):
    checker = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None)
    result = checker.check_new_code("a.py", "def f(:\n", {"files": []})
    assert result.risk_score < 60
    assert result.go_ahead is False
    assert result.risk_level == "high"
    assert result.summary.startswith("❌")


def test_summary_agrees_with_level(tmp_path):
    checker = CoreChecker(tmp_path, "python", {"layers": [], "test_presence": {"enabled": False}}, gitignore=None)
    medium = checker.check_new_code("a.py", BAD_NAMES, {"files": []})
    assert (medium.go_ahead, medium.risk_level) == (True, "medium")
    assert medium.summary.startswith("⚠️")
    low = checker.check_new_code("b.py", "def fine():\n    return 1\n", {"files": []})
    assert (low.go_ahead, low.risk_level) == (True, "low") and low.summary.startswith("✅")


# ---------- W3-1 parse failures ----------

@pytest.mark.parametrize("code", [BAD_NAMES + ")\n", "def (:\n", "x = 1\x00\n"],
                         ids=["trailing-paren", "garbage", "nul-byte"])
def test_unparseable_python_is_an_error(tmp_path, code):
    checker = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None)
    result = checker.check_new_code("pkg/z.py", code, {"files": []})
    parse_errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(parse_errors) == 1, result.violations
    assert parse_errors[0].severity == "error"
    assert parse_errors[0].file == "pkg/z.py"
    assert result.go_ahead is False


@pytest.mark.parametrize("code", [
    pytest.param("x = 1" + " + 1" * 200000 + "\n", id="recursion",
                 marks=pytest.mark.skipif(sys.version_info < (3, 11),
                                          reason="Python 3.10 can parse this expression in the large-stack thread (see utils.parse_python_ast); "
                                                 "RecursionError is raised only from 3.11 on")),
    pytest.param("x = " + "-" * 100000 + "1\n", id="parser-stack"),
])
def test_too_complex_python_is_an_error(tmp_path, code):
    checker = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None)
    result = checker.check_new_code("pkg/z.py", code, {"files": []})
    assert [v.type for v in result.violations if v.severity == "error"] == ["parse_error"]
    assert result.go_ahead is False


def test_parse_error_carries_line_number(tmp_path):
    checker = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None)
    result = checker.check_new_code("pkg/z.py", "x = 1\ny = 2\ndef broken(:\n    pass\n", {"files": []})
    parse_error = next(v for v in result.violations if v.type == "parse_error")
    assert parse_error.line == 3


def test_bom_is_stripped_before_parsing(tmp_path):
    checker = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None)
    result = checker.check_new_code("pkg/z.py", "\ufeffdef BadName():\n    pass\n", {"files": []})
    types = [v.type for v in result.violations]
    assert "parse_error" not in types and "naming" in types


def test_check_file_with_bom_and_nul_on_disk(tmp_path):
    (tmp_path / "bom.py").write_bytes(b"\xef\xbb\xbfdef BadName():\n    pass\n")
    (tmp_path / "nul.py").write_bytes(b"x = 1\x00\n")
    guard = Headrace(str(tmp_path))
    bom = guard.check_file("bom.py")
    assert "naming" in [v.type for v in bom.violations]
    assert "parse_error" not in [v.type for v in bom.violations]
    nul = guard.check_file("nul.py")
    assert [v.type for v in nul.violations if v.type == "parse_error"] == ["parse_error"]
    assert nul.go_ahead is False


def test_check_file_on_directory_is_an_error_not_a_crash(tmp_path):
    (tmp_path / "pkg").mkdir()
    result = Headrace(str(tmp_path)).check_file("pkg")
    assert result.go_ahead is False and result.violations[0].severity == "error"


def test_checker_language_follows_extension(tmp_path):
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert guard.language == "javascript"
    py = guard.check_new_code("tools/gen.py", "def BadName(:\n")
    assert "parse_error" in [v.type for v in py.violations]
    py_ok = guard.check_new_code("tools/gen.py", "def BadName():\n    pass\n")
    assert [v.type for v in py_ok.violations if v.type == "naming"] == ["naming"]


def test_js_file_in_python_project_is_not_parsed_as_python(tmp_path):
    guard = Headrace(str(tmp_path))
    assert guard.language == "python"
    result = guard.check_new_code("web/app.js", "class bad_class {}\nfunction ok() { return 1 }\n")
    types = [v.type for v in result.violations]
    assert "parse_error" not in types
    assert "naming" in types


@pytest.mark.parametrize("name, content", [("README.md", "# Title\n(\n"), ("config.yaml", "a: [\n"),
                                           ("Makefile", "all:\n\techo (\n")])
def test_non_code_files_are_not_parsed(tmp_path, name, content):
    result = Headrace(str(tmp_path)).check_new_code(name, content)
    assert result.go_ahead is True and result.violations == []


def test_pre_flight_check_blocks_unparseable_code(tmp_path):
    guard = Headrace(str(tmp_path))
    for code in (BAD_NAMES + ")\n", "def (:\n"):
        result = PreFlightCheckTool().execute_tool(guard, {"file_path": "pkg/z.py", "code": code})
        assert result["go_ahead"] is False
        assert result["risk_level"] == "high"
        assert "parse_error" in [v["type"] for v in result["violations"]]


def test_pre_flight_risk_level_comes_from_decision(tmp_path):
    guard = Headrace(str(tmp_path))
    medium = PreFlightCheckTool().execute_tool(guard, {"file_path": "pkg/m.py", "code": BAD_NAMES})
    assert medium["go_ahead"] is True and medium["risk_level"] == "medium"
    ok = PreFlightCheckTool().execute_tool(guard, {"file_path": "pkg/ok.py", "code": "def fine():\n    return 1\n"})
    assert ok["go_ahead"] is True and ok["risk_level"] == "low"


# ---------- W3-2 / W3-13 path normalization ----------

def _variants(root):
    return ["src/views/user_view.py", str(root / "src" / "views" / "user_view.py"), "./src/views/user_view.py",
            "src\\views\\user_view.py", "src/views/../views/user_view.py"]


def test_path_forms_give_identical_results(tmp_path):
    root = _project(tmp_path)
    (root / "src" / "views" / "user_view.py").write_text(VIEW_CODE, encoding="utf-8")
    guard = Headrace(str(root))
    outcomes = []
    for path in _variants(root):
        result = guard.check_new_code(path, VIEW_CODE)
        assert result.file == "src/views/user_view.py"
        assert all(v.file == "src/views/user_view.py" for v in result.violations)
        outcomes.append(sorted((v.type, v.line) for v in result.violations))
    assert all(o == outcomes[0] for o in outcomes)
    assert ("dependency", 1) in outcomes[0]
    assert not [o for o in outcomes[0] if o[0] == "duplication"], "a file must not duplicate itself"


def test_tools_normalise_paths(tmp_path):
    root = _project(tmp_path)
    (root / "src" / "views" / "user_view.py").write_text(VIEW_CODE, encoding="utf-8")
    guard = Headrace(str(root))
    for path in _variants(root):
        pre = PreFlightCheckTool().execute_tool(guard, {"file_path": path, "code": VIEW_CODE})
        assert pre["go_ahead"] is False
        new = CheckNewCodeTool().execute_tool(guard, {"file_path": path, "code": VIEW_CODE})
        assert new["file"] == "src/views/user_view.py"
        assert {v["type"] for v in new["violations"]} == {"dependency"}
        assert all(v["file"] == "src/views/user_view.py" for v in new["violations"])
        on_disk = CheckFileTool().execute_tool(guard, {"file_path": path})
        assert on_disk["file"] == "src/views/user_view.py" and on_disk["go_ahead"] is False


def test_path_outside_project_is_an_error_violation(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    guard = Headrace(str(root))
    for path in ["../elsewhere.py", str(tmp_path / "elsewhere.py")]:
        result = guard.check_new_code(path, "x = 1\n")
        assert result.go_ahead is False
        assert result.violations and result.violations[0].severity == "error"
        assert "path is outside the project directory" in result.violations[0].message
        pre = PreFlightCheckTool().execute_tool(guard, {"file_path": path, "code": "x = 1\n"})
        assert pre["go_ahead"] is False


def _case_insensitive(path: Path) -> bool:
    probe = path / "CaseProbe"
    probe.mkdir()
    try:
        return (path / "caseprobe").exists()
    finally:
        probe.rmdir()


def test_case_variants_resolve_to_disk_case(tmp_path):
    if not _case_insensitive(tmp_path):
        pytest.skip("case-sensitive file system")
    root = _project(tmp_path)
    guard = Headrace(str(root))
    bad = "from src.repositories import user_repo\n"
    for path in ["SRC/views/v.py", "src/Views/w.py"]:
        result = guard.check_new_code(path, bad)
        assert result.file.startswith("src/views/")
        assert "dependency" in [v.type for v in result.violations]


def test_windows_style_project_map_still_detects_layer_violation(tmp_path):
    from headrace.config import ConfigManager
    win_map = {"files": [{"path": "src\\views\\page.py", "lines": 3, "functions": ["show"], "classes": []},
                         {"path": "src\\services\\svc.py", "lines": 3, "functions": ["run"], "classes": []}],
               "functions": {"show": {"file": "src\\views\\page.py"}, "run": {"file": "src\\services\\svc.py"}},
               "classes": {}, "imports": {"src\\views\\page.py": ["src.services.svc"],
                                          "src\\services\\svc.py": ["src.views.page"]}, "modules": {}}
    checker = CoreChecker(tmp_path, "python", ConfigManager.DEFAULT_CONFIG, gitignore=None)
    result = checker.check_new_code("src\\services\\svc.py", "from src.views.page import show\n", win_map)
    assert "dependency" in [v.type for v in result.violations]
    assert result.file == "src/services/svc.py"


# ---------- W3-12 every violation carries a file ----------

def test_every_violation_has_a_file(tmp_path):
    checker = CoreChecker(tmp_path, "python", {"layers": [], "size": {"max_file_lines": 3, "max_function_lines": 2}}, gitignore=None)
    code = "def shared_helper():\n    a = 1\n    b = 2\n    return a + b\n"
    project_map = {"files": [{"path": "other.py", "functions": ["shared_helper"], "top_level_functions": ["shared_helper"]}],
                   "functions": {"shared_helper": {"file": "other.py"}}}
    result = checker.check_new_code("pkg/mod.py", code, project_map)
    types = {v.type for v in result.violations}
    assert {"size", "duplication", "test_presence"} <= types, types
    assert all(v.file == "pkg/mod.py" for v in result.violations)
    size_function = [v for v in result.violations if v.type == "size" and "shared_helper" in v.message]
    assert size_function and size_function[0].line == 1


def test_grammar_follows_running_interpreter(tmp_path):
    """The grammar is the running interpreter's: match statements parse on every supported version and pass."""
    checker = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None)
    result = checker.check_new_code("pkg/m.py", "match command:\n    case 1:\n        pass\n", {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert errors == [] and result.go_ahead is True
