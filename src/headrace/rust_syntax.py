"""
Rust syntax helpers - the records of the Rust recognizer and the readers of one item's head

The records the recognizer returns (RustFunction, RustType, RustConstant, RustImport, RustModule, RustMacro,
RustSymbols) and the readers that rust_walk applies to the masked text of one item: the end of a signature,
generic arguments, the self type of an impl header, visibility and modifiers, and the module a use path is relative
to. Split out of rust_symbols, which re-exports every name; it imports only source_masking (_matching_bracket).
"""
import re
from typing import List, NamedTuple, Optional, Tuple

from .source_masking import _matching_bracket


class RustFunction(NamedTuple):
    """A function: name (r# dropped); line of its name (the line of fn unless the name is on a line of its own);
    visibility as written without whitespace (pub, pub(crate); empty for a private one); the modifiers before fn
    (const, async, unsafe, extern, default, safe); container: where it is declared ("" at module level, inline mod
    blocks included; impl, trait_impl, trait, extern, or fn for a function inside another function) and owner (the
    self type of the impl, the trait's name, the enclosing function's name); scope: the inline modules that hold it,
    outermost first; the attributes written on it, as written; allowed: the lints allowed on it, on its enclosing
    items and for the file; test: it carries a test attribute; in_test_module: a #[cfg(test)] module (or a file
    under #![cfg(test)]) holds it"""
    name: str
    line: int
    visibility: str
    modifiers: Tuple[str, ...]
    container: str
    owner: str
    scope: Tuple[str, ...]
    attributes: Tuple[str, ...]
    allowed: Tuple[str, ...]
    test: bool
    in_test_module: bool

    @property
    def top_level(self) -> bool:
        """A free function at module level (not in an impl, trait, extern block or another function)"""
        return self.container == ""


class RustType(NamedTuple):
    """A type declaration: name; line of its keyword; kind (struct, enum, union, trait or type); visibility;
    container, owner and scope as for functions (an associated type has container trait or trait_impl); attributes;
    allowed lints; in_test_module"""
    name: str
    line: int
    kind: str
    visibility: str
    container: str
    owner: str
    scope: Tuple[str, ...]
    attributes: Tuple[str, ...]
    allowed: Tuple[str, ...]
    in_test_module: bool


class RustConstant(NamedTuple):
    """A const or static item (kind const or static): name, line of its keyword, visibility, container, owner,
    scope, attributes, allowed lints, in_test_module"""
    name: str
    line: int
    kind: str
    visibility: str
    container: str
    owner: str
    scope: Tuple[str, ...]
    attributes: Tuple[str, ...]
    allowed: Tuple[str, ...]
    in_test_module: bool


class RustImport(NamedTuple):
    """An import: path relative to the file's module (see the module docstring), written (the path as written),
    line of the statement, public (pub use, pub(crate) use), kind (use or extern crate), scope (the inline modules
    that hold the statement), alias (the name of use a::b as c; and extern crate x as y;, r# dropped, _ for an
    anonymous import; None without one: path and written stay the original path), test (only test builds compile
    the statement: a #[cfg(test)] on it or on an enclosing item or block, a file under #![cfg(test)], or a function
    that carries a test attribute holds it)"""
    path: str
    written: str
    line: int
    public: bool
    kind: str
    scope: Tuple[str, ...]
    alias: Optional[str] = None
    test: bool = False


class RustModule(NamedTuple):
    """A module: name relative to the file's module (a::b for mod b inside the inline mod a), line of mod, inline
    (a mod name { ... } block) or not (mod name;), path (the #[path = "..."] value as rustc decodes the string
    literal, rust_attributes.rust_string_value; empty without one), visibility, cfg_test (a #[cfg(test)] module),
    allowed (the lints allowed on the declaration and its enclosing items and blocks, which rustc applies to the whole
    module), cfg (the predicates of its other #[cfg(...)] attributes, whitespace normalized outside its strings
    and each string written by its decoded value, joined by ", " in source order: unix, feature="x"; empty without one),
    requires_test (a #[cfg(...)] that requires test, the strict reading of cfg_test: a bare test, or all(...) with a
    conjunct that requires test, never any(...); such a module is compiled in the tests only)"""
    name: str
    line: int
    inline: bool
    path: str
    visibility: str
    cfg_test: bool
    allowed: Tuple[str, ...] = ()
    cfg: str = ""
    requires_test: bool = False


class RustMacro(NamedTuple):
    """A macro_rules! definition: name, line of macro_rules, exported (#[macro_export] on it, which puts it at the
    crate root)"""
    name: str
    line: int
    exported: bool


