"""The walks honour the repository's .gitignore files (gitignore design, section 5; tests 29-34 of section 11):
ignored directories are pruned and ignored source files dropped, configuration names are kept, a manifest does not
rescue an ignored directory, every walk agrees with the switch on and off, the verdicts do not depend on the walk
order, directory mode and language detection follow the same verdicts."""
import json
import os
import random
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers.coverage import TestCoverageChecker
from headrace.cli_commands import lint_rules
from headrace.core_directory_listing import _code_files_under
from headrace.config import ConfigManager
from headrace.core import CoreChecker
from headrace.dep_graph import build_dep_graph
from headrace.gitignore import GitignoreIndex
from headrace.incremental import IncrementalScanner
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.source_walk import is_configuration_name, should_skip_dir, walk_source_files
from headrace.utils import _build_file_below, _java_sources_only, _source_file_within, detect_language


def write_tree(root: Path, files: dict) -> Path:
    """files maps project-relative paths to contents; a path ending in / is an empty directory"""
    for rel, content in files.items():
        target = root / rel
        if rel.endswith("/"):
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
    return root


# ---------- 29. walk_source_files ----------

GO_TREE = {
    "go.mod": "module example.com/a\n",
    ".gitignore": "gen/\n*.pb.go\nMakefile\ncompile_commands.json\nCargo.toml\n",
    "a.go": "package a\n",
    "x.pb.go": "package a\n",
    "gen/g.go": "package gen\n",
    "gen/.gitignore": "!keep.go\n",
    "gen/keep.go": "package gen\n",
    "Makefile": "all:\n",
    "compile_commands.json": "[]\n",
    "Cargo.toml": "[package]\n",
    "sub/.gitignore": "local.go\n",
    "sub/local.go": "package sub\n",
    "sub/ok.go": "package sub\n",
    "other/local.go": "package other\n",
}


def test_the_walk_prunes_ignored_directories_and_drops_ignored_sources(tmp_path):
    root = write_tree(tmp_path, GO_TREE)
    index = GitignoreIndex(root)
    read = []
    files = walk_source_files(root, gitignore=index, gitignore_files=read)
    assert "gen/g.go" not in files and "gen/keep.go" not in files
    assert "x.pb.go" not in files and "sub/local.go" not in files
    assert {"a.go", "sub/ok.go", "other/local.go", "go.mod"} <= set(files)
    # configuration names are kept whatever .gitignore says
    assert {"Makefile", "compile_commands.json", "Cargo.toml"} <= set(files)
    # the .gitignore of a pruned directory is not read; the signature lists the files read
    assert [entry[0] for entry in read] == [".gitignore", "sub/.gitignore"]
    assert all(len(entry) == 3 and isinstance(entry[1], int) for entry in read)


def test_gitignore_none_restores_todays_listing(tmp_path):
    root = write_tree(tmp_path, GO_TREE)
    files = walk_source_files(root, gitignore=None)
    assert {"gen/g.go", "gen/keep.go", "x.pb.go", "sub/local.go", ".gitignore"} <= set(files)


def test_the_suffix_walk_drops_ignored_sources(tmp_path):
    root = write_tree(tmp_path, GO_TREE)
    assert walk_source_files(root, (".go",), gitignore=GitignoreIndex(root)) == ["a.go", "other/local.go",
                                                                                "sub/ok.go"]


def test_configuration_names():
    for name in ("Makefile", "compile_commands.json", "Cargo.toml", "go.mod", "go.work", "pom.xml",
                 "build.gradle.kts", "settings.gradle", "composer.json", "App.csproj", "App.sln", "App.slnx",
                 "Directory.Build.props", "Package.swift", "Package@swift-5.9.swift", "Podfile", "Cartfile",
                 "CMakeLists.txt", "CMakeCache.txt", "pyvenv.cfg", "setup.py", "pyproject.toml", "package.json",
                 "tsconfig.json", "App.vcxproj"):
        assert is_configuration_name(name), name
    for name in ("a.go", "x.pb.go", "main.py", "Makefile.bak", "app.cs", "View.swift"):
        assert not is_configuration_name(name), name


def test_the_family_manifests_are_configuration_names():
    from headrace.sync import FAMILY_INDEXES
    for index in FAMILY_INDEXES.values():
        for manifest in index.manifests:
            name = manifest.replace("*", "App", 1) if manifest.startswith("*") else manifest.replace("*", "5.9")
            assert is_configuration_name(name), manifest



