"""The Go part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a Go file gives,
and the Go parse of a single file."""
import itertools
import re
from typing import Dict, List, Tuple

from ..budgets import NameWeight, Where
from ..masking_lexicon import NAMES
from ..source_masking import mask_source, _matching, _word
from ..tree_sitter_parser import declared_function_report
from ..checkers.base import is_generated_go, line_at, newline_offsets
from ..file_info import FileInfo, _masked_source, _note_ranges, record_definitions


class _Positions:
    """All positions of a character in the text; next(pos) returns the first position at or after pos (-1 when there is none)"""

    def __init__(self, text: str, char: str):
        self._positions = [m.start() for m in re.finditer(re.escape(char), text)]

    def next(self, pos: int) -> int:
        from bisect import bisect_left
        index = bisect_left(self._positions, pos)
        return self._positions[index] if index < len(self._positions) else -1


def _ordered(found: List[tuple]) -> List[str]:
    """Names from [(position, name)], sorted by source position"""
    return [name for _, name in sorted(found, key=lambda item: item[0])]


def _blank_nested(text: str, opening: str, closing: str) -> str:
    """Replace the content inside matched brackets (the first level and deeper) with whitespace"""
    out, depth = [], 0
    for ch in text:
        if ch == opening:
            depth += 1
            out.append(ch if depth == 1 else " ")
        elif ch == closing:
            depth = max(0, depth - 1)
            out.append(ch if depth == 0 else " ")
        else:
            out.append(ch if depth == 0 or ch == "\n" else " ")
    return "".join(out)


# --- Go ---
# The Go recognizer: the scan's parse_go_source and headrace.go_symbols (lines, receivers, type kinds, constants and
# import aliases for the single-file checks) share these regexes and helpers, so both always see the same names.
# A name is what the Go specification's Identifiers says, asked of masking_lexicon.NAMES (design K13, line L9;
# ledger N-192): a Unicode letter or _ first, then letters and decimal digits
_GO_NAME = NAMES["go"].pattern.pattern
_GO_FUNC = re.compile(_word("func") + r"\s+(?:\((?P<receiver>[^)]{0,300})\)\s*)?(?P<name>" + _GO_NAME + r")\s*"
                      r"(?:\[[^\]]{0,300}\]\s*)?\(")
# A type parameter list starts with a parameter name followed by its constraint or a comma ([T any], [K, V any]): an
# array or slice type ([]struct{...}, [4]struct{...}) is no type parameter list, and such a type is no struct type
_GO_TYPE_PARAMS = r"\s*\[\s*(?:" + _GO_NAME + r")[\s,][^\]]{0,300}\]\s*"
_GO_TYPE = re.compile(_word("type") + r"\s+(" + _GO_NAME + r")(?:" + _GO_TYPE_PARAMS
                      + r"|\s+)(?:struct|interface)\b")
_GO_TYPE_GROUP = re.compile(_word("type") + r"\s*\(")
_GO_GROUP_SPEC = re.compile(r"^\s*(" + _GO_NAME + r")(?:" + _GO_TYPE_PARAMS + r"|\s+)(?:struct|interface)\b",
                            re.MULTILINE)
# A line containing a non-whitespace character (up to its newline): the start of the following line is a start position for _go_group_specs to try. Matching starts at the beginning of a line (^ in multiline mode):
# unanchored, a whole line without a newline (for example a group written on one line) would be scanned to the end of the line from every non-whitespace character in it, again quadratic
_NON_BLANK_LINE = re.compile(r"^[^\S\n]*\S[^\n]*\n", re.MULTILINE)
_GO_IMPORT = re.compile(_word("import") + r"\s+(?:(?P<alias>[\w.]+)\s+)?(?P<path>\"[^\"\n]*\"|`[^`]*`)")
_GO_IMPORT_GROUP = re.compile(_word("import") + r"\s*\(")
_GO_GROUP_IMPORT = re.compile(r"(?:^|(?<=[(;]))[ \t]*(?:(?P<alias>[\w.]+)\s+)?(?P<path>\"[^\"\n]*\"|`[^`]*`)",
                              re.MULTILINE)


def _go_group_specs(body: str):
    """Exactly the same matches as _GO_GROUP_SPEC.finditer(body), but only tried at the start of lines whose "previous line contains a non-whitespace character" (and at the very beginning).

    The regex starts with ^\\s*: from the start of any line in a run of blank lines (lines with only whitespace), \\s* reaches the same non-whitespace character, with the same result;
    when the earliest such line start succeeds, the whole run of blank lines is inside the match, and when it fails, the later line starts fail too. With a line-by-line finditer, the start of every blank line
    rescans all the blank lines after it (N blank lines cost N squared). The earliest line start is either the beginning, or its previous line contains a non-whitespace character
    (the previous match ends with struct/interface, and the line it ends on also contains a non-whitespace character), so only those line starts are tried."""
    starts = itertools.chain((0,), (line.end() for line in _NON_BLANK_LINE.finditer(body)))
    resume = 0
    for start in starts:
        if start < resume:
            continue
        match = _GO_GROUP_SPEC.match(body, start)
        if match:
            resume = match.end()
            yield match


def _at_line_start(text: str, position: int) -> bool:
    """Whether position starts a line: a Go declaration there is a package-level one by the gofmt layout, while the
    declarations inside a function body are indented"""
    return position == 0 or text[position - 1] == "\n"


