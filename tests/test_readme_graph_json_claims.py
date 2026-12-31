"""What the GUIDE says about the scan results and the contents of the graph.json export matches the export.

The export (sync.DataSync._to_graph_json) creates only file nodes and function nodes, with only contains and
imports edges; function nodes come from the functions of each file in the scan results, one node for each function
of each file (id "path::function_name"), linked from its file node by a contains edge, so functions with the same name
in different files are different nodes. Classes and types stay in the scan results and do not go into graph.json.
"""
import json
import re
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.sync import SyncManager

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")

# One small project with classes, functions and imports for each language in the GUIDE (the export behavior for
# other languages is covered by test_graph_json_export_more_languages.py)
PROJECTS = {
    "python": {
        "pkg/__init__.py": "",
        "pkg/a.py": "import pkg.b\n\n\nclass Alpha:\n    pass\n\n\ndef run_a():\n    return 1\n",
        "pkg/b.py": "from pkg.a import run_a\n\n\nclass Beta:\n    pass\n\n\ndef run_b():\n    return run_a()\n",
    },
    "javascript": {
        "src/a.js": "import { runB } from './b';\nexport class Alpha {}\nexport function runA() { return 1; }\n",
        "src/b.js": "import { runA } from './a.js';\nexport class Beta {}\nexport function runB() { return runA(); }\n",
    },
    "typescript": {
        "src/a.ts": "import { runB } from './b';\nexport class Alpha {}\nexport function runA(): number { return 1; }\n",
        "src/b.ts": "import { runA } from './a.js';\nexport class Beta {}\n"
                    "export function runB(): number { return runA(); }\n",
    },
    # go.mod gives the module path the imports resolve through; it is not a source file and is not scanned
    "go": {
        "go.mod": "module example.com/m\n",
        "a/a.go": 'package a\n\nimport "example.com/m/b"\n\ntype Alpha struct{}\n\nfunc RunA() int { return b.RunB() }\n',
        "b/b.go": 'package b\n\nimport "example.com/m/a"\n\ntype Beta struct{}\n\nfunc RunB() int { return a.RunA() }\n',
    },
    # Java and Kotlin imports resolve through the packages the scanned files declare; pom.xml and build.gradle.kts
    # are project marker files and are not scanned (a .kts file is a build script)
    "java": {
        "pom.xml": "<project/>\n",
        "src/main/java/com/acme/a/Alpha.java": ("package com.acme.a;\n\nimport com.acme.b.Beta;\n\n"
                                                "public class Alpha {\n    public int runA() { return new Beta().runB(); }\n}\n"),
        "src/main/java/com/acme/b/Beta.java": ("package com.acme.b;\n\nimport com.acme.a.Alpha;\n\n"
                                               "public class Beta {\n    public int runB() { return 1; }\n}\n"),
    },
    "kotlin": {
        "build.gradle.kts": "plugins {\n    kotlin(\"jvm\")\n}\n",
        "src/main/kotlin/com/acme/a/Alpha.kt": ("package com.acme.a\n\nimport com.acme.b.runB\n\nclass Alpha\n\n"
                                                "fun runA(): Int = runB()\n"),
        "src/main/kotlin/com/acme/b/Beta.kt": ("package com.acme.b\n\nimport com.acme.a.Alpha\n\nclass Beta\n\n"
                                               "fun runB(): Int = 1\n"),
    },
    # Rust paths resolve through the module tree of the crate: the crate root declares the modules (`mod views;` is
    # an edge to the module's file) and `use crate::...` names the file of the module; Cargo.toml is the project
    # marker file and is not scanned
    "rust": {
        "Cargo.toml": "[package]\nname = \"app\"\nversion = \"0.1.0\"\nedition = \"2021\"\n",
        # The mod declarations build the module tree and are no imports, so the crate root imports through a use path
        "src/lib.rs": "mod views;\nmod services;\n\npub use services::S;\n\npub struct App;\n\npub fn run() {}\n",
        "src/views/mod.rs": "use crate::services::S;\n\npub struct V;\n\npub fn show() -> Option<S> {\n    None\n}\n",
        "src/services/mod.rs": "use crate::views::V;\n\npub struct S;\n\npub fn load() -> Option<V> {\n    None\n}\n",
    },
    # PHP use imports resolve through the PSR-4 prefix of composer.json, the project marker file, which is not scanned
    "php": {
        "composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}\n',
        "src/A/Alpha.php": ("<?php\nnamespace App\\A;\n\nuse App\\B\\Beta;\n\nclass Alpha\n{\n"
                            "    public function runA(): int { return (new Beta())->runB(); }\n}\n"),
        "src/B/Beta.php": ("<?php\nnamespace App\\B;\n\nuse App\\A\\Alpha;\n\nclass Beta\n{\n"
                           "    public function runB(): int { return 1; }\n}\n"),
    },
    # C# using directives resolve through the namespaces the project's files declare; App.csproj, the project marker
    # file, is not scanned
    "csharp": {
        "App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\">\n</Project>\n",
        "src/A/Alpha.cs": ("using App.B;\n\nnamespace App.A;\n\npublic class Alpha\n{\n"
                           "    public int RunA() { return new Beta().RunB(); }\n}\n"),
        "src/B/Beta.cs": ("using App.A;\n\nnamespace App.B;\n\npublic class Beta\n{\n"
                          "    public int RunB() { return 1; }\n    public Alpha? Owner { get; set; }\n}\n"),
    },
    # Swift imports resolve through the module model of the package manifest (a target per directory of Sources) to
    # the files of the imported module that declare a type the importing file uses; Package.swift, the package
    # manifest, is not scanned
    "swift": {
        "Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n'
                          '    name: "App",\n    targets: [\n        .target(name: "A", dependencies: ["B"]),\n'
                          '        .target(name: "B", dependencies: ["A"]),\n    ]\n)\n'),
        "Sources/A/Alpha.swift": ("import B\n\npublic class Alpha {\n"
                                  "    public func runA() -> Int { return Beta().runB() }\n}\n"),
        "Sources/B/Beta.swift": ("import A\n\npublic class Beta {\n    public var owner: Alpha?\n"
                                 "    public func runB() -> Int { return 1 }\n}\n"),
    },
    # C++ includes resolve through the includer's directory and the include roots to the files they name;
    # CMakeLists.txt, the build file, is not scanned
    "cpp": {
        "CMakeLists.txt": "project(app CXX)\n",
        "src/alpha.h": '#pragma once\n#include "beta.h"\n\nclass Alpha {};\n\ninline int run_a() { return 1; }\n',
        "src/beta.h": '#pragma once\n#include "alpha.h"\n\nclass Beta {};\n\ninline int run_b() { return run_a(); }\n',
    },
    "r": {
        "renv.lock": "{}\n",
        "R/alpha.R": 'source("beta.R")\nsetClass("Alpha", representation(x = "numeric"))\nrun_a <- function() 1\n',
        "R/beta.R": 'source("alpha.R")\nsetClass("Beta", representation(x = "numeric"))\nrun_b <- function() run_a()\n',
    },
}
NOT_SCANNED = {"go.mod", "pom.xml", "build.gradle.kts", "Cargo.toml", "composer.json", "App.csproj", "Package.swift",
               "CMakeLists.txt", "renv.lock"}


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
    # The scan results record functions, types and imports per file; every file in the fixture is scanned
    entries = {entry["path"]: entry for entry in project_map["files"]}
    assert set(entries) == set(PROJECTS[language]) - NOT_SCANNED
    assert all(entries[path]["classes"] for path in entries if not path.endswith("__init__.py"))
    assert all(entries[path]["functions"] for path in entries if not path.endswith("__init__.py"))
    assert all(project_map["imports"][path] for path in entries if not path.endswith("__init__.py"))
    # graph.json has only file nodes and function nodes, and only contains and imports edges
    assert {node["kind"] for node in graph["nodes"]} == {"file", "function"}
    assert {link["relation"] for link in graph["links"]} == {"contains", "imports"}
    labels = {node["label"] for node in graph["nodes"]}
    assert not {"Alpha", "Beta"} & labels
    # Each file is a file node, and each scanned function is a function node
    ids = {node["id"] for node in graph["nodes"]}
    assert set(entries) <= ids
    pairs = {f"{path}::{name}" for path, entry in entries.items() for name in entry["functions"]}
    assert {node["id"] for node in graph["nodes"] if node["kind"] == "function"} == pairs
    contains = {(link["source"], link["target"]) for link in graph["links"] if link["relation"] == "contains"}
    assert contains == {(path, f"{path}::{name}") for path, entry in entries.items() for name in entry["functions"]}


