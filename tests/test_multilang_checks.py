"""The checks of a multi-language repository (design item 24, cluster C2, section 7): checkers stay keyed by language,
and every site that labels a file uses the set predicate; the project-wide dependency checker decides the scoped and
own indexes per family of the importer.

Design tests 21 (scoped TS-primary with Rust; the C++ dangerous-call definitions), 22 (Go layer edges in a TS-primary
map; mixed cycles), 23 (check_file on .go), 25 (the outside notes), 26 (duplicates with the sub-project suffix; Rust
workspaces apart), 27 (test_presence.patterns per family), 30 (the dependency report keys with several languages),
31 (characterisation pin: the configured naming rules apply to the primary family only) and 33 (build_dep_graph
detects the set).
"""
from pathlib import Path


from headrace import Headrace
from headrace.dep_graph import build_dep_graph


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


TS_ROOT = {"package.json": "{}\n", "tsconfig.json": "{}\n", "web/a.ts": "export const a = 1\n"}


def _messages(result, kind):
    return [v.message for v in result.violations if v.type == kind]


# ---------- 21. Scoped TS-primary with Rust; the C++ dangerous-call definitions ----------

RUST_LAYERS = {
    "crate/Cargo.toml": '[package]\nname = "c"\nversion = "0.1.0"\n',
    "crate/src/lib.rs": "pub mod core;\npub mod ui;\n",
    "crate/src/core.rs": "pub fn helper() -> u32 { 1 }\n",
    "crate/src/ui.rs": "use crate::core::helper;\n\npub fn show() -> u32 { helper() }\n",
}
RUST_RULES = """layers:
  - name: core
    pattern: "crate/src/core.rs"
  - name: ui
    pattern: "crate/src/ui.rs"
    forbidden_dependencies: [core]
test_presence:
  enabled: false
"""


def _rust_project(tmp_path, scope=None):
    rules = RUST_RULES + (f"scope: {scope}\n" if scope else "")
    return Headrace(str(_write(tmp_path, dict(TS_ROOT, **RUST_LAYERS, **{".headrace/rules.yaml": rules}))))


def test_a_rust_file_of_a_typescript_project_is_checked_against_the_layers(tmp_path):
    guard = _rust_project(tmp_path)
    assert guard.languages == ("typescript", "rust")
    assert _messages(guard.check_file("crate/src/ui.rs"), "dependency") == [
        "dependency from the 'ui' layer on the 'core' layer is forbidden (crate::core::helper)"]
    assert guard.dep_checker.layer_edges(guard.project_map) == [("ui", "core")]


def test_a_scoped_rust_file_resolves_as_in_the_full_scan(tmp_path):
    full = _rust_project(tmp_path / "full")
    scoped = _rust_project(tmp_path / "scoped", scope='["crate/src/ui.rs", "web/**"]')
    assert [entry["path"] for entry in scoped.project_map["files"]] == ["crate/src/ui.rs", "web/a.ts"]
    assert _messages(scoped.check_file("crate/src/ui.rs"), "dependency") == \
        _messages(full.check_file("crate/src/ui.rs"), "dependency") != []
    # The project-wide checker of the TypeScript primary builds the Rust index from every Rust file on disk
    assert scoped.dep_checker.layer_edges(scoped.project_map) == [("ui", "core")]
    assert scoped.dep_checker.layer_of_import("crate/src/ui.rs", "crate::core::helper", scoped.project_map) == "core"


def test_the_cpp_disk_definitions_are_built_when_cpp_is_in_the_set(tmp_path):
    files = dict(TS_ROOT, **{"native/CMakeLists.txt": "project(n)\n", "native/a.cpp": "int main() { return 0; }\n",
                             ".headrace/rules.yaml": 'scope: ["native/**"]\n'})
    guard = Headrace(str(_write(tmp_path, files)))
    assert guard.languages == ("typescript", "cpp")
    assert guard._checker.pattern_checker.cpp_disk_definitions is not None
    assert Headrace(str(tmp_path), language="typescript")._checker.pattern_checker.cpp_disk_definitions is None


