"""C# project detection, the C# extension and the scan scope.

A *.csproj at the project root, or a *.sln or *.slnx there that names at least one .csproj (read with a size cap,
decoded as utf-8-sig, CRLF or LF), marks a C# project directly after the Python markers and ahead of the Composer
autoload rule, package.json, go.mod, the Gradle and Maven files and Cargo.toml (ASP.NET applications ship a
package.json for their assets). A solution that names only other project kinds (.vcxproj, .fsproj, .vbproj) is no
marker; global.json and Directory.Build.props are none either. A .csproj found only one or two directory levels
below the root (src/App/App.csproj) is the last fallback, before the Python default. The detection table holds one
predicate per entry. .cs is the only C# extension, and C# is a family of its own. bin/ and obj/ next to a .csproj,
TestResults/ next to a .sln, .slnx or .csproj, and artifacts/bin and artifacts/obj next to a Directory.Build.props,
.sln or .slnx are skipped at any depth; the output tables match a build file by name or, for a *.suffix entry, by
suffix.
"""
import os
from pathlib import Path

import pytest

from headrace.languages import CSHARP_SUFFIXES, CSPROJ_SUFFIX, EXTENSION_MAP, family_suffixes, language_family
from headrace.build_file_patterns import holds_build_file
from headrace.source_walk import should_skip_dir, walk_source_files
from headrace import detection
from headrace.utils import detect_language
from _timing import fastest as _fastest

CSPROJ = ('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework></PropertyGroup>'
          '</Project>\n')
SLN = ('﻿\r\nMicrosoft Visual Studio Solution File, Format Version 12.00\r\n'
       'Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "App", "src\\App\\App.csproj", '
       '"{11111111-1111-1111-1111-111111111111}"\r\nEndProject\r\nGlobal\r\nEndGlobal\r\n')
SLNX = '<Solution>\n  <Folder Name="/src/">\n    <Project Path="src/App/App.csproj" />\n  </Folder>\n</Solution>\n'


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            path.write_bytes(text)
        else:
            path.write_text(text, encoding="utf-8", newline="")
    return root


# ---------- markers ----------

@pytest.mark.parametrize("files", [
    {"App.csproj": CSPROJ},
    {"App.sln": SLN, "src/App/App.csproj": CSPROJ},
    {"App.slnx": SLNX, "src/App/App.csproj": CSPROJ},
    # The solution is read for a .csproj entry only: the project file need not exist for detection
    {"App.sln": SLN},
    {"App.sln": SLN.replace("\r\n", "\n")},
    {"App.SLN": SLN},
    {"App.slnx": SLNX.replace("App.csproj", "App.CSPROJ")},
    # A-5: XML allows single quotes; an element written over several lines stays an entry
    {"App.slnx": "<Solution>\n  <Project Path='src/App/App.csproj' />\n</Solution>\n"},
    {"App.slnx": '<Solution>\n  <Project\n    Type="Classic C#"\n    Path="src/App/App.csproj" />\n</Solution>\n'},
])
def test_a_root_project_file_or_a_solution_naming_one_marks_csharp(tmp_path, files):
    assert detect_language(_write(tmp_path, files), gitignore=None) == "csharp"


@pytest.mark.parametrize("files", [
    {"App.sln": SLN.replace("App.csproj", "App.vcxproj")},
    {"App.sln": SLN.replace("App.csproj", "App.fsproj")},
    {"App.slnx": SLNX.replace("App.csproj", "App.vbproj")},
    {"App.sln": ""},
    {"global.json": '{"sdk": {"version": "8.0.100"}}'},
    {"Directory.Build.props": "<Project />\n"},
    {"src/App/App.cs": "class A {}\n"},
    {"a/b/c/App.csproj": CSPROJ},
    {"node_modules/pkg/App.csproj": CSPROJ},
    {".git/x/App.csproj": CSPROJ},
    {"App.csx": "", "App.cshtml": "", "App.razor": ""},
])
def test_other_files_mark_no_csharp_project(tmp_path, files):
    assert detect_language(_write(tmp_path, files), gitignore=None) == "python"


