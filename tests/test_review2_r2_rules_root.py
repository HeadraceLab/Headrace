"""Round-2 residual fix R2R-5: the CLI determines the project root from the nearest marker, so a distant ancestor that
happens to have .headrace/rules.yaml does not turn a whole large directory tree into the project. Without any marker, a
directory argument is its own root, even below the current directory, so the siblings of the current directory never
join the scan; a file argument inside the current directory uses the current directory, and outside it its own
directory (see test_cli_root_fallback.py)."""
import json
import sys
from pathlib import Path

import pytest

from headrace import cli
from headrace.cli_commands import (FAMILY_ROOT_MARKERS, ROOT_MARKERS, _find_project_root, _has_family_marker,
                                  _has_strong_marker)


def _has_root_marker(directory: Path) -> bool:
    """Whether the directory holds a marker of any tier"""
    return _has_strong_marker(directory) or _has_family_marker(directory)

MARKERS = [".headrace/rules.yaml", ".headrace/enforcement.json", ".git", "pyproject.toml", "setup.cfg",
           "setup.py", "package.json"]
# Follow-up item 14: the build files of the other language families, a third tier consulted only when no marker of
# MARKERS lies on the way up, the outermost directory holding one winning
FAMILY_MARKERS = ["Package.swift", "go.mod", "Cargo.toml", "composer.json", "*.csproj", "*.sln", "*.slnx", "pom.xml",
                  "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "CMakeLists.txt",
                  # Addendum 6, ruling 5: the R markers of the detection (source_walk.R_MARKER_FILES); NAMESPACE and
                  # .Rbuildignore are not roots on their own
                  "DESCRIPTION", "renv.lock", "*.Rproj", "_targets.R"]
# Parent project's rules: a missing test is an error (only info when the subproject uses the default rules)
PARENT_RULES = """test_presence:
  severity: error
"""


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out


def _mark(directory: Path, marker: str):
    path = directory / marker.replace("*", "App")
    path.parent.mkdir(parents=True, exist_ok=True)
    if marker == ".git":
        path.mkdir()
    elif marker.endswith(".yaml"):
        path.write_text(PARENT_RULES, encoding="utf-8")
    elif marker.endswith(".json"):
        path.write_text("{}", encoding="utf-8")
    else:
        path.write_text("", encoding="utf-8")


def _has_marker_above(path: Path) -> bool:
    return any(_has_root_marker(d) for d in Path(path).resolve().parents)


def _nested(tmp_path: Path, child_marker: str):
    parent = tmp_path / "parent"
    (parent / "big").mkdir(parents=True)
    _mark(parent, ".headrace/rules.yaml")
    for i in range(3):
        (parent / "big" / f"other_{i}.py").write_text(f"def other_{i}():\n    return {i}\n", encoding="utf-8")
    child = parent / "work" / "child"
    (child / "pkg").mkdir(parents=True)
    _mark(child, child_marker)
    (child / "pkg" / "mod.py").write_text("import os\n\ndef fine():\n    return os.sep\n", encoding="utf-8")
    return parent, child


def test_root_markers_cover_common_project_files():
    assert set(ROOT_MARKERS) == set(MARKERS)
    assert set(FAMILY_ROOT_MARKERS) == set(FAMILY_MARKERS)


@pytest.mark.parametrize("marker", MARKERS)
def test_nearest_marker_wins_for_directories_and_files(tmp_path, marker):
    parent, child = _nested(tmp_path, marker)
    assert _find_project_root(child) == child.resolve()
    assert _find_project_root(child / "pkg") == child.resolve()
    assert _find_project_root(child / "pkg" / "mod.py") == child.resolve()
    # The parent project's own directories still belong to the parent project
    assert _find_project_root(parent / "big") == parent.resolve()


def test_cache_only_headrace_dir_is_still_not_a_marker(tmp_path):
    parent, child = _nested(tmp_path, "pyproject.toml")
    (child / "pkg" / ".headrace" / "cache").mkdir(parents=True)
    assert _find_project_root(child / "pkg") == child.resolve()


def test_directory_without_any_marker_is_its_own_root(tmp_path, monkeypatch):
    target = tmp_path / "plain" / "sub"
    target.mkdir(parents=True)
    if _has_marker_above(target):
        pytest.skip("an ancestor of the temporary directory has a project marker")
    # Even when the current directory is above the target, the root does not fall back to the current directory
    monkeypatch.chdir(tmp_path)
    assert _find_project_root(target) == target.resolve()
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    monkeypatch.chdir(outside)
    assert _find_project_root(target) == target.resolve()


