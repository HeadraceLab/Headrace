"""Java and Kotlin dependencies between files: an import is resolved through the project's package index (see
test_jvm_packages.py) to the files that declare what it names, and the file-level graph links the importer to each of
them. File-level cycles, dependency_report, visualize_dependencies, the dependency graph and the graph.json imports
links follow from those edges, as for Go (test_go_dependency.py): in a Java project, a Kotlin project and a mixed one
(a Kotlin file importing a Java type, a Java file importing a Kotlin top-level function through its file facade), for
type, wildcard, nested-type and static imports; external imports reach no file."""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.dep_graph import build_dep_graph
from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer
from headrace.sync import SyncManager

VIEWS_J = "src/main/java/com/x/views/V.java"
SERVICES_J = "src/main/java/com/x/services/S.java"
VIEWS_K = "src/main/kotlin/com/x/views/V.kt"
SERVICES_K = "src/main/kotlin/com/x/services/S.kt"

JAVA_PROJECT = {
    "pom.xml": "<project/>\n",
    VIEWS_J: "package com.x.views;\n\nimport java.util.List;\nimport com.x.services.S;\n\npublic class V {}\n",
    SERVICES_J: "package com.x.services;\n\nimport com.x.views.V;\n\npublic class S {}\n",
}

KOTLIN_PROJECT = {
    "build.gradle.kts": "plugins { kotlin(\"jvm\") }\n",
    VIEWS_K: "package com.x.views\n\nimport kotlin.math.sqrt\nimport com.x.services.render\n\nclass V\n",
    SERVICES_K: "package com.x.services\n\nimport com.x.views.V as View\n\nfun render(view: View) = view\n",
}

# A Kotlin file imports a Java type; a Java file imports a Kotlin top-level function through its file facade
MIXED_PROJECT = {
    "build.gradle.kts": "plugins { kotlin(\"jvm\") }\n",
    "src/main/java/com/x/model/User.java": ("package com.x.model;\n\nimport static com.x.util.StringsKt.shout;\n\n"
                                            "public class User {\n    String name() { return shout(\"a\"); }\n}\n"),
    "src/main/kotlin/com/x/util/Strings.kt": ("package com.x.util\n\nimport com.x.model.User\n\n"
                                              "fun shout(text: String) = text.uppercase()\n\nfun greet(user: User) = user\n"),
}

# The edge back to a comes from b/C.java, which a.A reaches through the wildcard import of the package b (a
# wildcard links to the files that declare a name the importer uses: A uses both)
CYCLE_THROUGH_A_PACKAGE_OF_TWO_FILES = {
    "pom.xml": "<project/>\n",
    "src/main/java/com/x/a/A.java": "package com.x.a;\n\nimport com.x.b.*;\n\npublic class A { B b; C c; }\n",
    "src/main/java/com/x/b/B.java": "package com.x.b;\n\npublic class B {}\n",
    "src/main/java/com/x/b/C.java": "package com.x.b;\n\nimport com.x.a.A;\n\npublic class C {}\n",
    "src/test/java/com/x/b/BTest.java": "package com.x.b;\n\nimport com.x.a.A;\n\nclass BTest {}\n",
}
A, B, C = ("src/main/java/com/x/a/A.java", "src/main/java/com/x/b/B.java", "src/main/java/com/x/b/C.java")
B_TEST = "src/test/java/com/x/b/BTest.java"

IMPORT_KINDS = {
    "pom.xml": "<project/>\n",
    "src/main/java/com/x/app/App.java": (
        "package com.x.app;\n"
        "\n"
        "import com.x.model.Order;\n"            # a type
        "import com.x.model.Order.Line;\n"       # a nested type
        "import static com.x.model.Status.OPEN;\n"  # a static member
        "import com.x.model.*;\n"                # a wildcard
        "import org.slf4j.Logger;\n"             # external
        "\n"
        "public class App { Order order; Status status; }\n"),
    "src/main/java/com/x/model/Order.java": "package com.x.model;\n\npublic class Order {\n    public static class Line {}\n}\n",
    "src/main/java/com/x/model/Status.java": "package com.x.model;\n\npublic enum Status { OPEN, CLOSED }\n",
}
APP, ORDER, STATUS = ("src/main/java/com/x/app/App.java", "src/main/java/com/x/model/Order.java",
                      "src/main/java/com/x/model/Status.java")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files, language="java") -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language=language)


def _export(guard: Headrace) -> dict:
    result = SyncManager(str(guard.project_path)).export(guard)
    assert result.success, result.message
    return json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))


def _import_links(graph: dict) -> list:
    return sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")


# ---------- File-level cycles ----------

