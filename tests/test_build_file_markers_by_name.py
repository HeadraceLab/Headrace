"""A build file marks its language by the exact name of an entry in the project's listing (line R-C; the lead's ruling E
of 2026-12-18 on F5 of the third look). One rule for every name, in place of two that differed only by which predicate
asked: an entry of a name-only marker counts whatever it is (a regular file, a directory, a socket, a link that leads
nowhere), with the same weight and the same conditions as a regular file of that name, and what cannot be read of it
is said; a marker whose weight depends on its content (a solution file naming its projects, composer.json's autoload
table) counts by its content when that can be read, and its condition is not met, and said, when it cannot. The name
is the name as the directory lists it: a wrongly cased name marks nothing, on a file system that ignores case too."""
import os
import socket
import sys

import pytest

from headrace.detected_languages import detect_languages

pytestmark = pytest.mark.skipif(not hasattr(socket, "AF_UNIX") or sys.platform == "win32",
                                reason="UNIX sockets and symbolic links (POSIX)")

# name at the root -> (the source beside it, its text, the regular file's text)
CPP = ("src/a.cpp", "int main() { return 0; }\n")
CASES = {
    "App.csproj": ("src/A.cs", "namespace App { class A {} }\n", "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n"),
    "CMakeLists.txt": CPP + ("project(a)\n",), "meson.build": CPP + ("project('a', 'cpp')\n",),
    "vcpkg.json": CPP + ("{}\n",), "conanfile.txt": CPP + ("[requires]\n",), "conanfile.py": CPP + ("x = 1\n",),
    "compile_commands.json": CPP + ("[]\n",), "App.vcxproj": CPP + ("<Project></Project>\n",),
    "Makefile": CPP + ("all:\n",), "GNUmakefile": CPP + ("all:\n",), "BUILD": CPP + ("\n",),
    "BUILD.bazel": CPP + ("\n",), "WORKSPACE": CPP + ("\n",), "MODULE.bazel": CPP + ("\n",),
    "DESCRIPTION": ("R/a.R", "f <- function() 1\n", "Package: a\n"),
    "renv.lock": ("R/a.R", "f <- function() 1\n", "{}\n"),
    "_targets.R": ("R/a.R", "f <- function() 1\n", "list()\n"),
    "a.Rproj": ("R/a.R", "f <- function() 1\n", "Version: 1.0\n"),
    "Cargo.toml": ("src/lib.rs", "pub fn a() {}\n", "[package]\nname = \"a\"\nversion = \"0.1.0\"\n"),
    "go.mod": ("main.go", "package main\n", "module a\n"),
    "composer.json": ("src/A.php", "<?php\nclass A {}\n", "{}\n"),
    "package.json": ("index.js", "module.exports = 1;\n", "{}\n"),
    "Package.swift": ("Sources/A/a.swift", "func a() {}\n", "// swift-tools-version:5.5\n"),
    "pom.xml": ("src/main/java/A.java", "class A {}\n", "<project/>\n"),
    "build.gradle.kts": ("src/main/kotlin/A.kt", "class A\n", "plugins { }\n"),
    "pyproject.toml": ("a.py", "X = 1\n", "[project]\nname = \"a\"\n"),
}
SHAPES = ("file", "directory", "socket", "dangling link")


def _detect(tmp_path, monkeypatch, name, shape, entry_name=None):
    source, text, manifest = CASES[name]
    root = tmp_path / f"p-{shape.replace(' ', '-')}"
    (root / source).parent.mkdir(parents=True, exist_ok=True)
    (root / source).write_text(text, encoding="utf-8")
    entry = entry_name or name
    holder = None
    monkeypatch.chdir(root)  # a short relative name for the socket
    if shape == "file":
        (root / entry).write_text(manifest, encoding="utf-8")
    elif shape == "directory":
        (root / entry).mkdir()
    elif shape == "socket":
        holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        holder.bind(entry)
    elif shape == "dangling link":
        os.symlink("nowhere-at-all", entry)
    try:
        return detect_languages(root, gitignore=None).languages
    finally:
        if holder is not None:
            holder.close()


@pytest.mark.parametrize("name", list(CASES))
def test_an_entry_of_the_name_marks_as_a_regular_file_of_the_name_marks(tmp_path, monkeypatch, name):
    found = {shape: _detect(tmp_path, monkeypatch, name, shape) for shape in SHAPES}
    assert len(set(found.values())) == 1, found


@pytest.mark.parametrize("name, wrong", [("Cargo.toml", "cargo.toml"), ("go.mod", "GO.MOD"), ("BUILD", "build"),
                                         ("WORKSPACE", "workspace"), ("package.json", "Package.json"),
                                         ("Package.swift", "package.swift"), ("pom.xml", "POM.xml")])