def test_the_project_checker_labels_each_importer_by_the_set(tmp_path):
    files = dict(TS_ROOT, **{"native/CMakeLists.txt": "project(n)\n",
                             "native/a.cpp": "#include <boost/asio.hpp>\nint main() { return 0; }\n",
                             ".headrace/rules.yaml": "forbidden_packages: [boost]\n"})
    guard = Headrace(str(_write(tmp_path, files)))
    found = guard.dep_checker.forbidden_package("native/a.cpp", "<boost/asio.hpp>", guard.project_map)
    assert found is not None and found.message == guard.checker_for("native/a.cpp").forbidden_package(
        "native/a.cpp", "<boost/asio.hpp>", guard.project_map).message
    assert "boost" in found.message


# ---------- 22. Go layer edges in a TS-primary map; mixed cycles ----------

GO_CYCLE = {
    "svc/go.mod": "module example.com/svc\n",
    "svc/api/api.go": 'package api\n\nimport "example.com/svc/db"\n\nvar A = db.D\n',
    "svc/db/db.go": 'package db\n\nimport "example.com/svc/api"\n\nvar D = api.A\n',
    "web/x.ts": 'import { y } from "./y"\nexport const x = y\n',
    "web/y.ts": 'import { x } from "./x"\nexport const y = x\n',
}
CYCLE_RULES = """layers:
  - name: api
    pattern: "svc/api/**"
  - name: db
    pattern: "svc/db/**"
  - name: wx
    pattern: "web/x.ts"
  - name: wy
    pattern: "web/y.ts"
"""


def test_go_layer_edges_and_cycles_in_a_typescript_primary_map(tmp_path):
    files = dict(TS_ROOT, **GO_CYCLE, **{".headrace/rules.yaml": CYCLE_RULES})
    guard = Headrace(str(_write(tmp_path, files)))
    assert guard.languages == ("typescript", "go")
    checker = guard.dep_checker
    assert checker.layer_edges(guard.project_map) == [("api", "db"), ("db", "api"), ("wx", "wy"), ("wy", "wx")]
    cycles = sorted(sorted(cycle) for cycle in checker.detect_cycles(guard.project_map))
    assert cycles == [["api", "db"], ["wx", "wy"]]
    report = guard.get_dependency_report()
    assert sorted(sorted(cycle) for cycle in report["layer_cycles"]) == [["api", "db"], ["wx", "wy"]]
    assert ["svc/api/api.go", "svc/db/db.go"] in [sorted(cycle) for cycle in report["file_cycles"]]


def test_a_go_layer_violation_in_a_typescript_project(tmp_path):
    rules = CYCLE_RULES.replace('pattern: "svc/db/**"', 'pattern: "svc/db/**"\n    forbidden_dependencies: [api]')
    guard = Headrace(str(_write(tmp_path, dict(TS_ROOT, **GO_CYCLE, **{".headrace/rules.yaml": rules}))))
    assert _messages(guard.check_file("svc/db/db.go"), "dependency") == [
        "dependency from the 'db' layer on the 'api' layer is forbidden (example.com/svc/api)"]
    assert guard.checker_for("svc/db/db.go").language == "go"
    assert guard.checker_for("web/x.ts") is guard.dep_checker


# ---------- 23. check_file on .go ----------

def test_check_file_on_a_go_file_of_a_typescript_project(tmp_path):
    files = dict(TS_ROOT, **{"svc/go.mod": "module example.com/svc\n",
                             "svc/tool.go": "package svc\n\nfunc Bad_Name() {}\n"})
    guard = Headrace(str(_write(tmp_path, files)))
    result = guard.check_file("svc/tool.go")
    assert not [note for note in result.skipped_checks if note.startswith("all checks")]
    assert _messages(result, "naming")
    assert guard.skipped_checks("svc/tool.go", "package svc\n\nfunc Bad_Name() {}\n") == result.skipped_checks


# ---------- 25. The outside notes ----------

