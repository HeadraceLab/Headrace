"""Round 1 of the milestone review, the decided resolution: the own-namespace rule, the MSBuild reading limits,
qualified type names, project-wide usings and aliases, the dependency messages, and usings inside a namespace (split
out of tests/test_csharp_docs.py, which keeps the GUIDE "Supported languages" part)."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.patterns import ForbiddenPatternChecker

from _csharp_docs import README, CONFIG, CSPROJ, _section, _write, _index, _dependencies, _unreleased, _config_section
from test_csharp_docs import _line


# ---------- round 1 of the milestone review: the decided behaviour ----------

def test_own_namespace_rule_is_the_exact_namespace_or_a_root_namespace_prefix():
    """D-1: a namespace above a declared one is external (design section 6, decision 2026-11-04 20:4x)"""
    readme = _line(README, "- **Recognition of dependencies between files**:")
    # R2D-3: the GUIDE states the rule in the CHANGELOG's one-sentence form, for a visible project
    assert ("A namespace that a visible scanned file declares exactly, or that equals or is a `.`-segment prefix of "
            "the `RootNamespace` or `AssemblyName` of a visible project (each defaulting to the project file name), is "
            "the project's own, and a name there that names nothing found links to no file; the other namespaces (the "
            ".NET libraries, NuGet packages, the namespaces of the SDK's implicit usings, and a namespace above one the "
            "project declares, such as `System` above a `System.Diagnostics.CodeAnalysis` polyfill) are external.") \
        in readme
    assert "A using of a namespace no file declares" not in readme and "a project's `RootNamespace`" not in readme
    bullet = _line(_section(CONFIG, "### Forbidden packages"), "- C#:")
    assert ("Only external usings are matched: a namespace that a visible scanned file declares exactly is the "
            "project's own by the rules of \"Determining the target layer\" above.") in bullet
    resolution = _line(_unreleased("Added"), "- C# layer dependencies and import resolution:")
    assert ("A namespace that a visible scanned file declares exactly, or that equals or is a `.`-segment prefix of "
            "the `RootNamespace` or `AssemblyName` of a visible project (each defaulting to the project file name), is "
            "the project's own (a name there that names nothing found has no edge and no layer); every other namespace "
            "(the .NET libraries, NuGet packages, and a namespace above one the project declares, such as `System` "
            "above a `System.Diagnostics.CodeAnalysis` polyfill) is external.") in resolution


def test_a_namespace_above_a_polyfill_is_external(tmp_path):
    """D-1, run: `using System;` stays a forbidden package next to a System.Diagnostics.CodeAnalysis polyfill, and a
    prefix of the RootNamespace is the project's own"""
    csproj = CSPROJ.replace("</TargetFramework>", "</TargetFramework>\n    <RootNamespace>Acme.App</RootNamespace>")
    _write(tmp_path, {"App.csproj": csproj, ".headrace/rules.yaml": "forbidden_packages: [System, Acme]\n",
                      "Polyfills/NullableAttributes.cs": "namespace System.Diagnostics.CodeAnalysis;\n"
                                                         "internal sealed class AllowNullAttribute { }\n",
                      "src/A.cs": "using System;\nusing Acme;\nusing System.Diagnostics.CodeAnalysis;\n"
                                  "namespace App;\nclass A { }\n"})
    guard = Headrace(str(tmp_path))
    guard.scan_project()
    result = guard.check_file("src/A.cs")
    assert [v.line for v in result.violations if v.type == "dependency"] == [1]


def test_msbuild_reading_limits_are_stated():
    """D-2: `<Import>` is not followed (nearest `Directory.Build.props` only), `DisableTransitiveProjectReferences` is
    not read (design 2.3, design review finding 15, section 6)"""
    item = _line(README, "- **C# recognition is approximate**:")
    assert ("a property or item with a `Condition` attribute is read only when the condition is `true` or "
            "`$(MSBuildProjectName.EndsWith('X'))`, optionally negated with `!`; `<Import>` elements are not followed, "
            "so of the `Directory.Build.props` files above a project only the nearest one contributes; and "
            "`DisableTransitiveProjectReferences` is not read, so an SDK-style project always sees its project "
            "references transitively.") in item
    bullet = _line(_config_section(2), "   - C# `using` directives name")
    assert ("transitively when it is an SDK-style project (`<Project Sdk=\"...\">`), whatever its "
            "`DisableTransitiveProjectReferences`, and directly when it is an old-style one") in bullet
    assert ("a `<Using Include>` item (with `Static` and `Alias`) of the project file or of the nearest "
            "`Directory.Build.props` at or above its directory") in bullet
    import headrace.csharp_projects as projects
    source = Path(projects.__file__).read_text(encoding="utf-8")
    assert "its Import elements are not followed" in source
    assert "DisableTransitiveProjectReferences is\nnot read" in source


