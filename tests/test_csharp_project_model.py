"""The C# project model (headrace.csharp_projects, design section 2.3 with the decisions 12-16, 20, 23, 29 and 30 of
section 5): every .csproj on the way from each .cs file up to the project root (never at or below bin/ or obj/) is
read by a safe XML reader (a size cap of 1 MB; a DOCTYPE or ENTITY declaration refuses the file, which then reads as
an empty manifest; no external resource), with the nearest Directory.Build.props contributing every property and item
the reader knows (the project file winning on a property). A property or item with a Condition is read only when the
condition is true or $(MSBuildProjectName.EndsWith('X')), optionally negated. A file belongs to its nearest project
(Compile Remove of a plain directory or a ** glob honoured; an old-style project's Compile Include list honoured; a
Compile Include reaching outside the project directory not followed); a file under no project belongs to the implicit
project of the root ("", or "." when a project file in the root holds ""); two project files in one directory: the one named like the directory owns the files, else
the first in sorted order. A test project: IsTestProject true, a test-framework PackageReference (case-insensitive,
with or without Version), or a directory or file name ending in .Tests, .Test, .UnitTests, .IntegrationTests or
.Specs. CsharpProjectIndex.visible gives a file its own project and the projects it references (transitively for an
SDK-style project, directly for an old-style one); compile_together says whether two files compile together. The
scan results carry the model as csharp_projects."""
from pathlib import Path

import pytest

from headrace.csharp_projects import (
    build_project_model,
    csharp_project_model,
    empty_csharp_project_model,
    find_csharp_manifests,
)
from headrace.msbuild import _EMPTY_FACTS, DeclaresEntities, msbuild_facts
from headrace.scanner import ProjectScanner, build_project_map

SDK = '<Project Sdk="Microsoft.NET.Sdk">\n{body}\n</Project>\n'
OLD = ('<?xml version="1.0" encoding="utf-8"?>\n<Project ToolsVersion="15.0" '
       'xmlns="http://schemas.microsoft.com/developer/msbuild/2003">\n{body}\n</Project>\n')
CLASS = "namespace App;\n\npublic class {name} {{ }}\n"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            path.write_bytes(text)
        else:
            path.write_text(text, encoding="utf-8")
    return root


def _sdk(body: str = "") -> str:
    return SDK.format(body=body)


def _model(tmp_path, files: dict) -> dict:
    _write(tmp_path, files)
    return csharp_project_model(tmp_path, [{"path": rel} for rel in files if rel.endswith(".cs")])


# ---------- the MSBuild reader ----------

def test_the_reader_gives_the_sdk_style_the_properties_and_the_items():
    facts = msbuild_facts(_sdk(
        "<PropertyGroup><IsTestProject>true</IsTestProject><RootNamespace>App</RootNamespace></PropertyGroup>\n"
        "<ItemGroup><ProjectReference Include=\"..\\Core\\Core.csproj\" />"
        "<PackageReference Include=\"xunit\" Version=\"2.9.0\" /><Using Include=\"App.Models\" /></ItemGroup>"
    ).encode())
    assert facts.sdk is True
    assert ("IsTestProject", "true", ()) in facts.properties
    assert ("ProjectReference", {"Include": "..\\Core\\Core.csproj"}, ()) in facts.items
    assert ("Using", {"Include": "App.Models"}, ()) in facts.items


@pytest.mark.parametrize("text, sdk", [
    (OLD.format(body=""), False),
    ('<Project><Sdk Name="Microsoft.NET.Sdk" /></Project>', True),
    ('<Project><Import Project="Sdk.props" Sdk="Microsoft.NET.Sdk" /></Project>', True),
])
def test_the_sdk_style_is_the_sdk_attribute_an_sdk_element_or_an_sdk_import(text, sdk):
    assert msbuild_facts(text.encode()).sdk is sdk


def test_properties_and_items_inside_a_target_are_not_read():
    """A Target runs at build time, not at evaluation; mutant: read every PropertyGroup"""
    facts = msbuild_facts(_sdk("<Target Name=\"X\"><PropertyGroup><IsTestProject>true</IsTestProject>"
                               "</PropertyGroup><ItemGroup><Using Include=\"A\" /></ItemGroup></Target>").encode())
    assert facts.properties == [] and facts.items == []


def test_the_conditions_of_the_element_and_its_groups_are_kept():
    facts = msbuild_facts(_sdk("<PropertyGroup Condition=\"a\"><IsTestProject Condition=\"b\">true</IsTestProject>"
                               "</PropertyGroup><Choose><When Condition=\"c\"><ItemGroup><Using Include=\"A\" />"
                               "</ItemGroup></When><Otherwise><ItemGroup><Using Include=\"B\" /></ItemGroup>"
                               "</Otherwise></Choose>").encode())
    assert facts.properties == [("IsTestProject", "true", ("a", "b"))]
    assert facts.items[0] == ("Using", {"Include": "A"}, ("c",))
    # An Otherwise branch holds when no When does: a condition the reader never evaluates as true
    assert facts.items[1][0] == "Using" and len(facts.items[1][2]) == 1 and facts.items[1][2][0] != "true"