def test_the_note_names_every_project_language(tmp_path):
    files = dict(TS_ROOT, **{"crate/lib.rs": "fn f() {}\n", "app/Main.java": "class Main {}\n"})
    guard = Headrace(str(_write(tmp_path, files)), language="typescript,go")
    assert guard.check_file("crate/lib.rs").skipped_checks == [
        "all checks (the project languages are typescript and go; set --language typescript,go,rust to check Rust "
        "files)"]
    three = Headrace(str(tmp_path), language="typescript,go,php")
    assert three.skipped_checks("app/Main.java", "class Main {}\n") == [
        "all checks (the project languages are typescript, go and php; set --language typescript,go,php,java to "
        "check Java and Kotlin files)"]


def test_the_note_of_one_language_is_today_s(tmp_path):
    guard = Headrace(str(_write(tmp_path, dict(TS_ROOT, **{"crate/lib.rs": "fn f() {}\n"}))))
    assert guard.check_file("crate/lib.rs").skipped_checks == [
        "all checks (the project language is typescript; set --language rust to check Rust files)"]


# ---------- 26. Duplicates with the sub-project suffix; Rust workspaces apart ----------

GO_TWINS = {
    "pkg/a/go.mod": "module example.com/a\n",
    "pkg/a/config.go": "package a\n\nfunc Load() int { return 1 }\n",
    "pkg/a/sub/other.go": "package sub\n\nfunc Load() int { return 2 }\n",
    "pkg/b/go.mod": "module example.com/b\n",
    "pkg/b/config.go": "package b\n\nfunc Load() int { return 3 }\n",
    ".headrace/rules.yaml": "test_presence:\n  enabled: false\n",
}


def test_a_duplicate_in_another_sub_project_names_it(tmp_path):
    guard = Headrace(str(_write(tmp_path, dict(TS_ROOT, **GO_TWINS))))
    assert _messages(guard.check_file("pkg/a/config.go"), "duplication") == [
        "function name 'Load' is already defined in other files: pkg/a/sub/other.go, "
        "pkg/b/config.go (sub-project pkg/b)"]
    assert _messages(guard.check_file("pkg/b/config.go"), "duplication") == [
        "function name 'Load' is already defined in other files: pkg/a/config.go (sub-project pkg/a), "
        "pkg/a/sub/other.go (sub-project pkg/a)"]


def test_a_project_of_one_language_keeps_today_s_message(tmp_path):
    files = dict(GO_TWINS)
    files["go.mod"] = "module example.com/root\n"
    files["main.go"] = "package main\n\nfunc Load() int { return 0 }\n"
    guard = Headrace(str(_write(tmp_path, files)))
    assert guard.languages == ("go",)
    assert _messages(guard.check_file("main.go"), "duplication") == [
        "function name 'Load' is already defined in other files: pkg/a/config.go, pkg/a/sub/other.go, "
        "pkg/b/config.go"]


def test_the_suffix_of_a_duplicate_body_names_the_other_sub_project(tmp_path):
    """The duplicate body messages (duplicate_content) write the suffix after path:line through the same helper"""
    from headrace.checkers.duplication import subproject_suffix
    guard = Headrace(str(_write(tmp_path, dict(TS_ROOT, **GO_TWINS))))
    project_map = guard.project_map
    assert subproject_suffix("pkg/b/config.go", "pkg/a/config.go", "go", project_map) == " (sub-project pkg/b)"
    assert subproject_suffix("pkg/a/sub/other.go", "pkg/a/config.go", "go", project_map) == ""
    assert subproject_suffix("web/a.ts", "web/b.ts", "typescript", project_map) == ""
    assert subproject_suffix("pkg/b/config.go", "pkg/a/config.go", "go",
                             dict(project_map, project_languages=["go"])) == ""


