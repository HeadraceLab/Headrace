"""Rework RJ3 (review finding L4-2): a TypeScript generator overload signature (`function* g(): X;`) is a declaration
without a body, like the other overload signatures of ruling D11.4: it is not counted in the "could not read N
functions" note and has no length. The grammar has no generator form of a signature: it reads one as an error node
holding `function`, `*`, the name, the parameters and the return type, followed by the `;`.

Mutant: error nodes are never taken for a generator signature (the note tests fail).
"""
from pathlib import Path

import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import parse_js_symbols

RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
# The reviewer's generator_overload.ts
REVIEWER = "function* go(): Generator<number>;\nfunction* go(): any {\n  yield 1;\n}\n"
SHAPES = {
    "reviewer": REVIEWER,
    "export": ("export function* go(a: number): Generator<number>;\nexport function* go(a: any): any {\n"
               "  yield a;\n}\n"),
    "no-return-type": "function* go();\nfunction* go() {\n  yield 1;\n}\n",
    "async": ("async function* go(): AsyncGenerator<number>;\nasync function* go() {\n  yield 1;\n}\n"),
    "export-default-async": ("export default async function* go(): AsyncGenerator<number>;\n"
                             "export default async function* go() {\n  yield 1;\n}\n"),
}


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


@pytest.mark.parametrize("suffix", [".ts", ".tsx"])
@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_a_generator_overload_signature_is_not_counted(shape, suffix):
    _real_grammars()
    code = SHAPES[shape]
    declared = parse_js_symbols(code)[0]
    assert [line for _, line in declared] == [1, 2]
    details, reason, unread = tree_sitter_parser.declared_function_report("a" + suffix, code, declared)
    assert reason is None and unread == 0
    assert set(details) == {("go", 2)}


def test_the_check_has_no_note_for_the_reviewers_file(tmp_path):
    _real_grammars()
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "generator_overload.ts").write_text(REVIEWER, encoding="utf-8")
    result = Headrace(str(root)).check_file("generator_overload.ts")
    assert not [note for note in result.skipped_checks if "could not read" in note]



# ---------- JS-GEN-SIG: the generic signature, and the signature that ends without its ; ----------
#
# Main's reader took only function, *, the name, the parameters and an optional return type, followed by a ;. A generic
# signature (`function* go<T>(x: T): Generator<T>;`) holds type parameters too, and TypeScript ends a statement without
# its ; at a line break, the } of the block or the end of the file: both are declarations without a body.
#
# Mutants: the type parameters are not read (the generic rows fail); a signature without its ; is never read (the
# no-semicolon rows fail); any following token ends a signature, the same line included (the same-line row fails).

MEASURED = "function measured() {\n  return 1;\n}\n"
CLASS = "class A {\n  m() {\n    return 1;\n  }\n}\n"
GENERIC = "function* go<T>(x: T): Generator<T>;\n"
NO_SEMICOLON = "function* go(): Generator<number>\n"
GENERIC_NO_SEMICOLON = "function* go<T>(x: T): Generator<T>\n"
# (form, suffix, the file with the signature, the same file without it); in .tsx the grammar merges a signature without
# its ; with a function on the next line (see the last test), so there the signature stands last
BESIDE = [
    ("generic", ".ts", GENERIC + MEASURED + CLASS, MEASURED + CLASS),
    ("generic", ".tsx", GENERIC + MEASURED + CLASS, MEASURED + CLASS),
    ("no-semicolon", ".ts", NO_SEMICOLON + MEASURED + CLASS, MEASURED + CLASS),
    ("no-semicolon", ".tsx", MEASURED + CLASS + NO_SEMICOLON, MEASURED + CLASS),
    ("generic-no-semicolon", ".ts", GENERIC_NO_SEMICOLON + MEASURED + CLASS, MEASURED + CLASS),
    ("generic-no-semicolon", ".tsx", MEASURED + CLASS + GENERIC_NO_SEMICOLON.rstrip("\n"), MEASURED + CLASS),
    ("no-semicolon-in-a-namespace", ".ts", "namespace N {\n  function* go(): X\n}\n" + MEASURED + CLASS,
     "namespace N {\n}\n" + MEASURED + CLASS),
    ("no-semicolon-in-a-namespace", ".tsx", "namespace N {\n  function* go(): X\n}\n" + MEASURED + CLASS,
     "namespace N {\n}\n" + MEASURED + CLASS),
    ("no-semicolon-before-the-closing-brace", ".ts", "namespace N { function* go(): X }\n" + MEASURED + CLASS,
     "namespace N { }\n" + MEASURED + CLASS),
    ("no-semicolon-before-the-closing-brace", ".tsx", "namespace N { function* go(): X }\n" + MEASURED + CLASS,
     "namespace N { }\n" + MEASURED + CLASS),
]


# The measured function (3 lines) is over this limit, so its length shows as a finding
SMALL = RULES.replace("max_function_lines: 50", "max_function_lines: 2")


