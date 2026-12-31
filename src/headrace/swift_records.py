"""
Swift records - the records the Swift recognizer returns (types, functions, constants and enum cases, imports, and
the generic parameter names of a file) and the tables the checks share

Moved unchanged out of swift_symbols, which re-exports every name; they sit below the declaration walker
(swift_walk), the reader of its heads (swift_heads) and the readers of names and members (swift_references), which
all use them. It imports budgets alone of Headrace (the row "#if depth" and the frame of a stack cut there).
"""
from typing import Iterable, List, NamedTuple, Tuple

from .budgets import gates_truncated, limit


Gates = Tuple[Tuple[int, int, str], ...]


class SwiftType(NamedTuple):
    """A type: name (for an extension the extended type, as extended); line of its name; kind (class, struct, enum,
    actor, protocol, extension, typealias); access (open, public, package, internal, fileprivate, private); the
    modifiers and attributes written before it; inherits: the names of its inheritance list; container: the dotted
    path of the types that hold it ("" at file level); nested: whether a type or function holds it; gates: the #if
    stack; extended: the extended type of an extension ("" otherwise); allowed: a naming suppression covers it"""
    name: str
    line: int
    kind: str
    access: str
    modifiers: Tuple[str, ...]
    attributes: Tuple[str, ...]
    inherits: Tuple[str, ...]
    container: str
    nested: bool
    gates: Gates
    extended: str
    allowed: bool


class SwiftFunction(NamedTuple):
    """A function: name with argument labels (parse(_:into:)); base (parse, init, deinit, subscript, or the operator);
    line of its name (of the init, deinit or subscript keyword); kind (func, init, deinit, subscript, local,
    operator); container (the type path, the extended type for an extension member, the enclosing function for a
    local function) and container_kind (class, struct, enum, actor, protocol, extension, func or ""); has_body;
    attributes (by name); modifiers; access; gates (the #if stack); test (an @Test function or an XCTest method);
    allowed (a naming suppression covers it)"""
    name: str
    base: str
    line: int
    kind: str
    container: str
    container_kind: str
    has_body: bool
    attributes: Tuple[str, ...]
    modifiers: Tuple[str, ...]
    access: str
    gates: Gates
    test: bool
    allowed: bool


class SwiftConstant(NamedTuple):
    """A constant: name; kind (let at file level, static for a static let of a type or extension, case for an enum
    case); container (the dotted type path, "" at file level); line of its name; access; gates (an enum case
    carries its enum's); allowed"""
    name: str
    kind: str
    container: str
    line: int
    access: str
    gates: Gates
    allowed: bool


class SwiftImport(NamedTuple):
    """An import directive: path as the scan entry records it (M, M.Sub, struct:M.T, testable:M, exported:M); module
    (the first segment of the path); kind (module, struct, class, enum, protocol, typealias, func, var, let,
    testable, exported); line; can_import (an enclosing #if condition holds canImport(...)); gates"""
    path: str
    module: str
    kind: str
    line: int
    can_import: bool
    gates: Gates


class SwiftSymbols(NamedTuple):
    """Everything the recognizer finds in one file, each list in source order; comments: (line, text) of the
    swiftlint: and swift-format-ignore comments that were read for the suppressions"""
    types: List[SwiftType]
    functions: List[SwiftFunction]
    constants: List[SwiftConstant]
    imports: List[SwiftImport]
    comments: List[Tuple[int, str]]
    generic_names: Tuple[str, ...] = ()  # The generic parameter names the file declares, in order of first sight
    # The records of where the walk reached a row of budgets.TABLE ("#if depth"; line K16 Qt), each once, which the
    # scan entry keeps (FileInfo.cuts); result_notes.Cut, the file left out
    cuts: tuple = ()


class GenericNames(tuple):
    """The generic parameter names a file declares (a tuple of names, in order of first sight) with the declarations
    that introduce them: scopes holds (first offset, last offset, names) of each such declaration in the masked source,
    from its keyword to the } that closes its body (or to the end of its signature when it has none). A name is no
    reference only within a declaration that introduces it (Addendum 7)"""

    def __new__(cls, names: Iterable[str] = (), scopes: Iterable[Tuple[int, int, Tuple[str, ...]]] = ()):
        found = super().__new__(cls, names)
        found.scopes = tuple(scopes)
        return found

    def __reduce__(self):
        return GenericNames, (tuple(self), self.scopes)


# ---------- the tables the checks share ----------

# A file that uses more distinct upper-case names (or qualified pairs) than this records none (referenced_names)
MAX_REFERENCED_NAMES = 10000
# The attribute of a swift-testing test function, and the attributes whose function carries a native name
TEST_ATTRIBUTE = "Test"
NATIVE_ATTRIBUTES = frozenset({"_cdecl", "_silgen_name"})
# The SwiftLint rule ids that exempt names: identifier_name (functions, constants, enum cases), type_name (types)
SWIFTLINT_IDENTIFIER, SWIFTLINT_TYPE, SWIFTLINT_ALL = "identifier_name", "type_name", "all"
# The swift-format rule whose ignore comments exempt names
SWIFT_FORMAT_NAMING_RULE = "AlwaysUseLowerCamelCase"
ACCESS_LEVELS = ("open", "public", "package", "internal", "fileprivate", "private")
TYPE_KINDS = ("class", "struct", "enum", "actor", "protocol", "extension", "typealias")
_MODIFIERS = frozenset(ACCESS_LEVELS) | frozenset(
    "static class final override mutating nonmutating nonisolated convenience required indirect unowned weak lazy "
    "dynamic optional prefix postfix infix consuming borrowing distributed".split())
_TYPE_HEADS = frozenset({"class", "struct", "enum", "actor", "protocol", "extension"})
_DECLARATION_IMPORT_KINDS = frozenset({"struct", "class", "enum", "protocol", "typealias", "func", "var", "let"})
_ACCESSOR_WORDS = frozenset({"get", "set", "async", "throws", "mutating", "nonmutating"})
# The words that continue a signature or a type head on the next line
_TAIL_WORDS = frozenset({"where", "throws", "rethrows", "async", "reasync"})
_MAX_RUN = 64
# The #if stack keeps at most this many frames; a record under deeper nesting carries the outermost ones and then
# GATES_TRUNCATED, the frame that marks its stack as truncated (the deeper directives are still counted): the number
# of the row "#if depth" of the one table (budgets.TABLE), and the frame budgets builds from it (line K16 Qt, N-89)
MAX_IF_DEPTH = limit("#if depth", "swift")
GATES_TRUNCATED = gates_truncated("swift")
