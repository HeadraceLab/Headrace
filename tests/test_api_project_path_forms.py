"""Every project_path of the documented API takes a str or an os.PathLike.

docs/API.md shows each entry point below with a project root. Called with "." (the project being the current
directory), with the absolute path as a str, and with an os.PathLike that is no pathlib.Path, each gives what it gives
for the same path as a pathlib.Path. ConfigManager, ProjectScanning, IncrementalScanner and detect_language took a
Path alone ("unsupported operand type(s) for /: 'str' and 'str'", for ConfigManager at the first use of the
configuration); they make a Path of the argument at the boundary. The cache_dir of IncrementalScanner is no project
path and is still a Path (tests/test_api_doc_accuracy_behavior.py, L38).

The TestCoverageChecker examples of docs/API.md run as written: they name the keyword-only gitignore, which has no
default (the document's sentence on the walks).
"""
import json
import os
import re
from pathlib import Path

import pytest

from headrace import (
    ConfigManager, DataSync, EnforcementLayer, GraphJsonReader, Headrace, ProjectScanner, ProjectScanning, SyncManager,
    TestCoverageChecker, create_visualization_from_graph_json, enforcement, trend, utils,
)
from headrace.config_enforcement import enforcement_config_path
from headrace.dep_graph import build_dep_graph, visualize_project_deps
from headrace.go_modules import find_go_modules
from headrace.incremental import IncrementalScanner
from headrace.parallel import ParallelScanner
from headrace.scanner import should_skip_dir, walk_source_files

ROOT = Path(__file__).resolve().parents[1]
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
PAGE = "src/views/page.py"
FILES = {
    "pyproject.toml": "",
    PAGE: "def show():\n    return 1\n",
    "src/services/job.py": "def run():\n    return 2\n",
    "go.mod": "module example.com/m\n",
    "a/a.go": "package a\n",
}


class _Like:
    """An os.PathLike that is neither a str nor a pathlib.Path"""

    def __init__(self, path):
        self._path = str(path)

    def __fspath__(self) -> str:
        return self._path


def _paths(project_map) -> list:
    return sorted(entry["path"] for entry in project_map["files"])


def _config_source(project_path) -> str:
    manager = ConfigManager(project_path)
    manager.config
    return manager.rules_source


def _shared_layer(project_path):
    enforcement._global_enforcement = None  # the instance shared within the process (restored by the test)
    return enforcement.get_enforcement(project_path, guard=None)


def _safe_write_file(project_path):
    enforcement._global_enforcement = None
    outcome = enforcement.safe_write_file("src/views/extra.py", "def extra():\n    return 3\n", project_path)
    return outcome["success"], Path("src/views/extra.py").read_text(encoding="utf-8")


def _append_snapshot(project_path):
    snapshot = trend.build_snapshot({"files": []}, now=0.0)
    return trend.append_snapshot(project_path, snapshot), len(trend.read_history(project_path)) > 0


