"""The inputs the lines of a check's skipped_checks are measured with. tests/test_lines_of_skipped_checks.py asks, for each,
the check and the list (Headrace.skipped_checks), which is that check's own list: the two are one, line for line and
record for record.

An input is a project (files), a path in it (rel) and a content for that path (code), and it is measured twice, each time
in a project of its own:
- code about to be written: the file holds old (or is not there), and check_new_code(rel, code) and the list are asked;
- the file on disk: the file holds code, and check_file(rel) and the list for that content are asked; where the file
  is not saved as a write would save it (saved_otherwise), check_new_code(rel, code) is asked there too, and the list
  is compared with that: it is the check's answer for code about to be written.
A row's cells say, in that order, whether the line looked for stands in the check's answer: yes or no. A new Headrace gives
each answer, but for an input with one_object. An input that needs a volume, a limit, a parser or a language
that a lane lacks has a stand-in (STAND_INS): a part of the program that the test replaces or adds to, in every lane alike, so
that every machine measures the same."""
import json
import sys
from typing import Dict, List, NamedTuple, Optional, Tuple

from _cut_edges import CARGO, TREE, many_files
from _fake_language import know_it
from conflict_texts import conflict
from test_content_duplication_skips import NESTED, _NoTreeSitter
from test_heavy_neighbour import HEAVY_CPP, READERS, _RUST_HEAVY
from test_name_weight import CASES, GENERATED
from test_php_statement_and_if_depth_said import PADDING, _nested
from test_rust_glob_cut_named import RULES as GLOB_RULES, USES_THING
from test_unlexed_partner_named import FILES as PARTNERS, FIRST


class Input(NamedTuple):
    """An input of a row (the module's docstring); said: the words by which its line is known among the others"""
    name: str
    files: Dict[str, Optional[str]]  # None: a directory where a file is expected, which no reader reads
    rel: str
    code: str
    said: str
    language: Optional[str] = None
    old: Optional[str] = None
    stand: str = ""
    link: str = ""  # core/away.<link>, a link leading outside the project, which the test makes
    encoding: str = "utf-8"  # of the file on disk
    below: str = ""  # the directory of the project below the files' root
    one_object: bool = False  # the list is asked of the object that made the check before


def saved_otherwise(item: Input) -> bool:
    """Whether the input's file on disk is not saved as a write would save it: its bytes are not its text in UTF-8"""
    return item.code.encode(item.encoding) != item.code.encode("utf-8")


class Answer(NamedTuple):
    """What was said in one state of an input: the lines and the records of its check (check_new_code, or check_file
    on disk) and of the list; as_written: those of check_new_code on disk, for a file saved_otherwise, else None"""
    check: List[str]
    records: List
    listed: List[str]
    list_records: List
    as_written: Optional[Tuple[List[str], List]] = None


class Row(NamedTuple):
    """The inputs of one kind of line whose two cells are the same; kind sorts the rows, and says nothing of other inputs"""
    kind: str
    cells: str
    inputs: Tuple[Input, ...]


RULES = ".headrace/rules.yaml"
LAYERS = "layers:\n  - name: low\n    pattern: '**'\n    forbidden_dependencies: []\n"
PY = "def first():\n    return 1\n"
GO, GO_MOD = "package a\n\nfunc First() int {\n\treturn 1\n}\n", {"go.mod": "module example.com/p\n"}
RUST = {"Cargo.toml": CARGO, "src/lib.rs": "pub mod x;\n", "src/x.rs": "pub struct X;\n"}
RUST_PY = {"pyproject.toml": "", **RUST}
COMPOSER = {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}'}
PHP_A, PHP_B = "<?php\nnamespace App;\nclass A {}\n", "<?php\nnamespace App;\nclass B {}\n"
PHP_LONG = f"<?php\nnamespace App;\nuse App\\B {PADDING};\nclass A {{}}\n"
PHP_USES = "<?php\nnamespace App;\nuse App\\A;\nclass B {}\n"
CPP = {"CMakeLists.txt": "project(x)\n"}
DEEP_INCLUDE = _nested(65, '#include "b.hpp"\nclass Widget {};')
DEEP = _nested(65, "class Widget {};")
SWIFT = {"Package.swift": '// swift-tools-version:5.5\nimport PackageDescription\nlet package = Package(name: "App")\n'}
WIDGET, IF_DEEP = "class Widget {};\n", "nested more than 64 deep"
USE_LONG, TREE_LONG = "is longer than 20000 characters", "expands to more than 20000 characters"
COUNTED = "dependency edges and the dependency cycles found on them: "
GLOB_EDGE = "dependency edges of Rust files and the dependency cycles found on them"
GLOBS = {"Cargo.toml": CARGO, "src/lib.rs": "mod b;\n" + "".join(f"mod a{i};\npub use a{i}::*;\n" for i in range(6)),
         "src/b.rs": "pub struct Other;\n", **{f"src/a{i}.rs": f"pub struct T{i};\n" for i in range(5)},
         "src/a5.rs": "pub struct Thing;\n", RULES: GLOB_RULES}
UNREAD = "the scan cannot read this content"
R_FILES = {"DESCRIPTION": "Package: demo\nVersion: 0.1\n", "NAMESPACE": "export(f)\n"}
R_CODE = "f <- function(x) {\n  x\n}\n"
LATIN = "# coding: latin-1\ndef n\u00famero():\n    return 1\n"
CONTENT_OFF = "duplication:\n  content:\n    enabled: false\n"
# The dangerous calls switched on, and two loads of PyYAML the Python reader passes with the note of a step not run
DANGEROUS_ON = {RULES: LAYERS + "forbidden_patterns:\n  dangerous_calls: true\n"}
YAML_FULL = "import yaml\n\n\ndef first(text):\n    return yaml.full_load(text)\n"
YAML_LOADER = "import yaml\n\n\ndef first(text, loader):\n    return yaml.load(text, Loader=loader)\n"
NESTING = LAYERS + "size:\n  max_nesting: 3\n"
METHODS = LAYERS + "size:\n  max_class_methods: 5\n"
TS = {"package.json": "{}"}
NO_LAYER = LAYERS.replace("'**'", "lib/**")
STEP_OFF = "dependency_cycles:\n  enabled: false\n"
EXEMPT_NAMING = "exemptions:\n  - pattern: src/a.py\n    reason: why\n    checks: [naming]\n"
EXEMPT_EDGES = EXEMPT_NAMING.replace("naming", "dependency, dependency_cycle")
OPINION = "second_opinion:\n  command: [no-such-program]\n"
OPINION_SILENT = f"second_opinion:\n  command: {json.dumps([sys.executable, '-c', 'pass'])}\n"
CAP = "a source file is capped at 40 bytes"
CAP_NO_EXTRA = CAP + ", and no tree-sitter"
GO_GENERATED, GO_NUL = "// Code generated by x. DO NOT EDIT.\n" + GO, GO + "var \0 int\n"
HEAVY_GO = CASES["go"][2]
HEAVY = {**{name: CASES[name] for name in ("csharp-dotted", "php", "swift-nested")}, "cpp": ("cpp", "src/a.cpp", HEAVY_CPP),
         "cpp part": ("cpp", "src/a.ipp", HEAVY_CPP), "rust": ("rust", "src/b.rs", _RUST_HEAVY)}
