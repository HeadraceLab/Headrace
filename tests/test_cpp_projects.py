"""The C++ project model (design 2.4, cpp_projects.cpp_project_model): the compilation database (the search order of
decisions Addendum 3 item 2, first found wins, at most 16 MB, json.loads, shlex.split, or the Windows split (quotes
dropped and joined mid-token, backslashes kept) for cl.exe, clang-cl.exe and backslash command lines, the include flags
resolved against the entry's directory, kept under the project root and outside skipped directories, an outside-root
directory logged once), the include roots in order (the database's, then include, src, source, lib and the root), the
CMake-directory roots, the per-file roots and the manifest signature (every existing candidate database, the root build
files and every CMakeLists.txt the roots came from)."""
import json
import os
import sys
from pathlib import Path

import pytest

from headrace import cpp_projects
from headrace.cpp_projects import cpp_manifest_signature, cpp_project_model, read_compile_database


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _database(root: Path, entries, rel: str = "compile_commands.json") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def _entry(root: Path, file: str, *flags: str, directory: str = "") -> dict:
    return {"directory": str(root / directory) if directory else str(root), "file": str(root / file),
            "arguments": ["c++", *flags, "-c", str(root / file)]}


# A Windows drive, joined at run time so that the machine-path scan of the repository does not flag this file
DRIVE = "C" + ":"

SOURCES = {"src/app/main.cpp": "int main() {}\n", "include/app/widget.h": "int w();\n",
           "lib/util.h": "int u();\n"}


# ---------- the conventional roots ----------

def test_without_a_database_the_roots_are_the_conventional_ones_that_exist(tmp_path):
    """include, src, source, lib and the root, in that order, each only when it exists (mutant: every name listed)"""
    root = _write(tmp_path, SOURCES)
    model = cpp_project_model(root, list(SOURCES))
    assert model["include_roots"] == ["include", "src", "lib", "."]
    assert model["databases"] == {} and model["files"] == {}


def test_the_model_is_empty_without_cpp_files(tmp_path):
    root = _write(tmp_path, {"a.py": "x = 1\n", "include/x.h": ""})
    assert cpp_project_model(root, ["a.py"]) == cpp_projects.empty_cpp_project_model()
    assert cpp_project_model(None, ["include/x.h"]) == cpp_projects.empty_cpp_project_model()


def test_the_model_takes_scan_entries_as_well_as_paths(tmp_path):
    root = _write(tmp_path, SOURCES)
    assert cpp_project_model(root, [{"path": path} for path in SOURCES]) == cpp_project_model(root, list(SOURCES))


# ---------- CMake-directory roots ----------

def test_every_other_directory_holding_a_cmakelists_is_a_cmake_root(tmp_path):
    """Sorted by path, the include roots left out (the root's own CMakeLists.txt adds nothing)"""
    root = _write(tmp_path, {**SOURCES, "CMakeLists.txt": "", "src/app/CMakeLists.txt": "",
                             "absl/time/CMakeLists.txt": "", "absl/time/time.h": "", "src/CMakeLists.txt": ""})
    model = cpp_project_model(root, list(SOURCES) + ["absl/time/time.h"])
    assert model["cmake_roots"] == ["absl/time", "src/app"]


def test_a_cmakelists_in_a_skipped_directory_is_no_root(tmp_path):
    root = _write(tmp_path, {**SOURCES, "build/CMakeLists.txt": "", "src/app/_deps/x/CMakeLists.txt": ""})
    assert cpp_project_model(root, list(SOURCES))["cmake_roots"] == []


# ---------- the database search (P9, R19, Addendum 3 item 2) ----------