@pytest.mark.parametrize("shape", ["file", "directory"])
def test_a_wrongly_cased_name_marks_nothing(tmp_path, monkeypatch, name, wrong, shape):
    """The name is the name the directory lists: a wrongly cased one marks as an absent one does, on every file system"""
    absent = _detect(tmp_path, monkeypatch, name, "absent")
    assert _detect(tmp_path, monkeypatch, name, shape, entry_name=wrong) == absent


@pytest.mark.parametrize("shape", ["directory", "socket"])
@pytest.mark.parametrize("name", ["App.sln", "App.slnx"])
def test_a_solution_file_that_cannot_be_read_marks_neither_csharp_nor_cpp_and_is_said(tmp_path, monkeypatch, shape,
                                                                                       name):
    """A solution marks C# by the .csproj it names and C++ by the .vcxproj it names: its condition is its content, and
    a condition on content that cannot be read is not met (the lead's reading (a)); the reader's note says so"""
    from headrace import Headrace
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "A.cs").write_text("namespace App { class A {} }\n", encoding="utf-8")
    (root / "src" / "a.cpp").write_text("int main() { return 0; }\n", encoding="utf-8")
    monkeypatch.chdir(root)
    holder = None
    if shape == "socket":
        holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        holder.bind(name)
    else:
        (root / name).mkdir()
    try:
        languages = detect_languages(root, gitignore=None).languages
        notes = Headrace(str(root)).not_read_notes
    finally:
        if holder is not None:
            holder.close()
    assert "csharp" not in languages and "cpp" not in languages, languages
    assert f"cannot read {name}: not a regular file; its projects are not used to tell the project's languages" in notes


# name one or two levels below the root -> (the source beside the project, its text, the regular file's text)
BELOW = {
    "App/App.csproj": ("App/A.cs", "namespace App { class A {} }\n", "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n"),
    "apps/ios/Package.swift": ("apps/ios/Sources/A/a.swift", "func a() {}\n", "// swift-tools-version:5.5\n"),
    "lib/CMakeLists.txt": ("lib/a.cpp", "int main() { return 0; }\n", "project(a)\n"),
}


@pytest.mark.parametrize("path", list(BELOW))
def test_below_the_root_an_entry_of_the_name_marks_as_a_regular_file_of_the_name_marks(tmp_path, monkeypatch, path):
    """The fallback one or two levels below the root asks the same one function (build_file_patterns.named_as_build_file): one rule at every
    level (the lead's word of 2026-12-18 on E1)"""
    source, text, manifest = BELOW[path]
    found = {}
    for shape in ("absent",) + SHAPES:
        root = tmp_path / shape.replace(" ", "-")
        (root / source).parent.mkdir(parents=True, exist_ok=True)
        (root / source).write_text(text, encoding="utf-8")
        entry = root / path
        entry.parent.mkdir(parents=True, exist_ok=True)
        monkeypatch.chdir(entry.parent)
        holder = None
        if shape == "file":
            entry.write_text(manifest, encoding="utf-8")
        elif shape == "directory":
            entry.mkdir()
        elif shape == "socket":
            holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            holder.bind(entry.name)
        elif shape == "dangling link":
            os.symlink("nowhere-at-all", entry.name)
        try:
            found[shape] = detect_languages(root, gitignore=None).languages
        finally:
            if holder is not None:
                holder.close()
    assert len({found[shape] for shape in SHAPES}) == 1, found
    assert found["file"] != found["absent"], found  # the case is one where the marker below the root decides


# Names detection marks by alone (it reads nothing of them); a model reads them in the scan
NAME_ONLY = ["App.csproj", "compile_commands.json", "DESCRIPTION", "renv.lock", "Cargo.toml", "go.mod", "go.work",
             "package.json", "Package.swift", "tsconfig.json", "build.gradle.kts"]


@pytest.mark.parametrize("name", NAME_ONLY)
def test_detection_keeps_no_note_for_a_name_it_does_not_read(tmp_path, name):
    """Detection names only what detection itself reads (the lead's ruling 1 of brief w73, which takes back E2): for a
    name it marks by alone, it keeps no note in another reader's words for the guard's life; the model that reads the
    file names it when it asks the one reader (tests/test_every_named_kind_named_on_the_check_road.py)"""
    from headrace.scanning import _detection
    (tmp_path / name).mkdir()
    assert _detection(tmp_path, None, False, None).notes == ()


