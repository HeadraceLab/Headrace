"""The C# project model (headrace.csharp_projects): project references, global usings, test projects, root
namespaces, and the reference graph of CsharpProjectIndex (split out of tests/test_csharp_project_model.py, whose
docstring describes the model)."""
import pytest

from headrace.csharp_projects import CsharpProjectIndex

from test_csharp_project_model import CLASS, _write, _sdk, _model


# ---------- references, global usings, test projects ----------

def test_project_references_are_project_directories_with_backslashes_read_as_slashes(tmp_path):
    model = _model(tmp_path, {
        "src/Web/Web.csproj": _sdk("<ItemGroup><ProjectReference Include=\"..\\Core\\Core.csproj\" />"
                                   "<ProjectReference Include=\"../../outside/X.csproj;..\\Infra\\Infra.csproj\" />"
                                   "</ItemGroup>"),
        "src/Core/Core.csproj": _sdk(), "src/Infra/Infra.csproj": _sdk(),
        "src/Web/W.cs": CLASS.format(name="W"), "src/Core/C.cs": CLASS.format(name="C")})
    assert model["projects"]["src/Web"]["references"] == ["src/Core", "src/Infra"]
    # A referenced project without .cs files is read too, so that the references it makes still flow
    assert model["projects"]["src/Infra"]["name"] == "Infra"


def test_a_project_reference_leaving_the_project_root_is_neither_read_nor_listed(tmp_path):
    """The project file outside the root sets IsTestProject and references a project of its own; mutant B25:
    _join_inside without its guard reads it"""
    _write(tmp_path, {"Outside/Outside.csproj": _sdk("<PropertyGroup><IsTestProject>true</IsTestProject>"
                                                     "</PropertyGroup>")})
    model = _model(tmp_path / "repo", {
        "src/App/App.csproj": _sdk("<ItemGroup><ProjectReference Include=\"..\\..\\..\\Outside\\Outside.csproj\" />"
                                   "</ItemGroup>"),
        "src/App/A.cs": CLASS.format(name="A")})
    assert sorted(model["projects"]) == ["src/App"]
    assert model["projects"]["src/App"]["references"] == []


def test_global_usings_come_from_the_using_items_of_the_project_and_its_props(tmp_path):
    model = _model(tmp_path, {
        "src/Directory.Build.props": "<Project><ItemGroup><Using Include=\"App.Shared\" />"
                                     "<Using Include=\"System.Math\" Static=\"true\" />"
                                     "<Using Include=\"App.Old\" /></ItemGroup></Project>",
        "src/App/App.csproj": _sdk("<ItemGroup><Using Include=\"App.Models;App.Data\" />"
                                   "<Using Include=\"App.Json.Converter\" Alias=\"Conv\" />"
                                   "<Using Remove=\"App.Old\" /></ItemGroup>"),
        "src/App/A.cs": CLASS.format(name="A")})
    assert model["projects"]["src/App"]["global_usings"] == ["App.Shared", "static:System.Math", "App.Models",
                                                             "App.Data", "App.Json.Converter"]


def test_the_nearest_directory_build_props_contributes_and_the_project_file_wins(tmp_path):
    """MSBuild imports the nearest one only: the root props is not read for src/App; mutant: read every props"""
    model = _model(tmp_path, {
        "Directory.Build.props": "<Project><ItemGroup><PackageReference Include=\"xunit\" /></ItemGroup></Project>",
        "src/Directory.Build.props": "<Project><PropertyGroup><IsTestProject>true</IsTestProject></PropertyGroup>"
                                     "</Project>",
        "src/App/App.csproj": _sdk("<PropertyGroup><IsTestProject>false</IsTestProject></PropertyGroup>"),
        "src/Lib/Lib.csproj": _sdk(), "other/Other/Other.csproj": _sdk(),
        "src/App/A.cs": CLASS.format(name="A"), "src/Lib/L.cs": CLASS.format(name="L"),
        "other/Other/O.cs": CLASS.format(name="O")})
    assert model["projects"]["src/App"]["test"] is False
    assert model["projects"]["src/Lib"]["test"] is True
    assert model["projects"]["other/Other"]["test"] is True