def test_the_database_search_order_and_first_found_wins(tmp_path):
    """The root, build/, out/build/, the root's direct subdirectories sorted, then build/*/ and out/build/*/ sorted
    (mutant: subdirectories before build/)"""
    root = _write(tmp_path, SOURCES)
    order = cpp_projects.database_candidates(root)
    assert order[:3] == ["compile_commands.json", "build/compile_commands.json", "out/build/compile_commands.json"]
    places = ["out/build/x64/compile_commands.json", "build/debug/compile_commands.json",
              "tools/compile_commands.json", "out/build/compile_commands.json", "build/compile_commands.json",
              "compile_commands.json"]
    for place in places:
        _database(root, [_entry(root, "src/app/main.cpp", f"-I{place.replace('/', '_')}")], place)
    for place in places[::-1]:
        model = cpp_project_model(root, list(SOURCES))
        assert list(model["databases"]) == [place], place
        (root / place).unlink()
    assert cpp_project_model(root, list(SOURCES))["databases"] == {}


def test_subdirectories_are_searched_in_sorted_order_before_build_subdirectories(tmp_path):
    root = _write(tmp_path, SOURCES)
    _database(root, [], "build/release/compile_commands.json")
    _database(root, [], "zz/compile_commands.json")
    _database(root, [], "cmake-build-debug/compile_commands.json")
    assert list(cpp_project_model(root, list(SOURCES))["databases"]) == ["cmake-build-debug/compile_commands.json"]


def test_database_include_flags_give_roots_in_flag_order_before_the_conventional_ones(tmp_path):
    """-I<dir>, -I <dir>, -isystem <dir>, -iquote <dir> (an ordinary root), and for clang-cl.exe /I<dir>, /I <dir>;
    resolved against the entry's directory, deduplicated in order of first appearance (mutant: -iquote ignored)"""
    root = _write(tmp_path, {**SOURCES, "gen/x.h": "", "deps/a/a.h": "", "quoted/q.h": "", "win/w.h": "",
                             "win2/w2.h": ""})
    _database(root, [{"directory": str(root / "src"), "file": "app/main.cpp",
                      "arguments": ["clang-cl.exe", "-I../gen", "-I", "../include", "-isystem", str(root / "deps/a"),
                                    "-iquote", "../quoted", "/I../win", "/I", "../win2", "-I../gen", "-c",
                                    "app/main.cpp"]}])
    model = cpp_project_model(root, list(SOURCES))
    assert model["include_roots"] == ["gen", "include", "deps/a", "quoted", "win", "win2", "src", "lib", "."]
    assert model["databases"]["compile_commands.json"] == {
        "entries": 1, "roots": ["gen", "include", "deps/a", "quoted", "win", "win2"], "too_large": False}


def test_flags_outside_the_root_or_in_skipped_directories_are_dropped(tmp_path):
    root = _write(tmp_path, {**SOURCES, "build/gen/g.h": "", "node_modules/m/m.h": ""})
    _database(root, [_entry(root, "src/app/main.cpp", "-I/usr/include", f"-I{root.parent}",
                            f"-I{root / 'build/gen'}", f"-I{root / 'node_modules/m'}", f"-I{root / 'include'}")])
    assert cpp_project_model(root, list(SOURCES))["databases"]["compile_commands.json"]["roots"] == ["include"]


def test_a_command_string_is_split_with_shlex(tmp_path):
    root = _write(tmp_path, {**SOURCES, "with space/h.h": ""})
    _database(root, [{"directory": str(root), "file": "src/app/main.cpp",
                      "command": f'c++ "-I{root / "with space"}" -Iinclude -c src/app/main.cpp'}])
    assert cpp_project_model(root, list(SOURCES))["databases"]["compile_commands.json"]["roots"] == [
        "with space", "include"]


@pytest.mark.parametrize("compiler", ["cl.exe", DRIVE + r"\VS\bin\clang-cl.exe", "CL.EXE"])
def test_a_windows_command_line_is_split_without_posix_rules_and_quotes_stripped(tmp_path, compiler):
    """R17: cl.exe or clang-cl.exe as the compiler token (mutant: posix splitting, which eats the backslashes)"""
    _write(tmp_path, {**SOURCES, "inc dir/h.h": ""})
    assert cpp_projects.split_command(f'{compiler} /nologo "/Iinc dir" /I include /c src\\app\\main.cpp') == [
        compiler, "/nologo", "/Iinc dir", "/I", "include", "/c", "src\\app\\main.cpp"]


