"""Layer dependencies: the layer of a Go import is the layer of the package's files (or, when the scan has none, of the
package directory itself); forbidden_packages entries match Go import paths on "/" segments, and imports under the
project's own module paths are governed by forbidden_dependencies instead.
A Go file in a layer has no layer note in skipped_checks; the documents state the Go dependency rules.

Split out of tests/test_go_dependency.py, which keeps the file-level graph, cycles, export and vendor tests."""
from pathlib import Path

from test_go_dependency import GO_MOD, _guard

import _changelog


# ---------- Layer dependencies ----------

LAYER_RULES = """layers:
  - name: cmd
    pattern: "cmd/**"
  - name: internal
    pattern: "internal/**"
  - name: pkg
    pattern: "pkg/**"
    forbidden_dependencies: [cmd]
"""

PKG_IMPORTING_CMD = (
    "package pkg\n"
    "\n"
    "import (\n"
    "\t\"fmt\"\n"
    "\t\"example.com/m/internal/foo\"\n"
    "\tapp \"example.com/m/cmd/app\"\n"
    ")\n"
    "\n"
    "func Run() { fmt.Println(foo.X, app.Y) }\n"
)

LAYERED = {
    "go.mod": GO_MOD,
    ".headrace/rules.yaml": LAYER_RULES,
    "cmd/app/app.go": "package app\n\nvar Y = 1\n",
    "internal/foo/foo.go": "package foo\n\nvar X = 1\n",
    "pkg/x.go": PKG_IMPORTING_CMD,
}

CMD_MESSAGE = "dependency from the 'pkg' layer on the 'cmd' layer is forbidden (example.com/m/cmd/app)"


def _dependency(result):
    return [(v.line, v.message) for v in result.violations if v.type == "dependency"]


def test_go_file_importing_a_forbidden_layer_is_reported(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard.check_file("pkg/x.go")) == [(6, CMD_MESSAGE)]


def test_single_import_line_is_reported_on_its_line(tmp_path):
    code = "package pkg\n\n// a comment\nimport \"example.com/m/cmd/app\"\n"
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard.check_new_code("pkg/y.go", code)) == [(4, CMD_MESSAGE)]


def test_imports_of_allowed_layers_and_external_packages_are_not_reported(tmp_path):
    code = "package pkg\n\nimport (\n\t\"fmt\"\n\t\"example.com/m/internal/foo\"\n\t\"github.com/x/cmd\"\n)\n"
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard.check_new_code("pkg/y.go", code)) == []


def test_without_scan_results_the_candidate_directory_is_classified(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    result = guard._checker.check_new_code("pkg/y.go", PKG_IMPORTING_CMD, {})
    assert _dependency(result) == [(6, CMD_MESSAGE)]


def test_dependency_checker_on_its_own_takes_go_modules(tmp_path):
    from headrace.checker import DependencyChecker
    layers = [{"name": "cmd", "pattern": "cmd/**"}, {"name": "pkg", "pattern": "pkg/**",
                                                     "forbidden_dependencies": ["cmd"]}]
    for modules in ({"": "example.com/m"}, lambda: {"": "example.com/m"}):
        checker = DependencyChecker(layers, "go", go_modules=modules)
        violations = checker.check("pkg/x.go", PKG_IMPORTING_CMD, {})
        assert [(v.line, v.message) for v in violations] == [(6, CMD_MESSAGE)]
    assert DependencyChecker(layers, "go").check("pkg/x.go", PKG_IMPORTING_CMD, {}) == []


def test_import_of_a_directory_the_scan_did_not_see_is_classified_by_its_path(tmp_path):
    files = {k: v for k, v in LAYERED.items() if not k.startswith("cmd/")}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("pkg/x.go")) == [(6, CMD_MESSAGE)]


def test_nested_module_import_is_classified_through_its_module(tmp_path):
    """The nested module is declared by a local replace of the root module (design section 6: an undeclared nested
    module the importer does not see is external, see the test below)"""
    files = {**LAYERED, "cmd/go.mod": "module example.com/tools\n", "cmd/gen/gen.go": "package gen\n",
             "pkg/z.go": "package pkg\n\nimport \"example.com/tools/gen\"\n"}
    files["go.mod"] = files["go.mod"] + "\nreplace example.com/tools => ./cmd\n"
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("pkg/z.go")) == [
        (3, "dependency from the 'pkg' layer on the 'cmd' layer is forbidden (example.com/tools/gen)")]


def test_an_undeclared_nested_module_is_external_to_its_parent(tmp_path):
    files = {**LAYERED, "cmd/go.mod": "module example.com/tools\n", "cmd/gen/gen.go": "package gen\n",
             "pkg/z.go": "package pkg\n\nimport \"example.com/tools/gen\"\n"}
    assert _dependency(_guard(tmp_path, files).check_file("pkg/z.go")) == []