def _check(tmp_path, name, suffix, code, rules=RULES):
    root = tmp_path / name
    (root / ".headrace").mkdir(parents=True)
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (root / ("a" + suffix)).write_text(code, encoding="utf-8")
    return Headrace(str(root)).check_file("a" + suffix)


@pytest.mark.parametrize("suffix", [".ts", ".tsx"])
def test_a_generic_generator_overload_signature_is_not_counted(suffix):
    _real_grammars()
    code = "function* go<T>(x: T): Generator<T>;\nfunction* go(x: any): any {\n  yield x;\n}\n"
    declared = parse_js_symbols(code)[0]
    details, reason, unread = tree_sitter_parser.declared_function_report("a" + suffix, code, declared)
    assert reason is None and unread == 0
    assert set(details) == {("go", 2)}


def test_a_signature_without_its_semicolon_above_its_implementation_is_not_counted():
    _real_grammars()
    code = NO_SEMICOLON + "function* go(): any {\n  yield 1;\n}\n"
    declared = parse_js_symbols(code)[0]
    details, reason, unread = tree_sitter_parser.declared_function_report("a.ts", code, declared)
    assert reason is None and unread == 0
    assert set(details) == {("go", 2)}


@pytest.mark.parametrize("form,suffix,code,without", BESIDE, ids=[f"{row[0]}{row[1]}" for row in BESIDE])
def test_the_signature_beside_a_measured_function_and_a_class_says_what_the_file_without_it_says(
        tmp_path, form, suffix, code, without):
    """No "could not read" note; the measured function keeps its length; the class method is named as not measured"""
    _real_grammars()
    held = _check(tmp_path, "with", suffix, code, SMALL)
    plain = _check(tmp_path, "without", suffix, without, SMALL)
    assert not [note for note in held.skipped_checks if "could not read" in note], held.skipped_checks
    assert held.skipped_checks == plain.skipped_checks
    assert "methods of classes" in " ".join(held.skipped_checks)
    lengths = [[(v.type, v.message) for v in result.violations if "measured" in v.message] for result in (held, plain)]
    assert lengths[0] == lengths[1] and len(lengths[0]) == 1, lengths


@pytest.mark.parametrize("suffix", [".ts", ".tsx"])
def test_the_forms_main_already_read_still_read(tmp_path, suffix):
    _real_grammars()
    held = _check(tmp_path, "plain", suffix, "function* go(): Generator<number>;\n" + MEASURED + CLASS)
    assert not [note for note in held.skipped_checks if "could not read" in note], held.skipped_checks


@pytest.mark.parametrize("suffix", [".ts", ".tsx"])
def test_a_signature_followed_on_the_same_line_is_still_unread(tmp_path, suffix):
    """Without a ; and without a line break the text is no signature TypeScript reads: the note stays"""
    _real_grammars()
    held = _check(tmp_path, "same-line", suffix, "function* go(): Generator<number> let y = 1;\n" + CLASS)
    assert [note for note in held.skipped_checks if "could not read" in note], held.skipped_checks


# The lead's ruling of 2026-12-07 (JS-GEN-SIG, option A): these keep their note, which is true of the tree; the notes
# are pinned word for word, so that a grammar that reads them, or a later reader of them, is seen here
_KINDS = ": the kinds of function that are not measured are not named"


def _unread(count):
    return [f"function length for JavaScript/TypeScript (tree-sitter could not read {count} of this file{_KINDS})",
            f"duplicate bodies for JavaScript/TypeScript (tree-sitter could not read {count} of this file)"]


MERGED = [
    ("generic-above-its-implementation.ts", ".ts",
     GENERIC_NO_SEMICOLON + "function* go(x: any): any {\n  yield x;\n}\n", _unread("1 function")),
    ("above-its-implementation.tsx", ".tsx", NO_SEMICOLON + "function* go(): any {\n  yield 1;\n}\n", _unread("1 function")),
    ("above-a-function.tsx", ".tsx", NO_SEMICOLON + MEASURED, _unread("2 functions")),
    ("above-a-let.tsx", ".tsx", NO_SEMICOLON + "let y = 1;\n", _unread("1 function")),
]


@pytest.mark.parametrize("name,suffix,code,notes", MERGED, ids=[row[0] for row in MERGED])
def test_a_signature_the_grammar_merges_with_the_next_statement_keeps_the_note(tmp_path, name, suffix, code, notes):
    """The grammar reads a signature without its ; and the statement below it as ONE node with an error node inside
    (a function would be measured from the signature's line): the note is true"""
    _real_grammars()
    held = _check(tmp_path, "merged", suffix, code)
    assert [note for note in held.skipped_checks if "could not read" in note] == notes, held.skipped_checks


