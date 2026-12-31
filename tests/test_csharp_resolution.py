"""C# import resolution (design section 2.3 with the decisions 4-6, 17-20 of section 5): CsharpProjectIndex resolves
the type names a file references (its entry's referenced_names) by the compiler's lookup order: the enclosing
namespaces innermost first (the file's own namespace included, so C# links files within one namespace), then the
global namespace, then the usings (the file's own, global usings included, and the global usings of its project:
the other files' global using directives and the project's Using items), an alias before a namespace using. The first
level that declares a name gives the edges and later levels none. A namespace using links only to the files that
declare a type the file references (linear in the declared types); using static A.B.C and an alias to A.B.C link to
the files declaring type C in A.B (every part of a partial type), else type B of A holding a nested C, else (an alias
of a namespace) like a namespace using. Only the files of the projects the importer sees count, and a file that is
not test code never links into test code (CsharpProjectIndex.is_test). A using is the project's own (internal: it
keeps no graph.json string) when a file the importer sees, under the same view, declares its namespace exactly, or the
namespace is the RootNamespace or AssemblyName of a project the importer sees or a .-segment prefix of one (a using
static or an alias: when resolution finds its type's files, else when such a file declares the type's namespace
exactly); anything else is external, also a vendor namespace under the project's root namespace. A using written
inside a namespace block is tried as <enclosing namespace>.<name> from the innermost enclosing namespace outward,
then as written. A project-wide using static links a file only when the file names the type. A file whose entry
records no referenced names (above the bound) links to nothing."""
from pathlib import Path

import pytest

from headrace.csharp_projects import CsharpProjectIndex, build_project_model
from headrace.scanner import ProjectScanner, build_project_map
from headrace.sync import ImportResolver, ResolutionContext

import _cache_tokens

SDK = '<Project Sdk="Microsoft.NET.Sdk">{body}</Project>\n'


def _ref(*paths) -> str:
    return SDK.format(body="<ItemGroup>" + "".join(f'<ProjectReference Include="{p}" />' for p in paths)
                      + "</ItemGroup>")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _scan(root: Path, files: dict) -> dict:
    _write(root, files)
    return build_project_map(ProjectScanner(root, "csharp", gitignore=None).scan_files(), "csharp", root)


def _index(project_map: dict) -> CsharpProjectIndex:
    return ResolutionContext.from_project_map(project_map).csharp_projects


PROJECT = {
    "src/Core/Core.csproj": SDK.format(body=""),
    "src/Core/Models/Order.cs": "namespace App.Core.Models;\n\npublic partial class Order { }\n",
    "src/Core/Models/Order.Lines.cs": ("namespace App.Core.Models;\n\npublic partial class Order\n{\n"
                                       "    public class Line { }\n}\n"),
    "src/Core/Models/OrderItem.cs": "namespace App.Core.Models;\n\npublic class OrderItem { Order owner; }\n",
    "src/Core/Models/Unused.cs": "namespace App.Core.Models;\n\npublic class Unused { }\n",
    "src/Core/Clock.cs": "namespace App.Core;\n\npublic class Clock { }\n",
    "src/Core/Services/Clock.cs": "namespace App.Core.Services;\n\npublic class Clock { }\n",
    "src/Core/Services/OrderService.cs": ("using System.Linq;\nusing App.Core.Models;\n\nnamespace App.Core.Services;\n\n"
                                          "public class OrderService\n{\n    Order order;\n    Clock clock;\n"
                                          "    Calendar calendar;\n}\n"),
    "src/Core/Calendar.cs": "namespace App.Core;\n\npublic class Calendar { }\n",
    "src/Web/Web.csproj": _ref("..\\Core\\Core.csproj"),
    "src/Web/Page.cs": ("using App.Core.Models;\nusing Newtonsoft.Json;\n\nnamespace App.Web;\n\n"
                        "public class Page { Order order; JsonConvert json; }\n"),
}


def test_a_namespace_using_links_only_to_the_files_declaring_a_name_the_file_references(tmp_path):
    """Mutant: link every file of the namespace (OrderItem.cs and Unused.cs would join)"""
    index = _index(_scan(tmp_path, PROJECT))
    assert index.targets("App.Core.Models", "src/Web/Page.cs") == ["src/Core/Models/Order.Lines.cs",
                                                                   "src/Core/Models/Order.cs"]
    assert index.targets("Newtonsoft.Json", "src/Web/Page.cs") == []