def _go_type_groups(masked: str):
    """(offset of the body, body with nested braces and parentheses blanked, whether the group is a package-level one
    (its type keyword starts a line, see _at_line_start)) of each closed type ( ... ) group"""
    covered = 0
    for group in _GO_TYPE_GROUP.finditer(masked):
        start = group.end() - 1
        if start < covered:
            continue
        end = _matching(masked, start, "(", ")")
        covered = end
        if end >= len(masked):
            continue  # Unclosed group
        yield (start + 1, _blank_nested(_blank_nested(masked[start + 1:end], "{", "}"), "(", ")"),
               _at_line_start(masked, group.start()))


def _go_struct_and_interface_types(masked: str, groups: list) -> List[tuple]:
    """(match position, name, name position, kind) of the package-level struct and interface declarations, single and
    in the type ( ... ) groups from _go_type_groups; kind is the keyword, struct or interface. A declaration counts
    when its type keyword starts a line (_at_line_start): the types a function declares are local to it"""
    def kind(text: str, end: int) -> str:
        return "interface" if text.endswith("interface", 0, end) else "struct"

    found = [(m.start(), m.group(1), m.start(1), kind(masked, m.end())) for m in _GO_TYPE.finditer(masked)
             if _at_line_start(masked, m.start())]
    for offset, body, package_level in groups:
        if not package_level:
            continue
        found += [(offset + m.start(), m.group(1), offset + m.start(1), kind(body, m.end()))
                  for m in _go_group_specs(body)]
    return found


def _go_imports(code: str, masked: str) -> List[tuple]:
    """(path position, path, alias) of each import in source order; the path is sliced from the original code"""
    def entry(m):
        return m.start("path"), code[m.start("path") + 1:m.end("path") - 1], m.group("alias")

    found = [entry(m) for m in _GO_IMPORT.finditer(masked)]
    closers = _Positions(masked, ")")
    covered = 0
    for group in _GO_IMPORT_GROUP.finditer(masked):
        start = group.end()
        if start < covered:
            continue
        end = closers.next(start)
        if end == -1:
            break  # Unclosed group
        covered = end
        found += [entry(m) for m in _GO_GROUP_IMPORT.finditer(masked, start, end)]
    # The weight of the import paths, which resolution shortens one segment at a time (budgets.NameWeight: a path too
    # heavy to walk is code too complex; repair line R-E, 16-7)
    weight = NameWeight(Where("an import declaration", "the import declarations"))
    for _, path, _ in found:
        weight.add(path, "/")
    return sorted(found, key=lambda item: item[0])


def parse_go_source(code: str) -> tuple:
    masked = mask_source(code, "go")
    functions = [m.group("name") for m in _GO_FUNC.finditer(masked)]
    groups = list(_go_type_groups(masked))
    classes = [(position, name) for position, name, _, _ in _go_struct_and_interface_types(masked, groups)]
    imports = [path for _, path, _ in _go_imports(code, masked)]
    return functions, _ordered(classes), imports


class _GoEntries:
    """The Go extraction and parse methods of ProjectScanner"""

    def _extract_go(self, info: FileInfo, content: str) -> None:
        """Go: functions, types and imports always come from the regex rules of parse_go_source (the ones go_symbols
        gives the naming, duplicate and function length checks), with or without tree-sitter, so both give the same entry: functions are the functions
        and methods in source order, top_level_functions the functions without a receiver (the package-level ones),
        classes the struct and interface types, imports the import paths; func literals are not functions.
        Tree-sitter only supplies function line counts, from the func line to the closing brace, through
        declared_function_report (name and line must both match a declaration, as for JS/TS); every other function
        has a line count of 0 (unknown), and so has every function of a generated file (is_generated_go), which the
        function length check does not cover. Go has no named nested functions, so every Go function is a leaf: a closure
        counts toward the lines of the function that holds it, and nested_functions stays empty."""
        masked = _masked_source(content, "go")
        # The matches go_symbols.go_functions reads its functions from: a match with a receiver is a method
        functions = list(_GO_FUNC.finditer(masked))
        groups = list(_go_type_groups(masked))
        info.classes = _ordered([(position, name)
                                 for position, name, _, _ in _go_struct_and_interface_types(masked, groups)])
        found = _go_imports(content, masked)
        info.imports = [path for _, path, _ in found]
        content_lines = newline_offsets(content)  # one index of the line breaks: a count per import was quadratic
        info.import_lines = [line_at(content_lines, position) for position, _, _ in found]
        info.functions = [match.group("name") for match in functions]
        info.top_level_functions = [match.group("name") for match in functions if match.group("receiver") is None]
        info.function_lines = {name: 0 for name in info.functions}
        # A generated file (// Code generated ... DO NOT EDIT.) is recorded, so the name maps prefer a hand-written
        # declarer; it gets no function length check, so its functions are not measured either: the refactoring
        # suggestions and the scan trend, which read these counts, leave it out
        info.generated = is_generated_go(content)
        if not self._use_tree_sitter or not functions or info.generated:
            return
        newlines = newline_offsets(masked)
        declared = [(match.group("name"), line_at(newlines, match.start())) for match in functions]
        details, reason, unread = declared_function_report(info.path, content, declared, parser=self._ts_parser)
        self._note_unmeasured(info, reason, unread)
        _note_ranges([(name, line, length) for (name, line), (length, *_) in details.items()])
        definitions: Dict[str, List[Tuple[int, int, int]]] = {}
        for (name, line), (length, *_) in details.items():
            definitions.setdefault(name, []).append((line, length, length))
            # A name declared more than once (methods of several types) is judged by its longest function
            info.function_lines[name] = max(info.function_lines[name], length)
        record_definitions(info, definitions)

    def _parse_go(self, content: str) -> tuple:
        """Go: func (including methods and generics), struct/interface types (including grouped type ( ... )), import (including aliases, _, . and groups)"""
        return parse_go_source(content)
