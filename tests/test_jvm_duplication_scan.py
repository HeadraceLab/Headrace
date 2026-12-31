"""Duplicate detection for Java and Kotlin, continued: what takes part (Kotlin type aliases, extension functions
compared by receiver, private and internal declarations, Java types that are not public, deprecated types) and the
scan entries the index reads (top-level types, what takes part, entries of an earlier program).

Split out of tests/test_jvm_duplication.py, whose module docstring describes the rules.
"""
import os
import time

import pytest

from headrace.checkers.duplication import DuplicationChecker
from headrace.scanner import FileInfo, ProjectScanner
from headrace.scanning import ProjectScanning

from _jvm_duplication import (_project, _duplicates, _class_defined_in, _function_defined_in, MODEL_USER, DTO_USER,
                              FILES, GENERATED_USER)
import _cache_tokens


# ---------- What takes part ----------

def test_kotlin_type_aliases_take_no_part(tmp_path):
    """An alias re-exports a type (the usual way to move a class to another package), so it is no second class"""
    alias = "src/main/kotlin/com/acme/api/Aliases.kt"
    ids_a, ids_b = "src/main/kotlin/a/Ids.kt", "src/main/kotlin/b/Ids.kt"
    guard = _project(tmp_path, {
        MODEL_USER: FILES[MODEL_USER],
        alias: "package com.acme.api\n\n@Deprecated(\"moved\")\ntypealias User = com.acme.model.User\n",
        ids_a: "package a\n\ntypealias UserId = String\n", ids_b: "package b\n\ntypealias UserId = Long\n",
    }, marker="settings.gradle.kts")
    for rel in (MODEL_USER, alias, ids_a, ids_b):
        assert _duplicates(guard, rel) == [], rel


def test_kotlin_extension_functions_are_compared_by_receiver(tmp_path):
    entity, dto = "src/main/kotlin/com/x/persistence/UserMapper.kt", "src/main/kotlin/com/x/api/UserMapper.kt"
    same, plain = "src/main/kotlin/com/x/text/Slug.kt", "src/main/kotlin/com/x/util/Slug.kt"
    guard = _project(tmp_path, {
        entity: "package com.x.persistence\n\nfun UserEntity.toDomain(): User = User(name)\n",
        dto: "package com.x.api\n\nfun UserDto.toDomain(): User = User(name)\n",
        same: "package com.x.text\n\nfun List<String>?.toSlug(): String = \"\"\nfun Title.slugify() = 1\n",
        plain: "package com.x.util\n\nfun kotlin.collections.List<Int>.toSlug(): String = \"\"\nfun slugify() = 2\n",
    }, marker="settings.gradle.kts")
    assert _duplicates(guard, entity) == [] and _duplicates(guard, dto) == []
    assert _duplicates(guard, same) == [(3, _function_defined_in("toSlug", plain)),
                                        (4, _function_defined_in("slugify", plain))]
    assert _duplicates(guard, plain) == [(3, _function_defined_in("toSlug", same)),
                                         (4, _function_defined_in("slugify", same))]


@pytest.mark.parametrize("modifier", ["private", "internal"])
def test_kotlin_private_and_internal_top_level_declarations_take_no_part(tmp_path, modifier):
    a, b = "src/main/kotlin/com/x/a/Format.kt", "src/main/kotlin/com/x/b/Format.kt"
    guard = _project(tmp_path, {
        a: f"package com.x.a\n\n{modifier} fun format(s: String) = s\n{modifier} class Cache\n"
           f"{modifier} data class Entry(val k: String)\n{modifier} object Registry\n",
        b: "package com.x.b\n\nfun format(s: String) = s\nclass Cache\ndata class Entry(val k: String)\n"
           "object Registry\n",
    }, marker="settings.gradle.kts")
    assert _duplicates(guard, a) == [] and _duplicates(guard, b) == []


def test_kotlin_private_and_internal_declarations_with_annotations_after_the_modifier_take_no_part(tmp_path):
    a, b = "src/main/kotlin/com/x/a/Ids.kt", "src/main/kotlin/com/x/b/Ids.kt"
    guard = _project(tmp_path, {
        a: 'package com.x.a\n\nprivate @JvmName("helperName") fun helper() = 1\n'
           "internal @JvmInline value class Id(val v: Int)\n",
        b: "package com.x.b\n\nfun helper() = 2\n@JvmInline value class Id(val v: Int)\n",
    }, marker="settings.gradle.kts")
    assert _duplicates(guard, a) == [] and _duplicates(guard, b) == []


