"""The shared header of the Java and Kotlin function-length tests: the samples, the expected records, the fake
parser, the notes and the helpers that tests/test_jvm_sizes.py and its parts use (split out of
tests/test_jvm_sizes.py; the fixtures that skip without tree-sitter stay defined in each test file)."""
import os
import sys
import time
from pathlib import Path

import pytest

from headrace import tree_sitter_parser

ROOT = Path(__file__).resolve().parents[1]
SRC = str(ROOT / "src")


def _pyproject_extra():
    if sys.version_info >= (3, 11):
        import tomllib
    else:  # pragma: no cover - 3.10 uses tomli
        tomllib = pytest.importorskip("tomli")
    with open(ROOT / "pyproject.toml", "rb") as f:
        return [item.lower() for item in tomllib.load(f)["project"]["optional-dependencies"]["tree-sitter"]]


def _matrix_tree_sitter_deps():
    script = (ROOT / "scripts" / "test-matrix.sh").read_text(encoding="utf-8")
    start = script.index("TS_DEPS=(")
    return script[start:script.index(")", start)].split()


# A worker process that cannot import the Kotlin grammar: the real worker script with tree_sitter_kotlin hidden
HIDE_KOTLIN = """
import importlib.abc, sys
class _Hide(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] == "tree_sitter_kotlin":
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
sys.meta_path.insert(0, _Hide())
"""


# ---------- 2. The tree-sitter records of Java and Kotlin functions ----------

JAVA = (
    "package com.acme.shop;\n"                              # 1
    "\n"                                                    # 2
    "import java.util.List;\n"                              # 3
    "\n"                                                    # 4
    "public class Cart {\n"                                 # 5
    "    private final List<String> items;\n"               # 6
    "\n"                                                    # 7
    "    @Inject\n"                                         # 8
    "    public Cart(List<String> items) {\n"               # 9
    "        this.items = items;\n"                         # 10
    "    }\n"                                               # 11
    "\n"                                                    # 12
    "    @Override\n"                                       # 13
    "    @Deprecated\n"                                     # 14
    "    public String toString() {\n"                      # 15
    "        Runnable r = () -> {\n"                        # 16
    "            System.out.println(items);\n"              # 17
    "        };\n"                                          # 18
    "        return new Object() {\n"                       # 19
    "            public String toString() {\n"              # 20
    "                return \"cart\";\n"                    # 21
    "            }\n"                                       # 22
    "        }.toString();\n"                               # 23
    "    }\n"                                               # 24
    "\n"                                                    # 25
    "    public record Line(String sku, int count) {\n"     # 26
    "        public Line {\n"                               # 27
    "            if (count < 0) {\n"                        # 28
    "                throw new IllegalArgumentException();\n"  # 29
    "            }\n"                                       # 30
    "        }\n"                                           # 31
    "    }\n"                                               # 32
    "\n"                                                    # 33
    "    interface Listener {\n"                            # 34
    "        void changed();\n"                             # 35
    "    }\n"                                               # 36
    "}\n"                                                   # 37
)
JAVA_SYMBOLS = {
    "functions": ["Cart", "toString", "Line", "changed"],
    "classes": ["Cart", "Line", "Listener"],
    "top_level_functions": [],
    "nested_functions": {},
    "own_function_lines": {},
}
# From the line of the name to the closing brace: the annotations before a method are not part of it, and the lambda
# and the anonymous class inside toString count towards it
JAVA_MEASURED = {"Cart": 3, "toString": 10, "Line": 5, "changed": 1}