# Name -> (how docs/API.md writes the entry point, one call of it that reads the project)
ENTRY_POINTS = {
    "Headrace": ("Headrace(project_path, ", lambda p: _paths(Headrace(p).scan_project())),
    "ConfigManager.config": ("ConfigManager(", lambda p: ConfigManager(p, config_path=None, language="python").config),
    "ConfigManager.generate_rules": ("manager.generate_rules(template=None)",
                                     lambda p: ConfigManager(p).generate_rules(template=None)),
    "ConfigManager.rules_source": ("manager.rules_source", _config_source),
    "ProjectScanner": ("ProjectScanner(project_path, ",
                       lambda p: _paths(ProjectScanner(p, language="python", gitignore=None).scan())),
    "ProjectScanning": ("ProjectScanning(",
                        lambda p: _paths(ProjectScanning(p, language=None, gitignore=None).project_map)),
    "IncrementalScanner": ("IncrementalScanner(",
                           lambda p: IncrementalScanner(p, cache_dir=None, gitignore=None).is_changed(PAGE)),
    "ParallelScanner": ("ParallelScanner(project_path, ", lambda p: sorted(ParallelScanner(p, max_workers=4).get_stats())),
    "TestCoverageChecker": ("TestCoverageChecker(project_path, ", lambda p: [
        v.message for v in TestCoverageChecker(p, language="python", config={"severity": "info"},
                                               gitignore=None).check(PAGE)]),
    "build_dep_graph": ("build_dep_graph(project_path, ",
                        lambda p: sorted(build_dep_graph(p, language=None, project_map=None, gitignore=None).nodes)),
    "visualize_project_deps": ("visualize_project_deps(project_path, ", lambda p: sorted(
        json.loads(visualize_project_deps(p, output_format="json", gitignore=None))["nodes"], key=str)),
    "GraphJsonReader": ("GraphJsonReader(project_path)", lambda p: GraphJsonReader(p).load()),
    "create_visualization_from_graph_json": ("create_visualization_from_graph_json(project_path, ",
                                             lambda p: create_visualization_from_graph_json(p, graph_json_path=None)),
    "SyncManager": ("SyncManager(project_path)", lambda p: sorted(SyncManager(p).get_sync_status())),
    "DataSync": ("DataSync(project_path)", lambda p: DataSync(p).import_graph_json(graph_json_path=None)[1].success),
    "find_go_modules": ("find_go_modules(project_path, ", lambda p: find_go_modules(p, ["a/a.go"])),
    "EnforcementLayer": ("EnforcementLayer(project_path, ", lambda p: EnforcementLayer(
        p, config_path=None, guard=None).check_before_write(PAGE, "x = 1\n").passed),
    "get_enforcement": ("get_enforcement(project_path, ",
                        lambda p: _shared_layer(p).check_before_write(PAGE, "x = 1\n").passed),
    "safe_write_file": ("safe_write_file(file_path, content, project_path=\".\")", _safe_write_file),
    "enforcement_config_path": ("enforcement_config_path(project_path)", enforcement_config_path),
    "walk_source_files": ("walk_source_files(project_path, ", lambda p: sorted(
        str(found) for found in walk_source_files(p, extensions={".py"}, unreadable=[], gitignore=None))),
    "should_skip_dir": ("should_skip_dir(parent, name, root=project_path, ",
                        lambda p: should_skip_dir(p, "build", root=p, gitignore=None)),
    "trend.append_snapshot": ("trend.append_snapshot(project_path, ", _append_snapshot),
    "trend.record_snapshot": ("trend.record_snapshot(project_path, ", lambda p: trend.record_snapshot(
        p, trend.build_snapshot({"files": []}, now=60.0)).kept),
    "trend.read_history": ("trend.read_history(project_path)", trend.read_history),
    "trend.trend_report": ("trend.trend_report(project_path, ",
                           lambda p: trend.trend_report(p, limit=trend.DEFAULT_LIMIT)),
    "detect_language": ("detect_language(project_path, ", lambda p: utils.detect_language(p, gitignore=None)),
    "detect_languages": ("detect_languages(project_path, ", lambda p: utils.detect_languages(p, gitignore=None).languages),
    "resolve_in_project": ("resolve_in_project(project_path, ", lambda p: str(utils.resolve_in_project(p, PAGE))),
    "to_project_relpath": ("to_project_relpath(project_path, ",
                           lambda p: utils.to_project_relpath(p, os.path.abspath(PAGE))),
}
# argument form -> (the argument, the same path as a pathlib.Path), both made from the absolute project root
FORMS = {
    "dot": lambda root: (".", Path(".")),
    "str": lambda root: (str(root), root),
    "pathlike": lambda root: (_Like(root), root),
}


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    monkeypatch.chdir(root)
    monkeypatch.setattr(enforcement, "_global_enforcement", None)
    return root


@pytest.mark.parametrize("form", sorted(FORMS))
@pytest.mark.parametrize("name", sorted(ENTRY_POINTS))
def test_an_entry_point_gives_the_same_for_a_string_as_for_a_path(project, name, form):
    documented, call = ENTRY_POINTS[name]
    assert documented in API, f"docs/API.md no longer shows {documented}"
    argument, as_path = FORMS[form](project)
    assert call(argument) == call(as_path)


def test_the_configuration_of_a_string_is_that_of_the_path(project):
    """The report's call: ConfigManager(".").config, the built-in defaults here"""
    manager = ConfigManager(".")
    assert manager.project_path == Path(".") and isinstance(manager.project_path, Path)
    assert manager.config == ConfigManager(Path(".")).config and manager.config["layers"]
    assert manager.rules_source == "built-in defaults"


def test_the_scanners_keep_the_project_path_as_a_path(project):
    for scanner in (IncrementalScanner(str(project), gitignore=None),
                    ProjectScanning(str(project), language="python", gitignore=None)):
        assert scanner.project_path == project and isinstance(scanner.project_path, Path)


# ---------- docs/API.md ----------

def _calls(text: str, name: str) -> list:
    """Every call of name written in text, from the name to its closing parenthesis"""
    calls = []
    for match in re.finditer(re.escape(name) + r"\(", text):
        depth, end = 0, match.end() - 1
        for end in range(match.end() - 1, len(text)):
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            if depth == 0:
                break
        calls.append(text[match.start():end + 1])
    return calls


def test_the_test_coverage_examples_of_the_api_document_run_as_written(project):
    examples = [call for call in _calls(API, "TestCoverageChecker") if "project_path" in call]
    assert len(examples) == 2
    for example in examples:
        checker = eval(example, {"TestCoverageChecker": TestCoverageChecker, "project_path": str(project)})
        assert [v.type for v in checker.check("src/views/page.js" if "javascript" in example else PAGE)] \
            == ["test_presence"]


def test_the_api_document_states_what_a_project_path_takes():
    text = " ".join(API.split())
    assert ("Most project root parameters accept a string or a `pathlib.Path`, and every `project_path` accepts a "
            "string or any `os.PathLike`, such as a `pathlib.Path`.") in text
    assert "must be passed a `Path`" not in text and "`project_path` must be a `Path`" not in text
    assert ("| `detect_language(project_path, *, gitignore)` | Detects the language from the marker files in the "
            "project root; `project_path` is a string or an `os.PathLike` (for the rules, see") in text
