"""C# dependencies (design section 2.3).

Layer dependencies: the usings and the referenced type names of a C# file resolve through the project index
(test_csharp_resolution.py) to the files declaring the types the file references; a using's layer is the layer of the
first of those files that belongs to a layer, reported on the using's line as written in the scan entry (A.B,
static:A.B.C, global:A.B, an alias by its target); a type the file reaches through no using of its own (its enclosing
namespaces, the global namespace, its project's global usings) is reported on the first line that names it, as
Namespace.Name. forbidden_packages entries match C# names by prefix on "." segments, only for usings outside the
project (static: compared on its path, global: dropped); a namespace a file of the project declares is the project's
own (the known limitation of vendor namespaces the project declares). The single-file paths resolve against the
project index too: from the scan results, or from disk when there are none, and with a scope from every .cs file and
project file on disk; scoped and unscoped resolution agree (review finding 28 (a))."""
import os
from pathlib import Path

from headrace import Headrace
from headrace.checker import DependencyChecker
from headrace.csharp_projects import CsharpProjectIndex
from headrace.sync import ResolutionContext

SDK = '<Project Sdk="Microsoft.NET.Sdk">{body}</Project>\n'

LAYER_RULES = """layers:
  - name: domain
    pattern: "src/Domain/**"
    forbidden_dependencies: [infrastructure]
  - name: infrastructure
    pattern: "src/Infrastructure/**"
"""

ORDER = "src/Domain/Order.cs"
ORDER_CODE = (
    "using App.Infrastructure;\n"
    "using Newtonsoft.Json;\n"
    "\n"
    "namespace App.Domain;\n"
    "\n"
    "public class Order\n"
    "{\n"
    "    Repo repo;\n"
    "    Settings settings;\n"
    "    JsonConvert json;\n"
    "    Money money;\n"
    "}\n"
)