FILE_LAYER_RULES = """layers:
  - name: cmd
    pattern: "cmd/app/b.go"
  - name: pkg
    pattern: "pkg/**"
    forbidden_dependencies: [cmd]
"""
IMPORTS_APP = "package pkg\n\nimport \"example.com/m/cmd/app\"\n\nvar Z = app.X\n"


def test_the_first_package_file_that_belongs_to_a_layer_decides(tmp_path):
    """a.go matches no layer and b.go the forbidden one: the package is in the cmd layer (the first non-test .go
    file of the package, in path order, that belongs to a layer)"""
    files = {"go.mod": GO_MOD, ".headrace/rules.yaml": FILE_LAYER_RULES, "cmd/app/a.go": "package app\n\nvar X = 1\n",
             "cmd/app/b.go": "package app\n\nvar Y = 1\n", "pkg/x.go": IMPORTS_APP}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("pkg/x.go")) == [(3, CMD_MESSAGE)]
    assert guard.dep_checker.layer_of_import("pkg/x.go", "example.com/m/cmd/app", guard.project_map) == "cmd"


def test_a_package_whose_only_file_in_a_layer_is_a_test_file_is_in_no_layer(tmp_path):
    rules = FILE_LAYER_RULES.replace("cmd/app/b.go", "cmd/app/b_test.go")
    files = {"go.mod": GO_MOD, ".headrace/rules.yaml": rules, "cmd/app/a.go": "package app\n\nvar X = 1\n",
             "cmd/app/b_test.go": "package app\n", "pkg/x.go": IMPORTS_APP}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("pkg/x.go")) == []
    assert guard.dep_checker.layer_of_import("pkg/x.go", "example.com/m/cmd/app", guard.project_map) == "unknown"


def test_a_package_with_files_is_not_classified_by_its_directory(tmp_path):
    """cmd/* matches the directory cmd/app but not the file cmd/app/a.go: with the file in the project, the package is
    in no layer; the directory itself is classified only when the project holds no file of the package"""
    rules = FILE_LAYER_RULES.replace("cmd/app/b.go", "cmd/*")
    files = {"go.mod": GO_MOD, ".headrace/rules.yaml": rules, "cmd/app/a.go": "package app\n\nvar X = 1\n",
             "pkg/x.go": IMPORTS_APP}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("pkg/x.go")) == []
    without_files = _guard(tmp_path / "empty", {k: v for k, v in files.items() if not k.startswith("cmd/")})
    assert _dependency(without_files.check_file("pkg/x.go")) == [(3, CMD_MESSAGE)]


def test_layer_of_import_and_layer_cycles_for_go(tmp_path):
    files = {**LAYERED, "cmd/app/app.go": "package app\n\nimport \"example.com/m/pkg\"\n\nvar Y = 1\n"}
    guard = _guard(tmp_path, files)
    checker = guard.dep_checker
    assert checker.layer_of_import("pkg/x.go", "example.com/m/cmd/app", guard.project_map) == "cmd"
    assert checker.layer_of_import("pkg/x.go", "fmt", guard.project_map) == "unknown"
    assert ("cmd", "pkg") in checker.layer_edges(guard.project_map)
    assert guard.get_dependency_report()["layer_cycles"] == [["cmd", "pkg"]]


def test_check_dependency_tool_accepts_a_go_import_path(tmp_path):
    from headrace.tools import get_all_tools
    guard = _guard(tmp_path, LAYERED)
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    result = tool.execute_tool(guard, {"source": "pkg/x.go", "target": "example.com/m/cmd/app"})
    assert result["target_layer"] == "cmd" and result["is_forbidden"] is True
    result = tool.execute_tool(guard, {"source": "pkg/x.go", "target": "cmd/app/app.go"})
    assert result["target_layer"] == "cmd" and result["is_forbidden"] is True


# ---------- Forbidden packages ----------

PACKAGE_RULES = LAYER_RULES.replace(
    "    forbidden_dependencies: [cmd]\n",
    "    forbidden_dependencies: [cmd]\n    forbidden_packages: [github.com/sirupsen/logrus]\n",
) + "forbidden_packages: [os/exec, unsafe, fmt, example.com/m]\n"

PACKAGE_CODE = (
    "package pkg\n"
    "\n"
    "import (\n"
    "\t\"os/exec\"\n"
    "\t\"unsafe\"\n"
    "\t\"github.com/sirupsen/logrus/hooks\"\n"
    "\t\"github.com/sirupsen/logrus2\"\n"
    "\t\"example.com/m/internal/foo\"\n"
    "\t\"os\"\n"
    ")\n"
    "\n"
    "import \"fmt\"\n"
)


