"""Duplicate detection for C# files (checkers/duplication.py).

- Types only (C# has no free functions; extension methods are not compared): two files that compile together
  declaring a type of the same fully qualified name and generic arity (namespace, name, number of type parameters:
  Result and Result<T> are two types) are reported as "class name '...'" with the CLR name (Result`1 for a generic
  type), in both directions, case-sensitively.
- Compile together: two files of one project (a compile error), or two projects of which one references the other
  (transitively), only when the declaration in the referenced project is public (the compiler takes the referencing
  project's own and warns CS0436); internal types never clash across projects, and projects that do not reference
  each other are never compared. The project index of the scan results (csharp_projects, read through
  csharp_projects.CsharpProjectIndex) decides: project_of for one project, compile_together for a pair of files of
  two projects, visible for which of the two is referenced. Without a project model every file belongs to one
  implicit project.
- Partial types (every part), nested types, file-local types (the file modifier), generated files and test code
  (the C# path rule, or a file of a test project: CsharpProjectIndex.is_test) take no part, either way.
- No common names are skipped; duplication.ignore applies to the type name (without its arity), case-sensitively.
"""
import os
import time

import pytest

from headrace import Headrace, csharp_projects
from headrace.checkers.duplication import DuplicationChecker
from headrace.csharp_projects import CsharpProjectIndex
from _timing import fastest

CSPROJ = '<Project Sdk="Microsoft.NET.Sdk" />\n'


class _StubIndex(CsharpProjectIndex):
    """Stands in for the project index's reference graph (cluster B): a project sees itself and the projects its
    references reach transitively; every call to compile_together is recorded"""
    calls: list = []

    def visible(self, importer):
        seen, pending = set(), [self.project_of(importer)]
        while pending:
            project = pending.pop()
            if project is None or project in seen:
                continue
            seen.add(project)
            pending.extend((self.projects.get(project) or {}).get("references") or [])
        return seen

    def compile_together(self, a, b):
        type(self).calls.append((a, b))
        pa, pb = self.project_of(a), self.project_of(b)
        return pa == pb or pb in self.visible(a) or pa in self.visible(b)


@pytest.fixture
def stub_index(monkeypatch):
    _StubIndex.calls = []
    monkeypatch.setattr(csharp_projects, "CsharpProjectIndex", _StubIndex)
    return _StubIndex