PHP_LONG_C = PHP_LONG.replace("class A", "class C")
R_GLOBALS = "r:\n  implicit_globals:\n    enabled: true\n"
R_LOAD, R_SOURCES = "load(path)\nprint(clean)\n", "source(\"c.R\")\nprint(clean)\n"
OPEN_BRACKETS = {
    "rust": ("src/x.rs", "pub fn f() {\n    g();\n\npub fn h() {}\n"),
    "java": ("src/A.java", "class A {\n    void f() {\n        g();\n\n    void h() {}\n}\n"),
    "kotlin": ("src/A.kt", "fun f() {\n    g()\n\nfun h() {}\n"),
    "php": ("src/A.php", "<?php\nfunction f() {\n    g();\n\nfunction h() {}\n"),
    "csharp": ("src/A.cs", "class A {\n    void F() {\n        G();\n\n    void H() {}\n}\n"),
    "swift": ("src/a.swift", "func f() {\n    g()\n\nfunc h() {}\n"),
    "cpp": ("src/a.cpp", "int f() {\n    g();\n\nint h() { return 1; }\n"),
    "r": ("a.R", "f <- function(x) {\n  g(x)\n\nh <- function(y) y\n"),
}
FAILED_PARSES = ("tree-sitter times out", "tree-sitter is over its memory", "tree-sitter answers too much",
                 "the worker fails", "the worker is disabled")
TS_CLASS = "export class A {\n  run() {\n    return 1;\n  }\n}\n"


# ---------- the stand-ins ----------

def _limit_of_a_source_file(monkeypatch):
    """The cap on a source file at 40 bytes"""
    from headrace.repository_files import FILE_KINDS
    monkeypatch.setitem(FILE_KINDS, "source", FILE_KINDS["source"]._replace(cap=40))


def _no_tree_sitter(monkeypatch):
    from headrace import tree_sitter_parser
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())


class _Reads(_NoTreeSitter):
    """A parser that reads every file, by its word, and is never asked to"""

    def is_available(self):
        return True

    def supports_file(self, file_path):
        return True

    def parse_file(self, *given, **named):
        return None


def _too_large(monkeypatch):
    from headrace import tree_sitter_parser
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _Reads())
    monkeypatch.setattr(tree_sitter_parser, "_tree_sitter_allowed", lambda content: False)


def _load_failed(monkeypatch):
    from headrace import tree_sitter_parser
    parser = _NoTreeSitter()
    parser.load_failure = lambda path: "the stand-in does not load"
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)


def _measured_as(reason, unread):
    def stand_in(monkeypatch):
        from headrace import core_skips, tree_sitter_parser
        monkeypatch.setattr(tree_sitter_parser, "_global_parser", _Reads())
        monkeypatch.setattr(tree_sitter_parser, "function_lengths_unavailable", lambda *given, **named: None)
        monkeypatch.setattr(core_skips, "measured_function_report",
                            lambda *given, **named: ([], getattr(tree_sitter_parser, reason), unread, frozenset()))
    return stand_in


def _classes_as(**fields):
    def stand_in(monkeypatch):
        from headrace import ts_class_report, tree_sitter_parser
        given = {"records": None, "reason": None, **fields}
        given["reason"] = given["reason"] and getattr(tree_sitter_parser, given["reason"])
        monkeypatch.setattr(ts_class_report, "class_method_report",
                            lambda *asked, **named: ts_class_report.ClassReport(**given))
    return stand_in


def _kinds_unread(monkeypatch):
    from headrace import core_function_shapes
    monkeypatch.setattr(core_function_shapes, "kinds_unread", lambda *given: True)


def _token_budget(monkeypatch):
    from headrace import content_hash
    monkeypatch.setattr(content_hash, "CONTENT_TOKEN_BUDGET", 10)


def _sourced_files(monkeypatch):
    from headrace.checkers import r_globals
    monkeypatch.setattr(r_globals, "MAX_VISITED", 0)


def _glob_budget(monkeypatch):
    from headrace import rust_globs
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 3)


def _scan_refuses(monkeypatch):
    """The scan cannot read content that holds the word REFUSED; the checks can"""
    from headrace.scanner import ProjectScanner
    original = ProjectScanner._extract_symbols

    def refusing(self, info, content):
        if "REFUSED" in content:
            raise ValueError("refused by the test")
        return original(self, info, content)
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", refusing)


def _build_script_refused(monkeypatch):
    """The detection asks for the build script and gets its directory, which no reader reads"""
    from headrace import jvm_detection
    read = jvm_detection.read_repository_file
    monkeypatch.setattr(jvm_detection, "read_repository_file",
                        lambda root, rel, kind: read(root, rel.rpartition("/")[0], kind))


def _lexer_reads_less(monkeypatch):
    """Python's lexer reads no f-string in the field of another"""
    from headrace import python_syntax
    monkeypatch.setattr(python_syntax, "limit", lambda row: 1)


def _capped_without_the_extra(monkeypatch):
    _limit_of_a_source_file(monkeypatch)
    _no_tree_sitter(monkeypatch)


ZIG = "the program knows a language zig for .zig files, which no check covers"

STAND_INS = {
    ZIG: know_it,
    CAP_NO_EXTRA: _capped_without_the_extra,
    "a source file is capped at 40 bytes": _limit_of_a_source_file, "no tree-sitter": _no_tree_sitter,
    "over the size tree-sitter reads": _too_large, "the grammar does not load": _load_failed,
    "tree-sitter times out": _measured_as("TIMED_OUT", 0),
    "tree-sitter is over its memory": _measured_as("OVER_MEMORY", 0),
    "tree-sitter answers too much": _measured_as("ANSWER_TOO_LARGE", 0), "the worker fails": _measured_as("WORKER_FAILED", 0),
    "the worker is disabled": _measured_as("WORKER_DISABLED", 0), "tree-sitter reads one function less":
    _measured_as("UNREADABLE", 1), "the class walk times out": _classes_as(reason="TIMED_OUT"),
    "the worker names no classes": _classes_as(), "the class walk leaves an error": _classes_as(records=[], error_left=True),
    "the tree holds an error": _kinds_unread, "ten tokens a file": _token_budget, "no sourced file": _sourced_files,
    "three steps of a glob search": _glob_budget, "the scan refuses the content": _scan_refuses,
    "the lexer reads one f-string deep": _lexer_reads_less, "the build script is refused": _build_script_refused,
}


# ---------- the files of a named kind (repository_files.FILE_KINDS), each a directory where the file is expected ----------

def _refused(kind, where, files, rel, code, language):
    """The input of a file of kind that is not read; where: its path"""
    return Input(f"{kind} not read", {**files, where: None}, rel, code, where, language)


_GO_LAYER, _CPP_LAYER = {RULES: LAYERS}, {**CPP, RULES: LAYERS}


# ---------- the table ----------