def test_forbidden_packages_match_go_import_paths_on_slash_segments(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES, "pkg/y.go": PACKAGE_CODE}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("pkg/y.go")) == [
        (4, "no file may import the package 'os/exec' (imported as 'os/exec')"),
        (5, "no file may import the package 'unsafe' (imported as 'unsafe')"),
        (6, "layer 'pkg' must not import the package 'github.com/sirupsen/logrus' "
            "(imported as 'github.com/sirupsen/logrus/hooks')"),
        (12, "no file may import the package 'fmt' (imported as 'fmt')"),
    ]


def test_project_imports_are_not_forbidden_packages(tmp_path):
    """example.com/m is the module path of the project itself: its imports are governed by forbidden_dependencies"""
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES,
             "pkg/y.go": "package pkg\n\nimport \"example.com/m/internal/foo\"\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("pkg/y.go")) == []
    assert _dependency(guard._checker.check_new_code("pkg/y.go", "package pkg\n\nimport \"example.com/m/pkg/sub\"\n",
                                                    {})) == []


def test_top_level_forbidden_packages_apply_to_go_files_in_no_layer(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES, "tools/t.go": "package tools\n\nimport \"unsafe\"\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("tools/t.go")) == [
        (3, "no file may import the package 'unsafe' (imported as 'unsafe')")]


# ---------- skipped_checks ----------

LAYER_NOTES = ("layer dependencies (not checked for go)", "layer dependencies (no layers configured)",
               "layer dependencies (the file matches no layer)")


def _layer_notes(result):
    return [note for note in result.skipped_checks if note.startswith("layer dependencies")]


def test_go_file_in_a_layer_has_no_layer_note(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _layer_notes(guard.check_file("pkg/x.go")) == []
    assert _layer_notes(guard.check_new_code("pkg/y.go", "package pkg\n")) == []


def test_go_file_without_layers_has_the_no_layers_note(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": "naming: {}\n"}
    guard = _guard(tmp_path, files)
    assert _layer_notes(guard.check_file("pkg/x.go")) == ["layer dependencies (no layers configured)"]


def test_go_file_in_no_layer_has_the_no_match_note(tmp_path):
    files = {**LAYERED, "tools/t.go": "package tools\n"}
    guard = _guard(tmp_path, files)
    assert _layer_notes(guard.check_file("tools/t.go")) == ["layer dependencies (the file matches no layer)"]


# ---------- Documents ----------

ROOT = Path(__file__).resolve().parents[1]


def _doc(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _doc_section(text: str, heading: str) -> str:
    import re
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _feature_row(name: str) -> list:
    row = next(line for line in _doc("docs/GUIDE.md").splitlines() if line.startswith(f"| {name} |"))
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def test_config_layers_section_covers_go():
    block = _doc_section(_doc("CONFIG.md"), "## 2. Layers (`layers`)")
    assert "The layer dependency check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    target = _doc_section(block, "### Determining the target layer")
    assert "`go.mod`" in target and "nested module" in target
    assert "every non-test `.go` file" in target
    assert CMD_MESSAGE in target
    packages = _doc_section(block, "### Forbidden packages")
    assert "applies to every Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R file" in packages
    assert "- Go: " in packages and "`github.com/sirupsen/logrus/hooks`" in packages
    assert "`forbidden_dependencies`" in packages


def test_readme_features_and_known_limitations_cover_go_dependencies():
    assert _feature_row("Layer dependencies")[-1] == "Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R"
    assert _feature_row("Circular dependencies")[-1] == "Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R"
    readme = _doc("docs/GUIDE.md")
    recognition = next(line for line in readme.splitlines()
                       if line.startswith("- **Recognition of dependencies between files**"))
    assert "`go.mod`" in recognition and "every non-test `.go` file" in recognition
    scope = next(line for line in readme.splitlines() if line.startswith("- **Scan scope**"))
    assert "`venv`, and `vendor` are skipped only at the project root level" in scope
    assert "`vendor` directory next to a `go.mod`" in scope


def test_api_documents_go_modules_and_resolve_targets():
    api = _doc("docs/API.md")
    assert '"go_modules": {"": "example.com/m"}' in _doc_section(api, "### Scanning and analysis")
    resolver = _doc_section(api, "### ImportResolver")
    assert "go_modules=" in resolver and "resolver.resolve_targets(" in resolver
    assert "find_go_modules" in resolver and "go_package_dir" in resolver
    assert "go_modules" in _doc_section(api, "## Checkers")


def test_changelog_unreleased_records_go_layer_dependencies():
    unreleased = _changelog.since("internal 0.1.1")
    entry = next(line for line in unreleased.splitlines() if line.startswith("- Go layer dependencies"))
    assert "`go.mod`" in entry and "`forbidden_packages`" in entry and "`resolve_targets`" in entry
    assert "`vendor`" in unreleased and "nested module" in entry and "next to its `go.mod`" in entry
