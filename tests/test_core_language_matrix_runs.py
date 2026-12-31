"""The cells of the language-by-check matrix against runs (the review of engine-matrix, M1 and M2): what a check reads
is stated per check (language_checks.READS), and a cell names the family's reader only for a check that reads syntax.
A file the family's reader cannot read (a Python syntax error, a literal left open) still gets its file-length and
test-file findings, so those cells name the file's lines and the file's name; where the check reads the code
(language_checks.TEST_FILE_READS), the cell says what it reads, and a note of the reader's lost code appears only
there. The shapes of function a check does not measure are one table per check
(language_checks.UNMEASURED_BY_CHECK): every note of an unmeasured shape is a row of it and the matrix's cell names it."""
from pathlib import Path

import pytest

from conformance.kind_samples import KIND_MATRIX_SAMPLES

from conformance.unclosed_probe import BRACKET_LINES, LITERAL_LINES, positions, project
from headrace import Headrace
from headrace import core_language_matrix as matrix
from headrace.language_checks import CHECK_NAMES, FILE_NAME, LINE_COUNT, LINES, NAMES, READS, SYNTAX
from headrace.language_table import FAMILY_ROWS, ROW

FILLER = "".join(f"{{c}} x{i}\n" for i in range(12))
RULES = "size:\n  max_file_lines: 8\ntest_presence:\n  enabled: true\n"
# Per family: its marker files, a source file whose literal does not close (Python: a syntax error), its comment mark
UNREADABLE = {
    "python": ({"pyproject.toml": "[project]\nname='a'\n"}, "src/app/b.py", "def f(:\n    return 1\n", "#"),
    "js": ({"package.json": "{}"}, "src/c.js", "export function f() {\n  return 'abc;\n}\n", "//"),
    "go": ({"go.mod": "module example.com/a\n\ngo 1.21\n"}, "pkg/c.go", "package pkg\n\nfunc F() string {\n\treturn \"abc\n}\n",
           "//"),
    "jvm": ({"pom.xml": "<project/>"}, "src/main/java/a/C.java", "package a;\nclass C {\n  String m() { return \"abc; }\n}\n",
            "//"),
    "rust": ({"Cargo.toml": "[package]\nname='a'\nversion='0.1.0'\n"}, "src/c.rs", "pub fn f() -> String {\n    \"abc\n}\n",
             "//"),
    "php": ({"composer.json": "{}"}, "src/C.php", "<?php\nclass C {\n  function m() { return 'abc; }\n}\n", "//"),
    "csharp": ({"A.csproj": "<Project/>"}, "src/C.cs",
               "namespace A;\npublic class C {\n  public string M() { return \"abc; }\n}\n", "//"),
    "swift": ({"Package.swift": "// swift-tools-version:5.5\nimport PackageDescription\n"
                                "let package = Package(name: \"App\", targets: [.target(name: \"App\")])\n"},
              "Sources/App/C.swift", "public func f() -> String {\n    return \"abc\n}\n", "//"),
    "cpp": ({"CMakeLists.txt": "project(a)\n"}, "src/c.cpp", "int f() {\n  const char* s = \"abc;\n  return 1;\n}\n", "//"),
    "r": ({"DESCRIPTION": "Package: a\nVersion: 0.1\n"}, "R/c.R", "f <- function() {\n  'abc\n}\n", "#"),
}


def _write(root: Path, files: dict) -> None:
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")


def test_every_check_of_a_file_states_what_it_reads():
    """A new check of the table of languages without the fact fails here (the review's mutant r-4)"""
    assert set(READS) == set(CHECK_NAMES) and set(READS.values()) <= {SYNTAX, LINES, NAMES}


def test_the_family_reader_is_named_only_for_a_check_that_reads_syntax():
    words = matrix.ENGINE_WORDS
    readers = {words[engine] for engine in ("ast", "Headrace's own reader")}
    for check in CHECK_NAMES:
        for family in FAMILY_ROWS:
            cell = matrix.family_cell({name: matrix.cell(check, name) for name in family.languages})
            named = any(cell == reader or cell.startswith(reader + " (") for reader in readers)
            assert not named or READS[check] == SYNTAX, (check, family.name, cell)


def test_the_families_and_the_unreadable_files_are_the_same():
    assert set(UNREADABLE) == {family.name for family in FAMILY_ROWS}