@pytest.mark.parametrize("argv", [["check", "app", "--format", "json"], ["report", "app", "--format", "json"]])
def test_directory_argument_does_not_pull_in_the_siblings_of_the_current_directory(tmp_path, monkeypatch, capsys,
                                                                                    argv):
    workspace = tmp_path / "workspace"
    (workspace / "app").mkdir(parents=True)
    (workspace / "sibling").mkdir()
    if _has_marker_above(workspace / "app"):
        pytest.skip("an ancestor of the temporary directory has a project marker")
    (workspace / "app" / "mod.py").write_text("def fine():\n    return 1\n", encoding="utf-8")
    # A function of the same name in a sibling directory: a duplicate if the sibling were part of the scan
    (workspace / "sibling" / "other.py").write_text("def fine():\n    return 2\n", encoding="utf-8")
    code, out = run(argv, monkeypatch, capsys, workspace)
    data = json.loads(out)
    assert [f["file"] for f in data["files"]] == ["mod.py"]
    assert not any(v["type"] == "duplication" for v in data["violations"])
    if argv[0] == "report":
        assert data["summary"]["total_files"] == 1
    assert not (workspace / ".headrace").exists()


def test_file_without_any_marker_keeps_the_current_directory_fallback(tmp_path, monkeypatch):
    (tmp_path / "pkg").mkdir()
    target = tmp_path / "pkg" / "m.py"
    target.write_text("x = 1\n", encoding="utf-8")
    if _has_marker_above(target):
        pytest.skip("an ancestor of the temporary directory has a project marker")
    monkeypatch.chdir(tmp_path)
    assert _find_project_root(target) == tmp_path.resolve()
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    monkeypatch.chdir(outside)
    assert _find_project_root(target) == (tmp_path / "pkg").resolve()


@pytest.mark.parametrize("command", ["report", "check"])
def test_nested_project_does_not_adopt_the_parent_rules(tmp_path, monkeypatch, capsys, command):
    parent, child = _nested(tmp_path, "pyproject.toml")
    code, out = run([command, ".", "--format", "json"], monkeypatch, capsys, child)
    data = json.loads(out)
    files = sorted(f["file"] for f in data["files"])
    assert files == ["pkg/mod.py"]
    assert not any(v["severity"] == "error" for v in data["violations"])
    assert code == 0
    if command == "report":
        assert data["summary"]["total_files"] == 1
    assert not (parent / ".headrace" / "cache").exists()



def _plain(tmp_path: Path) -> Path:
    if _has_marker_above(tmp_path):
        pytest.skip("an ancestor of the temporary directory has a project marker")
    return tmp_path


@pytest.mark.parametrize("marker", FAMILY_MARKERS)
def test_a_family_build_file_is_a_root_without_other_markers(tmp_path, marker):
    """Follow-up item 14 (tier 3): with no marker of the first two tiers on the way up, a family build file marks
    the root (mutant: tier 3 left out)"""
    root = _plain(tmp_path) / "proj"
    (root / "src" / "deep").mkdir(parents=True)
    _mark(root, marker)
    assert _find_project_root(root / "src" / "deep") == root.resolve()
    assert _find_project_root(root / "src" / "deep" / "x.py") == root.resolve()


@pytest.mark.parametrize("marker", FAMILY_MARKERS)
@pytest.mark.parametrize("strong", [".git", "pyproject.toml", ".headrace/rules.yaml"])
def test_a_marker_of_the_first_tiers_anywhere_above_wins_over_a_nearer_build_file(tmp_path, marker, strong):
    """Follow-up item 14: a nearer family build file never hides a .git (or another marker of the first two tiers)
    further up, so every clone with a .git roots where it did (mutant: one tier, the nearest marker winning)"""
    root = _plain(tmp_path) / "repo"
    module = root / "crates" / "core"
    (module / "src").mkdir(parents=True)
    _mark(root, strong)
    _mark(module, marker)
    assert _find_project_root(module / "src") == root.resolve()


def test_the_outermost_build_file_wins_within_the_third_tier(tmp_path):
    """Follow-up item 14: a nested CMakeLists.txt, crate Cargo.toml or module pom.xml does not split the project
    (mutant: the nearest build file wins)"""
    root = _plain(tmp_path) / "ws"
    nested = root / "a" / "b" / "c"
    nested.mkdir(parents=True)
    _mark(root, "Cargo.toml")
    _mark(root / "a", "CMakeLists.txt")
    _mark(root / "a" / "b", "pom.xml")
    assert _find_project_root(nested) == root.resolve()
    assert _find_project_root(root / "a" / "b") == root.resolve()


def test_copies_without_git_of_swift_argument_parser_and_abseil(tmp_path):
    """Follow-up item 14: the shapes of the two real repositories, without .git: swift-argument-parser has a
    CMakeLists.txt in each source directory and Package.swift at the top; abseil a CMakeLists.txt in every
    directory"""
    base = _plain(tmp_path)
    parser = base / "swift-argument-parser"
    parsing = parser / "Sources" / "ArgumentParser" / "Parsing"
    parsing.mkdir(parents=True)
    for directory in (parser, parser / "Sources", parser / "Sources" / "ArgumentParser"):
        _mark(directory, "CMakeLists.txt")
    _mark(parser, "Package.swift")
    (parsing / "ArgumentDecoder.swift").write_text("struct D {}\n", encoding="utf-8")
    assert _find_project_root(parsing / "ArgumentDecoder.swift") == parser.resolve()
    assert _find_project_root(parser / "Sources" / "ArgumentParser") == parser.resolve()
    abseil = base / "abseil-cpp"
    strings = abseil / "absl" / "strings"
    strings.mkdir(parents=True)
    for directory in (abseil, abseil / "absl", strings):
        _mark(directory, "CMakeLists.txt")
    assert _find_project_root(strings / "str_cat.cc") == abseil.resolve()