RUST_TWINS = {
    "one/Cargo.toml": '[workspace]\nmembers = ["a", "b"]\n',
    "one/a/Cargo.toml": '[package]\nname = "a"\nversion = "0.1.0"\n',
    "one/a/src/lib.rs": "pub fn shared() -> u32 { 1 }\n",
    "one/b/Cargo.toml": '[package]\nname = "b"\nversion = "0.1.0"\n',
    "one/b/src/lib.rs": "pub fn shared() -> u32 { 2 }\n",
    "two/Cargo.toml": '[package]\nname = "two"\nversion = "0.1.0"\n',
    "two/src/lib.rs": "pub fn shared() -> u32 { 3 }\n",
    ".headrace/rules.yaml": "test_presence:\n  enabled: false\n",
}


def test_rust_workspaces_stay_apart_in_a_typescript_project(tmp_path):
    guard = Headrace(str(_write(tmp_path, dict(TS_ROOT, **RUST_TWINS))))
    assert guard.languages == ("typescript", "rust")
    assert _messages(guard.check_file("one/a/src/lib.rs"), "duplication") == [
        "function name 'shared' is already defined in other files: one/b/src/lib.rs (sub-project one/b)"]
    assert _messages(guard.check_file("two/src/lib.rs"), "duplication") == []


# ---------- 27. test_presence.patterns per family ----------

PATTERN_FILES = {
    "web/b.ts": "export const b = 1\n",
    "tests/b.check.ts": "\n",
    "app/m.py": "x = 1\n",
    "tests/m.check.py": "\n",
    "svc/go.mod": "module example.com/svc\n",
    "svc/x.go": "package svc\n",
    "svc/x_test.go": "package svc\n",
    "svc/y.go": "package svc\n",
    "tests/y.check.go": "\n",
    ".headrace/rules.yaml": 'test_presence:\n  patterns: ["tests/{stem}.check.{ext}"]\n',
}


def test_the_patterns_apply_to_the_primary_family_python_and_js_ts_only(tmp_path):
    guard = Headrace(str(_write(tmp_path, dict(TS_ROOT, **PATTERN_FILES))))
    assert guard.languages == ("typescript", "go")
    assert _messages(guard.check_file("web/b.ts"), "test_presence") == []
    assert _messages(guard.check_file("app/m.py"), "test_presence") == []
    # Go keeps its default test names
    assert _messages(guard.check_file("svc/x.go"), "test_presence") == []
    found = [v for v in guard.check_file("svc/y.go").violations if v.type == "test_presence"]
    assert [v.suggestion for v in found] == ["consider adding a test file (for example y_test.go), or name the project's test files in test_presence.patterns"]


def test_the_patterns_apply_to_a_go_primary(tmp_path):
    guard = Headrace(str(_write(tmp_path, dict(PATTERN_FILES, **{"go.mod": "module example.com/r\n"}))))
    assert guard.language == "go"
    assert _messages(guard.check_file("svc/y.go"), "test_presence") == []
    assert _messages(guard.check_file("svc/x.go"), "test_presence") == ["no test file matching test_presence.patterns was found"]


# ---------- 30. The dependency report keys with several languages ----------

def test_the_dependency_report_names_the_languages_only_with_several(tmp_path):
    one = Headrace(str(_write(tmp_path / "one", dict(TS_ROOT)))).get_dependency_report()
    assert "languages" not in one and "subprojects" not in one
    guard = Headrace(str(_write(tmp_path / "two", dict(TS_ROOT, **GO_TWINS))))
    report = guard.get_dependency_report()
    assert report["languages"] == guard.project_map["languages"] == {"go": 3, "typescript": 1}
    assert report["subprojects"] == {"go": 2}
    assert list(report)[:2] == ["warnings", "total_files"]


# ---------- 31. Characterisation pin: the configured naming rules apply to the primary family only ----------

def test_naming_rules_of_the_rules_file_apply_to_the_primary_family_only(tmp_path):
    """Passes before the change for a Python file of a TypeScript project, which always gets its defaults"""
    files = dict(TS_ROOT, **{".headrace/rules.yaml": "naming:\n  functions: snake_case\n",
                             "web/c.ts": "export function make_thing() { return 1 }\n",
                             "app/m.py": "def makeThing():\n    return 1\n"})
    guard = Headrace(str(_write(tmp_path, files)))
    assert _messages(guard.check_file("web/c.ts"), "naming") == []
    assert _messages(guard.check_file("app/m.py"), "naming")