@pytest.mark.parametrize("family", sorted(UNREADABLE))
def test_a_file_no_reader_reads_still_gets_its_file_length_and_test_file_findings(tmp_path, family):
    """The run decides the cells: the file's lines decide its length and its name the test-file check, whatever the
    reader made of it (a Python file ast cannot read, a file whose literal does not close); the matrix says so"""
    markers, rel, code, comment = UNREADABLE[family]
    _write(tmp_path, {**markers, ".headrace/rules.yaml": RULES, rel: code + FILLER.format(c=comment)})
    found = {violation.type for violation in Headrace(str(tmp_path)).check_file(rel).violations}
    assert {"size", "test_presence"} <= found, found
    language = next(row.name for row in ROW.values() if row.family == family)
    assert matrix.cell("file length", language) == matrix.ENGINE_WORDS[LINE_COUNT]
    assert matrix.cell("test-file check", language).split(" (")[0] == matrix.ENGINE_WORDS[FILE_NAME]


@pytest.mark.parametrize("language", sorted(LITERAL_LINES))
def test_the_reader_note_of_the_test_file_check_appears_only_where_the_cell_says_the_code_is_read(tmp_path, language):
    """Each unreadable line of the probe at each position (tests/conformance/unclosed_probe.py): the test-file check
    says in a note that the reader lost the code only in languages whose cell says the check reads the code
    (language_checks.TEST_FILE_READS; the second look found that the probe's samples cannot show it for Rust and Go,
    whose code is read for markers the samples do not hold: tests/test_test_file_reads.py runs those)"""
    rel, code = project(tmp_path, language)
    guard = Headrace(str(tmp_path))
    lines = code.split("\n")
    noted = any(str(note).startswith("test file check")
                for line in LITERAL_LINES[language] + BRACKET_LINES
                for at in positions(code, language).values()
                for note in guard.check_new_code(rel, "\n".join(lines[:at] + [line] + lines[at:])).skipped_checks)
    assert not noted or matrix.cell("test-file check", language) != matrix.ENGINE_WORDS[FILE_NAME]


# ---------- The shapes of function a check does not measure (review M2) ----------

_BODY = {"js": "  const a = 1;\n  const b = a + 2;\n  const c = b + a;\n  const d = c + b;\n  const e = d + c;\n"
               "  return e + d;\n",
         "swift": "    let a = 1\n    let b = a + 2\n    let c = b + a\n    let d = c + b\n    let e = d + c\n    let g = e + d\n"
                  "    return e + d\n"}
_JS_SAMPLE = ({"package.json": "{}"}, "src/{stem}.{ext}",
              "export class A {\n  m() {\n" + _BODY["js"] + "  }\n  n() {\n" + _BODY["js"] + "  }\n}\n"
              "export function f1() {\n" + _BODY["js"] + "}\nexport function f2() {\n" + _BODY["js"] + "}\n")
_SWIFT_MANIFEST = {"Package.swift": "// swift-tools-version:5.5\nimport PackageDescription\n"
                                    "let package = Package(name: \"App\", targets: [.target(name: \"App\")])\n"}
_SWIFT_PLAIN = "func f1() -> Int {\n" + _BODY["swift"] + "}\nfunc f2() -> Int {\n" + _BODY["swift"] + "}\n"
_CS_BODY = "".join(f"            var a{index} = {index} + 1;\n" for index in range(6)) + "            return a5;\n"
_CS_PROPERTIES = "".join("    public int P" + str(index) + " {\n        get {\n" + _CS_BODY + "        }\n    }\n"
                         for index in (1, 2))
_CS_EVENTS = "".join("    public event System.EventHandler E" + str(index) + " {\n        add {\n" + _CS_BODY
                     + "        }\n        remove { }\n    }\n" for index in (1, 2))
_CS_OPERATORS = "".join("    public static Shapes operator " + symbol + "(Shapes a) {\n" + _CS_BODY.replace("a5;", "a;")
                        + "    }\n" for symbol in ("+", "-"))
_CS_CONVERSIONS = "".join("    public static " + way + " operator " + target + "(Shapes a) {\n" + _CS_BODY
                          + "    }\n" for way, target in (("implicit", "int"), ("explicit", "long")))
_CS_PLAIN = "".join("    public int f" + str(index) + "() {\n" + _CS_BODY.replace("    ", "", 1).replace("\n    ", "\n")
                    + "    }\n" for index in (1, 2))