def test_a_group_nested_in_a_group_of_its_kind_is_descended_into_and_never_recorded():
    """Follow-up item 5: a nested ItemGroup (PropertyGroup) is no item (property); what it holds is read with its
    condition. Mutants: record every element directly in a group; skip what a nested group holds"""
    facts = msbuild_facts(_sdk("<ItemGroup><Using Include=\"A\" /><ItemGroup Condition=\"c\">"
                               "<Using Include=\"B\" /></ItemGroup></ItemGroup>"
                               "<PropertyGroup><RootNamespace>App</RootNamespace><PropertyGroup Condition=\"d\">"
                               "<IsTestProject>true</IsTestProject></PropertyGroup></PropertyGroup>").encode())
    assert facts.items == [("Using", {"Include": "A"}, ()), ("Using", {"Include": "B"}, ("c",))]
    assert facts.properties == [("RootNamespace", "App", ()), ("IsTestProject", "true", ("d",))]


def test_a_group_of_the_other_kind_inside_a_group_is_still_an_item_or_a_property():
    """Only a group of the same kind is descended into: a PropertyGroup in an ItemGroup stays what it was"""
    facts = msbuild_facts(_sdk("<ItemGroup><PropertyGroup><X>1</X></PropertyGroup></ItemGroup>").encode())
    assert [item[0] for item in facts.items] == ["PropertyGroup"] and facts.properties == []


@pytest.mark.parametrize("declaration", [
    '<!DOCTYPE Project [<!ENTITY x "y">]>',
    '<!DOCTYPE Project SYSTEM "http://example.invalid/x.dtd">',
    '<!doctype Project>',
])
def test_a_dtd_or_an_entity_declaration_refuses_the_file(declaration):
    """Never resolved, never expanded: the file reads as an empty manifest; mutant: drop the DOCTYPE check"""
    text = declaration + '\n<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><IsTestProject>true</IsTestProject>' \
                         '</PropertyGroup></Project>'
    with pytest.raises(DeclaresEntities):  # the model's answer; the one load makes it a refusal, said
        msbuild_facts(text.encode())


def test_a_dtd_in_utf16_is_refused_by_the_parser_itself():
    """The byte check cannot see a UTF-16 declaration; expat's DOCTYPE handler refuses it"""
    text = '<?xml version="1.0" encoding="utf-16"?><!DOCTYPE Project [<!ENTITY x "y">]><Project Sdk="S" />'
    with pytest.raises(DeclaresEntities):
        msbuild_facts(text.encode("utf-16"))


@pytest.mark.parametrize("data", [b"<Project", b"not xml", b"<Project>&undefined;</Project>", b"<Other Sdk=\"x\" />"])
def test_text_that_is_no_msbuild_project_reads_as_nothing(tmp_path, data):
    """The one load decides that such a text cannot be read (UNPARSED, said and named): the empty facts"""
    from headrace.msbuild import _read_facts
    from headrace.repository_files import UNPARSED, recorded_refusals
    from headrace.result_notes import check_in_hand
    (tmp_path / "App.csproj").write_bytes(data)
    with check_in_hand(), recorded_refusals() as found:
        assert _read_facts(tmp_path, "App.csproj") is _EMPTY_FACTS
    assert [refusal.kind for refusal in found] == [UNPARSED]


def test_an_empty_project_file_is_the_empty_facts():
    assert msbuild_facts(b"") is _EMPTY_FACTS


def test_a_byte_order_mark_and_crlf_are_read():
    facts = msbuild_facts(b"\xef\xbb\xbf" + _sdk("<PropertyGroup>\r\n<IsTestProject>true</IsTestProject>\r\n"
                                                 "</PropertyGroup>").replace("\n", "\r\n").encode())
    assert ("IsTestProject", "true", ()) in facts.properties


def test_a_project_file_above_the_size_cap_is_an_empty_manifest(tmp_path):
    """Read up to 1 MB; a larger file reads as an empty manifest (the project still owns its files); mutant: read it
    whole"""
    padding = "<!-- " + "x" * (1 << 20) + " -->"
    model = _model(tmp_path, {"src/App/App.csproj": _sdk("<PropertyGroup><IsTestProject>true</IsTestProject>"
                                                          "</PropertyGroup>" + padding),
                              "src/App/A.cs": CLASS.format(name="A")})
    assert model["files"] == {"src/App/A.cs": "src/App"}
    assert model["projects"]["src/App"]["test"] is False


