"""C# import resolution (CsharpProjectIndex): the project's own and external usings, usings written inside a
namespace block, and the explicit facts of the scan entries (split out of tests/test_csharp_resolution.py, whose
docstring describes the lookup order and the rule for the project's own)."""
import pytest

from test_csharp_resolution import SDK, _ref, _scan, _index, PROJECT


def test_a_vendor_namespace_the_project_declares_counts_as_its_own(tmp_path):
    """MediatR's src/MediatR/MicrosoftExtensionsDI/*.cs declare Microsoft.Extensions.DependencyInjection (a known
    limitation, documented): a using of it is internal for every importer that sees MediatR, and a sibling namespace
    stays external"""
    index = _index(_scan(tmp_path, {
        "src/MediatR/MediatR.csproj": SDK.format(body=""),
        "src/MediatR/MicrosoftExtensionsDI/ServiceCollectionExtensions.cs":
            "namespace Microsoft.Extensions.DependencyInjection;\npublic static class ServiceCollectionExtensions { }\n",
        "src/App/App.csproj": _ref("..\\MediatR\\MediatR.csproj"),
        "src/App/Startup.cs": ("using Microsoft.Extensions.DependencyInjection;\nusing Microsoft.Extensions.Logging;\n"
                               "namespace App;\npublic class Startup { }\n")}))
    assert index.is_external("Microsoft.Extensions.DependencyInjection", "src/App/Startup.cs") is False
    assert index.is_external("Microsoft.Extensions.Logging", "src/App/Startup.cs") is True
    # Only the namespace declared exactly (the decision of 2026-11-04 amending finding 19), not the ones above it
    assert index.is_external("Microsoft.Extensions", "src/App/Startup.cs") is True
    assert index.is_external("Microsoft.Extensions.DependencyInjection.Extras", "src/App/Startup.cs") is True


@pytest.mark.parametrize("path, external", [
    ("System.Linq", True), ("App.Core.Models", False), ("App.Core", False), ("App", True), ("Core", False),
    ("Web", False), ("Core.Missing", True),
    ("App.Core.Missing", True), ("static:App.Core.Models.Order", False), ("static:App.Core.Models.Missing", False),
    ("static:System.Math", True), ("global:App.Core.Models", False), ("global:System.Linq", True),
    ("global:static:System.Math", True),
])
def test_the_project_own_rule(tmp_path, path, external):
    index = _index(_scan(tmp_path, PROJECT))
    assert index.is_external(path, "src/Web/Page.cs") is external


def test_a_namespace_above_a_declared_one_is_no_own_namespace(tmp_path):
    """The Newtonsoft.Json shape: the project declares System.Diagnostics.CodeAnalysis polyfills, its RootNamespace is
    Newtonsoft.Json; using System; stays external, using System.Diagnostics.CodeAnalysis; is its own (clause a);
    mutant: the namespaces above the declared ones count"""
    index = _index(_scan(tmp_path, {
        "Src/Newtonsoft.Json/Newtonsoft.Json.csproj": SDK.format(body=""),
        "Src/Newtonsoft.Json/NullableAttributes.cs":
            "namespace System.Diagnostics.CodeAnalysis;\ninternal sealed class AllowNullAttribute { }\n",
        "Src/Newtonsoft.Json/JsonConvert.cs": ("using System;\nusing System.Diagnostics;\n"
                                               "using System.Diagnostics.CodeAnalysis;\nnamespace Newtonsoft.Json;\n"
                                               "public static class JsonConvert { }\n")}))
    importer = "Src/Newtonsoft.Json/JsonConvert.cs"
    assert index.is_external("System", importer) is True
    assert index.is_external("System.Diagnostics", importer) is True
    assert index.is_external("System.Diagnostics.CodeAnalysis", importer) is False
    assert index.is_external("Newtonsoft", importer) is False
    assert index.is_external("Newtonsoft.Json", importer) is False
    assert index.is_external("Newtonsoft.Json.Linq", importer) is True


