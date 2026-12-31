"""The shared header of the PHP function-length tests: the samples, the expected records, the fake
parsers and the helpers that tests/test_php_sizes.py and tests/test_php_sizes_check.py use
(split out of tests/test_php_sizes.py; the grammar fixture stays defined in each test file)."""
import os
import time

import pytest

from headrace import Headrace, tree_sitter_parser

INSTALL_NOTE = ("function length for PHP "
                "(install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
TOO_LARGE_NOTE = "function length for PHP (file larger than HEADRACE_TREE_SITTER_MAX_KB)"
UNREADABLE_NOTES = {1: "function length for PHP (tree-sitter could not read 1 function of this file)",
                    2: "function length for PHP (tree-sitter could not read 2 functions of this file)"}
PHP_FILE = "src/Service.php"
COMPOSER = '{"autoload": {"psr-4": {"App\\\\": "src/"}}}'

SOURCE = (
    "<?php\n"                                           # 1
    "namespace App;\n"                                  # 2
    "\n"                                                # 3
    "interface Named\n"                                 # 4
    "{\n"                                               # 5
    "    public function label(): string;\n"            # 6
    "}\n"                                               # 7
    "\n"                                                # 8
    "abstract class Base implements Named\n"            # 9
    "{\n"                                               # 10
    "    /**\n"                                         # 11
    "     * Serve.\n"                                   # 12
    "     */\n"                                         # 13
    "    #[Route('/a')]\n"                              # 14
    "    #[Deprecated]\n"                               # 15
    "    public\n"                                      # 16
    "    static function\n"                             # 17
    "    serve(int $x): int\n"                          # 18
    "    {\n"                                           # 19
    "        $f = function ($y) {\n"                    # 20
    "            return $y + 1;\n"                      # 21
    "        };\n"                                      # 22
    "        $g = fn ($z) => $z * 2;\n"                 # 23
    "        return $f($g($x));\n"                      # 24
    "    }\n"                                           # 25
    "\n"                                                # 26
    "    abstract protected function shape(): int;\n"   # 27
    "\n"                                                # 28
    "    public function name(): string\n"             # 29
    "    {\n"                                           # 30
    "        return 'base';\n"                          # 31
    "    }\n"                                           # 32
    "}\n"                                               # 33
    "\n"                                                # 34
    "function helper(): int\n"                          # 35
    "{\n"                                               # 36
    "    function inner(): int { return 1; }\n"         # 37
    "    return inner();\n"                             # 38
    "}\n"                                               # 39
    "\n"                                                # 40
    "$anon = new class {\n"                             # 41
    "    public function handle(): void {}\n"           # 42
    "};\n"                                              # 43
)
RECORDS = [("serve", 18, 8), ("name", 29, 4), ("helper", 35, 5), ("inner", 37, 1), ("handle", 42, 1)]
SYMBOLS = {
    "functions": ["label", "serve", "shape", "name", "helper", "inner", "handle"],
    "classes": ["Named", "Base"],
    "top_level_functions": ["helper"],
    "nested_functions": {},
    "own_function_lines": {},
}
# The abstract and interface methods (label, shape) have no body: no length, measured or not
MEASURED = {"serve": 8, "name": 4, "helper": 5, "inner": 1, "handle": 1}
UNMEASURED = {name: 0 for name in MEASURED}

# An error on two lines of bad: the function gets no record, the functions around it keep theirs
TWO_ERROR_LINES = (
    "<?php\n"                                           # 1
    "function good() {\n"                               # 2
    "    return 1;\n"                                   # 3
    "}\n"                                               # 4
    "function bad() {\n"                                # 5
    "    $x = 1 +* 2;\n"                                # 6
    "    $y = 3 +* 4;\n"                                # 7
    "}\n"                                               # 8
    "function after() {\n"                              # 9
    "    return 3;\n"                                   # 10
    "}\n"                                               # 11
)
# A brace left open in bad: the error node takes in the whole file, and bad has no node of its own
UNCLOSED_BRACE = (
    "<?php\n"                                           # 1
    "function good() {\n"                               # 2
    "    return 1;\n"                                   # 3
    "}\n"                                               # 4
    "function bad() {\n"                                # 5
    "    if ($x) {\n"                                   # 6
    "        return 2;\n"                               # 7
    "}\n"                                               # 8
    "function after() {\n"                              # 9
    "    return 3;\n"                                   # 10
    "}\n"                                               # 11
)
# An error confined to one line of a long function: its length stays right
ONE_LINE_ERROR = ("<?php\nfunction big() {\n" + "    $x += 1;\n" * 28 + "    $y = 1 +* 2;\n" + "    $x += 1;\n" * 28
                  + "}\n")
# PHP 8.4: property hooks, asymmetric visibility, new without parentheses around it
PHP_84 = (
    "<?php\n"                                           # 1
    "final class User\n"                                # 2
    "{\n"                                               # 3
    "    public private(set) string $first = '';\n"     # 4
    "    public string $full {\n"                       # 5
    "        get => $this->first . '!';\n"              # 6
    "        set (string $value) { $this->first = $value; }\n"  # 7
    "    }\n"                                           # 8
    "    public function make(): int\n"                 # 9
    "    {\n"                                           # 10
    + "        $a = new Foo()->bar();\n" * 55 +         # 11-65
    "        return 1;\n"                               # 66
    "    }\n"                                           # 67
    "}\n"                                               # 68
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
    """Stands in for a parser that has the PHP grammar while its worker process reports none"""

    def grammar_installed(self, file_path):
        return file_path.endswith(".php")


@pytest.fixture
def no_tree_sitter(monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())


# range_percent 0: these tests measure function lengths at the hard edge of a written limit (design A gives a
# range above a limit; tests/test_size_limits_by_family.py holds it)
RULES = "size:\n  max_function_lines: 50\n  range_percent: 0\ntest_presence:\n  enabled: false\n"


def _project(tmp_path, files, rules=RULES):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "composer.json").write_text(COMPOSER, encoding="utf-8")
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


def _php_fn(name, lines, head="function"):
    """A PHP function of the given number of lines, from the line of its name to the closing brace"""
    return f"{head} {name}() {{\n" + "    $x += 1;\n" * (lines - 2) + "}\n"


def _file(*functions):
    return "<?php\n" + "".join(functions)


def _with_closure(name, lines, closure_lines):
    """A PHP function of the given number of lines whose body holds a closure of closure_lines lines"""
    closure = "    $h = function () {\n" + "        $x += 1;\n" * (closure_lines - 2) + "    };\n"
    return f"function {name}() {{\n" + closure + "    $h();\n" + "    $x += 1;\n" * (lines - closure_lines - 3) + "}\n"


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


def _records(code, path="a.php"):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file(path, code)
    return [(f["name"], f["line"], f["length"]) for f in result.functions]
