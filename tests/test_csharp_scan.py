"""C# scan entries (scanner.ProjectScanner._extract_csharp).

The namespace, functions, types, constants and usings of a .cs file always come from the regex rules of
csharp_symbols, with or without tree-sitter, so both give the same entry apart from function_lines, which tree-sitter
supplies: namespace is the first namespace the file declares, functions every function kind in source order
(methods, constructors, destructors as ~Name, operators as operator+, local functions), top_level_functions is empty
(C# has no free functions), classes every type kind, constants the const fields as Type.Name, imports the using
directives as csharp_symbols records them (static: and global: prefixes, aliases by their target), exported_types the
types that take part in duplicate detection as [name with the CLR arity suffix, namespace], exported_functions empty,
generated whether the file is generated (by content or by its name), referenced_names the upper-case names the file
uses (none above the bound). Only the functions with a body, operators excluded, are measured, and none of a generated
file. The tree-sitter C# rules extract no imports. The key of an entry holds the program that wrote it, so entries of the earlier C#
extraction are parsed again.
"""
import os
import time
from pathlib import Path

import pytest

from headrace.scanner import FileInfo, ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.tree_sitter_parser import TreeSitterParser, _TS_LANGUAGE_RULES

import _cache_tokens

SOURCE = '''using System;
using static System.Math;
using SB = System.Text.StringBuilder;
global using System.Linq;

namespace App.Services
{
    public partial class Partial { }

    [Serializable]
    public class OrderService<T> : IOrderService
    {
        public const int MaxItems = 10;
        private static readonly int Hidden = 1;

        public OrderService() { }
        ~OrderService() { }

        public Result<T> Place(Order order)
        {
            int Local() => 1;
            return default;
        }

        public abstract void Abstract();
        public static OrderService<T> operator +(OrderService<T> a, OrderService<T> b) => a;

        private class Nested { }
    }

    public interface IOrderService { void Validate(); }
    public enum Level { Low }
    public delegate void Handler(int x);
}
'''
CSPROJ = '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework></PropertyGroup></Project>\n'


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _entry(root: Path, rel: str, use_tree_sitter: bool):
    scanner = ProjectScanner(root, "csharp", gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    result = scanner.scan()
    entry = next(e for e in result["files"] if e["path"] == rel)
    return entry, result["imports"][rel]


def test_the_entry_of_a_csharp_file(tmp_path):
    root = _write(tmp_path, {"App.csproj": CSPROJ, "src/OrderService.cs": SOURCE})
    entry, imports = _entry(root, "src/OrderService.cs", False)
    assert entry["language"] == "csharp" and entry["lines"] == 34
    assert entry["namespace"] == "App.Services"
    assert entry["functions"] == ["OrderService", "~OrderService", "Place", "Local", "Abstract", "operator+", "Validate"]
    assert entry["top_level_functions"] == []
    assert entry["classes"] == ["Partial", "OrderService", "Nested", "IOrderService", "Level", "Handler"]
    assert entry["constants"] == ["OrderService.MaxItems"]
    assert imports == ["System", "static:System.Math", "System.Text.StringBuilder", "global:System.Linq"]
    assert entry["exported_types"] == [["OrderService`1", "App.Services", "public"],
                                       ["IOrderService", "App.Services", "public"], ["Level", "App.Services", "public"],
                                       ["Handler", "App.Services", "public"]]
    assert entry["exported_functions"] == []
    assert entry["generated"] is False
    # Fields, enum members and type parameters are not declared names, so Hidden, Low and T stay
    assert entry["referenced_names"] == ["Hidden", "Low", "Order", "Result", "Serializable", "T"]
    # Functions with a body, operators and bodiless declarations left out; 0 without tree-sitter
    assert entry["function_lines"] == {"OrderService": 0, "~OrderService": 0, "Place": 0, "Local": 0}
    assert "parse_error" not in entry and "warning" not in entry


def test_the_entry_records_the_members_of_each_enum_the_file_declares(tmp_path):
    """Follow-up item 6: enum_members holds [the qualified name (namespace, the holding type of a nested enum), the
    member names] for each enum; absent from an entry whose file declares none. Mutant: no field"""
    code = ("namespace App.Events;\npublic enum Level { Low, High }\n"
            "public class Holder { public enum Kind { A, B } }\npublic enum Empty { }\n")
    root = _write(tmp_path, {"App.csproj": CSPROJ, "src/Level.cs": code, "src/Plain.cs": "class Plain { }\n",
                             "src/Global.cs": "enum Top { One }\n"})
    entry, _ = _entry(root, "src/Level.cs", False)
    assert entry["enum_members"] == [["App.Events.Level", ["Low", "High"]], ["App.Events.Holder.Kind", ["A", "B"]],
                                     ["App.Events.Empty", []]]
    assert _entry(root, "src/Global.cs", False)[0]["enum_members"] == [["Top", ["One"]]]
    assert "enum_members" not in _entry(root, "src/Plain.cs", False)[0]


def test_a_doubly_nested_enum_is_keyed_by_every_type_that_holds_it(tmp_path):
    """Leftover row 10: the qualified name of a nested enum holds every type around it, outermost first (App.A.B.Level,
    not App.B.Level), and the one-level case keeps its key. Mutant: the immediate holder only"""
    code = ("namespace App;\npublic class A { public class B { public enum Level { Low, High } } }\n"
            "public class C { public enum Mode { On } }\n")
    root = _write(tmp_path, {"App.csproj": CSPROJ, "src/Levels.cs": code})
    assert _entry(root, "src/Levels.cs", False)[0]["enum_members"] == [["App.A.B.Level", ["Low", "High"]],
                                                                       ["App.C.Mode", ["On"]]]


def test_the_entry_is_the_same_with_and_without_tree_sitter_apart_from_the_lengths(tmp_path):
    root = _write(tmp_path, {"App.csproj": CSPROJ, "src/OrderService.cs": SOURCE})
    with_ts, imports_with = _entry(root, "src/OrderService.cs", True)
    without, imports_without = _entry(root, "src/OrderService.cs", False)
    assert set(with_ts.pop("function_lines")) == set(without.pop("function_lines"))
    assert with_ts == without and imports_with == imports_without


def test_a_generated_file_records_generated_and_measures_nothing(tmp_path):
    root = _write(tmp_path, {"App.csproj": CSPROJ, "src/Form1.Designer.cs": "partial class Form1 { void Init() { } }\n",
                             "src/Gen.cs": "// <auto-generated/>\nclass G { void M() {\n}\n}\n"})
    for rel in ("src/Form1.Designer.cs", "src/Gen.cs"):
        entry, _ = _entry(root, rel, True)
        assert entry["generated"] is True and entry["exported_types"] == []
        assert all(length == 0 for length in entry["function_lines"].values())


def test_a_test_file_exports_no_types(tmp_path):
    root = _write(tmp_path, {"App.csproj": CSPROJ, "test/TestDummies/Dummy.cs": "namespace D;\npublic class Dummy {}\n"})
    entry, _ = _entry(root, "test/TestDummies/Dummy.cs", False)
    assert entry["classes"] == ["Dummy"] and entry["exported_types"] == []


def test_referenced_names_above_the_bound_are_left_out(tmp_path):
    from headrace.csharp_symbols import MAX_REFERENCED_NAMES
    names = " ".join(f"N{i}" for i in range(MAX_REFERENCED_NAMES + 1))
    root = _write(tmp_path, {"App.csproj": CSPROJ, "src/Big.cs": "class A { void M() { " + names + " } }\n"})
    entry, _ = _entry(root, "src/Big.cs", False)
    assert "referenced_names" not in entry


def test_an_alias_of_a_type_that_is_no_name_is_no_import(tmp_path):
    root = _write(tmp_path, {"App.csproj": CSPROJ, "src/A.cs": "using P = (int x, int y);\nusing B = A.B;\nclass A {}\n"})
    assert _entry(root, "src/A.cs", False)[1] == ["A.B"]


def test_parse_csharp_gives_names_only():
    functions, classes, imports = ProjectScanner(Path("."), "csharp", gitignore=None)._parse_csharp(SOURCE)
    assert functions == ["OrderService", "~OrderService", "Place", "Local", "Abstract", "operator+", "Validate"]
    assert classes == ["Partial", "OrderService", "Nested", "IOrderService", "Level", "Handler"]
    assert imports == ["System", "static:System.Math", "System.Text.StringBuilder", "global:System.Linq"]


def test_tree_sitter_extracts_no_csharp_imports():
    assert _TS_LANGUAGE_RULES["c_sharp"]["imports"] == {}
    assert not hasattr(TreeSitterParser, "_csharp_using")


# ---------- entries of an earlier program ----------


def _old_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))