@pytest.mark.parametrize("name, unit, small", [
    ("App.slnx", "<Project \n", 1 << 14),
    ("App.slnx", '<Project Path="\n', 1 << 14),
    ("App.sln", "Project(\n", 1 << 16),
])
def test_reading_a_corrupted_solution_is_linear(tmp_path, name, unit, small):
    """RB-3: an entry that is never closed is read up to the end of its line (.sln) or of its tag (.slnx), not to the
    end of the file; four times the input takes at most eight times as long, the fastest of five runs, the baseline
    counted as at least 100 milliseconds. Mutant: [^>]* and [^)]* across line breaks (k squared)"""
    from headrace.utils import _names_csproj
    short = _write(tmp_path / "short", {name: unit * (small // len(unit))}) / name
    long = _write(tmp_path / "long", {name: unit * (4 * small // len(unit))}) / name
    assert not _names_csproj(short.parent, str(short)) and not _names_csproj(long.parent, str(long))
    small_time = _fastest(lambda path: _names_csproj(short.parent, path), str(short))
    large_time = _fastest(lambda path: _names_csproj(long.parent, path), str(long))
    assert large_time < 8 * max(small_time, 0.1), f"{small_time:.4f}s, then {large_time:.4f}s"


def test_a_solution_over_the_size_cap_is_not_read(tmp_path, monkeypatch):
    from headrace import detection
    monkeypatch.setattr(detection, "_SOLUTION_READ_LIMIT", 64)
    assert detect_language(_write(tmp_path / "large", {"App.sln": SLN}), gitignore=None) == "python"
    assert detect_language(_write(tmp_path / "small", {"App.slnx": SLNX[:60]}), gitignore=None) == "python"


@pytest.mark.parametrize("other", ["package.json", "go.mod", "build.gradle", "build.gradle.kts", "settings.gradle",
                                   "settings.gradle.kts", "pom.xml", "Cargo.toml", "Package.swift", "tsconfig.json",
                                   "composer.json", "main.cpp"])
@pytest.mark.parametrize("marker", [{"App.csproj": CSPROJ}, {"App.sln": SLN}, {"App.slnx": SLNX}])
def test_a_csharp_marker_wins_over_the_other_build_files(tmp_path, marker, other):
    assert detect_language(_write(tmp_path, {**marker, other: ""}), gitignore=None) == "csharp"


def test_a_csharp_marker_wins_over_a_composer_json_with_autoloading(tmp_path):
    root = _write(tmp_path, {"App.csproj": CSPROJ, "composer.json": '{"autoload": {"psr-4": {"A\\\\": "src/"}}}'})
    assert detect_language(root, gitignore=None) == "csharp"


def test_an_aspnet_application_with_a_package_json_is_csharp(tmp_path):
    root = _write(tmp_path, {"eShop.sln": SLN, "package.json": '{"scripts": {"build": "webpack"}}',
                             "src/App/App.csproj": CSPROJ, "src/App/wwwroot/site.js": "x();\n"})
    assert detect_language(root, gitignore=None) == "csharp"


@pytest.mark.parametrize("marker", ["setup.py", "pyproject.toml", "requirements.txt"])
def test_the_python_markers_stay_first(tmp_path, marker):
    assert detect_language(_write(tmp_path, {"App.csproj": CSPROJ, marker: ""}), gitignore=None) == "python"


@pytest.mark.parametrize("rel", ["App/App.csproj", "src/App/App.csproj", "Src/Newtonsoft.Json/Newtonsoft.Json.csproj"])
def test_a_project_file_one_or_two_levels_below_the_root_is_the_last_fallback(tmp_path, rel):
    assert detect_language(_write(tmp_path / "alone", {rel: CSPROJ}), gitignore=None) == "csharp"
    # Every other marker and fallback comes first
    assert detect_language(_write(tmp_path / "js", {rel: CSPROJ, "package.json": ""}), gitignore=None) == "javascript"
    assert detect_language(_write(tmp_path / "ts", {rel: CSPROJ, "tsconfig.json": ""}), gitignore=None) == "typescript"
    assert detect_language(_write(tmp_path / "cpp", {rel: CSPROJ, "main.cpp": ""}), gitignore=None) == "cpp"
    assert detect_language(_write(tmp_path / "py", {rel: CSPROJ, "setup.py": ""}), gitignore=None) == "python"


def test_a_newtonsoft_layout_with_its_solution_under_src_is_csharp(tmp_path):
    root = _write(tmp_path, {"Src/Newtonsoft.Json.slnx": SLNX, "Src/Directory.Build.props": "<Project />\n",
                             "Src/global.json": "{}", "Src/Newtonsoft.Json/Newtonsoft.Json.csproj": CSPROJ,
                             "README.md": ""})
    assert detect_language(root, gitignore=None) == "csharp"


def test_the_detection_table_holds_a_predicate_per_entry():
    from headrace import utils
    assert all(callable(predicate) for _, predicate in utils.DETECTION_ORDER)
    assert [language for language, _ in utils.DETECTION_ORDER] == [
        "python", "csharp", "swift", "cpp", "php", "r", "javascript", "go", "kotlin", "java", "rust", "php", "r",
        "cpp"]


def test_the_docstring_names_the_order():
    doc = " ".join(detection.__doc__.split())
    assert ("Look for the markers of Python, C# (a *.csproj, or a *.sln or *.slnx that names a .csproj), Swift (a "
            "Package.swift, or an *.xcodeproj or *.xcworkspace directory with a .swift file within three directory "
            "levels), C++ (CMakeLists.txt, meson.build, vcpkg.json, conanfile.txt, conanfile.py, compile_commands.json, "
            "a *.vcxproj, or a *.sln or *.slnx that names a .vcxproj, with a C++ source within three directory "
            "levels), PHP (a composer.json with an autoload or autoload-dev table), R (a DESCRIPTION or _targets.R "
            "file in the root with an .R or .r file within three directory levels), JavaScript (TypeScript when "
            "tsconfig.json is also present), Go (go.mod, or go.work for a workspace whose modules lie below the "
            "root), Kotlin, Java, Rust, PHP (any other composer.json), R again (a renv.lock or *.Rproj file) and C++ "
            "again (a Makefile, GNUmakefile, BUILD, "
            "BUILD.bazel, WORKSPACE or MODULE.bazel with a C++ source within three directory levels) in that "
            "order") in doc
    assert "a .csproj one or two directory levels below the root means C#" in doc


# ---------- extension and family ----------

def test_the_csharp_extension_and_family():
    assert CSHARP_SUFFIXES == (".cs",) and CSPROJ_SUFFIX == ".csproj"
    assert EXTENSION_MAP["csharp"] == {".cs"}
    assert language_family("csharp") == "csharp" and family_suffixes("csharp") == {".cs"}


# ---------- scan scope ----------

@pytest.mark.parametrize("output", ["bin", "obj"])
def test_bin_and_obj_next_to_a_project_file_are_skipped_at_any_depth(tmp_path, output):
    root = _write(tmp_path, {"App.sln": SLN, "src/App/App.csproj": CSPROJ, "src/App/A.cs": "",
                             f"src/App/{output}/Debug/net8.0/App.AssemblyInfo.cs": "",
                             f"lib/{output}/Kept.cs": "", "src/Other/Other.csproj": CSPROJ,
                             # A directory named bin or obj that holds a project file of its own is a project
                             f"src/Other/{output}/Inner.csproj": CSPROJ, f"src/Other/{output}/Kept.cs": ""})
    files = walk_source_files(root, {".cs"}, gitignore=None)
    assert files == sorted(["src/App/A.cs", f"lib/{output}/Kept.cs", f"src/Other/{output}/Kept.cs"])
    assert should_skip_dir(str(root / "src/App"), output, root, gitignore=None)
    assert not should_skip_dir(str(root / "lib"), output, root, gitignore=None)


@pytest.mark.parametrize("marker", ["App.sln", "App.slnx", "App.csproj"])
def test_test_results_next_to_a_solution_or_project_file_are_skipped(tmp_path, marker):
    root = _write(tmp_path, {"sub/" + marker: "", "sub/TestResults/Run/Gen.cs": "", "lib/TestResults/Kept.cs": ""})
    assert walk_source_files(root, {".cs"}, gitignore=None) == ["lib/TestResults/Kept.cs"]


@pytest.mark.parametrize("marker", ["Directory.Build.props", "App.sln", "App.slnx"])
@pytest.mark.parametrize("output", ["bin", "obj"])
def test_the_artifacts_output_layout_is_skipped(tmp_path, marker, output):
    root = _write(tmp_path, {"repo/" + marker: "", f"repo/artifacts/{output}/App/debug/App.AssemblyInfo.cs": "",
                             "repo/artifacts/Kept.cs": "", f"lib/artifacts/{output}/Kept.cs": ""})
    assert walk_source_files(root, {".cs"}, gitignore=None) == sorted(["repo/artifacts/Kept.cs", f"lib/artifacts/{output}/Kept.cs"])
    assert should_skip_dir(str(root / "repo/artifacts"), output, root, gitignore=None)


@pytest.mark.parametrize("marker", ["Directory.Build.props", "App.sln", "App.slnx"])
def test_the_artifacts_output_layout_is_skipped_from_a_relative_root(tmp_path, monkeypatch, marker):
    """R-1: the project root given as . (Headrace(".")): the directory above artifacts is the root itself, and a root
    *.sln or *.slnx is found there too; mutant: the empty dirname of ./artifacts listed as no directory"""
    _write(tmp_path, {marker: "", "artifacts/bin/App/debug/Gen.cs": "", "artifacts/obj/App/Gen.cs": "",
                      "artifacts/Kept.cs": "", "src/A.cs": ""})
    monkeypatch.chdir(tmp_path)
    assert walk_source_files(".", {".cs"}, gitignore=None) == ["artifacts/Kept.cs", "src/A.cs"]
    assert should_skip_dir(os.path.join(".", "artifacts"), "bin", ".", gitignore=None)


@pytest.mark.parametrize("inner", ["Inner.csproj", "Inner.sln", "Inner.slnx", "Directory.Build.props"])
@pytest.mark.parametrize("output", ["bin", "obj"])
def test_an_artifacts_output_directory_that_holds_a_project_or_build_file_is_scanned(tmp_path, inner, output):
    """R-2: as the documents say, a *.csproj of its own keeps artifacts/bin and artifacts/obj scanned, as a
    Directory.Build.props, *.sln or *.slnx does; mutant: the exception names the three triggers only"""
    root = _write(tmp_path, {"App.sln": SLN, f"artifacts/{output}/{inner}": "", f"artifacts/{output}/Kept.cs": ""})
    assert walk_source_files(root, {".cs"}, gitignore=None) == [f"artifacts/{output}/Kept.cs"]


def test_packages_next_to_a_solution_is_scanned(tmp_path):
    root = _write(tmp_path, {"App.sln": SLN, "packages/Lib.1.0/content/Helper.cs": ""})
    assert walk_source_files(root, {".cs"}, gitignore=None) == ["packages/Lib.1.0/content/Helper.cs"]


def test_the_output_of_a_csharp_project_is_skipped_in_a_project_of_any_language(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", "tools/gen/Gen.csproj": CSPROJ, "tools/gen/obj/x.py": "",
                             "tools/gen/run.py": ""})
    assert detect_language(root, gitignore=None) == "python"
    assert walk_source_files(root, {".py"}, gitignore=None) == ["tools/gen/run.py"]


def test_holds_build_file_matches_a_name_or_a_suffix(tmp_path):
    _write(tmp_path, {"App.csproj": "", "pom.xml": ""})
    assert holds_build_file(str(tmp_path), ("*.csproj",))
    assert holds_build_file(str(tmp_path), ("pom.xml",))
    assert not holds_build_file(str(tmp_path), ("*.sln", "Cargo.toml"))
    _write(tmp_path / "dir", {"Fake.csproj/x": ""})
    assert not holds_build_file(str(tmp_path / "dir"), ("*.csproj",))
    assert not holds_build_file(str(tmp_path / "missing"), ("*.csproj",))


def test_the_csharp_output_table():
    from headrace.source_walk import CSHARP_OUTPUT_DIRS, OUTPUT_DIRS
    assert CSHARP_OUTPUT_DIRS == {
        "bin": ("*.csproj",), "obj": ("*.csproj",), "TestResults": ("*.sln", "*.slnx", "*.csproj"),
        "artifacts/bin": ("Directory.Build.props", "*.sln", "*.slnx"),
        "artifacts/obj": ("Directory.Build.props", "*.sln", "*.slnx")}
    assert all(CSHARP_OUTPUT_DIRS[path] in OUTPUT_DIRS[path] for path in CSHARP_OUTPUT_DIRS)


def test_an_entry_named_like_a_project_file_marks_csharp_whatever_it_is(tmp_path):
    """A build file marks its language by its name (the lead's ruling E1 of 2026-12-18, line R-C): a directory named
    App.csproj marks C# as a regular App.csproj does; what cannot be read of it is said by its reader"""
    assert detect_language(_write(tmp_path, {"App.csproj/readme.txt": ""}), gitignore=None) == "csharp"