@pytest.mark.parametrize("files, language, cycle", [
    (JAVA_PROJECT, "java", [SERVICES_J, VIEWS_J]),
    (KOTLIN_PROJECT, "kotlin", [SERVICES_K, VIEWS_K]),
    (MIXED_PROJECT, "kotlin", ["src/main/java/com/x/model/User.java", "src/main/kotlin/com/x/util/Strings.kt"]),
], ids=["java", "kotlin", "mixed"])
def test_two_package_cycle_is_reported(tmp_path, files, language, cycle):
    report = _guard(tmp_path, files, language).get_dependency_report()
    assert report["file_cycles"] == [cycle]
    assert report["total_cycles"] == 1 and report["cycles"] == [cycle]
    assert report["total_files"] == 2


def test_dependency_report_counts_the_imports_as_written(tmp_path):
    report = _guard(tmp_path, JAVA_PROJECT).get_dependency_report()
    assert report["total_imports"] == 3


def test_cycle_that_closes_through_a_package_of_two_files(tmp_path):
    guard = _guard(tmp_path, CYCLE_THROUGH_A_PACKAGE_OF_TWO_FILES)
    edges = guard._checker.file_import_edges(guard.project_map)
    # BTest.java is a test file: the wildcard import of a main file does not reach it, its own import reaches A
    assert sorted(edges) == [(A, B), (A, C), (C, A), (B_TEST, A)]
    assert guard.get_dependency_report()["file_cycles"] == [[A, C]]


# Two cycles: one through a main class named like a test, one through a package named test below src/main
GEN, SPEC = "src/main/java/com/x/gen/Gen.java", "src/main/java/com/squareup/javapoet/TypeSpec.java"
APP, FIXTURES = "src/main/java/com/x/app/App.java", "src/main/java/com/x/test/Fixtures.java"
CYCLES_THROUGH_TEST_NAMES = {
    "pom.xml": "<project/>\n",
    GEN: "package com.x.gen;\n\nimport com.squareup.javapoet.TypeSpec;\n\npublic class Gen {}\n",
    SPEC: "package com.squareup.javapoet;\n\nimport com.x.gen.Gen;\n\npublic class TypeSpec {}\n",
    APP: "package com.x.app;\n\nimport com.x.test.Fixtures;\n\npublic class App {}\n",
    FIXTURES: "package com.x.test;\n\nimport com.x.app.App;\n\npublic class Fixtures {}\n",
}


def test_cycles_through_main_classes_named_like_tests_are_found(tmp_path):
    guard = _guard(tmp_path, CYCLES_THROUGH_TEST_NAMES)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == sorted(
        [(GEN, SPEC), (SPEC, GEN), (APP, FIXTURES), (FIXTURES, APP)])
    assert guard.get_dependency_report()["file_cycles"] == [[SPEC, GEN], [APP, FIXTURES]]


def test_a_wildcard_import_does_not_link_to_package_info(tmp_path):
    """package-info.java declares no type, so the wildcard import of its package does not reach it: its own import
    back gives no cycle"""
    api, plugin = "src/main/java/com/acme/api/package-info.java", "src/main/java/com/acme/api/Plugin.java"
    annotation = "src/main/java/com/acme/annotations/NonNullApi.java"
    files = {"pom.xml": "<project/>\n",
             api: "@NonNullApi\npackage com.acme.api;\n\nimport com.acme.annotations.NonNullApi;\n",
             plugin: "package com.acme.api;\n\npublic interface Plugin {}\n",
             annotation: ("package com.acme.annotations;\n\nimport com.acme.api.*;\n\n"
                          "public @interface NonNullApi { Class<? extends Plugin> plugin(); }\n")}
    guard = _guard(tmp_path, files)
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [(annotation, plugin), (api, annotation)]
    assert guard.get_dependency_report()["file_cycles"] == []


def test_type_nested_static_and_wildcard_imports_link_files_and_external_ones_do_not(tmp_path):
    guard = _guard(tmp_path, IMPORT_KINDS)
    assert guard._checker.file_import_edges(guard.project_map) == [(APP, ORDER), (APP, STATUS)]


# ---------- The dependency graph ----------

