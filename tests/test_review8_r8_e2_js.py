"""Review round 8, E2-4: when JS/TS scanning and checking identify functions and classes, comments and
strings are always masked first, and declarations are matched afterwards.

Previously the scanner (ProjectScanner._parse_js_ts) matched on the raw text: a function/class inside a
comment or string was counted, and const x = (1 + 2) was also taken for a function (any left parenthesis
after the equals sign was enough). The checkers (naming, duplication) already masked comments and strings
and required an arrow function to contain =>, so the two sides found different functions. With tree-sitter
installed, the scanner switched to tree-sitter's results instead: arrow functions were recorded under their
parameter name (a => a recorded as a) and methods were missed, again disagreeing with the checkers.

After the fix, the scanner and the checkers share checkers.base.js_symbols (it reuses the comment and string
masking of scanner._mask_js_comments and then matches JS_FUNCTION_DECL / JS_CLASS_DECL), so the same
functions and classes are found with or without tree-sitter; tree-sitter only supplies function lengths
(for declarations whose name and line both match).

Remaining limitations: nesting is not distinguished, so function declarations and const/let/var function
expressions inside a function body are counted too; class methods (no function keyword) are not counted.
Masking of regex literals is covered in test_review8_r8_e2_js_regex.py.
"""
import pytest

from headrace import Headrace
from headrace.checkers.base import JS_CLASS_DECL, js_declarations, js_function_names
from headrace.checkers.duplication import DuplicationChecker
from headrace.checkers.naming import NamingChecker
from headrace.scanner import ProjectScanner
from headrace.tree_sitter_parser import TSFileResult

DECOYS = '''// function commentFn() {}
/* class CommentClass {}
   function blockFn() {} */
/**
 * @example
 * const docArrow = () => 1;
 */
const s = "function strFn() {}";
const t = 'class StrClass {}';
const u = `function tplFn() {} class TplClass {}`;
const notFn = (1 + 2);
const alsoNotFn = (a, b);
let notFnEither = (value);
var stillNot = (x) ? y : z;
'''

REAL = '''function realFn() {
  return 1;
}
const add = (a, b) => a + b;
const one = a => a;
const asyncArrow = async (a) => a;
let letArrow = () => 0;
var varExpr = function () {};
export async function exported() {}
class RealClass {
  method() {}
}
export default class DefaultClass {}
'''

REAL_FUNCTIONS = ["realFn", "add", "one", "asyncArrow", "letArrow", "varExpr", "exported"]
REAL_CLASSES = ["RealClass", "DefaultClass"]


def _scan_entry(root, code, filename="mod.js", language="javascript", tree_sitter=None):
    (root / filename).write_text(code, encoding="utf-8")
    scanner = ProjectScanner(root, language, gitignore=None)
    if tree_sitter is False:
        scanner._use_tree_sitter = False
    elif tree_sitter is not None:
        scanner._ts_parser, scanner._use_tree_sitter = tree_sitter, True
    return scanner.scan()["files"][0]


@pytest.mark.parametrize("filename,language", [("mod.js", "javascript"), ("mod.ts", "typescript"),
                                               ("mod.mjs", "javascript"), ("mod.tsx", "typescript")])
def test_scanner_ignores_comments_strings_and_non_functions(tmp_path, filename, language):
    entry = _scan_entry(tmp_path, DECOYS + REAL, filename, language, tree_sitter=False)
    assert entry["functions"] == REAL_FUNCTIONS
    assert entry["classes"] == REAL_CLASSES
    assert entry["top_level_functions"] == REAL_FUNCTIONS


def test_scanner_with_only_decoys_finds_nothing(tmp_path):
    entry = _scan_entry(tmp_path, DECOYS, tree_sitter=False)
    assert entry["functions"] == [] and entry["classes"] == []