@pytest.mark.parametrize("path, external", [
    ("Acme", False), ("Acme.App", False), ("Acme.Asm", False), ("Acme.App.Sub", True), ("Ac", True),
    ("Acme.Other", True), ("Test", True), ("TestKit", True),
])
def test_a_root_namespace_or_assembly_name_of_a_visible_project_or_one_of_its_prefixes_is_own(tmp_path, path,
                                                                                               external):
    """Clause (b): the namespace equals, or is a .-segment prefix of, the RootNamespace or AssemblyName of a project the
    importer sees; a project it does not see (TestKit, referenced by nobody) and a test project counts for no main
    importer; mutants: a plain string prefix; every project's names"""
    index = _index(_scan(tmp_path, {
        "src/App/App.csproj": SDK.format(body="<PropertyGroup><RootNamespace>Acme.App</RootNamespace>"
                                              "<AssemblyName>Acme.Asm</AssemblyName></PropertyGroup>"),
        "src/App/A.cs": "namespace Other;\npublic class A { }\n",
        "src/TestKit/TestKit.csproj": SDK.format(body=""),
        "src/TestKit/K.cs": "namespace Kit;\npublic class K { }\n",
        "src/Test/Test.csproj": _ref("..\\App\\App.csproj"),
        "src/Test/T.cs": "namespace Other;\npublic class T { }\n"}))
    assert index.is_external(path, "src/App/A.cs") is external


def test_a_test_project_a_main_project_references_counts_for_clause_b_only_for_a_test_importer(tmp_path):
    """Bench (main) references Lib.Tests (a test project by name), so Lib.Tests is visible to Bench/B.cs; under the
    main-only view its root namespace is no own namespace of the main importer, while a test importer that sees it
    gets it (clause b); mutant B15: every visible project's root namespaces count"""
    index = _index(_scan(tmp_path, {
        "src/Bench/Bench.csproj": _ref("..\\Lib.Tests\\Lib.Tests.csproj"),
        "src/Bench/B.cs": "using Lib.Tests;\nnamespace Bench;\npublic class B { }\n",
        "src/Lib.Tests/Lib.Tests.csproj": SDK.format(body=""),
        "src/Lib.Tests/T.cs": "namespace Other;\npublic class T { }\n",
        "src/Bench.Tests/Bench.Tests.csproj": _ref("..\\Bench\\Bench.csproj"),
        "src/Bench.Tests/BT.cs": "using Lib.Tests;\nnamespace Bench.Tests;\npublic class BT { }\n"}))
    assert "src/Lib.Tests" in index.visible("src/Bench/B.cs")
    assert index.is_external("Lib.Tests", "src/Bench/B.cs") is True
    assert index.is_external("Lib.Tests", "src/Bench.Tests/BT.cs") is False


def test_static_and_alias_usings_are_own_when_the_type_namespace_is_declared_exactly(tmp_path):
    index = _index(_scan(tmp_path, dict(PROJECT, **{
        "src/Web/Alias.cs": "using X = App.Core.Models.Gone;\nnamespace App.Web;\npublic class Alias { }\n"})))
    assert index.is_external("App.Core.Models.Gone", "src/Web/Alias.cs") is False
    assert index.is_external("static:App.Core.Models.Gone", "src/Web/Page.cs") is False
    assert index.is_external("static:App.Core.Gone.Thing", "src/Web/Page.cs") is True
    assert index.is_external("static:App.Gone", "src/Web/Page.cs") is True


def test_an_alias_or_using_static_of_a_nested_type_is_own_when_resolution_finds_its_files(tmp_path):
    """B-4: App.Core.Models.Order.Line is the nested type Line of Order; the namespace tests stay the fallback (an alias
    of a namespace); mutant: the namespace tests only"""
    files = dict(PROJECT, **{"src/Web/Nested.cs": ("using L = App.Core.Models.Order.Line;\n"
                                                   "using static App.Core.Models.Order.Line;\n"
                                                   "using M = App.Core.Models;\n"
                                                   "namespace App.Web;\npublic class Nested { L line; }\n")})
    index = _index(_scan(tmp_path, files))
    importer = "src/Web/Nested.cs"
    assert index.targets("App.Core.Models.Order.Line", importer) == ["src/Core/Models/Order.Lines.cs",
                                                                     "src/Core/Models/Order.cs"]
    assert index.is_external("App.Core.Models.Order.Line", importer) is False
    assert index.is_external("static:App.Core.Models.Order.Line", importer) is False
    assert index.is_external("App.Core.Models", importer) is False
    assert index.is_external("static:App.Core.Gone.Thing.Inner", importer) is True


def test_is_external_takes_the_aliases_of_a_file_being_written(tmp_path):
    """B-3: for a path without a scan entry the aliases come from the caller; without them the entry's use_aliases
    count; mutant: ignore the argument"""
    index = _index(_scan(tmp_path, PROJECT))
    assert index.is_external("App.Core.Models.Gone", "src/Web/New.cs") is True
    assert index.is_external("App.Core.Models.Gone", "src/Web/New.cs",
                             aliases=[["App.Core.Models.Gone", "G"]]) is False
    assert index.is_external("App.Core.Models.Gone", "src/Web/New.cs", aliases=[]) is True


