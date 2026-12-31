"""Java and Kotlin wildcard imports link to the files whose names the importer uses.

For import a.b.*, the file edges (file-level cycles, dependency_report, the dependency graph, graph.json) go only to
the files of package a.b that declare a top-level type, function or property whose simple name occurs as an identifier
in the importer's masked source (comments and string contents blanked; the package and import declarations left out;
for Kotlin, the names in string templates counted). With no such file there is no edge, while the package still counts
as the project's own. The scan entry of a file with a wildcard import records those identifiers as referenced_names.
The layer check keeps judging a wildcard import by its whole package."""
import os
import time
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.jvm_symbols import MAX_REFERENCED_NAMES, referenced_names
from headrace.scanner import FileInfo, ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.sync import DataSync, ImportResolver, JvmPackageIndex, ResolutionContext

import _cache_tokens


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- the names a file uses ----------

def test_the_names_of_a_kotlin_file_leave_out_comments_strings_and_declarations_of_imports():
    code = ("package org.acme.vendors\n\nimport org.acme.core.*\nimport org.acme.other.Ignored as Alias\n\n"
            "// Commented uses $QueryBuilder\n/* and ${Transaction} */\n"
            "abstract class DatabaseDialect(val table: Table) {\n"
            "    val text = \"Column ${columnName(1)} and $alias, not Literal\"\n"
            "    fun `quoted name`() = `other quoted`()\n"
            "}\n")
    names = referenced_names(code, "kotlin")
    assert names == sorted(names)
    for used in ("DatabaseDialect", "Table", "table", "columnName", "alias", "quoted name", "other quoted",
                 "val", "fun"):
        assert used in names, used
    for unused in ("QueryBuilder", "Transaction", "Literal", "Column", "acme", "core", "vendors", "Ignored"):
        assert unused not in names, unused


def test_the_names_of_a_java_file_leave_out_comments_strings_and_declarations_of_imports():
    code = ("package com.x.web;\n\nimport com.x.model.*;\nimport static com.x.util.Strings.shout;\n\n"
            "/** Uses Account */\npublic class Controller {\n    String s = \"Order\";\n"
            "    User user = User.of(shout(\"x\"));\n    Inner$Part part;\n}\n")
    names = referenced_names(code, "java")
    for used in ("Controller", "User", "of", "shout", "Inner", "Part"):
        assert used in names, used
    for unused in ("Account", "Order", "model", "util", "Strings"):
        assert unused not in names, unused


def test_the_names_are_bounded():
    """A file that uses more distinct names than the bound records none: its wildcard imports link as before"""
    code = "package p\n\n" + "\n".join(f"val v{i} = 1" for i in range(MAX_REFERENCED_NAMES + 1)) + "\n"
    assert referenced_names(code, "kotlin") is None
    code = "package p\n\n" + "\n".join(f"val v{i} = 1" for i in range(MAX_REFERENCED_NAMES - 10)) + "\n"
    assert referenced_names(code, "kotlin") is not None


# ---------- the scan entry ----------

WILDCARD_PROJECT = {
    "settings.gradle.kts": "",
    "core/src/main/kotlin/org/acme/core/AbstractQuery.kt": (
        "package org.acme.core\n\nimport org.acme.vendors.DatabaseDialect\n\n"
        "abstract class AbstractQuery(val dialect: DatabaseDialect)\n"),
    "core/src/main/kotlin/org/acme/core/Table.kt": "package org.acme.core\n\nopen class Table\n",
    "core/src/main/kotlin/org/acme/core/Functions.kt": "package org.acme.core\n\nfun columnName(i: Int) = \"c$i\"\n",
    "core/src/main/kotlin/org/acme/core/Unused.kt": "package org.acme.core\n\nval unusedSetting = 1\n",
    "core/src/main/kotlin/org/acme/vendors/DatabaseDialect.kt": (
        "package org.acme.vendors\n\nimport org.acme.core.*\n\n"
        "// AbstractQuery is only mentioned here\n"
        "abstract class DatabaseDialect(val table: Table) {\n"
        "    val label = \"${columnName(1)} AbstractQuery\"\n}\n"),
    "core/src/main/kotlin/org/acme/vendors/Plain.kt": (
        "package org.acme.vendors\n\nimport org.acme.core.Table\n\nclass Plain(val t: Table)\n"),
    "core/src/main/kotlin/org/acme/app/Nothing.kt": "package org.acme.app\n\nimport org.acme.core.*\n\nclass Nothing\n",
}
CORE = "core/src/main/kotlin/org/acme/core/"
DIALECT = "core/src/main/kotlin/org/acme/vendors/DatabaseDialect.kt"
NOTHING = "core/src/main/kotlin/org/acme/app/Nothing.kt"


