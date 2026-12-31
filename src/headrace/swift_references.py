"""
Swift references - the names and members a Swift file uses and declares, read from its masked source: the uses of
identifiers with their qualifiers, the names a file declares, the scopes of its generic parameters, the member and
function calls and implicit members, and the members it declares

Moved unchanged out of swift_symbols, which re-exports every name; references and reference_lines, which run the
recognizer when no symbols are given, stay there. It imports only swift_records from Headrace.
"""
import bisect
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .swift_records import ACCESS_LEVELS, MAX_REFERENCED_NAMES, SwiftConstant, SwiftSymbols


def _merged(intervals: List[Tuple[int, int]]) -> Tuple[List[int], List[int]]:
    """Closed intervals (first, last) merged into disjoint ones in order: (their firsts, their lasts)"""
    firsts: List[int] = []
    lasts: List[int] = []
    for first, last in sorted(intervals):
        if lasts and first <= lasts[-1] + 1:
            lasts[-1] = max(lasts[-1], last)
        else:
            firsts.append(first)
            lasts.append(last)
    return firsts, lasts


def swift_constant_entry(constant: SwiftConstant) -> str:
    """How the constants field of a scan entry records a constant: its name, or <Enum>.<case> for an enum case (the
    dotted path of a nested enum: Outer.Inner.case)"""
    return f"{constant.container}.{constant.name}" if constant.kind == "case" and constant.container \
        else constant.name


# ---------- referenced names ----------

_NAME = re.compile(r"`([^`\n]+)`|([^\W\d]\w*)")
# An import directive or a #if / #elseif line, whose names are no references: from its start to the end of its line
_SKIPPED_LINE = re.compile(r"^[ \t]*(?:(?:@[^\W\d]\w*(?:\([^()\n]{0,256}\))?[ \t]+){0,64}"
                           r"(?:(?:public|package|internal|fileprivate|private)[ \t]+)?import\b"
                           r"|#(?:if|elseif)\b)[^\n]*", re.MULTILINE)


def _uses(masked: str) -> Iterable[Tuple[str, int, Optional[str]]]:
    """(name, offset, qualifier) of each identifier of a masked Swift source outside import directives and #if lines,
    backticks removed, that is preceded by neither @ nor #; qualifier is the identifier before a . that precedes the
    name (None when no . does; "" when the . follows something else: an implicit member or an optional chain).
    Each look back skips the whitespace before the name and reads the identifier before the ., so the cost stays
    linear"""
    skipped = [(m.start(), m.end()) for m in _SKIPPED_LINE.finditer(masked)]
    position = 0
    for match in _NAME.finditer(masked):
        start = match.start()
        while position < len(skipped) and skipped[position][1] <= start:
            position += 1
        if position < len(skipped) and skipped[position][0] <= start:
            continue
        name = match.group(1) if match.group(1) is not None else match.group(2)
        j = start - 1
        while j >= 0 and masked[j] in " \t":
            j -= 1
        if j >= 0 and masked[j] in "@#$":
            continue
        qualifier: Optional[str] = None
        if j >= 0 and masked[j] == ".":
            k = j - 1
            while k >= 0 and masked[k] in " \t":
                k -= 1
            end = k + 1
            if k >= 0 and masked[k] == "`":
                k -= 1
                end = k + 1
                while k >= 0 and masked[k] not in "`\n":
                    k -= 1
                qualifier = masked[k + 1:end]
            else:
                while k >= 0 and (masked[k].isalnum() or masked[k] == "_"):
                    k -= 1
                qualifier = masked[k + 1:end]
                if qualifier and qualifier[0].isdigit():
                    qualifier = ""
        yield name, start, qualifier


def own_names(symbols: SwiftSymbols, declared: Optional[Iterable[str]] = None) -> Set[str]:
    """The names a Swift file declares that referenced_names leaves out everywhere in the file: its types (declared,
    when given, else every type kind but extension), its constants and enum cases. A generic parameter name is left
    out only within the declaration that introduces it (generic_scopes)"""
    own = set(declared) if declared is not None else {
        item.name for item in symbols.types if item.kind != "extension"}
    own.update(constant.name for constant in symbols.constants)
    return own