BLOCK_USINGS = {
    "App.csproj": SDK.format(body=""),
    "App/Models/M.cs": "namespace App.Models { public class M { } }\n",
    "App/Models/Order.cs": "namespace App.Models;\npublic class Order { }\n",
    "App/Services/S.cs": ("namespace App\n{\n    using Models;\n    using System;\n    namespace Services\n    {\n"
                          "        public class S { M m; }\n    }\n}\n"),
    "A/B/C/Inner.cs": "namespace A.B.C;\npublic class Thing { }\n",
    "A/C/Outer.cs": "namespace A.C;\npublic class Thing { }\n",
    "A/B/D/User.cs": "namespace A.B.D\n{\n    using C;\n    public class User { Thing t; }\n}\n",
    "Lib/Thing.cs": "namespace X.Y { public class Widget { } }\n",
    "Use/User.cs": "namespace A\n{\n    using X.Y;\n    public class Other { Widget w; }\n}\n",
    "Use/Alias.cs": ("namespace App\n{\n    using O = Models.Order;\n    using static Models.Order;\n"
                     "    public class Alias { O o; }\n}\n"),
}


def test_a_using_inside_a_namespace_block_resolves_from_the_enclosing_namespaces_outward(tmp_path):
    """B-7: as the compiler does, a using written inside namespace App { } is tried as App.<name> first (innermost
    enclosing namespace first), then as written; the own rule applies to the form found; mutant: read it as written"""
    index = _index(_scan(tmp_path, BLOCK_USINGS))
    importer = "App/Services/S.cs"
    assert index.targets("Models", importer) == ["App/Models/M.cs"]
    assert index.is_external("Models", importer) is False
    assert index.resolve_using("Models", importer) == "App.Models"
    assert index.is_external("System", importer) is True and index.resolve_using("System", importer) == "System"
    # namespace A.B.D { using C; }: A.B.C before A.C
    assert index.targets("C", "A/B/D/User.cs") == ["A/B/C/Inner.cs"]
    assert index.resolve_using("C", "A/B/D/User.cs") == "A.B.C"
    # No enclosing candidate is the project's own: read as written (TDD-12's shape)
    assert index.targets("X.Y", "Use/User.cs") == ["Lib/Thing.cs"]
    assert index.resolve_using("X.Y", "Use/User.cs") == "X.Y"
    # An alias and a using static inside the block resolve the same way
    assert index.targets("Models.Order", "Use/Alias.cs") == ["App/Models/Order.cs"]
    assert index.targets("static:Models.Order", "Use/Alias.cs") == ["App/Models/Order.cs"]
    assert index.is_external("Models.Order", "Use/Alias.cs") is False
    assert index.is_external("static:Models.Order", "Use/Alias.cs") is False


def test_a_global_qualified_using_after_a_file_scoped_namespace_is_read_as_written(tmp_path):
    """MediatR's samples/MediatR.Examples.Autofac/Program.cs: usings after namespace MediatR.Examples.Autofac; are in
    its scope, so using Pipeline; is tried as MediatR.Examples.Autofac.Pipeline first, but using global::Autofac;
    names the top-level Autofac whatever encloses it (and so does an extern alias X::A); mutant: scope it too"""
    index = _index(_scan(tmp_path, {
        "Examples/Examples.csproj": SDK.format(body="<PropertyGroup><RootNamespace>MediatR.Examples.Autofac"
                                                  "</RootNamespace></PropertyGroup>"),
        "Examples/Pipeline/Step.cs": "namespace MediatR.Examples.Autofac.Pipeline;\npublic class Step { }\n",
        "Examples/Program.cs": ("namespace MediatR.Examples.Autofac;\n\nusing global::Autofac;\nusing Pipeline;\n"
                                "public class Program { Step s; }\n")}))
    importer = "Examples/Program.cs"
    assert index.resolve_using("Autofac", importer) == "Autofac"
    assert index.is_external("Autofac", importer) is True
    assert index.targets("Pipeline", importer) == ["Examples/Pipeline/Step.cs"]


