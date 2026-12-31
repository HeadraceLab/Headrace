"""Kotlin reads an import only where the language has one: in the import list of the file's header (the grammar's
kotlinFile and script: shebangLine? NL* fileAnnotation* packageHeader importList, then the first top-level object
or statement). One function gives a Kotlin file's imports (kotlin_symbols.kotlin_imports), and every reader of
Kotlin imports asks it.

The fault this holds closed (repair line rf3, its third look, F1; ledger N-49): "import <name>" at the start of ANY
line was read as an import. A ${...} hole read as code (answer 5 of 2026-12-12) can start a line with an infix call
on a variable named import (a soft keyword, an ordinary identifier outside the header); the false import then hid
java.lang.Runtime, and a real Runtime.getRuntime().exec(c) elsewhere in the file was no longer reported, where main
reports it. The same code on a line of its own was misread on main too.

The other half: the header must never end early on an honest file, for that would lose real imports. Where the
boundary cannot tell, it reads on."""
import ast
import pathlib

import pytest

import headrace
from headrace import Headrace
from headrace.jvm_symbols import jvm_symbols


def _imports(code):
    return [i.name for i in jvm_symbols(code, "kotlin").imports]


# ---------- no import outside the header ----------

@pytest.mark.parametrize("code", [
    'package a\nval s = """${\nimport to bar}"""\n',
    'package a\nval s = "${\nimport to bar}"\n',
    'package a\nval s = """${\nimport `in` bar}"""\n',
], ids=["raw-string", "regular-string", "backticked-infix"])
def test_a_line_of_a_multi_line_hole_that_starts_with_import_is_no_import(code):
    """The look's probe_multiline_hole.py: a hole's code is a statement's, after the header"""
    assert _imports(code) == []


def test_a_line_that_starts_with_import_after_the_first_declaration_is_no_import():
    """The own-line twin of the hole (main reads the import "to" here: a difference from main that is the mend)"""
    assert _imports("package a\nval x =\nimport to bar\n") == []


def test_an_import_after_a_semicolon_after_the_first_statement_is_no_import():
    assert _imports("package a\nimport b.C\nval x = 1; import d.E\n") == ["b.C"]


EXEC = "package com.acme.lib\nfun r(c: String) = Runtime.getRuntime().exec(c)\n"
HOLE_TAIL = "infix fun Int.Runtime(o: Int) = o\nval import = 1\nval s = {q}${{\nimport `Runtime` 2}}{q}\n"


def _dangerous(tmp_path, code):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / "build.gradle.kts").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text("forbidden_patterns:\n  dangerous_calls: true\n",
                                                    encoding="utf-8")
    result = Headrace(str(root)).check_new_code("src/main/kotlin/com/acme/lib/Run.kt", code)
    return sorted(v.message for v in result.violations if v.type == "pattern")


@pytest.mark.parametrize("quote", ['"""', '"'], ids=["raw-string", "regular-string"])
def test_a_false_import_in_a_hole_does_not_hide_a_real_dangerous_call(tmp_path, quote):
    """The look's probe_lost_exec.py: the exec is reported with the hole as without it, as on main"""
    alone = _dangerous(tmp_path, EXEC)
    assert any("Runtime.exec" in message for message in alone), alone
    assert _dangerous(tmp_path, EXEC + HOLE_TAIL.format(q=quote)) == alone


# ---------- the header never ends early on an honest file ----------

