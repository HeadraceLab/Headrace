"""Every kind named in the result is named on the check road when its file is odd (line R-C; the lead's ruling 1 of
brief w73, 2026-12-18, which takes back E2): the guard is DERIVED from the kinds. For every kind of
repository_files.FILE_KINDS marked `named`, an entry of its file's name that is a directory, in a project of its
language, is named in the result of `check .` in that kind's own words ("cannot read <path>: not a regular file;
<the row's words>"), by whoever owns the read: detection for what detection reads, the scan's map or a model for
what they read. A reader that passes an odd entry over before it asks the one reader (a pre-filter by is_file) is the
fault this test finds. A kind with no project below fails the test: the table follows the kinds, not the reverse. And EVERY name of a
kind's row is tried, not one name a kind (the lead's ruling 3 of brief w75, F4 of the fifth look): a name added to a
row is judged here without anyone adding it to a list; a *-name is tried as a concrete entry of it."""
import json
import sys

import pytest

from headrace import cli
from headrace.build_file_patterns import matches_build_file
from headrace.repository_files import FILE_KINDS, WARNING

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX names")

# kind -> (the odd entry, made a directory; the other files of a project of its language: path -> text)
PROJECTS = {
    "cargo_manifest": ("Cargo.toml", {"src/lib.rs": "pub fn a() -> i32 { 1 }\n"}),
    "go_mod": ("go.mod", {"main.go": "package main\n\nfunc main() {}\n"}),
    "go_work": ("go.work", {"go.mod": "module example.com/a\n", "main.go": "package main\n\nfunc main() {}\n"}),
    "composer": ("composer.json", {"src/A.php": "<?php\nnamespace App;\nclass A {}\n"}),
    "detect_composer": ("composer.json", {"src/A.php": "<?php\nnamespace App;\nclass A {}\n"}),
    "msbuild": ("App.csproj", {"A.cs": "namespace App { class A {} }\n"}),
    "solution": ("App.sln", {"A.cs": "namespace App { class A {} }\n"}),
    "r_description": ("DESCRIPTION", {"R/a.R": "f <- function() 1\n"}),
    "r_namespace": ("NAMESPACE", {"DESCRIPTION": "Package: a\nVersion: 0.1\n", "R/a.R": "f <- function() 1\n"}),
    "renv_lock": ("renv.lock", {"R/a.R": "f <- function() 1\n"}),
    "rbuildignore": (".Rbuildignore", {"DESCRIPTION": "Package: a\nVersion: 0.1\n", "R/a.R": "f <- function() 1\n"}),
    "swift_manifest": ("Package.swift", {"Sources/A/a.swift": "func a() {}\n"}),
    "pbxproj": ("App.xcodeproj/project.pbxproj", {"App/a.swift": "func a() {}\n"}),
    "compile_db": ("compile_commands.json", {"CMakeLists.txt": "project(a)\n", "src/a.cpp": "int main() { return 0; }\n"}),
    # detection reads a Gradle project's build script below the root (the root's own is not read for plugins); a
    # socket, since the walk that finds build scripts enters a directory of that name as a directory (the lead asked)
    "gradle_head": ("app/build.gradle.kts", {"settings.gradle.kts": "include(\"app\")\n",
                                             "app/src/main/kotlin/A.kt": "class A\n"}),
    "js_manifest": ("package.json", {"index.js": "module.exports = 1;\n"}),
    "js_config": ("tsconfig.json", {"package.json": "{}\n", "src/a.ts": "export const a = 1;\n"}),
}
# (kind, a name of its row other than the one of PROJECTS) -> (the odd entry; the other files of a project of its
# language), so that every name of every named kind's row is tried. (gradle_head's row names no settings file: settings.gradle and
# settings.gradle.kts are walked for the layout of a Gradle build and never read through the kind, so a row naming
# them was judged false here the first time every name was tried; brief w75, the lead's word on ruling 3)
OTHER_NAMES = {
    ("msbuild", "Directory.Build.props"): ("Directory.Build.props", {"App.csproj": "<Project />\n",
                                                                     "A.cs": "namespace App { class A {} }\n"}),
    ("solution", "*.slnx"): ("App.slnx", {"A.cs": "namespace App { class A {} }\n"}),
    ("swift_manifest", "Package@swift-*.swift"): (
        "Package@swift-5.9.swift",
        {"Package.swift": "// swift-tools-version:5.9\nimport PackageDescription\n"
                          "let package = Package(name: \"A\", targets: [.target(name: \"A\")])\n",
         "Sources/A/a.swift": "func a() {}\n"}),
    ("gradle_head", "build.gradle"): ("app/build.gradle", {"settings.gradle.kts": "include(\"app\")\n",
                                                           "app/src/main/kotlin/A.kt": "class A\n"}),
    ("js_config", "jsconfig.json"): ("jsconfig.json", {"package.json": "{}\n", "src/a.js": "export const a = 1;\n"}),
}
NAMED = sorted(name for name, kind in FILE_KINDS.items() if kind.named)
# Every name of every named kind's row, with its kind: derived from the rows
EVERY_NAME = [(kind, name) for kind in NAMED for name in FILE_KINDS[kind].names]


