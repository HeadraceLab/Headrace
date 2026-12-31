"""
Rust walk - the item walker of the Rust recognizer (rust_symbols)

The walk over the masked source, item position by item position, with a stack of the blocks it is in (see
rust_symbols for what it records): the class _Walk, whose driver passes the brackets between two item positions and
hands each item to the reader of its keyword (_READERS, or named_item for the items that declare a name), and the
expansion of use groups, which shares the walk's patterns. The attributes of an item (its cfg predicate, the lints
it allows, its #[path]) are read by rust_attributes, whose names it re-exports. Split out of rust_symbols, which
re-exports every name; it imports only source_masking, rust_syntax, rust_cfg and rust_attributes.
"""
import re
from typing import Dict, List, Optional, Tuple

from .source_masking import _matching_bracket, _skip_to, line_at, mask_source, newline_offsets
from .rust_syntax import (RustConstant, RustFunction, RustImport, RustMacro, RustModule, RustSymbols, RustType,
                          _impl_header, _modifiers, _normalize_visibility, _relative_to_file,
                          _signature_end)
from .budgets import ExpansionBudget, ExpansionTooLarge, QualifiedWeight, Where, limit, over_budget_cut
from .rust_cfg import _SCOPE_DEPTH, cfg_requires_test
from .rust_attributes import (  # noqa: F401  (re-exported: moved to rust_attributes)
    _ATTRIBUTE_NAME, _CFG_SPACE, _LINT_LIST, _NO_ATTRIBUTES, _PATH_VALUE, _TEST_ATTRIBUTES, _Attributes,
    _attribute_info, cfg_predicate)

# A visibility: pub, or pub(<restriction>), the restriction read to the ) that closes its ( across lines, with no
# window (Rust reference, Visibility and privacy: crate, self, super or in <path>, which hold no parenthesis, so the
# first ) closes the pair; design K13, line L7, ledger 14-9)
_VISIBILITY = r"(?P<vis>pub(?:\s*\((?P<restriction>[^()]*)\))?\s+)?"
_MODIFIERS = r'(?P<mods>(?:(?:default|const|async|unsafe|safe|auto|extern(?:\s*"[^"\n]{0,64}")?)\s+){0,6})'
_ITEM = re.compile(_VISIBILITY + _MODIFIERS +
                   r"(?P<kw>fn|struct|enum|union|trait|type|const|static|mod|impl|use|extern\s+crate|"
                   r"macro_rules\s*!)(?![\w])")
# A macro invocation (a path, !, and the opening bracket of its input)
_MACRO_CALL = re.compile(r"(?:::\s*)?(?:r#)?[^\W\d]\w*(?:\s*::\s*(?:r#)?[^\W\d]\w*)*\s*!\s*[(\[{]")
_EXTERN_BLOCK = re.compile(r'(?:unsafe\s+)?extern(?:\s*"[^"\n]{0,64}")?\s*\{')
_NAME = re.compile(r"\s*(?:(?:mut|ref)\s+)?(?:r#)?([^\W\d]\w*)")
_SPACE = re.compile(r"\s*")
_TOKEN = re.compile(r"[{}()\[\];]")
# (the blanks after the ! are read only after a !: a run of blanks after # is not split in two)
_ATTRIBUTE_START = re.compile(r"#\s*(!?)(?:(?<=!)\s*)?\[")
# A use or extern crate statement that is longer than this, or that never ends with a ;, records nothing (as the
# scanner's other statement readers do): the number of the row "rust statements" of the one table (budgets.TABLE), asked
# once here, so that it has one home; a statement longer than it is a cut of the file's own content, recorded and said
# (use_item)
_STATEMENT_LIMIT = limit("rust statements")


# What a use tree over its budget leaves out, as the reader says it (the consequence of its cut)
_NO_IMPORT = "it records no import, as a statement longer than that limit does"
# What a statement longer than the limit leaves out, as the reader says it (the consequence of its cut)
_NOTHING_RECORDED = "it records no import"