STATED = "from app.db import first\n\nX = first\n"  # an import of the project's own file, which an entry of the rules reads
ROWS = (
    Row("an entry of import_roots or installed_names", "yes yes", (
        Input("a stated name takes an import", {"app/db.py": PY, RULES: LAYERS + "import_roots: ['.']\ninstalled_names: [app]\n"},
              "main.py", STATED, "installed_names: app"),
        Input("a stated name without effect", {"app/__init__.py": "", "app/db.py": PY, RULES: LAYERS + "installed_names: [app]\n"},
              "main.py", STATED, "has no effect on"),
        Input("two stated roots", {"app/db.py": PY, "lib/app/db.py": PY, RULES: LAYERS + "import_roots: ['.', lib]\n"},
              "lib/main.py", STATED, "fits too"),
    )),
    Row("an entry of import_roots or installed_names", "yes no", (
        Input("a stated name keeps a cycle open", {"proj/a.py": "from redis import f\n\nX = f\n",
                                                   RULES: LAYERS + "import_roots: ['.']\ninstalled_names: [redis]\n"},
              "proj/redis.py", "from a import X\n\n\ndef f():\n    return X\n", "installed_names: redis",
              old="def f():\n    return 1\n"),)),
    Row('a file no check runs for', "yes yes", (
        Input("outside scope", {RULES: "scope: ['lib/**']\n"}, "src/a.py", PY, "file outside scope", "python"),
        Input("exempt", {RULES: "exemptions:\n  - pattern: src/a.py\n    reason: why\n"}, "src/a.py", PY,
              "file exempt: why", "python"),
        Input("gitignore", {".gitignore": "src/a.py\n"}, "src/a.py", PY, "file ignored by .gitignore", "python"),
        Input("skipped directory", {}, "node_modules/a.py", PY, "file under a directory the scan skips", "python"),
        Input("switched off by a file", {"tools/env1/pyvenv.cfg": "home = /usr/bin\n"}, "tools/env1/a.py", PY,
              "tools/env1/pyvenv.cfg", "python"),
        Input("ignore_patterns", {RULES: "enforcement:\n  ignore_patterns: ['src/a.py']\n"}, "src/a.py", PY,
              "file exempted by ignore_patterns", "python"),
        Input("minified", TS, "src/a.min.js", "a()\n", "minified JavaScript", "javascript"),
        Input("another language", {}, "src/a.go", GO, "all checks (the project language is python", "python"),
        Input("Swift manifest", {}, "Package.swift", "let a = 1\n", "is a Swift package manifest", "swift"),
        Input("a .h file", {}, "src/a.h", "int f();\n", "a .h file is checked as C++ only", "python"),
        Input("C++ part", {}, "src/a.ipp", "int f();\n", "a .ipp file is checked as C++ only", "python"),
        Input("R document", {}, "a.Rmd", "text\n", "a .Rmd file is checked as R only", "python"),
        Input("no checks", {}, "a.md", "text\n", "has no checks for .md files", "python"),
        Input("no extension", {}, "Makefile", "all:\n", "a file without an extension", "python"),)),
    Row('`<check> (not read: ...)`', "yes yes", (
        Input("over the cap", {}, "src/a.py", PY * 3, "over the cap of", "python",
              stand=CAP),
        Input("over the cap, exempted", {RULES: "enforcement:\n  ignore_patterns: ['src/a.py']\n"}, "src/a.py", PY * 3,
              "not read, exempted from the cap", "python", stand=CAP),)),
    Row("a note of the file's language, of its layer or of the rules", "no no", (
        *(Input(f"heavy name, generated, not made, {name}", {RULES: NO_LAYER}, f"src/{rel}", code,
                "not made for this language", language)
          for name, (language, rel, code) in sorted(GENERATED.items())),
        Input("over the cap, the layer", {RULES: NO_LAYER, "src/b.py": "x = 1\n"}, "src/a.py", PY * 3,
              "layer dependencies (the file matches no layer", "python", stand=CAP),
        Input("over the cap, not made", GO_MOD, "a/a.go", GO, "not made for this language", "go", stand=CAP),
        Input("over the cap, methods off", TS, "src/a.ts", TS_CLASS, "methods per class: off by default", "typescript",
              stand=CAP),
        Input("over the cap, generated", GO_MOD, "a/a.go", GO_GENERATED, "naming (generated file)", "go", stand=CAP),
        Input("a NUL, not made", GO_MOD, "a/a.go", GO_NUL, "not made for this language", "go"),
        Input("a heavy import, not made", GO_MOD, "a.go", HEAVY_GO, "not made for this language", "go"),
        Input("a NUL, methods off", TS, "src/a.ts", "const \0 = 1;\n", "methods per class: off by default", "typescript"),)),
    Row("a note of the file's language, of its layer or of the rules", "yes yes", (
        *(Input(f"heavy name, generated, {name}", {RULES: NO_LAYER}, f"src/{rel}", code, "naming (generated file)", language)
          for name, (language, rel, code) in sorted(GENERATED.items())),
        Input("over the cap, exempt from one check", {RULES: EXEMPT_NAMING}, "src/a.py", PY * 3,
              "naming (file exempt from this check: why)", "python", stand=CAP),
        Input("over the cap, a key not read", {RULES: "sizes: {}\n"}, "src/a.py", PY * 3, "unknown top-level key 'sizes'",
              "python", stand=CAP),
        Input("over the cap, root below a rules file", {RULES: LAYERS, "sub/pyproject.toml": ""}, "src/a.py", PY * 3,
              "of the project above it is not used", "python", below="sub", stand=CAP),
        Input("a syntax error, the layer", {RULES: NO_LAYER}, "src/a.py", "def (\n",
              "layer dependencies (the file matches no layer)", "python"),
        Input("a NUL, the layer", {**GO_MOD, RULES: NO_LAYER}, "a/a.go", GO_NUL,
              "layer dependencies (the file matches no layer)", "go"),
        Input("a syntax error, exempt", {RULES: EXEMPT_NAMING}, "src/a.py", "def (\n",
              "naming (file exempt from this check: why)", "python"),
        Input("a syntax error, a key not read", {RULES: "sizes: {}\n"}, "src/a.py", "def (\n",
              "unknown top-level key 'sizes'", "python"),
        Input("generated", {**GO_MOD, RULES: METHODS}, "a/a.go", GO_GENERATED,
              "naming (generated file)", "go"),
        Input("methods of a generated file", {RULES: METHODS}, "src/A.g.cs", "class A {}\n",
              "methods per class (generated file)", "csharp"),
        Input("methods of test code", {**TS, RULES: METHODS}, "src/a.test.ts", TS_CLASS, "methods per class (test code)",
              "typescript"),
        Input("methods off", TS, "src/a.ts", TS_CLASS, "methods per class: off by default", "typescript"),
        Input("no layers", {RULES: "size: {}\n"}, "src/a.py", PY, "layer dependencies (no layers configured)", "python"),
        Input("no layers for the cycles", {RULES: "dependency_cycles:\n  layers: true\n"}, "src/a.py", PY,
              "dependency cycles between layers", "python"),
        Input("no layer", {RULES: NO_LAYER}, "src/a.py", PY,
              "layer dependencies (the file matches no layer)", "python"),
        Input("no default layer", {"src/b.py": PY}, "src/a.py", PY, "the built-in default layers match no file", "python"),
        Input("not made", GO_MOD, "a/a.go", GO, "not made for this language", "go"),
        Input("no checks of the language", {RULES: LAYERS + "forbidden_patterns:\n  dangerous_calls: true\n"},
              "src/a.zig", "fn run() void {}\n", "forbidden patterns (not checked for zig)", "zig", stand=ZIG),
        Input("exempt from one check", {RULES: EXEMPT_NAMING}, "src/a.py", PY,
              "naming (file exempt from this check: why)", "python"),
        Input("a key not read", {RULES: "sizes: {}\n"}, "src/a.py", PY, "unknown top-level key 'sizes'", "python"),
        Input("root below a rules file", {RULES: LAYERS, "sub/pyproject.toml": ""}, "src/a.py", PY,
              "of the project above it is not used", "python", below="sub"),)),
    Row('the note of a second opinion', "no no", (
        Input("over the cap, opinion not enabled", {RULES: OPINION}, "src/a.py", PY * 3, "second opinion", "python", stand=CAP),
        Input("over the cap, opinion of other files", {RULES: OPINION + "  files: ['lib/**']\n"}, "src/a.py", PY * 3,
              "second opinion", "python", stand=CAP),)),
    Row('the note of a second opinion', "yes yes", (
        Input("opinion not enabled", {RULES: OPINION}, "src/a.py", PY, "second opinion", "python"),
        Input("opinion of other files", {RULES: OPINION + "  files: ['lib/**']\n"}, "src/a.py", PY, "second opinion",
              "python"),
        Input("a syntax error, opinion not enabled", {RULES: OPINION}, "src/a.py", "def (\n", "second opinion",
              "python"),
        Input("opinion without a program, asked before", {RULES: OPINION}, "src/a.py", PY, "second opinion", "python",
              stand="consent", one_object=True),
        Input("a syntax error, opinion of other files", {RULES: OPINION + "  files: ['lib/**']\n"}, "src/a.py", "def (\n",
              "second opinion", "python"),
        Input("opinion without a program", {RULES: OPINION}, "src/a.py", PY, "second opinion", "python", stand="consent"),
        Input("opinion without an answer", {RULES: OPINION_SILENT}, "src/a.py", PY, "second opinion", "python",
              stand="consent"),)),
    Row('`baseline (...)`', "yes yes", (
        Input("baseline unusable", {RULES: "size: {}\n", ".headrace/baseline.json": "no json"}, "src/a.py", PY,
              "cannot be used:", "python"),
        Input("baseline missing", {RULES: "baseline:\n  file: old.json\n"}, "src/a.py", PY, "old.json does not exist",
              "python"),
        Input("over the cap, baseline missing", {RULES: "baseline:\n  file: old.json\n"}, "src/a.py", PY * 3,
              "old.json does not exist", "python", stand=CAP),
        Input("over the cap, baseline unusable", {RULES: "size: {}\n", ".headrace/baseline.json": "no json"}, "src/a.py",
              PY * 3, "cannot be used:", "python", stand=CAP),)),
    Row('`function length`, `duplicate bodies` or `nesting depth for <Language> (...)`', "yes yes", (
        Input("no extra", {**GO_MOD, RULES: NESTING}, "a/a.go", GO, "function length for Go (install", "go",
              stand="no tree-sitter"),
        Input("no extra, bodies", {**GO_MOD, RULES: NESTING}, "a/a.go", GO, "duplicate bodies for Go (install", "go",
              stand="no tree-sitter"),
        Input("no extra, nesting", {**GO_MOD, RULES: NESTING}, "a/a.go", GO, "nesting depth for Go (install", "go",
              stand="no tree-sitter"),
        Input("too large", GO_MOD, "a/a.go", GO, "function length for Go (file larger", "go",
              stand="over the size tree-sitter reads"),
        Input("grammar not loaded", GO_MOD, "a/a.go", GO, "could not be loaded", "go", stand="the grammar does not load"),
        Input("a function unread", GO_MOD, "a/a.go", GO, "function length for Go (tree-sitter could not read 1 function",
              "go", stand="tree-sitter reads one function less"),
        Input("a function unread, bodies off", {**TS, RULES: CONTENT_OFF}, "src/a.ts", "export function f() {}\n",
              "function length for JavaScript/TypeScript (tree-sitter could not read 1 function", "typescript",
              stand="tree-sitter reads one function less"),
        Input("a function unread, body", GO_MOD, "a/a.go", GO, "duplicate bodies for Go (tree-sitter could not read",
              "go", stand="tree-sitter reads one function less"),
        Input("a shape", {}, "src/a.py", "f = lambda x: x\n", "function length for Python (lambdas", "python"),
        Input("kinds unread", SWIFT, "Sources/App/a.swift", "func f() {}\n", "are not named", "swift",
              stand="the tree holds an error"),
        Input("kinds unread, C#", {}, "src/A.cs", "class A {}\n", "are not named", "csharp",
              stand="the tree holds an error"),
        Input("nested bodies", {}, "src/a.py", NESTED, "nested deeper than 4 levels", "python"),
        Input("token budget", {}, "src/a.py", FIRST * 2, "exceeds the token budget", "python",
              stand="ten tokens a file"),
        *(Input(f"{stand}, length", GO_MOD, "a/a.go", GO, "function length for Go (", "go", stand=stand)
              for stand in FAILED_PARSES),
        Input("timed out, bodies", GO_MOD, "a/a.go", GO, "duplicate bodies for Go (tree-sitter timed out", "go",
              stand="tree-sitter times out"),
        Input("timed out, nesting", {**GO_MOD, RULES: NESTING}, "a/a.go", GO, "nesting depth for Go (tree-sitter timed",
              "go", stand="tree-sitter times out"),)),
    Row('`function length`, `duplicate bodies` or `nesting depth for <Language> (...)`', "no no", (
        Input("over the cap, no extra", GO_MOD, "a/a.go", GO, "function length for Go (install", "go", stand=CAP_NO_EXTRA),
        Input("a NUL, no extra", GO_MOD, "a/a.go", GO_NUL, "function length for Go (install", "go",
              stand="no tree-sitter"),)),
    Row('`methods per class for <Language> (...)`', "yes yes", (
        Input("classes without the extra", {**TS, RULES: METHODS}, "src/a.ts", TS_CLASS, "methods per class for",
              "typescript", stand="no tree-sitter"),
        Input("classes timed out", {**TS, RULES: METHODS}, "src/a.ts", TS_CLASS, "methods per class for", "typescript",
              stand="the class walk times out"),
        Input("no classes named", {**TS, RULES: METHODS}, "src/a.ts", TS_CLASS, "names no classes", "typescript",
              stand="the worker names no classes"),
        Input("classes with an error", {**TS, RULES: METHODS}, "src/a.ts", TS_CLASS, "could not read all of this file",
              "typescript", stand="the class walk leaves an error"),)),
    Row("`<check> for <Language> (the code's brackets or quoting do not close ...)`", "yes yes", (
        *(Input(f"brackets, {language}", {}, rel, code, "brackets do not close after line", language)
              for language, (rel, code) in OPEN_BRACKETS.items()),
        Input("quoting", GO_MOD, "a/a.go", GO + "var s = `open\nfunc G() {}\n", "naming for Go (the code's quoting", "go"),)),
    Row('`implicit globals ...`', "yes yes", (
        Input("opaque load", {RULES: R_GLOBALS}, "a.R", R_LOAD, "implicit globals after line 1", "r", old="x <- 1\n"),
        Input("opaque load in a new file", {RULES: R_GLOBALS, "b.R": "y <- 1\n"}, "a.R", R_LOAD,
              "implicit globals after line 1", "r"),
        Input("sourced files", {RULES: R_GLOBALS, "b.R": "clean <- 1\n", "c.R": "y <- 1\n"}, "a.R", R_SOURCES,
              "implicit globals (more than", "r", old="source(\"c.R\")\n", stand="no sourced file"),)),
    Row('`implicit globals ...`', "no yes", (
        Input("opaque load in the first file", {RULES: R_GLOBALS}, "a.R", R_LOAD, "implicit globals after line 1", "r"),
        Input("sourced files of a new file", {RULES: R_GLOBALS, "b.R": "clean <- 1\n", "c.R": "y <- 1\n"}, "a.R",
              R_SOURCES, "implicit globals (more than", "r", stand="no sourced file"),
        Input("sourced files, source() new in the code", {RULES: R_GLOBALS, "b.R": "clean <- 1\n", "c.R": "y <- 1\n"}, "a.R",
              R_SOURCES, "implicit globals (more than", "r", old="\n", stand="no sourced file"),)),
    Row('`implicit globals ...`', "no no", (
        Input("opaque load in a package", {**R_FILES, RULES: R_GLOBALS}, "R/f.R", R_LOAD, "implicit globals", "r", old=R_CODE),
        Input("opaque load in a test file", {**R_FILES, RULES: R_GLOBALS}, "tests/testthat/test-a.R", R_LOAD,
              "implicit globals", "r", old="x <- 1\n"),)),
    Row('`cannot read <file>: ...` of the project detection', "yes yes", (
        Input("detect_composer not read", {"composer.json": None}, "src/A.php", PHP_A, "to tell the project's languages"),
        Input("solution not read", {"App.sln": None, "src/App.csproj": "<Project />\n"}, "src/A.cs", "class A {}\n",
              "to tell the project's languages"),
        Input("gradle_head not read", {"settings.gradle.kts": "include(\"app\")\n", "app/build.gradle.kts": "",
              "app/src/main/kotlin/B.kt": "class B\n"}, "app/src/main/kotlin/A.kt", "class A\n",
              "it is treated as application code", stand="the build script is refused"),)),
    Row('a link, a manifest or a Rust `use` the scan recorded', "yes yes", (
        _refused("composer", "composer.json", {RULES: LAYERS, "src/B.php": PHP_B}, "src/A.php", PHP_A, "php"),
        _refused("msbuild", "src/App.csproj", {RULES: LAYERS, "src/B.cs": "class B {}\n"}, "src/A.cs", "class A {}\n",
              "csharp"),
        _refused("swift_manifest", "Package.swift", {RULES: LAYERS, "Sources/App/b.swift": "\n"}, "Sources/App/a.swift",
              "func f() {}\n", "swift"),
        _refused("pbxproj", "App.xcodeproj/project.pbxproj", {RULES: LAYERS, "App/b.swift": "\n"}, "App/a.swift",
              "func f() {}\n", "swift"),
        Input("first PHP file, Rust", {**RUST, "composer.json": None, RULES: LAYERS}, "src/A.php", PHP_A,
              "to resolve PHP imports", "php,rust"),
        Input("link, a body compared", {RULES: LAYERS}, "src/a.py", PY, "core/away.py", "python", link="py"),
        Input("a Go file in no layer", {"go.mod": None}, "a/a.go", GO, "go.mod", "go"),
        Input("link, a file in no layer", {}, "src/A.java", "class A {}\n", "core/away.java", "java", link="java"),
        Input("a manifest, methods on", {"package.json": None, "src/b.ts": "export {};\n", RULES: METHODS}, "src/a.ts",
              TS_CLASS, "package.json", "typescript"),
        Input("link, methods on", {RULES: METHODS}, "src/A.java", "class A {}\n", "core/away.java", "java",
              link="java"),
        _refused("cargo_manifest", "Cargo.toml", {"src/lib.rs": "pub mod x;\n", RULES: LAYERS}, "src/x.rs",
              "pub struct X;\n", "rust"),
        Input("a Rust use of another file", {**RUST, RULES: LAYERS, "src/m.rs": f"use {TREE};\n"}, "src/x.rs",
              "pub struct X;\n", TREE_LONG, "rust"),
        Input("a Rust use, for a Python file", {**RUST_PY, RULES: LAYERS + CONTENT_OFF, "src/m.rs": f"use {TREE};\n"},
              "src/a.py", PY, TREE_LONG, "python,rust"),
        Input("link, a project with Rust", {**RUST_PY, RULES: LAYERS + CONTENT_OFF}, "src/a.py", PY, "core/away.py",
              "python,rust", link="py"),
        Input("a manifest, content refused", {"package.json": None, RULES: LAYERS}, "src/a.js", "const REFUSED = 1;\n",
              "package.json", "javascript", stand="the scan refuses the content"),
        Input("a Go manifest, content refused", {"go.mod": None, RULES: LAYERS}, "a/a.go", GO + "var REFUSED = 1\n",
              "go.mod", "go", stand="the scan refuses the content"),
        Input("first PHP file, a Python link", {RULES: LAYERS}, "src/A.php", PHP_A, "core/away.py", "php,python", link="py"),
        Input("first PHP file, a Go manifest", {"go.mod": None, "a/a.go": GO, RULES: LAYERS}, "src/A.php", PHP_A, "go.mod", "php,go"),
        Input("first PHP file", {"composer.json": None, RULES: LAYERS}, "src/A.php", PHP_A, "to resolve PHP imports", "php"),
        Input("first C# file", {"src/App.csproj": None, RULES: LAYERS}, "src/A.cs", "class A {}\n", "src/App.csproj",
              "csharp"),
        Input("first Swift file", {"Package.swift": None, RULES: LAYERS}, "Sources/App/a.swift", "func f() {}\n",
              "Package.swift", "swift"),
        Input("first TypeScript file, methods on", {"package.json": None, RULES: METHODS}, "src/a.ts", TS_CLASS,
              "package.json", "typescript"),
        Input("link, no body compared", {RULES: LAYERS + CONTENT_OFF}, "src/a.py", PY, "core/away.py", "python",
              link="py"),
        Input("link, Rust, exempt from the edges", {**RUST_PY, RULES: LAYERS + CONTENT_OFF + EXEMPT_EDGES}, "src/a.py", PY,
              "core/away.py", "python,rust", link="py"),
        Input("a manifest, JavaScript", {"package.json": None, RULES: LAYERS}, "src/a.js", "export const a = 1;\n",
              "package.json", "javascript"),
        Input("link, Java", {RULES: LAYERS}, "src/A.java", "class A {}\n", "core/away.java", "java", link="java"),
        Input("link, Kotlin", {RULES: LAYERS}, "src/A.kt", "class A\n", "core/away.kt", "kotlin", link="kt"),
        _refused("go_mod", "go.mod", _GO_LAYER, "a/a.go", GO, "go"),
        _refused("go_work", "go.work", {**GO_MOD, **_GO_LAYER}, "a/a.go", GO, "go"),
        _refused("compile_db", "compile_commands.json", _CPP_LAYER, "src/a.cpp", "int f() { return 1; }\n", "cpp"),
        _refused("js_manifest", "package.json", {RULES: LAYERS}, "src/a.ts", "export const a = 1;\n", "typescript"),
        _refused("js_config", "tsconfig.json", {**TS, RULES: LAYERS}, "src/a.ts", "export const a = 1;\n", "typescript"),
        _refused("r_description", "DESCRIPTION", {"NAMESPACE": "export(f)\n", RULES: LAYERS}, "R/f.R", R_CODE, "r"),
        _refused("r_namespace", "NAMESPACE", {"DESCRIPTION": R_FILES["DESCRIPTION"], RULES: LAYERS}, "R/f.R", R_CODE,
              "r"),
        _refused("renv_lock", "renv.lock", {**R_FILES, RULES: LAYERS}, "R/f.R", R_CODE, "r"),
        _refused("rbuildignore", ".Rbuildignore", {**R_FILES, RULES: LAYERS}, "R/f.R", R_CODE, "r"),
        Input("an R pattern not used", {**R_FILES, ".Rbuildignore": "(\n", RULES: LAYERS}, "R/f.R", R_CODE,
              "is not a regular expression Headrace can read", "r"),
        Input("a manifest, methods on, a test file", {"package.json": None, "src/b.ts": "export {};\n", RULES: METHODS},
              "src/a.test.ts", TS_CLASS, "package.json", "typescript"),
        Input("link, methods on, a test file", {RULES: METHODS}, "src/test/java/A.java", "class A {}\n", "core/away.java", "java",
              link="java"),
        Input("link, methods on, a generated file", {RULES: METHODS}, "src/A.java",
              "// Generated by x. DO NOT EDIT.\nclass A {}\n", "core/away.java", "java", link="java"),)),
    Row('a link, a manifest or a Rust `use` the scan recorded', "no yes", (
        Input("first PHP file, the step off", {"composer.json": None, RULES: LAYERS + STEP_OFF}, "src/A.php", PHP_A,
              "to resolve PHP imports", "php"),
        Input("first PHP file, Rust, the step off", {**RUST, "composer.json": None, RULES: LAYERS + STEP_OFF}, "src/A.php", PHP_A,
              "to resolve PHP imports", "php,rust"),
        Input("first C# file, the step off", {"src/App.csproj": None, RULES: LAYERS + STEP_OFF}, "src/A.cs", "class A {}\n",
              "src/App.csproj", "csharp"),
        Input("first Swift file, the step off", {"Package.swift": None, RULES: LAYERS + STEP_OFF}, "Sources/App/a.swift",
              "func f() {}\n", "Package.swift", "swift"),
        Input("first TypeScript file, the step off", {"package.json": None, RULES: LAYERS + STEP_OFF}, "src/a.ts", TS_CLASS,
              "package.json", "typescript"),)),
    Row('a cut in the code itself', "yes yes", (
        Input("own Rust use", {**RUST, RULES: LAYERS}, "src/x.rs", f"use {TREE};\n", "src/x.rs: the use tree", "rust",
              old="pub struct X;\n"),
        Input("own Rust use, another cut", {**RUST, RULES: LAYERS, "src/m.rs": f"use {TREE};\n"}, "src/x.rs",
              f"use {TREE};\n", "src/x.rs: the use tree", "rust", old="pub struct X;\n"),
        Input("own text the lexer cannot read", {RULES: LAYERS}, "src/a.py", PARTNERS["src/p/b.py"],
              "is nested more than", "python", stand="the lexer reads one f-string deep"),
        Input("own Rust use on disk, the step off", {**RUST, RULES: LAYERS + STEP_OFF}, "src/x.rs", f"use {TREE};\n// c\n",
              "src/x.rs: the use tree", "rust", old=f"use {TREE};\n"),
        Input("own Rust use, the step off", {**RUST, RULES: LAYERS + STEP_OFF}, "src/x.rs", f"use {TREE};\n",
              "src/x.rs: the use tree", "rust", old="pub struct X;\n"),
        Input("own PHP use", {**COMPOSER, RULES: LAYERS, "src/B.php": PHP_B}, "src/A.php", PHP_LONG, USE_LONG, "php",
              old=PHP_A),
        Input("own C++ #if", {**CPP, "src/b.hpp": "\n"}, "src/a.hpp", DEEP_INCLUDE, IF_DEEP, "cpp", old="\n"),
        Input("own PHP use, another cut", {**COMPOSER, **RUST, RULES: LAYERS, "src/B.php": PHP_B, "src/C.php": PHP_LONG_C},
              "src/A.php", PHP_LONG, "src/A.php: the statement", "php,rust", old=PHP_A),
        Input("own PHP use, a comment", {**COMPOSER, **RUST, RULES: LAYERS, "src/B.php": PHP_B}, "src/A.php",
              PHP_LONG + "// c\n", USE_LONG, "php,rust", old=PHP_LONG),
        Input("own PHP use, the step off", {**COMPOSER, **RUST, RULES: LAYERS + STEP_OFF, "src/B.php": PHP_B},
              "src/A.php", PHP_LONG, USE_LONG, "php,rust", old=PHP_A),
        Input("own C++ #if, the step off", {**CPP, **RUST, RULES: LAYERS + STEP_OFF, "src/b.hpp": "\n"}, "src/a.hpp",
              DEEP_INCLUDE, IF_DEEP, "cpp,rust", old="\n"),
        Input("own #if, no include", {**CPP, **RUST}, "src/a.hpp", DEEP, IF_DEEP, "cpp,rust", old="\n"),
        Input("own #if, no include, no Rust", CPP, "src/a.hpp", DEEP, IF_DEEP, "cpp", old="\n"),
        Input("own Swift #if", SWIFT, "Sources/App/a.swift", _nested(65, "class Widget {}"), IF_DEEP, "swift", old="\n"),
        Input("own qualified name", CPP, "src/a.cpp", "namespace a {\n" * 65 + "int f();\n" + "}\n" * 65,
              "the limit of a qualified name", "cpp", old="\n"),
        Input("own Swift #if, Rust", {**SWIFT, **RUST}, "Sources/App/a.swift", _nested(65, "class Widget {}"), IF_DEEP,
              "swift,rust", old="\n"),
        Input("own PHP use, Rust", {**COMPOSER, **RUST, RULES: LAYERS, "src/B.php": PHP_B}, "src/A.php", PHP_LONG,
              USE_LONG, "php,rust", old=PHP_A),
        Input("own C++ #if, Rust", {**CPP, **RUST, "src/b.hpp": "\n"}, "src/a.hpp", DEEP_INCLUDE, IF_DEEP, "cpp,rust",
              old="\n"),)),
    Row('a cut the forbidden patterns check met', "yes yes", (
        Input("custom pattern, unlexed", {RULES: LAYERS + CONTENT_OFF + "forbidden_patterns:\n  custom:\n    - id: z\n"
              "      regex: zork\n      message: no\n"}, "src/a.py",
              "SHOWN = f\"{f'{1}'}\"\n", "is nested more than", "python", stand="the lexer reads one f-string deep"),
        Input("definitions of a heavy file", READERS["cpp-own-definitions"][0], "src/a.cpp",
              READERS["cpp-own-definitions"][0]["src/a.cpp"], READERS["cpp-own-definitions"][3], "cpp", old="\n"),
        Input("a full loader of PyYAML", DANGEROUS_ON, "src/a.py", YAML_FULL,
              "passed as PyYAML 5.4 and later build it", "python"),
        Input("a Loader the check cannot name", DANGEROUS_ON, "src/a.py", YAML_LOADER,
              "is not one the check can name", "python"),)),
    Row('another file too heavy to walk', "yes yes", (
        *tuple(
              Input(f"heavy neighbour, {name}", READERS[name][0], READERS[name][1], READERS[name][0][READERS[name][1]],
              READERS[name][3], name, old="\n") for name in ("rust", "cpp", "swift")),)),
    Row("another file's `#if`", "yes yes", (
        Input("partner #if", {**CPP, "src/a.cpp": DEEP}, "src/b.cpp", WIDGET, IF_DEEP, "cpp", old="\n"),
        Input("partner #if, Rust", {**CPP, **RUST, "src/a.cpp": DEEP}, "src/b.cpp", WIDGET, IF_DEEP, "cpp,rust",
              old="\n"),
        Input("partner Swift #if", {**SWIFT, "Sources/App/a.swift": _nested(65, "class Widget {}")},
              "Sources/App/b.swift", "class Widget {}\n", IF_DEEP, "swift", old="\n"),
        Input("partner #if with an include, Rust", {**CPP, **RUST, "src/a.hpp": DEEP_INCLUDE}, "src/b.hpp", WIDGET,
              IF_DEEP, "cpp,rust", old="\n"),)),
    Row("another file whose code Headrace's lexer cannot read", "yes yes", (
        Input("partner unlexed", {**PARTNERS, RULES: LAYERS}, "src/p/a.py", FIRST, "src/p/b.py: an f-string", "python",
              stand="the lexer reads one f-string deep"),)),
    Row('the search of a Rust file through glob uses', "yes yes", (
        Input("own glob search", GLOBS, "src/b.rs", USES_THING, "layer dependencies and forbidden packages for Rust",
              "rust", old="pub struct Other;\n", stand="three steps of a glob search"),)),
    Row('the dependency edges', "yes no", (
        Input("edges, several cuts", {**many_files(2), RULES: LAYERS}, "src/n.rs", "pub struct N;\n", COUNTED, "rust"),
        Input("edges, one glob search", GLOBS, "src/b.rs", USES_THING, GLOB_EDGE, "rust", old="pub struct Other;\n",
              stand="three steps of a glob search"),
        Input("edges, one PHP use", {**COMPOSER, **RUST, RULES: LAYERS, "src/A.php": PHP_LONG}, "src/B.php", PHP_USES,
              USE_LONG, "php,rust", old=PHP_B),
        Input("edges, one C++ #if", {**CPP, **RUST, "src/a.hpp": _nested(65, '#include "b.hpp"')}, "src/b.hpp",
              '#include "c.hpp"\n', IF_DEEP, "cpp,rust", old="\n"),
        Input("edges, a function more", {**many_files(2), RULES: LAYERS}, "src/x.rs",
              many_files(2)["src/x.rs"] + "fn g() {}\n", COUNTED, "rust", old=many_files(2)["src/x.rs"]),
        Input("edges, content refused", {**COMPOSER, RULES: LAYERS, "src/A.php": PHP_LONG,
              "src/C.php": PHP_LONG_C}, "src/B.php",
              PHP_B + "const REFUSED = 1;\n", COUNTED, "php", old=PHP_B, stand="the scan refuses the content"),
        Input("edges, one glob search of another file", {**GLOBS, "src/b.rs": USES_THING}, "src/a0.rs",
              "pub struct T0;\npub fn g() {}\n", GLOB_EDGE, "rust", old="pub struct T0;\n", stand="three steps of a glob search"),
        Input("edges, PHP uses", {**COMPOSER, RULES: LAYERS, "src/A.php": PHP_LONG,
              "src/C.php": PHP_LONG_C}, "src/B.php", PHP_USES, COUNTED,
              "php", old=PHP_B),
        Input("edges, one PHP use, no Rust", {**COMPOSER, RULES: LAYERS, "src/A.php": PHP_LONG}, "src/B.php", PHP_USES,
              USE_LONG, "php", old=PHP_B),
        Input("edges, latin-1", {**many_files(2), "pyproject.toml": "", RULES: LAYERS}, "src/a.py", LATIN, COUNTED,
              "python,rust", old=PY, encoding="latin-1"),
        Input("edges, latin-1 in UTF-8", {**many_files(2), "pyproject.toml": "", RULES: LAYERS}, "src/a.py", LATIN,
              COUNTED, "python,rust", old=PY),
        Input("edges, latin-1, no Rust", {**COMPOSER, "pyproject.toml": "", RULES: LAYERS, "src/A.php": PHP_LONG,
              "src/C.php": PHP_LONG_C}, "src/a.py", LATIN, COUNTED, "python,php", old=PY,
              encoding="latin-1"),)),
    Row('the dependency edges', "no no", (
        Input("edges, a comment", {**many_files(2), RULES: LAYERS}, "src/x.rs", many_files(2)["src/x.rs"] + "// c\n",
              COUNTED, "rust", old=many_files(2)["src/x.rs"]),
        Input("edges, a number", {**many_files(2), "pyproject.toml": "", RULES: LAYERS}, "src/a.py",
              PY.replace("1", "2"), COUNTED, "python,rust", old=PY),
        Input("edges, the step off", {**many_files(2), RULES: LAYERS + STEP_OFF},
              "src/n.rs", "pub struct N;\n", COUNTED, "rust"),
        Input("edges, exempt", {**many_files(2), RULES: LAYERS + "exemptions:\n  - pattern: src/n.rs\n    reason: why\n"
              "    checks: [dependency_cycle]\n"}, "src/n.rs", "pub struct N;\n", COUNTED, "rust"),
        Input("edges, a syntax error", {**many_files(2), "pyproject.toml": "", RULES: LAYERS}, "src/a.py", "def (\n",
              COUNTED, "python,rust", old=PY),
        Input("edges, a NUL", {**many_files(2), **GO_MOD, RULES: LAYERS}, "a/a.go", GO_NUL, COUNTED, "go,rust",
              old=GO),
        Input("edges, a heavy import", {**many_files(2), **GO_MOD, RULES: LAYERS}, "a.go", HEAVY_GO, COUNTED, "go,rust",
              old=GO),)),
    Row('`<file>: the scan cannot read this content ...`', "yes no", (
        Input("content refused", {RULES: LAYERS}, "src/a.py", PY + "REFUSED = 1\n", UNREAD, "python", old=PY,
              stand="the scan refuses the content"),
        Input("content refused, Go", {**GO_MOD, RULES: LAYERS}, "a/a.go", GO + "var REFUSED = 1\n", UNREAD, "go",
              old=GO, stand="the scan refuses the content"),
        Input("content refused, latin-1", {RULES: LAYERS}, "src/a.py", "# coding: latin-1\nREFUSED = '\u00e9'\n", UNREAD,
              "python", old=PY, stand="the scan refuses the content", encoding="latin-1"),)),
    Row('`<file>: the scan cannot read this content ...`', "no no", (
        Input("a syntax error", {RULES: LAYERS}, "src/a.py", "def (\n", UNREAD, "python", old=PY),
        Input("a NUL", {**GO_MOD, RULES: LAYERS}, "a/a.go", GO_NUL, UNREAD, "go", old=GO),
        Input("a heavy import", {**GO_MOD, RULES: LAYERS}, "a.go", HEAVY_GO, UNREAD, "go", old=GO),)),
    Row('it cannot be determined whether a cycle is new', "yes no", (
        Input("an old cycle through an unread file", {RULES: LAYERS, "b.py": "import a\n"}, "a.py", "import b\n" + PY,
              "it cannot be determined whether", "python", old="import b\n" + PY.replace("()", "(")),)),
    Row('a merge conflict still open in the text offered', "yes no", (
        Input("a conflict still open", {RULES: LAYERS}, "src/a.js", conflict("export const a = 1;\n", "export const a = 3;\n"),
              "still holds a merge conflict in the text offered", "javascript",
              old=conflict("export const a = 1;\n", "export const a = 2;\n")),)),
    Row('a name too heavy to walk in the code itself', "no no", (
        *(Input(f"heavy name, {name}", {}, rel, code, "for this language", language)
              for name, (language, rel, code) in HEAVY.items()),)),
)
# ---------- where the lines come from: what holds the table to be whole ----------