def test_detection_names_the_composer_json_it_reads_in_its_own_words(tmp_path):
    """composer.json's autoload table is detection's own read (the strong PHP marker): refused, detection names it in
    its own words"""
    from headrace.repository_files import FILE_KINDS
    from headrace.scanning import _detection
    (tmp_path / "composer.json").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "A.php").write_text("<?php\nclass A {}\n", encoding="utf-8")
    notes = _detection(tmp_path, None, False, None).notes
    assert notes == (f"cannot read composer.json: not a regular file; {FILE_KINDS['detect_composer'].what}",), notes


@pytest.mark.parametrize("shape", ["file", "directory"])
@pytest.mark.parametrize("layout, read", [
    # C# by a regular App.csproj, C++ confirmed in the multi-language phase by CMakeLists.txt: no step reads Z.sln
    ({"App.csproj": "<Project />\n", "Program.cs": "class P {}\n", "CMakeLists.txt": "project(a)\n",
      "a.cpp": "int a;\n", "b.cpp": "int b;\n", "c.cpp": "int c;\n"}, False),
    # C# sources and Z.sln only: the C# step reads the solution for the .csproj it names
    ({"Program.cs": "class P {}\n"}, True),
], ids=["no-step-reads-it", "the-csharp-step-reads-it"])
def test_a_solution_is_named_exactly_when_detection_would_read_it(tmp_path, shape, layout, read):
    """Detection names what detection itself reads (the lead's ruling 1 of brief w73, which takes back E2 and the
    withdrawal of h-06): an odd Z.sln is named exactly where detection would have read a regular Z.sln, and a regular
    one where it is read is read (the reader is asked: the probe of the fourth look, probe_h06b)"""
    from headrace.repository_files import FILE_KINDS
    from headrace.result_notes import check_in_hand
    for path, text in layout.items():
        (tmp_path / path).write_text(text, encoding="utf-8")
    if shape == "file":
        (tmp_path / "Z.sln").write_text("Microsoft Visual Studio Solution File\n", encoding="utf-8")
    else:
        (tmp_path / "Z.sln").mkdir()
    reads = []
    from headrace import detection
    real = detection.load_repository_file  # the one load (line K4), which reads with the one reader

    def counted(root, rel, kind, model, **kwargs):
        if str(rel).endswith("Z.sln"):
            reads.append(kind)
        return real(root, rel, kind, model, **kwargs)
    import unittest.mock
    with unittest.mock.patch.object(detection, "load_repository_file", counted), check_in_hand() as collected:
        detect_languages(tmp_path, gitignore=None)
    note = f"cannot read Z.sln: not a regular file; {FILE_KINDS['solution'].what}"
    assert bool(reads) is read, reads
    assert (note in collected.notes()) is (read and shape == "directory"), collected.notes()


# The walk over levels 0-5 that finds the other languages of a project (detected_languages._Walk): a sub-project's
# build file marks its language there by its name too (brief w73, ruling 2: one function, everywhere)
WALKED = {
    "svc/Cargo.toml": ("svc/src/lib.rs", "pub fn a() {}\n"),
    "svc/go.mod": ("svc/main.go", "package main\n"),
    "svc/composer.json": ("svc/src/A.php", "<?php\nclass A {}\n"),
    "svc/App.csproj": ("svc/A.cs", "namespace App { class A {} }\n"),
}


@pytest.mark.parametrize("path", list(WALKED))
def test_in_the_walk_of_the_other_languages_an_entry_of_the_name_marks_as_a_regular_file_does(tmp_path, monkeypatch,
                                                                                            path):
    source, text = WALKED[path]
    found = {}
    for shape in SHAPES:
        root = tmp_path / shape.replace(" ", "-")
        root.mkdir()
        (root / "a.py").write_text("X = 1\n", encoding="utf-8")
        (root / "setup.py").write_text("\n", encoding="utf-8")
        (root / source).parent.mkdir(parents=True, exist_ok=True)
        (root / source).write_text(text, encoding="utf-8")
        entry = root / path
        entry.parent.mkdir(parents=True, exist_ok=True)
        monkeypatch.chdir(entry.parent)
        holder = None
        if shape == "file":
            entry.write_text("x\n", encoding="utf-8")
        elif shape == "directory":
            entry.mkdir()
        elif shape == "socket":
            holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            holder.bind(entry.name)
        else:
            os.symlink("nowhere-at-all", entry.name)
        try:
            found[shape] = detect_languages(root, gitignore=None).languages
        finally:
            if holder is not None:
                holder.close()
    assert len(set(found.values())) == 1 and len(found["file"]) > 1, found


