"""The Java and Kotlin recognizer (headrace.jvm_symbols): identifiers beyond ASCII, the scan entries of Java
and Kotlin files and the scan caches of earlier formats (split out of tests/test_jvm_symbols.py, whose
docstring describes the rules)."""
import os
import re
import time
from pathlib import Path

import pytest

from headrace import kotlin_symbols as kotlin
from headrace.jvm_symbols import jvm_symbols
from headrace.scanner import FileInfo
from headrace.scanning import ProjectScanning

from _jvm_symbols import JAVA, KOTLIN, PROPERTIES, _scan
import _cache_tokens


# ---------- identifiers beyond ASCII ----------

UNICODE_JAVA = """package se.ärenden;

public class Ärende {
    static final int Ö_MAX = 1;
    public Ärende() {}
    void größe() {}
    void ñandu() {}
    void get$Value() {}
    int $count() { return 0; }
    Åtgärd åtgärd() { return null; }
    class Outer$Inner {
        void inner() {}
    }
}

class Æble {}
"""

UNICODE_KOTLIN = """package se.ärenden

class Ärende {
    fun översikt() {}
    fun ñandu() {}
}

object Æble
interface Åtgärd
typealias Översikt = String
const val Ö_MAX = 1
fun översikt(): Int = 0
fun Ärende.ärende() {}
"""


def test_java_identifiers_may_start_with_a_non_ascii_letter_or_hold_a_dollar():
    found = jvm_symbols(UNICODE_JAVA, "java")
    assert [(t.name, t.top_level) for t in found.types] == [("Ärende", True), ("Outer$Inner", False),
                                                            ("Æble", True)]
    assert [(f.name, f.constructor) for f in found.functions] == [
        ("Ärende", True), ("größe", False), ("ñandu", False), ("get$Value", False), ("$count", False),
        ("åtgärd", False), ("inner", False)]
    assert [c.name for c in found.constants] == ["Ö_MAX"]


def test_kotlin_identifiers_may_start_with_a_non_ascii_letter():
    found = jvm_symbols(UNICODE_KOTLIN, "kotlin")
    assert [(t.name, t.kind, t.top_level) for t in found.types] == [
        ("Ärende", "class", True), ("Æble", "object", True), ("Åtgärd", "interface", True),
        ("Översikt", "typealias", True)]
    assert [(f.name, f.top_level) for f in found.functions] == [
        ("översikt", False), ("ñandu", False), ("översikt", True), ("ärende", True)]
    assert [c.name for c in found.constants] == ["Ö_MAX"]


def _measures_jvm(use_tree_sitter: bool) -> bool:
    """Whether a scan with use_tree_sitter measures Java and Kotlin functions in this environment"""
    from headrace.tree_sitter_parser import get_tree_sitter_parser
    parser = get_tree_sitter_parser()
    return use_tree_sitter and parser.is_available() and {"java", "kotlin"} <= set(parser.get_supported_languages())


def _assert_kotlin_entry(kotlin):
    """The asserts on the Kotlin entry of test_scan_entries_of_jvm_files"""
    assert kotlin["language"] == "kotlin" and kotlin["package"] == "org.example.pipeline"
    assert kotlin["functions"] == ["call", "f", "create", "processEvents", "localHelper", "build", "shout",
                                   "second", "rf", "adds two numbers", "main", "run"]
    assert kotlin["top_level_functions"] == ["shout", "second", "rf", "adds two numbers", "main"]
    assert kotlin["exported_functions"] == [["shout", "String"], ["second", "List"], ["adds two numbers", ""],
                                            ["main", ""]]
    assert kotlin["top_level_properties"] == ["MAX_RETRIES", "defaultName"]
    assert kotlin["top_level_types"] == ["AnomalyRecord", "Callback", "Singleton", "Mode", "Shape", "Audit",
                                         "Pipeline", "Factory"]
    assert kotlin["file_facade"] == "Pipelines"
    assert kotlin["classes"] == ["AnomalyRecord", "Callback", "Singleton", "Mode", "Shape", "Audit", "Pipeline",
                                 "Companion", "Factory", "Builder"]
    assert kotlin["generated"] is False


