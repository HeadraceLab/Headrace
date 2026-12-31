"""Round-2 residual fix R2R-7: line numbers of JS/TS declarations and imports, and string-range checks, are now linear (newline offsets are precomputed and searched by bisection),
so a 1 MB bundled/minified file no longer takes more than ten seconds; results are identical to the original count-one-by-one implementation."""
import inspect
import random

import pytest

from _timing import in_turn
from headrace import Headrace
from headrace.checkers import base
from headrace.scanner import _JS_IMPORT_PATTERNS, extract_js_imports

LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: ["repositories"]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: []
"""
# The check of a quarter of a megabyte against a megabyte, each a little over, so that the smaller input too is over
# the default size limit of tree-sitter (256 KB, HEADRACE_TREE_SITTER_MAX_KB) and both take the same path (AZL-53)
QUARTER, WHOLE = 270_000, 1_080_000
# The import extraction is read this many times per measurement, so that the quarter takes clearly more than the
# 100 ms floor of the baseline and the ratio bites (review finding 8 of designer-small; one extraction of the quarter takes
# about 5 ms)
EXTRACTIONS = 40


# ---------- Reference implementation (the pre-fix count-one-by-one version, its lexing rewritten plainly to the
# language's rules by the look at repair/rf2), used only to compare results ----------
# Since round 8, masking recognizes regex literals (scanner._js_regex_end); the reference implementation applies the same rule character by character

_REF_REGEX_PRECEDERS = "(,=:[!&|?{};+-*%<>~^"
_REF_REGEX_KEYWORDS = {"return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw", "case", "do",
                       "else", "yield", "await"}
_REF_LINE_TERMINATORS = "\n\r\u2028\u2029"
_REF_REGEX_MAX = 1000  # maximum number of characters in a regex body (same as scanner._JS_REGEX_MAX)


def _ref_word_char(ch):
    return ch.isalnum() or ch in "_$"


def _reference_regex_end(code, k, comment_chars):
    """If the / at k starts a regex literal, return the index of the closing /, otherwise None (comment_chars: indices already recognized as comments)"""
    p = k - 1
    while p >= 0 and (code[p].isspace() or p in comment_chars):
        p -= 1
    if p >= 1 and code[p] in "+-" and code[p - 1] == code[p]:  # Postfix ++ or -- after ), ] or a non-keyword name: division
        q = p - 2
        while q >= 0 and (code[q].isspace() or q in comment_chars):
            q -= 1
        start = q
        while start > 0 and _ref_word_char(code[start - 1]):
            start -= 1
        keyword = code[start:q + 1] in _REF_REGEX_KEYWORDS and not (start > 0 and code[start - 1] == ".")
        operand = q >= 0 and (code[q] in ")]" or (_ref_word_char(code[q]) and not keyword))
        if operand and not any(c in _REF_LINE_TERMINATORS for c in code[q + 1:p - 1]):
            return None
    if p >= 0 and code[p] not in _REF_REGEX_PRECEDERS:
        if not _ref_word_char(code[p]):
            return None
        start = p
        while start > 0 and _ref_word_char(code[start - 1]):
            start -= 1
        if code[start:p + 1] not in _REF_REGEX_KEYWORDS or (start > 0 and code[start - 1] == "."):
            return None
    j, in_class = k + 1, False
    while j < len(code) and j < k + 1 + _REF_REGEX_MAX:
        c = code[j]
        if c in _REF_LINE_TERMINATORS:
            return None
        if c == "\\":
            if j + 1 >= len(code) or code[j + 1] in _REF_LINE_TERMINATORS:
                return None
            j += 2
            continue
        if in_class:
            in_class = c != "]"
        elif c == "[":
            in_class = True
        elif c == "/":
            return j
        j += 1
    return None


# The rules of the language the reference follows, written plainly and apart from the product's lexer (the look at
# repair/rf2): a // comment ends at a line terminator (LF, U+2028, U+2029; a lone CR is read as LF first, as the
# product does for its line numbers); a '...' or "..." string ends at its quote, or is cut by a line feed; a template
# literal ends at its own backtick, and its ${ ... } holes are code that runs to the } that closes them (braces
# counted; strings, comments, regex literals and nested templates inside), which the product reads as code (the
# designer's answer 5 of 2026-12-12). A template's string ranges are the pieces of its text, from its backtick or the
# } that closes a hole to the { of the next hole or its closing backtick.
_REF_COMMENT_ENDS = "\n\u2028\u2029"


def _reference_lone_cr_as_lf(code):
    return "".join("\n" if c == "\r" and code[k + 1:k + 2] != "\n" else c for k, c in enumerate(code))


class _ReferenceLexer:
    """The reference's reading of the literals and comments of JavaScript code, one character at a time: one method
    for each form of the lexical grammar (a comment, a quoted string, a slash, the code of a template's hole, a
    template), each taking the index where its form starts and giving the index to read on from. The scan's state is
    the object's: the code, the string ranges and the comment spans found so far, and the indices of the comments'
    characters (which the regex rule passes over when it looks back). A class and not helpers that take the state:
    each method then reads as its rule of the grammar, with no list of state arguments between the rule and the eye,
    and being checked by eye against the language is what the reference is for"""

    def __init__(self, code):
        self.code, self.n = code, len(code)
        self.strings, self.comments, self.comment_chars = [], [], set()

    def comment(self, i):
        code, n = self.code, self.n
        if code.startswith("//", i):
            j = i
            while j < n and code[j] not in _REF_COMMENT_ENDS:
                j += 1
        else:
            j = code.find("*/", i + 2)
            j = n if j == -1 else j + 2
        self.comments.append((i, j))
        self.comment_chars.update(range(i, j))
        return j

    def quoted(self, i):
        code, n = self.code, self.n
        j = i + 1
        while j < n and code[j] != code[i]:
            if code[j] == "\\":
                j += 1
            elif code[j] == "\n":
                break
            j += 1
        self.strings.append((i, j))
        return j + 1

    def slash(self, i):
        code = self.code
        if code.startswith("//", i) or code.startswith("/*", i):
            return self.comment(i)
        end = _reference_regex_end(code, i, self.comment_chars)
        if end is None:
            return i + 1
        self.strings.append((i, end))
        return end + 1

    def hole(self, j):
        """The code of a hole from j: the index of the } that closes it, or n and more when none does"""
        code, n = self.code, self.n
        depth = 0
        while j < n:
            c = code[j]
            if c in "'\"":
                j = self.quoted(j)
                continue
            if c == "`":
                j = self.template(j)
                continue
            if c == "/":
                j = self.slash(j)
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                if depth == 0:
                    return j
                depth -= 1
            j += 1
        return j

    def template(self, i):
        code, n = self.code, self.n
        start, j = i, i + 1
        while j < n:
            if code[j] == "\\":
                j += 2
                continue
            if code[j] == "`":
                self.strings.append((start, j))
                return j + 1
            if code.startswith("${", j):
                self.strings.append((start, j + 1))
                j = self.hole(j + 2)
                if j >= n:
                    return j  # the hole never closes: it stays code
                start = j
            j += 1
        self.strings.append((start, j))
        return j + 1

    def literals(self):
        """(comment spans, string ranges) of the code"""
        code, n = self.code, self.n
        i = 0
        while i < n:
            c = code[i]
            if c in "'\"":
                i = self.quoted(i)
            elif c == "`":
                i = self.template(i)
            elif c == "/":
                i = self.slash(i)
            else:
                i += 1
        return self.comments, self.strings


def _reference_literals(code):
    """(comment spans, string ranges) of code, read one character at a time"""
    return _ReferenceLexer(code).literals()


def _reference_blank(code, spans, keep_ends):
    """code with the characters of each span blanked, line feeds kept; with keep_ends, the first character of each
    span is kept too (a string's quote, the backtick or } of a template piece)"""
    out = list(code)
    for start, end in spans:
        for k in range(start + 1 if keep_ends else start, min(end, len(code))):
            if out[k] != "\n":
                out[k] = " "
    return "".join(out)


def _reference_mask_js_comments(code):
    code = _reference_lone_cr_as_lf(code)
    comments, strings = _reference_literals(code)
    return _reference_blank(code, comments, False), strings


def _reference_mask_js(code):
    masked, strings = _reference_mask_js_comments(code)
    return _reference_blank(masked, strings, True)


def _reference_extract_js_imports(code):
    masked, strings = _reference_mask_js_comments(code)
    found = []
    for pattern in _JS_IMPORT_PATTERNS:
        for match in pattern.finditer(masked):
            if any(start < match.start() <= end for start, end in strings):
                continue
            found.append((match.start(), match.group(2)))
    found.sort()
    return [(module, masked.count("\n", 0, pos) + 1) for pos, module in found]


def _reference_js_declarations(code, pattern):
    masked = _reference_mask_js(code)
    found = []
    for match in pattern.finditer(masked):
        name = next((g for g in match.groups() if g), None)
        if name:
            found.append((name, masked.count("\n", 0, match.start()) + 1))
    return found


TOKENS = [
    "import x from './a';", "import {a,\n b} from \"m\";", "import type { T } from 'types';", "import 'side';",
    "require('r')", "import('d')", "export * from 'e';", "export { q as w } from './q';",
    "'str import x from \"no\"'", "\"esc \\\" import y from 'n'\"", "`tmpl\n import y from 'z'`",
    "// import c from 'c'\n", "/* import d from 'd' \n */", "\n", "\r\n", " ", "\t",
    "function f(){}", "function* gen_items() {}", "const g = () => 1;", "let h = async (a) => a;",
    "const MAX_SIZE = 3;", "class K {}", "class lower_class {}", "\\", "'", "\"", "`", "/", "*", "x",
    ".import('q')", "obj.require('no')", "${", "}", "/*", "*/", "//",
]


EDGE_CASES = ["", "'", "\\", "'\\", "`a\\", "\"\\\n", "/", "/*", "//", "'abc\nimport x from 'y'", "`\n`",
              "a/b/c", "/* */'x'//\n'y'", "'\\\nimport a from \"b\"'"]


def _corpus(seed):
    rng = random.Random(seed)
    yield from EDGE_CASES
    for _ in range(300):
        yield "".join(rng.choice(TOKENS) for _ in range(rng.randint(1, 60)))


def test_the_reference_reads_no_name_of_the_product_but_the_import_patterns():
    """The oracle is worth what it is apart from the product: the reference lexes plainly by the language and uses
    nothing of the product's lexer (the lead's ruling of 2026-12-12). Of the names this module imports from the
    package, the reference's functions and the methods of its lexer use one, the import patterns, which they match on
    the text the reference itself masked; and none of them imports anything"""
    import ast
    import sys
    import types
    module = sys.modules[__name__]
    tree = ast.parse(inspect.getsource(module))
    product = {alias.asname or alias.name.split(".")[0] for node in tree.body
               if isinstance(node, (ast.Import, ast.ImportFrom))
               and (getattr(node, "module", None) or node.names[0].name).split(".")[0] == "headrace"
               for alias in node.names}
    assert product == {"Headrace", "base", "_JS_IMPORT_PATTERNS", "extract_js_imports"}
    reference = [value for name, value in vars(module).items()
                 if name.startswith(("_reference_", "_ref_")) and isinstance(value, types.FunctionType)]
    reference += [value for value in vars(_ReferenceLexer).values() if isinstance(value, types.FunctionType)]
    assert {_reference_extract_js_imports, _reference_mask_js, _reference_regex_end, _ReferenceLexer.template,
            _ReferenceLexer.hole} <= set(reference)
    used = set()
    for function in reference:
        pending = [function.__code__]
        while pending:
            code = pending.pop()
            used.update(code.co_names)
            pending.extend(const for const in code.co_consts if isinstance(const, types.CodeType))
        assert not [node for node in ast.walk(ast.parse(inspect.getsource(function).lstrip()))
                    if isinstance(node, (ast.Import, ast.ImportFrom))], function.__name__
    assert used & product == {"_JS_IMPORT_PATTERNS"}


@pytest.mark.parametrize("seed", range(4))
def test_results_match_the_reference_implementation(seed):
    from headrace.scanner import _mask_js_comments
    for code in _corpus(seed):
        assert base.mask_js(code) == _reference_mask_js(code), code
        assert _mask_js_comments(code) == _reference_mask_js_comments(code), code
        assert extract_js_imports(code) == _reference_extract_js_imports(code), code
        for pattern in (base.JS_FUNCTION_DECL, base.JS_CLASS_DECL, base.JS_CONST_DECL):
            assert base.js_declarations(code, pattern) == _reference_js_declarations(code, pattern), code


# ---------- Performance regression ----------

UNIT = ("function handler{i}(a) {{ return 'v' + a; }}"
        "var dep{i} = require('../repositories/repo{i}');"
        "/* c{i} */ const LIMIT_{i} = \"{i}\";")


def _generated_js(separator: str, size: int = 1_000_000) -> str:
    parts, total, i = [], 0, 0
    while total < size:
        part = UNIT.format(i=i)
        parts.append(part)
        total += len(part) + len(separator)
        i += 1
    return separator.join(parts)


@pytest.fixture
def layered(tmp_path):
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(LAYER_RULES, encoding="utf-8")
    (tmp_path / "src" / "views").mkdir(parents=True)
    (tmp_path / "src" / "repositories").mkdir(parents=True)
    return tmp_path


@pytest.mark.parametrize("separator", ["", "\n"], ids=["minified", "multiline"])
def test_one_megabyte_js_is_checked_quickly(layered, separator):
    """The check of a megabyte against that of a quarter, taken in turn: four times the input in at most 8 times the
    time, the baseline counted as at least 100 ms (tests/_timing.py; AZL-53: an absolute bound of 1.5 s before, which
    a loaded matrix lane reached). Mutant: parse_js_symbols quadratic above 600K"""
    small, code = _generated_js(separator, QUARTER), _generated_js(separator, WHOLE)
    guard = Headrace(str(layered))
    guard.scan_project()
    small_time, large_time = in_turn(lambda: guard.check_new_code("src/views/bundle.js", small),
                                     lambda: guard.check_new_code("src/views/bundle.js", code))
    assert large_time < 8 * max(small_time, 0.1), f"quarter {small_time:.3f}s, whole {large_time:.3f}s"
    result = guard.check_new_code("src/views/bundle.js", code)
    # The check really ran: the forbidden dependency is found (reported once per line) with the correct line number
    dependency = [v for v in result.violations if v.type == "dependency"]
    assert dependency and result.go_ahead is False
    if separator:
        assert [v.line for v in dependency][:3] == [1, 2, 3]
    else:
        assert {v.line for v in dependency} == {1}


def test_one_megabyte_import_extraction_is_linear():
    """The imports of a megabyte against those of a quarter, taken in turn, on the terms of the check above (AZL-53:
    an absolute bound of 1.5 s before), each measurement EXTRACTIONS extractions. Mutants: extract_js_imports
    quadratic above 600K; the line of each import counted over a third of the text before it (a ratio of 14)"""
    small, code = _generated_js("\n", QUARTER), _generated_js("\n", WHOLE)
    small_time, large_time = in_turn(lambda: [extract_js_imports(small) for _ in range(EXTRACTIONS)],
                                     lambda: [extract_js_imports(code) for _ in range(EXTRACTIONS)])
    assert large_time < 8 * max(small_time, 0.1), f"quarter {small_time:.3f}s, whole {large_time:.3f}s"
    imports = extract_js_imports(code)
    assert imports[:2] == [("../repositories/repo0", 1), ("../repositories/repo1", 2)]