@pytest.mark.parametrize("suffix", [".ts", ".tsx"])
@pytest.mark.parametrize("code", ["function* go(x: ): Generator<number>;\n", "function* go<T,,>(x: T): Generator<T>;\n"],
                         ids=["parameters", "type-parameters"])
def test_a_signature_with_an_error_in_any_of_its_parts_is_still_unread(tmp_path, suffix, code):
    """An error node inside the parameters or the type parameters is no signature TypeScript reads: the note stays (main
    looked only at the last part, the return type, and read `function* go(x: ): X;` as a signature)"""
    _real_grammars()
    held = _check(tmp_path, "broken", suffix, code + CLASS)
    assert [note for note in held.skipped_checks if "could not read" in note], held.skipped_checks


# A bodiless generator that is no statement (an element, an argument, a JSX expression, a labelled statement's body) is
# a function expression without a body, which TypeScript rejects; no ; is inserted inside [], () or a JSX {}. The review
# of js-gen-sig (HIGH-1) found the first three read as signatures once a line break or a } ended a signature; the
# labelled form was read so on main too. Mutant: the position of the error node is not asked (the rows fail).
NOT_A_STATEMENT = [
    ("array", ".ts", "const a = [function* go(): Generator<number>\n];\n"),
    ("arguments", ".ts", "foo(function* go(): Generator<number>\n);\n"),
    ("jsx-expression", ".tsx", "const e = <div>{function* go(): Generator<number>}</div>;\n"),
    ("labelled", ".ts", "lbl: function* go(): Generator<number>;\n"),
    # The second look (HIGH-1b): the value of `export =`, and the operand of `new` (read on main too)
    ("export-assignment", ".ts", "export = function* go(): Generator<number>\n"),
    ("new", ".ts", "new function* go(): Generator<number>;\n"),
]


@pytest.mark.parametrize("name,suffix,code", NOT_A_STATEMENT, ids=[row[0] for row in NOT_A_STATEMENT])
def test_a_bodiless_generator_that_is_no_statement_is_still_unread(tmp_path, name, suffix, code):
    _real_grammars()
    held = _check(tmp_path, name, suffix, code + MEASURED)
    assert [note for note in held.skipped_checks if "could not read" in note], held.skipped_checks


@pytest.mark.parametrize("suffix", [".ts", ".tsx"])
def test_a_signature_over_several_lines_followed_on_its_last_line_is_still_unread(tmp_path, suffix):
    """The line break is looked for after the signature's LAST line (the review's mutant r05 measured from its first)"""
    _real_grammars()
    code = "function* go(\n  x: number,\n): Generator<number> let y = 1;\n" + CLASS
    held = _check(tmp_path, "several-lines", suffix, code)
    assert [note for note in held.skipped_checks if "could not read" in note], held.skipped_checks


# GUIDE's sentence on the merged shapes (Known limitations, "JS/TS recognition is approximate"), held against the
# program: every example it gives keeps the note it names (the review's MEDIUM-2: the sentence names the kind of case)
README_MERGED = ("A generator overload signature without its `;` is read as a declaration without a body only where the "
                 "grammar ends it before what follows; where the grammar reads it together with what follows, its file "
                 "keeps the note that tree-sitter could not read a function (true of the tree): in `.ts`, for example, "
                 "when the return type is a plain name (`function* go(): Iterator`) or the next statement starts with "
                 "`const`, a call or `import`, and before a `class`, an `interface` or an `if` the note says that "
                 "tree-sitter could not read all of the file; in `.tsx`, before any statement on the next line.")
_GENERIC_RT = "function* go(): Generator<number>\n"
README_EXAMPLES = [
    ("plain-name", ".ts", "function* go(): Iterator\n" + MEASURED, "2 functions"),
    ("const", ".ts", _GENERIC_RT + "const a = 1;\n", "1 function"),
    ("call", ".ts", _GENERIC_RT + "run();\n", "1 function"),
    ("import", ".ts", _GENERIC_RT + "import x from './x';\n", "1 function"),
    ("class", ".ts", _GENERIC_RT + "class A {}\n", "all"),
    ("interface", ".ts", _GENERIC_RT + "interface I {}\n", "all"),
    ("if", ".ts", _GENERIC_RT + "if (a) {\n  b();\n}\n", "all"),
    ("tsx-let", ".tsx", _GENERIC_RT + "let y = 1;\n", "1 function"),
]


def test_readme_says_the_merged_shapes_keep_the_note():
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert README_MERGED in readme


@pytest.mark.parametrize("name,suffix,code,count", README_EXAMPLES, ids=[row[0] for row in README_EXAMPLES])
def test_every_example_of_the_readme_sentence_keeps_its_note(tmp_path, name, suffix, code, count):
    _real_grammars()
    notes = [note for note in _check(tmp_path, name, suffix, code).skipped_checks if "could not read" in note]
    words = "all of this file" if count == "all" else f"{count} of this file"
    assert notes and f"tree-sitter could not read {words}" in notes[0], notes