def generic_scopes(symbols: SwiftSymbols) -> Dict[str, Tuple[List[int], List[int]]]:
    """Per generic parameter name of a Swift file, the merged offset spans of the declarations that introduce it
    (their firsts, their lasts): a use of the name within one is no reference"""
    spans: Dict[str, List[Tuple[int, int]]] = {}
    for first, last, names in getattr(symbols.generic_names, "scopes", ()):
        for name in names:
            spans.setdefault(name, []).append((first, last))
    return {name: _merged(found) for name, found in spans.items()}


# The lower-case Swift keywords and contextual keywords, and the wildcard _, which member_references leaves out
_LOWER_KEYWORDS = frozenset(
    "actor any as associatedtype async await borrowing break case catch class consuming continue convenience default "
    "defer deinit didSet do dynamic else enum extension fallthrough false fileprivate final for func get guard if "
    "import in indirect infix init inout internal is lazy let macro mutating nil nonisolated nonmutating open "
    "operator optional override package postfix precedencegroup prefix private protocol public repeat required "
    "rethrows return self set some static struct subscript super switch throw throws true try typealias unowned var "
    "weak where while willSet _".split())
# The keywords after which a . opens an implicit member (return .none, case .up)
_IMPLICIT_AFTER_WORDS = frozenset({"return", "case", "in", "try", "await"})
# The characters after which a . opens an implicit member; an operator character does when a space sets it off
_IMPLICIT_AFTER = frozenset("([{,:;=")
_OPERATOR_CHARACTERS = frozenset("+-*/%<>&|^~?!")
# The access levels other modules may reach by name: of extension members, free functions and enum cases
_MEMBER_ACCESS = frozenset({"open", "public", "package"})


def _implicit_member(masked: str, offset: int) -> bool:
    """Whether the name at offset, after a . that follows no identifier, is an implicit member (.fast): the . follows
    nothing, one of ( [ { , : ; =, an operator character set off by whitespace (x ?? .none, c ? .a : .b), or one of
    the keywords return, case, in, try and await; a member chain (f().b, a?.b, x[0].b, a line starting with .b after
    an expression) is not one. The look back skips whitespace and reads one word, so the cost stays linear"""
    j = offset - 1
    while j >= 0 and masked[j] in " \t":
        j -= 1
    k = j - 1
    while k >= 0 and masked[k] in " \t\r\n":
        k -= 1
    if k < 0:
        return True
    character = masked[k]
    if character in _IMPLICIT_AFTER:
        return True
    if character in _OPERATOR_CHARACTERS:
        return k < j - 1
    if character.isalnum() or character == "_":
        end = k + 1
        while k >= 0 and (masked[k].isalnum() or masked[k] == "_"):
            k -= 1
        return masked[k + 1:end] in _IMPLICIT_AFTER_WORDS
    return False


def _called(masked: str, offset: int, name: str) -> bool:
    """Whether the name at offset is called: followed, after spaces or tabs, by ("""
    end = offset + len(name) + (2 if masked[offset] == "`" else 0)
    while end < len(masked) and masked[end] in " \t":
        end += 1
    return end < len(masked) and masked[end] == "("


def _after_func(masked: str, offset: int) -> bool:
    """Whether the name at offset follows the keyword func (a declaration, not a call); reads one word back"""
    k = offset - 1
    while k >= 0 and masked[k] in " \t":
        k -= 1
    end = k + 1
    while k >= 0 and (masked[k].isalnum() or masked[k] == "_"):
        k -= 1
    return masked[k + 1:end] == "func"


