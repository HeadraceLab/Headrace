"""The other walks with .gitignore (gitignore design, sections 5 and 7; tests 42-46 of section 11): init and the
layer inference, the test-file index, the family fallback index, .headrace/ in .gitignore, and symlinks."""
import sys
from pathlib import Path

import pytest

from headrace import Headrace, gitignore as gitignore_module
from headrace.checkers.coverage import TestCoverageChecker
from headrace.config import ConfigManager
from headrace.core import CoreChecker
from headrace.gitignore import GitignoreIndex
from headrace.source_walk import should_skip_dir, walk_source_files

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="symlinks are POSIX-only here")


def write_tree(root: Path, files: dict) -> Path:
    for rel, content in files.items():
        target = root / rel
        if rel.endswith("/"):
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


# ---------- 42. init and the layer inference ----------

def test_generate_rules_skips_ignored_directories_and_sources(tmp_path):
    root = write_tree(tmp_path, {"pyproject.toml": "", ".gitignore": "generated/\n*_pb2.py\nskeleton/\n",
                                 "src/services/a.py": "A = 1\n", "generated/models/m.py": "M = 1\n",
                                 "src/views/v_pb2.py": "V = 1\n", "skeleton/repositories/": ""})
    layers = Headrace(str(root)).generate_rules()["layers"]
    assert [(layer["name"], layer["pattern"]) for layer in layers] == [("services", "src/services/**")]
    layers = Headrace(str(root), gitignore=False).generate_rules()["layers"]
    assert {layer["name"] for layer in layers} == {"services", "models", "presentation", "repositories"}


def test_init_writes_the_layers_of_the_files_left_in(tmp_path, monkeypatch, capsys):
    from headrace import cli
    root = write_tree(tmp_path, {"pyproject.toml": "", ".gitignore": "generated/\n",
                                 "src/services/a.py": "A = 1\n", "generated/models/m.py": "M = 1\n"})
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "init", "."])
    cli.main()
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "src/services/**" in text and "generated/models" not in text


def test_the_cpp_naming_inference_reads_no_ignored_file(tmp_path):
    camel = "".join(f"int fooBar{i}() {{ return {i}; }}\n" for i in range(8))
    snake = "".join(f"int foo_bar_{i}() {{ return {i}; }}\n" for i in range(30))
    root = write_tree(tmp_path, {"CMakeLists.txt": "", ".gitignore": "gen/\n", "src/a.cc": camel,
                                 "gen/b.cc": snake})
    manager = ConfigManager(root, language="cpp")
    assert manager.infer_cpp_naming(gitignore=GitignoreIndex(root))["functions"] == "camelCase"
    assert manager.infer_cpp_naming(gitignore=None).get("functions") != "camelCase"


# ---------- 43. the test-file index ----------

def test_a_test_in_an_ignored_directory_does_not_satisfy_the_check(tmp_path):
    root = write_tree(tmp_path, {"pyproject.toml": "", ".gitignore": "gen_out/\n", "src/widget.py": "def f():\n    pass\n",
                                 "gen_out/tests/test_widget.py": "def test_f():\n    pass\n"})
    with_index = TestCoverageChecker(root, "python", {}, gitignore=GitignoreIndex(root))
    without = TestCoverageChecker(root, "python", {}, gitignore=None)
    assert with_index.check("src/widget.py", "def f():\n    pass\n")
    assert not without.check("src/widget.py", "def f():\n    pass\n")


def test_an_ignored_generated_test_does_not_satisfy_the_check(tmp_path):
    root = write_tree(tmp_path, {"pyproject.toml": "", ".gitignore": "test_*_gen.py\n",
                                 "src/widget.py": "def f():\n    pass\n",
                                 "src/test_widget_gen.py": "def test_f():\n    pass\n"})
    config = {"patterns": ["test_{stem}_gen.py"]}
    with_index = TestCoverageChecker(root, "python", config, gitignore=GitignoreIndex(root))
    without = TestCoverageChecker(root, "python", config, gitignore=None)
    assert with_index.check("src/widget.py", "def f():\n    pass\n")
    assert not without.check("src/widget.py", "def f():\n    pass\n")
    assert "test_widget_gen.py" not in with_index._directory_names("src")


