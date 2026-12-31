"""The rule for what an unread old file may have imported, and moved, on real scans (ledger row N-439): the possible old side
holds every import that the old side could have had, whatever its unread files held that agrees with what is known of them.
For a small project of each of five families and a list of contents of one file: E, the edges of the scan with the file
whole, lies within P, what OldSide gives where the same content cannot be read, and C, its certain edges, lie within E. In the
graph of the files, and in that of the layers. Outside it stand the limits that CONFIG.md states: the five other families
(N-476), a name of an R package that a later file defines too (N-476, the second half for R), the names a Python package gives in the graph of the layers (N-490), and what the C++ index reads from the disk of
now (N-491; here the disk is the old side, so the headers it knows are the right ones).

Each content says what the graph as it was read needs for it (NEEDS): "files", an added import between files; "layers", one
between layers alone; "less", that an import it holds is taken out; "control", nothing: such a content holds only that
nothing else is wrong."""
import pytest

from headrace import Headrace, scan_cache

from old_side_unread import put

LAYERS = """layers:
  - name: one
    pattern: 'one/**'
  - name: two
    pattern: 'two/**'
"""
GTEST = "#include <gtest/gtest.h>\n"
BESIDE = {"two/other.go": "package two\n", "two/other.js": "export const other = 1;\n", "two/other.php": "<?php\n",
          "two/other.hpp": "struct Other {};\n"}