def test_the_enclosing_namespaces_link_innermost_first(tmp_path):
    """Clock is declared in App.Core.Services and App.Core: the file's own namespace wins; Calendar only in App.Core;
    mutant: union the levels"""
    index = _index(_scan(tmp_path, PROJECT))
    assert index.implicit_targets("src/Core/Services/OrderService.cs") == ["src/Core/Calendar.cs",
                                                                           "src/Core/Services/Clock.cs"]
    assert index.targets("App.Core.Models", "src/Core/Services/OrderService.cs") == [
        "src/Core/Models/Order.Lines.cs", "src/Core/Models/Order.cs"]


def test_files_of_one_namespace_link_without_a_using(tmp_path):
    index = _index(_scan(tmp_path, PROJECT))
    assert index.implicit_targets("src/Core/Models/OrderItem.cs") == ["src/Core/Models/Order.Lines.cs",
                                                                      "src/Core/Models/Order.cs"]


def test_an_enclosing_namespace_wins_over_a_using(tmp_path):
    """Finding 17: A.Foo beats using A.B's A.B.Foo for a file in A.C; mutant: usings first"""
    index = _index(_scan(tmp_path, {
        "App.csproj": SDK.format(body=""),
        "A/Foo.cs": "namespace A;\npublic class Foo { }\n",
        "A/B/Foo.cs": "namespace A.B;\npublic class Foo { }\n",
        "A/C/User.cs": "using A.B;\nnamespace A.C;\npublic class User { Foo foo; }\n"}))
    assert index.implicit_targets("A/C/User.cs") == ["A/Foo.cs"]
    assert index.targets("A.B", "A/C/User.cs") == []


def test_the_global_namespace_comes_after_the_enclosing_namespaces_and_before_the_usings(tmp_path):
    """Mutant: the global namespace last, or before the enclosing ones"""
    index = _index(_scan(tmp_path, {
        "App.csproj": SDK.format(body=""),
        "Global/Helper.cs": "public class Helper { }\npublic class Shared { }\n",
        "Lib/Helper.cs": "namespace Lib;\npublic class Helper { }\n",
        "App/Shared.cs": "namespace App;\npublic class Shared { }\n",
        "App/User.cs": "using Lib;\nnamespace App;\npublic class User { Helper helper; Shared shared; }\n"}))
    assert index.implicit_targets("App/User.cs") == ["App/Shared.cs", "Global/Helper.cs"]
    assert index.targets("Lib", "App/User.cs") == []


def test_an_alias_comes_before_a_namespace_using(tmp_path):
    """using Thing = App.X.Widget; and using App.Y; where App.Y declares Thing: the alias binds Thing; mutant: ignore
    the aliases"""
    index = _index(_scan(tmp_path, {
        "App.csproj": SDK.format(body=""),
        "X/Widget.cs": "namespace App.X;\npublic class Widget { }\n",
        "Y/Thing.cs": "namespace App.Y;\npublic class Thing { }\n",
        "Z/User.cs": "using Thing = App.X.Widget;\nusing App.Y;\nnamespace App.Z;\npublic class User { Thing t; }\n"}))
    assert index.targets("App.X.Widget", "Z/User.cs") == ["X/Widget.cs"]
    assert index.targets("App.Y", "Z/User.cs") == []


def test_using_static_and_aliases_name_a_type_or_the_type_holding_a_nested_one(tmp_path):
    project_map = _scan(tmp_path, dict(PROJECT, **{
        "src/Web/Statics.cs": ("using static App.Core.Models.Order;\nusing static App.Core.Models.Order.Line;\n"
                               "using C = App.Core.Clock;\nusing M = App.Core.Models;\n"
                               "namespace App.Web;\npublic class Statics { M.OrderItem item; }\n")}))
    index = _index(project_map)
    importer = "src/Web/Statics.cs"
    parts = ["src/Core/Models/Order.Lines.cs", "src/Core/Models/Order.cs"]
    assert index.targets("static:App.Core.Models.Order", importer) == parts
    assert index.targets("static:App.Core.Models.Order.Line", importer) == parts
    assert index.targets("App.Core.Clock", importer) == ["src/Core/Clock.cs"]
    # An alias of a namespace links like a namespace using
    assert index.targets("App.Core.Models", importer) == ["src/Core/Models/OrderItem.cs"]