class _Frame:
    """One open block: kind (file, mod, fn, impl, trait_impl, trait, extern, block for any other brace), the
    container and owner its items get, the inline-module scope, the lints allowed in it, whether it lies in a test
    module, parens: the ( and [ open in it (no item starts inside them), test_fn: the block is the body of a
    function that carries a test attribute, and strict: a #[cfg(...)] that requires test (cfg_requires_test) holds
    it, on it or on an enclosing block (test is the wider reading of cfg(test) that names test anywhere). shared:
    the lints are those of the enclosing block, held by the same dict until an inner attribute of this block adds
    its own (own_lints), so that the lints a block adds stay in the block (ledger 14-14)"""
    __slots__ = ("kind", "container", "owner", "scope", "allowed", "test", "parens", "test_fn", "strict", "shared")

    def __init__(self, kind: str, container: str, owner: str, scope: Tuple[str, ...], allowed: Dict[str, None],
                 test: bool, test_fn: bool = False, strict: bool = False):
        self.kind, self.container, self.owner, self.scope = kind, container, owner, scope
        self.allowed, self.test = allowed, test
        self.parens = 0
        self.test_fn, self.strict = test_fn, strict
        self.shared = False

    def own_lints(self) -> Dict[str, None]:
        """The lints allowed in this block, as a dict of its own that an inner attribute may add to (a block that
        shares the enclosing block's dict copies it first, once)"""
        if self.shared:
            self.allowed, self.shared = dict(self.allowed), False
        return self.allowed


def _in_test_function(stack: List[_Frame]) -> bool:
    """Whether a block of the stack is the body of a function that carries a test attribute"""
    return any(block.test_fn for block in stack)


_ALIAS = re.compile(r"\s+as\s+(?:r#)?(\w+)")


def _expand_use(tree: str) -> List[Tuple[str, Optional[str]]]:
    """Expand a use tree into paths in one pass: a::{b, c::{d, e}, self, *} -> a::b, a::c::d, a::c::e, a, a::*
    (whitespace dropped, :: kept, a leading :: kept), each with its as alias (None without one). A tree whose paths
    and prefixes would take more than _STATEMENT_LIMIT characters expands to nothing, as a statement longer than the
    limit records nothing (budgets.TABLE, "rust use trees"; repair line R-E, 14-11)"""
    try:
        return _expanded_use(tree, ExpansionBudget("rust use trees"))
    except ExpansionTooLarge:
        return []


def _expanded_use(tree: str, budget: ExpansionBudget) -> List[Tuple[str, Optional[str]]]:
    """_expand_use's paths, each path and prefix spent from budget"""
    tree = _ALIAS.sub(r"@\1", tree)
    tree = "".join(tree.split())
    paths: List[Tuple[str, Optional[str]]] = []
    prefixes = [""]
    current = []

    def join(prefix: str, item: str) -> str:
        if not prefix:
            return item
        if not item:
            return prefix
        return prefix + "::" + item if not prefix.endswith("::") else prefix + item

    def emit() -> None:
        item, _, alias = "".join(current).partition("@")
        current.clear()
        if not item:
            return
        path = prefixes[-1] if item == "self" and prefixes[-1] else join(prefixes[-1], item)
        budget.spend(len(path))
        paths.append((path, alias or None))

    for ch in tree:
        if ch == "{":
            head = "".join(current)
            current.clear()
            head = head[:-2] if head.endswith("::") and head != "::" else head
            prefixes.append(join(prefixes[-1], head))
            budget.spend(len(prefixes[-1]))
        elif ch == ",":
            emit()
        elif ch == "}":
            emit()
            if len(prefixes) > 1:
                prefixes.pop()
        else:
            current.append(ch)
    emit()
    return paths


