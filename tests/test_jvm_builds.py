"""Separate Gradle and Maven builds inside one repository.

A Java or Kotlin file belongs to the build of its nearest ancestor directory that holds settings.gradle or
settings.gradle.kts; without one, to the build of the outermost ancestor that holds a pom.xml; and when neither exists,
to the build of the project root. The package index resolves an importer's imports, and decides what is the project's
own for forbidden_packages, against the files of the importer's own build only, so documentation snippets or samples
that are builds of their own and reuse a package name do not link to each other. With a single build, nothing
changes."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.jvm_builds import find_jvm_builds, jvm_build_of, jvm_subproject_of, project_jvm_builds
from headrace.scanner import ProjectScanner
from headrace.sync import ImportResolver, JvmPackageIndex, ResolutionContext


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- which build a file belongs to ----------

BUILDS = {
    "": "gradle",
    "docs/snippets": "gradle",
    "samples/maven-app": "maven",
    "samples/maven-app/module": "maven",
    "tools": "maven",
    "tools/plugin": "gradle",
}


@pytest.mark.parametrize("path, build", [
    # The nearest settings.gradle(.kts) decides
    ("core/src/main/kotlin/a/A.kt", ""),
    ("docs/snippets/dao/src/main/kotlin/a/A.kt", "docs/snippets"),
    ("tools/plugin/src/main/java/a/A.java", "tools/plugin"),
    # ... before any pom.xml, wherever it is
    ("tools/src/main/java/a/A.java", ""),
    # A file at the project root
    ("A.kt", ""),
])
def test_the_nearest_gradle_settings_file_decides(path, build):
    assert jvm_build_of(path, BUILDS) == build


@pytest.mark.parametrize("path, build", [
    # Without a Gradle settings file above, the outermost pom.xml decides (a multi-module Maven build is one build)
    ("samples/maven-app/module/src/main/java/a/A.java", "samples/maven-app"),
    ("tools/src/main/java/a/A.java", "tools"),
    # ... and without either, the project root
    ("lib/src/main/java/a/A.java", ""),
])
def test_without_gradle_settings_the_outermost_pom_decides(path, build):
    builds = {prefix: kind for prefix, kind in BUILDS.items() if kind == "maven"}
    assert jvm_build_of(path, builds) == build


def test_a_gradle_subproject_is_no_build_of_its_own():
    builds = {"": "gradle", "core": "module", "docs/snippets": "gradle", "docs/snippets/dao": "module"}
    assert jvm_build_of("core/src/main/kotlin/a/A.kt", builds) == ""
    assert jvm_build_of("docs/snippets/dao/src/A.kt", builds) == "docs/snippets"
    assert jvm_build_of("x/A.kt", {"x": "module"}) == ""


@pytest.mark.parametrize("path, subproject", [
    # The nearest directory with a build script, within the file's build
    ("core/src/main/kotlin/a/A.kt", "core"),
    ("core/nested/src/main/kotlin/a/A.kt", "core/nested"),
    ("docs/snippets/dao/src/main/kotlin/a/A.kt", "docs/snippets/dao"),
    # ... a Maven module inside a Gradle build bounds a project of its own
    ("docs/snippets/maven/src/main/java/a/A.java", "docs/snippets/maven"),
    # ... and otherwise the build's root project
    ("docs/snippets/src/main/kotlin/a/A.kt", "docs/snippets"),
    ("src/main/kotlin/a/A.kt", ""),
    # A nested build is its own root project: the build script around it belongs to the outer build
    ("tools/plugin/src/main/kotlin/a/A.kt", "tools/plugin"),
])
def test_the_subproject_of_a_file_is_its_nearest_build_script_within_its_build(path, subproject):
    builds = {"": "gradle", "core": "module", "core/nested": "module", "docs/snippets": "gradle",
              "docs/snippets/dao": "module", "docs/snippets/maven": "maven", "tools": "module",
              "tools/plugin": "gradle"}
    assert jvm_subproject_of(path, builds) == subproject


def test_without_build_files_every_file_belongs_to_the_project_root():
    assert jvm_build_of("a/b/C.kt", {}) == jvm_build_of("C.java", None) == ""


def test_the_build_files_on_disk_are_found_on_the_way_from_each_jvm_file(tmp_path):
    _write(tmp_path, {
        "settings.gradle.kts": "",
        "core/build.gradle.kts": "",
        "core/src/main/kotlin/A.kt": "package a\n\nclass A\n",
        "docs/snippets/settings.gradle": "",
        "docs/snippets/dao/src/main/kotlin/B.kt": "package b\n\nclass B\n",
        "maven/pom.xml": "<project/>\n",
        "maven/module/pom.xml": "<project/>\n",
        "maven/module/src/main/java/C.java": "package c;\n\npublic class C {}\n",
        # Both in one directory: the Gradle settings file counts
        "both/pom.xml": "<project/>\n",
        "both/settings.gradle": "",
        "both/D.java": "package d;\n\npublic class D {}\n",
        # A directory no Java or Kotlin file lies below is not read
        "web/settings.gradle": "",
        "web/app.py": "x = 1\n",
        # A Gradle subproject: a build script without a settings file or pom.xml
        "docs/snippets/dao/build.gradle": "",
        "maven/module/build.gradle.kts": "",
    })
    files = ["core/src/main/kotlin/A.kt", "docs/snippets/dao/src/main/kotlin/B.kt",
             "maven/module/src/main/java/C.java", "both/D.java", "web/app.py"]
    assert find_jvm_builds(tmp_path, files) == {
        "": "gradle", "both": "gradle", "core": "module", "docs/snippets": "gradle", "docs/snippets/dao": "module",
        "maven": "maven", "maven/module": "maven"}


def test_scan_results_carry_the_build_files_of_their_jvm_files(tmp_path):
    root = _write(tmp_path, {
        "pom.xml": "<project/>\n",
        "src/main/java/a/A.java": "package a;\n\npublic class A {}\n",
        "docs/settings.gradle.kts": "",
        "docs/src/main/kotlin/a/A.kt": "package a\n\nclass A\n",
    })
    project_map = ProjectScanner(root, "java", gitignore=None).scan()
    assert project_map["jvm_builds"] == {"": "maven", "docs": "gradle"}
    assert project_jvm_builds(project_map, None) == {"": "maven", "docs": "gradle"}
    without = {key: value for key, value in project_map.items() if key != "jvm_builds"}
    assert project_jvm_builds(without, root) == {"": "maven", "docs": "gradle"}
    assert project_jvm_builds(without, None) == {}


def test_scan_results_without_jvm_files_carry_no_build_files(tmp_path):
    root = _write(tmp_path, {"pom.xml": "<project/>\n", "app.py": "x = 1\n"})
    assert ProjectScanner(root, "python", gitignore=None).scan()["jvm_builds"] == {}


# ---------- the package index: one build's files per importer ----------

SNIPPETS = "docs/snippets/"
SHARED = [
    # The main build
    {"path": "core/src/main/kotlin/org/acme/Table.kt", "language": "kotlin", "package": "org.acme",
     "top_level_types": ["Table"]},
    {"path": "core/src/main/kotlin/org/acme/App.kt", "language": "kotlin", "package": "org.acme",
     "top_level_types": ["App"]},
    # Two snippet builds that reuse org.example.tables, and a third snippet build of its own package
    {"path": SNIPPETS + "dao/src/main/kotlin/org/example/tables/UsersTable.kt", "language": "kotlin",
     "package": "org.example.tables", "top_level_types": ["UsersTable"]},
    {"path": SNIPPETS + "dao/src/main/kotlin/org/example/App.kt", "language": "kotlin", "package": "org.example",
     "top_level_types": ["App"]},
    {"path": SNIPPETS + "dsl/src/main/kotlin/org/example/tables/UsersTable.kt", "language": "kotlin",
     "package": "org.example.tables", "top_level_types": ["UsersTable"]},
    {"path": "samples/web/src/main/java/org/sample/Hibernate.java", "language": "java", "package": "org.hibernate",
     "top_level_types": ["Hibernate"]},
]
SHARED_BUILDS = {"": "gradle", SNIPPETS + "dao": "gradle", SNIPPETS + "dsl": "gradle", "samples/web": "gradle"}


def test_an_import_resolves_to_the_files_of_the_importer_s_own_build():
    index = JvmPackageIndex(SHARED, builds=SHARED_BUILDS)
    assert index.targets("org.example.tables.UsersTable", SNIPPETS + "dao/src/main/kotlin/org/example/App.kt") == [
        SNIPPETS + "dao/src/main/kotlin/org/example/tables/UsersTable.kt"]
    assert index.targets("org.example.tables.*", SNIPPETS + "dsl/src/main/kotlin/org/example/Dsl.kt") == [
        SNIPPETS + "dsl/src/main/kotlin/org/example/tables/UsersTable.kt"]
    # The main build sees none of the snippets, and no snippet sees the main build
    assert index.targets("org.example.tables.UsersTable", "core/src/main/kotlin/org/acme/App.kt") == []
    assert index.targets("org.acme.Table", SNIPPETS + "dao/src/main/kotlin/org/example/App.kt") == []
    assert index.targets("org.acme.Table", "core/src/main/kotlin/org/acme/App.kt") == [
        "core/src/main/kotlin/org/acme/Table.kt"]


def test_what_is_the_project_s_own_is_decided_within_the_importer_s_build():
    index = JvmPackageIndex(SHARED, builds=SHARED_BUILDS)
    main = "core/src/main/kotlin/org/acme/App.kt"
    # A package only another build declares is external to the importer
    assert index.is_external("org.hibernate.Session", importer=main) is True
    assert index.is_external("org.example.tables.UsersTable", importer=main) is True
    assert index.is_external("org.hibernate.Session", importer="samples/web/src/main/java/org/sample/X.java") is False
    assert index.is_external("org.acme.Table", importer=main) is False
    # ... and the importer's own package still counts as the project's own
    assert index.is_external("org.fresh.Thing", own_package="org.fresh", importer=main) is False


def test_an_importer_in_a_build_without_indexed_files_sees_no_project_package():
    index = JvmPackageIndex(SHARED, builds={**SHARED_BUILDS, "other": "gradle"})
    assert index.targets("org.acme.Table", "other/src/main/kotlin/X.kt") == []
    assert index.is_external("org.acme.Table", importer="other/src/main/kotlin/X.kt") is True


def test_an_importer_of_unknown_path_sees_every_build():
    index = JvmPackageIndex(SHARED, builds=SHARED_BUILDS)
    assert index.targets("org.example.tables.UsersTable") == [
        SNIPPETS + "dao/src/main/kotlin/org/example/tables/UsersTable.kt",
        SNIPPETS + "dsl/src/main/kotlin/org/example/tables/UsersTable.kt"]
    assert index.is_external("org.hibernate.Session") is False


def test_a_single_build_resolves_as_without_build_files():
    single = [entry for entry in SHARED if entry["path"].startswith("core/")]
    for builds in ({"": "gradle"}, {"core": "maven"}, {}, None):
        index = JvmPackageIndex(single, builds=builds)
        assert index.targets("org.acme.Table", "core/src/main/kotlin/org/acme/App.kt") == [
            "core/src/main/kotlin/org/acme/Table.kt"]
        assert index.is_external("org.acme.Table", importer="core/src/main/kotlin/org/acme/App.kt") is False
    # The index without builds: every file in one build, as before
    index = JvmPackageIndex(SHARED)
    assert index.targets("org.example.tables.UsersTable", "core/src/main/kotlin/org/acme/App.kt") == [
        SNIPPETS + "dao/src/main/kotlin/org/example/tables/UsersTable.kt",
        SNIPPETS + "dsl/src/main/kotlin/org/example/tables/UsersTable.kt"]
    assert index.packages == JvmPackageIndex(SHARED, builds=SHARED_BUILDS).packages


# ---------- through the scan: edges, cycles and forbidden_packages ----------

TWO_BUILDS = {
    "settings.gradle.kts": "",
    "core/src/main/kotlin/org/example/tables/UsersTable.kt": "package org.example.tables\n\nobject UsersTable\n",
    "core/src/main/kotlin/org/example/App.kt": ("package org.example\n\nimport org.example.tables.UsersTable\n\n"
                                                "fun main() = UsersTable\n"),
    "docs/snippets/settings.gradle.kts": "",
    "docs/snippets/dao/src/main/kotlin/org/example/tables/UsersTable.kt": (
        "package org.example.tables\n\nimport org.example.App\n\nobject UsersTable\n"),
    "docs/snippets/dao/src/main/kotlin/org/example/App.kt": (
        "package org.example\n\nimport org.example.tables.UsersTable\n\nclass App\n"),
}


def test_the_dependency_graph_has_no_edge_between_separate_builds(tmp_path):
    guard = Headrace(str(_write(tmp_path, TWO_BUILDS)), language="kotlin")
    edges = sorted(guard._checker.file_import_edges(guard.project_map))
    assert edges == [
        ("core/src/main/kotlin/org/example/App.kt", "core/src/main/kotlin/org/example/tables/UsersTable.kt"),
        ("docs/snippets/dao/src/main/kotlin/org/example/App.kt",
         "docs/snippets/dao/src/main/kotlin/org/example/tables/UsersTable.kt"),
        ("docs/snippets/dao/src/main/kotlin/org/example/tables/UsersTable.kt",
         "docs/snippets/dao/src/main/kotlin/org/example/App.kt"),
    ]
    # The snippet's own cycle stays; the main build is not drawn into it
    cycles = guard._checker.detect_file_cycles(guard.project_map)
    assert [sorted(cycle) for cycle in cycles] == [[
        "docs/snippets/dao/src/main/kotlin/org/example/App.kt",
        "docs/snippets/dao/src/main/kotlin/org/example/tables/UsersTable.kt"]]


def test_the_import_resolver_and_the_graph_export_keep_to_the_importer_s_build(tmp_path):
    root = _write(tmp_path, TWO_BUILDS)
    project_map = ProjectScanner(root, "kotlin", gitignore=None).scan()
    files = [entry["path"] for entry in project_map["files"]]
    for context in (ResolutionContext.from_project_map(project_map),
                    ResolutionContext.from_project_map(
                        {key: value for key, value in project_map.items() if key != "jvm_builds"}, root)):
        resolver = ImportResolver(files, context=context)
        assert resolver.resolve_targets("core/src/main/kotlin/org/example/App.kt", "org.example.tables.UsersTable") == [
            "core/src/main/kotlin/org/example/tables/UsersTable.kt"]


def test_forbidden_packages_treat_a_package_of_another_build_as_external(tmp_path):
    files = {**TWO_BUILDS, ".headrace/rules.yaml": "layers: []\nforbidden_packages: [org.example.tables]\n",
             "docs/snippets/dao/src/main/kotlin/org/example/tables/UsersTable.kt": "package org.example.tables\n\n"
                                                                                   "object UsersTable\n",
             # (in a package of its own: in the main build no package lies above org.example.tables)
             "core/src/main/kotlin/org/acme/Main.kt": ("package org.acme\n\nimport org.example.tables.UsersTable\n\n"
                                                       "fun main() = UsersTable\n")}
    del files["core/src/main/kotlin/org/example/tables/UsersTable.kt"], files["core/src/main/kotlin/org/example/App.kt"]
    guard = Headrace(str(_write(tmp_path, files)), language="kotlin")
    result = guard.check_file("core/src/main/kotlin/org/acme/Main.kt")
    assert [(v.line, v.message) for v in result.violations if v.type == "dependency"] == [
        (3, "no file may import the package 'org.example.tables' (imported as 'org.example.tables.UsersTable')")]
    # Inside the snippet build the package is the project's own
    snippet = "docs/snippets/dao/src/main/kotlin/org/example/App.kt"
    assert [v for v in guard.check_file(snippet).violations if v.type == "dependency"] == []


def test_a_scoped_check_resolves_within_the_importer_s_build_too(tmp_path):
    """With a scope, imports resolve against every Java and Kotlin file on disk, and the build files on disk keep them
    within the importer's build"""
    rules = ('layers:\n  - name: snippets\n    pattern: "docs/**"\n  - name: core\n    pattern: "core/**"\n'
             '    forbidden_dependencies: [snippets]\nscope: ["core/**"]\n')
    files = {**TWO_BUILDS, ".headrace/rules.yaml": rules}
    del files["core/src/main/kotlin/org/example/tables/UsersTable.kt"]
    guard = Headrace(str(_write(tmp_path, files)), language="kotlin")
    result = guard.check_file("core/src/main/kotlin/org/example/App.kt")
    assert [v for v in result.violations if v.type == "dependency"] == []
    # Without the snippet build's settings file the snippet is part of the main build, and the import reaches it
    (tmp_path / "docs/snippets/settings.gradle.kts").unlink()
    guard = Headrace(str(tmp_path), language="kotlin")
    assert [v.line for v in guard.check_file("core/src/main/kotlin/org/example/App.kt").violations
            if v.type == "dependency"] == [3]



