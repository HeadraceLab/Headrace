"""The documents describe JS/TS function lengths and type-only imports the way the code behaves.

- GUIDE.md: the "Type-only imports" item under "Caching and scanning" names the JS/TS forms; "JS/TS recognition is
  approximate" under "Known limitations" says every recognized function has a function length with tree-sitter
  (arrow functions, function expressions and generators included); the analyze_architecture row counts functions per
  language family and adds them up.
- CONFIG.md: the "Function length (lines)" item of section 4 gives what the JS/TS check covers.
- docs/API.md: the function_lines and imports paragraph of the scan results; declared_function_lengths and
  function_lengths_unavailable take an optional parser.
- docs/CHANGELOG.md: the [Unreleased] section records both changes.
- Go: "Go recognition is approximate" under "Known limitations" gives the Go rules and the tree-sitter line counts,
  the "Function length (lines)" and "Container and leaf functions" items of CONFIG.md section 4 give Go, the
  function_lines paragraph of docs/API.md gives the Go line counts and top-level functions, and the changelog's
  [Unreleased] section records Go function length.
"""
import re
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")

COVERED_FORMS = ("`function` and `function*` declarations (including `async`), arrow functions, function expressions, "
                 "and generators assigned to `const`, `let`, or `var`")


def _item(text, start):
    """The Markdown list item (one line) that starts with the given text"""
    return next(line for line in text.splitlines() if line.startswith(start))


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _unreleased():
    return _changelog.section("internal 0.1.1")


# ---------- GUIDE ----------

def test_readme_type_only_imports_item_names_the_js_ts_forms():
    item = _item(_section(README, "## Caching and scanning"), "- **Type-only imports**:")
    assert "In JS/TS, the same holds for `import type ... from 'm'`" in item
    assert "`export type ... from 'm'`" in item
    assert "`import type X = require('m')`" in item
    assert ("`import { type T, U } from 'm'`, with an inline `type` modifier, is a dependency, because `U` is a value "
            "import.") in item


def test_readme_known_limitations_give_every_recognized_js_function_a_length():
    # rework RJ4: a recognized function gets a length when the grammar reads it
    item = _item(_section(README, "## Known limitations"), "- **JS/TS recognition is approximate**:")
    assert ("When tree-sitter is installed, a function recognized by these rules gets a function length (lines) when "
            "the grammar reads it: " + COVERED_FORMS) in item
    assert "and named function expressions used as values (measured from the line of `function`)" in item
    assert "a `let` on a line of its own, which the JavaScript grammar reads as an identifier, leaves a line count of 0" in item
    assert "only plain named `function` declarations" not in item


def test_readme_known_limitations_count_js_type_only_imports_in_the_layer_check():
    item = _item(_section(README, "## Known limitations"), "- **Two counting differences**:")
    assert "`import type` / `export type ... from` (JS/TS) as dependencies" in item


def test_readme_analyze_architecture_row_counts_functions_per_language_family():
    row = _item(_section(README, "### Tool list"), "| `analyze_architecture` |")
    assert "functions (counted per language family and added up)" in row


# ---------- CONFIG.md ----------

def test_config_function_length_item_gives_the_js_ts_coverage():
    item = _item(_section(CONFIG, "## 4. "), "- **Function length (lines)**:")
    assert ("from the line of `function`, `const`, `let`, or `var` to the last line of the function body (both "
            "included)") in item
    assert COVERED_FORMS + ", and named function expressions used as values" in item
    assert "class methods are not measured" in item
    assert "which in practice means plain named `function` declarations" not in item


# ---------- docs/API.md ----------

