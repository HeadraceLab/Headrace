"""Without the tree-sitter extra, a JavaScript, TypeScript, Go, Java, Kotlin, Rust, PHP, C++, Swift or C# file in which
no function is recognized gets no note of the kinds of function it may hold: only the parser can tell. That silence is
not hidden: the result says that the file was read by the own reader alone (`analysis_mode` `own`, and the `Analysis: own reader` line
of the text output), and GUIDE lists the case as a known silence (the designer's Part 0 of 2026-12-04; the lead's
ruling 3 of round 3 on KN-1). With the extra the same file names its kind and was read by both."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from conformance.language_note_projects import write
from headrace import tree_sitter_parser

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
SRC = Path(__file__).resolve().parent.parent / "src"
README = Path(__file__).resolve().parent.parent / "docs/GUIDE.md"

# family -> (its marker, the function-less file, its text, the kind's note with the extra)
FILES = {
    # JavaScript and TypeScript since the stream js-kinds (their twelve kinds named from the tree with the extra)
    "javascript": ({"package.json": "{}\n"}, "src/a.js", "run(() => 1);\n",
                   "function length for JavaScript/TypeScript (callbacks at module level are not measured)"),
    "typescript": ({"package.json": "{}\n"}, "src/a.ts", "export default (a: number) => a;\n",
                   "function length for JavaScript/TypeScript (export default arrows are not measured)"),
    "go": ({"go.mod": "module a\n"}, "a.go", "package a\n\nvar F = func() int { return 1 }\n",
           "function length for Go (function literals at package level are not measured)"),
    "java": ({"pom.xml": "<project/>\n"}, "src/main/java/S.java",
             "class S {\n    static {\n        System.out.println(1);\n    }\n}\n",
             "function length for Java (static initializers are not measured)"),
    "kotlin": ({"build.gradle.kts": "\n"}, "src/main/kotlin/A.kt", "val f = { 1 }\n",
               "function length for Kotlin (lambdas at top level are not measured)"),
    "rust": ({"Cargo.toml": "[package]\nname = \"a\"\n"}, "src/lib.rs", "const F: fn() -> i32 = || 1;\n",
             "function length for Rust (closures in consts are not measured)"),
    "php": ({"composer.json": "{}\n"}, "src/a.php", "<?php\n$f = function () { return 1; };\n",
            "function length for PHP (closures at file level are not measured)"),
    "cpp": ({"CMakeLists.txt": "project(a)\n"}, "src/a.cpp", "auto f = [] { return 1; };\n",
            "function length for C++ (lambdas at namespace level are not measured)"),
    "swift": ({"Package.swift": "// swift-tools-version:5.9\n"}, "Sources/App/main.swift", "print(1)\n",
              "function length for Swift (statements of top-level code are not measured)"),
    "csharp": ({"a.csproj": "<Project/>\n"}, "Program.cs", "System.Console.WriteLine(1);\n",
               "function length for C# (top-level statements are not measured)"),
}
KNOWN_SILENCE = (
    "- **Kinds of function without the `tree-sitter` extra: a known silence**: without the extra, a Go, Java, "
    "Kotlin, Rust, PHP, C++, Swift, or C# file in which no function is recognized gets no note of the kinds of function "
    "it may hold, and a JavaScript or TypeScript file none of the twelve kinds the extra names (its methods of classes "
    "are noted by the own reader), since only the parser can tell whether it holds one; its result says that the file "
    "was read by the own "
    "reader alone (`analysis_mode` is `own`, and the outputs for a person print `Analysis: own reader`), and with the "
    "extra the same file names the kinds it holds (a JavaScript or TypeScript file, those of the twelve).")


def _check(root: Path, rel: str, fmt: str) -> str:
    done = subprocess.run([sys.executable, "-m", "headrace", "check", rel, "--no-baseline", "--format", fmt], cwd=root,
                          capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(SRC)})
    return done.stdout


@pytest.mark.parametrize("family", sorted(FILES))
def test_a_function_less_file_says_which_reader_read_it(family, tmp_path):
    marker, rel, text, kind_note = FILES[family]
    root = write(tmp_path, {**marker, rel: text,
                            ".headrace/rules.yaml": f"language: {family}\ntest_presence:\n  enabled: false\n"})
    data = json.loads(_check(root, rel, "json"))
    lines = _check(root, rel, "text").splitlines()
    length = [note for note in data["skipped_checks"] if note.startswith("function length")]
    if HAS_TREE_SITTER:
        assert data["analysis_mode"] == "own+tree-sitter" and length == [kind_note], data
        assert not [line for line in lines if line.startswith("Analysis:")], lines
    else:  # the known silence: no note of the kind, and the reader said
        assert data["analysis_mode"] == "own" and length == [], data
        assert "Analysis: own reader" in lines, lines


def test_readme_lists_the_known_silence():
    assert KNOWN_SILENCE in README.read_text(encoding="utf-8")