def _project(kind: str, name: str):
    """The odd entry and the project in which the name of the kind's row is tried"""
    return OTHER_NAMES.get((kind, name), PROJECTS[kind])
# The kinds whose odd entry is a socket here, each with its reason (every other kind: a directory)
SOCKET = {"gradle_head": "the walk that finds build scripts enters a directory of that name as a directory"}


def test_every_named_kind_has_a_project_here_and_names_its_file_in_its_row():
    assert sorted(PROJECTS) == NAMED
    for name in NAMED:
        entry = PROJECTS[name][0].rsplit("/", 1)[-1]
        assert matches_build_file(entry, FILE_KINDS[name].names), (name, entry, FILE_KINDS[name].names)


def test_every_name_of_every_named_kinds_row_has_a_project_here_whose_entry_is_of_that_name():
    """A name added to a row fails here until it has its project, and is then tried on the check road"""
    assert set(OTHER_NAMES) <= set(EVERY_NAME), set(OTHER_NAMES) - set(EVERY_NAME)
    for kind, name in EVERY_NAME:
        entry = _project(kind, name)[0].rsplit("/", 1)[-1]
        assert matches_build_file(entry, (name,)), (kind, name, entry)


@pytest.mark.parametrize("kind, name", EVERY_NAME, ids=[f"{kind}-{name}" for kind, name in EVERY_NAME])
def test_an_odd_entry_of_a_named_kinds_file_is_named_on_the_check_road(tmp_path, monkeypatch, capsys, kind, name):
    entry, files = _project(kind, name)
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    holder = None
    if kind in SOCKET:
        import socket
        (root / entry).parent.mkdir(parents=True, exist_ok=True)
        monkeypatch.chdir((root / entry).parent)
        holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        holder.bind((root / entry).name)
    else:
        (root / entry).mkdir(parents=True)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    try:
        cli.main()
    finally:
        if holder is not None:
            holder.close()
    skipped = json.loads(capsys.readouterr().out)["skipped_checks"]
    words = f"cannot read {entry}: not a regular file; {FILE_KINDS[kind].what}"
    assert skipped.count(words) == 1, skipped


@pytest.mark.parametrize("kind, name", EVERY_NAME, ids=[f"{kind}-{name}" for kind, name in EVERY_NAME])
def test_an_odd_entry_of_a_named_kinds_file_is_said_at_warning_level(tmp_path, monkeypatch, capsys, caplog, kind,
                                                                     name):
    """A refusal is not silent for a user: for every named kind, its odd file is said in the log at WARNING level by the
    reader's or its caller's own warning (the lead's condition on F8, brief w73 ruling 7: the reader's debug line for
    a refusal met with no collector is a trace, not "said"); the log does not depend on a collector in hand. A kind
    the reader says (the WARNING road) is said once per check"""
    import logging
    entry, files = _project(kind, name)
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    holder = None
    if kind in SOCKET:
        import socket
        (root / entry).parent.mkdir(parents=True, exist_ok=True)
        monkeypatch.chdir((root / entry).parent)
        holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        holder.bind((root / entry).name)
    else:
        (root / entry).mkdir(parents=True)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    try:
        with caplog.at_level(logging.WARNING, logger="headrace"):
            cli.main()
    finally:
        if holder is not None:
            holder.close()
    capsys.readouterr()
    said = [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]
    assert any(entry in message and "not a regular file" in message for message in said), said
    # once per check, as for every kind (the lead's ruling 4 of brief w75, F2 of the fifth look): where the reader
    # says it, in the kind's own words, exactly once although `check .` builds its model twice
    words = f"cannot read {entry}: not a regular file; {FILE_KINDS[kind].what}"
    if FILE_KINDS[kind].road == WARNING:
        assert said.count(words) == 1, said


def test_an_odd_compilation_database_at_a_place_below_the_root_is_named_on_the_check_road(tmp_path, monkeypatch,
                                                                                         capsys):
    """The compilation database is looked for at places below the root too (build/, out/build/, ...): an odd one
    there is asked of the one reader and named by its path in the project, as at the root (the fifth look's o5-09)"""
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "CMakeLists.txt").write_text("project(a)\n", encoding="utf-8")
    (root / "src" / "a.cpp").write_text("int main() { return 0; }\n", encoding="utf-8")
    (root / "build" / "compile_commands.json").mkdir(parents=True)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    cli.main()
    skipped = json.loads(capsys.readouterr().out)["skipped_checks"]
    words = f"cannot read build/compile_commands.json: not a regular file; {FILE_KINDS['compile_db'].what}"
    assert skipped.count(words) == 1, skipped