def test_entries_of_files_with_a_wildcard_import_record_the_names_they_use(tmp_path):
    entries = {entry["path"]: entry
               for entry in ProjectScanner(_write(tmp_path, WILDCARD_PROJECT), "kotlin", gitignore=None).scan()["files"]}
    names = entries[DIALECT]["referenced_names"]
    assert "Table" in names and "columnName" in names and "AbstractQuery" not in names
    assert entries[NOTHING]["referenced_names"] == ["Nothing", "class"]
    # A file without a wildcard import records none
    assert "referenced_names" not in entries["core/src/main/kotlin/org/acme/vendors/Plain.kt"]


def test_the_scan_caches_keep_the_names(tmp_path):
    _write(tmp_path, WILDCARD_PROJECT)
    first = ProjectScanning(tmp_path, "kotlin", gitignore=None)
    expected = {entry["path"]: entry.get("referenced_names") for entry in first.project_map["files"]}
    first.scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        assert {entry["path"]: entry.get("referenced_names") for entry in project_map["files"]} == expected


def test_entries_written_before_the_names_were_recorded_are_parsed_again(tmp_path):
    path = tmp_path / "Dialect.kt"
    path.write_text("package v\n\nimport c.*\n\nclass Dialect(val t: Table)\n", encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("referenced_names", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map
        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        assert "Table" in project_map["files"][0]["referenced_names"]


def test_entries_the_parallel_wishlist_branch_wrote_are_parsed_again(tmp_path):
    path = tmp_path / "Dialect.kt"
    path.write_text("package v\n\nimport c.*\n\nclass Dialect(val t: Table)\n", encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("referenced_names", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map
        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        assert "Table" in (project_map["files"][0].get("referenced_names") or [])


# ---------- the package index and the resolver ----------

ENTRIES = [
    {"path": "c/Table.kt", "language": "kotlin", "package": "c", "top_level_types": ["Table"]},
    {"path": "c/Funcs.kt", "language": "kotlin", "package": "c", "top_level_types": [],
     "top_level_functions": ["columnName"]},
    {"path": "c/Props.kt", "language": "kotlin", "package": "c", "top_level_types": [],
     "top_level_properties": ["setting"]},
    {"path": "c/Util.kt", "language": "kotlin", "package": "c", "top_level_types": [], "file_facade": "UtilKt",
     "top_level_functions": ["helper"]},
    {"path": "v/Dialect.kt", "language": "kotlin", "package": "v", "top_level_types": ["Dialect"],
     "referenced_names": ["Dialect", "Table", "setting", "class"]},
    {"path": "v/Java.java", "language": "java", "package": "v", "top_level_types": ["Java"],
     "referenced_names": ["Java", "UtilKt", "helper"]},
    {"path": "v/None.kt", "language": "kotlin", "package": "v", "top_level_types": ["None"],
     "referenced_names": ["None"]},
    {"path": "v/Unknown.kt", "language": "kotlin", "package": "v", "top_level_types": ["Unknown"]},
]


def test_a_wildcard_links_to_the_files_that_declare_a_name_the_importer_uses():
    index = JvmPackageIndex(ENTRIES)
    assert index.targets("c.*", "v/Dialect.kt", names=index.referenced_names("v/Dialect.kt")) == [
        "c/Props.kt", "c/Table.kt"]
    # A file facade or a top-level function, as a Java file uses them
    assert index.targets("c.*", "v/Java.java", names=index.referenced_names("v/Java.java")) == ["c/Util.kt"]
    # No name used: no file, while the package stays the project's own
    assert index.targets("c.*", "v/None.kt", names=index.referenced_names("v/None.kt")) == []
    assert index.is_external("c.*", importer="v/None.kt") is False
    # Names not recorded (an entry of graph.json, or a file over the bound): every declaring file, as before
    assert index.referenced_names("v/Unknown.kt") is None
    assert index.targets("c.*", "v/Unknown.kt", names=None) == ["c/Funcs.kt", "c/Props.kt", "c/Table.kt", "c/Util.kt"]
    # Without names, the rule is as before for every importer (the layer check judges the whole package)
    assert index.targets("c.*", "v/None.kt") == ["c/Funcs.kt", "c/Props.kt", "c/Table.kt", "c/Util.kt"]


def test_names_narrow_only_package_wildcards():
    index = JvmPackageIndex(ENTRIES)
    # A wildcard under a type names the type itself, and a plain import names what it names
    assert index.targets("c.Table.*", "v/None.kt", names=frozenset()) == ["c/Table.kt"]
    assert index.targets("c.Table", "v/None.kt", names=frozenset()) == ["c/Table.kt"]
    assert index.targets("c.columnName", "v/None.kt", names=frozenset()) == ["c/Funcs.kt"]


def test_the_import_resolver_uses_the_names_the_importer_records():
    resolver = ImportResolver([entry["path"] for entry in ENTRIES],
                              context=ResolutionContext(jvm_packages=JvmPackageIndex(ENTRIES)))
    assert resolver.resolve_targets("v/Dialect.kt", "c.*") == ["c/Props.kt", "c/Table.kt"]
    assert resolver.resolve_targets("v/None.kt", "c.*") == []
    assert resolver.resolve("v/None.kt", "c.*") == "c.*"
    assert resolver.resolve_targets("v/Unknown.kt", "c.*") == [
        "c/Funcs.kt", "c/Props.kt", "c/Table.kt", "c/Util.kt"]


def test_the_names_follow_the_importer_into_its_build():
    entries = [dict(entry, path="docs/" + entry["path"]) for entry in ENTRIES]
    index = JvmPackageIndex(ENTRIES + entries, builds={"": "gradle", "docs": "gradle"})
    assert index.referenced_names("docs/v/Dialect.kt") == frozenset(["Dialect", "Table", "setting", "class"])
    resolver = ImportResolver([entry["path"] for entry in ENTRIES + entries],
                              context=ResolutionContext(jvm_packages=index))
    assert resolver.resolve_targets("docs/v/Dialect.kt", "c.*") == ["docs/c/Props.kt", "docs/c/Table.kt"]


# ---------- through the scan: edges, cycles, graph.json and the layer check ----------

def test_a_wildcard_import_no_longer_makes_an_artificial_cycle(tmp_path):
    guard = Headrace(str(_write(tmp_path, WILDCARD_PROJECT)), language="kotlin")
    edges = sorted(guard._checker.file_import_edges(guard.project_map))
    assert edges == [
        (CORE + "AbstractQuery.kt", DIALECT),
        (DIALECT, CORE + "Functions.kt"),
        (DIALECT, CORE + "Table.kt"),
        ("core/src/main/kotlin/org/acme/vendors/Plain.kt", CORE + "Table.kt"),
    ]
    assert guard._checker.detect_file_cycles(guard.project_map) == []


def test_graph_json_has_no_link_for_a_project_wildcard_that_links_to_no_file(tmp_path):
    external = "core/src/main/kotlin/org/acme/app/External.kt"
    root = _write(tmp_path, dict(WILDCARD_PROJECT, **{external: (
        "package org.acme.app\n\nimport kotlinx.coroutines.*\nimport java.util.UUID\n\nclass External(val id: UUID)\n")}))
    project_map = ProjectScanner(root, "kotlin", gitignore=None).scan()
    graph = DataSync(str(root))._to_graph_json(project_map)

    def targets(*sources):
        return sorted(link["target"] for link in graph["links"]
                      if link["relation"] == "imports" and link["source"] in sources)

    # The project package org.acme.core declares nothing Nothing.kt uses: no link, and no dangling import string
    assert targets(DIALECT, NOTHING) == [CORE + "Functions.kt", CORE + "Table.kt"]
    # An external import keeps the import string as its target, as before
    assert targets(external) == ["java.util.UUID", "kotlinx.coroutines.*"]


def test_the_layer_check_judges_a_wildcard_import_by_its_whole_package(tmp_path):
    rules = ('layers:\n  - name: core\n    pattern: "core/src/main/kotlin/org/acme/core/**"\n'
             '  - name: app\n    pattern: "core/src/main/kotlin/org/acme/app/**"\n    forbidden_dependencies: [core]\n')
    guard = Headrace(str(_write(tmp_path, {**WILDCARD_PROJECT, ".headrace/rules.yaml": rules})), language="kotlin")
    assert [(v.line, v.message) for v in guard.check_file(NOTHING).violations if v.type == "dependency"] == [
        (3, "dependency from the 'app' layer on the 'core' layer is forbidden (org.acme.core.*)")]