def test_java_types_that_are_not_public_take_no_part(tmp_path):
    c, d = "src/main/java/com/x/c/Tree.java", "src/main/java/com/x/d/Graph.java"
    guard = _project(tmp_path, {
        c: "package com.x.c;\n\npublic class Tree {}\nclass Node {}\n",
        d: "package com.x.d;\n\npublic class Graph {}\nfinal class Node {}\n",
        "src/main/java/com/x/e/Node.java": "package com.x.e;\n\npublic class Node {}\n",
    })
    assert _duplicates(guard, c) == [] and _duplicates(guard, d) == []
    assert _duplicates(guard, "src/main/java/com/x/e/Node.java") == []


def test_deprecated_top_level_types_take_no_part(tmp_path):
    """A deprecated type is usually the forwarding class left behind when a type moved"""
    old_java, old_kotlin = "src/main/java/com/x/old/User.java", "src/main/kotlin/com/x/legacy/User.kt"
    guard = _project(tmp_path, {
        MODEL_USER: FILES[MODEL_USER],
        old_java: "package com.x.old;\n\n@Deprecated\npublic class User extends com.acme.model.User {}\n",
        old_kotlin: "package com.x.legacy\n\n@Deprecated(\"Use the model\", level = DeprecationLevel.WARNING)\n"
                    "open class User\n",
    })
    for rel in (MODEL_USER, old_java, old_kotlin):
        assert _duplicates(guard, rel) == [], rel


def test_kotlin_public_declarations_with_other_modifiers_take_part(tmp_path):
    a, b = "src/main/kotlin/com/x/a/Shapes.kt", "src/main/kotlin/com/x/b/Shapes.kt"
    guard = _project(tmp_path, {
        a: "package com.x.a\n\npublic data class Circle(val r: Int)\ninline fun area() = 1\n",
        b: "package com.x.b\n\n@Serializable\nsealed class Circle\npublic suspend fun area() = 2\n",
    }, marker="settings.gradle.kts")
    assert _duplicates(guard, a) == [(3, _class_defined_in("Circle", b)), (4, _function_defined_in("area", b))]


# ---------- The scan entries the index reads ----------

ENTRY_FILES = {
    "src/main/java/a/Tree.java": ("package a;\n\npublic class Tree {\n    static class Node {}\n}\n"
                                  "interface Visitor {}\n"),
    "src/main/kotlin/b/Shapes.kt": ("package b\n\nclass Circle {\n    class Center\n    companion object\n}\n"
                                    "object Registry\nfun area() = 1\n"),
    "gen/c/UserProto.java": GENERATED_USER.replace("com.acme.proto", "c"),
    "tools/x.py": "class Tool:\n    pass\n",
    "cmd/main.go": "package main\n\ntype Server struct{}\n",
}


def _scan_entries(tmp_path, use_tree_sitter=False):
    root = tmp_path / "proj"
    root.mkdir(exist_ok=True)
    (root / "pom.xml").write_text("", encoding="utf-8")
    for rel, text in ENTRY_FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    scanner = ProjectScanner(root, "java", gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    return {entry["path"]: entry for entry in scanner.scan()["files"]}


@pytest.mark.parametrize("use_tree_sitter", [False, True])
def test_jvm_entries_record_their_top_level_types_and_whether_they_are_generated(tmp_path, use_tree_sitter):
    entries = _scan_entries(tmp_path, use_tree_sitter)
    tree, shapes, proto = (entries[p] for p in ("src/main/java/a/Tree.java", "src/main/kotlin/b/Shapes.kt",
                                                "gen/c/UserProto.java"))
    assert (tree["classes"], tree["top_level_types"], tree["generated"]) == (
        ["Tree", "Node", "Visitor"], ["Tree", "Visitor"], False)
    assert (shapes["classes"], shapes["top_level_types"], shapes["generated"]) == (
        ["Circle", "Center", "Companion", "Registry"], ["Circle", "Registry"], False)
    assert (proto["top_level_types"], proto["generated"]) == (["User"], True)


def test_jvm_entries_record_what_takes_part_in_duplicate_detection(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "settings.gradle.kts").write_text("", encoding="utf-8")
    files = {
        "src/main/java/a/Tree.java": "package a;\n\npublic class Tree {}\nclass Node {}\n@Deprecated\npublic class Old {}\n",
        "src/main/kotlin/b/Shapes.kt": ("package b\n\nclass Circle\nprivate class Cache\ninternal object Registry\n"
                                        "typealias Radius = Int\nfun area() = 1\nprivate fun helper() = 2\n"
                                        "fun Circle.scale(f: Int) = this\nfun Map<String, List<Int>>?.total() = 0\n"
                                        "fun (() -> Unit).twice() {}\n"),
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    entries = {entry["path"]: entry for entry in ProjectScanner(root, "kotlin", gitignore=None).scan()["files"]}
    tree, shapes = entries["src/main/java/a/Tree.java"], entries["src/main/kotlin/b/Shapes.kt"]
    assert tree["top_level_types"] == ["Tree", "Node", "Old"] and tree["exported_types"] == ["Tree"]
    assert tree["exported_functions"] == []
    assert shapes["top_level_types"] == ["Circle", "Cache", "Registry", "Radius"]
    assert shapes["exported_types"] == ["Circle"]
    assert shapes["top_level_functions"] == ["area", "helper", "scale", "total", "twice"]
    assert shapes["exported_functions"] == [["area", ""], ["scale", "Circle"], ["total", "Map"],
                                            ["twice", "()->Unit"]]


def test_other_entries_record_neither_field(tmp_path):
    entries = _scan_entries(tmp_path)
    for rel in ("tools/x.py", "cmd/main.go"):
        for key in ("top_level_types", "generated", "exported_types", "exported_functions"):
            assert key not in entries.get(rel, {}), (rel, key)


def _cached_project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pom.xml").write_text("", encoding="utf-8")
    past = time.time() - 3600
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))  # only a file whose mtime lies well in the past is reused from the scan caches
    return root