def test_a_project_sees_only_the_projects_it_references(tmp_path):
    """Core does not reference Web: a Core file naming a Web type links to nothing, and App.Web is no namespace it
    sees (external); mutant: every project sees every other"""
    files = dict(PROJECT, **{"src/Core/Uses.cs": "using App.Web;\nnamespace App.Core;\npublic class Uses { Page p; }\n"})
    project_map = _scan(tmp_path, files)
    index = _index(project_map)
    assert index.targets("App.Web", "src/Core/Uses.cs") == []
    assert index.is_external("App.Web", "src/Core/Uses.cs") is True
    assert index.is_external("App.Core.Models", "src/Web/Page.cs") is False


TEST_VIEW = {
    "src/App/App.csproj": _ref("..\\..\\test\\TestDummies\\TestDummies.csproj"),
    "src/App/Service.cs": "using Dummies;\nnamespace App;\npublic class Service { Dummy d; }\n",
    "test/TestDummies/TestDummies.csproj": SDK.format(body=""),
    "test/TestDummies/Dummy.cs": "namespace Dummies;\npublic class Dummy { }\n",
    "test/App.Tests/App.Tests.csproj": _ref("..\\TestDummies\\TestDummies.csproj", "..\\..\\src\\App\\App.csproj"),
    "test/App.Tests/ServiceTests.cs": "using Dummies;\nnamespace App.Tests;\npublic class ServiceTests { Dummy d; }\n",
}


def test_a_file_that_is_no_test_code_never_links_into_test_code(tmp_path):
    """Serilog's test/TestDummies is a non-test project under test/ (the path rule makes its files test code), so a
    main file referencing it links to nothing and its namespace is no namespace the main file sees, while a test file
    links to it; mutants: always the test view, always the main view"""
    index = _index(_scan(tmp_path, TEST_VIEW))
    assert index.targets("Dummies", "src/App/Service.cs") == []
    assert index.is_external("Dummies", "src/App/Service.cs") is True
    assert index.targets("Dummies", "test/App.Tests/ServiceTests.cs") == ["test/TestDummies/Dummy.cs"]
    assert index.is_external("Dummies", "test/App.Tests/ServiceTests.cs") is False


def test_the_global_usings_of_a_project_apply_to_its_files_only(tmp_path):
    """Serilog's src/Serilog/GlobalUsings.cs shape: global usings of the project's own namespaces, and a Using item
    of the project file; Web, which references Core, does not get them; mutant: apply them to every project"""
    files = dict(PROJECT, **{
        "src/Core/Core.csproj": SDK.format(body='<ItemGroup><Using Include="App.Core.Services" /></ItemGroup>'),
        "src/Core/GlobalUsings.cs": "global using App.Core.Models;\n",
        "src/Core/Reports/Report.cs": "namespace App.Reports;\npublic class Report { OrderItem item; OrderService s; }\n",
        "src/Web/Other.cs": "namespace App.Web;\npublic class Other { OrderItem item; }\n"})
    index = _index(_scan(tmp_path, files))
    assert index.implicit_targets("src/Core/Reports/Report.cs") == ["src/Core/Models/OrderItem.cs",
                                                                    "src/Core/Services/OrderService.cs"]
    assert index.targets("global:App.Core.Models", "src/Core/GlobalUsings.cs") == []
    assert index.is_external("global:App.Core.Models", "src/Core/GlobalUsings.cs") is False
    assert index.implicit_targets("src/Web/Other.cs") == []


def test_a_global_using_is_a_using_of_its_own_file(tmp_path):
    index = _index(_scan(tmp_path, dict(PROJECT, **{
        "src/Web/Usings.cs": "global using App.Core.Models;\nnamespace App.Web;\npublic class Usings { Order o; }\n"})))
    assert index.targets("global:App.Core.Models", "src/Web/Usings.cs") == ["src/Core/Models/Order.Lines.cs",
                                                                            "src/Core/Models/Order.cs"]
    assert index.implicit_targets("src/Web/Usings.cs") == []