def test_api_function_lines_and_imports_paragraph():
    paragraph = _item(API, "In `function_lines`, 0 means the line count is unknown")
    # rework RJ4: the functions the grammars read have a line count
    assert ("For JS/TS with the `tree-sitter` extra, every function the JS/TS rules recognize that the JavaScript or "
            "TypeScript grammar reads") in paragraph
    assert ("has a line count (`function` "
            "and `function*` declarations, arrow functions, function expressions, and generators assigned to `const`, "
            "`let`, or `var`, and named function expressions used as values)") in paragraph
    # rework RF6: the TSX parse's length is used only on the terms the paragraph states
    assert ("class methods are not measured, functions neither parse measures this way and declarations without a "
            "body (overload signatures, `declare function`, `.d.ts` files) have none, and files larger than "
            "`HEADRACE_TREE_SITTER_MAX_KB` keep 0") in paragraph
    assert ("`imports` leaves out type-only imports (`import type` / `export type ... from`"
            in paragraph)
    assert "as it leaves out Python imports under `if TYPE_CHECKING:`" in paragraph


def test_api_declared_function_lengths_take_an_optional_parser():
    assert "`declared_function_lengths(file_path, content, declared, parser=None)`" in API
    assert "`function_lengths_unavailable(file_path, content, parser=None)`" in API
    assert ("It is the one matching rule behind `function_lines` in the scan results (the scanner passes its own parser) "
            "and the function length check (the global parser).") in API


# ---------- docs/CHANGELOG.md ----------

def test_changelog_records_the_js_ts_function_lengths():
    unreleased = _unreleased()
    assert ("With the `tree-sitter` extra, JS/TS function length (lines) now covers every function the JS/TS rules "
            "recognize: `function*` declarations, arrow functions, function expressions, and generators assigned to "
            "`const`, `let`, or `var`, and named function expressions used as values") in unreleased
    assert "The scan results and the checks share one matching rule (`declared_function_lengths`)." in unreleased


def test_changelog_records_the_js_ts_type_only_imports():
    unreleased = _unreleased()
    assert "JS/TS type-only imports (`import type ... from 'm'`, `export type ... from 'm'`" in unreleased
    assert "`import type X = require('m')`" in unreleased
    assert "are no longer dependencies in the scan results, so they no longer form file-level cycles" in unreleased
    assert "`import { type T, U } from 'm'` remains a dependency." in unreleased


# ---------- Go ----------

def _latest_unreleased():
    return _changelog.since("internal 0.1.1")


def test_readme_known_limitations_give_the_go_rules():
    item = _item(_section(README, "## Known limitations"), "- **Go recognition is approximate**:")
    assert "scan results, naming, duplicate detection, and the function length check share the same set of regex rules" in item
    assert "A function is `func Name(` or a method `func (receiver) Name(`, with optional type parameters" in item
    assert "`func` literals, such as closures and functions assigned to variables, are not functions of their own" in item
    assert ("Package-level types declared with `struct` or `interface` (written at the beginning of a line, as gofmt "
            "lays them out), singly or in a grouped `type ( ... )`, are the classes") in item
    assert ("When tree-sitter is installed, it supplies the function length (lines) of these functions and methods, "
            "from the line of `func` to the closing brace") in item
    assert "every Go function is a leaf, so a closure counts toward the function that holds it" in item


def test_config_function_length_items_give_go():
    block = _section(CONFIG, "## 4. ")
    item = _item(block, "- **Function length (lines)**:")
    assert ("For Go, the functions and methods recognized by the Go rules (see \"Go recognition is approximate\" in "
            "docs/GUIDE.md) are measured with tree-sitter, from the line of `func` to the closing brace (both included)") in item
    assert "A Go file in which the Go rules recognize no function lists none of these." in item
    containers = _item(block, "- **Container and leaf functions**:")
    assert "Every Go function is a leaf" in containers


def test_api_function_lines_paragraph_gives_go():
    paragraph = _item(API, "In `function_lines`, 0 means the line count is unknown")
    assert ("For Go with the `tree-sitter` extra, every function and method the Go rules recognize has a line count, "
            "measured from the line of `func` to the closing brace") in paragraph
    assert "For Go, `top_level_functions` lists the package-level functions, those without a receiver" in paragraph


def test_changelog_records_go_function_length():
    unreleased = _latest_unreleased()
    assert "- Go function length: with the `tree-sitter` extra, Go functions and methods are measured" in unreleased
    assert "- Go duplicate detection:" in unreleased
    assert "- Go forbidden patterns:" in unreleased
