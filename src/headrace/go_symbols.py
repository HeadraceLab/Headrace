"""
Go symbols - the regex recognizer for Go declarations and imports, for the single-file checks

The functions, struct and interface types and imports are found by the same regexes and helpers as the scan's
scanner.parse_go_source, so the checks and the scan index always see the same names, with or without tree-sitter;
this module adds what the checks need on top: line numbers, receiver type names, the kind of each type declaration
(the other type declarations included), package-level constants and import aliases. Everything is matched on the
masked source (source_masking.mask_source: comments and the contents of string, rune and raw string literals are
blanked, offsets and newlines kept), so look-alike text in comments and strings is never a symbol; import paths are
sliced from the original source.

Package-level constants are recognized by the gofmt layout: a package-level const declaration starts at the
beginning of a line, while declarations inside functions are indented.
"""
import re
from typing import List, NamedTuple, Optional, Tuple

from .checkers.base import line_at, newline_offsets
from .masking_lexicon import NAMES
from .scanner import _GO_FUNC, _blank_nested, _go_imports, _go_struct_and_interface_types, _go_type_groups
from .source_masking import _matching, _word, mask_source


class GoFunction(NamedTuple):
    """A function or method: name, line of the func keyword, and the receiver's type name (None for a function)"""
    name: str
    line: int
    receiver: Optional[str]


class GoType(NamedTuple):
    """A type declaration: name, line, and kind ("struct", "interface", or "other" for every other type)"""
    name: str
    line: int
    kind: str


class GoImport(NamedTuple):
    """An import: path, line of the path, and alias (None, "_", "." or an identifier)"""
    path: str
    line: int
    alias: Optional[str]


# What a Go name is: the Go specification's Identifiers, asked of masking_lexicon.NAMES by every name below and by the
# scan's patterns (scan_entries/go), so that the receiver, the declarations and the scan read a name one way (design
# K13, line L9; ledger N-192)
_NAME = NAMES["go"].pattern
_RECEIVER_IDENT = _NAME
_NAME_LIST = r"(?:" + _NAME.pattern + r")(?:[ \t]*,[ \t]*(?:" + _NAME.pattern + r"))*"
# Any type declaration, single or one spec per line of a group: the struct and interface ones are those of the scan,
# the rest are of kind "other"
_ANY_TYPE = re.compile(_word("type") + r"\s+(" + _NAME.pattern + r")")
_ANY_GROUP_SPEC = re.compile(r"^[ \t]*(" + _NAME.pattern + r")(?:[ \t]*\[[^\]\n]{0,300}\][ \t]*|[ \t]+|[ \t]*(?==))"
                             r"[^\s;)]", re.MULTILINE)
# Package-level constants (gofmt layout: const at the start of a line); a spec starts with a name list
_CONST = re.compile(r"^const[ \t]+(" + _NAME_LIST + r")", re.MULTILINE)
_CONST_GROUP = re.compile(r"^const[ \t]*\(", re.MULTILINE)
_CONST_SPEC = re.compile(r"^([ \t]*)(" + _NAME_LIST + r")", re.MULTILINE)
_KEYWORDS = frozenset({
    "break", "case", "chan", "const", "continue", "default", "defer", "else", "fallthrough", "for", "func", "go",
    "goto", "if", "import", "interface", "map", "package", "range", "return", "select", "struct", "switch", "type",
    "var"})


def _masked(code: str, masked: Optional[str]) -> str:
    return mask_source(code, "go") if masked is None else masked


def _receiver_type(receiver: Optional[str]) -> Optional[str]:
    """The receiver's type name: (s *Server) is "Server", (p *Pair[T]) is "Pair"; None for a function"""
    if receiver is None:
        return None
    names = _RECEIVER_IDENT.findall(receiver.split("[", 1)[0])
    return names[-1] if names else None


def go_functions(code: str, masked: Optional[str] = None) -> List[GoFunction]:
    """Functions and methods in source order, with the line of their func keyword and the receiver's type name
    (without the pointer, the receiver's parameter name and type parameters). Function literals have no name and
    are not included. Pass masked (mask_source(code, "go")) to reuse one masking."""
    masked = _masked(code, masked)
    newlines = newline_offsets(masked)
    return [GoFunction(m.group("name"), line_at(newlines, m.start()), _receiver_type(m.group("receiver")))
            for m in _GO_FUNC.finditer(masked)]


def go_types(code: str, masked: Optional[str] = None) -> List[GoType]:
    """Type declarations, single and in type ( ... ) groups, in source order. The struct and interface declarations
    are exactly the scan's classes (package-level ones); every other declaration (type ID string, type Alias = int,
    type rows []struct{...}, and the types declared inside a function) is of kind "other"."""
    masked = _masked(code, masked)
    newlines = newline_offsets(masked)
    groups = list(_go_type_groups(masked))
    found = {position: (name, kind) for _, name, position, kind in _go_struct_and_interface_types(masked, groups)}
    others = [(m.start(1), m.group(1)) for m in _ANY_TYPE.finditer(masked)]
    for offset, body, _ in groups:
        others += [(offset + m.start(1), m.group(1)) for m in _ANY_GROUP_SPEC.finditer(body)]
    for position, name in others:
        if position not in found and name not in _KEYWORDS:
            found[position] = (name, "other")
    return [GoType(name, line_at(newlines, position), kind) for position, (name, kind) in sorted(found.items())]


def _names(names: str, offset: int) -> List[Tuple[int, str]]:
    """(position, name) of each name in a comma-separated name list starting at offset, without the blank identifier"""
    return [(offset + m.start(), m.group()) for m in _NAME.finditer(names) if m.group() != "_"]


def go_constants(code: str, masked: Optional[str] = None) -> List[Tuple[str, int]]:
    """Package-level constants as (name, line), in source order: const Name ... and the specs of const ( ... ) groups
    that start at the beginning of a line (gofmt layout). In a group, a spec is a line at the indentation of the
    group's first spec, so the continuation lines of a value (indented further) are not constants; the blank
    identifier _ is left out."""
    masked = _masked(code, masked)
    newlines = newline_offsets(masked)
    found = []
    for m in _CONST.finditer(masked):
        found += _names(m.group(1), m.start(1))
    covered = 0
    for group in _CONST_GROUP.finditer(masked):
        start = group.end() - 1
        if start < covered:
            continue
        end = _matching(masked, start, "(", ")")
        covered = end
        if end >= len(masked):
            continue  # Unclosed group
        body = _blank_nested(_blank_nested(masked[start + 1:end], "{", "}"), "(", ")")
        indent = None
        for m in _CONST_SPEC.finditer(body):
            indent = m.group(1) if indent is None else indent
            if m.group(1) == indent:
                found += _names(m.group(2), start + 1 + m.start(2))
    return [(name, line_at(newlines, position)) for position, name in sorted(found)]


def go_imports(code: str, masked: Optional[str] = None) -> List[GoImport]:
    """Imports as (path, line, alias), single and grouped, with double-quoted or raw string paths, in source order
    (the order of the scan's imports)"""
    masked = _masked(code, masked)
    newlines = newline_offsets(masked)
    return [GoImport(path, line_at(newlines, position), alias) for position, path, alias in _go_imports(code, masked)]