LAYERED = {
    "App.csproj": SDK.format(body=""),
    ".headrace/rules.yaml": LAYER_RULES,
    ORDER: ORDER_CODE,
    "src/Domain/Money.cs": "namespace App.Domain;\n\npublic class Money { }\n",
    "src/Infrastructure/Repo.cs": "namespace App.Infrastructure;\n\npublic class Repo { }\n",
    "src/Infrastructure/Settings.cs": "namespace App;\n\npublic class Settings { }\n",
    "src/Infrastructure/Unused.cs": "namespace App.Infrastructure;\n\npublic class Unused { }\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="csharp")


def _dependency(result):
    return [(v.line, v.message) for v in result.violations if v.type == "dependency"]


def _forbidden(imported: str, source: str = "domain", target: str = "infrastructure") -> str:
    return f"dependency from the '{source}' layer on the '{target}' layer is forbidden ({imported})"


EXPECTED = [(1, _forbidden("App.Infrastructure")), (9, _forbidden("App.Settings"))]


# ---------- Layer dependencies ----------

def test_the_layer_check_supports_csharp():
    assert DependencyChecker.supports("csharp")


def test_a_using_and_an_enclosing_namespace_reference_of_a_forbidden_layer_are_reported(tmp_path):
    """The using on its line; Settings, reached through the enclosing namespace App, on the first line naming it;
    mutant: leave the implicit links out of the check"""
    assert _dependency(_guard(tmp_path, LAYERED).check_file(ORDER)) == EXPECTED


def test_a_using_whose_namespace_gives_no_referenced_type_is_judged_by_no_layer(tmp_path):
    """using App.Infrastructure; with no Infrastructure type named in the file links to no file"""
    code = "using App.Infrastructure;\n\nnamespace App.Domain;\n\npublic class Order { Money money; }\n"
    assert _dependency(_guard(tmp_path, {**LAYERED, ORDER: code}).check_file(ORDER)) == []


def test_a_file_being_written_is_checked_by_what_it_says(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    code = "using App.Infrastructure;\nnamespace App.Domain;\npublic class New { Repo repo; }\n"
    assert _dependency(guard.check_new_code("src/Domain/New.cs", code)) == [(1, _forbidden("App.Infrastructure"))]
    assert _dependency(guard.check_new_code(ORDER, "namespace App.Domain;\npublic class Order { }\n")) == []


def test_static_global_and_alias_usings_are_shown_as_the_scan_records_them(tmp_path):
    code = ("global using App.Infrastructure;\nusing static App.Infrastructure.Repo;\nusing R = App.Infrastructure.Repo;\n"
            "namespace App.Domain;\npublic class Order { Repo repo; }\n")
    assert _dependency(_guard(tmp_path, {**LAYERED, ORDER: code}).check_file(ORDER)) == [
        (1, _forbidden("global:App.Infrastructure")), (2, _forbidden("static:App.Infrastructure.Repo")),
        (3, _forbidden("App.Infrastructure.Repo"))]


def test_a_namespace_declared_in_two_layers_takes_the_layer_of_the_first_file_in_path_order(tmp_path):
    """App.Data is declared in src/Infrastructure/Repo.cs and src/Shared/Clock.cs: the first in path order decides
    (infrastructure, forbidden); mutant E06: the last in path order (shared, allowed)"""
    rules = LAYER_RULES + """  - name: shared
    pattern: "src/Shared/**"
"""
    files = {**LAYERED, ".headrace/rules.yaml": rules,
             "src/Infrastructure/Data/Repo.cs": "namespace App.Data;\npublic class Repo { }\n",
             "src/Shared/Clock.cs": "namespace App.Data;\npublic class Clock { }\n",
             ORDER: "using App.Data;\nnamespace App.Domain;\npublic class Order { Repo r; Clock c; }\n"}
    assert _dependency(_guard(tmp_path, files).check_file(ORDER)) == [(1, _forbidden("App.Data"))]


def test_a_project_global_using_declared_elsewhere_is_reported_on_the_first_line_naming_the_type(tmp_path):
    files = {**LAYERED, "src/GlobalUsings.cs": "global using App.Infrastructure;\n",
             ORDER: "namespace App.Domain;\n\npublic class Order\n{\n    Repo repo;\n}\n"}
    assert _dependency(_guard(tmp_path, files).check_file(ORDER)) == [(5, _forbidden("App.Infrastructure.Repo"))]


def test_without_scan_results_the_project_index_is_read_from_disk(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard._checker.check_new_code(ORDER, ORDER_CODE, {})) == EXPECTED


def test_dependency_checker_on_its_own_takes_a_resolution_context():
    layers = [{"name": "domain", "pattern": "src/Domain/**", "forbidden_dependencies": ["infrastructure"]},
              {"name": "infrastructure", "pattern": "src/Infrastructure/**"}]
    entries = [{"path": "src/Infrastructure/Repo.cs", "namespace": "App.Infrastructure", "classes": ["Repo"]}]
    context = ResolutionContext(csharp_projects=CsharpProjectIndex({}, entries))
    code = "using App.Infrastructure;\nnamespace App.Domain;\nclass V { Repo r; }\n"
    for resolution in (context, lambda: context):
        checker = DependencyChecker(layers, "csharp", resolution=resolution)
        assert [(v.line, v.message) for v in checker.check("src/Domain/V.cs", code, {})] == [
            (1, _forbidden("App.Infrastructure"))]
    assert DependencyChecker(layers, "csharp").check("src/Domain/V.cs", code, {}) == []
    checker = DependencyChecker(layers, "csharp", resolution=context)
    assert [(v.line, v.message) for v in checker.check("src/Domain/V.cs", code, {"files": entries})] == [
        (1, _forbidden("App.Infrastructure"))]


def test_layer_of_import_and_layer_cycles_for_csharp(tmp_path):
    files = {**LAYERED, "src/Infrastructure/Repo.cs": ("using App.Domain;\nnamespace App.Infrastructure;\n"
                                                       "public class Repo { Money money; }\n")}
    guard = _guard(tmp_path, files)
    checker = guard.dep_checker
    assert checker.layer_of_import(ORDER, "App.Infrastructure", guard.project_map) == "infrastructure"
    assert checker.layer_of_import(ORDER, "App.Infrastructure.Repo", guard.project_map) == "infrastructure"
    assert checker.layer_of_import(ORDER, "static:App.Infrastructure.Repo", guard.project_map) == "infrastructure"
    assert checker.layer_of_import(ORDER, "App.Missing", guard.project_map) == "unknown"
    assert checker.layer_of_import(ORDER, "Newtonsoft.Json", guard.project_map) == "unknown"
    assert set(checker.layer_edges(guard.project_map)) == {("domain", "infrastructure"), ("infrastructure", "domain")}
    assert guard.get_dependency_report()["layer_cycles"] == [["domain", "infrastructure"]]


def test_layer_edges_follow_the_enclosing_namespace_links(tmp_path):
    files = {**LAYERED, ORDER: "namespace App.Domain;\npublic class Order { Settings settings; }\n"}
    guard = _guard(tmp_path, files)
    assert guard.dep_checker.layer_edges(guard.project_map) == [("domain", "infrastructure")]


# ---------- Forbidden packages ----------

PACKAGE_RULES = LAYER_RULES.replace(
    "    forbidden_dependencies: [infrastructure]\n",
    "    forbidden_dependencies: [infrastructure]\n    forbidden_packages: [Microsoft.EntityFrameworkCore]\n",
) + "forbidden_packages: [Newtonsoft.Json, System.Data, App, Serilog.Sinks]\n"

PACKAGE_CODE = (
    "using Newtonsoft.Json.Linq;\n"
    "using Newtonsoft.Jsonx;\n"
    "using static System.Data.DbType;\n"
    "global using Microsoft.EntityFrameworkCore;\n"
    "using J = Newtonsoft.Json;\n"
    "using App.Infrastructure;\n"
    "using global::Serilog.Sinks.File;\n"
    "using Serilog;\n"
    "namespace App.Domain;\n"
    "public class Repo2 { }\n"
)


def test_forbidden_packages_match_csharp_names_on_dot_segments(tmp_path):
    """Mutants: compare with / segments; a static: path compared with its prefix; global: kept"""
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES, "src/Domain/Repo2.cs": PACKAGE_CODE}
    assert _dependency(_guard(tmp_path, files).check_file("src/Domain/Repo2.cs")) == [
        (1, "no file may import the package 'Newtonsoft.Json' (imported as 'Newtonsoft.Json.Linq')"),
        (3, "no file may import the package 'System.Data' (imported as 'static:System.Data.DbType')"),
        (4, "layer 'domain' must not import the package 'Microsoft.EntityFrameworkCore' (imported as "
            "'global:Microsoft.EntityFrameworkCore')"),
        (5, "no file may import the package 'Newtonsoft.Json' (imported as 'Newtonsoft.Json')"),
        (7, "no file may import the package 'Serilog.Sinks' (imported as 'Serilog.Sinks.File')"),
    ]


def test_a_global_using_is_judged_in_its_own_file_only(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES,
             "src/GlobalUsings.cs": "global using Newtonsoft.Json;\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("src/GlobalUsings.cs")) == [
        (1, "no file may import the package 'Newtonsoft.Json' (imported as 'global:Newtonsoft.Json')")]
    assert [message for _, message in _dependency(guard.check_file(ORDER)) if "package" in message] == [
        "no file may import the package 'Newtonsoft.Json' (imported as 'Newtonsoft.Json')"]


def test_a_vendor_namespace_the_project_declares_is_not_a_forbidden_package(tmp_path):
    """The documented limitation (review finding 19): MediatR's extension hosts declare
    Microsoft.Extensions.DependencyInjection, so a using of it is the project's own"""
    files = {".headrace/rules.yaml": "forbidden_packages: [Microsoft.Extensions]\n",
             "src/MediatR/MediatR.csproj": SDK.format(body=""),
             "src/MediatR/MicrosoftExtensionsDI/Registrar.cs":
                 "namespace Microsoft.Extensions.DependencyInjection;\npublic static class Registrar { }\n",
             "src/App/App.csproj": SDK.format(body='<ItemGroup><ProjectReference '
                                                   'Include="..\\MediatR\\MediatR.csproj" /></ItemGroup>'),
             "src/App/Startup.cs": ("using Microsoft.Extensions.DependencyInjection;\n"
                                    "using Microsoft.Extensions.Logging;\nnamespace App;\npublic class Startup { }\n")}
    assert _dependency(_guard(tmp_path, files).check_file("src/App/Startup.cs")) == [
        (2, "no file may import the package 'Microsoft.Extensions' (imported as 'Microsoft.Extensions.Logging')")]


def test_forbidden_packages_apply_to_a_file_being_written(tmp_path):
    guard = _guard(tmp_path, {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES})
    assert _dependency(guard.check_new_code("src/Domain/New.cs", "using Microsoft.EntityFrameworkCore.Design;\n")) == [
        (1, "layer 'domain' must not import the package 'Microsoft.EntityFrameworkCore' (imported as "
            "'Microsoft.EntityFrameworkCore.Design')")]


NESTED_ALIASES = {
    ".headrace/rules.yaml": "forbidden_packages: [App]\n",
    "App.csproj": SDK.format(body=""),
    "src/Models/Order.cs": "namespace App.Models;\npublic class Order { public class Nested { } }\n",
    "src/Existing.cs": ("using O = App.Models.Order;\nusing static App.Models.Order;\n"
                        "using N = App.Models.Order.Nested;\nusing static App.Models.Order.Nested;\n"
                        "namespace App.Use;\npublic class Existing { O o; N n; }\n"),
}


def test_an_alias_of_an_own_type_is_judged_alike_in_a_scanned_file_and_a_file_being_written(tmp_path):
    """B-3: _check_csharp hands the content's aliases to is_external, so check_new_code on a new file agrees with
    check_file; B-4: an alias or using static of a nested type is the project's own when resolution finds the type's
    files; mutants: is_external reading the entry's aliases only, or the namespace tests only"""
    guard = _guard(tmp_path, NESTED_ALIASES)
    code = NESTED_ALIASES["src/Existing.cs"]
    assert _dependency(guard.check_file("src/Existing.cs")) == []
    assert _dependency(guard.check_new_code("src/Existing.cs", code)) == []
    assert _dependency(guard.check_new_code("src/New.cs", code)) == []
    # An alias of a type no file declares stays external
    assert _dependency(guard.check_new_code("src/New.cs", "using G = App.Gone.Thing;\nnamespace App.Use;\n")) == [
        (1, "no file may import the package 'App' (imported as 'App.Gone.Thing')")]


def test_a_using_inside_a_namespace_block_is_judged_in_its_resolved_form(tmp_path):
    """B-7: namespace App { using Infrastructure; } is App.Infrastructure for the layer check (shown resolved) and for
    forbidden_packages (Json declared by the project as App.Json is its own, so the entry Json does not match);
    mutant: judge the using as written"""
    code = ("namespace App\n{\n    using Infrastructure;\n    using Json;\n    namespace Domain\n    {\n"
            "        public class Block { Repo repo; Parser parser; }\n    }\n}\n")
    files = {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + "forbidden_packages: [Json, Infrastructure]\n",
             "src/Shared/Parser.cs": "namespace App.Json;\npublic class Parser { }\n",
             "src/Domain/Block.cs": code}
    guard = _guard(tmp_path, files)
    expected = [(3, _forbidden("App.Infrastructure"))]
    assert _dependency(guard.check_file("src/Domain/Block.cs")) == expected
    assert _dependency(guard.check_new_code("src/Domain/New.cs", code)) == expected
    # A block using no enclosing namespace makes the project's own is compared as written
    outside = "namespace App\n{\n    using Json.Linq;\n    public class Outside { }\n}\n"
    assert _dependency(guard.check_new_code("src/Domain/Outside.cs", outside)) == [
        (3, "no file may import the package 'Json' (imported as 'Json.Linq')")]
    # After a file-scoped namespace a using is in its scope too, unless it holds global::
    scoped = "namespace App;\nusing Json;\nusing global::Json.Linq;\npublic class Scoped { Parser p; }\n"
    assert _dependency(guard.check_new_code("src/Domain/Scoped.cs", scoped)) == [
        (3, "no file may import the package 'Json' (imported as 'Json.Linq')")]


def test_check_dependency_tool_accepts_csharp_names(tmp_path):
    from headrace.tools import get_all_tools
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    guard = _guard(tmp_path, {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES.replace(" App,", "")})
    for target, layer, forbidden in (("App.Infrastructure.Repo", "infrastructure", True),
                                     ("App.Infrastructure", "infrastructure", True),
                                     ("App.Settings", "infrastructure", True),
                                     ("App.Domain.Money", "domain", False),
                                     ("App.Missing", "unknown", False),
                                     ("Newtonsoft.Json.Linq", "unknown", True),
                                     ("Serilog", "unknown", False),
                                     ("src/Infrastructure/Repo.cs", "infrastructure", True)):
        result = tool.execute_tool(guard, {"source": ORDER, "target": target})
        assert (result["target_layer"], result["is_forbidden"]) == (layer, forbidden), target


# ---------- Scope ----------

SCOPED = {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + 'scope: ["src/Domain/**"]\n'}


def test_usings_of_files_outside_scope_resolve(tmp_path):
    guard = _guard(tmp_path, SCOPED)
    assert {entry["path"] for entry in guard.project_map["files"]} == {ORDER, "src/Domain/Money.cs"}
    assert _dependency(guard.check_file(ORDER)) == EXPECTED


def _touch(path: Path) -> None:
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))