@pytest.mark.parametrize("layout, odd, kind", [
    # a Python root with a Kotlin sub-project whose build script is odd (the fourth look's F4 case, as a socket: ledger N-35)
    ({"a.py": "X = 1\n", "svc/settings.gradle.kts": "include(\"app\")\n",
      "svc/app/src/main/kotlin/A.kt": "class A\n"}, "svc/app/build.gradle.kts", "gradle_head"),
    # a Python root with a C# sub-project whose solution detection reads (no .csproj there)
    ({"a.py": "X = 1\n", "svc/A.cs": "namespace App { class A {} }\n"}, "svc/App.sln", "solution"),
])
def test_a_note_of_detection_below_the_root_names_the_entry_by_its_path_in_the_project(tmp_path, monkeypatch, layout,
                                                                                         odd, kind):
    """When detection starts below the project's root, the one reader is given the project's root and the path from
    it, never the start directory as the root (brief w73, ruling 3; the fourth look's F4)"""
    from headrace.repository_files import FILE_KINDS
    from headrace.result_notes import check_in_hand
    for path, text in layout.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    (tmp_path / odd).parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir((tmp_path / odd).parent)
    holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    holder.bind((tmp_path / odd).name)
    try:
        with check_in_hand() as collected:
            detect_languages(tmp_path, gitignore=None)
    finally:
        holder.close()
    words = f"cannot read {odd}: not a regular file; {FILE_KINDS[kind].what}"
    assert words in collected.notes(), collected.notes()
    name = odd.rsplit("/", 1)[-1]
    assert all(f"cannot read {odd}:" in note for note in collected.notes() if name in note), collected.notes()


@pytest.mark.parametrize("decider, name", [("cpp_projects._strong_build_file", "CMakeLists.txt"),
                                           ("r_manifests._holds_workdir_marker", "a.Rproj"),
                                           ("r_manifests._holds_workdir_marker", "_targets.R")])
def test_the_cpp_and_r_models_markers_ask_the_one_function(tmp_path, monkeypatch, decider, name):
    """The C++ model's sub-project roots and the R model's working-directory roots mark by the name the listing gives,
    whatever the entry is, as detection does (the lead's ruling on the search of brief w73, ruling 2)"""
    import importlib
    module, function = decider.split(".")
    decide = getattr(importlib.import_module(f"headrace.{module}"), function)
    found = {}
    for shape in SHAPES:
        root = tmp_path / shape.replace(" ", "-")
        (root / "sub").mkdir(parents=True)
        monkeypatch.chdir(root / "sub")
        holder = None
        if shape == "file":
            (root / "sub" / name).write_text("x\n", encoding="utf-8")
        elif shape == "directory":
            (root / "sub" / name).mkdir()
        elif shape == "socket":
            holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            holder.bind(name)
        else:
            os.symlink("nowhere-at-all", name)
        try:
            found[shape] = bool(decide(root, "sub"))
        finally:
            if holder is not None:
                holder.close()
    assert found == {shape: True for shape in SHAPES}, found


@pytest.mark.parametrize("parts, kotlin", [(("src", "main", "kotlin"), True), (("src", "Main", "Kotlin"), False),
                                           (("SRC", "main", "kotlin"), False)])
def test_the_kotlin_source_directory_is_asked_of_the_listing_with_exact_names(tmp_path, parts, kotlin):
    """src/main/kotlin marks Kotlin when each part of the path is in its directory's listing by that exact name, so a
    wrongly cased path marks nothing on a file system that ignores case too (brief w73, ruling 6; ledger N-31)"""
    (tmp_path.joinpath(*parts)).mkdir(parents=True)
    (tmp_path.joinpath(*parts) / "A.kt").write_text("class A\n", encoding="utf-8")
    from headrace.detection import _kotlin_markers
    assert _kotlin_markers(tmp_path, gitignore=None) is kotlin


@pytest.mark.parametrize("path", list(BELOW))
def test_the_primary_language_fallback_below_the_root_marks_by_the_name_too(tmp_path, monkeypatch, path):
    """detect_language's own fallback one or two levels below the root (detection._build_file_dir_below, asked by the
    root steps, root_language, outside the walk of the other languages) asks the one function: an odd entry decides as
    a regular one does"""
    from headrace.detection import root_language
    source, text, manifest = BELOW[path]
    found = {}
    for shape in ("file", "directory", "dangling link"):
        root = tmp_path / shape.replace(" ", "-")
        (root / source).parent.mkdir(parents=True, exist_ok=True)
        (root / source).write_text(text, encoding="utf-8")
        entry = root / path
        entry.parent.mkdir(parents=True, exist_ok=True)
        monkeypatch.chdir(entry.parent)
        if shape == "file":
            entry.write_text(manifest, encoding="utf-8")
        elif shape == "directory":
            entry.mkdir()
        else:
            os.symlink("nowhere-at-all", entry.name)
        found[shape] = root_language(root, gitignore=None)
    assert len(set(found.values())) == 1 and found["file"] != (None, None), found