# The rows of budgets.TABLE: the input whose line is that row's cut, or why no line of its own can be measured
MANIFEST = "said by the reader of a manifest, on the road of the manifest not read: "
BUDGET_ROWS = {
    "yaml aliases": MANIFEST + "js_manifest not read", "swift bound arrays": MANIFEST + "swift_manifest not read",
    "xcode model": MANIFEST + "pbxproj not read", "rust use trees": "own Rust use",
    "rust statements": "said as a Rust use tree is: own Rust use", "php statements": "own PHP use",
    "names": "heavy neighbour, swift", "qualified names": "heavy neighbour, cpp", "#if depth": "own C++ #if",
    "qualified segments": "own qualified name", "tree-sitter record text": "no line: the record names its own cut",
    "local values": "no line yet: no family's check asks the reader of local values",
    "python string nesting": "own text the lexer cannot read",
    # the bounds of the view of a side of git (cli_side_view); tests/test_views_conform.py has the cases that reach them
    "steps of a side's walk": "no line yet: no check asks a side of git",
    "tree objects of a side": "no line yet: no check asks a side of git",
    "trees a side reads": "no line yet: no check asks a side of git",
}
_RULES = "a setting of the rules not read"
_COMMAND = "not of a file's check: "
# (module, function): (how many calls there hand a line or a cut on, the inputs that pass through it or why none does).
# The calls are found by tests/test_lines_of_skipped_checks.py (_producers): a new one fails there until it has its row
PRODUCERS = {
    ("budgets.py", "say_over_budget"): (1, "BUDGET_ROWS"),
    ("budgets.py", "say_cut"): (1, "BUDGET_ROWS"),
    ("budgets.py", "say"): (1, ("heavy neighbour, cpp",)),
    ("budgets.py", "symbols_of_another_file"): (1, ("heavy neighbour, cpp",)),
    ("checkers/coverage_languages.py", "_cpp_needs_no_test"): (1, ("heavy neighbour, cpp",)),
    ("checkers/coverage_languages.py", "_swift_program_module"): (2, ("heavy neighbour, swift",)),
    ("checkers/dangerous_calls/local_values.py", "_cut"): (1, "BUDGET_ROWS"),
    ("checkers/dependency.py", "check"): (1, ("own glob search",)),
    ("checkers/duplication.py", "check_content"): (2, ("nested bodies", "partner unlexed")),
    ("checkers/duplication_families.py", "_name_the_cuts_of"): (1, ("partner #if", "partner Swift #if")),
    ("checkers/patterns.py", "__init__"): (1, _RULES),
    ("checkers/patterns.py", "_say_step_not_run"): (1, ("a full loader of PyYAML", "a Loader the check cannot name")),
    ("checkers/r_globals.py", "check"): (2, ("opaque load", "sourced files")),
    ("checkers/regex_probe.py", "admit_custom_patterns"): (4, _RULES),
    ("cli_cycles.py", "_carry"): (1, _COMMAND + "pre-commit and check --base"),
    ("cli_cycles.py", "note_no_commit"): (1, _COMMAND + "pre-commit"),
    ("cli_init_notes.py", "layer_inference_notes"): (3, _COMMAND + "headrace init"),
    ("config_enforcement.py", "_read_enforcement_section"): (1, _RULES),
    ("config_enforcement.py", "_settings"): (3, _RULES),
    ("config_enforcement.py", "_usable_rules"): (2, _RULES),
    ("config_infer.py", "infer_cpp_naming"): (1, _COMMAND + "the proposals of generate_rules"),
    ("config_infer.py", "unnamed_layer_notes"): (1, _COMMAND + "the proposals of generate_rules"),
    ("config_not_read.py", "_added"): (1, ("a key not read",)),
    ("config_not_read.py", "add_not_read_notes"): (1, ("a key not read",)),
    ("config_proposal_names.py", "_targets"): (1, _COMMAND + "the proposals of generate_rules"),
    ("config_size.py", "said_at"): (1, _RULES),
    ("config_size.py", "_inherited_said"): (1, _RULES),
    ("core.py", "make_result"): (1, ("a key not read",)),
    ("core.py", "_checked_source"): (3, ("brackets, rust", "not made", "a syntax error")),
    ("core.py", "_hand_open_conflict"): (1, ("a conflict still open",)),
    ("core.py", "_heavy_result"): (1, ("heavy name, php",)),
    ("core.py", "_entry_in_hand"): (1, ("own PHP use", "own qualified name")),
    ("core_baseline.py", "_apply_baseline"): (1, ("baseline unusable", "baseline missing")),
    ("core_class_methods.py", "size_step"): (1, ("methods off", "classes timed out")),
    ("core_class_methods.py", "_no_records"): (1, ("no classes named",)),
    ("core_cycles.py", "_check_cycles"): (3, ("edges, several cuts", "edges, one glob search", "a stated name keeps a cycle open")),
    ("core_cycles.py", "_hand_unread_entry"): (1, ("content refused",)),
    ("core_cycles.py", "_hand_undetermined"): (1, ("an old cycle through an unread file",)),
    ("core_directory.py", "_combined"): (1, _COMMAND + "the result of a directory"),
    ("core_directory_summary.py", "report_skips"): (1, _COMMAND + "headrace report"),
    ("core_families.py", "_cpp_disk_definitions"): (3, ("definitions of a heavy file",)),
    ("core_language_notes.py", "kinds_unread_notes"): (2, ("kinds unread",)),
    ("core_report.py", "suggest_refactoring"): (1, _COMMAND + "the suggestions"),
    ("core_second_opinion.py", "taken"): (1, ("opinion without a program",)),
    ("core_second_opinion.py", "_opinion_asked"): (1, ("opinion of other files",)),
    ("core_skips.py", "_say_stated"): (1, ("a stated name takes an import", "a stated name without effect", "two stated roots")),
    ("core_skips.py", "_said_left_out"): (1, ("switched off by a file",)),
    ("core_skips.py", "_over_cap_result"): (1, ("over the cap, exempted",)),
    ("core_skips.py", "_language_skips"): (13, ("generated", "no layers", "no layers for the cycles", "no layer",
                                                "no default layer", "no checks of the language")),
    ("core_skips.py", "_check_content"): (1, ("no extra, bodies", "timed out, bodies")),
    ("core_skips.py", "_check_size"): (1, ("no extra", "tree-sitter times out, length")),
    ("core_skips.py", "_shape_notes"): (1, ("a shape",)),
    ("guard.py", "project_map"): (1, ("link, a file in no layer",)),
    ("guard_checks.py", "naming_skips"): (1, _COMMAND + "check_naming"),
    ("js_workspaces.py", "_mapping"): (1, "BUDGET_ROWS"),
    ("project_map.py", "_say_edge_cuts"): (1, ("a Rust use of another file",)),
    ("python_syntax.py", "mask_python"): (1, ("custom pattern, unlexed",)),
    ("python_syntax.py", "say_unlexed"): (1, ("custom pattern, unlexed",)),
    ("r_manifests.py", "_name_in_result"): (1, ("an R pattern not used",)),
    ("repository_files.py", "_hand"): (1, ("go_mod not read",)),
    ("repository_files.py", "_said"): (2, ("link, a file in no layer",)),
    ("repository_files.py", "not_held_record"): (1, ("link, a file in no layer",)),
    ("result_notes.py", "check_in_hand"): (1, "the collector itself"),
    ("result_notes.py", "cut"): (1, "the collector itself"),
    ("rust_lints.py", "_file_lints"): (2, ("heavy neighbour, rust",)),
    ("scanning.py", "project_map"): (1, ("link, a file in no layer",)),
    ("source_decoding.py", "_masked_by_python"): (1, ("own text the lexer cannot read",)),
    ("swift_package_files.py", "_read_manifest"): (1, "BUDGET_ROWS"),
    ("swift_package_files.py", "_over_budget_warning"): (1, "BUDGET_ROWS"),
    ("tools/check_tools.py", "_verdict"): (2, _COMMAND + "the MCP tool check_dependency"),
    ("tools/scan_tools.py", "with_not_read_notes"): (1, _COMMAND + "the MCP tools of the scan"),
}
INPUTS = {item.name: (row, item) for row in ROWS for item in row.inputs}
assert len(INPUTS) == sum(len(row.inputs) for row in ROWS), "two inputs of one name"