@pytest.mark.parametrize("body", [
    "<PropertyGroup><IsTestProject>True</IsTestProject></PropertyGroup>",
    "<ItemGroup><PackageReference Include=\"Microsoft.NET.Test.Sdk\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"microsoft.net.test.sdk\" Version=\"17.0.0\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"NUnit\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"nunit\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"xunit.v3\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"xunit.core\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"MSTest\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"MSTest.TestFramework\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"TUnit\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"xunit.runner.visualstudio\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"NUnit3TestAdapter\" /></ItemGroup>",
    "<ItemGroup><PackageReference Include=\"MSTest.TestAdapter\" /></ItemGroup>",
])
def test_a_test_project_by_its_property_or_a_test_framework_package(tmp_path, body):
    model = _model(tmp_path, {"src/Checks/Checks.csproj": _sdk(body), "src/Checks/C.cs": CLASS.format(name="C")})
    assert model["projects"]["src/Checks"]["test"] is True


@pytest.mark.parametrize("body", ["<ItemGroup><PackageReference Include=\"xunit.abstractions\" /></ItemGroup>",
                                  "<ItemGroup><PackageReference Update=\"xunit\" /></ItemGroup>",
                                  "<PropertyGroup><IsTestProject>$(Other)</IsTestProject></PropertyGroup>"])
def test_other_packages_and_values_make_no_test_project(tmp_path, body):
    model = _model(tmp_path, {"src/Checks/Checks.csproj": _sdk(body), "src/Checks/C.cs": CLASS.format(name="C")})
    assert model["projects"]["src/Checks"]["test"] is False


@pytest.mark.parametrize("directory, name, test", [
    ("src/App.Tests", "App.Tests", True), ("src/App.UnitTests", "App.UnitTests", True),
    ("src/App.IntegrationTests", "App.IntegrationTests", True), ("src/App.Specs", "App.Specs", True),
    ("src/App.Test", "App.Test", True), ("src/Checks", "App.Tests", True), ("src/AppTests", "Lib", False),
    ("src/App", "App", False), ("src/App.Tests", "Lib", True),
])
def test_a_test_project_by_its_directory_or_file_name(tmp_path, directory, name, test):
    """src/App.Tests/Lib.csproj is a test project by its directory alone (mutant B06: the file name only)"""
    model = _model(tmp_path, {f"{directory}/{name}.csproj": _sdk(), f"{directory}/C.cs": CLASS.format(name="C")})
    assert model["projects"][directory]["test"] is test


def test_eshoponweb_unit_tests_shape(tmp_path):
    """tests/UnitTests/UnitTests.csproj: RootNamespace set, Microsoft.NET.Test.Sdk, xunit and the runner without
    Version (central package management)"""
    model = _model(tmp_path, {"tests/UnitTests/UnitTests.csproj": _sdk(
        "<PropertyGroup><RootNamespace>Microsoft.eShopWeb.UnitTests</RootNamespace></PropertyGroup>"
        "<ItemGroup><PackageReference Include=\"Microsoft.NET.Test.Sdk\" /><PackageReference Include=\"xunit\" />"
        "<PackageReference Include=\"xunit.runner.visualstudio\" /></ItemGroup>"),
        "tests/UnitTests/Foo.cs": CLASS.format(name="Foo")})
    assert model["projects"]["tests/UnitTests"] == {"name": "UnitTests", "references": [], "test": True,
                                                    "global_usings": [], "sdk": True,
                                                    "root_namespaces": ["Microsoft.eShopWeb.UnitTests", "UnitTests"]}


@pytest.mark.parametrize("project, props, expected", [
    ("<PropertyGroup><RootNamespace>Acme.App</RootNamespace><AssemblyName>Acme.Asm</AssemblyName></PropertyGroup>", "",
     ["Acme.App", "Acme.Asm"]),
    ("<PropertyGroup><AssemblyName>Acme.Asm</AssemblyName></PropertyGroup>", "", ["App", "Acme.Asm"]),
    ("", "", ["App"]),
    ("", "<PropertyGroup><RootNamespace>Acme.$(MSBuildProjectName)</RootNamespace></PropertyGroup>", ["Acme.App", "App"]),
    ("<PropertyGroup><RootNamespace>$(Company).App</RootNamespace></PropertyGroup>", "", ["App"]),
])
def test_the_root_namespaces_are_the_root_namespace_and_the_assembly_name(tmp_path, project, props, expected):
    """Each defaults to the project file name ($(MSBuildProjectName), MSBuild's default); $(MSBuildProjectName) is
    read in a value, any other property reference falls back to the default; a Directory.Build.props contributes;
    the own rule of a namespace using reads them; mutant: leave the defaults out"""
    files = {"src/App/App.csproj": _sdk(project), "src/App/A.cs": CLASS.format(name="A")}
    if props:
        files["src/Directory.Build.props"] = f"<Project>{props}</Project>"
    assert _model(tmp_path, files)["projects"]["src/App"]["root_namespaces"] == expected