def test_entries_written_before_the_top_level_types_were_recorded_are_parsed_again(tmp_path):
    root = _cached_project(tmp_path)
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("top_level_types", None)
        entry.pop("generated", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "java", gitignore=None).project_map
        ProjectScanning(root, "java", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "java", gitignore=None).project_map, ProjectScanning(root, "java", gitignore=None).scan_parallel()):
        entry = next(entry for entry in project_map["files"] if entry["path"] == MODEL_USER)
        assert (entry["top_level_types"], entry["generated"]) == (["User"], False)


def test_entries_written_before_the_exported_names_were_recorded_are_parsed_again(tmp_path):
    root = _cached_project(tmp_path)
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("exported_types", None)
        entry.pop("exported_functions", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "java", gitignore=None).project_map
        ProjectScanning(root, "java", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "java", gitignore=None).project_map, ProjectScanning(root, "java", gitignore=None).scan_parallel()):
        entry = next(entry for entry in project_map["files"] if entry["path"] == MODEL_USER)
        assert (entry["exported_types"], entry["exported_functions"]) == (["User"], [])


def test_the_index_leaves_out_what_the_entries_do_not_export():
    project_map = {"files": [
        {"path": "a/User.kt", "language": "kotlin", "package": "a", "top_level_types": ["User", "Id"],
         "exported_types": ["User"], "top_level_functions": ["slug", "fmt"], "exported_functions": [["slug", "Title"]],
         "generated": False},
    ]}
    checker = DuplicationChecker("kotlin")
    assert checker._type_index(project_map) == {"User": {"a/User.kt"}}
    found = checker.check("package b\n\nclass Id\nfun fmt() = 1\nfun Name.slug() = 2\nfun slug() = 3\n",
                          project_map, "b/Id.kt")
    assert [(v.line, v.message) for v in found] == [(6, _function_defined_in("slug", "a/User.kt"))]


def test_scan_caches_keep_the_top_level_types(tmp_path):
    root = _cached_project(tmp_path)
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(root, "java", gitignore=None).project_map, ProjectScanning(root, "java", gitignore=None).scan_parallel()):
            entry = next(entry for entry in project_map["files"] if entry["path"] == DTO_USER)
            assert (entry["top_level_types"], entry["generated"]) == (["User"], False)


def test_the_index_reads_the_top_level_types_and_the_package_of_each_entry():
    project_map = {"files": [
        {"path": "a/User.java", "language": "java", "package": "a", "classes": ["User", "Node"],
         "top_level_types": ["User"], "top_level_functions": [], "generated": False},
        {"path": "b/User.kt", "language": "kotlin", "package": "b", "classes": ["User"], "top_level_types": ["User"],
         "top_level_functions": ["slugify"], "generated": False},
        {"path": "c/Node.java", "language": "java", "package": "c", "classes": ["Node"], "top_level_types": ["Node"],
         "top_level_functions": [], "generated": True},
        {"path": "d/Old.java", "language": "java", "classes": ["Old"]},
        # An entry that records no package is taken to be in the default package
        {"path": "e/User.java", "language": "java", "top_level_types": ["User"]},
    ]}
    checker = DuplicationChecker("java")
    assert checker._type_index(project_map) == {"User": {"a/User.java", "b/User.kt", "e/User.java"}}
    assert checker._index(project_map) == {"slugify": {"b/User.kt"}}
    found = checker.check("package c;\n\npublic class User {}\n", project_map, "c/User.java")
    assert [(v.line, v.message) for v in found] == [
        (3, _class_defined_in("User", "a/User.java", "b/User.kt", "e/User.java"))]
    found = checker.check("public class User {}\n", project_map, "f/User.java")
    assert [(v.line, v.message) for v in found] == [(1, _class_defined_in("User", "a/User.java", "b/User.kt"))]