class RustSymbols(NamedTuple):
    """Everything the recognizer finds in one file, each list in source order; file_allowed holds the lints the
    file's top-level #![allow(...)] names; file_test is True under a top-level #![cfg(test)]; has_tests: a #[test]
    function, a #[cfg(test)] module (inline or declared), or file_test; macros: the macro_rules! definitions;
    has_item_macros: a macro invocation at item level (name! followed by (, [ or {, at module level or in an inline
    module, outside functions, impls and other blocks), which may declare items the recognizer does not see;
    extern_crates: the extern crate statements at file level, each as (the crate as written, self for extern crate
    self as y;, the name it binds: its alias, otherwise the crate), which a crate root adds to the extern prelude of
    every file of its crate; cuts: the records of the use statements whose trees expand past their budget and record
    nothing (budgets.TABLE, "rust use trees"), and of the use and extern crate statements longer than the limit of a
    statement, which record nothing either ("rust statements"; result_notes.Cut, the file left to its caller), which the
    scan entry keeps (FileInfo.cuts; repair line R-E, design K3)"""
    functions: List[RustFunction]
    types: List[RustType]
    constants: List[RustConstant]
    imports: List[RustImport]
    modules: List[RustModule]
    file_allowed: Tuple[str, ...]
    file_test: bool
    has_tests: bool
    macros: Tuple[RustMacro, ...] = ()
    has_item_macros: bool = False
    extern_crates: Tuple[Tuple[str, str], ...] = ()
    cuts: tuple = ()  # of result_notes.Cut (budgets makes them: rust_walk), not imported here


_SIGNATURE_TOKEN = re.compile(r"[{}()\[\];<>]")


def _signature_end(masked: str, pos: int) -> Tuple[int, str]:
    """_skip_to(masked, pos, "{;", False) for the signature of a fn after its name, or the header of an impl after
    the keyword: a { inside an unclosed <...> (a const-generic default or argument, fn f<const N: usize = {1 + 1}>(),
    -> Foo<{ N }> or impl Foo<{ N }>) is skipped with its block rather than taken as the body, and so is a { inside
    parentheses or brackets ([u8; {N + 1}]); angle brackets count outside parentheses and brackets only (an array
    length 1 << 2 opens none), and the > of -> closes none"""
    depth = angle = 0
    n = len(masked)
    while True:
        found = _SIGNATURE_TOKEN.search(masked, pos)
        if found is None:
            return n, ""
        k, ch = found.start(), found.group()
        if ch == "<" and depth == 0:
            angle += 1
        elif ch == ">" and depth == 0:
            if angle and masked[k - 1] != "-":
                angle -= 1
        elif ch == "{" and (angle or depth):
            pos = _matching_bracket(masked, k)
            continue
        elif depth == 0 and ch in "{;":
            return k, ch
        elif ch in "([":
            depth += 1
        elif ch in ")]":
            if depth == 0:
                return k, ch
            depth -= 1
        elif ch == "}":
            return k, ch
        pos = k + 1


_ANGLES = re.compile(r"[<>]")


def _strip_generics(text: str) -> str:
    """text without its leading generic parameter list <...> (-> arrows inside are not brackets)"""
    text = text.replace("->", "  ").lstrip()
    if not text.startswith("<"):
        return text
    depth = 0
    for found in _ANGLES.finditer(text):
        depth += 1 if found.group() == "<" else -1
        if depth == 0:
            return text[found.end():]
    return ""


_WHERE = re.compile(r"\bwhere\b")
_SELF_TYPE = re.compile(r"(?:&\s*(?:'\w+\s+)?)?(?:mut\s+)?(?:dyn\s+)?(?:::)?((?:[^\W\d]\w*\s*::\s*)*)([^\W\d]\w*)")


# A for followed by < (spaces between) opens a for<'a> bound; matched at the position, so the rest of the header is
# never copied for each for (K7, row 14-17: copying it made N bounds cost N x the header's length)
_BOUND_AFTER_FOR = re.compile(r"\s*<")


def _impl_header(header: str) -> Tuple[bool, str]:
    """The text between impl and its {: (whether it implements a trait, the simple name of the self type)"""
    text = _strip_generics(header)
    where = _WHERE.search(text)
    if where:
        text = text[:where.start()]
    text = text.lstrip().lstrip("!")
    # The first for at angle depth 0 separates the trait from the self type (for<'a> in a bound is no separator)
    depth, split = 0, -1
    for found in re.finditer(r"[<>]|\bfor\b", text):
        token = found.group()
        if token == "<":
            depth += 1
        elif token == ">":
            depth = max(0, depth - 1)
        elif depth == 0 and not _BOUND_AFTER_FOR.match(text, found.end()):
            split = found.end()
            break
    self_type = text[split:] if split != -1 else text
    named = _SELF_TYPE.match(self_type.strip())
    return split != -1, named.group(2) if named else ""


def _normalize_visibility(found: "re.Match") -> str:
    vis = found.group("vis")
    if not vis:
        return ""
    restriction = found.group("restriction")
    return "pub" if restriction is None else "pub(" + " ".join(restriction.split()) + ")"


def _modifiers(found: "re.Match") -> Tuple[str, ...]:
    return tuple(word for word in re.findall(r"default|const|async|unsafe|safe|auto|extern", found.group("mods")))


def _relative_to_file(path: str, scope: Tuple[str, ...]) -> str:
    """A use path written inside the inline modules scope, made relative to the file's module: self:: and super::
    resolved against the scope as far as it reaches"""
    if not scope:
        return path
    segments = path.split("::")
    if segments[0] == "self":
        return "::".join(("self",) + scope + tuple(segments[1:]))
    if segments[0] != "super":
        return path
    supers = 0
    while supers < len(segments) and segments[supers] == "super":
        supers += 1
    rest = tuple(segments[supers:])
    if supers <= len(scope):
        return "::".join(("self",) + scope[:len(scope) - supers] + rest)
    return "::".join(("super",) * (supers - len(scope)) + rest)