def test_a_refused_project_file_still_owns_its_files(tmp_path):
    model = _model(tmp_path, {"src/App/App.csproj": '<!DOCTYPE x [<!ENTITY a "b">]><Project Sdk="S" />',
                              "src/App/A.cs": CLASS.format(name="A")})
    assert model["files"] == {"src/App/A.cs": "src/App"}


# ---------- conditions ----------

@pytest.mark.parametrize("condition, name, read", [
    ("true", "App", True),
    (" 'true' ", "App", True),
    ("$(MSBuildProjectName.EndsWith('Tests'))", "App.Tests", True),
    ("$(MSBuildProjectName.EndsWith('Tests'))", "App", False),
    ("!$(MSBuildProjectName.EndsWith('Tests'))", "App", True),
    ("!$(MSBuildProjectName.EndsWith('Tests'))", "App.Tests", False),
    ("'$(Configuration)' == 'Release'", "App", False),
    ("false", "App", False),
])
def test_a_condition_is_read_only_when_true_or_an_endswith_of_the_project_name(tmp_path, condition, name, read):
    """Serilog's Directory.Build.props shape; mutant: read every conditioned element"""
    model = _model(tmp_path, {
        "Directory.Build.props": f"<Project><PropertyGroup><IsTestProject Condition=\"{condition}\">true"
                                 "</IsTestProject></PropertyGroup></Project>",
        f"src/{name}/{name}.csproj": _sdk(), f"src/{name}/A.cs": CLASS.format(name="A")})
    assert model["projects"][f"src/{name}"]["test"] is (read or name.endswith(".Tests"))


def test_a_group_condition_counts_like_an_element_condition(tmp_path):
    model = _model(tmp_path, {
        "src/App/App.csproj": _sdk("<PropertyGroup Condition=\"'$(X)' == 'y'\"><IsTestProject>true</IsTestProject>"
                                   "</PropertyGroup>"), "src/App/A.cs": CLASS.format(name="A")})
    assert model["projects"]["src/App"]["test"] is False


# ---------- projects and the files they own ----------

def test_a_file_belongs_to_its_nearest_project_and_others_to_the_implicit_root_project(tmp_path):
    model = _model(tmp_path, {
        "src/App/App.csproj": _sdk(), "src/App/A.cs": CLASS.format(name="A"),
        "src/App/Inner/Inner.csproj": _sdk(), "src/App/Inner/Deep/B.cs": CLASS.format(name="B"),
        "samples/C.cs": CLASS.format(name="C"), "D.cs": CLASS.format(name="D")})
    assert model["files"] == {"src/App/A.cs": "src/App", "src/App/Inner/Deep/B.cs": "src/App/Inner",
                              "samples/C.cs": "", "D.cs": ""}
    assert model["projects"][""] == {"name": "", "references": [], "test": False, "global_usings": [], "sdk": True,
                                     "root_namespaces": []}
    assert model["projects"]["src/App"]["name"] == "App"


def test_a_project_file_at_or_below_bin_or_obj_is_never_read(tmp_path):
    files = {"src/App/App.csproj": _sdk(), "src/App/A.cs": CLASS.format(name="A"),
             "src/App/obj/Gen/Gen.csproj": _sdk(), "src/App/obj/Gen/G.cs": CLASS.format(name="G")}
    _write(tmp_path, files)
    assert set(find_csharp_manifests(tmp_path, ["src/App/obj/Gen/G.cs", "src/App/A.cs"])) == {"src/App"}
    model = csharp_project_model(tmp_path, [{"path": "src/App/obj/Gen/G.cs"}])
    assert model["files"] == {"src/App/obj/Gen/G.cs": "src/App"}


def test_two_project_files_in_one_directory(tmp_path):
    """The one named like the directory owns the files, else the first in sorted order; the file named like the
    directory sorts after the other one, so the name rule is needed (mutant B07: always the first in sorted order)"""
    named = _model(tmp_path / "named", {"src/App/Z.Tests.csproj": _sdk(), "src/App/App.csproj": _sdk(),
                                        "src/App/A.cs": CLASS.format(name="A")})
    assert named["projects"]["src/App"]["name"] == "App" and named["projects"]["src/App"]["test"] is False
    last = _model(tmp_path / "last", {"src/Web/Api.csproj": _sdk(), "src/Web/Web.csproj": _sdk(),
                                      "src/Web/A.cs": CLASS.format(name="A")})
    assert last["projects"]["src/Web"]["name"] == "Web"
    unnamed = _model(tmp_path / "unnamed", {"src/Lib/B.csproj": _sdk(), "src/Lib/A.csproj": _sdk(),
                                            "src/Lib/X.cs": CLASS.format(name="X")})
    assert unnamed["projects"]["src/Lib"]["name"] == "A"