# ---------- the reference graph ----------

def _graph(sdk: bool = True) -> CsharpProjectIndex:
    projects = {
        "web": {"name": "Web", "references": ["app"], "test": False, "global_usings": [], "sdk": sdk},
        "app": {"name": "App", "references": ["core"], "test": False, "global_usings": [], "sdk": True},
        "core": {"name": "Core", "references": [], "test": False, "global_usings": []},
        "other": {"name": "Other", "references": [], "test": False, "global_usings": []},
        "": {"name": "", "references": [], "test": False, "global_usings": []},
    }
    files = {"web/W.cs": "web", "app/A.cs": "app", "core/C.cs": "core", "other/O.cs": "other", "x/X.cs": ""}
    return CsharpProjectIndex({"projects": projects, "files": files})


def test_an_sdk_style_project_sees_its_references_transitively():
    """A model project without the sdk field is SDK-style; mutant: direct references only"""
    assert _graph().visible("web/W.cs") == frozenset({"web", "app", "core"})
    assert _graph().visible("core/C.cs") == frozenset({"core"})


def test_an_old_style_project_sees_its_direct_references_only():
    assert _graph(sdk=False).visible("web/W.cs") == frozenset({"web", "app"})


def test_the_implicit_root_project_references_nothing_and_nothing_references_it():
    assert _graph().visible("x/X.cs") == frozenset({""})


def test_the_files_a_root_project_removes_belong_to_an_implicit_project_keyed_dot(tmp_path):
    """B-5: with a .csproj in the project root, that project keeps the key "" and the files its Compile Remove leaves
    out belong to the implicit project ".", which references nothing and nothing references; mutant: key both ""
    """
    files = {"App.csproj": _sdk("<ItemGroup><Compile Remove=\"samples/**\" /></ItemGroup>"),
             "A.cs": CLASS.format(name="A"), "samples/S.cs": CLASS.format(name="S")}
    model = _model(tmp_path, files)
    assert model["files"] == {"A.cs": "", "samples/S.cs": "."}
    assert model["projects"][""]["name"] == "App"
    assert model["projects"]["."] == {"name": "", "references": [], "test": False, "global_usings": [], "sdk": True,
                                      "root_namespaces": []}
    index = CsharpProjectIndex(model)
    assert index.owner("samples/S.cs") == "." and index.owner("A.cs") == ""
    assert index.visible("samples/S.cs") == frozenset({"."})
    assert index.visible("A.cs") == frozenset({""})
    assert index.compile_together("A.cs", "samples/S.cs") is False
    # Without a root project file the implicit project keeps the key ""
    plain = _model(tmp_path / "plain", {"src/App/App.csproj": _sdk("<ItemGroup><Compile Remove=\"samples/**\" />"
                                                                   "</ItemGroup>"),
                                         "src/App/samples/S.cs": CLASS.format(name="S")})
    assert plain["files"] == {"src/App/samples/S.cs": ""}


def test_a_file_the_model_does_not_hold_belongs_to_the_nearest_project_directory():
    index = _graph()
    assert index.project_of("app/New.cs") is None
    assert index.visible("app/New.cs") == frozenset({"app", "core"})
    assert index.visible("elsewhere/New.cs") == frozenset({""})


@pytest.mark.parametrize("a, b, together", [
    ("app/A.cs", "app/B.cs", True), ("web/W.cs", "core/C.cs", True), ("core/C.cs", "web/W.cs", True),
    ("other/O.cs", "app/A.cs", False), ("x/X.cs", "app/A.cs", False), ("x/X.cs", "y/Y.cs", True),
])
def test_compile_together(a, b, together):
    assert _graph().compile_together(a, b) is together


def test_reference_cycles_end():
    projects = {"a": {"name": "A", "references": ["b"], "test": False, "global_usings": []},
                "b": {"name": "B", "references": ["a"], "test": False, "global_usings": []}}
    index = CsharpProjectIndex({"projects": projects, "files": {"a/A.cs": "a", "b/B.cs": "b"}})
    assert index.visible("a/A.cs") == frozenset({"a", "b"})