def test_an_ignored_xcode_project_file_is_kept_by_the_swift_family_walk(tmp_path):
    """Integration of the .gitignore and Xcode milestones: project.pbxproj is a Swift family manifest, so a walk keeps
    it whatever .gitignore says when the walk reaches its .xcodeproj directory (mutant: not a configuration name)"""
    from headrace.core import CoreChecker
    root = write_tree(tmp_path, {".gitignore": "*.pbxproj\n", "App/A.swift": "struct A {}\n",
                                 "App.xcodeproj/project.pbxproj": "{}\n"})
    assert is_configuration_name("project.pbxproj")
    assert "App.xcodeproj/project.pbxproj" in walk_source_files(root, gitignore=GitignoreIndex(root))
    assert CoreChecker(root, "swift", {}, gitignore=GitignoreIndex(root))._family_files("swift") == [
        "App.xcodeproj/project.pbxproj", "App/A.swift"]


def test_an_ignored_xcode_project_directory_stays_among_the_scoped_swift_family_files(tmp_path):
    """Integration ruling: configuration is read whatever .gitignore says, project.pbxproj included, so the targets of
    an ignored *.xcodeproj/ are read and its project file is watched in both modes; the scoped mode's family files
    list it as the full scan's signature does (mutant: the family walk alone)"""
    sys.path.insert(0, str(Path(__file__).parent))
    from _xcode_projects import target, xcode_project
    from headrace.core import CoreChecker
    from headrace.scanning import ProjectScanning
    root = write_tree(tmp_path, {".gitignore": "*.xcodeproj/\n", "App/A.swift": "struct A {}\n",
                                 "App.xcodeproj/project.pbxproj": xcode_project([target("App", ["App/A.swift"])])})
    scanning = ProjectScanning(root, "swift", gitignore=GitignoreIndex(root))
    assert scanning.project_map["swift_packages"]["files"] == {"App/A.swift": "App.xcodeproj/App"}
    assert "App.xcodeproj/project.pbxproj" in [item[0] for item in scanning._manifest_signature]
    checker = CoreChecker(root, "swift", {}, gitignore=GitignoreIndex(root))
    assert checker._family_files("swift") == ["App.xcodeproj/project.pbxproj", "App/A.swift"]
    assert "App.xcodeproj/project.pbxproj" in [item[0] for item in checker._family_signature("swift")]

# ---------- 30. a manifest does not rescue an ignored directory ----------

@pytest.mark.parametrize("manifest", ["go.mod", "Cargo.toml"])
def test_a_manifest_inside_an_ignored_directory_does_not_rescue_it(tmp_path, manifest):
    root = write_tree(tmp_path, {".gitignore": "/build\n", f"build/{manifest}": "x\n", "build/a.go": "package a\n",
                                 "build/lib.rs": "", "main.go": "package main\n"})
    assert walk_source_files(root, gitignore=None) == sorted([".gitignore", "build/a.go", f"build/{manifest}",
                                                              "build/lib.rs", "main.go"])
    assert walk_source_files(root, gitignore=GitignoreIndex(root)) == [".gitignore", "main.go"]


# ---------- 31. every walk, switch on and off ----------

PY_TREE = {
    "pyproject.toml": "[project]\nname = 'x'\n",
    ".gitignore": "build_out/\n*_pb2.py\n",
    "src/services/a.py": "def a():\n    return 1\n",
    "src/services/a_pb2.py": "X = 1\n",
    "build_out/services/b.py": "def b():\n    return 2\n",
    "build_out/tests/test_b.py": "def test_b():\n    pass\n",
    "tests/test_a.py": "def test_a():\n    pass\n",
}
ON = ["src/services/a.py", "tests/test_a.py"]
OFF = ["build_out/services/b.py", "build_out/tests/test_b.py", "src/services/a.py", "src/services/a_pb2.py",
       "tests/test_a.py"]


def _python_files(paths):
    return sorted(p for p in paths if p.endswith(".py"))


def _every_walk(root: Path, index):
    """The Python files each walk lists over the tree, by walk"""
    out = {}
    out["walk_source_files"] = _python_files(walk_source_files(root, {".py"}, gitignore=index))
    out["ProjectScanner.scan"] = _python_files(
        f["path"] for f in ProjectScanner(root, "python", gitignore=index).scan()["files"])
    scanning = ProjectScanning(root, gitignore=index)
    out["project_map (warm start)"] = _python_files(f["path"] for f in scanning.project_map["files"])
    (root / "src" / "services" / "c.py").write_text("C = 1\n", encoding="utf-8")
    out["project_map (refresh)"] = _python_files(f["path"] for f in scanning.project_map["files"]
                                                 if f["path"] != "src/services/c.py")
    (root / "src" / "services" / "c.py").unlink()
    out["scan_parallel"] = _python_files(f["path"] for f in scanning.scan_parallel()["files"])
    out["IncrementalScanner.get_changed_files"] = _python_files(
        IncrementalScanner(root, root / ".cachedir", gitignore=index).get_changed_files({".py"}))
    out["build_dep_graph"] = _python_files(node["id"] for node in
                                           build_dep_graph(str(root), gitignore=index).to_json()["nodes"])
    out["_code_files_under"] = _python_files(_code_files_under(root, root, "python", gitignore=index)[0])
    checker = CoreChecker(root, "python", {}, gitignore=index)
    out["CoreChecker._source_files"] = _python_files(checker._source_files())
    return out