def test_a_further_language_gets_its_default_naming_rules(tmp_path):
    files = dict(TS_ROOT, **{".headrace/rules.yaml": "naming:\n  functions: snake_case\n  ignore: ['Skip*']\n",
                             "svc/go.mod": "module example.com/svc\n",
                             "svc/a.go": "package svc\n\nfunc LoadAll() {}\n\nfunc Skip_This() {}\n\nfunc bad_name() {}\n"})
    guard = Headrace(str(_write(tmp_path, files)))
    naming = _messages(guard.check_file("svc/a.go"), "naming")
    assert len(naming) == 1 and "bad_name" in naming[0]


# ---------- 33. build_dep_graph detects the set ----------

def test_build_dep_graph_without_a_map_detects_the_set(tmp_path):
    files = dict(TS_ROOT, **{"svc/go.mod": "module example.com/svc\n",
                             "svc/main.go": 'package main\n\nimport "example.com/svc/lib"\n\nvar _ = lib.X\n',
                             "svc/lib/lib.go": "package lib\n\nconst X = 1\n"})
    graph = build_dep_graph(str(_write(tmp_path, files)), gitignore=None)
    assert ("svc/main.go", "svc/lib/lib.go") in {(edge.source, edge.target) for edge in graph.edges}


# ---------- 28 (scoped): a dropped .h stays known to the C++ index of the scoped fallback ----------

DROPPED_HEADER = dict(TS_ROOT, **{
    "native/CMakeLists.txt": "project(n)\n",
    "native/src/core.cpp": '#include "../../ios/Bridge.h"\nint core() { return 1; }\n',
    "ios/Bridge.h": "int bridge();\n",
})
HEADER_RULES = """layers:
  - name: native
    pattern: "native/**"
    forbidden_dependencies: [ios]
  - name: ios
    pattern: "ios/**"
test_presence:
  enabled: false
"""


def test_an_include_of_a_dropped_header_resolves_in_scoped_mode_as_in_the_full_scan(tmp_path):
    full = Headrace(str(_write(tmp_path / "full", dict(DROPPED_HEADER, **{".headrace/rules.yaml": HEADER_RULES}))))
    scoped = Headrace(str(_write(tmp_path / "scoped", dict(DROPPED_HEADER, **{
        ".headrace/rules.yaml": HEADER_RULES + 'scope: ["native/**"]\n'}))))
    assert full.cpp_roots == scoped.cpp_roots == ("native",)
    expected = ["dependency from the 'native' layer on the 'ios' layer is forbidden (\"../../ios/Bridge.h\")"]
    assert _messages(full.check_file("native/src/core.cpp"), "dependency") == expected
    assert _messages(scoped.check_file("native/src/core.cpp"), "dependency") == expected


def test_layer_of_import_reads_an_import_by_the_importer_s_reader():
    """Mutant: layer_of_import asks the table for the checker's language and not the importer's (queue row PD-2, the
    lead's ruling C of 2026-12-06): in a JS-primary project a Python file's dotted name src.util.x, read as
    from src.util import x, points at the layer of src/util.py, as in a Python project"""
    from headrace.checkers.dependency import DependencyChecker
    layers = [{"name": "services", "pattern": "src/services/**", "forbidden_dependencies": []},
              {"name": "base", "pattern": "src/*.py", "forbidden_dependencies": []}]
    project_map = {"files": {rel: {} for rel in (
        "src/__init__.py", "src/util.py", "src/services/__init__.py", "src/services/user.py")}}
    mixed = DependencyChecker(layers, "javascript", languages=("javascript", "python"))
    alone = DependencyChecker(layers, "python")
    importer = "src/services/user.py"
    assert mixed.layer_of_import(importer, "src.util.x", project_map) == "base"
    assert alone.layer_of_import(importer, "src.util.x", project_map) == "base"