def _cycle_graph() -> CsharpProjectIndex:
    """a -> b -> c -> a, c -> d, e -> a, and s referencing itself"""
    refs = {"a": ["b"], "b": ["c"], "c": ["a", "d"], "d": [], "e": ["a"], "s": ["s", "d"]}
    projects = {name: {"name": name.upper(), "references": targets, "test": False, "global_usings": []}
                for name, targets in refs.items()}
    return CsharpProjectIndex({"projects": projects, "files": {f"{name}/F.cs": name for name in refs}})


EXPECTED_CLOSURES = {"a": {"b", "c", "d"}, "b": {"a", "c", "d"}, "c": {"a", "b", "d"}, "d": set(),
                     "e": {"a", "b", "c", "d"}, "s": {"d"}}


@pytest.mark.parametrize("order", [["e", "a", "b", "c", "d", "s"], ["d", "c", "b", "a", "e", "s"],
                                   ["b", "e", "s", "d", "a", "c"]])
def test_reference_closures_across_a_cycle_in_any_order(order):
    """RB-5: the closures are worked out per strongly connected component (each project of a cycle sees the others
    and what the cycle references); mutant: store every project's closure in plain post-order (b would miss a)"""
    index = _cycle_graph()
    for name in order:
        assert index.visible(f"{name}/F.cs") == frozenset(EXPECTED_CLOSURES[name] | {name}), name


def test_a_closure_stores_the_closures_of_every_project_it_reaches(monkeypatch):
    """RB-5: asking the head of a chain first computes the chain once, not once per project below it (quadratic
    visits); mutant: keep only the closure asked for"""
    count = 200
    projects = {f"p{i}": {"name": f"P{i}", "references": [f"p{i + 1}"] if i + 1 < count else [], "test": False,
                          "global_usings": []} for i in range(count)}
    index = CsharpProjectIndex({"projects": projects, "files": {f"p{i}/F.cs": f"p{i}" for i in range(count)}})
    computed = []
    original = CsharpProjectIndex._compute_closure

    def counting(self, project):
        computed.append(project)
        return original(self, project)

    monkeypatch.setattr(CsharpProjectIndex, "_compute_closure", counting)
    for i in range(count):
        assert index.visible(f"p{i}/F.cs") == frozenset(f"p{j}" for j in range(i, count))
    assert computed == ["p0"]


def test_the_reference_closure_is_computed_once_per_project(monkeypatch):
    """Finding 30: many files of one project, and a ladder of projects each referencing the two below it (exponential
    without the memo); mutant: compute it per file"""
    count = 60
    projects = {f"p{i}": {"name": f"P{i}", "references": [f"p{j}" for j in (i - 1, i - 2) if j >= 0], "test": False,
                          "global_usings": []} for i in range(count)}
    files = {f"p{i}/F{k}.cs": f"p{i}" for i in range(count) for k in range(20)}
    index = CsharpProjectIndex({"projects": projects, "files": files})
    computed = []
    original = CsharpProjectIndex._compute_closure

    def counting(self, project):
        computed.append(project)
        return original(self, project)

    monkeypatch.setattr(CsharpProjectIndex, "_compute_closure", counting)
    for path in files:
        index.visible(path)
    assert sorted(computed) == sorted(projects)
    assert index.visible(f"p{count - 1}/F0.cs") == frozenset(projects)


def test_the_stored_closure_of_a_project_leaves_the_project_itself_out():
    """The reference closure (_closure, the table _transitive) holds the projects a project references, transitively,
    without itself: also for a project of a reference cycle and one that references itself (visible() adds the
    project back, so its output cannot show this); mutant: store close_reach's reach as it is (hygiene-1c-2)"""
    projects = {name: {"name": name.upper(), "references": references, "test": False, "global_usings": []}
                for name, references in {"a": ["b"], "b": ["a"], "c": ["c"], "d": ["a"]}.items()}
    index = CsharpProjectIndex({"projects": projects, "files": {f"{name}/F.cs": name for name in projects}})
    assert index._closure("d") == frozenset({"a", "b"})
    assert index._closure("a") == frozenset({"b"}) and index._closure("b") == frozenset({"a"})
    assert index._closure("c") == frozenset()
    assert index._transitive == {"a": {"b"}, "b": {"a"}, "c": frozenset(), "d": {"a", "b"}}