# (language, shape) -> (marker files, path, code): a file that holds two functions of the shape with one body, and two
# plain functions with one body (the duplicate-bodies check runs: they are found)
SHAPE_SAMPLES = {
    ("javascript", "class method"): (_JS_SAMPLE[0], "src/shapes.js", _JS_SAMPLE[2]),
    ("typescript", "class method"): (_JS_SAMPLE[0], "src/shapes.ts", _JS_SAMPLE[2]),
    ("csharp", "property accessor"): ({"A.csproj": "<Project/>"}, "src/Shapes.cs",
                                      "namespace A;\npublic class Shapes {\n" + _CS_PROPERTIES + _CS_PLAIN + "}\n"),
    **{("csharp", shape): ({"A.csproj": "<Project/>"}, "src/Shapes.cs",
                           "namespace A;\npublic class Shapes {\n" + members + _CS_PLAIN + "}\n")
       for shape, members in (("event accessor", _CS_EVENTS), ("operator", _CS_OPERATORS),
                              ("conversion operator", _CS_CONVERSIONS))},
    ("swift", "computed property"): (_SWIFT_MANIFEST, "Sources/App/Shapes.swift",
                                     "struct A {\n    var x: Int {\n" + _BODY["swift"] + "    }\n    var y: Int {\n"
                                     + _BODY["swift"] + "    }\n}\n" + _SWIFT_PLAIN),
    ("swift", "operator function"): (_SWIFT_MANIFEST, "Sources/App/Shapes.swift",
                                     "struct V { var v: Int }\nfunc +++ (l: V, r: V) -> Int {\n" + _BODY["swift"]
                                     + "}\nfunc --- (l: V, r: V) -> Int {\n" + _BODY["swift"] + "}\n" + _SWIFT_PLAIN),
    **KIND_MATRIX_SAMPLES,  # the kinds of queue row KN-1
}


def test_every_check_states_the_shapes_it_does_not_measure_in_one_table():
    from headrace.language_checks import FUNCTION_CHECKS, UNMEASURED_BY_CHECK, UNMEASURED_SHAPES
    assert set(UNMEASURED_BY_CHECK) <= set(FUNCTION_CHECKS)
    for check, table in UNMEASURED_BY_CHECK.items():
        for language, shapes in table.items():
            assert set(shapes) <= set(UNMEASURED_SHAPES[language]), (check, language)


def test_every_unmeasured_shape_has_a_sample():
    from headrace.language_checks import UNMEASURED_SHAPES
    assert set(SHAPE_SAMPLES) == {(language, shape) for language, shapes in UNMEASURED_SHAPES.items()
                                  for shape in shapes}


@pytest.mark.parametrize("language,shape", sorted(SHAPE_SAMPLES))
def test_every_note_of_an_unmeasured_shape_is_a_row_of_its_check_and_named_in_the_cell(tmp_path, language, shape):
    """The notes of a file of the shape (function length, and nesting depth where a limit is set) are rows of their
    checks' tables, and two functions of the shape with one body are not found as duplicate bodies while two plain
    ones are: duplicate bodies' table holds the shape. Each such cell of the matrix names the shape's words. Mutant:
    the matrix reads the shapes for function length alone"""
    pytest.importorskip("tree_sitter")
    from headrace.core_language_notes import ShapesNote
    from headrace.language_checks import UNMEASURED_BY_CHECK, UNMEASURED_SHAPES
    markers, rel, code = SHAPE_SAMPLES[(language, shape)]
    _write(tmp_path, {**markers, ".headrace/rules.yaml": "size:\n  max_nesting: 3\n", rel: code})
    result = Headrace(str(tmp_path)).check_file(rel)
    seen = {(note.check, note.language, held) for note in result.skipped_checks if isinstance(note, ShapesNote)
            for held in note.shapes}
    duplicates = [v.message for v in result.violations if v.type == "duplicate_content"]
    assert duplicates and all("'f1'" in message or "'f2'" in message for message in duplicates), duplicates
    seen.add(("duplicate bodies", language, shape))
    assert {check for check, _, _ in seen} == {"function length", "nesting depth", "duplicate bodies"}, seen
    words = UNMEASURED_SHAPES[language][shape]
    for check, noted_language, held in seen:
        assert held in UNMEASURED_BY_CHECK[check][noted_language], (check, noted_language, held)
        assert words in matrix.cell(check, noted_language), (check, noted_language)