# ---------- the measure ----------

def _write(root, item: Input, content: Optional[str], encoding: str = "utf-8"):
    checked = f"{item.below}/{item.rel}" if item.below else item.rel
    root.mkdir(parents=True)
    for rel, text in {**item.files, checked: content}.items():
        path = root / rel
        if text is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode(encoding if rel == checked else "utf-8"))
        elif rel != checked:
            path.mkdir(parents=True)
    return root / item.below if item.below else root


def answers(item: Input, place, prepare=lambda root: None):
    """The two Answers for an input, of code about to be written and then of the file on disk, measured in projects
    made under place (the module's docstring); prepare(root) is called for each project before it is asked (a link,
    the host's consent)"""
    from headrace import Headrace, python_syntax
    from headrace.core_second_opinion_host import reset
    found = []
    for state, content, encoding in (("new", item.old, "utf-8"), ("disk", item.code, item.encoding)):
        root = _write(place / state / "p", item, content, encoding)
        prepare(root)

        def asked():
            python_syntax.lex.cache_clear()
            reset()
            return Headrace(str(root), language=item.language)
        guard = asked()
        result = guard.check_new_code(item.rel, item.code) if state == "new" else guard.check_file(item.rel)
        as_written = None
        if state == "disk" and saved_otherwise(item):
            written = asked().check_new_code(item.rel, item.code)
            as_written = [str(line) for line in written.skipped_checks], list(written.skips)
        guard = guard if item.one_object else asked()
        lines, records = guard._skipped_checks_and_skips(item.rel, item.code)
        found.append(Answer([str(line) for line in result.skipped_checks], list(result.skips),
                            [str(line) for line in lines], list(records), as_written))
    python_syntax.lex.cache_clear()
    return tuple(found)


def cells(item: Input, found) -> str:
    """The cells of an input as measured: whether its line stands in the check, for new code and on disk"""
    return " ".join("yes" if any(item.said in line for line in answer.check) else "no" for answer in found)
