"""C++ sub-projects (design test 38, section 6 "C++" and H4): the sub-project roots, a compilation database per root,
and the search order of a file below a sub-project root. C++ include resolution stays repository-wide.

- cpp_subproject_roots(root, paths): for each path, the outermost directory on its ancestor chain that holds a strong
  C++ build file (CMakeLists.txt, meson.build, vcpkg.json, conanfile.txt/.py, compile_commands.json, *.vcxproj, a
  solution naming a .vcxproj); "." for the repository root; Make and Bazel files are no roots;
- the model reads the first database of the repository root's search exactly as today (its include roots lead the
  include roots: H4), then the first database of each other C++ sub-project root, at most 8 databases and 64 MB in
  all; a file takes its flags from the nearest database listing it;
- a file whose sub-project root is not "." looks after its database roots at that root's conventional roots
  (include, src, source, lib, the root itself), then at today's remaining list; other roots' conventional roots are
  never added; a file of the root "." keeps today's order;
- a .h the scan dropped (the .h rule of section 5) stays known to the index, so an include of it still resolves.
"""
import json
from pathlib import Path

from headrace import cpp_projects
from headrace.cpp_projects import CppProjectIndex, cpp_project_model, cpp_subproject_roots


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _database(root: Path, rel: str, entries) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries), encoding="utf-8")


def _entry(root: Path, file: str, *flags: str) -> dict:
    base = root.resolve()
    return {"directory": str(base), "file": str(base / file),
            "arguments": ["c++", *(flag.replace("@", str(base) + "/") for flag in flags), "-c", str(base / file)]}


def _index(root: Path, files: dict, **keywords) -> CppProjectIndex:
    paths = sorted(files)
    return CppProjectIndex(cpp_project_model(root, paths, **keywords), [{"path": path} for path in paths])


# ---------- cpp_subproject_roots ----------

def test_a_root_build_file_makes_the_repository_root_the_one_root(tmp_path):
    root = _write(tmp_path, {"CMakeLists.txt": "", "src/CMakeLists.txt": "", "src/a.cpp": "", "tools/t.h": ""})
    assert cpp_subproject_roots(root, ["src/a.cpp", "tools/t.h"]) == (".",)


def test_the_outermost_strong_build_file_of_each_chain_is_its_root(tmp_path):
    # the arrow shape: cpp/ is the C++ project, python/ holds no strong build file
    root = _write(tmp_path, {
        "cpp/CMakeLists.txt": "", "cpp/src/arrow/CMakeLists.txt": "", "cpp/src/arrow/a.cc": "",
        "python/pyarrow/src/x.cc": "", "python/Makefile": "", "BUILD.bazel": "",
        "native/meson.build": "", "native/deep/x/vcpkg.json": "", "native/deep/x/y.cpp": "",
        "win/App.vcxproj": "", "win/a.cpp": "",
        "sln/A.sln": 'Project("{8BC9CEB8}") = "A", "A\\A.vcxproj", "{1}"\nEndProject\n', "sln/a.cpp": "",
        "csln/B.sln": 'Project("{FAE04EC0}") = "B", "B\\B.csproj", "{2}"\nEndProject\n', "csln/b.cpp": ""})
    paths = ["cpp/src/arrow/a.cc", "python/pyarrow/src/x.cc", "native/deep/x/y.cpp", "win/a.cpp", "sln/a.cpp",
             "csln/b.cpp"]
    assert cpp_subproject_roots(root, paths) == ("cpp", "native", "sln", "win")
    assert cpp_subproject_roots(root, []) == ()
    assert cpp_subproject_roots(None, paths) == ()


# ---------- H4: today's precedence of the database roots (characterisation pin) ----------

def test_a_root_project_with_a_build_database_resolves_as_today(tmp_path):
    files = {"CMakeLists.txt": "", "gen/x.h": "", "src/x.h": "", "src/main.cpp": "", "app/use.cpp": ""}
    root = _write(tmp_path, files)
    _database(root, "build/compile_commands.json", [_entry(root, "app/use.cpp", "-I@gen")])
    model = cpp_project_model(root, sorted(files))
    assert model["include_roots"] == ["gen", "src", "."]
    assert list(model["databases"]) == ["build/compile_commands.json"] and "roots" not in model
    index = _index(root, files)
    assert index.targets("system:x.h", "app/use.cpp") == ["gen/x.h"]
    assert index.targets("local:x.h", "app/use.cpp") == ["gen/x.h"]
    assert index.targets("local:x.h", "src/main.cpp") == ["src/x.h"]


# ---------- databases per root ----------

def test_each_sub_project_root_reads_its_first_database(tmp_path):
    files = {"a/CMakeLists.txt": "", "a/src/a.cpp": "", "a/gen/g.h": "", "b/meson.build": "", "b/b.cpp": "",
             "b/inc/g.h": ""}
    root = _write(tmp_path, files)
    _database(root, "a/build/compile_commands.json", [_entry(root, "a/src/a.cpp", "-I@a/gen")])
    _database(root, "b/compile_commands.json", [_entry(root, "b/b.cpp", "-I@b/inc")])
    _database(root, "b/build/compile_commands.json", [_entry(root, "b/b.cpp", "-I@a/gen")])
    model = cpp_project_model(root, sorted(files))
    # b/compile_commands.json is the repository root's first (a directory directly below the root), as today
    assert list(model["databases"]) == ["b/compile_commands.json", "a/build/compile_commands.json"]
    assert model["include_roots"][0] == "b/inc"
    assert model["files"]["a/src/a.cpp"] == ["a/gen"]
    assert [(item["root"], item["kind"]) for item in model["roots"]] == [
        ("a", "project"), ("b", "project"), ("b", "database"), ("a/build", "database")]
    index = _index(root, files)
    assert index.targets("system:g.h", "a/src/a.cpp") == ["a/gen/g.h"]
    assert index.targets("system:g.h", "b/b.cpp") == ["b/inc/g.h"]