# ---------- the importer's own subproject first ----------

SUB = SNIPPETS + "dao/src/main/kotlin/org/example/"
OTHER = SNIPPETS + "dsl/src/main/kotlin/org/example/"
SUBPROJECT_ENTRIES = [
    {"path": SUB + "tables/UsersTable.kt", "language": "kotlin", "package": "org.example.tables",
     "top_level_types": ["UsersTable"]},
    {"path": SUB + "App.kt", "language": "kotlin", "package": "org.example", "top_level_types": ["App"],
     "referenced_names": ["UsersTable", "CitiesTable"]},
    {"path": OTHER + "tables/UsersTable.kt", "language": "kotlin", "package": "org.example.tables",
     "top_level_types": ["UsersTable"]},
    {"path": OTHER + "tables/CitiesTable.kt", "language": "kotlin", "package": "org.example.tables",
     "top_level_types": ["CitiesTable"]},
    {"path": OTHER + "Shared.kt", "language": "kotlin", "package": "org.example.shared", "top_level_types": ["Shared"]},
]
SUBPROJECT_BUILDS = {SNIPPETS.rstrip("/"): "gradle", SNIPPETS + "dao": "module", SNIPPETS + "dsl": "module"}


def test_an_import_the_importer_s_subproject_declares_links_there_only():
    index = JvmPackageIndex(SUBPROJECT_ENTRIES, builds=SUBPROJECT_BUILDS)
    assert index.targets("org.example.tables.UsersTable", SUB + "App.kt") == [SUB + "tables/UsersTable.kt"]
    assert index.targets("org.example.tables.UsersTable", OTHER + "Dsl.kt") == [OTHER + "tables/UsersTable.kt"]
    # A name the subproject does not declare falls back to the whole build
    assert index.targets("org.example.tables.CitiesTable", SUB + "App.kt") == [OTHER + "tables/CitiesTable.kt"]
    assert index.targets("org.example.shared.Shared", SUB + "App.kt") == [OTHER + "Shared.kt"]
    # ... and so does an importer outside every subproject (the build's root project)
    assert index.targets("org.example.tables.UsersTable", SNIPPETS + "src/main/kotlin/Root.kt") == [
        SUB + "tables/UsersTable.kt", OTHER + "tables/UsersTable.kt"]