@pytest.mark.parametrize("project", ["java", "kotlin"])
def test_scan_entries_of_jvm_files(tmp_path, project):
    (tmp_path / "ArchitectureManager.java").write_text(JAVA, encoding="utf-8")
    (tmp_path / "Pipeline.kt").write_text(KOTLIN, encoding="utf-8")
    for use_tree_sitter in (False, True):
        project_map = _scan(tmp_path, project, use_tree_sitter)
        entries = {entry["path"]: entry for entry in project_map["files"]}
        java = entries["ArchitectureManager.java"]
        assert java == {
            "path": "ArchitectureManager.java", "language": "java", "lines": JAVA.count("\n"),
            "package": "com.example.guard",
            "functions": ["ArchitectureManager", "run", "collect", "names", "nativeCall", "Point", "audit", "enabled",
                          "value"],
            "classes": ["ArchitectureManager", "Mode", "Point", "Auditor", "Audit"],
            "top_level_types": ["ArchitectureManager", "Auditor", "Audit"],
            "exported_types": ["ArchitectureManager"],
            "exported_functions": [],
            "generated": False,
            "top_level_functions": [],
            "top_level_properties": [],
            "file_facade": "",
            "function_lines": java["function_lines"],
            "nested_functions": {}, "own_function_lines": {},
            # The file has a wildcard import: the names it uses (tests/test_jvm_wildcards.py)
            "referenced_names": java["referenced_names"],
            # The body hashes of the measured functions, with tree-sitter only (tests/test_content_hash_scan.py)
            **({"content_hashes": java["content_hashes"]} if "content_hashes" in java else {}),
            **({"test_code": java["test_code"]} if "test_code" in java else {}),
        }
        assert ("content_hashes" in java) == _measures_jvm(use_tree_sitter)
        assert "Auditor" in java["referenced_names"] and java["referenced_names"] == sorted(java["referenced_names"])
        # The symbols are the same with or without tree-sitter, which only measures the functions (tests/test_jvm_sizes.py)
        for entry in (java, entries["Pipeline.kt"]):
            assert set(entry["function_lines"]) == set(entry["functions"])
            lengths = set(entry["function_lines"].values())
            assert (min(lengths) >= 1) if _measures_jvm(use_tree_sitter) else lengths == {0}, entry
        kotlin = entries["Pipeline.kt"]
        _assert_kotlin_entry(kotlin)
        assert project_map["imports"]["ArchitectureManager.java"] == [
            "java.util.List", "java.util.*", "java.util.Collections.emptyList"]
        assert project_map["imports"]["Pipeline.kt"] == [
            "kotlin.math.sqrt", "kotlinx.coroutines.flow.*", "org.example.util.Helper"]


def test_a_jvm_file_without_package_records_an_empty_one(tmp_path):
    (tmp_path / "A.kt").write_text("fun main() {}\n", encoding="utf-8")
    assert _scan(tmp_path, "kotlin", False)["files"][0]["package"] == ""


def test_other_languages_record_no_package(tmp_path):
    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "b.go").write_text("package b\n\nfunc G() {}\n", encoding="utf-8")
    for entry in _scan(tmp_path, "go", False)["files"]:
        assert "package" not in entry and "top_level_properties" not in entry, entry


def test_scan_entry_of_kotlin_properties(tmp_path):
    (tmp_path / "Props.kt").write_text(PROPERTIES, encoding="utf-8")
    entry = _scan(tmp_path, "kotlin", False)["files"][0]
    assert entry["top_level_properties"] == ["MAX", "defaultName", "counter", "lazyValue", "lastChar", "second",
                                             "shared", "late", "odd name"]


def _old_file(path: Path, text: str) -> None:
    """Only a file whose mtime lies well in the past is reused from the scan caches"""
    path.write_text(text, encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))


