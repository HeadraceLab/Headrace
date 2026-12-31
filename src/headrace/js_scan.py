"""The JS/TS part of the scan: the imports and re-exports of a JavaScript or TypeScript source (type-only ones told
apart) and its symbols. The scanner re-exports parse_js_symbols, the name tests patch."""
import re
from typing import List

from .js_masking import _is_js_word_char, _mask_js_comments


def _js_keyword(keyword: str) -> str:
    """The character before the keyword is not ., an identifier character or $. The literal is written first and then checked with a fixed-width lookbehind (as in _word):
    re can then locate it quickly by its literal prefix, several times faster than starting with the lookbehind, with identical matches"""
    return keyword + r"(?<![.\w$]" + keyword + ")"


_JS_IMPORT_PATTERNS = [
    # import X from 'm' / import {a,\n b} from 'm' / import * as ns from 'm' / import type {T} from 'm'
    # Between import and from: at least three characters, starting and ending with whitespace, made up only of [\w*$\s{},] (type is among them); the nearest from is taken.
    # Matches exactly the same as \s+(?:type\s+)?[\w*$\s{},]+?\s+from; that form has three adjacent quantifiers that can all match whitespace,
    # so when import is followed by a long run of whitespace, every way of splitting the whitespace is tried (cubic complexity)
    re.compile(_js_keyword("import") + r"(?=\s)[\w*$\s{},]{3,}?(?<=\s)from\s*(['\"])([^'\"\n]+)\1"),
    # import 'm' (side effects only)
    re.compile(_js_keyword("import") + r"\s*(['\"])([^'\"\n]+)\1"),
    # export * from 'm' / export {a as b} from 'm' / export type {T} from 'm'
    re.compile(_js_keyword("export") + r"\s+(?:type\s+)?(?:\*(?:\s+as\s+[\w$]+)?|\{[^}]*\})\s*from\s*(['\"])([^'\"\n]+)\1"),
    # import('m') / require('m')
    re.compile(r"(?:" + _js_keyword("import") + "|" + _js_keyword("require") + r")\s*\(\s*(['\"`])([^'\"`\n]+)\1\s*\)"),
]
# See _js_import_matches: where the scan of the run of characters between import and from in import X from 'm' really starts, and that run of characters
_JS_IMPORT_CLAUSE_START = re.compile(_js_keyword("import") + r"(?=\s)")
_JS_IMPORT_CLAUSE = re.compile(r"[\w*$\s{},]*")
# Start of the brace branch of export { … } from 'm'; the same regex with only the export * branch (same groups as _JS_IMPORT_PATTERNS[2])
_JS_EXPORT_BRACE_START = re.compile(_js_keyword("export") + r"\s+(?:type\s+)?\{")
_JS_EXPORT_STAR = re.compile(_js_keyword("export") + r"\s+(?:type\s+)?\*(?:\s+as\s+[\w$]+)?\s*from\s*(['\"])([^'\"\n]+)\1")
# TypeScript type-only imports and re-exports, matched at the start of a match of _JS_IMPORT_PATTERNS[0] / [2]: the type keyword right after
# import or export. import type from 'm' and import type, { X } from 'm' import a default binding named type and are not type-only
_JS_TYPE_ONLY_IMPORT = re.compile(r"import\s+type(?![\w$])(?!\s*(?:,|from\s*['\"]))")
_JS_TYPE_ONLY_EXPORT = re.compile(r"export\s+type(?![\w$])")


def _js_import_matches(masked: str, index: int):
    """Matches of _JS_IMPORT_PATTERNS[index].finditer(masked), exactly the same; the first two skip start positions that can never succeed.

    import X from 'm' (index 0): between import and from there can be an arbitrarily long run of [\\w*$\\s{},]. When an import (followed by whitespace)
    does not match, a later import within that run can only use fewer froms (same run, later start), so none of them match either; with a start-by-start
    finditer every import rescans the whole run, so "import " repeated N times costs N squared. Hence later imports within that run are skipped.
    export { … } from 'm' (index 2): the brace branch scans from { to the next }. When the brace branch fails from one start position, any export before that }
    also reaches the same } through the brace branch and likewise cannot be followed by from, so only the export * branch (_JS_EXPORT_STAR) needs to be tried."""
    pattern = _JS_IMPORT_PATTERNS[index]
    if index not in (0, 2):
        yield from pattern.finditer(masked)
        return
    keyword = "import" if index == 0 else "export"
    resume = brace_failed_before = 0
    for found in re.finditer(keyword, masked):
        start = found.start()
        if start < resume:
            continue
        if index == 2 and start < brace_failed_before:
            match = _JS_EXPORT_STAR.match(masked, start)
        else:
            match = pattern.match(masked, start)
        if match:
            resume = match.end()
            yield match
        elif index == 0:
            if _JS_IMPORT_CLAUSE_START.match(masked, start):
                resume = _JS_IMPORT_CLAUSE.match(masked, found.end()).end()
        elif start >= brace_failed_before:
            brace = _JS_EXPORT_BRACE_START.match(masked, start)
            if brace:
                close = masked.find("}", brace.end())
                brace_failed_before = len(masked) if close == -1 else close


