"""Round 4, K2: check tools and tool descriptions (FA-22 directory paths, FA-23 description text, FC-53 parse-error hints)."""
import os
import re

import pytest

from headrace.guard import Headrace
from headrace.tools import get_all_tools
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool

BROKEN = "def BadName(:\n"
FINE = "def good_name():\n    return 1\n"
GATE_TOOLS = (CheckNewCodeTool, PreFlightCheckTool)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "pkg" / "ok.py").write_text(FINE, encoding="utf-8")
    return root


# -- FA-22: a file_path that is a directory must not pass as a "non-source file" ---------------------------

DIRECTORY_PATHS = [".", "./", "src", "src/", "./src", "src/pkg", "src\\pkg", "SRC/../src", "new_dir/"]


@pytest.mark.parametrize("tool_class", GATE_TOOLS)
@pytest.mark.parametrize("file_path", DIRECTORY_PATHS)
@pytest.mark.parametrize("code", [BROKEN, FINE])
def test_directory_path_is_a_path_error(project, tool_class, file_path, code):
    result = tool_class().execute(Headrace(str(project)), {"file_path": file_path, "code": code})
    assert result["go_ahead"] is False, result
    assert result["risk_level"] == "high"
    path_errors = [v for v in result["violations"] if v["type"] == "path" and v["severity"] == "error"]
    assert path_errors and "directory" in path_errors[0]["message"]
    assert result["summary"].startswith("❌")


@pytest.mark.parametrize("tool_class", GATE_TOOLS)
def test_absolute_project_root_and_subdirectory_are_path_errors(project, tool_class):
    guard = Headrace(str(project))
    for target in (project, project / "src"):
        result = tool_class().execute(guard, {"file_path": str(target), "code": FINE})
        assert result["go_ahead"] is False
        assert result["violations"][0]["type"] == "path"