QUALIFIED = ("a type the file names only by a qualified name (`new App.Services.OrderService()`, `Services.OrderService` "
             "inside `namespace App`) is not a dependency, whatever usings the file has and whatever namespace encloses "
             "it, since the identifiers after a `.` are not read as type names unless the identifier before the `.` is "
             "one of the file's aliases (`using M = App.Models;` and `M.Order` use `Order`); a using whose namespace the "
             "file uses only in that form links to no file and gives no layer finding")


def test_a_fully_qualified_type_name_alone_is_no_dependency():
    """D-3, widened by R2D-1 after B-8: the identifiers after a `.` are no type names unless an alias stands before
    the `.`, so a qualified name gives no edge whatever the usings and enclosing namespaces"""
    readme = _line(README, "- **Recognition of dependencies between files**:")
    assert ("the first level that declares the name gives the edges, so C# file cycles include references within one "
            "namespace, which Java and Kotlin do not record; " + QUALIFIED + ";") in readme
    bullet = _line(_config_section(2), "   - C# `using` directives name")
    assert "and the first level that declares the name gives the edges; " + QUALIFIED + "." in bullet
    assert "with no using of its namespace and outside the file's enclosing namespaces" not in README + CONFIG


def test_a_fully_qualified_type_name_alone_gives_no_layer_violation(tmp_path):
    """D-3 and R2D-1, run: the qualified name links to no file, with a using of its namespace, inside an enclosing
    namespace, or partly qualified, while the same type through a using or an alias does"""
    rules = ("layers:\n  - name: repositories\n    pattern: \"src/Repositories/**\"\n    forbidden_dependencies: [services]\n"
             "  - name: services\n    pattern: \"src/Services/**\"\n")
    _write(tmp_path, {"App.csproj": CSPROJ, ".headrace/rules.yaml": rules,
                      "src/Services/OrderService.cs": "namespace App.Services;\npublic class OrderService { }\n",
                      "src/Repositories/Qualified.cs": "namespace App.Repositories;\npublic class Qualified\n{\n"
                                                       "    object Make() => new App.Services.OrderService();\n}\n",
                      "src/Repositories/WithUsing.cs": "using App.Services;\nnamespace App.Repositories;\n"
                                                       "public class WithUsing\n{\n"
                                                       "    object Make() => new App.Services.OrderService();\n}\n",
                      "src/Repositories/Partly.cs": "namespace App\n{\n    public class Partly\n    {\n"
                                                    "        object Make() => new Services.OrderService();\n    }\n}\n",
                      "src/Repositories/Imported.cs": "using App.Services;\nnamespace App.Repositories;\n"
                                                      "public class Imported\n{\n    OrderService Make() => null;\n}\n",
                      "src/Repositories/Aliased.cs": "using S = App.Services;\nnamespace App.Repositories;\n"
                                                     "public class Aliased\n{\n    S.OrderService Make() => null;\n}\n"})
    guard = Headrace(str(tmp_path))
    guard.scan_project()
    for path in ("Qualified", "WithUsing", "Partly"):
        assert [v for v in guard.check_file(f"src/Repositories/{path}.cs").violations if v.type == "dependency"] == [], path
    assert [v.line for v in guard.check_file("src/Repositories/Imported.cs").violations if v.type == "dependency"] == [1]
    assert [v.line for v in guard.check_file("src/Repositories/Aliased.cs").violations if v.type == "dependency"] == [1]


GLOBAL_ALIAS = ("a file that uses a type only through a project-wide alias (a `global using` alias in another file, "
                "or a `<Using Include>` item with `Alias`) links to the type's files, so the graph and the cycles count "
                "the dependency, but gets no layer finding for it")