def test_at_most_eight_databases_are_read(tmp_path):
    files = {f"p{number}/CMakeLists.txt": "" for number in range(10)}
    files.update({f"p{number}/a.cpp": "" for number in range(10)})
    root = _write(tmp_path, files)
    for number in range(10):
        _database(root, f"p{number}/build/compile_commands.json", [_entry(root, f"p{number}/a.cpp")])
    model = cpp_project_model(root, sorted(files))
    assert list(model["databases"]) == [f"p{number}/build/compile_commands.json" for number in range(8)]


def test_the_databases_read_stay_within_the_byte_budget(tmp_path, monkeypatch):
    files = {"p0/CMakeLists.txt": "", "p0/a.cpp": "", "p1/CMakeLists.txt": "", "p1/a.cpp": "",
             "p2/CMakeLists.txt": "", "p2/a.cpp": ""}
    root = _write(tmp_path, files)
    for number in range(3):
        _database(root, f"p{number}/build/compile_commands.json", [_entry(root, f"p{number}/a.cpp", "-I@x" * 20)])
    size = (root / "p0/build/compile_commands.json").stat().st_size
    monkeypatch.setattr(cpp_projects, "_MAX_DATABASES_BYTES", 2 * size + 1)
    model = cpp_project_model(root, sorted(files))
    assert list(model["databases"]) == ["p0/build/compile_commands.json", "p1/build/compile_commands.json"]
    assert cpp_projects._MAX_DATABASES_BYTES > 0
    monkeypatch.undo()
    assert cpp_projects._MAX_DATABASES_BYTES == 64 << 20 and cpp_projects._MAX_DATABASES == 8


# ---------- the search order below a sub-project root ----------

ARROW = {"cpp/CMakeLists.txt": "", "cpp/src/arrow/a.cc": "", "cpp/src/arrow/b.h": "",
         "other/arrow/b.h": "", "other/x.cc": ""}


def test_a_file_below_a_sub_project_root_looks_at_that_roots_conventional_roots(tmp_path):
    root = _write(tmp_path, ARROW)
    index = _index(root, ARROW)
    assert index.targets("system:arrow/b.h", "cpp/src/arrow/a.cc") == ["cpp/src/arrow/b.h"]
    assert index.roots("cpp/src/arrow/a.cc", "system") == ["cpp/src", "cpp", "."]
    # a file of no C++ root keeps today's search (the suffix match is ambiguous)
    assert index.targets("system:arrow/b.h", "other/x.cc") == []
    assert index.roots("other/x.cc", "system") == ["."]


def test_the_database_roots_come_before_the_sub_project_roots(tmp_path):
    files = dict(ARROW, **{"cpp/gen/arrow/b.h": ""})
    root = _write(tmp_path, files)
    _database(root, "cpp/build/compile_commands.json", [_entry(root, "cpp/src/arrow/a.cc", "-I@cpp/gen")])
    index = _index(root, files)
    assert index.targets("system:arrow/b.h", "cpp/src/arrow/a.cc") == ["cpp/gen/arrow/b.h"]
    assert index.roots("cpp/src/arrow/a.cc", "system")[:3] == ["cpp/gen", "cpp/src", "cpp"]


def test_the_primary_database_roots_lead_for_a_file_of_a_sub_project_without_its_own(tmp_path):
    files = dict(ARROW, **{"gen/arrow/b.h": ""})
    root = _write(tmp_path, files)
    # in build/, so that the repository root holds no strong build file and cpp/ stays a root of its own
    _database(root, "build/compile_commands.json", [_entry(root, "other/x.cc", "-I@gen")])
    index = _index(root, files)
    assert index.roots("cpp/src/arrow/a.cc", "system") == ["gen", "cpp/src", "cpp", "."]
    assert index.targets("system:arrow/b.h", "cpp/src/arrow/a.cc") == ["gen/arrow/b.h"]


def test_a_dropped_header_is_still_known_to_the_index(tmp_path):
    files = {"CMakeLists.txt": "", "lib/x.cpp": ""}
    root = _write(tmp_path, dict(files, **{"lib/d.h": "", "lib/e.h": ""}))
    model = cpp_project_model(root, sorted(files), unchecked_headers=["lib/d.h"])
    assert model["unchecked_headers"] == ["lib/d.h"]
    index = CppProjectIndex(model, [{"path": "lib/x.cpp"}])
    assert index.targets("local:d.h", "lib/x.cpp") == ["lib/d.h"]
    assert index.targets("local:e.h", "lib/x.cpp") == []
    assert "lib/d.h" not in index.files
    assert "unchecked_headers" not in cpp_project_model(root, sorted(files))