def member_references(masked: str) -> Tuple[Optional[List[str]], Optional[List[str]], Optional[List[str]]]:
    """(member_calls, function_calls, implicit_members) of a masked Swift source (mask_source(code, "swift")) in one
    pass, each sorted, over the names outside import directives and #if lines, not after @, # or $: the distinct names
    starting with a lower-case letter or _ (keywords left out) written as a member call, .name( after a . (through
    which an import links to extension members, follow-up item 12), and as a bare call, name( after no . and not after
    func (free functions); and the distinct names written as implicit members (.fast, case .up; _implicit_member;
    enum cases, item 16). Each None when the file holds more than MAX_REFERENCED_NAMES such names. Linear in the
    length of the source"""
    found: List[Optional[Set[str]]] = [set(), set(), set()]
    for name, offset, qualifier in _uses(masked):
        lower = (name[:1].islower() or name[:1] == "_") and name not in _LOWER_KEYWORDS
        slots = []
        if lower and _called(masked, offset, name):
            if qualifier is not None:
                slots.append(0)
            elif not _after_func(masked, offset):
                slots.append(1)
        if (qualifier == "" or qualifier in _IMPLICIT_AFTER_WORDS) and _implicit_member(masked, offset):
            slots.append(2)
        for slot in slots:
            names = found[slot]
            if names is not None:
                names.add(name)
                if len(names) > MAX_REFERENCED_NAMES:
                    found[slot] = None
    calls, functions, implicit = (None if names is None else sorted(names) for names in found)
    return calls, functions, implicit


_ACCESS_RANK = {level: rank for rank, level in enumerate(reversed(ACCESS_LEVELS))}


def declared_members(symbols: SwiftSymbols) -> Optional[List[List[str]]]:
    """The members of a Swift file by name (follow-up items 12 and 16), in source order, each (name, kind) once: every
    member (func kind) of its extensions as [name, access, "extension"] (a member written without an access level
    takes that of its extension: public extension String { func up() }), every free function as [name, access,
    "func"], every method of a type as [name, access, "method"], and every enum case as [Enum.case, access, "case"]
    (Outer.Inner.case for a nested enum; the access the lowest of the enum's and of the enclosing types the file
    declares). Inits, subscripts, operators and properties are left out. An import links to the open, public and
    package ones of the extension, func and case kinds; every record makes its name the module's own (rule 2) or one
    more declarer of it (rule 3). None above MAX_REFERENCED_NAMES records"""
    # Extended type -> (the lines of its extensions in source order, their access levels)
    extensions: Dict[str, Tuple[List[int], List[str]]] = {}
    access_of: Dict[str, str] = {}
    for declared in symbols.types:
        if declared.kind == "extension":
            lines, levels = extensions.setdefault(declared.name, ([], []))
            lines.append(declared.line)
            levels.append(declared.access)
        else:
            path = f"{declared.container}.{declared.name}" if declared.container else declared.name
            access_of.setdefault(path, declared.access)
    found: Dict[Tuple[str, str], List[str]] = {}
    records: List[Tuple[int, int, List[str]]] = []
    for position, function in enumerate(symbols.functions):
        if function.kind != "func":
            continue
        access = function.access
        if function.container_kind == "extension":
            kind = "extension"
            heads = extensions.get(function.container)
            at = bisect.bisect_right(heads[0], function.line) - 1 if heads else -1
            if access == "internal" and at >= 0 and heads[1][at] in _MEMBER_ACCESS:
                access = heads[1][at]
        else:
            kind = "method" if function.container else "func"
        records.append((function.line, position, [function.base, access, kind]))
    for position, constant in enumerate(symbols.constants):
        if constant.kind != "case" or not constant.container:
            continue
        parts = constant.container.split(".")
        access = constant.access
        for end in range(1, len(parts)):
            outer = access_of.get(".".join(parts[:end]))
            if outer is not None and _ACCESS_RANK.get(outer, 0) < _ACCESS_RANK.get(access, 0):
                access = outer
        records.append((constant.line, len(symbols.functions) + position, [swift_constant_entry(constant), access, "case"]))
    for _, _, record in sorted(records, key=lambda item: (item[0], item[1])):
        found.setdefault((record[0], record[2]), record)
        if len(found) > MAX_REFERENCED_NAMES:
            return None
    return list(found.values())