def test_a_type_used_through_another_files_global_alias_is_a_known_limitation():
    """R2D-2 (round-2 decisions: a Known limitations sentence rather than a code change)"""
    readme = _line(README, "- **Recognition of dependencies between files**:")
    assert "links to no file and gives no layer finding; " + GLOBAL_ALIAS + "; a file that uses more than 10,000" in readme


PROJECT_WIDE_RULES = ("layers:\n  - name: controllers\n    pattern: \"src/Controllers/**\"\n"
                      "    forbidden_dependencies: [repositories]\n  - name: repositories\n"
                      "    pattern: \"src/Repositories/**\"\n")
REPOSITORY = "namespace App.Repositories;\npublic class OrderRepository { public static void Find() { } }\n"


@pytest.mark.parametrize("items, files", [
    ("", {"src/G.cs": "global using App.Repositories;\n"}),
    ("", {"src/G.cs": "global using static App.Repositories.OrderRepository;\n"}),
    ('<ItemGroup><Using Include="App.Repositories" /></ItemGroup>', {}),
    ('<ItemGroup><Using Include="App.Repositories.OrderRepository" Static="true" /></ItemGroup>', {}),
])
def test_a_type_reached_through_a_project_wide_using_is_reported_by_its_qualified_name(tmp_path, items, files):
    """R2D-2, run: the qualified type name on the line of its first use"""
    use = "namespace App.Controllers;\npublic class U\n{\n    void M() { OrderRepository.Find(); }\n}\n"
    csproj = CSPROJ.replace("</Project>", items + "</Project>")
    _write(tmp_path, {"App.csproj": csproj, ".headrace/rules.yaml": PROJECT_WIDE_RULES,
                      "src/Repositories/OrderRepository.cs": REPOSITORY, "src/Controllers/U.cs": use, **files})
    guard = Headrace(str(tmp_path))
    guard.scan_project()
    assert _dependencies(guard, "src/Controllers/U.cs") == [
        (4, "dependency from the 'controllers' layer on the 'repositories' layer is forbidden "
            "(App.Repositories.OrderRepository)")]


@pytest.mark.parametrize("items, files", [
    ("", {"src/G.cs": "global using Repo = App.Repositories.OrderRepository;\n"}),
    ('<ItemGroup><Using Include="App.Repositories.OrderRepository" Alias="Repo" /></ItemGroup>', {}),
])
def test_a_type_used_through_another_files_global_alias_links_without_a_layer_finding(tmp_path, items, files):
    """R2D-2, run: the link is there, the layer finding is not"""
    use = "namespace App.Controllers;\npublic class U\n{\n    void M() { Repo.Find(); }\n}\n"
    csproj = CSPROJ.replace("</Project>", items + "</Project>")
    files = {"App.csproj": csproj, ".headrace/rules.yaml": PROJECT_WIDE_RULES,
             "src/Repositories/OrderRepository.cs": REPOSITORY, "src/Controllers/U.cs": use, **files}
    assert _index(tmp_path, files).implicit_targets("src/Controllers/U.cs") == ["src/Repositories/OrderRepository.cs"]
    guard = Headrace(str(tmp_path))
    guard.scan_project()
    assert _dependencies(guard, "src/Controllers/U.cs") == []


DEPENDENCY_MESSAGE = "dependency from the 'controllers' layer on the 'repositories' layer is forbidden (App.Repositories)"
PACKAGE_MESSAGES = ("layer 'views' must not import the package 'Newtonsoft.Json' (imported as 'Newtonsoft.Json.Linq')",
                    "no file may import the package 'System' (imported as 'static:System.Math')")