@pytest.mark.parametrize("language, files", [
    ("python", {"a.py": "def helper():\n    return 1\n", "b.py": "def helper():\n    return 2\n",
                "c.py": "class C:\n    def helper(self):\n        return 3\n"}),
    ("javascript", {"a.js": "export function helper() { return 1; }\n",
                    "b.js": "export function helper() { return 2; }\n"}),
], ids=["python", "javascript"])
def test_export_has_one_function_node_per_file_and_function(language, files, tmp_path):
    """Functions with the same name in different files are one function node each, with the id path::function_name
    and a contains edge from their own file."""
    _, graph = _export(_write(tmp_path, files), language)
    helpers = sorted(node["id"] for node in graph["nodes"] if node["kind"] == "function" and node["label"] == "helper")
    assert helpers == [f"{path}::helper" for path in sorted(files)]
    assert all(node["source_file"] == node["id"].split("::")[0] for node in graph["nodes"] if node["kind"] == "function")
    contains = {(link["source"], link["target"]) for link in graph["links"] if link["relation"] == "contains"}
    assert contains == {(path, f"{path}::helper") for path in files}


def _section(title):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## )", README, re.S | re.M)
    assert m, f"GUIDE has no \"{title}\" section"
    return m.group(1)


# graph.json does not export classes: the export statement must not use these phrases (looking for "class" or
# "type" alone would flag "classified" or "parameter types")
CLASS_EXPORT_PHRASES = {
    "class nodes": r"\bclass nodes\b",
    "type nodes": r"\btype nodes\b",
    "classes and types": r"\bclasses,? and types\b",
}


