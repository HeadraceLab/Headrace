"""Languages not listed in the README are still scanned and exported to graph.json as usual: this guards the code's
behavior against regressions.

The README lists Python, JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C# and Swift, whose export
test_readme_graph_json_claims.py covers with their project marker files; parsing, scanning and export for the languages
below stay in the code and will be listed in the README in a later version. The assertions match those for the
README-listed languages: every file is scanned with its functions, types and imports recorded, graph.json has only file
nodes and function nodes (one for each function of each file), and its edges are only contains and imports; for C++,
relative paths starting with ./ resolve to file nodes through the C++ project index (the includer's directory).
"""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.sync import SyncManager

PROJECTS = {
    "cpp": {
        "src/a.cpp": "#include \"./b.h\"\n\nclass Alpha {};\n\nint run_a() { return run_b(); }\n",
        "src/b.h": "#include \"./a.cpp\"\n\nclass Beta {};\n\nint run_b() { return 1; }\n",
    },
}

RESOLVED_IMPORT_LANGUAGES = ("cpp",)


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _export(root: Path, language: str):
    guard = Headrace(str(root), language=language)
    result = SyncManager(str(root)).export(guard)
    assert result.success, result.message
    return guard.project_map, json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("language", sorted(PROJECTS))
def test_export_has_file_and_function_nodes_with_contains_and_imports(language, tmp_path):
    project_map, graph = _export(_write(tmp_path, PROJECTS[language]), language)
    entries = {entry["path"]: entry for entry in project_map["files"]}
    assert set(entries) == set(PROJECTS[language])
    assert all(entries[path]["classes"] for path in entries)
    assert all(entries[path]["functions"] for path in entries)
    assert all(project_map["imports"][path] for path in entries)
    assert {node["kind"] for node in graph["nodes"]} == {"file", "function"}
    assert {link["relation"] for link in graph["links"]} == {"contains", "imports"}
    assert not {"Alpha", "Beta"} & {node["label"] for node in graph["nodes"]}
    ids = {node["id"] for node in graph["nodes"]}
    assert set(entries) <= ids
    pairs = {f"{path}::{name}" for path, entry in entries.items() for name in entry["functions"]}
    assert {node["id"] for node in graph["nodes"] if node["kind"] == "function"} == pairs
    contains = {(link["source"], link["target"]) for link in graph["links"] if link["relation"] == "contains"}
    assert contains == {(path, f"{path}::{name}") for path, entry in entries.items() for name in entry["functions"]}


@pytest.mark.parametrize("language", RESOLVED_IMPORT_LANGUAGES)
def test_import_edges_point_to_file_nodes_where_imports_resolve(language, tmp_path):
    _, graph = _export(_write(tmp_path, PROJECTS[language]), language)
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    imports = [link for link in graph["links"] if link["relation"] == "imports"]
    assert imports
    unresolved = [link["target"] for link in imports if link["target"] not in file_ids]
    assert not unresolved, f"{language} import edges did not resolve to file nodes: {unresolved}"