def test_config_dependency_messages_and_own_rule_cover_csharp():
    """D-5: the message-format clause, the example lines, the project's-own clause and the disk index for C#"""
    block = _config_section(2)
    fmt = _line(block, "When a rule is violated, an error-level `dependency` violation is recorded")
    assert ("; for C# files, it is the `using` directive as the scan records it, or the form it resolves to when it is "
            "written inside a namespace (`App.Repositories`; a `using static` "
            "with its `static:` prefix and a `global using` with its `global:` prefix, as in "
            "`(global:static:App.Repositories.OrderRepository)`; an alias as its target, a generic target as the name "
            "before `<`), or, for a type the file uses from its enclosing namespaces, through a `global using` of "
            "another file, or through a `<Using Include>` item, the qualified name of the type (`App.Shared`, "
            "`App.Repositories.OrderRepository`), reported on the line of its first use;") in fmt
    # R2D-11: a using alone is no dependency, so the example needs a used type
    assert ("when a C# file of the `controllers` layer uses a type of the `repositories` layer through a `using` "
            "of its namespace," in fmt)
    assert "\n" + DEPENDENCY_MESSAGE + "\n" in block
    assert ("the fifth from a Rust file, the sixth from a PHP file, the seventh from a C# file,"
            in _line(block, "The first comes from a Python file"))
    packages = _section(CONFIG, "### Forbidden packages")
    for message in PACKAGE_MESSAGES:
        assert "\n" + message + "\n" in packages, message
    # R2D-12: the odd and the even lines of all eight, then the language of each pair
    assert ("The odd lines come from entries of the `views` layer and the even lines from the top-level "
            "`forbidden_packages`; the first and the second come from a Python file, "
            "the third and the fourth come from a Rust file, whose `use tokio::sync::{mpsc, oneshot};` is reported once, "
            "by its first path, the fifth and the sixth come from a PHP file, whose `use Illuminate\\Support\\Str;` the "
            "`views` layer forbids and whose `use Symfony\\Component\\Process\\Process;` the top-level `Symfony` entry "
            "forbids, the seventh and the eighth come from a C# file, whose `using Newtonsoft.Json.Linq;` the "
            "`views` layer forbids and whose `using static System.Math;` the top-level `System` entry forbids,") \
        in _line(packages, "The odd lines come from entries of the `views` layer")
    own = _line(packages, "The check covers imports that resolve outside the project")
    assert ("; in C#, a using counts as the project's own when it resolves to a project file, when a visible scanned "
            "file declares exactly its namespace, or when the namespace equals or is a `.`-segment prefix of the "
            "`RootNamespace` or `AssemblyName` of a visible project, and every other using, the .NET libraries and "
            "NuGet packages included, is checked;") in own
    assert ("; in C#, `Headrace` reads the project's `*.csproj`, `Directory.Build.props`, and `.cs` files from disk, so a "
            "using is the project's own by the rules above without a scan;") in own
    from headrace.checkers.dependency import DISK_INDEX_FAMILIES
    assert "csharp" in DISK_INDEX_FAMILIES


def test_config_csharp_dependency_messages_are_real(tmp_path):
    """D-5, run: the example lines of section 2"""
    rules = ("forbidden_packages: [System]\nlayers:\n  - name: controllers\n    pattern: \"src/Controllers/**\"\n"
             "    forbidden_dependencies: [repositories]\n  - name: views\n    pattern: \"src/Views/**\"\n"
             "    forbidden_packages: [Newtonsoft.Json]\n  - name: repositories\n    pattern: \"src/Repositories/**\"\n")
    _write(tmp_path, {"App.csproj": CSPROJ, ".headrace/rules.yaml": rules,
                      "src/Repositories/OrderRepository.cs": "namespace App.Repositories;\npublic class OrderRepository { }\n",
                      "src/Controllers/A.cs": "using App.Repositories;\nnamespace App.Controllers;\n"
                                              "public class A { OrderRepository r; }\n",
                      "src/Views/V.cs": "using Newtonsoft.Json.Linq;\nusing static System.Math;\nnamespace App.Views;\n"
                                        "public class V { }\n",
                      "src/Controllers/Unused.cs": "using App.Repositories;\nnamespace App.Controllers;\n"
                                                   "public class Unused { }\n"})
    guard = Headrace(str(tmp_path))
    guard.scan_project()
    messages = [v.message for path in ("src/Controllers/A.cs", "src/Views/V.cs")
                for v in guard.check_file(path).violations if v.type == "dependency"]
    assert messages == [DEPENDENCY_MESSAGE, *PACKAGE_MESSAGES]
    assert _dependencies(guard, "src/Controllers/Unused.cs") == []


