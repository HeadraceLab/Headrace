"""A reader that opened its file in text mode on main 5fb29c31 (`open(path, "r", ...)`, `Path.read_text`) read every
CRLF and every lone CR as LF. The one reader of repository files reads bytes, so it offers one way to get that text
back, repository_files.as_text_mode (decode, then the line ends translated); every reader that opened in text mode on
main, and every reader that translated the line ends by hand, goes through it (the independent look at line R-C of
2026-12-12, finding H1: the Cargo.toml of the Rust lint chain lost its package name and its [lib] path with CRLF).

Each reader is run on the same file written with LF, with CRLF and with lone CRs; main's result for CRLF and CR is
its result for LF (its text mode turned them into LF), so the three results must be equal. A structural check keeps
the list whole: each listed function calls as_text_mode."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
ENDS = ("\r\n", "\r")


def _write(path: Path, text: str, end: str = "\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", end).encode("utf-8"))
    return path


# ---------- the one way ----------

def test_as_text_mode_is_what_a_text_mode_open_gave(tmp_path):
    from headrace.repository_files import as_text_mode
    data = b"\xef\xbb\xbfa\r\nb\rc\n\r\r\nd\xff"
    path = tmp_path / "f.txt"
    path.write_bytes(data)
    with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
        assert as_text_mode(data, "utf-8-sig", "replace") == handle.read()
    with open(path, "r", encoding="utf-8", errors="ignore") as handle:
        assert as_text_mode(data, "utf-8", "ignore") == handle.read()


def test_as_text_mode_raises_as_a_strict_text_mode_open_raised():
    from headrace.repository_files import as_text_mode
    with pytest.raises(UnicodeDecodeError):
        as_text_mode(b"a\r\n\xff")


# ---------- H1: the Cargo.toml of the Rust lint chain (the review's two reproductions) ----------

_MANIFEST = ('[package]\nname = "demo"\nversion = "0.1.0"\n\n[lib]\npath = "src/mylib.rs"\n\n'
             '[[bin]]\nname = "tool"\npath = "src/tool.rs"\n')


@pytest.mark.parametrize("end", ENDS, ids=("crlf", "cr"))
def test_a_cargo_manifest_with_crlf_or_cr_gives_its_name_and_targets(tmp_path, end):
    from headrace.rust_lints import _manifest_targets, _read_manifest, cargo_package_name
    text = _read_manifest(str(_write(tmp_path / "Cargo.toml", _MANIFEST, end)), str(tmp_path))
    assert cargo_package_name(text) == "demo"
    assert _manifest_targets(text) == ("src/mylib.rs", [("bin", "tool", "src/tool.rs")])


@pytest.mark.parametrize("end", ("\n",) + ENDS, ids=("lf", "crlf", "cr"))
def test_the_crate_of_each_file_is_its_package_name_whatever_the_line_ends(tmp_path, end):
    """Reproduction 1 of the review: the crates of a workspace (main: alpha and beta; the branch lost both)"""
    from headrace.rust_lints import rust_locations
    _write(tmp_path / "Cargo.toml", '[workspace]\nmembers = ["a", "b"]\n', end)
    _write(tmp_path / "a" / "Cargo.toml", '[package]\nname = "alpha"\nversion = "0.1.0"\n', end)
    _write(tmp_path / "b" / "Cargo.toml", '[package]\nname = "beta"\nversion = "0.1.0"\n', end)
    _write(tmp_path / "a" / "src" / "lib.rs", "pub fn one() {}\n")
    _write(tmp_path / "b" / "src" / "lib.rs", "pub fn two() {}\n")
    found = rust_locations(tmp_path, ["a/src/lib.rs", "b/src/lib.rs"])
    assert found == {"a/src/lib.rs": ("alpha", ""), "b/src/lib.rs": ("beta", "")}


@pytest.mark.parametrize("end", ("\n",) + ENDS, ids=("lf", "crlf", "cr"))
def test_the_crate_allow_reaches_a_module_through_the_lib_path_whatever_the_line_ends(tmp_path, end):
    """Reproduction 2 of the review: #![allow(non_snake_case)] in the [lib] path's file reaches src/inner.rs (main:
    BadName passes; the branch warned)"""
    from headrace.rust_lints import module_allowed_lints
    _write(tmp_path / "Cargo.toml", '[package]\nname = "demo"\nversion = "0.1.0"\n\n[lib]\npath = "src/mylib.rs"\n', end)
    _write(tmp_path / "src" / "mylib.rs", "#![allow(non_snake_case)]\npub mod inner;\npub fn TopLevel() -> i32 { 1 }\n")
    _write(tmp_path / "src" / "inner.rs", "pub fn BadName() -> i32 { 2 }\n")
    assert "non_snake_case" in module_allowed_lints(tmp_path, "src/inner.rs")


# ---------- every reader that read text that way on main 5fb29c31 ----------
# Each harness writes its file(s) under root with the line end given and returns what the reader gives. The text of a
# harness has at least two lines, so that CRLF and CR are in it.

def _benchmark(root, end):
    from headrace.benchmark import _load_test_codes
    path = _write(root / "sample.py", "def hello():\n    return 1\n", end)
    return [code for _, code in _load_test_codes([path])]


def _coverage_source_text(root, end):
    from headrace.checkers.coverage_languages import _source_text
    _write(root / "src" / "a.cpp", "int f() {\n  return 1;\n}\n", end)
    return _source_text(root, "src/a.cpp", "cpp"), _source_text(root, "src/a.cpp", "c")


def _coverage_swift_program(root, end):
    from headrace.checkers.coverage_languages import _CoverageLanguages
    _write(root / "Sources" / "App" / "App.swift", "@main\nstruct App {\n    static func main() {}\n}\n", end)
    swift = SimpleNamespace(owner=lambda rel: "App", module_files=lambda key: ["Sources/App/App.swift"])
    holder = SimpleNamespace(project_path=root, _swift_programs={})
    return _CoverageLanguages._swift_program_module(holder, "Sources/App/App.swift", swift)


def _naming_manifest_targets(root, end):
    from headrace.cargo_toml import parse_manifest
    from headrace.checkers.naming import NamingChecker
    manifest = _write(root / "Cargo.toml", '[package]\nname = "demo"\n\n[[bin]]\nname = "tool"\npath = "src/tool.rs"\n',
                      end)
    return NamingChecker._manifest_targets(str(manifest), parse_manifest, str(root))


def _infer_cpp_naming(root, end):
    from headrace.config import ConfigManager
    _write(root / "src" / "widget.cpp", "".join(f"int compute_total_{n}() {{\n  return {n};\n}}\n" for n in range(6)), end)
    return ConfigManager(str(root)).infer_cpp_naming(gitignore=None)


def _r_files(root, end):
    from headrace.config import ConfigManager
    _write(root / "R" / "f.R", "first_one <- function(x) {\n  x + 1\n}\n", end)
    return [(rel, code) for rel, code, _, _ in ConfigManager(str(root))._r_files_with_s3_facts(None)]


def _override_bases(root, end):
    from headrace.config_override_bases import _file_table_imports
    _write(root / "app.py", "import os\nfrom PyQt5 import QtWidgets\nimport sys\n", end)
    return _file_table_imports(root, "app.py")


def _composer_autoloads(root, end):
    from headrace.detection import _composer_autoloads
    _write(root / "composer.json", '{\n  "autoload": {\n    "psr-4": {"App\\\\": "src/"}\n  }\n}\n', end)
    return _composer_autoloads(root, gitignore=None)


def _solution_names(root, end):
    from headrace.detection import _names_csproj
    path = _write(root / "App.sln", 'Microsoft Visual Studio Solution File\nProject("{FAE04EC0}") = "App", '
                  '"App\\App.csproj", "{1}"\nEndProject\n', end)
    return _names_csproj(root, str(path))


def _graph_json(root, end):
    from headrace.graph_json import read_node_link
    path = _write(root / "graph.json", '{\n  "nodes": [{"id": "a"}, {"id": "b"}],\n  "links": [{"source": "a", '
                  '"target": "b"}]\n}\n', end)
    return read_node_link(path)


def _rule_ui_import(root, end):
    from headrace.rule_ui import RuleUI
    path = _write(root / "input.json", '{\n  "layers": {}\n}\n', end)
    done = RuleUI(str(root)).import_config(str(path))
    return done, (root / ".headrace" / "rules.yaml").read_bytes()


def _rust_file_lints(root, end):
    from headrace.rust_lints import _file_lints
    _write(root / "src" / "lib.rs", "#![allow(dead_code)]\n#[path = \"other.rs\"]\nmod inner;\n", end)
    return _file_lints(str(root), "src/lib.rs")  # the crate root below base, by its shown path (line R-E's form)


def _rust_manifest(root, end):
    from headrace.rust_lints import _read_manifest
    return _read_manifest(str(_write(root / "Cargo.toml", _MANIFEST, end)), str(root))


def _function_body(root, end):
    from headrace.scanner import ProjectScanner
    path = _write(root / "m.py", "def first():\n    return 1\n\n\ndef second():\n    return 2\n", end)
    return ProjectScanner(str(root), gitignore=None).get_function_body(path, "second")


def _previous_export(root, end):
    from headrace.sync import DataSync, GENERATOR
    path = _write(root / "graph.json", '{\n  "graph": {\n    "generator": ' + json.dumps(GENERATOR) + '\n  }\n}\n', end)
    return DataSync.is_previous_export(path)


def _team_import(root, end):
    from headrace.team import TeamCollaboration
    path = _write(root / "rules.json", '{\n  "rules": {}\n}\n', end)
    return TeamCollaboration(str(root)).import_rules(str(path), "someone")


# (module, function) of each reader -> its harness; a reader whose parse is the model of the one load (line K4) is
# named by that model, which is where its text is read (the harness runs the reader)
READERS = {
    ("benchmark", "_load_test_codes"): _benchmark,
    ("checkers.coverage_languages", "_source_text"): _coverage_source_text,
    ("checkers.coverage_languages", "_CoverageLanguages._swift_program_module"): _coverage_swift_program,
    ("checkers.naming", "NamingChecker._manifest_targets"): _naming_manifest_targets,
    ("config_infer", "_ConfigInfer.infer_cpp_naming"): _infer_cpp_naming,
    ("config_infer", "_ConfigInfer._r_files_with_s3_facts"): _r_files,
    ("config_override_bases", "_file_table_imports"): _override_bases,
    ("detection", "_composer_json"): _composer_autoloads,
    ("detection", "_solution_names"): _solution_names,
    ("graph_json", "node_link"): _graph_json,
    ("rule_ui", "RuleUI.import_config"): _rule_ui_import,
    ("rust_lints", "_file_lints"): _rust_file_lints,
    ("rust_lints", "_read_manifest"): _rust_manifest,
    ("scanner", "ProjectScanner.get_function_body"): _function_body,
    ("sync", "_json_text_value"): _previous_export,
    ("team", "_json_text_value"): _team_import,
}


@pytest.mark.parametrize("end", ENDS, ids=("crlf", "cr"))
@pytest.mark.parametrize("reader", sorted(READERS), ids=lambda key: ".".join(key))
def test_each_reader_gives_for_crlf_and_cr_what_it_gives_for_lf(tmp_path, reader, end):
    harness = READERS[reader]
    expected = harness(tmp_path / "lf", "\n")
    assert expected not in (None, "", (), [], {}), "the harness must give something to compare"
    assert harness(tmp_path / "other", end) == expected


def _callers() -> set:
    """(module, qualified function) of every call of as_text_mode in the package"""
    found = set()
    for path in sorted(SRC.rglob("*.py")):
        module = path.relative_to(SRC).with_suffix("").as_posix().replace("/", ".")

        class Calls(ast.NodeVisitor):
            stack: list = []

            def visit_FunctionDef(self, node):
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()
            visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

            def visit_Call(self, node):
                if isinstance(node.func, ast.Name) and node.func.id == "as_text_mode":
                    found.add((module, ".".join(self.stack)))
                self.generic_visit(node)
        Calls().visit(ast.parse(path.read_text(encoding="utf-8")))
    return found


def test_each_listed_reader_calls_the_one_way_and_each_caller_is_listed():
    assert sorted(set(READERS) - _callers()) == [], "a reader that read in text mode on main: use as_text_mode"
    assert sorted(_callers() - set(READERS)) == [], "a new caller of as_text_mode: add it to READERS with a harness"