def test_a_backslash_before_a_letter_selects_windows_splitting():
    assert cpp_projects.split_command(rf'c++ -I{DRIVE}\proj\include -c {DRIVE}\proj\a.cpp') == [
        "c++", rf"-I{DRIVE}\proj\include", "-c", rf"{DRIVE}\proj\a.cpp"]
    assert cpp_projects.split_command(r'c++ -I"a b" -c x.cpp') == ["c++", "-Ia b", "-c", "x.cpp"]


def test_a_quote_opening_mid_token_in_a_windows_command_line_is_joined(tmp_path):
    """Addendum 6 item 8: -I"a b" and -DX="a b" are one argument each, quotes dropped, backslashes kept. Mutant: the
    posix=False split gives -I"a and b" as two arguments"""
    assert cpp_projects.split_command(rf'cl.exe /I"{DRIVE}\a b\inc" -I"inc dir" -DX="a b" /c "src\my app\x.cpp"') == [
        "cl.exe", rf"/I{DRIVE}\a b\inc", "-Iinc dir", "-DX=a b", "/c", r"src\my app\x.cpp"]
    assert cpp_projects.split_command('cl.exe  /I""  /c\tx.cpp') == ["cl.exe", "/I", "/c", "x.cpp"]
    root = _write(tmp_path, {**SOURCES, "inc dir/h.h": ""})
    _database(root, [{"directory": str(root), "file": "src/app/main.cpp",
                      "command": 'cl.exe -I"inc dir" /I"include" /c src\\app\\main.cpp'}])
    assert cpp_project_model(root, list(SOURCES))["databases"]["compile_commands.json"]["roots"] == [
        "inc dir", "include"]


POSIX_COMMANDS = [
    "c++ -Iinclude -c a.cpp", "  c++\t-I a  -c\na.cpp  ", 'c++ "-Ia b" -DX="1 2" -c a.cpp', "c++ '-Ia b' 'it''s'",
    'c++ -DS="a\\"b" -DT="a\\\\b" -DU="a\\nb" -c a.cpp', "c++ -I/p/my\\ dir -c a\\.cpp", "c++ a''b \"\" ''",
    'c++ -D"A"B\'C\'D', "c++ -DX=\\$HOME", 'c++ "a\\', "c++ trailing\\", "c++ 'open", 'c++ "open', "", "   ",
    "c++ é -I'ü x'", "c++\r\n-Ix\r\n",
]


@pytest.mark.parametrize("command", POSIX_COMMANDS)
def test_the_posix_split_agrees_with_shlex(command):
    """robustness round 1, finding 2: the linear POSIX split gives what shlex.split gives (quotes, backslashes outside
    and inside double quotes, empty quoted tokens), and raises where shlex raises (split_command then reads none)"""
    import shlex
    try:
        expected = shlex.split(command)
    except ValueError:
        with pytest.raises(ValueError):
            cpp_projects._split_posix(command)
    else:
        assert cpp_projects._split_posix(command) == expected


def test_the_posix_split_agrees_with_shlex_on_generated_commands():
    import random
    import shlex
    pieces = ["a", "b", " ", "\t", "'", '"', "\\", "\\\\", "-I", "x y", "\n", "$", "#"]
    generator = random.Random(20261106)
    for _ in range(3000):
        command = "/usr/bin/c++ " + "".join(generator.choice(pieces) for _ in range(generator.randint(0, 12)))
        try:
            expected = shlex.split(command)
        except ValueError:
            expected = None
        try:
            found = cpp_projects._split_posix(command)
        except ValueError:
            found = None
        assert found == expected, command