def test_dep_graph_edges_agree_with_the_file_import_edges(tmp_path):
    guard = _guard(tmp_path, CYCLE_THROUGH_A_PACKAGE_OF_TWO_FILES)
    project_map = guard.project_map
    graph = build_dep_graph(str(guard.project_path), project_map=project_map, gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == sorted(guard._checker.file_import_edges(project_map))
    assert graph.detect_cycles() == [[A, C]]


def test_dep_graph_weight_counts_the_imports(tmp_path):
    guard = _guard(tmp_path, IMPORT_KINDS)
    graph = build_dep_graph(str(guard.project_path), project_map=guard.project_map, gitignore=None)
    assert sorted((e.source, e.target, e.weight) for e in graph.edges) == [(APP, ORDER, 3), (APP, STATUS, 2)]


def test_dep_graph_of_a_project_path_scans_it(tmp_path):
    root = _write(tmp_path, KOTLIN_PROJECT)
    graph = build_dep_graph(str(root), gitignore=None)
    assert sorted((e.source, e.target) for e in graph.edges) == [(SERVICES_K, VIEWS_K), (VIEWS_K, SERVICES_K)]


def test_visualize_dependencies_draws_the_jvm_edges(tmp_path):
    guard = _guard(tmp_path, JAVA_PROJECT)
    checker = guard._checker
    mermaid = checker.visualize_dependencies(guard.project_map)
    assert mermaid.count("-->") == 2
    cycles = checker.visualize_cycles(guard.project_map)
    assert "File cycle 1" in cycles


# ---------- graph.json export ----------

def test_graph_json_has_one_imports_link_per_target_file(tmp_path):
    guard = _guard(tmp_path, CYCLE_THROUGH_A_PACKAGE_OF_TWO_FILES)
    assert _import_links(_export(guard)) == [(A, B), (A, C), (C, A), (B_TEST, A)]


def test_graph_json_keeps_the_import_string_when_nothing_resolves(tmp_path):
    guard = _guard(tmp_path, IMPORT_KINDS)
    graph = _export(guard)
    assert _import_links(graph) == [(APP, "org.slf4j.Logger"), (APP, ORDER), (APP, ORDER), (APP, ORDER),
                                    (APP, STATUS), (APP, STATUS)]
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    assert {APP, ORDER, STATUS} <= file_ids


@pytest.mark.parametrize("files, language, cycle", [
    (CYCLE_THROUGH_A_PACKAGE_OF_TWO_FILES, "java", [A, C]),
    (MIXED_PROJECT, "kotlin", ["src/main/java/com/x/model/User.java", "src/main/kotlin/com/x/util/Strings.kt"]),
], ids=["java", "mixed"])
def test_graph_json_cycles_see_the_jvm_cycle(tmp_path, files, language, cycle):
    guard = _guard(tmp_path, files, language)
    _export(guard)
    reader = GraphJsonReader(str(guard.project_path))
    assert reader.load(str(guard.project_path / ".headrace" / "graph.json"))
    assert GraphJsonVisualizer(reader).detect_cycles() == [cycle]


# ---------- The README's cases (the guards of test_readme_cycle_languages.py and test_readme_graph_json_claims.py) ----------

# A views <-> services cycle under the default layers (src/views/**, src/services/**)
README_CYCLES = {
    "java": {
        "pom.xml": "<project/>\n",
        "src/views/V.java": "package views;\n\nimport services.S;\n\npublic class V {}\n",
        "src/services/S.java": "package services;\n\nimport views.V;\n\npublic class S {}\n",
    },
    "kotlin": {
        "build.gradle.kts": "\n",
        "src/views/V.kt": "package views\n\nimport services.s\n\nclass V\n",
        "src/services/S.kt": "package services\n\nimport views.V\n\nfun s(v: V) = v\n",
    },
}


@pytest.mark.parametrize("language", sorted(README_CYCLES))
def test_file_and_layer_cycles_under_the_default_layers(tmp_path, language):
    files = README_CYCLES[language]
    report = Headrace(str(_write(tmp_path, files)), language=language).get_dependency_report()
    sources = sorted(path for path in files if path.startswith("src/"))
    assert report["file_cycles"] == [sources]
    assert report["layer_cycles"] == [["services", "views"]]


README_GRAPHS = {
    "java": {
        "pom.xml": "<project/>\n",
        "src/main/java/a/Alpha.java": ("package a;\n\nimport b.Beta;\n\npublic class Alpha {\n"
                                       "    public int runA() { return 1; }\n}\n"),
        "src/main/java/b/Beta.java": ("package b;\n\nimport a.Alpha;\n\npublic class Beta {\n"
                                      "    public int runB() { return 2; }\n}\n"),
    },
    "kotlin": {
        "build.gradle.kts": "\n",
        "src/main/kotlin/a/A.kt": "package a\n\nimport b.runB\n\nclass Alpha\n\nfun runA(): Int = runB()\n",
        "src/main/kotlin/b/B.kt": "package b\n\nimport a.Alpha\n\nclass Beta\n\nfun runB(): Int = 1\n",
    },
}


@pytest.mark.parametrize("language", sorted(README_GRAPHS))
def test_graph_json_import_edges_point_to_file_nodes(tmp_path, language):
    graph = _export(Headrace(str(_write(tmp_path, README_GRAPHS[language])), language=language))
    file_ids = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    imports = [link for link in graph["links"] if link["relation"] == "imports"]
    assert len(imports) == 2
    assert [link["target"] for link in imports if link["target"] not in file_ids] == []