def test_an_ignored_test_in_a_test_directory_does_not_satisfy_the_check(tmp_path):
    root = write_tree(tmp_path, {"pyproject.toml": "", ".gitignore": "test_*_gen.py\n",
                                 "src/widget.py": "def f():\n    pass\n",
                                 "tests/unit/test_widget_gen.py": "def test_f():\n    pass\n"})
    config = {"patterns": ["test_{stem}_gen.py"]}
    assert TestCoverageChecker(root, "python", config, gitignore=GitignoreIndex(root)).check(
        "src/widget.py", "def f():\n    pass\n")
    assert not TestCoverageChecker(root, "python", config, gitignore=None).check(
        "src/widget.py", "def f():\n    pass\n")


def test_the_source_gets_the_violation_through_headrace(tmp_path):
    root = write_tree(tmp_path, {"pyproject.toml": "", ".gitignore": "gen_out/\n", "src/widget.py": "def f():\n    pass\n",
                                 "gen_out/tests/test_widget.py": "def test_f():\n    pass\n"})
    assert any(v.type == "test_presence" for v in Headrace(str(root)).check_file("src/widget.py").violations)
    assert not any(v.type == "test_presence"
                   for v in Headrace(str(root), gitignore=False).check_file("src/widget.py").violations)


# ---------- 44. the family fallback index ----------

def test_the_family_files_drop_an_ignored_source_and_keep_an_ignored_manifest(tmp_path):
    root = write_tree(tmp_path, {"Cargo.toml": "[package]\nname = 'a'\n", ".gitignore": "*_gen.rs\nCargo.toml\n",
                                 "src/lib.rs": "pub fn a() {}\n", "src/x_gen.rs": "pub fn x() {}\n"})
    checker = CoreChecker(root, "rust", {}, gitignore=GitignoreIndex(root))
    assert checker._family_files("rust") == ["Cargo.toml", "src/lib.rs"]
    assert [entry["path"] for entry in checker._family_entries("rust")] == ["src/lib.rs"]
    plain = CoreChecker(root, "rust", {}, gitignore=None)
    assert plain._family_files("rust") == ["Cargo.toml", "src/lib.rs", "src/x_gen.rs"]


def test_the_family_files_of_a_family_without_manifests_drop_an_ignored_source(tmp_path, monkeypatch):
    # review of 3544dd3, L2: every family of sync.FAMILY_INDEXES has manifests today; the branch for one without them
    # (kept as the fallback of a future family) honours the index too
    import dataclasses
    from headrace import sync
    monkeypatch.setitem(sync.FAMILY_INDEXES, "rust", dataclasses.replace(sync.FAMILY_INDEXES["rust"], manifests=()))
    root = write_tree(tmp_path, {"Cargo.toml": "[package]\nname = 'a'\n", ".gitignore": "*_gen.rs\n",
                                 "src/lib.rs": "pub fn a() {}\n", "src/x_gen.rs": "pub fn x() {}\n"})
    assert CoreChecker(root, "rust", {}, gitignore=GitignoreIndex(root))._family_files("rust") == ["src/lib.rs"]
    assert CoreChecker(root, "rust", {}, gitignore=None)._family_files("rust") == ["src/lib.rs", "src/x_gen.rs"]


CPP_TREE = {".gitignore": "gen/\n*.gen.inc\n", "CMakeLists.txt": "project(a)\n", "src/a.cpp": "#include \"t.inc\"\n",
            "src/t.inc": "int t;\n", "src/x.gen.inc": "int x;\n", "gen/g.inc": "int g;\n"}


def test_the_cpp_model_lists_only_the_inc_files_the_index_keeps(tmp_path):
    # review of 3544dd3, L4 (ruled in decisions Addendum 5): a .inc file is a source fragment, not configuration
    from headrace.cpp_projects import cpp_project_model
    root = write_tree(tmp_path, CPP_TREE)
    assert cpp_project_model(root, ["src/a.cpp"], gitignore=GitignoreIndex(root))["inc_files"] == ["src/t.inc"]
    assert cpp_project_model(root, ["src/a.cpp"], gitignore=None)["inc_files"] == ["gen/g.inc", "src/t.inc",
                                                                                   "src/x.gen.inc"]