@pytest.mark.parametrize("tool_class", GATE_TOOLS)
def test_symlink_to_directory_is_a_path_error(project, tool_class):
    try:
        os.symlink(str(project / "src" / "pkg"), str(project / "alias"), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created on this platform")
    result = tool_class().execute(Headrace(str(project)), {"file_path": "alias", "code": FINE})
    assert result["go_ahead"] is False and result["violations"][0]["type"] == "path"


@pytest.mark.parametrize("tool_class", GATE_TOOLS)
@pytest.mark.parametrize("file_path", ["src/pkg/new.py", "src/pkg/ok.py", "new_dir/new.py", "README.md"])
def test_file_paths_are_still_checked_normally(project, tool_class, file_path):
    result = tool_class().execute(Headrace(str(project)), {"file_path": file_path, "code": FINE})
    assert result["go_ahead"] is True, result
    assert not [v for v in result["violations"] if v["type"] == "path"]


def test_gate_tools_agree_with_check_file_on_directories(project):
    guard = Headrace(str(project))
    assert CheckFileTool().execute(guard, {"file_path": "src"})["go_ahead"] is False
    assert CheckNewCodeTool().execute(guard, {"file_path": "src", "code": FINE})["go_ahead"] is False


def test_path_outside_project_is_still_reported_by_the_checker(project):
    result = CheckNewCodeTool().execute(Headrace(str(project)), {"file_path": "../x.py", "code": FINE})
    assert result["go_ahead"] is False
    assert "outside the project directory" in result["violations"][0]["message"]


# -- FC-53: on a syntax error, the first recommendation from pre_flight_check is to fix the syntax -----------------------

def test_pre_flight_check_recommends_fixing_syntax_first(project):
    result = PreFlightCheckTool().execute(Headrace(str(project)), {"file_path": "src/pkg/x.py", "code": BROKEN})
    assert result["go_ahead"] is False
    assert result["recommendations"][0] == "the code cannot be parsed; fix the syntax errors first"
    assert {v["type"] for v in result["violations"]} >= {"parse_error"}


def test_pre_flight_check_without_parse_error_has_no_syntax_hint(project):
    result = PreFlightCheckTool().execute(Headrace(str(project)), {"file_path": "src/pkg/x.py",
                                                                         "code": "def BadName():\n    return 1\n"})
    assert "the code cannot be parsed; fix the syntax errors first" not in result["recommendations"]


def test_pre_flight_check_passing_code_has_no_recommendations(project):
    result = PreFlightCheckTool().execute(Headrace(str(project)), {"file_path": "src/pkg/x.py", "code": FINE})
    assert result["go_ahead"] is True and result["risk_level"] == "low"
    assert result["recommendations"] == []


# -- FA-23: descriptions exposed by tools/list are fluent English, with no words run together -----------------

# Enforcement-layer tools (tools/enforcement_tools.py) are not in this cluster; the same issue in their descriptions was raised as a cross-cluster request
OWN_TOOLS = [t for t in get_all_tools() if not type(t).__module__.endswith("enforcement_tools")]
CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
# English words run together with a missing space (naming, dependency and similar names listed as identifiers do not count)
RESIDUE = ("architectureconvention", "projectdependency", "filePath", "checknew")


def _texts(schema, path=""):
    """All caller-facing text in the schema: description and string default values"""
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key in ("description", "default") and isinstance(value, str):
                yield f"{path}.{key}", value
            else:
                yield from _texts(value, f"{path}.{key}")
    elif isinstance(schema, list):
        for index, value in enumerate(schema):
            yield from _texts(value, f"{path}[{index}]")


@pytest.mark.parametrize("tool", OWN_TOOLS, ids=lambda t: t.get_name())
def test_tool_texts_are_fluent_english(tool):
    texts = list(_texts(tool.get_schema()))
    assert texts
    for where, text in texts:
        assert not CJK.search(text), f"{tool.get_name()}{where} contains CJK text or full-width punctuation: {text}"
        for word in RESIDUE:
            assert word not in text, f"{tool.get_name()}{where} contains the run-together word {word!r}: {text}"
    description = tool.get_schema()["description"]
    assert description[0].isupper(), f"{tool.get_name()}: the description should start with a capital letter: {description}"


def test_own_tools_cover_every_non_enforcement_tool():
    names = {t.get_name() for t in OWN_TOOLS}
    assert {"check_new_code", "check_file", "check_project", "pre_flight_check", "check_naming", "check_dependency",
            "suggest_refactoring", "generate_rules", "explain_violation", "scan_project",
            "analyze_architecture", "visualize_dependencies", "visualize_cycles", "dependency_report",
            "benchmark", "graph_json_visualize", "graph_json_cycles", "graph_json_edge_types",
            "sync_export", "sync_import", "sync_status", "sync_auto", "scan_trend"} == names


def test_tool_outputs_have_no_glued_text(project):
    """Fixed text returned to the caller (recommendations, explanations and default titles) is English too"""
    from headrace.tools.check_tools import CheckDependencyTool
    from headrace.tools.explain_tools import ExplainViolationTool
    from headrace.tools.visualization_tools import DependencyVisualizationTool
    guard = Headrace(str(project))
    gate = PreFlightCheckTool().execute(guard, {"file_path": "src/pkg/x.py", "code": "def BadName():\n    return 1\n"})
    texts = list(gate["recommendations"])
    texts.append(CheckDependencyTool().execute(guard, {"source": "src/pkg/ok.py", "target": "os"})["recommendation"])
    for kind in ("naming", "dependency", "size", "duplication", "test_presence", "unknown_kind"):
        explained = ExplainViolationTool().execute(guard, {"violation_type": kind, "message": "m"})
        texts.append(explained["explanation"])
        texts.extend(explained["fixes"])
    texts.append(DependencyVisualizationTool().execute(guard, {})["title"])
    for text in texts:
        assert not CJK.search(text), text
        for word in RESIDUE:
            assert word not in text, text