@pytest.mark.parametrize("lines", [
    "using global::Autofac; using Pipeline;\n",
    "using Pipeline; // see global::Autofac\n",
    "using Pipeline; /* global::Autofac */ using global::Autofac;\n",
])
def test_global_is_read_in_the_using_itself_not_on_its_line(tmp_path, lines):
    """R2B-8: a using is read as written only when its own text holds global::; a second using or a comment holding
    global:: on the same line leaves the scope of using Pipeline; alone; mutant (global:: searched on the raw line):
    Pipeline is not resolved in MyApp"""
    from headrace.csharp_projects import using_scopes
    from headrace.csharp_symbols import csharp_symbols
    code = "namespace MyApp;\n" + lines + "public class B { Step s; }\n"
    index = _index(_scan(tmp_path, {
        "App.csproj": SDK.format(body="<PropertyGroup><RootNamespace>MyApp</RootNamespace></PropertyGroup>"),
        "Pipeline/Step.cs": "namespace MyApp.Pipeline;\npublic class Step { }\n", "B.cs": code}))
    assert index.targets("Pipeline", "B.cs") == ["Pipeline/Step.cs"]
    symbols = csharp_symbols(code)
    paths = [using.path for using in symbols.usings if using.path]
    assert [paths[number] for number, _ in using_scopes(symbols, code)] == ["Pipeline"]


def test_the_scan_entry_records_the_namespace_block_of_each_using_written_in_one(tmp_path):
    """import_scopes: [index in imports, the enclosing namespace] of each using inside a namespace block"""
    project_map = _scan(tmp_path, {"A.cs": ("using System;\nnamespace App\n{\n    using Models;\n"
                                            "    namespace Services { using Data; }\n}\n")})
    entry = project_map["files"][0]
    assert project_map["imports"]["A.cs"] == ["System", "Models", "Data"]
    assert entry["import_scopes"] == [[1, "App"], [2, "App.Services"]]
    plain = _scan(tmp_path / "plain", {"B.cs": "using System;\nnamespace App;\npublic class B { }\n"})
    assert "import_scopes" not in plain["files"][0]


def test_explicit_facts_resolve_a_using_inside_a_namespace_block(tmp_path):
    """The dependency checker passes the scopes of a file being written"""
    index = _index(_scan(tmp_path, BLOCK_USINGS))
    links = index.links("App/Services/New.cs", namespaces=["App", "App.Services"], usings=["Models"], names=["M"],
                        aliases=[], scopes=[[0, "App"]])
    assert [(link.source, link.namespace, link.targets) for link in links] == [
        ("Models", "App.Models", ("App/Models/M.cs",))]
    assert index.is_external("Models", "App/Services/New.cs", scope="App") is False
    assert index.is_external("Models", "App/Services/New.cs") is True


def test_a_file_above_the_referenced_names_bound_links_to_nothing(tmp_path):
    project_map = _scan(tmp_path, PROJECT)
    for entry in project_map["files"]:
        if entry["path"] == "src/Web/Page.cs":
            del entry["referenced_names"]
    index = _index(project_map)
    assert index.targets("App.Core.Models", "src/Web/Page.cs") == []
    assert index.implicit_targets("src/Web/Page.cs") == []
    assert index.is_external("App.Core.Models", "src/Web/Page.cs") is False


def test_the_scan_entries_record_the_top_level_types_and_the_aliases(tmp_path):
    project_map = _scan(tmp_path, {"A.cs": ("using J = Newtonsoft.Json;\nglobal using T = App.Thing;\n"
                                            "using P = (int, int);\n"
                                            "namespace A { public partial class X { class Nested { } }\n"
                                            "  namespace B { interface I<T> { } } }\nnamespace C { enum E { } }\n"),
                                   "G.cs": "public class Global { }\n"})
    entries = {entry["path"]: entry for entry in project_map["files"]}
    assert entries["A.cs"]["top_level_types"] == ["A.X", "A.B.I", "C.E"]
    assert entries["A.cs"]["use_aliases"] == [["Newtonsoft.Json", "J"], ["global:App.Thing", "T"]]
    assert entries["G.cs"]["top_level_types"] == ["Global"]
    assert "use_aliases" not in entries["G.cs"]


def test_explicit_facts_resolve_as_the_entry_does(tmp_path):
    """The dependency checker resolves the content of a file being written: the same lookup over given facts"""
    index = _index(_scan(tmp_path, PROJECT))
    links = index.links("src/Web/New.cs", namespaces=["App.Web"], usings=["App.Core.Models"],
                        names=["Order", "Clock"], aliases=[])
    assert [(link.source, link.namespace, link.name, link.targets) for link in links] == [
        ("App.Core.Models", "App.Core.Models", "Order", ("src/Core/Models/Order.Lines.cs", "src/Core/Models/Order.cs"))]
