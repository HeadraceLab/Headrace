"""K2 line 3 (rows 15-9 and C13-6 of the ledger; design K2 section 2.2 and line 3): a path written in a file of the
project (a manifest's path, an alias, an include, a #[path], a value of the rules) is judged by one function,
project_paths.join_written: it stays in the project, or it is absolute in any spelling or climbs above the root and
is None. What a format says first stands (the lead's ruling of 2026-12-23): a backslash is read at each site as it was
read before, a leading / is stripped first where a document or a comment of the format gives the reason (Composer's
exclude-from-classmap; Xcode's membership exceptions), and everywhere else an absolute text is read as absent.

The table of the design (/etc, //etc, C:/x, \\\\srv\\x, a/../../b, a\\b, with a leading \\ and the root /) goes through
join_written itself here. Every reader is asked for these forms and more in tests/test_written_paths_one_rule.py; this
file holds the judge's contract and what a project meets through the models."""
from pathlib import Path

import pytest

from headrace import cpp_index, csharp_projects, project_paths, rust_lints
from headrace.r_packages import RPackageIndex
from headrace.swift_packages import swift_package_model

# The texts of the design's red table (design K2, line 3), with a leading backslash and the root itself
TEXTS = ("/etc", "//etc", "C:/x", "\\\\srv\\x", "a/../../b", "a\\b", "\\etc", "/")


def test_join_written_judges_a_written_path_by_its_text_alone():
    """The contract (the lead's ruling of 2026-12-23, item 7): None for an absolute text in any spelling (a leading /,
    a leading \\, a drive, UNC) or one that climbs above the root; else the project-relative POSIX name, "" for the
    root itself, an empty text being the directory itself; / is the only separator it reads. Red on the base: the one
    judge does not exist there (AttributeError), which is what the line is for"""
    join = project_paths.join_written
    for text in TEXTS:
        if text != "a\\b":
            assert join("", text) is None, text
    assert join("", "a\\b") == "a\\b"   # the separator is the format's question, read before the call
    assert join("", "c:x") is None and join("pkg", "D:\\x") is None
    assert join("pkg", "../../x") is None and join("pkg", "..") == "" and join("pkg", "../x") == "x"
    assert join("pkg", "") == "pkg" and join("", "") == "" and join("", ".") == "" and join("pkg", "./a/./b/") == "pkg/a/b"
    assert join("", "a//b") == "a/b" and join("a/b", "../c") == "a/c"


def test_join_written_gives_the_same_string_back_for_one_name_in_the_root():
    """The common case of a membership exception (swift_xcode._member: one name, no copy). Red on the base: absent"""
    name = "".join(["Legacy", ".swift"])
    assert project_paths.join_written("", name) is name


# --- 15-9, through the model a user's project reaches ----------------------------------------------------------------

def _write(root: Path, files: dict) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _nested(tmp_path, written):
    files = {"Package.swift": 'let package = Package(name: "root", targets: [.target(name: "Main", path: "Main")])',
             "Main/m.swift": "", "etc/spy.swift": "",
             "Inner/Package.swift": f'let package = Package(name: "inner", targets: [.target(name: "Core", '
                                    f'path: "{written}")])',
             "Inner/Sources/Core/a.swift": "", "Inner/Code/c.swift": ""}
    _write(tmp_path, files)
    return swift_package_model(tmp_path, [rel for rel in files if rel.endswith(".swift")])


def test_15_9_an_absolute_target_path_of_a_nested_package_is_read_as_absent(tmp_path):
    """README: "A `path` that leads outside the project root is read as absent, so the target takes its default
    directory." Red on the base: the target's path is the project's own etc, and its default directory's file falls
    to the package's implicit module"""
    model = _nested(tmp_path, "/etc")
    assert model["packages"]["Inner"]["targets"]["Core"]["path"] == "Inner/Sources/Core"
    assert model["files"]["Inner/Sources/Core/a.swift"] == "Inner/Core"
    assert model["files"]["etc/spy.swift"] == "./"


def test_15_9_twin_a_target_path_inside_the_package_is_kept(tmp_path):
    """PIN (green on the base by intent): the twin of the test above, a path: inside the package names its directory"""
    model = _nested(tmp_path, "Code")
    assert model["packages"]["Inner"]["targets"]["Core"]["path"] == "Inner/Code"
    assert model["files"]["Inner/Code/c.swift"] == "Inner/Core"


# --- Rust: a target path of a nested Cargo.toml (the same class as 15-9) ---------------------------------------------

def _crate(tmp_path, written):
    _write(tmp_path, {"crates/a/Cargo.toml": f'[package]\nname = "a"\n\n[lib]\npath = "{written}"\n',
                      "crates/a/elsewhere/lib.rs": "#![allow(dead_code)]\nmod inner;\n",
                      "crates/a/src/inner.rs": "fn f() {}\n"})
    return rust_lints._candidate_roots(str(tmp_path), "crates/a/", "src/inner.rs")