def test_every_walk_agrees_with_the_switch_on_and_off(tmp_path):
    on_root = write_tree(tmp_path / "on", PY_TREE)
    off_root = write_tree(tmp_path / "off", PY_TREE)
    with_index = _every_walk(on_root, GitignoreIndex(on_root))
    without = _every_walk(off_root, None)
    assert all(files == ON for files in with_index.values()), with_index
    assert all(files == OFF for files in without.values()), without


def test_the_test_index_infer_layers_and_lint_follow_the_switch(tmp_path):
    root = write_tree(tmp_path, {**PY_TREE, "build_out/services/": "", ".headrace/rules.yaml":
                                 "exemptions:\n  - pattern: 'build_out/**'\n    reason: generated\n"})
    index = GitignoreIndex(root)
    names, _ = TestCoverageChecker(root, "python", {}, gitignore=index)._build_index()
    assert "test_a.py" in names and "test_b.py" not in names
    names, _ = TestCoverageChecker(root, "python", {}, gitignore=None)._build_index()
    assert "test_b.py" in names
    manager = ConfigManager(root, language="python")
    assert [layer["pattern"] for layer in manager.infer_layers(gitignore=index)] == ["src/services/**"]
    assert [layer["pattern"] for layer in manager.infer_layers(gitignore=None)] == [
        "build_out/services/**, src/services/**"]
    messages = [f["message"] for f in lint_rules(root)]
    assert any("build_out/**" in m and "(the files may be ignored by .gitignore)" in m for m in messages), messages


@pytest.mark.parametrize("call", [
    lambda root: walk_source_files(root),
    lambda root: should_skip_dir(str(root), "x", str(root)),
    lambda root: ProjectScanner(root, "python"),
    lambda root: ProjectScanning(root),
    lambda root: IncrementalScanner(root),
    lambda root: TestCoverageChecker(root, "python", {}),
    lambda root: CoreChecker(root, "python", {}),
    lambda root: build_dep_graph(str(root)),
    lambda root: _code_files_under(root, root, "python"),
    lambda root: detect_language(root),
    lambda root: _build_file_below(root, ("CMakeLists.txt",)),
    lambda root: _source_file_within(root, (".cc",), 3),
    lambda root: _java_sources_only(root),
    lambda root: ConfigManager(root).infer_layers(),
    lambda root: ConfigManager(root).infer_cpp_naming(),
])
def test_a_walk_without_the_keyword_raises(tmp_path, call):
    with pytest.raises(TypeError):
        call(tmp_path)


def test_should_skip_dir_with_an_index_needs_the_root(tmp_path):
    with pytest.raises(ValueError):
        should_skip_dir(str(tmp_path), "x", gitignore=GitignoreIndex(tmp_path))


# ---------- 32. verdicts independent of order ----------

def test_verdicts_do_not_depend_on_the_walk_order(tmp_path, monkeypatch):
    files = {"pyproject.toml": ""}
    chain = ""
    for depth in range(40):
        chain = f"{chain}/d{depth}" if chain else f"d{depth}"
        files[f"{chain}/.gitignore"] = f"x{depth}.py\n!x{depth - 1}.py\n"
        files[f"{chain}/x{depth}.py"] = ""
        files[f"{chain}/x{depth - 1}.py"] = ""
        files[f"{chain}/keep{depth}.py"] = ""
        files[f"side{depth}/.gitignore"] = f"y{depth}.py\n"
        files[f"side{depth}/y{depth}.py"] = ""
        files[f"side{depth}/x{depth}.py"] = ""
    root = write_tree(tmp_path, files)
    every = walk_source_files(root, {".py"}, gitignore=None)
    real_scandir = os.scandir
    rng = random.Random(7)

    class Shuffled:
        def __init__(self, path):
            self._it = real_scandir(path)
            self._entries = list(self._it)
            rng.shuffle(self._entries)

        def __enter__(self):
            return iter(self._entries)

        def __exit__(self, *exc):
            self._it.close()

        def __iter__(self):
            return iter(self._entries)

    listings = []
    for _ in range(3):
        monkeypatch.setattr(os, "scandir", Shuffled)
        listings.append(walk_source_files(root, {".py"}, gitignore=GitignoreIndex(root)))
        monkeypatch.setattr(os, "scandir", real_scandir)
    assert listings[0] == listings[1] == listings[2]
    guard = Headrace(str(root))
    listed = set(listings[0])
    for rel in every:
        assert guard.is_gitignored(rel) == (rel not in listed), rel
        assert (guard.check_file(rel).skipped_checks == ["file ignored by .gitignore"]) == (rel not in listed), rel