def test_parenthesised_value_is_not_a_function(tmp_path):
    """const x = (1 + 2) is not a function: an arrow function must contain =>"""
    funcs, classes, _ = ProjectScanner(tmp_path, "javascript", gitignore=None)._parse_js_ts("const x = (1 + 2);\nconst y = (1) => 2;\n")
    assert funcs == ["y"] and classes == []


@pytest.mark.parametrize("code", [DECOYS + REAL, REAL, DECOYS,
                                  "const a = (b) => { const c = function d() {}; };\nclass E extends F {}\n",
                                  "const re = 'it\\'s function esc() {}';\nfunction ok() {}\n"],
                         ids=["decoys-and-real", "real", "decoys", "nested", "escaped-quote"])
def test_scanner_and_checker_identify_the_same_symbols(tmp_path, code):
    entry = _scan_entry(tmp_path, code, tree_sitter=False)
    assert entry["functions"] == [name for name, _ in js_function_names(code)]
    assert entry["classes"] == [name for name, _ in js_declarations(code, JS_CLASS_DECL)]


class _BogusTreeSitter:
    """Mimics how tree-sitter actually behaves on JS: arrow functions recorded under their parameter name,
    methods missed, and function lengths supplied"""

    def is_available(self):
        return True

    def supports_file(self, path):
        return True

    def parse_file(self, path, content):
        return TSFileResult(path=path, language="javascript",
                            functions=[{"name": "a", "line": 4, "length": 1},
                                       {"name": "realFn", "line": 1, "length": 3},
                                       {"name": "commentFn", "line": 99, "length": 7}],
                            classes=[{"name": "RealClass"}, {"name": "CommentClass"}],
                            imports=[])


def test_tree_sitter_does_not_change_which_symbols_are_found(tmp_path):
    entry = _scan_entry(tmp_path, DECOYS + REAL, tree_sitter=_BogusTreeSitter())
    assert entry["functions"] == REAL_FUNCTIONS
    assert entry["classes"] == REAL_CLASSES
    assert entry["top_level_functions"] == REAL_FUNCTIONS


def test_tree_sitter_only_contributes_function_lengths(tmp_path):
    """Only declarations whose name and line both match take tree-sitter's length; the rest get 0 (unknown)"""
    entry = _scan_entry(tmp_path, REAL, tree_sitter=_BogusTreeSitter())
    assert entry["function_lines"]["realFn"] == 3
    assert all(entry["function_lines"][name] == 0 for name in REAL_FUNCTIONS if name != "realFn")
    assert "a" not in entry["function_lines"]


def test_default_scanner_agrees_with_the_regex_path(tmp_path):
    """With the default configuration (tree-sitter used when installed), the scanned functions and classes
    are the same as with tree-sitter forced off; with tree-sitter installed, function declarations also
    carry the length it reports"""
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    default = _scan_entry(tmp_path / "a", DECOYS + REAL)
    without = _scan_entry(tmp_path / "b", DECOYS + REAL, tree_sitter=False)
    assert default["functions"] == without["functions"] == REAL_FUNCTIONS
    assert default["classes"] == without["classes"] == REAL_CLASSES
    assert default["top_level_functions"] == without["top_level_functions"]
    has_tree_sitter = ProjectScanner(tmp_path, "javascript", gitignore=None)._use_tree_sitter
    assert default["function_lines"]["realFn"] == (3 if has_tree_sitter else 0)


def test_decoys_do_not_cause_duplication_reports(tmp_path):
    """A same-named "function" inside a comment or string does not get another file reported as a duplicate
    (in either direction)"""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "pkg" / "a.js").write_text("// function formatDate() {}\nconst s = 'function parseDate() {}';\n",
                                           encoding="utf-8")
    (tmp_path / "pkg" / "b.js").write_text("export function formatDate(d) { return d; }\n"
                                           "export function parseDate(d) { return d; }\n", encoding="utf-8")
    guard = Headrace(str(tmp_path), language="javascript")
    guard.scan_project()
    for rel in ("pkg/a.js", "pkg/b.js"):
        assert [v for v in guard.check_file(rel).violations if v.type == "duplication"] == [], rel