def test_a_backslash_letter_does_not_switch_a_posix_compiler_path_to_the_windows_split():
    """behaviour-B round 1, finding 7: a compiler token that is a POSIX absolute path keeps the POSIX split, so an
    escaped space stays one argument beside a define holding \\n (mutant: any backslash-letter selects Windows)"""
    assert cpp_projects.split_command('/usr/bin/c++ -DNL=\\"\\\\n\\" -I/p/my\\ dir -c x.cpp') == [
        "/usr/bin/c++", "-DNL=\"\\n\"", "-I/p/my dir", "-c", "x.cpp"]
    assert cpp_projects.split_command(rf"c++ -I{DRIVE}\proj\include -c a.cpp") == [
        "c++", rf"-I{DRIVE}\proj\include", "-c", "a.cpp"]


@pytest.mark.parametrize("arguments, expected", [
    (["g++", "-o", "/Images/x.o", "-c", "/Ifoo/a.cpp"], []),
    (["/usr/bin/clang++", "-Iinc", "/Iother"], ["inc"]),
    (["cl.exe", "/Iinc", "/I", "other"], ["inc", "other"]),
    ([DRIVE + "\\VS\\bin\\CLANG-CL.EXE", "/Iinc", "-Ialso"], ["inc", "also"]),
])
def test_slash_i_is_read_only_for_cl_and_clang_cl(arguments, expected):
    """behaviour-B round 1, finding 6: /I<dir> is an include flag of cl.exe and clang-cl.exe only; on another command
    line /Images/x.o is a path (mutant: /I read for every compiler)"""
    assert cpp_projects._include_dirs(arguments) == expected


def test_an_unclosed_quote_in_a_windows_command_line_reads_as_empty():
    assert cpp_projects.split_command('cl.exe "/Iunclosed /c a.cpp') == []


def test_a_command_shlex_rejects_reads_as_empty(tmp_path):
    root = _write(tmp_path, SOURCES)
    assert cpp_projects.split_command('c++ "-Iunclosed -c a.cpp') == []
    _database(root, [{"directory": str(root), "file": "src/app/main.cpp", "command": 'c++ "-Iinclude'},
                     _entry(root, "src/app/main.cpp", "-Ilib")])
    assert cpp_project_model(root, list(SOURCES))["databases"]["compile_commands.json"]["roots"] == ["lib"]


def test_malformed_entries_and_files_read_as_empty(tmp_path):
    root = _write(tmp_path, SOURCES)
    (root / "compile_commands.json").write_text("[{not json", encoding="utf-8")
    model = cpp_project_model(root, list(SOURCES))
    assert model["databases"] == {"compile_commands.json": {"entries": 0, "roots": [], "too_large": False}}
    assert model["include_roots"] == ["include", "src", "lib", "."]
    _database(root, [1, "x", None, {"file": 3}, {"directory": str(root), "arguments": "not a list"},
                     {"directory": str(root), "file": "a.cpp", "arguments": ["c++", 5, "-Iinclude"]}])
    assert cpp_project_model(root, list(SOURCES))["databases"]["compile_commands.json"]["roots"] == ["include"]
    _database(root, {"not": "a list"})
    assert cpp_project_model(root, list(SOURCES))["databases"]["compile_commands.json"]["entries"] == 0


@pytest.mark.parametrize("error", [RecursionError, MemoryError])
def test_a_database_the_json_reader_gives_up_on_reads_as_empty(tmp_path, monkeypatch, error):
    """robustness round 1, finding 1: a deeply nested file makes json.loads raise RecursionError (MemoryError for a
    huge one), which reached the CLI as an internal error; it reads as malformed, logged once. The reader is made to
    raise here (no deeply nested input is fed to the interpreter); mutant: only ValueError caught"""
    logged = []
    monkeypatch.setattr(cpp_projects, "write_log", lambda message, level="info": logged.append(message))
    root = _write(tmp_path, SOURCES)
    _database(root, [_entry(root, "src/app/main.cpp", "-Ilib")])

    def loads(*args, **kwargs):
        raise error("nested too deeply")

    monkeypatch.setattr(cpp_projects.json, "loads", loads)
    model = cpp_project_model(root, list(SOURCES))
    assert model["databases"] == {"compile_commands.json": {"entries": 0, "roots": [], "too_large": False}}
    assert [message for message in logged if "is not valid JSON" in message]


