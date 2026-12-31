"""The documents name the JS/TS functions tree-sitter could not read (ruling D11.2).

- docs/API.md: the skipped_checks list has the JS/TS sentence, the scan entry's `warning` names JS/TS files, and the
  declared_function_report paragraph counts JS/TS declarations without a record as unread.
- GUIDE.md: "JS/TS recognition is approximate" says that a function the grammar does not record is counted in the
  file's skipped_checks and scan entry, with a Flow signature as the example.
The sentence quoted is the one the code writes (with N for the number).
"""
from pathlib import Path

from headrace import tree_sitter_parser
from headrace.skip_notes import FUNCTION_LENGTH_SKIPS

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
# Ruling J3: the part of a line a function owns
STRETCH = ("on a line with several recognized declarations, in the function's own part of the line, from its "
           "declaration to the next one")
NOTE = "function length for JavaScript/TypeScript (tree-sitter could not read N functions of this file)"


def _line(text, start):
    return next(line for line in text.splitlines() if line.startswith(start))


def test_the_quoted_sentence_is_the_one_the_code_writes():
    template = FUNCTION_LENGTH_SKIPS["JavaScript/TypeScript"][tree_sitter_parser.UNREADABLE]
    assert template.replace("{count}", "N") == NOTE


def test_api_lists_the_js_ts_sentence():
    item = _line(API, f'- "{NOTE}"')
    assert "a JS/TS file" in item and "N is the number of those functions" in item
    assert "the scan entry carries the same warning as for Kotlin" in item
    assert "a file whose functions are all measured lists no such sentence" in item


def test_api_names_js_ts_in_the_warning_and_the_report():
    warning = next(line for line in API.splitlines() if '"warning": "tree-sitter timed out on this file' in line)
    assert warning.endswith("or some functions of a C++ or JS/TS file")
    report = _line(API, "`declared_function_report(file_path, content, declared, parser=None)`")
    assert ("JS/TS declarations that match no tree-sitter record (for a JavaScript file, no record from the "
            "JavaScript grammar nor from the TSX grammar it is then parsed with) count as unread in the same way when "
            "their declaration line lies in or touches an error or missing node of the tree (`TSFileResult.error_lines`; "
            + STRETCH + "), with the sentence of "
            '`core.FUNCTION_LENGTH_SKIPS["JavaScript/TypeScript"]`') in report


def test_readme_says_unmeasured_functions_are_counted():
    item = _line(README, "- **JS/TS recognition is approximate**")
    # rework RJ5: only a function on a line with a syntax error is counted
    assert ("leaves a line count of 0 and is not counted; a function the grammar could not read because its "
            "declaration line holds a syntax error also has a line count of 0, and the file's `skipped_checks` then "
            f'says how many such functions tree-sitter could not read ("{NOTE}"), and its scan entry carries a '
            "warning") in item
    # experiment D11.3: the TSX grammar measures Flow signatures the JavaScript grammar cannot read; rework RF6
    # (review round 2 B-4): its length is used only for a node without an error or with a local one (RJ7), and the
    # sentence counts only functions on a line with an error or missing node (RJ5)
    assert ("A `.js`, `.jsx`, `.mjs`, or `.cjs` file with functions the JavaScript grammar leaves unmeasured, such as "
            "Flow signatures with a union return type (`): number | null {`), "
            "or measures from a syntax tree node that holds syntax errors (other than errors on one line in a body "
            "whose `}` closes on the node's last line), is parsed once more with the TSX "
            "grammar, and the length it gives such a function is used when the function's node in that parse holds "
            "no syntax error, or holds errors on one line only and ends on the line of the `}` that closes its "
            "body's `{` (the braces paired on the code with comments, strings, and regular expressions masked), and "
            "otherwise the JavaScript grammar's length, when it gave one, is kept; the sentence counts the functions left without a length whose declaration line lies in or "
            "touches an error or missing node of the parse or parses tried") in item
    assert "which measures them" not in item and "the sentence counts what both grammars leave" not in item


def test_readme_language_item_says_when_a_function_gets_a_length():
    """GUIDE's JavaScript/TypeScript item (Addendum 4 to D11): a function gets a length when one of the two
    grammars reads it, otherwise the note says how many were left; declarations without a body have no length"""
    item = _line(README, "- **JavaScript/TypeScript**: with the `tree-sitter` extra")
    # rework RJ4 (review finding L5-F3): the second parse happens only when the first leaves functions unmeasured
    assert ("a recognized function gets its length when the JavaScript or TypeScript grammar reads it (a `.js`, "
            "`.jsx`, `.mjs`, or `.cjs` file whose functions the JavaScript grammar leaves unmeasured "
            "or measures from a syntax tree node that holds syntax errors (other than errors on one line in a body "
            "whose `}` closes on the node's last line) is read with the TSX grammar as well), and `skipped_checks` says how many functions neither grammar could read") in item
    assert "file is read with the TSX grammar as well)" not in item
    assert ("a declaration without a body (a TypeScript overload signature, `declare function`, the declarations "
            "of a `.d.ts` file, Flow's `declare function`) has no length and is not counted") in item


