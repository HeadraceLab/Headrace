"""Swift scan entries (scanner.ProjectScanner._extract_swift).

The functions, types, constants and imports of a .swift file always come from the regex rules of swift_symbols, with
or without tree-sitter (an installed grammar does not divert them), so both give the same entry apart from
function_lines: functions the base names of every function kind in source order (repeated for overloads),
top_level_functions the free functions, classes every type kind but extension, constants the file-level and static
lets and the enum cases as <Enum>.<case>, imports the directives as swift_symbols records them (testable:, exported:,
struct: and the other declaration prefixes), exported_types and top_level_types as [name, access], gated_types as
[name, line, gates] for the types that take part in duplicates under #if, exported_functions empty, generated,
referenced_names and qualified_references (both None above the bound). There is no module field: the module model
holds every file's module.
"""
from pathlib import Path

import pytest

from headrace import scanning
from headrace.scanner import ProjectScanner

import _cache_tokens

SOURCE = '''import Foundation
@testable import App
@_exported import Core
import struct Darwin.timeval

public let maxCount = 10

public final class Service: Base {
    public static let shared = Service()
    enum Kind { case fast, slow }
    init() {}
    func load(_ id: String) -> User { func helper() {}; return User(id) }
    func load(into x: inout Int) {}
    static func == (a: Service, b: Service) -> Bool { true }
}

extension Service {
    func more() -> Order.Line { Order.Line() }
}

#if os(Linux)
struct Platform {}
#else
struct Platform {}
#endif

func freeFunction() {}
fileprivate struct Hidden {}
'''


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _entry(root: Path, rel: str, use_tree_sitter: bool = False):
    scanner = ProjectScanner(root, "swift", gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    result = scanner.scan()
    entry = next(e for e in result["files"] if e["path"] == rel)
    return entry, result["imports"][rel]


def test_the_entry_of_a_swift_file(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/Service.swift": SOURCE})
    entry, imports = _entry(root, "Sources/App/Service.swift")
    assert entry["language"] == "swift"
    assert entry["functions"] == ["init", "load", "helper", "load", "==", "more", "freeFunction"]
    assert entry["top_level_functions"] == ["freeFunction"]
    assert entry["classes"] == ["Service", "Kind", "Platform", "Platform", "Hidden"]
    assert entry["constants"] == ["maxCount", "shared", "Service.Kind.fast", "Service.Kind.slow"]
    assert imports == ["Foundation", "testable:App", "exported:Core", "struct:Darwin.timeval"]
    assert entry["exported_types"] == [["Service", "public"], ["Platform", "internal"], ["Platform", "internal"],
                                       ["Hidden", "fileprivate"]]
    assert entry["exported_functions"] == []
    assert entry["top_level_types"] == [["Service", "public"], ["Platform", "internal"], ["Platform", "internal"],
                                        ["Hidden", "fileprivate"]]
    assert entry["gated_types"] == [["Platform", 22, [[21, 0, "os(Linux)"]]],
                                    ["Platform", 24, [[21, 1, "!(os(Linux))"]]]]
    assert entry["generated"] is False
    assert entry["referenced_names"] == ["Base", "Bool", "Int", "Order", "String", "User"]
    assert entry["qualified_references"] == [["Order", "Line"]]
    assert "module" not in entry and "gated_functions" not in entry
    assert set(entry["function_lines"]) == {"init", "load", "helper", "more", "freeFunction"}


def test_test_code_exports_no_types_and_generated_files_say_so(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Tests/AppTests/ATests.swift": "final class ATests {}\n",
                             "Sources/App/Gen.swift": "// DO NOT EDIT\nstruct G {}\n"})
    entry, _ = _entry(root, "Tests/AppTests/ATests.swift")
    assert entry["exported_types"] == [] and entry["top_level_types"] == [["ATests", "internal"]]
    generated, _ = _entry(root, "Sources/App/Gen.swift")
    assert generated["generated"] is True and generated["exported_types"] == []


def test_an_installed_grammar_does_not_divert_the_entry(tmp_path, monkeypatch):
    """Mutant: _extract_swift missing from _extract_symbols lets a loaded grammar's generic branch write the entry"""
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/Service.swift": SOURCE})
    plain, _ = _entry(root, "Sources/App/Service.swift")

    class Grammar:
        def parse_file(self, path, content):
            raise AssertionError("the generic tree-sitter branch was reached")

        def supports_file(self, path):
            return True

    scanner = ProjectScanner(root, "swift", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = Grammar(), True
    monkeypatch.setattr("headrace.scanner.declared_function_report", lambda *args, **kwargs: ({}, None, 0))
    entry = next(e for e in scanner.scan()["files"] if e["path"] == "Sources/App/Service.swift")
    assert {key: value for key, value in entry.items() if key != "function_lines"} == \
        {key: value for key, value in plain.items() if key != "function_lines"}


def test_entries_of_the_earlier_swift_records_are_parsed_again(tmp_path):
    """R2R-5 (Addendum 7): a cache an earlier program wrote holds Swift records of the earlier rules (a generic
    parameter name left out file-wide), and is not reused"""
    import os
    import time
    import pytest
    from headrace.scanner import FileInfo
    code = "func request(parameters: Parameters?) {}\nfunc encode<Parameters: Encodable>(_ p: Parameters) {}\n"
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/Session.swift": code})
    past = time.time() - 3600
    os.utime(root / "Sources/App/Session.swift", (past, past))
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        if entry.get("referenced_names"):
            entry["referenced_names"] = [name for name in entry["referenced_names"] if name != "Parameters"]
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        scanning.ProjectScanning(root, "swift", gitignore=None).project_map
        scanning.ProjectScanning(root, "swift", gitignore=None).scan_parallel()
    for project_map in (scanning.ProjectScanning(root, "swift", gitignore=None).project_map,
                        scanning.ProjectScanning(root, "swift", gitignore=None).scan_parallel()):
        entry = next(e for e in project_map["files"] if e["path"] == "Sources/App/Session.swift")
        assert entry["referenced_names"] == ["Encodable", "Parameters"]


def test_referenced_names_above_the_bound_are_left_out(tmp_path):
    from headrace.swift_symbols import MAX_REFERENCED_NAMES
    code = "\n".join(f"let v{i} = T{i}.x" for i in range(MAX_REFERENCED_NAMES + 1)) + "\n"
    root = _write(tmp_path, {"Package.swift": "", "Sources/A/a.swift": code})
    entry, _ = _entry(root, "Sources/A/a.swift")
    assert "referenced_names" not in entry and "qualified_references" not in entry


def test_a_warm_start_restores_the_swift_fields(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/Service.swift": SOURCE})
    first = scanning.ProjectScanning(root, "swift", gitignore=None).project_map
    second = scanning.ProjectScanning(root, "swift", gitignore=None).project_map
    assert first["files"] == second["files"]


# ---------- member references and declarations (follow-up items 12 and 16) ----------

MEMBERS_SOURCE = ('import Core\n'
                  'public enum Mode { case fast, slow }\n'
                  'public extension Int {\n    func doubled() -> Int { self * 2 }\n}\n'
                  'public func helper() -> Mode { return .fast }\n'
                  'let x = 3.doubled()\nlet y = helper()\n')


def test_the_entry_records_the_member_references_and_declarations(tmp_path):
    """Items 12 and 16: member_calls and function_calls (the lower-case names the file calls as .name( and name(),
    implicit_members (the names it writes as .name) and declared_members (its extension members, free functions,
    methods and enum cases), each read back from the cache unchanged (mutants: a field missing from the entry; a
    field missing from the cache reader)"""
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/Members.swift": MEMBERS_SOURCE})
    entry, _ = _entry(root, "Sources/App/Members.swift")
    assert entry["member_calls"] == ["doubled"] and entry["function_calls"] == ["helper"]
    assert entry["implicit_members"] == ["fast"]
    assert entry["declared_members"] == [["Mode.fast", "public", "case"], ["Mode.slow", "public", "case"],
                                         ["doubled", "public", "extension"], ["helper", "public", "func"]]
    for _ in range(2):
        project_map = scanning.ProjectScanning(root, "swift", gitignore=None).scan_parallel()
        cached = next(e for e in project_map["files"] if e["path"] == "Sources/App/Members.swift")
        for key in ("member_calls", "function_calls", "implicit_members", "declared_members"):
            assert cached[key] == entry[key]


def test_member_references_above_the_bound_are_left_out(tmp_path):
    """A file that writes more implicit members than the bound records no implicit_members, and its other fields
    stay"""
    from headrace.swift_symbols import MAX_REFERENCED_NAMES
    code = "\n".join(f"let v{i} = .c{i}" for i in range(MAX_REFERENCED_NAMES + 1)) + "\n"
    root = _write(tmp_path, {"Package.swift": "", "Sources/A/a.swift": code})
    entry, _ = _entry(root, "Sources/A/a.swift")
    assert "implicit_members" not in entry and entry["member_calls"] == []
    assert entry["declared_members"] == [] and entry["referenced_names"] == []


def test_entries_without_the_member_fields_are_parsed_again(tmp_path):
    """Items 12 and 16: a cache an earlier program wrote holds Swift records without the member fields, and is not
    reused"""
    import os
    import time
    from headrace.scanner import FileInfo
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/Members.swift": MEMBERS_SOURCE})
    past = time.time() - 3600
    os.utime(root / "Sources/App/Members.swift", (past, past))
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        for key in ("member_calls", "function_calls", "implicit_members", "declared_members"):
            entry.pop(key, None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        scanning.ProjectScanning(root, "swift", gitignore=None).project_map
        scanning.ProjectScanning(root, "swift", gitignore=None).scan_parallel()
    for project_map in (scanning.ProjectScanning(root, "swift", gitignore=None).project_map,
                        scanning.ProjectScanning(root, "swift", gitignore=None).scan_parallel()):
        entry = next(e for e in project_map["files"] if e["path"] == "Sources/App/Members.swift")
        assert entry["implicit_members"] == ["fast"]


def test_the_scoped_family_files_hold_the_xcode_project_files(tmp_path):
    """Design 2026-11-06 section 4: the Swift family index watches project.pbxproj beside the manifests, so the
    scoped mode and the single-file fallback see an edit of it; the .xcodeproj directory is entered, xcuserdata (per-user
    state) is not, and a file merely named like it elsewhere counts by name (mutant: manifests only)"""
    from headrace.core import CoreChecker
    for rel in ("App/A.swift", "Package.swift", "App.xcodeproj/project.pbxproj",
                "App.xcodeproj/xcuserdata/me.xcuserdatad/project.pbxproj", "App.xcodeproj/project.pbxproj.bak",
                "Notes/myproject.pbxproj"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("", encoding="utf-8")
    assert CoreChecker(tmp_path, "swift", {}, gitignore=None)._family_files("swift") == [
        "App.xcodeproj/project.pbxproj", "App/A.swift", "Package.swift"]