@pytest.mark.parametrize("pattern, removed", [
    ("Legacy\\**", True),
    ("Legacy/**/*.cs", True),
    ("Legacy\\**\\*", True),
    ("Legacy", True),
    ("Legacy\\", True),
    ("**", True),
    ("**\\*.cs", True),
    ("Legacy\\*.cs", False),
    ("**\\Old*.cs", False),
    ("$(MSBuildThisFileDirectory)Legacy\\**", False),
])
def test_compile_remove_of_a_plain_directory_or_a_double_star_glob(tmp_path, pattern, removed):
    """A removed file belongs to the next project above, else the implicit root project; other patterns are ignored;
    mutant: ignore Compile Remove"""
    model = _model(tmp_path, {"Root.csproj": _sdk(), "src/App/App.csproj": _sdk(
        f"<ItemGroup><Compile Remove=\"{pattern}\" /></ItemGroup>"),
        "src/App/Legacy/OldThing.cs": CLASS.format(name="OldThing"), "src/App/A.cs": CLASS.format(name="A")})
    assert model["files"]["src/App/Legacy/OldThing.cs"] == ("" if removed else "src/App")
    assert model["files"]["src/App/A.cs"] == ("" if removed and pattern.startswith("**") else "src/App")


def test_an_old_style_project_owns_the_files_its_compile_include_list_names(tmp_path):
    model = _model(tmp_path, {
        "src/Old/Old.csproj": OLD.format(body="<ItemGroup><Compile Include=\"Listed.cs\" />"
                                              "<Compile Include=\"Sub\\**\\*.cs\" />"
                                              "<Compile Include=\"..\\Shared\\S.cs\" /></ItemGroup>"),
        "src/Old/Listed.cs": CLASS.format(name="Listed"), "src/Old/Unlisted.cs": CLASS.format(name="Unlisted"),
        "src/Old/Sub/Deep/D.cs": CLASS.format(name="D"), "src/Shared/S.cs": CLASS.format(name="S")})
    assert model["files"] == {"src/Old/Listed.cs": "src/Old", "src/Old/Sub/Deep/D.cs": "src/Old",
                              "src/Old/Unlisted.cs": "", "src/Shared/S.cs": ""}
    assert model["projects"]["src/Old"]["sdk"] is False


@pytest.mark.parametrize("pattern", ["*.cs", ".\\*.cs"])
def test_a_bare_star_cs_compile_include_is_the_level_of_the_project_directory(tmp_path, pattern):
    """B-6: <Compile Include="*.cs" /> holds the files directly in the project directory, as Sub\\*.cs holds those of
    Sub; a file below it is not held"""
    model = _model(tmp_path, {
        "src/Old/Old.csproj": OLD.format(body=f"<ItemGroup><Compile Include=\"{pattern}\" /></ItemGroup>"),
        "src/Old/A.cs": CLASS.format(name="A"), "src/Old/Sub/B.cs": CLASS.format(name="B")})
    assert model["files"] == {"src/Old/A.cs": "src/Old", "src/Old/Sub/B.cs": ""}


def test_an_old_style_project_without_a_compile_list_owns_its_directory(tmp_path):
    model = _model(tmp_path, {"src/Old/Old.csproj": OLD.format(body=""), "src/Old/A.cs": CLASS.format(name="A")})
    assert model["files"] == {"src/Old/A.cs": "src/Old"}


# ---------- the scan results ----------

def test_the_scan_results_carry_csharp_projects(tmp_path):
    _write(tmp_path, {"src/App/App.csproj": _sdk(), "src/App/A.cs": CLASS.format(name="A")})
    scanner = ProjectScanner(tmp_path, "csharp", gitignore=None)
    project_map = build_project_map(scanner.scan_files(), "csharp", tmp_path)
    assert project_map["csharp_projects"]["files"] == {"src/App/A.cs": "src/App"}
    assert project_map["csharp_projects"]["projects"]["src/App"]["name"] == "App"


def test_the_scan_results_of_a_project_without_csharp_files_carry_the_empty_model(tmp_path):
    _write(tmp_path, {"a.py": "x = 1\n"})
    project_map = build_project_map(ProjectScanner(tmp_path, "python", gitignore=None).scan_files(), "python", tmp_path)
    assert project_map["csharp_projects"] == empty_csharp_project_model() == {"projects": {}, "files": {}}


def test_build_project_model_without_a_root_puts_every_file_in_the_implicit_project():
    model = build_project_model(None, ["a/A.cs", "B.cs", "c.py"])
    assert model["files"] == {"a/A.cs": "", "B.cs": ""} and set(model["projects"]) == {""}