def test_a_project_global_using_the_file_writes_itself_links_as_its_own_using(tmp_path):
    """The same namespace through the file's using and a global using of its project: one link, the file's own;
    mutant: link it twice"""
    index = _index(_scan(tmp_path, dict(PROJECT, **{"src/Web/GlobalUsings.cs": "global using App.Core.Models;\n"})))
    assert index.targets("App.Core.Models", "src/Web/Page.cs") == ["src/Core/Models/Order.Lines.cs",
                                                                   "src/Core/Models/Order.cs"]
    assert index.implicit_targets("src/Web/Page.cs") == []


SERILOG_STATIC = {
    "src/Serilog/Serilog.csproj": SDK.format(body=""),
    "src/Serilog/Events/LogEventLevel.cs": "namespace Serilog.Events;\npublic enum LogEventLevel { Information }\n",
    "src/Serilog/Events/Clock.cs": "namespace Serilog.Events;\npublic class Clock { }\n",
    "test/Serilog.Tests/Serilog.Tests.csproj": SDK.format(body=(
        '<ItemGroup><ProjectReference Include="..\\..\\src\\Serilog\\Serilog.csproj" />'
        '<Using Include="Serilog.Events.Clock" Static="true" />'
        '<Using Include="Serilog.Events.Clock" Alias="Timer" /></ItemGroup>')),
    "test/Serilog.Tests/GlobalUsings.cs": "global using static Serilog.Events.LogEventLevel;\n",
    "test/Serilog.Tests/Names.cs": "namespace Serilog.Tests;\npublic class Names { LogEventLevel level; }\n",
    "test/Serilog.Tests/Member.cs": "namespace Serilog.Tests;\npublic class Member { object m = Information; }\n",
    "test/Serilog.Tests/Neither.cs": "namespace Serilog.Tests;\npublic class Neither { }\n",
    "test/Serilog.Tests/OtherName.cs": "namespace Serilog.Tests;\npublic class OtherName { object m = Debug; }\n",
    "test/Serilog.Tests/Dotted.cs": "namespace Serilog.Tests;\npublic class Dotted { object m = x.Informations; }\n",
    "test/Serilog.Tests/Own.cs": ("using static Serilog.Events.LogEventLevel;\nnamespace Serilog.Tests;\n"
                                  "public class Own { }\n"),
}


def test_a_project_wide_using_static_links_a_file_only_when_the_file_names_the_type_or_a_member_of_the_enum(tmp_path):
    """B-2 and follow-up item 6, serilog's test/Serilog.Tests/GlobalUsings.cs: a project-wide using static (a global
    using of another file or a Using item with Static) links a file only when the file references the type's name or,
    for an enum, one of its members as a whole identifier (Information, not Informations nor a name the enum does not
    declare); a project-wide alias (the model records its target only) and the file's own using static keep their
    unconditional link; mutants: link every file of the project; link no file through a member"""
    index = _index(_scan(tmp_path, SERILOG_STATIC))
    level, clock = "src/Serilog/Events/LogEventLevel.cs", "src/Serilog/Events/Clock.cs"
    assert index.implicit_targets("test/Serilog.Tests/Names.cs") == [clock, level]
    assert index.implicit_targets("test/Serilog.Tests/Member.cs") == [clock, level]
    assert index.implicit_targets("test/Serilog.Tests/Neither.cs") == [clock]
    assert index.implicit_targets("test/Serilog.Tests/OtherName.cs") == [clock]
    assert index.implicit_targets("test/Serilog.Tests/Dotted.cs") == [clock]
    assert index.targets("static:Serilog.Events.LogEventLevel", "test/Serilog.Tests/Own.cs") == [level]
    assert index.targets("global:static:Serilog.Events.LogEventLevel", "test/Serilog.Tests/GlobalUsings.cs") == [level]


def test_the_member_link_reads_the_members_of_the_enum_the_using_names(tmp_path):
    """Review round 1, tdd M2: the declaring file holds two enums; a project-wide using static of Level links a file
    that references one of Level's two members, and not a file that references only a member of Color. Mutants: the
    first enum of the file instead of the one the using names; every member must be referenced"""
    index = _index(_scan(tmp_path, {
        "src/App/App.csproj": SDK.format(body=""),
        "src/App/Kinds.cs": "namespace App;\npublic enum Color { Red }\npublic enum Level { Low, High }\n",
        "test/App.Tests/App.Tests.csproj": SDK.format(body=(
            '<ItemGroup><ProjectReference Include="..\\..\\src\\App\\App.csproj" /></ItemGroup>')),
        "test/App.Tests/GlobalUsings.cs": "global using static App.Level;\n",
        "test/App.Tests/UsesColor.cs": "namespace App.Tests;\npublic class UsesColor { object m = Red; }\n",
        "test/App.Tests/UsesHigh.cs": "namespace App.Tests;\npublic class UsesHigh { object m = High; }\n"}))
    assert index.implicit_targets("test/App.Tests/UsesColor.cs") == []
    assert index.implicit_targets("test/App.Tests/UsesHigh.cs") == ["src/App/Kinds.cs"]