def test_parenthesised_value_does_not_cause_duplication_reports(tmp_path):
    (tmp_path / "x.js").write_text("const total = (1 + 2);\n", encoding="utf-8")
    scanned = ProjectScanner(tmp_path, "javascript", gitignore=None)
    scanned._use_tree_sitter = False
    project_map = scanned.scan()
    code = "export function total() { return 3; }\n"
    assert DuplicationChecker("javascript").check(code, project_map, current_file="y.js") == []


def test_checker_ignores_decoys_for_naming():
    """Checker side (naming): declarations inside comments and strings are not checked, and
    const x = (1 + 2) is not checked against function naming"""
    code = ("// function bad_comment_name() {}\nconst s = 'class bad_class {}';\n"
            "const bad_value = (1 + 2);\nfunction good_fn() {}\n")
    found = NamingChecker({}, "javascript").check(code, "src/mod.js")
    assert [v.message for v in found] == ["function name 'good_fn' does not follow the naming convention"]


# ---------- Forms common in real repositories that used to be missed (axios's throttle.js, index.d.ts) ----------

FUNCTION_FORMS = {
    "default-param-call": ("const invoke = (args, now = Date.now()) => {\n  return now;\n};\n", ["invoke"]),
    "destructuring-default-call": ("const pick = ({ a = make() } = {}) => a;\n", ["pick"]),
    "two-level-nesting": ("const deep = (a = wrap(inner(1))) => a;\n", ["deep"]),
    "async-default-call": ("export const load = async (url, opts = defaults()) => fetch(url, opts);\n", ["load"]),
    "ts-return-type": ("const parse = (text: string): Result<number> => ok(text);\n", ["parse"]),
    "ts-generic-function": ("export function all<T>(values: Array<T | Promise<T>>): Promise<T[]>;\n", ["all"]),
    "ts-generic-defaults": ("export function isAxiosError<T = any, D = any>(\n  payload: any\n): payload is AxiosError<T, D>;\n",
                            ["isAxiosError"]),
    "ts-generic-nested": ("function spread<T, R extends Array<Map<T, R>>>(callback: (...args: T[]) => R) {}\n", ["spread"]),
    "ts-generic-arrow": ("const identity = <T,>(value: T): T => value;\n", ["identity"]),
    "ts-async-generic-arrow": ("const later = async <T>(value: T) => value;\n", ["later"]),
    "ts-annotated-variable": ("const handler: RequestHandler = async (req, res) => res.end();\n", ["handler"]),
    "ts-annotated-generic-type": ("let map: Record<string, Fn> = (key) => table[key];\n", ["map"]),
    "generator-expression": ("export const readBytes = async function* (iterable, size) {};\n", ["readBytes"]),
    # Still not functions: a parenthesised value, a call result (IIFE), an expression without =>
    "call-result": ("const kindOf = ((cache) => (thing) => cache[thing])(Object.create(null));\n", []),
    "parenthesised-call": ("const value = (compute(1) + other(2));\n", []),
    "annotated-value": ("const total: number = (a + b);\n", []),
    "comparison-generic-like": ("const less = a < b && c > (d);\n", []),
    # Type annotations do not span lines: without semicolons, an annotation on one line does not swallow
    # the declaration on the next
    "annotation-without-semicolon": ("let count: number\nconst add = (a, b) => a + b\n", ["add"]),
    "annotation-then-value-next-line": ("let label: string\nlabel = (x) => x\n", []),
}


@pytest.mark.parametrize("kind", sorted(FUNCTION_FORMS))
def test_function_forms_are_identified_on_both_sides(tmp_path, kind):
    code, expected = FUNCTION_FORMS[kind]
    assert [name for name, _ in js_function_names(code)] == expected
    entry = _scan_entry(tmp_path, code, "mod.ts", "typescript", tree_sitter=False)
    assert entry["functions"] == expected