def test_the_scan_and_the_scoped_fallback_build_the_cpp_model_with_the_index(tmp_path):
    root = write_tree(tmp_path, CPP_TREE)
    assert Headrace(str(root)).scan_project()["cpp_projects"]["inc_files"] == ["src/t.inc"]
    assert Headrace(str(root), gitignore=False).scan_project()["cpp_projects"]["inc_files"] == [
        "gen/g.inc", "src/t.inc", "src/x.gen.inc"]
    checker = CoreChecker(root, "cpp", {}, gitignore=GitignoreIndex(root))
    assert checker._fallback_resolution("cpp").cpp_projects.model["inc_files"] == ["src/t.inc"]


def test_the_model_built_from_scan_results_without_one_lists_only_the_inc_files_the_index_keeps(tmp_path):
    # item 17 of the older leftovers (ruling O2): project_cpp_projects, the fallback for scan results without
    # cpp_projects (build_dep_graph(..., project_map=...), ResolutionContext.from_project_map), walks as the scan does
    from headrace.cpp_projects import project_cpp_projects
    root = write_tree(tmp_path, CPP_TREE)
    assert project_cpp_projects({"files": ["src/a.cpp"]}, root)["inc_files"] == ["src/t.inc"]
    # scan results that carry their model keep it: the walk is the fallback only (review of wave 4; mutant: the
    # model of the scan results ignored and built from disk)
    carried = {"inc_files": ["gen/g.inc"], "projects": []}
    assert project_cpp_projects({"files": ["src/a.cpp"], "cpp_projects": carried}, root) is carried


# ---------- 45. .headrace/ in .gitignore ----------

def test_headrace_in_gitignore_changes_nothing(tmp_path, monkeypatch):
    root = write_tree(tmp_path, {"pyproject.toml": "", ".gitignore": ".headrace/\n", "a.py": "A = 1\n",
                                 ".headrace/rules.yaml": "size:\n  max_file_lines: 123\n",
                                 ".headrace/cache/.gitignore": "*\n"})
    parsed = []
    real = gitignore_module._load

    def counting(path, rel_path, st):
        parsed.append(rel_path)
        return real(path, rel_path, st)

    monkeypatch.setattr(gitignore_module, "_load", counting)
    guard = Headrace(str(root))
    assert guard.thresholds["max_file_lines"] == 123
    assert [f["path"] for f in guard.project_map["files"]] == ["a.py"]
    assert (root / ".headrace" / "cache" / "scan_cache.json").exists()
    assert ".headrace/cache/.gitignore" not in parsed and ".gitignore" in parsed


# ---------- 46. symlinks ----------

@POSIX_ONLY
def test_a_symlinked_gitignore_is_not_read(tmp_path):
    root = write_tree(tmp_path / "p", {"a.py": "", "b.py": ""})
    elsewhere = write_tree(tmp_path / "e", {"ignore": "a.py\n"})
    (root / ".gitignore").symlink_to(elsewhere / "ignore")
    assert walk_source_files(root, {".py"}, gitignore=GitignoreIndex(root)) == ["a.py", "b.py"]


@POSIX_ONLY
def test_a_directory_symlink_is_not_entered_and_a_file_symlink_matches_as_a_file(tmp_path):
    root = write_tree(tmp_path / "p", {".gitignore": "linked/\nfile_link.py\n", "real/x.py": "", "real/y.py": ""})
    (root / "dir_link").symlink_to(root / "real", target_is_directory=True)
    (root / "linked").symlink_to(root / "real" / "x.py")
    (root / "file_link.py").symlink_to(root / "real" / "y.py")
    files = walk_source_files(root, gitignore=GitignoreIndex(root))
    # dir_link is not entered; "linked/" is directory-only, so the file symlink named linked does not match it;
    # file_link.py is matched as a file
    assert files == [".gitignore", "linked", "real/x.py", "real/y.py"]
    assert walk_source_files(root, {".py"}, gitignore=None) == ["file_link.py", "real/x.py", "real/y.py"]


def test_should_skip_dir_with_an_index_and_no_root_raises(tmp_path):
    with pytest.raises(ValueError):
        should_skip_dir(str(tmp_path), "x", gitignore=GitignoreIndex(tmp_path))
    assert should_skip_dir(str(tmp_path), ".git", gitignore=None) is True