class _Walk:
    """One walk over the masked source of a Rust file (see rust_symbols for what it records). It is in one of two
    states: at an item position (at_item: the start of a block, or after a ; or } outside parentheses), where the
    attributes and the item that follows are read, or between two of them, where the brackets and semicolons are
    passed. It keeps pos, the stack of the open blocks, the attributes of the last item position, and the records
    found"""
    __slots__ = ("code", "masked", "n", "newlines", "functions", "types", "constants", "imports", "modules", "macros",
                 "file_frame", "stack", "pos", "at_item", "attributes", "file_test", "has_item_macros",
                 "extern_crates", "cuts", "weight")

    def __init__(self, code: str, masked: str):
        self.code, self.masked, self.n = code, masked, len(masked)
        self.newlines = newline_offsets(masked)
        self.functions: List[RustFunction] = []
        self.types: List[RustType] = []
        self.constants: List[RustConstant] = []
        self.imports: List[RustImport] = []
        self.modules: List[RustModule] = []
        self.macros: List[RustMacro] = []
        self.file_frame = _Frame("file", "", "", (), {}, False)
        self.stack: List[_Frame] = [self.file_frame]
        self.pos = 0
        self.at_item = True
        self.attributes = _NO_ATTRIBUTES
        self.file_test = self.has_item_macros = False
        self.extern_crates: List[Tuple[str, str]] = []
        # the records of the use trees and statements over their budget (budgets.TABLE), the file left out
        self.cuts: list = []
        # The scope paths the readers of the records build, one per record: each by the rule of a name, and for the file
        # at most so many characters a byte (budgets.QualifiedWeight; the lead's ruling (B) of 2026-12-18)
        self.weight = QualifiedWeight(len(code.encode("utf-8", errors="replace")), Where("a module path", "the module paths"))

    def run(self) -> None:
        while self.pos < self.n:
            self.pass_brackets()

    # --- the two states ---

    def item_position(self, start, found) -> None:
        """Read the attributes at pos and the item after them (pass_brackets has passed the space before them, and
        hands start, the match of _ATTRIBUTE_START at pos or None, and found, the match of _ITEM at pos when start is
        None); what is no item is left to pass_brackets"""
        self.at_item = False
        frame = self.stack[-1]
        if start is None:
            self.attributes = _NO_ATTRIBUTES
        else:
            self.read_attributes(frame, start)
            if self.pos >= self.n:
                return
            found = _ITEM.match(self.masked, self.pos)
        if found is None:
            extern = _EXTERN_BLOCK.match(self.masked, self.pos)
            if extern is not None:
                self.push("extern", "extern", "", frame.scope, self.attributes.block_lints(frame.allowed),
                          frame.test or self.attributes.cfg_test)
                self.pos = extern.end()
                self.at_item = True
            elif frame.kind in ("file", "mod") and _MACRO_CALL.match(self.masked, self.pos):
                self.has_item_macros = True
            return
        kw = " ".join(found.group("kw").split())
        _READERS.get(kw, _Walk.named_item)(self, found, frame, kw)

    def pass_brackets(self) -> None:
        """From pos, pass the brackets and semicolons up to the next item position (after a {, or after a } or ;
        outside parentheses) that holds attributes, an item or an extern block, and read it (item_position), or to
        the end of the text. An item position without any of them is passed here, as item_position would"""
        masked, stack, pos, n = self.masked, self.stack, self.pos, self.n
        at_item = self.at_item
        while True:
            if at_item:
                pos = _SPACE.match(masked, pos).end()
                if pos >= n:
                    break
                start = _ATTRIBUTE_START.match(masked, pos)
                found = _ITEM.match(masked, pos) if start is None else None
                if start is not None or found is not None or _EXTERN_BLOCK.match(masked, pos) is not None:
                    self.pos = pos
                    self.item_position(start, found)
                    return
                self.attributes = _NO_ATTRIBUTES
                if stack[-1].kind in ("file", "mod") and _MACRO_CALL.match(masked, pos):
                    self.has_item_macros = True
                at_item = False
            found = _TOKEN.search(masked, pos)
            if found is None:
                pos = n
                break
            ch = found.group()
            pos = found.start() + 1
            if ch == "{":
                frame = stack[-1]
                self.push("block", frame.container, frame.owner, frame.scope, frame.allowed, frame.test)
                stack[-1].shared = True  # its lints are the enclosing block's until it adds its own (own_lints)
                at_item = True
            elif ch == "}":
                if len(stack) > 1:
                    stack.pop()
                else:  # A } that closes nothing at the top level closes the parentheses left open there
                    stack[-1].parens = 0
                at_item = stack[-1].parens == 0
            elif ch in "([":
                stack[-1].parens += 1
            elif ch in ")]":
                if stack[-1].parens:
                    stack[-1].parens -= 1
            else:  # ;
                at_item = stack[-1].parens == 0
        self.pos, self.at_item = pos, False

    def read_attributes(self, frame: _Frame, start) -> None:
        """Read the run of attributes at pos, where start matched the first: the outer ones become the attributes of
        this item position, an inner one (#![...]) adds its lints and its cfg(test) to frame, the block it is in"""
        code, masked, pos = self.code, self.masked, self.pos
        attributes = self.attributes = _Attributes()
        while start is not None:
            bracket = start.end() - 1
            end = _matching_bracket(masked, bracket)
            text = code[bracket + 1:max(bracket + 1, end - 1)].strip()
            name, lints, is_cfg_test, path = _attribute_info(text)
            if start.group(1):  # An inner attribute: it applies to the block it is in, and to no block around it
                if lints:
                    allowed = frame.own_lints()
                    for lint in lints:
                        allowed[lint] = None
                if is_cfg_test:
                    frame.test, frame.strict = True, frame.strict or cfg_requires_test(text)
                    if frame is self.file_frame:
                        self.file_test = True
            else:
                attributes.add(text, lints, is_cfg_test, path)
            pos = _SPACE.match(masked, end).end()
            start = _ATTRIBUTE_START.match(masked, pos)
        self.pos = pos

    # --- blocks and what an item inherits ---

    def push(self, kind: str, container: str, owner: str, scope: Tuple[str, ...], allowed: Dict[str, None],
             test: bool, test_fn: bool = False) -> None:
        self.stack.append(_Frame(kind, container, owner, scope, allowed, test, test_fn,
                                 self.stack[-1].strict or self.attributes.requires_test))

    def after(self, end: int, ch: str, *closers: str) -> None:
        """The item ends at end with ch: the walk goes on after a closer (the ; or { that ends it), at end otherwise,
        at an item position"""
        self.pos = end + 1 if ch in closers else end
        self.at_item = True

    # --- the readers of the items ---

    def use_item(self, found, frame: _Frame, kw: str) -> None:
        """use and extern crate: one import per path of the use tree, or the crate"""
        end, ch = _skip_to(self.masked, found.end(), ";", True)
        too_long = ch == ";" and end - found.end() > _STATEMENT_LIMIT
        body = self.masked[found.end():end] if ch == ";" and not too_long else ""
        if too_long:  # it records nothing, and the record of the cut is kept as a use tree's is (the designer's "a row
            # to close while here" under his answer 9 (c) of 2026-12-22: a cut that says nothing is a silence)
            self.cuts.append(over_budget_cut("", "rust statements", _NOTHING_RECORDED,
                                             at=line_at(self.newlines, found.start("kw")), own=True))
        if kw == "use":
            try:
                written_paths = _expanded_use(body, ExpansionBudget("rust use trees"))
            except ExpansionTooLarge:  # as _expand_use: nothing recorded, and the record of the cut kept (cuts)
                written_paths = []
                line = line_at(self.newlines, found.start("kw"))
                self.cuts.append(over_budget_cut("", "rust use trees", _NO_IMPORT, at=line, own=True))
        else:
            named = _NAME.match(body)
            alias = _ALIAS.match(body, named.end()) if named else None
            written_paths = [(named.group(1), alias.group(1) if alias else None)] \
                if named and named.group(1) != "self" else []
            # Only a statement at file level (not in an inline module, a function body, an impl, a trait or
            # any other block) enters the crate root's extern prelude
            if named and frame is self.file_frame and (alias or named.group(1) != "self"):
                self.extern_crates.append((named.group(1), alias.group(1) if alias else named.group(1)))
        kw_line, public = line_at(self.newlines, found.start("kw")), bool(_normalize_visibility(found))
        for written, alias in written_paths:
            self.weight.add_parts(frame.scope, "::")
            self.imports.append(RustImport(
                _relative_to_file(written, frame.scope), written, kw_line, public,
                "use" if kw == "use" else "extern crate", frame.scope, alias,
                frame.strict or self.attributes.requires_test or _in_test_function(self.stack)))
        self.after(end, ch, ";")

    def macro_rules_item(self, found, frame: _Frame, kw: str) -> None:
        masked = self.masked
        named = _NAME.match(masked, found.end())
        if named is not None:
            self.macros.append(RustMacro(named.group(1), line_at(self.newlines, found.start("kw")),
                                         self.attributes.exports_macro()))
        after = _SPACE.match(masked, named.end() if named else found.end()).end()
        if after < self.n and masked[after] in "{([":
            self.pos = _matching_bracket(masked, after)
            if masked[after] != "{":
                semicolon = _SPACE.match(masked, self.pos).end()
                self.pos = semicolon + 1 if masked.startswith(";", semicolon) else self.pos
        else:
            self.pos = after
        self.at_item = True

    def impl_item(self, found, frame: _Frame, kw: str) -> None:
        end, ch = _signature_end(self.masked, found.end())
        if ch == "{":
            is_trait, owner = _impl_header(self.masked[found.end():end])
            kind = "trait_impl" if is_trait else "impl"
            self.push(kind, kind, owner, frame.scope, self.attributes.block_lints(frame.allowed),
                      frame.test or self.attributes.cfg_test)
        self.after(end, ch, "{", ";")

    def named_item(self, found, frame: _Frame, kw: str) -> None:
        """The items that declare a name: fn, the type keywords, const and static, mod"""
        masked = self.masked
        named = _NAME.match(masked, found.end())
        if named is None or named.end() == found.end() or not masked[found.end()].isspace():
            self.pos = found.end()
            return
        if kw == "fn":
            self.function_item(found, frame, named)
        elif kw in ("const", "static"):
            self.constant_item(found, frame, kw, named)
        elif kw == "mod":
            self.module_item(found, frame, named)
        else:
            self.type_item(found, frame, kw, named)

    def function_item(self, found, frame: _Frame, named) -> None:
        name, in_test = named.group(1), frame.test or self.attributes.cfg_test
        self.weight.add_parts(frame.scope, "::")
        self.functions.append(RustFunction(
            name, line_at(self.newlines, named.start(1)), _normalize_visibility(found), _modifiers(found),
            frame.container, frame.owner, frame.scope, tuple(self.attributes.texts),
            self.attributes.allowed_in(frame.allowed), self.attributes.marks_test(), in_test))
        end, ch = _signature_end(self.masked, named.end())
        if ch == "{":
            self.push("fn", "fn", name, frame.scope, self.attributes.block_lints(frame.allowed), in_test,
                      self.functions[-1].test)
        self.after(end, ch, "{", ";")

    def type_item(self, found, frame: _Frame, kw: str, named) -> None:
        """struct, enum, union, trait and type: a trait's body is entered, the body of any other is passed whole"""
        masked, name, after_name = self.masked, named.group(1), named.end()
        if kw == "union" and not re.match(r"\s*[<{]|\s*where\b", masked[after_name:after_name + 64]):
            self.pos = after_name
            return
        in_test = frame.test or self.attributes.cfg_test
        self.weight.add_parts(frame.scope, "::")
        self.types.append(RustType(name, line_at(self.newlines, found.start("kw")), kw, _normalize_visibility(found),
                                   frame.container, frame.owner, frame.scope, tuple(self.attributes.texts),
                                   self.attributes.allowed_in(frame.allowed), in_test))
        if kw == "type":
            end, ch = _skip_to(masked, after_name, ";", True)
            self.after(end, ch, ";")
        elif kw == "trait":
            end, ch = _skip_to(masked, after_name, "{;", False)
            if ch == "{":
                self.push("trait", "trait", name, frame.scope, self.attributes.block_lints(frame.allowed), in_test)
            self.after(end, ch, "{", ";")
        else:
            end, ch = _skip_to(masked, after_name, "{;", False)
            self.pos = _matching_bracket(masked, end) if ch == "{" else (end + 1 if ch == ";" else end)
            self.at_item = True

    def constant_item(self, found, frame: _Frame, kw: str, named) -> None:
        if named.group(1) != "_":
            self.weight.add_parts(frame.scope, "::")
            self.constants.append(RustConstant(
                named.group(1), line_at(self.newlines, found.start("kw")), kw, _normalize_visibility(found),
                frame.container, frame.owner, frame.scope, tuple(self.attributes.texts),
                self.attributes.allowed_in(frame.allowed), frame.test or self.attributes.cfg_test))
        end, ch = _skip_to(self.masked, named.end(), ";", True)
        self.after(end, ch, ";")

    def module_item(self, found, frame: _Frame, named) -> None:
        name, attributes = named.group(1), self.attributes
        end, ch = _skip_to(self.masked, named.end(), "{;", False)
        inline = ch == "{"
        path = "::".join(frame.scope + (name,))
        self.weight.add(path, "::")
        self.modules.append(RustModule(
            path, line_at(self.newlines, found.start("kw")), inline, attributes.path,
            _normalize_visibility(found), attributes.cfg_test, self.attributes.allowed_in(frame.allowed),
            cfg_predicate(attributes.texts), attributes.requires_test))
        if inline:
            scope = frame.scope + (name,) if len(frame.scope) < _SCOPE_DEPTH else frame.scope
            self.push("mod", "", "", scope, attributes.block_lints(frame.allowed), frame.test or attributes.cfg_test)
        self.after(end, ch, "{", ";")