def test_entries_of_the_earlier_jvm_extraction_are_parsed_again(tmp_path):
    (tmp_path / "pom.xml").write_text("", encoding="utf-8")
    _old_file(tmp_path / "App.java", "package a;\nclass App { void run() {} }\n")
    original = FileInfo.to_entry

    def earlier_extraction(self):
        entry = original(self)
        entry.pop("package", None)
        entry["top_level_functions"] = list(entry["functions"])
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier_extraction)
        ProjectScanning(tmp_path, "java", gitignore=None).project_map
        ProjectScanning(tmp_path, "java", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "java", gitignore=None).project_map, ProjectScanning(tmp_path, "java", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["package"] == "a" and entry["top_level_functions"] == []


def test_scan_caches_keep_the_package(tmp_path):
    _old_file(tmp_path / "App.kt", "package a.b\n\nval limit = 1\nfun main() {}\n")
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                            ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
            entry = project_map["files"][0]
            assert entry["package"] == "a.b" and entry["top_level_functions"] == ["main"]
            assert entry["top_level_properties"] == ["limit"]


def test_entries_without_the_kotlin_properties_are_parsed_again(tmp_path):
    _old_file(tmp_path / "App.kt", "package a\n\nval limit = 1\n")
    original = FileInfo.to_entry

    def propertyless(self):
        entry = original(self)
        entry.pop("top_level_properties", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", propertyless)
        ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map
        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        assert project_map["files"][0]["top_level_properties"] == ["limit"]


def test_entries_without_the_kotlin_type_aliases_are_parsed_again(tmp_path):
    _old_file(tmp_path / "Ids.kt", "package a\n\ntypealias UserId = String\nclass User\n")
    original = FileInfo.to_entry

    def aliasless(self):
        entry = original(self)
        entry["classes"] = [name for name in entry["classes"] if name != "UserId"]
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", aliasless)
        ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map
        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        assert project_map["files"][0]["classes"] == ["UserId", "User"]


def _without_types(entry):
    entry.pop("top_level_types", None)
    entry.pop("generated", None)
    return entry


def _without_properties_and_aliases(entry):
    entry.pop("top_level_properties", None)
    entry["classes"] = [name for name in entry["classes"] if name != "UserId"]
    return entry


@pytest.mark.parametrize("earlier", [_without_types, _without_properties_and_aliases])
def test_entries_of_either_parallel_branch_format_are_parsed_again(tmp_path, earlier):
    _old_file(tmp_path / "Ids.kt", "package a\n\ntypealias UserId = String\nval limit = 1\nclass User\n")
    original = FileInfo.to_entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", lambda self: earlier(original(self)))
        ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map
        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert (entry.get("top_level_properties"), entry["classes"], entry.get("top_level_types"),
                entry.get("generated")) == (["limit"], ["UserId", "User"], ["UserId", "User"], False)


def _without_file_facade(entry):
    entry.pop("file_facade", None)
    return entry


def _without_generated(entry):
    entry.pop("generated", None)
    return entry


@pytest.mark.parametrize("earlier", [_without_file_facade, _without_generated])
def test_entries_of_either_resolution_branch_format_are_parsed_again(tmp_path, earlier):
    _old_file(tmp_path / "Ids.kt", "package a\n\nval limit = 1\nclass User\n")
    original = FileInfo.to_entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", lambda self: earlier(original(self)))
        ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map
        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert (entry.get("file_facade"), entry.get("generated"), entry["top_level_types"]) == ("IdsKt", False,
                                                                                                ["User"])


def test_entries_written_before_kotlin_imports_after_a_semicolon_are_parsed_again(tmp_path):
    _old_file(tmp_path / "App.kt", "package a; import b.Config\n\nclass App(val config: Config)\n")
    # The earlier rule: an import only at the start of a line
    line_start_imports = re.compile(r"^[ \t]*import[ \t]+((?:`[^`\n]+`|\w+)(?:\.(?:`[^`\n]+`|\w+))*(?:\.\*)?)[^\n]*",
                                    re.MULTILINE)
    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(kotlin, "_KOTLIN_IMPORT", line_start_imports)
        assert ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map["imports"]["App.kt"] == []
        ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map
        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        assert project_map["imports"]["App.kt"] == ["b.Config"]


def test_the_kotlin_import_rule_is_read_from_its_home_by_the_dangerous_call_reader():
    """A patch of kotlin_symbols._KOTLIN_IMPORT reaches the dangerous-call reader as well as the scanner"""
    from headrace.checkers.dangerous_calls import go_jvm
    code = "package a; import b.Config\n"
    line_start_imports = re.compile(r"^[ \t]*import[ \t]+((?:`[^`\n]+`|\w+)(?:\.(?:`[^`\n]+`|\w+))*(?:\.\*)?)[^\n]*",
                                    re.MULTILINE)
    assert go_jvm._jvm_imports(code, code, "kotlin") == [("b.Config", None)]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(kotlin, "_KOTLIN_IMPORT", line_start_imports)
        assert go_jvm._jvm_imports(code, code, "kotlin") == []


def test_entries_written_before_the_second_review_round_are_parsed_again(tmp_path):
    _old_file(tmp_path / "Handlers.kt", "package a\n\nfun Map<String, (Int) -> Unit>.call() {}\n"
                                        'private @JvmName("h") fun helper() = 1\n')
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry["functions"] = [name for name in entry["functions"] if name != "call"]
        entry["exported_functions"] = [[name, receiver] for name, receiver in entry["exported_functions"]
                                       if name != "call"] + [["helper", ""]]
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map
        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "kotlin", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "kotlin", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["functions"] == ["call", "helper"]
        assert entry["exported_functions"] == [["call", "Map"]]
