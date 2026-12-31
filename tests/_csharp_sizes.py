"""The shared header of the C# function-length tests: the samples, the expected records, the fake parsers
and the helpers that tests/test_csharp_sizes.py and tests/test_csharp_sizes_check.py use (split out of
tests/test_csharp_sizes.py; the grammar fixture stays defined in each test file)."""
import os
import time

import pytest

from headrace import Headrace, tree_sitter_parser

INSTALL_NOTE = ("function length for C# "
                "(install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
TOO_LARGE_NOTE = "function length for C# (file larger than HEADRACE_TREE_SITTER_MAX_KB)"
UNREADABLE_NOTES = {1: "function length for C# (tree-sitter could not read 1 function of this file)",
                    2: "function length for C# (tree-sitter could not read 2 functions of this file)"}
CS_FILE = "src/App/Service.cs"
CSPROJ = '<Project Sdk="Microsoft.NET.Sdk" />\n'

SOURCE = (
    "using System;\n"                                   # 1
    "namespace App.Services\n"                          # 2
    "{\n"                                               # 3
    "    public abstract class Base\n"                  # 4
    "    {\n"                                           # 5
    "        [Obsolete]\n"                              # 6
    "        [Description(\"a\")]\n"                    # 7
    "        public\n"                                  # 8
    "        int Serve(int x)\n"                        # 9
    "        {\n"                                       # 10
    "            int Local(int y)\n"                    # 11
    "            {\n"                                   # 12
    "                return y + 1;\n"                   # 13
    "            }\n"                                   # 14
    "            Func<int, int> f = z => z * 2;\n"      # 15
    "            return Local(f(x));\n"                 # 16
    "        }\n"                                       # 17
    "\n"                                                # 18
    "        protected abstract int Shape();\n"         # 19
    "\n"                                                # 20
    "        public Base() { }\n"                       # 21
    "\n"                                                # 22
    "        ~Base()\n"                                 # 23
    "        {\n"                                       # 24
    "        }\n"                                       # 25
    "\n"                                                # 26
    "        public static Base operator +(Base a, Base b) => a;\n"  # 27
    "\n"                                                # 28
    "        public int Value\n"                        # 29
    "        {\n"                                       # 30
    "            get\n"                                 # 31
    "            {\n"                                   # 32
    "                int InGet() => 1;\n"               # 33
    "                return InGet();\n"                 # 34
    "            }\n"                                   # 35
    "        }\n"                                       # 36
    "\n"                                                # 37
    "        public string Name() =>\n"                 # 38
    "            \"base\";\n"                           # 39
    "\n"                                                # 40
    "        public void @event() { }\n"                # 41
    "    }\n"                                           # 42
    "\n"                                                # 43
    "    public interface INamed\n"                     # 44
    "    {\n"                                           # 45
    "        string Label();\n"                         # 46
    "        string Twice() => Label() + Label();\n"    # 47
    "    }\n"                                           # 48
    "}\n"                                               # 49
)
RECORDS = [("Serve", 9, 9), ("Local", 11, 4), ("Base", 21, 1), ("~Base", 23, 3), ("InGet", 33, 1), ("Name", 38, 2),
           ("event", 41, 1), ("Twice", 47, 1)]
FUNCTIONS = ["Serve", "Local", "Shape", "Base", "~Base", "operator+", "InGet", "Name", "event", "Label", "Twice"]
# The abstract and interface methods without a body (Shape, Label) and the operator are not measured
MEASURED = {"Serve": 9, "Local": 4, "Base": 1, "~Base": 3, "InGet": 1, "Name": 2, "event": 1, "Twice": 1}
UNMEASURED = {name: 0 for name in MEASURED}

# A file of top-level statements with local functions
PROGRAM = (
    "using System;\n"                                   # 1
    "\n"                                                # 2
    "int Top(int a)\n"                                  # 3
    "{\n"                                               # 4
    "    return a;\n"                                   # 5
    "}\n"                                               # 6
    "Console.WriteLine(Top(1));\n"                      # 7
    "static int Other() => 2;\n"                        # 8
)
# The C# 14 extension block (an extension_declaration from tree-sitter-c-sharp version 0.24.0, a constructor named
# extension before it)
EXTENSION = (
    "public static class Ext\n"                         # 1
    "{\n"                                               # 2
    "    extension(string s)\n"                         # 3
    "    {\n"                                           # 4
    "        public bool IsBlank() => s.Length == 0;\n" # 5
    "        public static string Make()\n"             # 6
    "        {\n"                                       # 7
    "            return \"\";\n"                        # 8
    "        }\n"                                       # 9
    "    }\n"                                           # 10
    "}\n"                                               # 11
)

# An error on two lines of Bad: the method gets no record, the methods around it keep theirs
TWO_ERROR_LINES = (
    "class C {\n"                                       # 1
    "    void Good() {\n"                               # 2
    "        return;\n"                                 # 3
    "    }\n"                                           # 4
    "    void Bad() {\n"                                # 5
    "        int x = 1 +* 2;\n"                         # 6
    "        int y = 3 +* 4;\n"                         # 7
    "    }\n"                                           # 8
    "    void After() {\n"                              # 9
    "        return;\n"                                 # 10
    "    }\n"                                           # 11
    "}\n"                                               # 12
)
# A brace left open in Bad: an error node takes in the class, so Good and Bad lie inside it and have no record
UNCLOSED_BRACE = (
    "class C {\n"                                       # 1
    "    void Good() {\n"                               # 2
    "        return;\n"                                 # 3
    "    }\n"                                           # 4
    "    void Bad() {\n"                                # 5
    "        if (x) {\n"                                # 6
    "            return;\n"                             # 7
    "    }\n"                                           # 8
    "    void After() {\n"                              # 9
    "        return;\n"                                 # 10
    "    }\n"                                           # 11
    "}\n"                                               # 12
)
# An error confined to one line of a long method: its length stays right
ONE_LINE_ERROR = ("class C {\n    void Big() {\n" + "        x++;\n" * 28 + "        int y = 1 +* 2;\n"
                  + "        x++;\n" * 28 + "    }\n}\n")
# C# 12 and 13 forms: primary constructors, collection expressions, required and init, raw strings
MODERN = (
    "public class User(string first)\n"                 # 1
    "{\n"                                               # 2
    "    public required string Last { get; init; }\n"  # 3
    "    public int[] Items { get; } = [1, 2, 3];\n"    # 4
    "    public string Make(params ReadOnlySpan<int> values)\n"  # 5
    "    {\n"                                           # 6
    "        var raw = \"\"\"\n"                        # 7
    "            raw text\n"                            # 8
    "            \"\"\";\n"                             # 9
    + "        first += raw;\n" * 50 +                  # 10-59
    "        return first;\n"                           # 60
    "    }\n"                                           # 61
    "}\n"                                               # 62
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
    """Stands in for a parser that has the C# grammar while its worker process reports none"""

    def grammar_installed(self, file_path):
        return file_path.endswith(".cs")


@pytest.fixture
def no_tree_sitter(monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())


# range_percent 0: these tests measure function lengths at the hard edge of a written limit (design A gives a
# range above a limit; tests/test_size_limits_by_family.py holds it)
RULES = "size:\n  max_function_lines: 50\n  range_percent: 0\ntest_presence:\n  enabled: false\n"


def _project(tmp_path, files, rules=RULES):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "App.csproj").write_text(CSPROJ, encoding="utf-8")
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


def _method(name, lines, head="    public void"):
    """A C# method of the given number of lines, from the line of its name to the closing brace"""
    return f"{head} {name}()\n    {{\n" + "        x++;\n" * (lines - 3) + "    }\n"


def _class(*members, name="T"):
    return f"public class {name}\n{{\n" + "".join(members) + "}\n"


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


def _records(code, path="a.cs"):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file(path, code)
    return [(f["name"], f["line"], f["length"]) for f in result.functions]