def test_files_and_project_files_outside_scope_are_read_again_when_they_change(tmp_path):
    files = {**SCOPED, "App.csproj": SDK.format(body='<ItemGroup><Compile Remove="src\\Infrastructure\\**" />'
                                                     '</ItemGroup>'),
             "src/Infrastructure/Infrastructure.csproj": SDK.format(body="")}
    guard = _guard(tmp_path, files)
    code = "using App.Infrastructure;\nnamespace App.Domain;\npublic class New { Repo repo; }\n"
    # App does not reference the Infrastructure project: nothing resolves
    assert _dependency(guard.check_new_code("src/Domain/New.cs", code)) == []
    project = tmp_path / "App.csproj"
    project.write_text(SDK.format(body='<ItemGroup><Compile Remove="src\\Infrastructure\\**" />'
                                       '<ProjectReference Include="src\\Infrastructure\\Infrastructure.csproj" />'
                                       '</ItemGroup>'), encoding="utf-8")
    _touch(project)
    assert _dependency(guard.check_new_code("src/Domain/New.cs", code)) == [(1, _forbidden("App.Infrastructure"))]
    repo = tmp_path / "src/Infrastructure/Repo.cs"
    repo.write_text("namespace App.Moved;\npublic class Repo { }\n", encoding="utf-8")
    _touch(repo)
    assert _dependency(guard.check_new_code("src/Domain/New.cs", code)) == []