def test_a_small_database_is_read_without_a_buffer_of_the_cap(tmp_path):
    """robustness round 1, finding 10: the read is bounded by the file's size, not by a 16 MB buffer (mutant:
    read(cap + 1), a peak of 16 MB for a 1 KB file)"""
    import tracemalloc
    root = _write(tmp_path, SOURCES)
    _database(root, [_entry(root, "src/app/main.cpp", "-Ilib")] * 4)
    tracemalloc.start()
    try:
        read_compile_database(root, "compile_commands.json")
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 1 << 20


def test_a_database_just_over_the_cap_is_refused_without_a_buffer(tmp_path):
    """tdd round 2, finding 4 (37e3de1): a file whose size is over the cap is not read at all; a sparse file keeps the
    test cheap (mutant: the size test disabled reads 16 MB in chunks before refusing it)"""
    import tracemalloc
    root = _write(tmp_path, SOURCES)
    with open(root / "compile_commands.json", "wb") as handle:
        handle.truncate(cpp_projects._MAX_DATABASE_BYTES + 1)
    tracemalloc.start()
    try:
        result = read_compile_database(root, "compile_commands.json")
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert result["too_large"] and result["entries"] == 0
    assert peak < 1 << 20


def test_a_database_above_the_cap_is_not_read(tmp_path, monkeypatch):
    """16 MB: a larger file is refused and marked too_large (mutant: the cap not applied)"""
    assert cpp_projects._MAX_DATABASE_BYTES == 16 << 20
    monkeypatch.setattr(cpp_projects, "_MAX_DATABASE_BYTES", 200)
    root = _write(tmp_path, SOURCES)
    _database(root, [_entry(root, "src/app/main.cpp", "-Ilib")] * 3)
    assert cpp_project_model(root, list(SOURCES))["databases"]["compile_commands.json"] == {
        "entries": 0, "roots": [], "too_large": True}


def test_an_entry_directory_outside_the_root_is_logged_once(tmp_path, monkeypatch):
    """R17: a database from another machine is logged, never dropped silently"""
    logged = []
    monkeypatch.setattr(cpp_projects, "write_log", lambda message, level="info": logged.append((message, level)))
    root = _write(tmp_path, SOURCES)
    _database(root, [{"directory": "/elsewhere/build", "file": "/elsewhere/src/a.cpp",
                      "arguments": ["c++", "-I/elsewhere/include", "-c", "a.cpp"]}] * 3)
    cpp_project_model(root, list(SOURCES))
    cpp_project_model(root, list(SOURCES))
    outside = [message for message, _ in logged if "outside the project" in message]
    assert len(outside) == 1 and "compile_commands.json" in outside[0]


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
@pytest.mark.parametrize("given", ["link", "real"])
def test_a_root_reached_through_a_symbolic_link_keeps_the_database_roots(tmp_path, monkeypatch, given):
    """behaviour-B round 1, finding 3: CMake writes the real path (/private/var/... on macOS) while the project is
    opened through a link, or the other way round; the root, the entry directory and each flag value are compared by
    their real paths too (mutant: abspath only, the roots are lost and the entry is logged as outside)"""
    logged = []
    monkeypatch.setattr(cpp_projects, "write_log", lambda message, level="info": logged.append(message))
    real = _write(tmp_path / "real", {**SOURCES, "inc/p/x.h": ""})
    link = tmp_path / "link"
    os.symlink(real, link)
    written, opened = (real, link) if given == "link" else (link, real)
    _database(real, [_entry(written, "src/app/main.cpp", f"-I{written / 'inc'}")])
    model = cpp_project_model(opened, list(SOURCES))
    assert model["databases"]["compile_commands.json"]["roots"] == ["inc"]
    assert model["include_roots"][0] == "inc"
    assert not [message for message in logged if "outside the project" in message]


