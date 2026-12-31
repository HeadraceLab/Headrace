"""The shared header of the Swift function-length tests: the samples, the expected records, the fake
parsers and the helpers that tests/test_swift_sizes.py and tests/test_swift_sizes_check.py use
(split out of tests/test_swift_sizes.py; the grammar fixture stays defined in each test file)."""
import os
import time

import pytest

from headrace import Headrace, tree_sitter_parser

INSTALL_NOTE = ("function length for Swift "
                "(install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
TOO_LARGE_NOTE = "function length for Swift (file larger than HEADRACE_TREE_SITTER_MAX_KB)"
LOAD_FAILED_NOTE = ("function length for Swift (the tree-sitter extra is installed, but its Swift grammar could not be "
                    "loaded: tree-sitter 0.25 or newer is required)")
UNREADABLE_NOTES = {1: "function length for Swift (tree-sitter could not read 1 function of this file)",
                    2: "function length for Swift (tree-sitter could not read 2 functions of this file)"}
SWIFT_FILE = "Sources/App/Service.swift"
MANIFEST = "// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: \"App\")\n"

SOURCE = (
    "import Foundation\n"                                       # 1
    "\n"                                                        # 2
    "public final class Service {\n"                            # 3
    "    @MainActor\n"                                          # 4
    "    @discardableResult\n"                                  # 5
    "    public func serve(_ x: Int) -> Int {\n"                # 6
    "        func local(_ y: Int) -> Int {\n"                   # 7
    "            return y + 1\n"                                # 8
    "        }\n"                                               # 9
    "        let f = { (z: Int) in z * 2 }\n"                   # 10
    "        return local(f(x))\n"                              # 11
    "    }\n"                                                   # 12
    "\n"                                                        # 13
    "    init() { }\n"                                          # 14
    "\n"                                                        # 15
    "    deinit {\n"                                            # 16
    "        print(\"bye\")\n"                                  # 17
    "    }\n"                                                   # 18
    "\n"                                                        # 19
    "    subscript(i: Int) -> Int {\n"                          # 20
    "        get { i }\n"                                       # 21
    "        set { }\n"                                         # 22
    "    }\n"                                                   # 23
    "\n"                                                        # 24
    "    static func == (a: Service, b: Service) -> Bool { true }\n"  # 25
    "\n"                                                        # 26
    "    var value: Int {\n"                                    # 27
    "        func inGetter() -> Int { 1 }\n"                    # 28
    "        return inGetter()\n"                               # 29
    "    }\n"                                                   # 30
    "\n"                                                        # 31
    "    func `default`() { }\n"                                # 32
    "}\n"                                                       # 33
    "\n"                                                        # 34
    "public protocol Named {\n"                                 # 35
    "    func label() -> String\n"                              # 36
    "    subscript(i: Int) -> Int { get }\n"                    # 37
    "    init(name: String)\n"                                  # 38
    "}\n"                                                       # 39
    "\n"                                                        # 40
    "extension Named {\n"                                       # 41
    "    func twice() -> String { label() + label() }\n"        # 42
    "}\n"                                                       # 43
    "\n"                                                        # 44
    "func free() {\n"                                           # 45
    "}\n"                                                       # 46
)
# The operator's record (==) matches no declared function: the regex side never hands operators over
RECORDS = [("serve", 6, 7), ("local", 7, 3), ("init", 14, 1), ("deinit", 16, 3), ("subscript", 20, 4), ("==", 25, 1),
           ("inGetter", 28, 1), ("default", 32, 1), ("twice", 42, 1), ("free", 45, 2)]
DECLARED = [(name, line) for name, line, _ in RECORDS if name != "=="]
FUNCTIONS = ["serve", "local", "init", "deinit", "subscript", "==", "inGetter", "default", "label", "subscript", "init",
             "twice", "free"]
# The protocol requirements without a body (label, the protocol subscript and init) and the operator are not measured
MEASURED = {"serve": 7, "local": 3, "init": 1, "deinit": 3, "subscript": 4, "inGetter": 1, "default": 1, "twice": 1,
            "free": 2}
UNMEASURED = {name: 0 for name in MEASURED}

# An error on two lines of bad (two MISSING nodes at the empty tuple argument, swift-nio's promise.succeed(())): the
# function gets no record, the functions around it keep theirs
TWO_ERROR_LINES = (
    "struct C {\n"                                      # 1
    "    func good() {\n"                               # 2
    "        return\n"                                  # 3
    "    }\n"                                           # 4
    "    func bad() {\n"                                # 5
    "        promise.succeed(())\n"                      # 6
    "        promise.succeed(())\n"                      # 7
    "    }\n"                                           # 8
    "    func after() {\n"                              # 9
    "        return\n"                                  # 10
    "    }\n"                                           # 11
    "}\n"                                               # 12
)
# A brace left open in bad: the grammar closes bad at the last brace and reads after as its local function, as the
# regex side does, so every function is read
UNCLOSED_BRACE = (
    "struct C {\n"                                      # 1
    "    func good() {\n"                               # 2
    "        return\n"                                  # 3
    "    }\n"                                           # 4
    "    func bad() {\n"                                # 5
    "        if x {\n"                                  # 6
    "            return\n"                              # 7
    "    }\n"                                           # 8
    "    func after() {\n"                              # 9
    "        return\n"                                  # 10
    "    }\n"                                           # 11
    "}\n"                                               # 12
)
# An error confined to one line of a long function: the empty tuple as an argument (swift-nio's promise.succeed(()))
ONE_LINE_ERROR = ("struct C {\n    func big() {\n" + "        x += 1\n" * 28 + "        promise.succeed(())\n"
                  + "        x += 1\n" * 28 + "    }\n}\n")
# An attribute wrapped in #if hasAttribute (SE-0367): error nodes on the directive lines, the function is read
HAS_ATTRIBUTE = (
    "struct S {\n"                                      # 1
    "    #if hasAttribute(retroactive)\n"               # 2
    "    @retroactive\n"                                # 3
    "    #endif\n"                                      # 4
    "    func run() {\n"                                # 5
    + "        x += 1\n" * 53 +                         # 6-58
    "    }\n"                                           # 59
    "}\n"                                               # 60
)
# Modern forms the grammar reads without an error: typed throws, parameter packs, if expressions, macros, package
# access, consuming parameters, ~Copyable
MODERN = (
    "@freestanding(expression) macro stringify<T>(_ value: T) -> (T, String) = #externalMacro(module: \"M\", "
    "type: \"S\")\n"                                    # 1
    "package struct Box<each T>: ~Copyable {\n"         # 2
    "    package func make(_ v: consuming Int) throws(MyError) -> Int {\n"  # 3
    "        let y = if v > 0 { 1 } else { 2 }\n"       # 4
    + "        v += y\n" * 50 +                         # 5-54
    "        return v\n"                                # 55
    "    }\n"                                           # 56
    "}\n"                                               # 57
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

    def load_failure(self, file_path):
        return None

    def parse_file(self, file_path, content):
        raise AssertionError("tree-sitter is not installed")


class _GrammarOnlyHere(_NoTreeSitter):
    """Stands in for a parser that has the Swift grammar while its worker process reports none"""

    def grammar_installed(self, file_path):
        return file_path.endswith(".swift")


class _GrammarRefused(_NoTreeSitter):
    """Stands in for a parser whose tree-sitter refuses the Swift grammar for its language version"""

    def load_failure(self, file_path):
        return "tree-sitter 0.25 or newer is required" if file_path.endswith(".swift") else None


@pytest.fixture
def no_tree_sitter(monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())


# range_percent 0: these tests measure function lengths at the hard edge of a written limit (design A gives a
# range above a limit; tests/test_size_limits_by_family.py holds it)
RULES = "size:\n  max_function_lines: 50\n  range_percent: 0\ntest_presence:\n  enabled: false\n"


def _project(tmp_path, files, rules=RULES):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "Package.swift").write_text(MANIFEST, encoding="utf-8")
    # A Package.swift marks a Swift project only with a .swift source within three levels (the C++ milestone)
    (root / "Sources" / "Main").mkdir(parents=True)
    (root / "Sources" / "Main" / "main.swift").write_text("", encoding="utf-8")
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


def _func(name, lines, head="    func"):
    """A Swift function of the given number of lines, from the line of its name to the closing brace"""
    return f"{head} {name}() {{\n" + "        x += 1\n" * (lines - 2) + "    }\n"


def _type(*members, name="T", kind="struct"):
    return f"{kind} {name} {{\n" + "".join(members) + "}\n"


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


def _records(code, path="a.swift"):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file(path, code)
    return [(f["name"], f["line"], f["length"]) for f in result.functions]


def _regex(code):
    from headrace.swift_symbols import swift_symbols
    return [(f.base, f.line) for f in swift_symbols(code).functions if f.has_body and f.kind != "operator"]