def test_an_absolute_lib_path_of_a_nested_cargo_toml_names_no_file_of_the_package(tmp_path):
    """Red on the base: "/elsewhere/lib.rs" joined to the package's directory as text named crates/a/elsewhere/lib.rs"""
    assert "crates/a/elsewhere/lib.rs" not in _crate(tmp_path, "/elsewhere/lib.rs")


def test_twin_a_relative_lib_path_of_a_nested_cargo_toml_names_its_file(tmp_path):
    """PIN (green on the base by intent): the twin of the test above"""
    assert "crates/a/elsewhere/lib.rs" in _crate(tmp_path, "elsewhere/lib.rs")


# --- the judge is asked with the text as written: a site tidies after it has answered (the lead's ruling 1) -----------

@pytest.mark.parametrize("written", ["//", "///", "/a/", "\\\\"])
def test_an_r_source_of_slashes_alone_or_absolute_reaches_nothing(written):
    """k2l3-1: source("//") had its / cut before the judge was asked, so it became the importer's own directory and
    every script below it was read as sourced. Green on main by intent (main refused a leading /); red on the line's
    head 58511976c"""
    index = RPackageIndex(None, ["a/x.R", "main.R", "b.R"])
    assert index.source_targets(written, "main.R") == []


def test_twin_an_r_source_of_a_directory_reaches_its_scripts():
    """PIN: the twin above, a directory written relative to the importer"""
    index = RPackageIndex(None, ["a/x.R", "main.R"])
    assert index.source_targets("a/", "main.R") == ["a/x.R"]


@pytest.mark.parametrize("attributes, sdk", [({"Remove": "/**"}, True), ({"Remove": "/"}, True),
                                             ({"Include": "/*.cs"}, False), ({"Include": "/**"}, False)])
def test_a_csharp_compile_item_written_from_the_root_of_the_disk_names_nothing(attributes, sdk):
    """k2l3-4: <Compile Remove="/**"> removed every file of the project, <Compile Include="/*.cs"> took the project's
    directory: the / was cut before the judge was asked. Red on main and on 58511976c"""
    compile_ = csharp_projects._Compile("P", sdk, [("Compile", attributes, None)])
    assert compile_.removed == [] and compile_.included in (None, [])


def test_twin_a_csharp_compile_item_inside_the_project_is_kept():
    """PIN: the twin above"""
    assert csharp_projects._Compile("P", True, [("Compile", {"Remove": "gen/**"}, None)]).removed == ["P/gen"]
    assert csharp_projects._Compile("P", False, [("Compile", {"Include": "src/*.cs"}, None)]).included == \
        [("level", "P/src")]


def _lints(tmp_path, written):
    _write(tmp_path, {"src/lib.rs": f'#![allow(dead_code)]\n#[path = "{written}"]\nmod m;\n',
                      "src/m.rs": "fn f() {}\n"})
    return rust_lints._chain_lints(str(tmp_path), "src/lib.rs", "src/m.rs")


def test_a_rust_path_attribute_from_the_root_of_the_disk_is_not_read_as_the_crate_s_file(tmp_path):
    """k2l3-5: a #[path] value is sent to the one judge as written; PIN (main refused it too); a mutant that cuts the
    leading / before the call reads src/m.rs"""
    assert _lints(tmp_path, "/m.rs") is None


def test_twin_a_rust_path_attribute_inside_the_crate_is_followed(tmp_path):
    """PIN: the twin above"""
    assert _lints(tmp_path, "m.rs") is not None


@pytest.mark.parametrize("directory, text, place", [("", "./C:/x", "C:/x"), ("", "a/../C:/x", "C:/x"),
                                                    ("src", "./C:/x", "src/C:/x"), ("src", "../C:/x", "C:/x")])
def test_a_text_is_absolute_as_written_and_not_by_the_place_it_comes_to(directory, text, place):
    """The ruling of 2026-12-24 (R4): ./C:/x is no absolute text, at the root as below it, so it names the project's
    C:/x, as on main. It takes the place of the rule that refused it at the root alone (k2l3-7)"""
    assert project_paths.join_written(directory, text) == place


def _include(roots, text):
    index = cpp_index.CppProjectIndex({"include_roots": roots}, [{"path": "etc.h"}, {"path": "main.cpp"}])
    return index._resolve(text, "main.cpp")


def test_an_absolute_include_through_the_include_roots_keeps_its_reading():
    """PIN (class 2 of the line's table, cpp_index._through_roots, listed for the lead): "an absolute one names the
    same file under every root"; green on main by intent"""
    assert _include(["inc"], "/etc.h") == "etc.h"


def test_an_absolute_include_with_no_include_roots_names_no_file_beside_the_includer():
    """cpp_index._join, class 3: announced in the CHANGELOG. Red on main, where the step beside the includer read it as
    the file of that path below the project root"""
    assert _include([], "/etc.h") is None