KOTLIN = (
    "package com.acme.shop\n"                               # 1
    "\n"                                                    # 2
    "import kotlin.math.max\n"                              # 3
    "\n"                                                    # 4
    "@JvmName(\"totalOf\")\n"                               # 5
    "fun total(prices: List<Int>): Int {\n"                 # 6
    "    fun clamp(x: Int): Int {\n"                        # 7
    "        return max(x, 0)\n"                            # 8
    "    }\n"                                               # 9
    "    val sum = prices.sumOf { clamp(it) }\n"            # 10
    "    return sum\n"                                      # 11
    "}\n"                                                   # 12
    "\n"                                                    # 13
    "fun String.shout() = uppercase() + \"!\"\n"            # 14
    "\n"                                                    # 15
    "class Basket(val owner: String) {\n"                   # 16
    "    constructor() : this(\"nobody\")\n"                # 17
    "\n"                                                    # 18
    "    @Test\n"                                           # 19
    "    fun `adds two numbers`() {\n"                      # 20
    "        println(owner)\n"                              # 21
    "    }\n"                                               # 22
    "\n"                                                    # 23
    "    companion object {\n"                              # 24
    "        fun empty(): Basket =\n"                       # 25
    "            Basket()\n"                                # 26
    "    }\n"                                               # 27
    "}\n"                                                   # 28
)
KOTLIN_SYMBOLS = {
    "functions": ["total", "clamp", "shout", "adds two numbers", "empty"],
    "classes": ["Basket", "Companion"],
    "top_level_functions": ["total", "shout"],
    # total holds the named local function clamp: a container, judged by its own lines (7 - 3)
    "nested_functions": {"total": 1},
    "own_function_lines": {"total": 4},
}
KOTLIN_MEASURED = {"total": 7, "clamp": 3, "shout": 1, "adds two numbers": 3, "empty": 2}


# ---------- 3. Scan entries ----------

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


@pytest.fixture
def no_tree_sitter(monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())


# range_percent 0: these tests measure function lengths at the hard edge of a written limit (design A gives a
# range above a limit; tests/test_size_limits_by_family.py holds it)
RULES = "size:\n  max_function_lines: 50\n  range_percent: 0\ntest_presence:\n  enabled: false\n"


def _project(tmp_path, files, rules=RULES, marker="pom.xml"):
    """A Java project (pom.xml) or, with marker settings.gradle.kts, a Kotlin project"""
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / marker).write_text("", encoding="utf-8")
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


# ---------- 4. The function length check ----------

INSTALL_NOTES = {
    "java": ("function length for Java (install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
             "with pip install, pipx install --force or uv tool install)"),
    "kotlin": ("function length for Kotlin "
               "(install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
               "with pip install, pipx install --force or uv tool install)"),
}
TOO_LARGE_NOTES = {"java": "function length for Java (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
                   "kotlin": "function length for Kotlin (file larger than HEADRACE_TREE_SITTER_MAX_KB)"}
JAVA_FILE, KOTLIN_FILE = "src/main/java/a/A.java", "src/main/kotlin/a/B.kt"


def _java(*methods):
    """A Java class whose first method starts on line 4"""
    return "package a;\n\npublic class A {\n" + "".join(methods) + "}\n"


def _java_method(name, lines, annotations=()):
    """A method of the given number of lines from its name to the closing brace, after its annotations"""
    head = "".join(f"    @{annotation}\n" for annotation in annotations)
    return head + f"    void {name}() {{\n" + "        x++;\n" * (lines - 2) + "    }\n"


def _kotlin(*functions):
    """A Kotlin file whose first function starts on line 3"""
    return "package a\n\n" + "".join(functions)


def _kotlin_container(name, lines, local_lines):
    """A fun of the given number of lines whose body starts with a local fun of local_lines lines"""
    local = "    fun local() {\n" + "        x++\n" * (local_lines - 2) + "    }\n"
    return f"fun {name}() {{\n" + local + "    x++\n" * (lines - local_lines - 2) + "}\n"


def _sizes(result):
    return [(v.line, v.message, v.severity) for v in result.violations
            if v.type == "size" and v.message.startswith(("function ", "container function "))]


def _checks(guard, rel, code):
    (guard.project_path / rel).parent.mkdir(parents=True, exist_ok=True)
    (guard.project_path / rel).write_text(code, encoding="utf-8")
    return guard.check_file(rel), guard.check_new_code(rel, code)


def _guard(tmp_path, rules=RULES, marker="pom.xml"):
    from headrace import Headrace
    return Headrace(str(_project(tmp_path, {}, rules=rules, marker=marker)))