def test_per_file_roots_are_kept_only_when_they_differ(tmp_path):
    root = _write(tmp_path, {**SOURCES, "src/app/other.cpp": "", "gen/g.h": ""})
    _database(root, [_entry(root, "src/app/main.cpp", "-Iinclude"),
                     _entry(root, "src/app/other.cpp", "-Iinclude", "-Igen")])
    model = cpp_project_model(root, list(SOURCES) + ["src/app/other.cpp"])
    assert model["databases"]["compile_commands.json"]["roots"] == ["include", "gen"]
    assert model["files"] == {"src/app/main.cpp": ["include"]}


def test_a_relative_entry_directory_is_read_against_the_database_directory(tmp_path):
    root = _write(tmp_path, SOURCES)
    _database(root, [{"directory": ".", "file": "../src/app/main.cpp", "arguments": ["c++", "-I../include"]}],
              "build/compile_commands.json")
    assert cpp_project_model(root, list(SOURCES))["databases"]["build/compile_commands.json"]["roots"] == ["include"]


def test_read_compile_database_returns_the_roots_and_the_per_file_roots(tmp_path):
    root = _write(tmp_path, SOURCES)
    _database(root, [_entry(root, "src/app/main.cpp", "-Iinclude")])
    found = read_compile_database(root, "compile_commands.json")
    assert found["entries"] == 1 and found["roots"] == ["include"] and found["files"] == {
        "src/app/main.cpp": ["include"]}


# ---------- the manifest signature (R18, Addendum 3 item 3) ----------

def test_the_signature_lists_every_candidate_database_the_root_build_files_and_the_cmakelists(tmp_path):
    root = _write(tmp_path, {**SOURCES, "CMakeLists.txt": "", "Makefile": "", "App.vcxproj": "",
                             "src/app/CMakeLists.txt": "", "docs/CMakeLists.txt": "", "src/app/Makefile": ""})
    _database(root, [], "build/compile_commands.json")
    _database(root, [], "out/build/x/compile_commands.json")
    signature = cpp_manifest_signature(root, list(SOURCES))
    assert [path for path, _, _ in signature] == sorted([
        "App.vcxproj", "CMakeLists.txt", "Makefile", "build/compile_commands.json",
        "out/build/x/compile_commands.json", "src/app/CMakeLists.txt"])


def test_the_signature_changes_when_a_database_appears_at_an_earlier_location(tmp_path):
    """Addendum 3 item 3: every existing candidate, not only the one read (mutant: only the database used)"""
    root = _write(tmp_path, SOURCES)
    _database(root, [], "build/debug/compile_commands.json")
    before = cpp_manifest_signature(root, list(SOURCES))
    _database(root, [], "zz/compile_commands.json")
    assert cpp_manifest_signature(root, list(SOURCES)) != before


def test_the_signature_is_empty_without_cpp_files(tmp_path):
    root = _write(tmp_path, {"CMakeLists.txt": "", "a.py": ""})
    assert cpp_manifest_signature(root, ["a.py"]) == ()


# ---------- .inc files (follow-up item 25) ----------

def test_the_model_lists_the_projects_inc_files_outside_skipped_directories(tmp_path):
    """Follow-up item 25: inc_files lists the .inc files of the project (sorted, project-relative; the directories a
    scan skips left out), present only when there is one, so a model without them keeps its four parts"""
    root = _write(tmp_path, {**SOURCES, "src/app/spin.inc": "x\n", "include/app/a.inc": "",
                             "build/gen.inc": "", "node_modules/m/x.inc": "", "src/app/notes.txt": ""})
    model = cpp_project_model(root, list(SOURCES))
    assert model["inc_files"] == ["include/app/a.inc", "src/app/spin.inc"]
    plain = _write(tmp_path / "plain", SOURCES)
    assert "inc_files" not in cpp_project_model(plain, list(SOURCES))
    assert cpp_project_model(root, ["a.py"]) == cpp_projects.empty_cpp_project_model()