def extract_js_imports(code: str) -> List[tuple]:
    """Extract JavaScript/TypeScript dependencies: static import (including multi-line and type-only), side-effect import,
    export ... from, dynamic import() and require(). Look-alike text inside comments and strings is ignored. Type-only imports
    (import type ... from 'm', export type ... from 'm') are included here, as the layer dependency check of a single file counts
    them; the scan results (parse_js_symbols) leave them out.

    Returns [(module, line number)] in order of appearance. Both the string range test and line numbers use binary search, so it is linear overall (fast even on large bundles).
    """
    return _js_imports_in(*_mask_js_comments(code))


def _js_type_only(masked: str, index: int, match) -> bool:
    """Whether this match of _JS_IMPORT_PATTERNS[index] is a type-only import or re-export (TypeScript import type / export type ... from 'm',
    import type X = require('m')); an inline type modifier (import { type T, U } from 'm') is not"""
    if index == 0:
        return _JS_TYPE_ONLY_IMPORT.match(masked, match.start()) is not None
    if index == 2:
        return _JS_TYPE_ONLY_EXPORT.match(masked, match.start()) is not None
    if index == 3 and masked.startswith("require", match.start()):
        return _js_type_only_require(masked, match.start())
    return False


def _space_before(text: str, end: int) -> int:
    """The start of the run of whitespace that ends at end (end itself when there is none)"""
    while end > 0 and text[end - 1].isspace():
        end -= 1
    return end


def _js_type_only_require(masked: str, start: int) -> bool:
    """Whether the require('m') at start is the value of a TypeScript import type X = require('m'): reading backwards,
    =, an identifier, the keyword type and the keyword import, separated by whitespace. Each step stops at the first
    character that does not fit, and the text it reads back over (whitespace, =, an identifier) cannot hold another
    require(, so the checks of all matches together stay linear"""
    end = _space_before(masked, start)
    if end == 0 or masked[end - 1] != "=":
        return False
    name_end = _space_before(masked, end - 1)
    name_start = name_end
    while name_start > 0 and _is_js_word_char(masked[name_start - 1]):
        name_start -= 1
    type_end = _space_before(masked, name_start)
    if name_start == name_end or type_end == name_start or not masked.startswith("type", type_end - 4, type_end):
        return False
    import_end = _space_before(masked, type_end - 4)
    if import_end == type_end - 4 or not masked.startswith("import", import_end - 6, import_end):
        return False
    return import_end == 6 or not (_is_js_word_char(masked[import_end - 7]) or masked[import_end - 7] == ".")


def _js_imports_in(masked: str, strings: List[tuple], include_type_only: bool = True) -> List[tuple]:
    """The matching part of extract_js_imports: masked and strings are the result of _mask_js_comments; with include_type_only false,
    type-only imports and re-exports are left out (see _js_type_only)"""
    from bisect import bisect_left
    # String ranges are in ascending order of start and do not overlap: only the last range starting before pos needs checking
    starts = [start for start, _ in strings]

    def inside_string(pos: int) -> bool:
        index = bisect_left(starts, pos) - 1
        return index >= 0 and pos <= strings[index][1]

    found = []
    for index in range(len(_JS_IMPORT_PATTERNS)):
        for match in _js_import_matches(masked, index):
            if inside_string(match.start()) or (not include_type_only and _js_type_only(masked, index, match)):
                continue
            found.append((match.start(), match.group(2)))
    found.sort()
    newlines = [m.start() for m in re.finditer("\n", masked)] if found else []
    return [(module, bisect_left(newlines, pos) + 1) for pos, module in found]


def parse_js_symbols(code: str) -> tuple:
    """JS/TS (functions [(name, line number)], classes [(name, line number)], dependencies [(module, line number)]). Comments and strings are scanned only once:
    dependencies are taken from the comment-masked code by the rules of extract_js_imports, without the type-only imports (import type / export type ... from 'm',
    which are not dependencies in the scan results, as Python imports under if TYPE_CHECKING: are not); functions and classes are matched, after string contents
    are masked too, by the rules of checkers.base.js_symbols (exactly what the naming and duplicate checks recognize; an arrow function must contain =>)."""
    from .checkers.base import blank_js_strings, js_symbols_in
    masked, strings = _mask_js_comments(code)
    functions, classes = js_symbols_in(blank_js_strings(masked, strings))
    return functions, classes, _js_imports_in(masked, strings, include_type_only=False)