def test_a_using_static_of_a_doubly_nested_enum_links_its_file(tmp_path):
    """Leftover row 10: using static App.A.B.Level names enum Level held by B held by A (namespace App); the file's own
    using static links the declaring file, and a project-wide one links a file that uses a member of the enum.
    Mutants: one holder level only; the immediate holder as the key of enum_members"""
    index = _index(_scan(tmp_path, {
        "src/App/App.csproj": SDK.format(body=""),
        "src/App/Levels.cs": "namespace App;\npublic class A { public class B { public enum Level { Low, High } } }\n",
        "src/App/Use.cs": "using static App.A.B.Level;\nnamespace App;\npublic class U { object m = High; }\n",
        "test/App.Tests/App.Tests.csproj": SDK.format(body=(
            '<ItemGroup><ProjectReference Include="..\\..\\src\\App\\App.csproj" /></ItemGroup>')),
        "test/App.Tests/GlobalUsings.cs": "global using static App.A.B.Level;\n",
        "test/App.Tests/UsesHigh.cs": "namespace App.Tests;\npublic class UsesHigh { object m = High; }\n",
        "test/App.Tests/UsesNone.cs": "namespace App.Tests;\npublic class UsesNone { object m = Higher; }\n"}))
    assert index.targets("static:App.A.B.Level", "src/App/Use.cs") == ["src/App/Levels.cs"]
    assert index.implicit_targets("test/App.Tests/UsesHigh.cs") == ["src/App/Levels.cs"]
    assert index.implicit_targets("test/App.Tests/UsesNone.cs") == []


DEEP_ENUMS = {
    "src/App/App.csproj": SDK.format(body=""),
    "src/App/Levels.cs": "namespace App;\npublic class A { public class B { public enum Level { Low, High } } }\n",
    "src/App/Deeper.cs": ("namespace App;\npublic class A2 { public class B { public class D { public enum Level { Low } }"
                          " } }\n"),
    "src/App/Outer.cs": "public class Outer { public class Mid { public enum E { X } } }\n",
    "src/App/Use.cs": "using static App.A.B.Level;\nnamespace App;\npublic class U { object m = High; }\n",
    "src/App/Inside.cs": "namespace App {\n    using static A.B.Level;\n    public class I { object m = High; }\n}\n",
    "src/App/Deep.cs": "using static App.A2.B.D.Level;\nnamespace App;\npublic class W { object m = Low; }\n",
    "src/App/Global.cs": "using static Outer.Mid.E;\nnamespace App;\npublic class G { object m = X; }\n",
    "src/App/Alias.cs": "using L = App.A.B.Level;\nnamespace App;\npublic class Al { object m = L.High; }\n",
}


@pytest.mark.parametrize("importer, using, target", [
    ("src/App/Use.cs", "static:App.A.B.Level", "src/App/Levels.cs"),
    ("src/App/Inside.cs", "static:A.B.Level", "src/App/Levels.cs"),
    ("src/App/Deep.cs", "static:App.A2.B.D.Level", "src/App/Deeper.cs"),
    ("src/App/Global.cs", "static:Outer.Mid.E", "src/App/Outer.cs"),
])
def test_a_using_static_of_a_deeply_nested_type_gets_one_answer_everywhere(tmp_path, importer, using, target):
    """Leftover row 10, review M1 and L1: one rule for a using static, every holding level walked, in the links, the
    own rule (is_external, and the resolved form of a using inside a namespace block) and locate (the target layer
    check_dependency shows), so the same using is never linked, external and in no layer at once; a chain three
    deep and a holder in the global namespace included. Mutants: the own rule or locate one level only"""
    index = _index(_scan(tmp_path, DEEP_ENUMS))
    assert index.targets(using, importer) == [target]
    assert index.is_external(using, importer) is False
    resolved = index.resolve_using(using, importer)
    assert index.locate(resolved, importer) == [target]


