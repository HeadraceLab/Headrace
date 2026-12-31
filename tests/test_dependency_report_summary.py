"""dependency_report without the diagrams (feature wish W9, rulings R1 and R2 of 2026-11-20): the MCP tool takes
detail ("full", the default, or "summary"); the summary holds no diagram and says what it left out, and nothing is
drawn that is not returned, in the tool, in the Python API (get_dependency_report(diagrams=...)) and in headrace report.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.core import CoreChecker
from headrace.tools import get_all_tools
from headrace.tools.visualization_tools import DependencyReportTool

# A file cycle (views <-> services) that is also a layer cycle of the default rules, plus a scan warning-free file
CYCLE = {
    "pyproject.toml": "",
    "src/views/user_view.py": "from src.services.user_service import load\n\n\ndef show():\n    return load()\n",
    "src/services/user_service.py": "from src.views.user_view import show\n\n\ndef load():\n    return show\n",
    "src/models/item.py": "class Item:\n    pass\n",
}

DIAGRAM_KEYS = ("visualization", "granularity", "note", "cycle_visualization")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path) -> Headrace:
    return Headrace(str(_write(tmp_path / "proj", CYCLE)))


def _no_drawing(monkeypatch):
    """Make every drawing of the dependency report fail, so a test sees whether one is made"""
    def refuse(*args, **kwargs):
        raise AssertionError("a diagram was drawn")
    monkeypatch.setattr(CoreChecker, "visualize_dependencies", refuse)
    monkeypatch.setattr(CoreChecker, "visualize_cycles", refuse)
    monkeypatch.setattr(Headrace, "dependency_diagram", refuse)


def test_the_summary_leaves_out_the_diagrams_and_keeps_the_rest(tmp_path):
    """Mutant: detail ignored (the full answer returned for summary)"""
    guard = _guard(tmp_path)
    full = DependencyReportTool().execute(guard, {})
    summary = DependencyReportTool().execute(guard, {"detail": "summary"})
    assert list(summary) == ["detail", "summary", "cycles", "warnings", "warnings_count", "omitted"]  # (line N of K6)
    assert summary["detail"] == "summary"
    for key in ("summary", "cycles", "warnings"):
        assert summary[key] == full[key]
    assert not any(key in summary for key in DIAGRAM_KEYS)


def test_the_omitted_sentence_names_what_was_left_out_and_how_to_get_it(tmp_path):
    """Mutant: omitted left out of the summary"""
    summary = DependencyReportTool().execute(_guard(tmp_path), {"detail": "summary"})
    assert summary["omitted"] == ("left out of the summary: visualization, granularity, note and "
                                  "cycle_visualization (the diagrams); call dependency_report with detail \"full\" to "
                                  "get them: path (a directory or a file of the project) and max_nodes narrow the "
                                  "dependency diagram, path narrows the warnings in the summary as well, and the "
                                  "cycle diagram is that of the whole project")


def test_the_omitted_sentence_promises_nothing_path_does_not_do(tmp_path):
    """The full answer's cycle diagram is the whole project's with any path, as the omitted sentence says (ruling
    RW14). Mutant: the sentence of before (narrowed with path ... to keep the result small)"""
    guard = _guard(tmp_path)
    narrowed = DependencyReportTool().execute(guard, {"path": "src/models"})
    assert narrowed["cycle_visualization"] == DependencyReportTool().execute(guard, {})["cycle_visualization"]
    omitted = DependencyReportTool().execute(guard, {"detail": "summary"})["omitted"]
    assert "the cycle diagram is that of the whole project" in omitted and "to keep the result small" not in omitted


def test_the_full_answer_is_the_default_and_unchanged(tmp_path):
    """Mutant: summary made the default"""
    guard = _guard(tmp_path)
    default = DependencyReportTool().execute(guard, {})
    full = DependencyReportTool().execute(guard, {"detail": "full"})
    assert default == full
    assert list(full) == ["summary", "visualization", "granularity", "cycle_visualization", "cycles", "warnings",
                          "warnings_count"]  # (warnings_count: line N of design K6)
    assert "detail" not in full and "omitted" not in full
    assert full["cycle_visualization"] == guard.visualize("cycles")


def test_the_summary_draws_no_diagram(tmp_path, monkeypatch):
    """Mutant: the summary built from the full answer (keys dropped after drawing)"""
    guard = _guard(tmp_path)
    guard.project_map  # noqa: B018  (scan before the drawing is refused)
    _no_drawing(monkeypatch)
    summary = DependencyReportTool().execute(guard, {"detail": "summary"})
    assert summary["summary"]["total_cycles"] == 2


def test_the_full_answer_does_not_draw_the_whole_project_diagram(tmp_path, monkeypatch):
    """Mutant: the tool calls get_dependency_report() with its default (both diagrams of the report drawn)"""
    guard = _guard(tmp_path)
    guard.project_map  # noqa: B018
    monkeypatch.setattr(CoreChecker, "visualize_dependencies",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("whole-project diagram drawn")))
    full = DependencyReportTool().execute(guard, {})
    assert full["visualization"].startswith("```mermaid")


def test_max_nodes_has_no_effect_on_the_summary_and_path_keeps_the_warnings(tmp_path, monkeypatch):
    """Mutant: path ignored for the warnings of the summary"""
    from headrace.scanner import ProjectScanner
    original = ProjectScanner._parse_file

    def warned(self, file_path, rel_path):
        info = original(self, file_path, rel_path)
        if str(rel_path).endswith("item.py"):
            info.warning = "a warning of this file"
        return info

    monkeypatch.setattr(ProjectScanner, "_parse_file", warned)
    guard = _guard(tmp_path)
    one = DependencyReportTool().execute(guard, {"detail": "summary", "max_nodes": 1})
    other = DependencyReportTool().execute(guard, {"detail": "summary", "max_nodes": 500})
    assert one == other
    assert one["warnings"], one
    narrowed = DependencyReportTool().execute(guard, {"detail": "summary", "path": "src/views"})
    full = DependencyReportTool().execute(guard, {"path": "src/views"})
    assert narrowed["warnings"] == full["warnings"] == []


def test_the_summary_keeps_the_language_keys(tmp_path):
    """Mutant: the language keys left out of the summary"""
    files = dict(CYCLE)
    files["svc/go.mod"] = "module example.com/svc\n\ngo 1.21\n"
    files["svc/main.go"] = "package main\n\nfunc main() {}\n"
    guard = Headrace(str(_write(tmp_path / "proj", files)))
    full = DependencyReportTool().execute(guard, {})
    assert "languages" in full, full
    summary = DependencyReportTool().execute(guard, {"detail": "summary"})
    assert list(summary)[:3] == ["detail", "languages", "subprojects"]
    assert summary["languages"] == full["languages"] and summary["subprojects"] == full["subprojects"]


def test_detail_is_validated(tmp_path):
    """Mutant: detail left out of the schema (an unknown argument) or without its enum"""
    guard = _guard(tmp_path)
    result = DependencyReportTool().execute(guard, {"detail": "brief"})
    assert "error" in result and "detail" in result["error"]
    schema = {t.get_name(): t for t in get_all_tools()}["dependency_report"].get_schema()
    detail = schema["inputSchema"]["properties"]["detail"]
    assert detail["enum"] == ["full", "summary"] and detail["default"] == "full"
    assert "summary" in schema["description"] and "detail" in schema["description"]


def test_the_descriptions_of_the_summary_name_the_language_keys():
    """The tool description and the detail property name every key the summary returns (ruling RW14). Mutant: the
    description of before (the statistics, the cycles, and the warnings)"""
    schema = {t.get_name(): t for t in get_all_tools()}["dependency_report"].get_schema()
    detail = schema["inputSchema"]["properties"]["detail"]["description"]
    for text in (schema["description"], detail):
        assert "languages and subprojects" in text, text
        assert "the statistics, the cycles, the warnings" in text, text


def test_the_python_api_draws_only_the_diagrams_asked_for(tmp_path, monkeypatch):
    """Mutant: the diagrams keyword ignored (both drawn and returned)"""
    guard = _guard(tmp_path)
    default = guard.get_dependency_report()
    assert "visualization" in default and "cycle_visualization" in default
    guard.project_map  # noqa: B018
    _no_drawing(monkeypatch)
    bare = guard.get_dependency_report(diagrams=())
    assert not any(key in bare for key in DIAGRAM_KEYS)
    assert {key: bare[key] for key in bare} == {key: default[key] for key in bare}


def test_the_python_api_draws_the_cycle_diagram_alone(tmp_path, monkeypatch):
    """Mutant: diagrams=("cycle_visualization",) draws the whole-project diagram too"""
    guard = _guard(tmp_path)
    expected = guard.get_dependency_report()["cycle_visualization"]
    monkeypatch.setattr(CoreChecker, "visualize_dependencies",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("whole-project diagram drawn")))
    report = guard.get_dependency_report(diagrams=("cycle_visualization",))
    assert report["cycle_visualization"] == expected and "visualization" not in report


def test_one_name_given_as_a_string_is_that_diagram(tmp_path, monkeypatch):
    """Ruling RW13. Mutant: a string read as a collection of letters (an unknown diagram 'c')"""
    guard = _guard(tmp_path)
    expected = guard.get_dependency_report()["cycle_visualization"]
    monkeypatch.setattr(CoreChecker, "visualize_dependencies",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("whole-project diagram drawn")))
    report = guard.get_dependency_report(diagrams="cycle_visualization")
    assert report["cycle_visualization"] == expected and "visualization" not in report


def test_none_is_the_default_and_draws_both(tmp_path):
    """Ruling RW13. Mutant: None not accepted (TypeError: not iterable)"""
    import inspect
    guard = _guard(tmp_path)
    assert inspect.signature(Headrace.get_dependency_report).parameters["diagrams"].default is None
    assert inspect.signature(CoreChecker.get_dependency_report).parameters["diagrams"].default is None
    report = guard.get_dependency_report(diagrams=None)
    assert "visualization" in report and "cycle_visualization" in report


@pytest.mark.parametrize("value", ["graph", ("graph",), ["visualization", "graph"], 5, {"visualization": 1},
                                   [None], b"visualization"])
def test_anything_else_is_refused_naming_the_value_and_the_known_names(tmp_path, value):
    """Ruling RW13. Mutants: unknown names ignored; the message without the value or the known names"""
    with pytest.raises(ValueError) as raised:
        _guard(tmp_path).get_dependency_report(diagrams=value)
    message = str(raised.value)
    assert repr(value) in message, message
    assert "visualization, cycle_visualization" in message, message


def test_headrace_report_draws_no_diagram(tmp_path, monkeypatch, capsys):
    """Mutant: headrace report calls get_dependency_report() with its default"""
    import sys
    from headrace import cli
    root = _write(tmp_path / "proj", CYCLE)
    _no_drawing(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["headrace", "report", str(root), "--format", "json"])
    cli.main()
    assert '"total_cycles": 2' in capsys.readouterr().out