def _class_export_phrases(text):
    return [label for label, pattern in CLASS_EXPORT_PHRASES.items() if re.search(pattern, text)]


def _export_sentence():
    """The paragraph of "Supported languages" about the graph.json export, as (paragraph, export part, scan part):
    the scan part is what comes before "graph.json exports", the export part is the rest."""
    paragraphs = [p for p in _section("Supported languages").split("\n\n") if "graph.json" in p]
    assert len(paragraphs) == 1, "\"Supported languages\" should describe the graph.json export in one paragraph"
    sentence = paragraphs[0]
    scan, marker, export = sentence.partition("graph.json exports")
    assert marker and "scan results" in scan, sentence
    return sentence, marker + export, scan


@pytest.mark.parametrize("text, hits", [
    ("graph.json exports file nodes, class nodes, and import relationships", ["class nodes"]),
    ("graph.json exports file nodes, type nodes, and import relationships", ["type nodes"]),
    ("graph.json exports files, functions, classes, and types", ["classes and types"]),
    ("graph.json exports file nodes and function nodes, with functions classified by each language's rules", []),
    ("graph.json exports function nodes; parameter types do not affect the nodes", []),
], ids=["class-nodes", "type-nodes", "classes-and-types", "classified", "parameter-types"])
def test_class_export_phrases(text, hits):
    """The guard on the export statement catches only wording that exports classes; words such as "classified" or
    "parameter types" are not flagged."""
    assert _class_export_phrases(text) == hits


def test_languages_section_states_export_contents():
    sentence, export_text, scan_text = _export_sentence()
    assert "all languages" not in sentence
    assert not _class_export_phrases(export_text), f"graph.json does not export classes or types: {export_text}"
    for word in ("file nodes", "function nodes", "import", "functions with the same name", "each file",
                 "`path::function_name`"):
        assert word in export_text, f"the export statement does not mention: {word}"
    # Function nodes are no longer merged by name into the file that sorts first
    assert "sorts first" not in export_text and "is kept" not in export_text
    assert "functions, classes, and imports" in scan_text