def test_entries_of_the_earlier_csharp_extraction_are_parsed_again(tmp_path):
    root = _write(tmp_path, {"App.csproj": CSPROJ})
    _old_file(root / "src" / "A.cs", "using static System.Math;\nnamespace N;\nclass A { const int X = 1; }\n")
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        for key in ("namespace", "constants", "exported_types", "exported_functions", "generated", "referenced_names"):
            entry.pop(key, None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "csharp", gitignore=None).project_map
        ProjectScanning(root, "csharp", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "csharp", gitignore=None).project_map, ProjectScanning(root, "csharp", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["namespace"] == "N" and entry["constants"] == ["A.X"] and entry["generated"] is False
        assert entry["exported_types"] == [["A", "N", "internal"]] and entry["exported_functions"] == []
        assert project_map["imports"]["src/A.cs"] == ["static:System.Math"]


def test_entries_written_before_enum_members_are_parsed_again(tmp_path):
    """Follow-up item 6: an entry an earlier program wrote lacks enum_members"""
    root = _write(tmp_path, {"App.csproj": CSPROJ})
    _old_file(root / "src" / "Level.cs", "namespace N;\npublic enum Level { Low }\n")
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("enum_members", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "csharp", gitignore=None).project_map
        ProjectScanning(root, "csharp", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "csharp", gitignore=None).project_map, ProjectScanning(root, "csharp", gitignore=None).scan_parallel()):
        assert project_map["files"][0]["enum_members"] == [["N.Level", ["Low"]]]


def test_an_entry_read_back_from_the_cache_keeps_its_enum_members(tmp_path):
    """Follow-up item 6: the cache round trip (scanning._info_from_cache) keeps the field; mutant: drop it there"""
    root = _write(tmp_path, {"App.csproj": CSPROJ, "src/Level.cs": "namespace N;\npublic enum Level { Low }\n"})
    first = ProjectScanning(root, "csharp", gitignore=None).scan_parallel()
    second = ProjectScanning(root, "csharp", gitignore=None).scan_parallel()
    for project_map in (first, second):
        assert next(e for e in project_map["files"] if e["path"] == "src/Level.cs")["enum_members"] == [
            ["N.Level", ["Low"]]]