def test_a_swift_package_without_git_is_found_from_inside_its_sources(tmp_path, monkeypatch, capsys):
    package = tmp_path / "Pkg"
    sources = package / "Sources" / "A"
    sources.mkdir(parents=True)
    if _has_marker_above(package):
        pytest.skip("an ancestor of the temporary directory has a project marker")
    (package / "Package.swift").write_text("// swift-tools-version:5.9\nimport PackageDescription\n", encoding="utf-8")
    (sources / "A.swift").write_text("public func a() -> Int { 1 }\n", encoding="utf-8")
    assert _find_project_root(sources / "A.swift") == package.resolve()
    monkeypatch.chdir(sources)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "A.swift", "--format", "json"])
    cli.main()
    assert "note: no project marker found" not in capsys.readouterr().err


def test_the_r_root_markers_are_the_r_markers_of_the_detection():
    """Addendum 6, ruling 5: the R manifests that mark an R project in the detection are the R root markers, and the
    two that never mark a project alone are not (mutant: FAMILY_ROOT_MARKERS without the R markers)"""
    from headrace.source_walk import R_BUILD_IGNORE, R_MARKER_FILES, R_NAMESPACE
    assert set(R_MARKER_FILES) <= set(FAMILY_ROOT_MARKERS)
    assert R_NAMESPACE not in FAMILY_ROOT_MARKERS and R_BUILD_IGNORE not in FAMILY_ROOT_MARKERS


def test_an_r_package_without_git_is_found_from_inside_its_r_directory(tmp_path, monkeypatch, capsys):
    """Addendum 6, ruling 5: `headrace check R/clean.R` run inside an R package without .git roots at the package's
    DESCRIPTION, with no fallback note (mutant: FAMILY_ROOT_MARKERS without the R markers, so the root falls back to
    the current directory R/ with the note)"""
    package = tmp_path / "pkg"
    sources = package / "R"
    sources.mkdir(parents=True)
    if _has_marker_above(package):
        pytest.skip("an ancestor of the temporary directory has a project marker")
    (package / "DESCRIPTION").write_text("Package: pkg\nVersion: 0.1.0\n", encoding="utf-8")
    (sources / "clean.R").write_text("clean_data <- function(x) {\n  x\n}\n", encoding="utf-8")
    assert _find_project_root(sources / "clean.R") == package.resolve()
    monkeypatch.chdir(sources)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "clean.R", "--format", "json"])
    cli.main()
    assert "note: no project marker found" not in capsys.readouterr().err


def test_the_readme_and_the_changelog_name_the_r_root_markers():
    """Addendum 6, ruling 5: the GUIDE's project root list and the CHANGELOG name the R markers (mutant: the
    GUIDE sentence without them)"""
    docs = Path(__file__).resolve().parents[1]
    readme = (docs / "docs/GUIDE.md").read_text(encoding="utf-8")
    root = next(line for line in readme.splitlines() if line.startswith("- **Project root**:"))
    assert ("`CMakeLists.txt`, or an R project file (`DESCRIPTION`, `renv.lock`, `_targets.R`, or a `*.Rproj` file), so "
            "a nested build file") in root
    changelog = (docs / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert ("- Project root of the CLI for R projects: when no `.headrace/rules.yaml`, `.headrace/enforcement.json`, `.git`, "
            "`pyproject.toml`, `setup.cfg`, `setup.py`, or `package.json` lies on the way up, a `DESCRIPTION`, "
            "`renv.lock`, `_targets.R`, or `*.Rproj` file marks the root") in changelog


@pytest.mark.parametrize("name", ["App.csproj", "App.sln", "App.slnx", "App.Rproj"])
def test_a_glob_marker_matches_a_file_only(tmp_path, name):
    (tmp_path / "file").mkdir()
    (tmp_path / "file" / name).write_text("", encoding="utf-8")
    (tmp_path / "dir" / name).mkdir(parents=True)
    assert _has_root_marker(tmp_path / "file")
    assert not _has_root_marker(tmp_path / "dir")


def test_glob_markers_take_one_directory_listing_per_ancestor(tmp_path, monkeypatch):
    import headrace.cli_commands as commands
    deep = tmp_path.joinpath(*[f"d{i}" for i in range(6)])
    deep.mkdir(parents=True)
    calls = []
    real = commands.os.scandir

    def counting(path):
        calls.append(str(path))
        return real(path)

    monkeypatch.setattr(commands.os, "scandir", counting)
    _find_project_root(deep)
    assert len(calls) == len(set(calls))
    assert len(calls) <= len(deep.resolve().parents) + 1