# ---------- 33. directory mode ----------

def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


def test_directory_mode_leaves_ignored_files_out(tmp_path, monkeypatch, capsys):
    root = write_tree(tmp_path, {**PY_TREE, "src/services/schema_pb2.py": "x = 1\n"})
    _, out = _cli(["check", ".", "--format", "json"], monkeypatch, capsys, root)
    data = json.loads(out.out)
    assert sorted(f["file"] for f in data["files"]) == ON
    assert data.get("unreadable_dirs", []) == []


def test_directory_mode_inside_an_ignored_path_reports_every_file_with_the_note(tmp_path, monkeypatch, capsys):
    root = write_tree(tmp_path, {**PY_TREE, "build_out/services/b_pb2.py": "X = 1\n"})
    _, out = _cli(["check", "build_out", "--format", "json"], monkeypatch, capsys, root)
    data = json.loads(out.out)
    files = {f["file"]: f for f in data["files"]}
    # every file below the ignored target is listed (with the hard-coded rules only), each with the note
    assert sorted(files) == ["build_out/services/b.py", "build_out/services/b_pb2.py", "build_out/tests/test_b.py"]
    assert all(f["skipped_checks"] == ["file ignored by .gitignore"] for f in files.values())
    assert data["go_ahead"] is True


def test_report_leaves_ignored_files_out(tmp_path, monkeypatch, capsys):
    root = write_tree(tmp_path, PY_TREE)
    _, out = _cli(["report", ".", "--format", "json"], monkeypatch, capsys, root)
    assert "build_out/" not in out.out and "a_pb2.py" not in out.out


# ---------- 34. detection ----------

@pytest.mark.parametrize("files, with_index, without", [
    # a .cc two levels down under an ignored directory is no source for CMakeLists.txt
    ({"CMakeLists.txt": "", ".gitignore": "gen/\n", "gen/a/x.cc": ""}, "python", "cpp"),
    # a .swift under an ignored directory does not make an Xcode project Swift
    ({"App.xcodeproj/project.pbxproj": "", ".gitignore": "Generated/\n", "Generated/a/V.swift": ""},
     "python", "swift"),
    # a root Makefile listed in .gitignore beside a .cc is still the generic marker
    ({"Makefile": "", ".gitignore": "Makefile\n", "x.cc": ""}, "cpp", "cpp"),
    # x.pb.cc matched by *.pb.cc is no source
    ({"CMakeLists.txt": "", ".gitignore": "*.pb.cc\n", "x.pb.cc": ""}, "python", "cpp"),
    # a .cc in the root matched by .gitignore is no root C++ source
    ({".gitignore": "*.cc\n", "x.cc": ""}, "python", "cpp"),
])
def test_detection_follows_the_verdicts(tmp_path, files, with_index, without):
    root = write_tree(tmp_path, files)
    assert detect_language(root, gitignore=GitignoreIndex(root)) == with_index
    assert detect_language(root, gitignore=None) == without


def test_java_sources_only_ignores_java_under_an_ignored_directory(tmp_path):
    root = write_tree(tmp_path, {"build.gradle.kts": "", ".gitignore": "gen/\nbuild.gradle.kts\n",
                                 "src/main/kotlin/A.kt": "", "gen/src/main/java/B.java": ""})
    assert _java_sources_only(root, gitignore=GitignoreIndex(root)) is False
    assert detect_language(root, gitignore=GitignoreIndex(root)) == "kotlin"
    root2 = write_tree(tmp_path / "two", {"build.gradle.kts": "", ".gitignore": "gen/\nbuild.gradle.kts\n",
                                          "src/main/java/A.java": "", "gen/src/main/kotlin/B.kt": ""})
    # the ignored build.gradle.kts is still read as a marker, and the ignored Kotlin does not count
    assert _java_sources_only(root2, gitignore=GitignoreIndex(root2)) is True
    assert detect_language(root2, gitignore=GitignoreIndex(root2)) == "java"
    assert _java_sources_only(root2, gitignore=None) is False


def test_build_files_below_an_ignored_directory_are_not_found(tmp_path):
    root = write_tree(tmp_path, {".gitignore": "vendored/\n", "vendored/App/App.csproj": ""})
    assert _build_file_below(root, ("*.csproj",), gitignore=GitignoreIndex(root)) is False
    assert _build_file_below(root, ("*.csproj",), gitignore=None) is True