def test_export_function_nodes_include_python_methods_and_nested_functions(tmp_path):
    """Python methods and nested functions are among the functions in the scan results and are exported as
    function nodes too."""
    files = {"m.py": "class C:\n    def meth(self):\n        def inner():\n            return 1\n"
                     "        return inner()\n\n\ndef top():\n    return C()\n"}
    _, graph = _export(_write(tmp_path, files), "python")
    functions = {node["id"] for node in graph["nodes"] if node["kind"] == "function"}
    assert functions == {"m.py::meth", "m.py::inner", "m.py::top"}


def test_languages_section_export_states_function_node_coverage():
    """The export statement says that function nodes come from the scan results under each language's rules,
    and that for Python they include methods and nested functions."""
    _, export_text, _ = _export_sentence()
    for word in ("each language's rules", "methods", "nested functions"):
        assert word in export_text, f"the export statement does not mention: {word}"


def test_interop_export_paragraph_matches_exported_kinds():
    bullet = next(line for line in _section("graph.json interoperability").splitlines() if line.startswith("- **Export**"))
    for word in ("file node", "function node", "`contains`", "`imports`", "each function of each file"):
        assert word in bullet.lower()
    assert "class node" not in bullet.lower() and "type node" not in bullet.lower()


def test_fixtures_cover_readme_language_table():
    """The fixtures correspond one to one with the languages in the GUIDE "Supported languages" table."""
    rows = [line.strip().strip("|").split("|")[0].strip()
            for line in _section("Supported languages").splitlines() if line.startswith("|")][2:]
    assert {{"C#": "csharp", "C++": "cpp"}.get(row, row.lower()) for row in rows} == set(PROJECTS)


# Languages whose imports resolve to file nodes: Python module imports, JS/TS relative paths starting with ./ or ../,
# Go import paths under the module path of go.mod, Java and Kotlin imports of the packages the project's files
# declare, Rust `use crate::` paths through the module tree of the crate, PHP `use` imports through the PSR-4
# prefixes of composer.json, C# using directives through the namespaces the project's files declare, and Swift imports
# through the module model of the package manifests, C++ includes through the includer's directory and the
# include roots, and R source() calls through the file's directory, its working directory and the root
RESOLVED_IMPORT_LANGUAGES = ("python", "javascript", "typescript", "go", "java", "kotlin", "rust", "php", "csharp",
                             "swift", "cpp", "r")


@pytest.mark.parametrize("language", RESOLVED_IMPORT_LANGUAGES)
def test_import_edges_point_to_file_nodes_where_imports_resolve(language, tmp_path):
    _, graph = _export(_write(tmp_path, PROJECTS[language]), language)
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    imports = [link for link in graph["links"] if link["relation"] == "imports"]
    assert imports
    unresolved = [link["target"] for link in imports if link["target"] not in file_ids]
    assert not unresolved, f"{language} import edges that do not resolve to file nodes: {unresolved}"


# An import that reaches two files: a Go package of two files gives one link to each and keeps no string
GO_PACKAGE_OF_TWO = {"go.mod": "module example.com/m\n",
                     "main.go": 'package main\n\nimport "example.com/m/util"\n\nfunc main() { util.A(); util.B() }\n',
                     "util/a.go": "package util\n\nfunc A() {}\n", "util/b.go": "package util\n\nfunc B() {}\n"}


def test_an_import_that_reaches_two_files_links_to_each(tmp_path):
    _, graph = _export(_write(tmp_path, GO_PACKAGE_OF_TWO), "go")
    assert sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports") == [
        ("main.go", "util/a.go"), ("main.go", "util/b.go")]


def test_interop_export_paragraph_states_one_link_per_file_reached():
    """The GUIDE's summary of what an imports link points to is the program's: one link per project file the import
    reaches (the old sentence, a link only for an import that resolves to exactly one file, was not), and the detail is
    in docs/GRAPH_JSON.md"""
    bullet = next(line for line in _section("graph.json interoperability").splitlines() if line.startswith("- **Export**"))
    assert "one link per project file the import reaches" in bullet
    assert "exactly one file" not in bullet and "docs/GRAPH_JSON.md" in bullet