def _write(tmp_path, files, rules=""):
    root = tmp_path / "proj"
    root.mkdir(parents=True, exist_ok=True)
    if not any(rel.endswith(".csproj") for rel in files):
        (root / "App.csproj").write_text(CSPROJ, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules + "test_presence:\n  enabled: false\n", encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


def _dups(result):
    return [(v.line, v.message) for v in result.violations if v.type == "duplication"]


def _both(guard, rel):
    code = (guard.project_path / rel).read_text(encoding="utf-8")
    return [_dups(guard.check_file(rel)), _dups(guard.check_new_code(rel, code))]


def _class(name, others):
    return f"class name '{name}' is already defined in other files: {others}"


def _cs(namespace, body):
    return f"namespace {namespace};\n\n{body}\n" if namespace else f"\n\n{body}\n"


def _entry(path, *types):
    """A scan entry of a C# file that exports types [(name, namespace, visibility)]"""
    return {"path": path, "language": "csharp", "exported_types": [list(t) for t in types]}


def _model(projects, files):
    """A project model: projects {dir: (references, test)}, files {path: dir}"""
    return {"projects": {d: {"name": d.rsplit("/", 1)[-1] or "Root", "references": list(refs), "test": test,
                             "global_usings": []} for d, (refs, test) in projects.items()},
            "files": dict(files)}


def _found(code, project_map, current, **config):
    return [v.message for v in DuplicationChecker("csharp", config or None).check(code, project_map, current)]


def test_csharp_is_supported():
    assert DuplicationChecker.supports("csharp")


# ---------- 1. What takes part ----------

@pytest.mark.parametrize("kind", ["class", "struct", "record", "record struct", "record class", "interface", "enum",
                                  "static class", "abstract class", "sealed class", "readonly struct"])
def test_types_of_one_namespace_in_two_files_are_reported_both_ways(tmp_path, kind):
    root = _write(tmp_path, {"src/A.cs": _cs("App.Models", f"public {kind} User {{ }}"),
                             "src/B.cs": _cs("App.Models", f"\npublic {kind} User {{ }}")})
    guard = Headrace(str(root))
    assert guard.language == "csharp"
    assert _both(guard, "src/A.cs") == [[(3, _class("User", "src/B.cs"))]] * 2
    assert _both(guard, "src/B.cs") == [[(4, _class("User", "src/A.cs"))]] * 2


MAUI = '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><UseMaui>true</UseMaui></PropertyGroup></Project>\n'


def test_files_under_different_platform_folders_of_one_project_never_compile_together(tmp_path):
    """RR-3, the dotnet new maui layout (BenchmarkDotNet.Samples.Maui): Platforms/iOS/AppDelegate.cs and
    Platforms/MacCatalyst/AppDelegate.cs declare one class, but each folder compiles for its own target only (a
    path-only rule for Android, iOS, MacCatalyst, Windows and Tizen); a shared file still clashes with each; mutant:
    compare the platform folders like any other files"""
    delegate = _cs("App.Maui", "public class AppDelegate { }")
    root = _write(tmp_path, {"App.Maui.csproj": MAUI,
                             "Platforms/iOS/AppDelegate.cs": delegate,
                             "Platforms/MacCatalyst/AppDelegate.cs": delegate,
                             "Platforms/Android/Program.cs": _cs("App.Maui", "public class Program { }"),
                             "Platforms/Windows/Program.cs": _cs("App.Maui", "public class Program { }"),
                             "Platforms/Tizen/Program.cs": _cs("App.Maui", "public class Program { }"),
                             "Shared/Program.cs": _cs("App.Maui", "public class Program { }")})
    guard = Headrace(str(root))
    assert _both(guard, "Platforms/iOS/AppDelegate.cs") == [[], []]
    assert _both(guard, "Platforms/MacCatalyst/AppDelegate.cs") == [[], []]
    assert _both(guard, "Platforms/Android/Program.cs") == [[(3, _class("Program", "Shared/Program.cs"))]] * 2
    assert _both(guard, "Shared/Program.cs") == [[(3, _class(
        "Program", "Platforms/Android/Program.cs, Platforms/Tizen/Program.cs, Platforms/Windows/Program.cs"))]] * 2
    index = CsharpProjectIndex(guard.project_map["csharp_projects"])
    assert index.compile_together("Platforms/iOS/AppDelegate.cs", "Platforms/MacCatalyst/AppDelegate.cs") is False
    assert index.compile_together("Platforms/iOS/AppDelegate.cs", "Shared/Program.cs") is True
    assert index.compile_together("Platforms/iOS/A.cs", "Platforms/iOS/Sub/B.cs") is True


def test_a_delegate_is_a_type(tmp_path):
    root = _write(tmp_path, {"src/A.cs": _cs("App", "public delegate void Handler(int x);"),
                             "src/B.cs": _cs("App", "public delegate int Handler();")})
    assert _both(Headrace(str(root)), "src/A.cs") == [[(3, _class("Handler", "src/B.cs"))]] * 2


def test_the_namespace_disambiguates(tmp_path):
    root = _write(tmp_path, {"src/Models/User.cs": _cs("App.Models", "public class User { }"),
                             "src/Dto/User.cs": _cs("App.Dto", "public class User { }"),
                             "src/Block.cs": "namespace App { namespace Models { public class User { } } }\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/Dto/User.cs") == [[], []]
    # A nested namespace block gives the fully qualified name App.Models
    assert _both(guard, "src/Models/User.cs") == [[(3, _class("User", "src/Block.cs"))]] * 2


def test_the_global_namespace_is_a_namespace_of_its_own(tmp_path):
    root = _write(tmp_path, {"src/A.cs": _cs("", "public class Program { }"),
                             "src/B.cs": _cs("", "public class Program { }"),
                             "src/C.cs": _cs("App", "public class Program { }")})
    assert _both(Headrace(str(root)), "src/A.cs") == [[(3, _class("Program", "src/B.cs"))]] * 2


def test_the_generic_arity_is_part_of_the_name(tmp_path):
    """Mutant: comparing by name alone reports Result against Result<T>"""
    root = _write(tmp_path, {"src/A.cs": _cs("App", "public class Result { }"),
                             "src/B.cs": _cs("App", "public class Result<T> { }"),
                             "src/C.cs": _cs("App", "public class Result<TValue> where TValue : class { }"),
                             "src/D.cs": _cs("App", "public class Result<T, E> { }")})
    guard = Headrace(str(root))
    assert _both(guard, "src/A.cs") == [[], []]
    assert _both(guard, "src/B.cs") == [[(3, _class("Result`1", "src/C.cs"))]] * 2
    assert _both(guard, "src/D.cs") == [[], []]


def test_names_and_namespaces_are_compared_case_sensitively(tmp_path):
    """Mutant: the lower-cased PHP key reports these"""
    root = _write(tmp_path, {"src/A.cs": _cs("App", "public class User { }"),
                             "src/B.cs": _cs("App", "public class user { }"),
                             "src/C.cs": _cs("app", "public class User { }")})
    assert _both(Headrace(str(root)), "src/A.cs") == [[], []]


@pytest.mark.parametrize("first, second", [
    ("public partial class Form1 { }", "public partial class Form1 { void Init() { } }"),
    ("public partial class Form1 { }", "public class Form1 { }"),
    ("public class Form1 { }", "partial class Form1 { }"),
])
def test_every_part_of_a_partial_type_takes_no_part(tmp_path, first, second):
    root = _write(tmp_path, {"src/A.cs": _cs("App", first), "src/B.cs": _cs("App", second)})
    guard = Headrace(str(root))
    assert _both(guard, "src/A.cs") == [[], []] and _both(guard, "src/B.cs") == [[], []]


def test_nested_types_take_no_part(tmp_path):
    root = _write(tmp_path, {"src/A.cs": _cs("App", "public class A { public class Options { } }"),
                             "src/B.cs": _cs("App", "public class B { public class Options { } }"),
                             "src/C.cs": _cs("App", "public class Options { }")})
    assert _both(Headrace(str(root)), "src/C.cs") == [[], []]


def test_file_local_types_take_no_part(tmp_path):
    """A file type is visible in its own file only, so two of one name never clash (C# 11). Mutant: without the file
    rule both are reported"""
    root = _write(tmp_path, {"src/A.cs": _cs("App", "file class Helper { }"),
                             "src/B.cs": _cs("App", "file sealed class Helper { }"),
                             "src/C.cs": _cs("App", "internal class Helper { }")})
    guard = Headrace(str(root))
    assert _both(guard, "src/A.cs") == [[], []] and _both(guard, "src/C.cs") == [[], []]
    entry = next(e for e in guard.project_map["files"] if e["path"] == "src/A.cs")
    assert entry["exported_types"] == []


def test_a_type_declared_twice_in_the_checked_file_is_reported_once(tmp_path):
    code = _cs("App", "#if NET8_0\npublic class Shim { }\n#else\npublic class Shim { }\n#endif")
    root = _write(tmp_path, {"src/A.cs": code, "src/B.cs": _cs("App", "public class Shim { }")})
    assert _both(Headrace(str(root)), "src/A.cs") == [[(4, _class("Shim", "src/B.cs"))]] * 2


def test_test_files_take_no_part(tmp_path):
    code = _cs("App", "public class Fixture { }")
    root = _write(tmp_path, {"src/App/Fixture.cs": code, "test/App.Tests/Fixture.cs": code,
                             "src/App.UnitTests/Fixture.cs": code, "src/App/FixtureTests.cs": code})
    guard = Headrace(str(root))
    assert _both(guard, "src/App/Fixture.cs") == [[], []]
    assert _both(guard, "test/App.Tests/Fixture.cs") == [[], []]


@pytest.mark.parametrize("rel, code", [
    ("src/Gen.cs", "// <auto-generated/>\nnamespace App;\npublic class Model { }\n"),
    ("src/Model.g.cs", _cs("App", "public class Model { }")),
    ("src/Form.Designer.cs", _cs("App", "public class Model { }")),
    ("src/Attr.cs", _cs("App", "[System.CodeDom.Compiler.GeneratedCode(\"t\", \"1\")]\npublic class Model { }")),
])
def test_generated_files_take_no_part(tmp_path, rel, code):
    root = _write(tmp_path, {rel: code, "src/Model.cs": _cs("App", "public class Model { }")})
    guard = Headrace(str(root))
    assert _both(guard, "src/Model.cs") == [[], []]
    assert _dups(guard.check_new_code(rel, code)) == []


def test_an_entry_marked_generated_is_no_source():
    """Whatever its exported_types hold (the scan records none for a generated file); mutant: csharp missing from the
    generated families of the index"""
    entry = dict(_entry("src/Model.g.cs", ("Model", "App", "public")), generated=True)
    assert _found(_cs("App", "public class Model { }"), {"files": [entry]}, "src/Model.cs") == []


def test_a_new_file_is_compared_with_the_scan_results(tmp_path):
    root = _write(tmp_path, {"src/A.cs": _cs("App", "public class User { }")})
    guard = Headrace(str(root))
    assert _dups(guard.check_new_code("src/New.cs", _cs("App", "public class User { }"))) == [
        (3, _class("User", "src/A.cs"))]


def test_the_checked_content_decides_its_own_names(tmp_path):
    root = _write(tmp_path, {"src/A.cs": _cs("App", "public class User { }"),
                             "src/B.cs": _cs("App", "public class User { }")})
    guard = Headrace(str(root))
    assert _dups(guard.check_new_code("src/A.cs", _cs("App", "public class Account { }"))) == []


def test_csharp_files_meet_only_csharp_files(tmp_path):
    root = _write(tmp_path, {"src/A.cs": _cs("App", "public class User { }"),
                             "tools/user.py": "class User:\n    pass\n", "web/user.js": "class User {}\n"})
    assert _both(Headrace(str(root)), "src/A.cs") == [[], []]


def test_entries_without_exported_types_take_no_part():
    entry = {"path": "src/B.cs", "language": "csharp", "namespace": "App", "classes": ["User"]}
    assert _found(_cs("App", "public class User { }"), {"files": [entry]}, "src/A.cs") == []


def test_methods_and_functions_take_no_part(tmp_path):
    root = _write(tmp_path, {"src/A.cs": _cs("App", "public static class A { public static void Format() { } }"),
                             "src/B.cs": _cs("App", "public static class B { public static void Format() { } }")})
    assert _both(Headrace(str(root)), "src/A.cs") == [[], []]


# ---------- 2. The scan entries ----------

def test_exported_types_record_the_visibility(tmp_path):
    code = _cs("App", "public class A { }\ninternal class B { }\nclass C { }\npublic sealed record D<T>(T x);\n"
                      "file class E { }\npublic partial class F { }")
    root = _write(tmp_path, {"src/A.cs": code})
    entry = next(e for e in Headrace(str(root)).project_map["files"] if e["path"] == "src/A.cs")
    assert entry["exported_types"] == [["A", "App", "public"], ["B", "App", "internal"], ["C", "App", "internal"],
                                       ["D`1", "App", "public"]]


def test_the_entries_of_a_test_project_export_no_types(stub_index):
    """The scan drops the exported types of the files of a test project (the project index's is_test), as it drops
    those of the PHP autoload-dev files; mutant: without the drop, a cached entry of a test project is a source"""
    from headrace.scanner import FileInfo, build_project_map
    infos = [FileInfo(path="src/App/A.cs", language="csharp", exported_types=[["A", "App", "public"]]),
             FileInfo(path="src/Checks/A.cs", language="csharp", exported_types=[["A", "App", "public"]])]
    model = _model({"src/App": ((), False), "src/Checks": (("src/App",), True)},
                   {"src/App/A.cs": "src/App", "src/Checks/A.cs": "src/Checks"})
    from headrace import scanner
    result = build_project_map(infos)
    result["csharp_projects"] = model
    scanner._drop_csharp_test_exports(result)
    assert [e["exported_types"] for e in result["files"]] == [[["A", "App", "public"]], []]


# ---------- 3. Projects ----------

def _map(model, *entries):
    return {"files": list(entries), "csharp_projects": model}


@pytest.mark.parametrize("app_refs, lib_visibility, app_visibility, expected", [
    # App references Lib: Lib's declaration must be public
    (("src/Lib",), "public", "public", True),
    (("src/Lib",), "public", "internal", True),
    (("src/Lib",), "internal", "public", False),
    (("src/Lib",), "internal", "internal", False),
    # No reference: never compared
    ((), "public", "public", False),
])
def test_across_projects_only_a_public_type_of_the_referenced_project_clashes(stub_index, app_refs, lib_visibility,
                                                                             app_visibility, expected):
    """Mutants: comparing every pair of projects reports the unrelated ones; requiring the checked file's type to be
    public misses the internal App type against the public Lib one; letting internal types clash reports the rest"""
    model = _model({"src/App": (app_refs, False), "src/Lib": ((), False)},
                   {"src/App/A.cs": "src/App", "src/Lib/A.cs": "src/Lib"})
    project_map = _map(model, _entry("src/App/A.cs", ("User", "N", app_visibility)),
                       _entry("src/Lib/A.cs", ("User", "N", lib_visibility)))
    app = _cs("N", f"{app_visibility} class User {{ }}")
    lib = _cs("N", f"{lib_visibility} class User {{ }}")
    assert _found(app, project_map, "src/App/A.cs") == ([_class("User", "src/Lib/A.cs")] if expected else [])
    assert _found(lib, project_map, "src/Lib/A.cs") == ([_class("User", "src/App/A.cs")] if expected else [])


def test_references_are_followed_transitively(stub_index):
    model = _model({"src/App": (("src/Mid",), False), "src/Mid": (("src/Core",), False), "src/Core": ((), False)},
                   {"src/App/A.cs": "src/App", "src/Core/A.cs": "src/Core"})
    project_map = _map(model, _entry("src/App/A.cs", ("User", "N", "public")),
                       _entry("src/Core/A.cs", ("User", "N", "public")))
    assert _found(_cs("N", "public class User { }"), project_map, "src/App/A.cs") == [
        _class("User", "src/Core/A.cs")]


def test_internal_types_of_one_project_clash(stub_index):
    model = _model({"src/App": ((), False)}, {"src/App/A.cs": "src/App", "src/App/B.cs": "src/App"})
    project_map = _map(model, _entry("src/App/A.cs", ("IsExternalInit", "System.Runtime.CompilerServices", "internal")),
                       _entry("src/App/B.cs", ("IsExternalInit", "System.Runtime.CompilerServices", "internal")))
    code = _cs("System.Runtime.CompilerServices", "internal static class IsExternalInit { }")
    assert _found(code, project_map, "src/App/A.cs") == [_class("IsExternalInit", "src/App/B.cs")]


def test_hand_copied_internal_polyfills_of_many_projects_do_not_clash(stub_index):
    """The netstandard2.0 polyfill in each project of a chain: internal, so no pair clashes"""
    projects = {f"src/P{i}": ((f"src/P{i + 1}",) if i < 4 else (), False) for i in range(5)}
    model = _model(projects, {f"src/P{i}/Init.cs": f"src/P{i}" for i in range(5)})
    entries = [_entry(f"src/P{i}/Init.cs", ("IsExternalInit", "System.Runtime.CompilerServices", "internal"))
               for i in range(5)]
    code = _cs("System.Runtime.CompilerServices", "internal static class IsExternalInit { }")
    for i in range(5):
        assert _found(code, _map(model, *entries), f"src/P{i}/Init.cs") == []


def test_compile_together_decides_every_pair_of_two_projects_and_no_pair_of_one(stub_index):
    model = _model({"src/App": (("src/Lib",), False), "src/Lib": ((), False)},
                   {"src/App/A.cs": "src/App", "src/App/B.cs": "src/App", "src/Lib/A.cs": "src/Lib"})
    project_map = _map(model, *(_entry(path, ("User", "N", "public"))
                                for path in ("src/App/A.cs", "src/App/B.cs", "src/Lib/A.cs")))
    assert _found(_cs("N", "public class User { }"), project_map, "src/App/A.cs") == [
        _class("User", "src/App/B.cs, src/Lib/A.cs")]
    assert stub_index.calls == [("src/App/A.cs", "src/Lib/A.cs")]


def test_the_files_of_a_test_project_take_no_part(stub_index):
    model = _model({"src/App": ((), False), "src/Checks": (("src/App",), True)},
                   {"src/App/A.cs": "src/App", "src/Checks/A.cs": "src/Checks"})
    # The scan results still list the test project's type (a cached entry): the index leaves it out
    project_map = _map(model, _entry("src/App/A.cs", ("User", "N", "public")),
                       _entry("src/Checks/A.cs", ("User", "N", "public")))
    code = _cs("N", "public class User { }")
    assert _found(code, project_map, "src/App/A.cs") == []
    assert _found(code, project_map, "src/Checks/A.cs") == []


def test_without_a_project_model_every_file_is_one_project(tmp_path):
    root = _write(tmp_path, {"src/App/A.cs": _cs("N", "public class User { }"),
                             "src/Lib/A.cs": _cs("N", "internal class User { }")})
    assert _both(Headrace(str(root)), "src/App/A.cs") == [[(3, _class("User", "src/Lib/A.cs"))]] * 2


def test_entries_of_the_earlier_shape_count_as_public(stub_index):
    """[name, namespace] without the visibility, as the scan cache of the foundation wrote it"""
    model = _model({"src/App": (("src/Lib",), False), "src/Lib": ((), False)},
                   {"src/App/A.cs": "src/App", "src/Lib/A.cs": "src/Lib"})
    project_map = _map(model, {"path": "src/Lib/A.cs", "language": "csharp", "exported_types": [["User", "N"]]})
    assert _found(_cs("N", "class User { }"), project_map, "src/App/A.cs") == [_class("User", "src/Lib/A.cs")]


# ---------- 4. Common names and ignore ----------

def test_no_common_names_are_skipped():
    assert DuplicationChecker.CSHARP_COMMON_TYPE_NAMES == set()


@pytest.mark.parametrize("skip", [True, False])
def test_skip_common_names_changes_nothing_for_csharp(tmp_path, skip):
    code = _cs("App", "public class Program { }\npublic class Startup { }\npublic class Result { }")
    rules = f"duplication:\n  skip_common_names: {str(skip).lower()}\n"
    root = _write(tmp_path, {"src/A.cs": code, "src/B.cs": code}, rules=rules)
    for found in _both(Headrace(str(root)), "src/A.cs"):
        assert len(found) == 3


def test_duplication_ignore_applies_to_the_name_case_sensitively(tmp_path):
    """Mutants: matching the CLR name (Result`1) misses Result; matching without regard to case ignores Token"""
    rules = "duplication:\n  ignore: ['Result', 'token']\n"
    code = _cs("App", "public class Result<T> { }\npublic class Token { }\npublic class Keep { }")
    root = _write(tmp_path, {"src/A.cs": code, "src/B.cs": code}, rules=rules)
    assert _both(Headrace(str(root)), "src/A.cs") == [[(4, _class("Token", "src/B.cs")),
                                                     (5, _class("Keep", "src/B.cs"))]] * 2


def test_duplication_ignore_applies_to_the_other_side_too():
    project_map = {"files": [_entry("src/B.cs", ("Token", "App", "public"))]}
    checker = DuplicationChecker("csharp", {"ignore": ["Tok*"]})
    assert checker.check(_cs("App", "public class Token { }"), project_map, "src/A.cs") == []


def test_more_than_three_files_are_summed_up(tmp_path):
    files = {f"src/F{number}.cs": _cs("App", "public class User { }") for number in range(5)}
    root = _write(tmp_path, files)
    assert _dups(Headrace(str(root)).check_file("src/F0.cs")) == [
        (3, _class("User", "src/F1.cs, src/F2.cs, src/F3.cs and others (4 files in all)"))]


# ---------- 5. Performance ----------

def test_checking_many_files_against_large_scan_results_is_fast():
    """The index of the scan results is built once: checking 500 files against 5,000 entries of 40 types each takes
    well under the bound"""
    files = [_entry(f"src/M{number}/F.cs", *((f"T{k}", f"App.M{number}", "public") for k in range(40)))
             for number in range(5000)]
    project_map = {"files": files}
    checker = DuplicationChecker("csharp")
    code = _cs("App.M7", "".join(f"public class T{k} {{ }}\n" for k in range(40)))
    start = time.perf_counter()
    for number in range(500):
        found = checker.check(code, project_map, current_file=f"src/N{number}/F.cs")
    elapsed = time.perf_counter() - start
    assert len(found) == 40
    assert elapsed < 5.0, elapsed


def _group_time(size):
    """The fastest of five checks of one file against a group of size files of one fully qualified name, spread over
    projects that each reference the next"""
    projects = {f"src/P{i}": ((f"src/P{i + 1}",) if i + 1 < 50 else (), False) for i in range(50)}
    files = {f"src/P{i % 50}/F{i}.cs": f"src/P{i % 50}" for i in range(size)}
    project_map = _map(_model(projects, files), *(_entry(path, ("User", "N", "public")) for path in files))
    code = _cs("N", "public class User { }")

    def run(checker):
        for number in range(20):
            checker.check(code, project_map, current_file=f"src/P0/F{number * 50}.cs")
    return fastest(run, setup=lambda: DuplicationChecker("csharp"))


def test_a_large_group_of_one_name_is_checked_in_linear_time(stub_index):
    """Finding 30: the closure test is made per pair of the checked file and another file of the group, with the
    checked file's visible projects worked out once; four times the group in at most eight times the time (baseline
    counted as at least 100 ms). Mutant: testing every pair of the group, not only the checked file's own pairs, is
    quadratic"""
    small = max(_group_time(500), 0.1)
    large = _group_time(2000)
    assert large <= 8 * small, (small, large)