def test_an_alias_of_a_doubly_nested_enum_keeps_the_one_level_lookup(tmp_path):
    """Leftover row 10, review L1, the ruled scope: an alias tries type C of A.B and type B of A only, so an alias of an
    enum held two types deep links nothing (a limit pinned on purpose). Mutant: an alias walks every level"""
    index = _index(_scan(tmp_path, DEEP_ENUMS))
    assert index.targets("App.A.B.Level", "src/App/Alias.cs") == []


# ---------- the import resolver ----------

def test_the_import_resolver_takes_the_csharp_branches(tmp_path):
    project_map = _scan(tmp_path, PROJECT)
    resolver = ImportResolver([entry["path"] for entry in project_map["files"]],
                              context=ResolutionContext.from_project_map(project_map))
    page = "src/Web/Page.cs"
    assert resolver.resolve_targets(page, "App.Core.Models") == ["src/Core/Models/Order.Lines.cs",
                                                                 "src/Core/Models/Order.cs"]
    assert resolver.resolve(page, "App.Core.Models") == "src/Core/Models/Order.Lines.cs"
    assert resolver.resolve(page, "Newtonsoft.Json") == "Newtonsoft.Json"
    assert resolver.keeps_unresolved(page, "Newtonsoft.Json") is True
    assert resolver.keeps_unresolved(page, "App.Core.Models") is False
    assert resolver.implicit_targets("src/Core/Services/OrderService.cs") == ["src/Core/Calendar.cs",
                                                                              "src/Core/Services/Clock.cs"]
    assert resolver.implicit_targets("src/Core/Services/Other.py") == []


def test_without_project_files_every_file_sees_every_other(tmp_path):
    project_map = _scan(tmp_path, {"a/A.cs": "namespace N;\npublic class A { B b; }\n",
                                   "b/B.cs": "namespace N;\npublic class B { }\n"})
    assert _index(project_map).implicit_targets("a/A.cs") == ["b/B.cs"]


def test_the_index_of_a_model_without_entries_resolves_nothing():
    index = CsharpProjectIndex(build_project_model(None, ["a/A.cs"]))
    assert index.targets("N", "a/A.cs") == [] and index.implicit_targets("a/A.cs") == []
    assert index.is_external("N", "a/A.cs") is True


# ---------- entries of an earlier program ----------

def test_entries_written_before_top_level_types_and_aliases_are_parsed_again(tmp_path):
    """An entry an earlier program wrote lacks the two fields the resolution reads"""
    import os
    import time

    from headrace.scanner import FileInfo
    from headrace.scanning import ProjectScanning

    _write(tmp_path, {"App.csproj": SDK.format(body="")})
    source = tmp_path / "src" / "A.cs"
    source.parent.mkdir(parents=True)
    source.write_text("using J = N.Json;\nnamespace N;\nclass A { }\n", encoding="utf-8")
    past = time.time() - 3600
    os.utime(source, (past, past))
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("top_level_types", None)
        entry.pop("use_aliases", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(tmp_path, "csharp", gitignore=None).project_map
        ProjectScanning(tmp_path, "csharp", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "csharp", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "csharp", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["top_level_types"] == ["N.A"] and entry["use_aliases"] == [["N.Json", "J"]]


def test_entries_written_before_import_scopes_are_parsed_again(tmp_path):
    """An entry an earlier program wrote lacks the namespace blocks of its usings"""
    import os
    import time

    from headrace.scanner import FileInfo
    from headrace.scanning import ProjectScanning

    _write(tmp_path, {"App.csproj": SDK.format(body="")})
    source = tmp_path / "src" / "A.cs"
    source.parent.mkdir(parents=True)
    source.write_text("namespace N\n{\n    using Models;\n    class A { }\n}\n", encoding="utf-8")
    past = time.time() - 3600
    os.utime(source, (past, past))
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("import_scopes", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(tmp_path, "csharp", gitignore=None).project_map
        ProjectScanning(tmp_path, "csharp", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(tmp_path, "csharp", gitignore=None).project_map,
                        ProjectScanning(tmp_path, "csharp", gitignore=None).scan_parallel()):
        assert project_map["files"][0]["import_scopes"] == [[0, "N"]]
