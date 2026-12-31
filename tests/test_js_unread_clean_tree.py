"""Rework RJ5 (review finding L6-F1): the "tree-sitter could not read N functions" note counts a JS/TS function the
rules list and no grammar measures only when its declaration line lies in or touches an error or missing node of the
tree (of the parse, or of both parses when the TSX grammar read the file as well). Where the tree is clean at that
line, the rules and the grammar merely disagree on what a function is: an immediately invoked function expression
`var X = function () { ... }();` (the variable holds the function's result, and the grammar reads a call), or a `let`
on a line of its own. The length stays unknown, as before, and nothing is counted: no note, no warning.

Mutant: every declaration without a record is counted again (the clean-tree tests fail).
"""
import logging

import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import ProjectScanner, parse_js_symbols

RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
# Lens 6's 10-line project (repro/iife-b/src/widget.js)
WIDGET = ("var Widget = function() {\n    \"use strict\";\n    function Widget(el) {\n        this.el = el;\n    }\n"
          "    Widget.prototype.show = function() {\n        this.el.hidden = false;\n    };\n    return Widget;\n"
          "}();\nmodule.exports = Widget;\n")
# Alamofire's docs/js/typeahead.jquery.js: modules built by IIFEs inside a UMD wrapper
TYPEAHEAD = ("(function(root, factory) {\n    factory(root[\"jQuery\"]);\n})(this, function($) {\n"
             "    var _ = function() {\n        \"use strict\";\n        return {\n"
             "            isBlankString: function(str) {\n                return !str;\n            },\n"
             "            noop: function() {}\n        };\n    }();\n"
             "    var WWW = function() {\n        \"use strict\";\n        function build(o) {\n            return o;\n"
             "        }\n        return build;\n    }();\n    return _;\n});\n")
# Caddy's minified asciinema player: one line
PLAYER = ('var AsciinemaPlayer=function(A){"use strict";function c(A,g){return A+g}const SA=function(A){return c(A,1)}'
          '(2);return A.c=c,A}({});\n')
LET_ALONE = "let\n  handler = (value) => {\n  return 1;\n};\n"
# A Flow function neither grammar measures (the JavaScript grammar fails on its signature, the TSX grammar's node
# holds an error): counted
FLOW_UNREAD = "// @flow\nexport function ta(a: number): number | string {\n  const y = <any>a;\n  return y;\n}\n"


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _report(rel, code):
    return tree_sitter_parser.declared_function_report(rel, code, parse_js_symbols(code)[0])


def _project(tmp_path, files):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


CLEAN = {"widget": ("src/widget.js", WIDGET), "typeahead": ("docs/js/typeahead.jquery.js", TYPEAHEAD),
         "player": ("testdata/player.js", PLAYER), "let-alone-js": ("a.js", LET_ALONE),
         "let-alone-ts": ("a.ts", LET_ALONE), "let-alone-tsx": ("a.tsx", LET_ALONE)}


@pytest.mark.parametrize("shape", sorted(CLEAN))
def test_a_function_on_a_clean_line_is_not_counted(shape):
    _real_grammars()
    rel, code = CLEAN[shape]
    declared = parse_js_symbols(code)[0]
    details, reason, unread = _report(rel, code)
    assert set(declared) - set(details), "the shape must leave a declared function without a record"
    assert reason is None and unread == 0


def test_lens_6_project_has_no_note_and_no_warning(tmp_path, caplog, capsys):
    _real_grammars()
    root = _project(tmp_path, {"src/widget.js": WIDGET})
    result = Headrace(str(root)).check_file("src/widget.js")
    assert not [note for note in result.skipped_checks if "could not read" in note]
    with caplog.at_level(logging.WARNING, logger="headrace"):
        project_map = ProjectScanner(root, "javascript", gitignore=None).scan()
    entry = next(entry for entry in project_map["files"] if entry["path"] == "src/widget.js")
    assert "warning" not in entry and project_map.get("warnings", []) == []
    assert not any("could not read" in record.getMessage() for record in caplog.records)
    assert "could not read" not in capsys.readouterr().err


def test_a_flow_function_no_grammar_reads_is_counted():
    """RJ1 and RJ5 together: the TSX length is refused (its node holds an error) and the JavaScript grammar's error
    lies on the declaration line, so the function is counted"""
    _real_grammars()
    details, reason, unread = _report("a.js", FLOW_UNREAD)
    assert details == {} and reason == tree_sitter_parser.UNREADABLE and unread == 1


def test_an_error_elsewhere_does_not_count_a_function_on_a_clean_line():
    _real_grammars()
    code = WIDGET + "\nfunction broken(a) {\n  return (a;\n}\n"
    details, reason, unread = _report("a.js", code)
    assert ("broken", 13) in details
    assert reason is None and unread == 0


def test_a_function_on_a_line_with_an_error_is_counted_beside_a_clean_one():
    _real_grammars()
    details, reason, unread = _report("a.js", WIDGET + "\n" + FLOW_UNREAD)
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1