# The reader of each item keyword (_ITEM) that declares no name; every other keyword is read by named_item
_READERS = {"use": _Walk.use_item, "extern crate": _Walk.use_item, "macro_rules!": _Walk.macro_rules_item,
            "macro_rules !": _Walk.macro_rules_item, "impl": _Walk.impl_item}


def rust_symbols(code: str, masked: Optional[str] = None) -> RustSymbols:
    """The symbols of a Rust file. Pass masked (mask_source(code, "rust")) to reuse one masking; the offsets of the
    masked text are the offsets of code (a lone CR is one character either way). A leading byte order mark (U+FEFF,
    as a string handed to check_new_code may carry) is read as a space, so offsets and lines stay as they are."""
    masked = mask_source(code, "rust") if masked is None else masked
    if code.startswith("\ufeff"):
        code = " " + code[1:]
    if masked.startswith("\ufeff"):
        masked = " " + masked[1:]
    walk = _Walk(code, masked)
    walk.run()
    has_tests = walk.file_test or any(f.test for f in walk.functions) or any(m.cfg_test for m in walk.modules)
    return RustSymbols(walk.functions, walk.types, walk.constants, walk.imports, walk.modules,
                       tuple(walk.file_frame.allowed), walk.file_test, has_tests, tuple(walk.macros),
                       walk.has_item_macros, tuple(walk.extern_crates), tuple(walk.cuts))