INNER_USING = ("a `using` written inside a namespace block, or after a file-scoped namespace, is resolved as the compiler resolves it: its name is tried as `<enclosing namespace>.<name>` from the innermost enclosing namespace outward, the first form that is the project's own wins, and otherwise it is read as written; its links, the project's-own rule, `forbidden_packages`, and the layer message use that form (`using Models;` inside `namespace App { ... }` gives `(App.Models)` when `App.Models` is the project's own), and a using that holds `global::` or an extern alias `X::` is read as written")


INNER_SCOPE = ("such a using applies to the whole file and is looked up, as the file's other usings are, after all the "
               "enclosing namespaces and the global namespace, where the compiler limits it to its block and searches it "
               "before the types of the outer namespaces")


def test_a_using_inside_a_namespace_block_applies_to_the_whole_file_after_the_enclosing_namespaces(tmp_path):
    """R2D-5 (round-2 decisions: a Known limitations sentence; B-7 decided the name only), run: a block's using
    links a type used in another namespace block, and a type of an enclosing namespace wins over it"""
    files = {"App.csproj": CSPROJ, "src/Models/Shared.cs": "namespace App.Models;\npublic class Shared { }\n",
             "src/Shared.cs": "namespace App;\npublic class Shared { }\n",
             "src/Repositories/OrderRepository.cs": "namespace App.Repositories;\npublic class OrderRepository { }\n",
             "src/Controllers/Two.cs": "namespace App.Other\n{\n    using App.Repositories;\n}\nnamespace App.Controllers\n"
                                       "{\n    class Two { OrderRepository r; }\n}\n",
             "src/Controllers/Inner.cs": "namespace App.Controllers\n{\n    using App.Models;\n    class Inner { Shared s; }\n}\n"}
    index = _index(tmp_path, files)
    assert [(link.source, link.targets) for link in index.links("src/Controllers/Two.cs")] == [
        ("App.Repositories", ("src/Repositories/OrderRepository.cs",))]
    assert [(link.source, link.targets) for link in index.links("src/Controllers/Inner.cs")] == [("", ("src/Shared.cs",))]


def test_a_using_inside_a_namespace_block_is_resolved_as_the_compiler_does(tmp_path):
    """D-6 = B-7 (design section 6, round-1 decisions), run: the resolved form in the layer message, `global::` read
    as written, and a block's using binding a dangerous call in another namespace of the file"""
    readme = _line(README, "- **Recognition of dependencies between files**:")
    assert "and a project-wide alias linking every file; " + INNER_USING + "; " + INNER_SCOPE + "." in readme
    bullet = _line(_config_section(2), "   - C# `using` directives name")
    assert "link the file whatever it uses; " + INNER_USING + "; " + INNER_SCOPE + "." in bullet
    # The dangerous-calls sentence keeps its own rule
    assert "a `using` directive written inside a namespace block applies to the whole file" in \
        _line(README, "- **C# recognition is approximate**:")
    rules = ("forbidden_packages: [Models]\nlayers:\n  - name: web\n    pattern: \"Web/**\"\n"
             "    forbidden_dependencies: [data]\n  - name: data\n    pattern: \"Data/**\"\n")
    _write(tmp_path, {"App.csproj": CSPROJ, ".headrace/rules.yaml": rules,
                      "Data/Order.cs": "namespace App.Models;\npublic class Order { }\n",
                      "Web/Page.cs": "namespace App\n{\n    using Models;\n    public class Page { Order o; }\n}\n",
                      "Web/Scoped.cs": "namespace App;\nusing Models;\npublic class Scoped { Order o; }\n",
                      "Web/Global.cs": "namespace App\n{\n    using global::Models;\n    public class Global { }\n}\n"})
    guard = Headrace(str(tmp_path))
    guard.scan_project()
    layer = "dependency from the 'web' layer on the 'data' layer is forbidden (App.Models)"
    assert _dependencies(guard, "Web/Page.cs") == [(3, layer)]
    assert _dependencies(guard, "Web/Scoped.cs") == [(2, layer)]
    assert _dependencies(guard, "Web/Global.cs") == [(3, "no file may import the package 'Models' (imported as 'Models')")]
    code = ('namespace A { using System.Diagnostics; }\n'
            'namespace B { class C { void M(string x) { Process.Start("cmd", "/c " + x); } } }\n')
    assert len(ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "csharp")) == 1