MODULE = {"go.mod": "module example.com/m\n\ngo 1.21\n"}
CMAKE = {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(demo)\n"}
PYTHON = {"one/__init__.py": "", "one/b.py": "import a\n", "two/__init__.py": "from . import c\n", "two/c.py": "from one import b\n",
          "c\u00e4.py": "X = 1\n", "top.py": "from pkg import value\nimport pkg.m\n", "pkg/__init__.py": "", "pkg/m.py": "X = 1\n"}
JS = {"one/b.js": "import './a.js';\n", "two/c/index.js": "import '../../one/b.js';\n",
      "package.json": '{"name": "demo", "workspaces": ["two/*"]}\n', "two/c/package.json": '{"name": "@demo/c"}\n'}
GO = {**MODULE, "one/b.go": "package one\n", "two/c.go": 'package two\n\nimport "example.com/m/one"\n', "two/c_test.go": "package two\n"}
CPP = {**CMAKE, "one/x.hpp": '#include "util.hpp"\n', "one/y.hpp": '#include "a/util.hpp"\n', "two/util.hpp": '#include "../one/x.hpp"\n',
       "two/deep/gadget.hpp": "struct D {};\n", "one/w.hpp": "struct W {};\n", "two/z.hpp": '#include "w.hpp"\n',
       "two/back.hpp": '#include "a\\\\util.hpp"\n', "two/slash.hpp": '#include "./sub/../util.hpp/."\n'}


def _py(text):
    return text + "\n\ndef broken(:\n    pass\n"


def _bad(text):
    """An undecodable byte in a name of the code"""
    return text.encode("utf-8") + b"int bad\xff;\n"


def _go_bad(text):
    return text.encode("utf-8") + b"\nvar bad\xff = 1\n"


# the .h rule: C++ is not the first language, and two/util.h lies under no C++ root, so the scan leaves it out and the index knows it
LEFT_OUT = {"cpp/CMakeLists.txt": CMAKE["CMakeLists.txt"], "one/CMakeLists.txt": CMAKE["CMakeLists.txt"], "one/x.cpp": '#include "util.h"\n',
            "one/__init__.py": "", "one/m.py": "X = 1\n", "two/__init__.py": "", "two/p.py": "from one import m\n", "two/util.h": "struct U {};\n"}
# one -> two hangs on what two/util.hpp holds
INTO = {**CMAKE, "one/x.hpp": '#include "util.hpp"\n', "one/w.hpp": "struct W {};\n", "two/z.hpp": '#include "w.hpp"\n'}
OUT_OF_SCOPE = {**INTO, "two/util.hpp": "struct U {};\n"}
SCOPE = "scope: ['one/**', 'a/**', 'two/z.hpp']\n"

# two/R/x.R uses f of the package pa, and two/R/y.R a name of it that is not exported
R_SCRIPTS = {"one/b.R": 'source("one/a.R")\n', "two/c.R": "c1 <- 1\n", "two/doc.Rmd": "```{r}\nd <- 1\n```\n"}
R_PACKAGES = {"one/DESCRIPTION": "Package: pa\nVersion: 1.0\n", "one/NAMESPACE": "export(f)\n", "one/R/k.R": "k <- function() 1\n",
              "two/DESCRIPTION": "Package: pb\nVersion: 1.0\nImports: pa\n", "two/NAMESPACE": "export(x)\n",
              "two/R/x.R": "x <- function() pa::f()\n", "two/R/y.R": "y <- function() pa:::hidden()\n"}


def _r_bad(text):
    """A name of the code saved in latin-1"""
    return text.encode("utf-8") + b"bad <- function(df) df$\xe5lder\n"


NEEDS = ("files", "layers", "less", "control")
# name -> (language, the other files, the file, how a content is made unreadable, [(what it needs, the content)])
PROJECTS = {
    "Python": ("python", PYTHON, "one/a.py", _py, [
        ("control", "X = 1\n"), ("files", "import b\n"), ("files", "from . import b\n"), ("files", "from one import b\n"),
        ("files", "from . import nothing\n"), ("files", "from .. import top\n"), ("files", "import two\n"),
        ("files", "from two import c\n"), ("files", "from two import value\n"), ("files", "from ..two.c import value\n"),
        ("files", "import two.c\n"), ("files", "import c\u00e4\n"), ("files", "import top, pkg.m\n"),
        ("layers", "import other\nimport two.other\n"), ("files", "from pkg import *\n"),
        ("files", "if True:\n    from two import \\\n        c\n"), ("files", "import \uff42\n")]),
    "Python, a package": ("python", PYTHON, "pkg/__init__.py", _py, [
        ("control", ""), ("control", "value = 1\n"), ("files", "from . import m\n"), ("files", "from .m import *\n"),
        ("files", "import top\n"), ("control", "__path__ = []\n__all__ = ['m']\n"), ("control", "def __getattr__(name):\n    return 1\n")]),
    "Python, beside the package of the root": ("python", {"__init__.py": "import mod\n"}, "mod.py", _py, [
        ("control", "X = 1\n"), ("files", "from . import value\n")]),
    "JavaScript": ("[javascript, python, go, cpp, php]", JS, "one/a.js", _bad, [
        ("control", ""), ("files", "import './b.js';\n"), ("files", "import './b';\n"), ("files", "import '../two/c';\n"),
        ("files", "import '@demo/c';\n"), ("files", "const c = require('../two/c');\n"), ("files", "import '../two/other.js';\n"),
        ("files", "import '../two/other.go';\n"), ("files", "import '../two/other.php';\n"), ("files", "import '../two/other.hpp';\n"),
        ("files", "export * from './b.js';\n")]),
    "JavaScript, a package's entry": ("javascript", JS, "two/c/index.js", _bad, [
        ("control", ""), ("control", "export const c = 1;\n"), ("files", "export * from '../../one/b.js';\n")]),
    "Go": ("go", GO, "one/a.go", _go_bad, [
        ("control", "package one\n"), ("files", 'package one\n\nimport "example.com/m/two"\n'), ("control", "package zz\n"),
        ("control", "package main\n"), ("control", "package one_test\n"), ("control", "//go:build ignore\n\npackage one\n"),
        ("control", 'package one\n\nimport "C"\n'), ("layers", 'package one\n\nimport "example.com/m/two/other.js"\n'),
        ("files", 'package one\n\nimport "example.com/m/one"\n')]),
    "C++": ("cpp", CPP, "a/util.hpp", _bad, [
        ("control", ""), ("files", '#include "../one/x.hpp"\n'), ("files", '#include "w.hpp"\n#include <deep/gadget.hpp>\n'),
        ("control", '#include "../two/other.go"\n'), ("files", GTEST), ("files", '#include "gtest/gtest.h"\n#include "../one/x.hpp"\n'),
        ("files", "TEST(One, two) {}\n"), ("files", 'TEST_CASE("one") {}\n'), ("control", "// Generated by moc\n"),
        ("files", "#pragma once\n#ifndef A\n#include \"../one/x.hpp\"\n#endif\n"), ("files", '#include "../one/y.hpp"\n'),
        ("files", '#include "../two/util.hpp"\n'), ("files", '#include "../two/z.hpp"\n#include "../two/other.hpp"\n'),
        ("files", '#include "../two/back.hpp"\n#include "../two/slash.hpp"\n')]),
    "C++, an includer": ("cpp", CPP, "one/x.hpp", _bad, [
        ("control", ""), ("files", GTEST + '#include "util.hpp"\n'), ("files", '#include "util.hpp"\n'), ("files", '#include "z.hpp"\n')]),
    "C++, beside a header that the scan leaves out": ("[python, cpp]", LEFT_OUT, "cpp/a/util.h", _bad, [
        ("control", ""), ("files", GTEST), ("files", "TEST(One, two) {}\n")]),
    "C++, a header that an include reaches": ("cpp", INTO, "two/util.hpp", _bad, [
        ("control", "struct U {};\n"), ("less", GTEST), ("less", "TEST(One, two) {}\n"), ("files", '#include "w.hpp"\n'),
        ("files", GTEST + '#include "w.hpp"\n')]),
    "C++, beside a header outside the scope": ("cpp\n" + SCOPE.rstrip("\n"), OUT_OF_SCOPE, "a/util.hpp", _bad, [
        ("control", ""), ("layers", GTEST), ("layers", "TEST(One, two) {}\n")]),
    "R": ("r", R_SCRIPTS, "one/a.R", _r_bad, [
        ("control", "a <- 1\n"), ("files", 'source("b.R")\n'), ("files", 'source("two/c.R")\n'), ("files", 'source("../two/doc.Rmd")\n'),
        ("files", 'for (f in list.files("two", full.names = TRUE)) source(f)\n'), ("control", "library(pa)\npa::f()\n")]),
    "R, a file of a package": ("r", R_PACKAGES, "one/R/a.R", _r_bad, [
        ("control", "a <- 1\n"), ("files", "f <- function() 1\n"), ("files", "hidden <- function() 1\n"), ("files", "f <- function() pb::x()\n"),
        ("control", "other <- function() 1\n"), ("files", 'source("two/R/x.R")\n')]),
    "R, a package with a pattern": (
        "r", {**R_PACKAGES, "one/NAMESPACE": 'exportPattern("^[[:alpha:]]+")\n'}, "one/R/a.R", _r_bad, [
            ("control", "a <- 1\n"), ("files", "f <- function() 1\n"), ("control", ".f <- function() 1\n")]),
}
CASES = [pytest.param(name, number, id=f"{name}-{number}-{content[0]}")
         for name, row in PROJECTS.items() for number, content in enumerate(row[4])]


def scanned(root, language, files):
    root.mkdir()
    put(root, {".headrace/rules.yaml": f"language: {language}\ndependency_cycles:\n  layers: true\n{LAYERS}", **files})
    guard = Headrace(str(root))
    scan = guard.project_map
    return guard, scan, {each["path"]: each.get("parse_error") for each in scan["files"]}


def _edges(guard, scan):
    return set(guard._checker._cycle_edges(scan)[0]), set(guard._checker.dep_checker.layer_edges(scan))


def _needs(whole, read):
    """What the graphs as read (files, layers) need to become those of the whole file (NEEDS)"""
    (files, layers), (read_files, read_layers) = whole, read
    return "files" if files - read_files else "layers" if layers - read_layers else \
        "less" if read_files - files or read_layers - layers else "control"


@pytest.mark.parametrize("project, number", CASES)
def test_what_a_whole_file_would_have_given_lies_between_the_certain_and_the_possible(tmp_path, project, number):
    language, others, rel, unreadable, contents = PROJECTS[project]
    others, (needs, content) = {**BESIDE, **others}, contents[number]
    guard, scan, errors = scanned(tmp_path / "whole", language, {**others, rel: content})
    assert rel in errors and errors[rel] is None, errors
    whole = _edges(guard, scan)
    guard, before, errors = scanned(tmp_path / "unread", language, {**others, rel: unreadable(content)})
    assert errors[rel] is not None, errors
    unread = scan_cache.unread_old(guard._scanner.held_infos())
    assert set(unread) == {rel}
    assert _needs(whole, _edges(guard, before)) == needs
    for held, side in zip(whole, (guard._checker.old_files(before, unread, {}), guard._checker.old_layers(before, unread))):
        assert [edge for edge in sorted(held) if edge not in side.edges] == []
        assert sorted(side.certain_edges - held) == []


def test_the_contents_make_the_imports_they_are_for(tmp_path):
    """The list is not empty of what it is for: the edges out of the file, and those of others that it moves"""
    made = {}
    for name, (language, others, rel, _, contents) in PROJECTS.items():
        for number, (_, text) in enumerate(contents):
            guard, scan, _ = scanned(tmp_path / f"{len(made)}-{number}", language, {**BESIDE, **others, rel: text})
            made.setdefault(name, []).append(set(guard._checker._cycle_edges(scan)[0]))
    out = {name: {b for edges in each for a, b in edges if a == PROJECTS[name][2]} for name, each in made.items()}
    assert out["Python"] >= {"one/b.py", "one/__init__.py", "two/__init__.py", "two/c.py", "c\u00e4.py", "top.py", "pkg/m.py"}
    assert out["JavaScript"] >= {"one/b.js", "two/c/index.js", "two/other.js", "two/other.go", "two/other.php", "two/other.hpp"}
    assert out["Go"] == {"two/c.go", "two/other.go", "one/b.go"}
    assert out["C++"] == {rel for rel in {**BESIDE, **CPP} if rel.endswith(".hpp")}
    others = {name: {frozenset(edge for edge in edges if edge[0] != PROJECTS[name][2]) for edges in each} for name, each in made.items()}
    assert {name for name, each in others.items() if len(each) > 1} == {
        name for name in PROJECTS if name.startswith(("C++", "R, "))}


def _sides(tmp_path, language, files, rel):
    guard, before, errors = scanned(tmp_path / "p", language, files)
    assert errors[rel] is not None
    unread = scan_cache.unread_old(guard._scanner.held_infos())
    return guard._checker.old_files(before, unread, {}), guard._checker.old_layers(before, unread)


def test_python_is_narrowed_by_the_names_of_the_old_text(tmp_path):
    files, layers = _sides(tmp_path, "python", {**PYTHON, "one/a.py": _py("import b\n")}, "one/a.py")
    named = [rel for rel in PYTHON if ("one/a.py", rel) in files.edges]
    assert sorted(named) == sorted(["one/b.py", "one/__init__.py", "c\u00e4.py"])
    assert ("one", "two") in layers.edges  # a layer can be given to an import that reaches no file


def test_an_include_that_a_header_may_have_moved_and_no_other(tmp_path):
    files, layers = _sides(tmp_path, "cpp", {**CPP, "a/util.hpp": _bad(GTEST)}, "a/util.hpp")
    moved = {"one/x.hpp", "one/y.hpp", "two/back.hpp", "two/slash.hpp"}  # the last two by a backslash alone, and by a path that ends in /.
    for source in (*moved, "one/w.hpp", "two/z.hpp"):
        for target in ("a/util.hpp", "two/util.hpp"):
            assert ((source, target) in files.edges) == (source in moved), (source, target)
        assert (source, "two/deep/gadget.hpp") not in files.edges
    assert ("one", "two") in layers.edges and layers.judged(frozenset(("one", "two"))).unread == ("a/util.hpp",)


def test_a_header_that_is_test_code_by_its_path_moves_none(tmp_path):
    text = {name: content for name, content in CPP.items() if name != "two/util.hpp"}
    files, _ = _sides(tmp_path, "cpp", {**text, "tests/util.hpp": _bad(GTEST)}, "tests/util.hpp")
    assert ("one/x.hpp", "tests/util.hpp") not in files.edges


def test_open_an_import_that_the_unread_r_file_took_from_a_later_file_is_called_certain(tmp_path):
    """OPEN, NOT RIGHT: ledger row N-476, the second half for R. one/R/a.R and one/R/z.R define f, and pa::f leads to the first. With
    it unread the import is read as one of one/R/z.R, which was not there. Due: that import is in doubt"""
    files = {**BESIDE, **R_PACKAGES, "one/R/z.R": "f <- function() 2\n"}
    guard, scan, _ = scanned(tmp_path / "whole", "r", {**files, "one/R/a.R": "f <- function() 1\n"})
    held, _ = _edges(guard, scan)
    side, _ = _sides(tmp_path, "r", {**files, "one/R/a.R": _r_bad("f <- function() 1\n")}, "one/R/a.R")
    assert ("two/R/x.R", "one/R/a.R") in held and [edge for edge in held if edge not in side.edges] == []
    assert side.certain_edges - held == {("two/R/x.R", "one/R/z.R")}


def test_an_unread_file_of_the_five_other_families_adds_nothing(tmp_path):
    """Ledger row N-476"""
    files, layers = _sides(tmp_path, "[java, python]", {
        "one/A.java": b"package one;\n\nimport two.B;\n\npublic class A { int x\xff; }\n", "two/B.java": "package two;\n\npublic class B {}\n",
        "one/p.py": "X = 1\n"}, "one/A.java")
    assert ("one/A.java", "two/B.java") not in files.edges and ("one", "two") not in layers.edges
