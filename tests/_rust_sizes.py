"""The shared header of the Rust function-length tests: the samples, the expected records, the fake
parsers and the helpers that tests/test_rust_sizes.py and tests/test_rust_sizes_check.py use
(split out of tests/test_rust_sizes.py; the grammar fixture stays defined in each test file)."""
import os
import time

import pytest

from headrace import Headrace, tree_sitter_parser

INSTALL_NOTE = ("function length for Rust "
                "(install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
TOO_LARGE_NOTE = "function length for Rust (file larger than HEADRACE_TREE_SITTER_MAX_KB)"
UNREADABLE_NOTES = {1: "function length for Rust (tree-sitter could not read 1 function of this file)",
                    2: "function length for Rust (tree-sitter could not read 2 functions of this file)"}
RUST_FILE = "src/lib.rs"

SOURCE = (
    "use std::fmt;\n"                               # 1
    "\n"                                            # 2
    "/// A server.\n"                               # 3
    "pub struct Server {\n"                         # 4
    "    name: String,\n"                           # 5
    "}\n"                                           # 6
    "\n"                                            # 7
    "#[inline]\n"                                   # 8
    "#[cfg(unix)]\n"                                # 9
    "pub\n"                                         # 10
    "async fn serve(addr: &str) -> u8 {\n"          # 11
    "    let handler = |x: u8| {\n"                 # 12
    "        x + 1\n"                               # 13
    "    };\n"                                      # 14
    "    handler(1)\n"                              # 15
    "}\n"                                           # 16
    "\n"                                            # 17
    "impl Server {\n"                               # 18
    "    /// The name.\n"                           # 19
    "    pub fn name(&self) -> &str {\n"            # 20
    "        &self.name\n"                          # 21
    "    }\n"                                       # 22
    "}\n"                                           # 23
    "\n"                                            # 24
    "pub trait Named {\n"                           # 25
    "    fn label(&self) -> String;\n"              # 26
    "    fn shout(&self) -> String {\n"             # 27
    "        self.label().to_uppercase()\n"         # 28
    "    }\n"                                       # 29
    "}\n"                                           # 30
    "\n"                                            # 31
    "mod inner {\n"                                 # 32
    "    pub fn helper() -> u8 {\n"                 # 33
    "        fn local() -> u8 { 1 }\n"              # 34
    "        local()\n"                             # 35
    "    }\n"                                       # 36
    "}\n"                                           # 37
)
RECORDS = [("serve", 11, 6), ("name", 20, 3), ("label", 26, 1), ("shout", 27, 3), ("helper", 33, 4), ("local", 34, 1)]
SYMBOLS = {
    "functions": ["serve", "name", "label", "shout", "helper", "local"],
    "classes": ["Server", "Named"],
    "top_level_functions": ["serve", "helper"],
    "nested_functions": {},
    "own_function_lines": {},
}
MEASURED = {"serve": 6, "name": 3, "label": 1, "shout": 3, "helper": 4, "local": 1}
UNMEASURED = {name: 0 for name in MEASURED}

# An error on two lines of bad: the function gets no record, the functions around it keep theirs
TWO_ERROR_LINES = (
    "fn good() {\n"                                 # 1
    "    1\n"                                       # 2
    "}\n"                                           # 3
    "fn bad() {\n"                                  # 4
    "    let x = 1 @@@ 2;\n"                        # 5
    "    let y = 3 @@@ 4;\n"                        # 6
    "}\n"                                           # 7
    "fn after() {\n"                                # 8
    "    3\n"                                       # 9
    "}\n"                                           # 10
)
# A brace left open in bad: the error node takes in the whole file, and bad has no node of its own
UNCLOSED_BRACE = (
    "fn good() {\n"                                 # 1
    "    1\n"                                       # 2
    "}\n"                                           # 3
    "fn bad() {\n"                                  # 4
    "    if x {\n"                                  # 5
    "        2\n"                                   # 6
    "}\n"                                           # 7
    "fn after() {\n"                                # 8
    "    3\n"                                       # 9
    "}\n"                                           # 10
)
# An error confined to one line of a long function: its length stays right
ONE_LINE_ERROR = "fn big() {\n" + "    x += 1;\n" * 28 + "    let y = 1 @@@ 2;\n" + "    x += 1;\n" * 29 + "}\n"
# Functions inside macro invocations: the grammar keeps them as token trees
IN_MACROS = (
    "cfg_if::cfg_if! {\n"                           # 1
    "    if #[cfg(unix)] {\n"                       # 2
    "        pub fn platform() -> u8 {\n"           # 3
    "            1\n"                               # 4
    "        }\n"                                   # 5
    "    }\n"                                       # 6
    "}\n"                                           # 7
    "\n"                                            # 8
    "cfg_rt! {\n"                                   # 9
    "    pub fn spawn() {}\n"                       # 10
    "}\n"                                           # 11
    "\n"                                            # 12
    "pub fn plain() -> u8 {\n"                      # 13
    "    println!(\"{}\", 1);\n"                    # 14
    "    2\n"                                       # 15
    "}\n"                                           # 16
)


class _NoTreeSitter:
    """Stands in for a tree-sitter parser that is not installed"""

    def is_available(self):
        return False

    def get_supported_languages(self):
        return []

    def supports_file(self, file_path):
        return False

    def grammar_installed(self, file_path):
        return False

    def parse_file(self, file_path, content):
        raise AssertionError("tree-sitter is not installed")


class _GrammarOnlyHere(_NoTreeSitter):
    """Stands in for a parser that has the Rust grammar while its worker process reports none"""

    def grammar_installed(self, file_path):
        return file_path.endswith(".rs")


@pytest.fixture
def no_tree_sitter(monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())


# range_percent 0: these tests measure function lengths at the hard edge of a written limit (design A gives a
# range above a limit; tests/test_size_limits_by_family.py holds it)
RULES = "size:\n  max_function_lines: 50\n  range_percent: 0\ntest_presence:\n  enabled: false\n"


def _project(tmp_path, files, rules=RULES):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "Cargo.toml").write_text('[package]\nname = "demo"\n', encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        # Only a file whose mtime lies well in the past is reused from the scan caches
        os.utime(path, (past, past))
    return root


def _entry(project_map, path):
    return next(entry for entry in project_map["files"] if entry["path"] == path)


def _symbols(entry):
    return {key: entry[key] for key in SYMBOLS}


def _rust_fn(name, lines, head="fn"):
    """A Rust function of the given number of lines, from the fn line to the closing brace"""
    return f"{head} {name}() {{\n" + "    x += 1;\n" * (lines - 2) + "}\n"


def _with_closure(name, lines, closure_lines):
    """A Rust function of the given number of lines whose body holds a closure of closure_lines lines"""
    closure = "    let h = || {\n" + "        x += 1;\n" * (closure_lines - 2) + "    };\n"
    return f"fn {name}() {{\n" + closure + "    h();\n" + "    x += 1;\n" * (lines - closure_lines - 3) + "}\n"


def _sizes(result):
    return [(v.line, v.message, v.severity) for v in result.violations
            if v.type == "size" and v.message.startswith("function ")]


def _checks(guard, rel, code):
    path = guard.project_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code, encoding="utf-8")
    return guard.check_file(rel), guard.check_new_code(rel, code)


def _guard(tmp_path, rules=RULES):
    return Headrace(str(_project(tmp_path, {}, rules=rules)))


def _records(code, path="lib.rs"):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file(path, code)
    return [(f["name"], f["line"], f["length"]) for f in result.functions]