def test_scoped_and_unscoped_resolution_agree(tmp_path):
    """Review finding 28 (a): the disk fallback of a scoped project follows the rules of a full scan"""
    code = ("using App.Infrastructure;\nusing App.Missing;\nusing Newtonsoft.Json;\nnamespace App.Domain;\n"
            "public class New { Repo repo; Settings settings; Money money; }\n")
    results = {}
    for rules, where in ((LAYER_RULES + 'scope: ["src/Domain/**"]\n', "scoped"), (LAYER_RULES, "full")):
        guard = _guard(tmp_path / where, {**LAYERED, ".headrace/rules.yaml": rules})
        results[where] = _dependency(guard.check_new_code("src/Domain/New.cs", code))
    assert results["scoped"] == results["full"] == [(1, _forbidden("App.Infrastructure")),
                                                    (5, _forbidden("App.Settings"))]


def test_the_scoped_family_files_hold_the_project_files(tmp_path):
    guard = _guard(tmp_path, {**SCOPED, "App.sln": "", "src/App.slnx": "<Solution />",
                              "src/Directory.Build.props": "<Project />", "src/NotDirectory.Build.props": "<Project />",
                              "src/notes.csproj.txt": "x"})
    assert guard._checker._family_files("csharp") == [
        "App.csproj", "App.sln", "src/App.slnx", "src/Directory.Build.props", "src/Domain/Money.cs", ORDER,
        "src/Infrastructure/Repo.cs", "src/Infrastructure/Settings.cs", "src/Infrastructure/Unused.cs"]


def test_every_disk_index_family_names_csharp_with_its_build_files():
    from headrace.checkers.dependency import DISK_INDEX_FAMILIES
    from headrace.sync import FAMILY_INDEXES
    assert "csharp" in DISK_INDEX_FAMILIES
    assert FAMILY_INDEXES["csharp"].field == "csharp_projects"
    assert FAMILY_INDEXES["csharp"].manifests == ("*.csproj", "*.sln", "*.slnx", "Directory.Build.props")