@pytest.mark.parametrize("code, imports", [
    ("#!/usr/bin/env kotlin\nimport a.B\nimport c.D\n\nprintln(B)\n", ["a.B", "c.D"]),
    ('@file:Suppress(\n    "UNUSED",\n    "UNCHECKED_CAST"\n)\n@file:JvmName("Ids")\n\npackage p\n\nimport a.B\n'
     "class X\n", ["a.B"]),
    ('@file:[JvmName("Ids")\n  Suppress("X")]\npackage p\nimport a.B\nfun f() = 1\n', ["a.B"]),
    ("@file : JvmMultifileClass\npackage p\nimport a.B\nfun f() = 1\n", ["a.B"]),
    ("/* licence\n import not.This */\npackage p\n\n// a comment\nimport a.B\n\n\n/** kdoc */\nimport c.D\n"
     "class X\n", ["a.B", "c.D"]),
    ("package p; import a.B; import c.D\nimport e.F;\nclass X\n", ["a.B", "c.D", "e.F"]),
    ("package p\nimport a.B as C\nimport d.*\nclass X\n", ["a.B", "d.*"]),
    ("package p\nimport a\n    .b.C\nimport d.E\nclass X\n", ["a", "d.E"]),
    ("package p\nimport a.B\n    as C\nimport d.E\nclass X\n", ["a.B", "d.E"]),
    ("package a\n    .b\nimport c.D\nclass X\n", ["c.D"]),
    ("import a.B\nimport c.D\n\nplugins { id(\"x\") }\n", ["a.B", "c.D"]),
    ("﻿package p\nimport a.B\nclass X\n", ["a.B"]),
    ("package p\r\nimport a.B\r\nimport c.D\r\nclass X\r\n", ["a.B", "c.D"]),
    ("package p\nimport a.`fun`.B\nclass X\n", ["a.fun.B"]),
], ids=["script-with-shebang", "file-annotation-spanning-lines", "file-annotations-in-brackets",
        "file-annotation-with-blanks", "comments-and-blank-lines", "imports-joined-by-semicolons", "alias-wildcard",
        "name-continued-on-a-line", "alias-on-a-line", "package-name-continued", "script-without-package", "bom",
        "crlf", "backticked"])
def test_every_import_of_an_honest_header_is_read(code, imports):
    assert _imports(code) == imports


def test_a_file_annotation_left_open_reads_on_to_the_end():
    """Where the boundary cannot tell (a bracket that never closes), it reads on: every line import is read, as on
    main"""
    assert _imports("@file:Suppress(\npackage p\nimport a.B\nclass X\nimport c.D\n") == ["a.B", "c.D"]


@pytest.mark.parametrize("line", ["(", ")", "}", "if (a {", "f(x, {", "x = [1, (2", "'a", "`abc", '"abc'])
def test_a_line_that_begins_no_declaration_before_the_header_is_read_on(line):
    """Code before the header that begins no declaration (a broken line, or a statement of a script): the boundary
    cannot tell it from the header's end, so it reads on, and every import after it is read, as on main (the probe of
    code that does not close, tests/test_unclosed_probe.py, puts such lines at the start of a file)"""
    assert _imports(line + "\npackage p\nimport a.B\nimport c.D\nclass X\n") == ["a.B", "c.D"]


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "a known remainder (ledger N-49; the lead's ruling of 2026-12-19, confirmed by the designer the same day): a "
    "statement before the first declaration is read on, so the line of a multi-line hole in it that starts with "
    "import is read as an import; stated in the conformance table beside the row of the absent import pair"))
def test_the_script_remainder_gives_no_false_import():
    """The input of the row KOTLIN_SCRIPT_REMAINDER of tests/conformance/lexical_forms.py (one source for both):
    only its real import is an import. Fails today (the hole's line gives the import Runtime); if it passes, the
    remainder is mended and the row's statement must go with this mark"""
    from conformance.lexical_forms import KOTLIN_SCRIPT_REMAINDER, ROWS
    row = next(row for row in ROWS if row.language == "kotlin" and row.name == KOTLIN_SCRIPT_REMAINDER)
    assert _imports(row.source) == ["a.B"]


@pytest.mark.parametrize("head", ["class", "fun", "val", "var", "object", "interface", "private fun", "internal object", "data class", "@Suppress(\"x\") val",
                                  "typealias", "enum class", "sealed interface"])
def test_a_declaration_ends_the_header(head):
    assert _imports("package p\nimport a.B\n" + head + " X\nimport c.D\n") == ["a.B"]


# ---------- one function gives a Kotlin file's imports ----------

def test_the_import_shape_is_read_by_the_one_function_that_knows_the_header():
    """Every use of kotlin_symbols._KOTLIN_IMPORT in the package (finditer, search, match ...) is in
    kotlin_symbols.kotlin_imports; the readers of Kotlin imports (the recognizer, the dangerous-call reader's aliases)
    ask that function"""
    from headrace import kotlin_symbols
    assert callable(getattr(kotlin_symbols, "kotlin_imports", None))
    package = pathlib.Path(headrace.__file__).parent
    uses = []
    for path in sorted(package.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]:
            for node in ast.walk(function):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                        and node.value.id == "_KOTLIN_IMPORT":
                    uses.append((path.relative_to(package).as_posix(), function.name))
    assert uses and set(uses) == {("kotlin_symbols.py", "kotlin_imports")}, uses