def test_a_wildcard_prefers_the_subproject_too():
    index = JvmPackageIndex(SUBPROJECT_ENTRIES, builds=SUBPROJECT_BUILDS)
    names = index.referenced_names(SUB + "App.kt")
    assert index.targets("org.example.tables.*", SUB + "App.kt", names) == [SUB + "tables/UsersTable.kt"]
    assert index.targets("org.example.tables.*", SUB + "App.kt", frozenset(["CitiesTable"])) == [
        OTHER + "tables/CitiesTable.kt"]


def test_the_subproject_does_not_change_what_is_the_project_s_own():
    index = JvmPackageIndex(SUBPROJECT_ENTRIES, builds=SUBPROJECT_BUILDS)
    assert index.is_external("org.example.shared.Shared", importer=SUB + "App.kt") is False
    assert index.is_external("org.other.Thing", importer=SUB + "App.kt") is True


def test_through_the_scan_a_subproject_s_own_table_wins(tmp_path):
    files = {
        "settings.gradle.kts": "",
        "dao/build.gradle.kts": "", "dsl/build.gradle.kts": "", "core/build.gradle.kts": "",
        "dao/src/main/kotlin/org/example/tables/UsersTable.kt": "package org.example.tables\n\nobject UsersTable\n",
        "dao/src/main/kotlin/org/example/App.kt": ("package org.example\n\nimport org.example.tables.UsersTable\n"
                                                   "import org.acme.core.Table\n\nfun main() = UsersTable\n"),
        "dsl/src/main/kotlin/org/example/tables/UsersTable.kt": "package org.example.tables\n\nobject UsersTable\n",
        "core/src/main/kotlin/org/acme/core/Table.kt": "package org.acme.core\n\nopen class Table\n",
    }
    guard = Headrace(str(_write(tmp_path, files)), language="kotlin")
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == [
        ("dao/src/main/kotlin/org/example/App.kt", "core/src/main/kotlin/org/acme/core/Table.kt"),
        ("dao/src/main/kotlin/org/example/App.kt", "dao/src/main/kotlin/org/example/tables/UsersTable.kt")]


def test_the_subproject_comes_first_in_every_build_of_a_repository():
    entries = SUBPROJECT_ENTRIES + [
        {"path": "core/src/main/kotlin/org/acme/Core.kt", "language": "kotlin", "package": "org.acme",
         "top_level_types": ["Core"]}]
    index = JvmPackageIndex(entries, builds={**SUBPROJECT_BUILDS, "": "gradle", "core": "module"})
    assert index.targets("org.example.tables.UsersTable", SUB + "App.kt") == [SUB + "tables/UsersTable.kt"]


def test_an_importer_of_unknown_path_has_no_subproject():
    entries = [{"path": "a/X.kt", "language": "kotlin", "package": "p", "top_level_types": ["T"]},
               {"path": "X.kt", "language": "kotlin", "package": "p", "top_level_types": ["T"]}]
    index = JvmPackageIndex(entries, builds={"": "gradle", "a": "module"})
    assert index.targets("p.T") == ["X.kt", "a/X.kt"]
    assert index.targets("p.T", "Y.kt") == ["X.kt"] and index.targets("p.T", "a/Y.kt") == ["a/X.kt"]
