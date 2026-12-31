"""Directory exclusions apply only where they should (round-4 re-review FB-10).

Hidden directories, __pycache__, node_modules, site-packages, bower_components, *.egg-info and directories containing pyvenv.cfg
are skipped at any depth; build, dist, out, target, coverage, htmlcov, env and venv are skipped only at the project root level:
axios's source directory lib/env/ and subpackages named build or env inside Python packages must all be scanned.
"""
import pytest

from headrace.checkers.coverage import TestCoverageChecker
from headrace.config import ConfigManager
from headrace.dep_graph import build_dep_graph
from headrace.incremental import IncrementalScanner
from headrace.scanner import ProjectScanner, should_skip_dir, walk_source_files
from headrace.scanning import ProjectScanning

ROOT_ONLY = ["build", "dist", "out", "target", "coverage", "htmlcov", "env", "venv"]
ANYWHERE = [".hidden", "__pycache__", "node_modules", "site-packages", "bower_components", "pkg.egg-info"]


def write(path, text="x = 1\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    write(tmp_path / "myproj" / "__init__.py")
    for name in ROOT_ONLY + ["core"]:
        write(tmp_path / "myproj" / name / "__init__.py", f"def in_{name}():\n    return 1\n")
    for name in ROOT_ONLY:
        write(tmp_path / name / "generated.py")  # build artifacts and virtual environments under the root
    for name in ANYWHERE:
        write(tmp_path / "myproj" / "core" / name / "skipped.py")
    write(tmp_path / "myproj" / "core" / "localenv" / "pyvenv.cfg", "home = /usr/bin\n")
    write(tmp_path / "myproj" / "core" / "localenv" / "lib" / "site.py")
    return tmp_path


EXPECTED = sorted(["myproj/__init__.py"] + [f"myproj/{name}/__init__.py" for name in ROOT_ONLY + ["core"]])


def test_subpackages_named_like_build_dirs_are_scanned_in_every_mode(project):
    assert IncrementalScanner(project, gitignore=None).get_changed_files({".py"}) == EXPECTED  # no cache yet: everything counts as new
    assert walk_source_files(project, (".py",), gitignore=None) == EXPECTED
    assert [f["path"] for f in ProjectScanner(project, "python", gitignore=None).scan()["files"]] == EXPECTED
    scanning = ProjectScanning(project, "python", gitignore=None)
    assert [f["path"] for f in scanning.scan()["files"]] == EXPECTED
    assert [f["path"] for f in scanning.scan_parallel()["files"]] == EXPECTED
    assert "in_build" in scanning.scan()["functions"] and "in_env" in scanning.scan()["functions"]


def test_should_skip_dir_with_root(tmp_path):
    nested = tmp_path / "lib"
    for name in ROOT_ONLY + ANYWHERE:
        (tmp_path / name).mkdir()
        (nested / name).mkdir(parents=True)
    for name in ROOT_ONLY:
        assert should_skip_dir(str(tmp_path), name, root=str(tmp_path), gitignore=None) is True, name
        assert should_skip_dir(str(nested), name, root=str(tmp_path), gitignore=None) is False, name
        # Without root, keep the conservative old behavior: skip at any depth
        assert should_skip_dir(str(nested), name, gitignore=None) is True, name
    for name in ANYWHERE:
        assert should_skip_dir(str(nested), name, root=str(tmp_path), gitignore=None) is True, name
    (nested / "build" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    assert should_skip_dir(str(nested), "build", root=str(tmp_path), gitignore=None) is True


def test_root_given_in_another_spelling_is_still_the_root(tmp_path, monkeypatch):
    (tmp_path / "build").mkdir()
    monkeypatch.chdir(tmp_path)
    assert should_skip_dir(str(tmp_path), "build", root=".", gitignore=None) is True
    assert should_skip_dir(str(tmp_path) + "/", "build", root=str(tmp_path), gitignore=None) is True


def test_javascript_lib_env_directory_is_scanned(tmp_path):
    """The axios layout: lib/axios.js imports ./env/data.js"""
    write(tmp_path / "package.json", "{}")
    write(tmp_path / "lib" / "axios.js", "import { VERSION } from './env/data.js';\nexport default VERSION;\n")
    write(tmp_path / "lib" / "env" / "data.js", "export const VERSION = '1.0';\n")
    write(tmp_path / "lib" / "env" / "classes" / "FormData.js", "export default class FormData {}\n")
    paths = [f["path"] for f in ProjectScanner(tmp_path, "javascript", gitignore=None).scan()["files"]]
    assert paths == ["lib/axios.js", "lib/env/classes/FormData.js", "lib/env/data.js"]
    graph = build_dep_graph(str(tmp_path), language="javascript", gitignore=None)
    assert ("lib/axios.js", "lib/env/data.js") in {(e.source, e.target) for e in graph.edges}


def test_layer_inference_looks_inside_nested_build_like_dirs(tmp_path):
    write(tmp_path / "pkg" / "env" / "services" / "billing.py")
    write(tmp_path / "build" / "models" / "copy.py")  # build artifacts at the root take no part in inference
    layers = {layer["name"]: layer["pattern"] for layer in ConfigManager(tmp_path).infer_layers(gitignore=None)}
    assert layers == {"services": "pkg/env/services/**"}


def test_tests_under_nested_build_like_dirs_count_for_coverage(tmp_path):
    write(tmp_path / "src" / "app" / "core.py", "def run():\n    return 1\n")
    write(tmp_path / "src" / "out" / "tests" / "test_core.py", "def test_run():\n    pass\n")
    assert TestCoverageChecker(tmp_path, "python", gitignore=None).check("src/app/core.py") == []
    # Tests inside build/ at the root do not count
    write(tmp_path / "src" / "app" / "other.py", "def other():\n    return 1\n")
    write(tmp_path / "build" / "tests" / "test_other.py", "def test_other():\n    pass\n")
    assert [v.type for v in TestCoverageChecker(tmp_path, "python", gitignore=None).check("src/app/other.py")] == ["test_presence"]


# Follow-up item 8: a directory skipped only by its name (an at-root name, or an output-directory name next to a build
# file) is scanned when a project manifest sits at its top or in one of its direct child directories
MANIFESTS = ["go.mod", "Cargo.toml", "composer.json", "Build.csproj", "Package.swift", "pom.xml", "build.gradle",
             "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "CMakeLists.txt"]


@pytest.mark.parametrize("manifest", MANIFESTS)
@pytest.mark.parametrize("name", ROOT_ONLY + ["vendor"])
def test_a_root_skip_name_holding_a_manifest_directly_is_scanned(tmp_path, name, manifest):
    write(tmp_path / name / manifest, "")
    write(tmp_path / name / "tool.py")
    assert should_skip_dir(str(tmp_path), name, root=str(tmp_path), gitignore=None) is False
    assert walk_source_files(tmp_path, (".py",), gitignore=None) == [f"{name}/tool.py"]


@pytest.mark.parametrize("path", ["dist/package.json", "build/pyproject.toml", "build/setup.py",
                                  "target/package/x/Cargo.toml", "build/a/b/Build.csproj", "out/sub/deeper/go.mod",
                                  "dist/app/package.json"])
def test_a_manifest_not_listed_or_deeper_down_keeps_a_root_skip_name_skipped(tmp_path, path):
    write(tmp_path / path, "")
    name = path.split("/", 1)[0]
    write(tmp_path / name / "tool.py")
    assert should_skip_dir(str(tmp_path), name, root=str(tmp_path), gitignore=None) is True
    assert walk_source_files(tmp_path, (".py",), gitignore=None) == []


@pytest.mark.parametrize("manifest", MANIFESTS)
@pytest.mark.parametrize("name", ["build", "out", "vendor"])
def test_a_root_skip_name_holding_a_manifest_one_level_below_is_scanned(tmp_path, name, manifest):
    """The BenchmarkDotNet layout: build/BenchmarkDotNet.Build/BenchmarkDotNet.Build.csproj"""
    write(tmp_path / name / "Project.Build" / manifest, "")
    write(tmp_path / name / "Project.Build" / "tool.py")
    assert should_skip_dir(str(tmp_path), name, root=str(tmp_path), gitignore=None) is False
    assert walk_source_files(tmp_path, (".py",), gitignore=None) == [f"{name}/Project.Build/tool.py"]


def test_the_benchmarkdotnet_build_project_is_scanned(tmp_path):
    write(tmp_path / "BenchmarkDotNet.sln", "")
    write(tmp_path / "build" / "BenchmarkDotNet.Build" / "BenchmarkDotNet.Build.csproj", "<Project />\n")
    write(tmp_path / "build" / "BenchmarkDotNet.Build" / "Program.cs", "class Program { }\n")
    write(tmp_path / "build" / "BenchmarkDotNet.Build" / "bin" / "Debug" / "Gen.cs", "class Gen { }\n")
    write(tmp_path / "build" / "common.props", "")
    assert walk_source_files(tmp_path, (".cs",), gitignore=None) == ["build/BenchmarkDotNet.Build/Program.cs"]


def test_build_directory_with_a_csproj_directly_in_it_is_scanned(tmp_path):
    write(tmp_path / "App.sln", "")
    write(tmp_path / "build" / "Build.csproj", "<Project />\n")
    write(tmp_path / "build" / "Program.cs", "class Program { }\n")
    write(tmp_path / "target" / "package" / "x" / "Cargo.toml", "")
    write(tmp_path / "target" / "package" / "x" / "src" / "lib.rs", "")
    write(tmp_path / "dist" / "package.json", "{}")
    write(tmp_path / "dist" / "index.js", "")
    assert walk_source_files(tmp_path, (".cs", ".rs", ".js"), gitignore=None) == ["build/Program.cs"]


@pytest.mark.parametrize("layout, skipped", [
    ({"build/CMakeLists.txt": "", "build/CMakeCache.txt": ""}, "build"),  # a CMake build tree stays skipped
    ({"composer.json": "{}", "vendor/composer.json": "{}"}, "vendor"),  # vendor next to a vendor marker
    ({"go.mod": "", "vendor/go.mod": ""}, "vendor"),
    ({"env/go.mod": "", "env/pyvenv.cfg": ""}, "env"),  # a virtual environment
    ({".tools/go.mod": ""}, ".tools"),  # hidden
    ({"node_modules/go.mod": ""}, "node_modules"),  # an anywhere name
])
def test_the_other_skip_rules_still_win_over_a_manifest(tmp_path, layout, skipped):
    for rel, text in layout.items():
        write(tmp_path / rel, text)
    write(tmp_path / skipped / "tool.py")
    assert should_skip_dir(str(tmp_path), skipped, root=str(tmp_path), gitignore=None) is True
    assert walk_source_files(tmp_path, (".py",), gitignore=None) == []


@pytest.mark.parametrize("layout, kept", [
    ({"src/App/App.csproj": "", "src/App/bin/go.mod": ""}, "src/App/bin"),
    ({"src/mod/pom.xml": "", "src/mod/target/Cargo.toml": ""}, "src/mod/target"),
    ({"src/mod/build.gradle": "", "src/mod/build/CMakeLists.txt": ""}, "src/mod/build"),
    ({"src/pkg/composer.json": "", "src/pkg/var/cache/go.mod": ""}, "src/pkg/var/cache"),
])
def test_an_output_directory_holding_a_manifest_of_another_family_directly_is_scanned(tmp_path, layout, kept):
    for rel, text in layout.items():
        write(tmp_path / rel, text)
    write(tmp_path / kept / "tool.py")
    parent, name = kept.rsplit("/", 1)
    assert should_skip_dir(str(tmp_path / parent), name, root=str(tmp_path), gitignore=None) is False
    assert walk_source_files(tmp_path, (".py",), gitignore=None) == [f"{kept}/tool.py"]


def test_an_output_directory_with_a_manifest_only_deeper_down_stays_skipped(tmp_path):
    write(tmp_path / "src" / "App" / "App.csproj", "")
    write(tmp_path / "src" / "App" / "bin" / "x" / "y" / "go.mod", "")
    write(tmp_path / "src" / "App" / "bin" / "tool.py")
    assert walk_source_files(tmp_path, (".py",), gitignore=None) == []


def test_an_output_directory_holding_a_manifest_one_level_below_is_scanned(tmp_path):
    write(tmp_path / "src" / "App" / "App.csproj", "")
    write(tmp_path / "src" / "App" / "bin" / "tool" / "go.mod", "")
    write(tmp_path / "src" / "App" / "bin" / "tool" / "main.py")
    assert walk_source_files(tmp_path, (".py",), gitignore=None) == ["src/App/bin/tool/main.py"]


def test_a_two_directory_output_path_holding_a_manifest_one_level_below_is_scanned(tmp_path):
    """Review round 1, tdd L4b: var/cache next to a composer.json, a go.mod one level below it (the child lookup of
    the two-directory loop); two levels below stays skipped. Mutant: that loop's top-level lookup alone"""
    write(tmp_path / "src" / "pkg" / "composer.json", "")
    write(tmp_path / "src" / "pkg" / "var" / "cache" / "tool" / "go.mod", "")
    write(tmp_path / "src" / "pkg" / "var" / "cache" / "tool" / "main.py")
    assert walk_source_files(tmp_path, (".py",), gitignore=None) == ["src/pkg/var/cache/tool/main.py"]
    write(tmp_path / "src" / "pkg" / "var" / "log" / "a" / "b" / "go.mod", "")
    write(tmp_path / "src" / "pkg" / "var" / "log" / "a" / "b" / "x.py")
    assert walk_source_files(tmp_path, (".py",), gitignore=None) == ["src/pkg/var/cache/tool/main.py"]