def test_the_documents_leave_bodiless_declarations_out_of_the_note():
    item = _line(API, f'- "{NOTE}"')
    assert ("a declaration without a body (a TypeScript overload signature, `declare function`, the declarations of "
            "a `.d.ts` file, Flow's `declare function`) has no length to measure and is not counted") in item
    readme = _line(README, "- **JS/TS recognition is approximate**")
    assert "declarations without a body (overload signatures, `declare function`, `.d.ts` files) are not counted" \
        in readme


def test_no_document_says_every_recognized_js_ts_function_has_a_length():
    """Rework RJ4 (review finding L4-4): a function neither grammar reads and a declaration without a body have no
    length, so GUIDE's "JS/TS recognition is approximate" and docs/API.md's scan entry paragraph say when a
    function gets one"""
    readme = _line(README, "- **JS/TS recognition is approximate**")
    assert "every function recognized by these rules has a function length" not in readme
    assert ("When tree-sitter is installed, a function recognized by these rules gets a function length (lines) "
            "when the grammar reads it:") in readme
    api = _line(API, "In `function_lines`, 0 means the line count is unknown")
    assert "every function the JS/TS rules recognize has a line count" not in api
    assert ("For JS/TS with the `tree-sitter` extra, every function the JS/TS rules recognize that the JavaScript or "
            "TypeScript grammar reads has a line count") in api
    # rework RF6 (review round 2 B-4): the TSX length is used only for a node without an error or with a local one
    # rework RJ, ruling RJ-2: functions measured from a node with errors are read with the TSX grammar too
    assert ("a `.js`, `.jsx`, `.mjs`, or `.cjs` file whose functions the JavaScript grammar leaves unmeasured "
            "or measures from a syntax tree node that holds syntax errors (other than errors on one line in a body "
            "whose `}` closes on the node's last line) is read with the TSX grammar as well, and the line count it gives such a function is used when the function's "
            "node in that parse holds no syntax error, or holds errors on one line only and ends on the line of the "
            "`}` that closes its body's `{` (the braces paired on the code with comments, strings, and regular "
            "expressions masked), and otherwise the JavaScript grammar's line count, when it gave one, is kept; "
            "class methods are not measured, functions neither parse measures this "
            "way and declarations without a body (overload signatures, `declare function`, `.d.ts` files) have "
            "none") in api


def test_the_documents_count_only_functions_on_a_line_with_an_error():
    """Rework RJ5 (review finding L6-F1): a function counts as unread only when its declaration line lies in or
    touches an error or missing node of the tree"""
    item = _line(API, f'- "{NOTE}"')
    assert ("some of whose functions the rules recognize and the grammar gives no record for because of a syntax "
            "error on the function's declaration line (an error or missing node of the tree there, " + STRETCH
            + "; a function the rules recognize on a line the grammar reads without an error, such as a `let` on a "
              "line of its own, keeps no length and is not counted;") in item
    assert "such as a `let` on a line of its own (a JavaScript file" not in item
    report = _line(API, "`declared_function_report(file_path, content, declared, parser=None)`")
    assert ("count as unread in the same way when their declaration line lies in or touches an error or missing "
            "node of the tree (`TSFileResult.error_lines`") in report


def test_the_documents_count_a_function_by_its_own_part_of_a_line():
    """Ruling J3 (review finding B-1): on a line with several recognized declarations, the error or missing node must
    touch the function's own stretch of the line"""
    readme = _line(README, "- **JS/TS recognition is approximate**")
    assert ("whose declaration line lies in or touches an error or missing node of the parse or parses tried ("
            + STRETCH + ");") in readme
    item = _line(API, f'- "{NOTE}"')
    assert "because of a syntax error on the function's declaration line (an error or missing node of the tree there, " \
        + STRETCH + ";" in item
    report = _line(API, "`declared_function_report(file_path, content, declared, parser=None)`")
    assert ("count as unread in the same way when their declaration line lies in or touches an error or missing "
            "node of the tree (`TSFileResult.error_lines`; " + STRETCH + ")") in report
