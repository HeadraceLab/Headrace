"""
C# walk - the statement walker of the C# recognizer (csharp_symbols)

The walk over the masked source, statement by statement, with a stack of the blocks it is in (see csharp_symbols for
what it records): the class _Walk, whose driver finds the ;, { or } that ends each statement and reads what it
declares; and the readers of the using directives and of the source with its declarations blanked, which
share the walk's namespace and directive patterns. Split out of csharp_symbols, which re-exports every name; it
imports only source_masking, csharp_syntax and csharp_suppressions (the naming suppressions the walk attaches to each
record: #pragma warning ranges, [SuppressMessage] and [GeneratedCode] attributes), split out of this module, whose
names it re-exports, and budgets (the weight of the namespaces it builds).
"""
import re
from typing import Dict, List, Optional, Tuple

from .budgets import NameWeight, Where
from .source_masking import _blank, _split_top_level, line_at, mask_source, newline_offsets
from .csharp_syntax import (CsharpConstant, CsharpFunction, CsharpNamespace, CsharpSymbols, CsharpType, CsharpUsing,
                            _IDENTIFIER, _arity, _arrow_after, _bracket_pairs, _expression_body, _function_head,
                            _is_test_attribute, _lambda_body, _opens_expression, _paren_pairs,
                            _strip_trailing_generic, _using_record)
from .csharp_suppressions import (  # noqa: F401  (re-exported: moved to csharp_suppressions)
    NAMING_SUPPRESSION_IDS, _NAMING_ID, _PRAGMA_WARNING, _SUPPRESS_ATTRIBUTE, _WARNING_ID, _Suppressions,
    _covers_naming)

_TYPE_MODIFIERS = frozenset("public protected private internal static abstract sealed partial readonly ref unsafe "
                            "new file".split())
_CONSTANT_MODIFIERS = frozenset({"public", "protected", "private", "internal", "new"})
_ATTRIBUTE_TARGETS = frozenset({"assembly", "module", "return", "method", "field", "type", "param", "property",
                                "event", "typevar"})
_ITEM_FREE_TARGETS = frozenset({"assembly", "module"})

# The tokens the walk stops at: the braces and semicolons that end a statement
_TOKEN = re.compile(r"[{};]")
_ATTRIBUTE_OPEN = re.compile(r"\s*\[")
# The head of a for statement up to its (, whose header is one statement up to the matching )
_FOR_HEAD = re.compile(r"\s*for\s*\(")
_ATTRIBUTE_TARGET = re.compile(r"\s*(" + _IDENTIFIER + r")\s*:(?!:)")
_NAMESPACE = re.compile(r"namespace\s+@?(" + _IDENTIFIER + r"(?:\s*\.\s*@?" + _IDENTIFIER + r")*)\s*$")
_TYPE = re.compile(r"((?:(?:" + "|".join(sorted(_TYPE_MODIFIERS)) + r")\s+)*)"
                   r"(class|struct|interface|enum|record\s+struct|record\s+class|record)\s+@?(" + _IDENTIFIER + r")(?!\w)")
_DELEGATE = re.compile(r"((?:(?:" + "|".join(sorted(_TYPE_MODIFIERS)) + r")\s+)*)delegate\s+")
_EXTENSION = re.compile(r"extension\s*(?:<[^(]*>\s*)?\(")  # the blanks before the ( read once
_CONST = re.compile(r"((?:(?:" + "|".join(sorted(_CONSTANT_MODIFIERS)) + r")\s+)*)const\s+")
# (from the start of a run of word characters, its digits passed over: a long run is not read from each character)
_CONSTANT_NAME = re.compile(r"(?<!\w)@?\d*(" + _IDENTIFIER + r")\s*$")
# The most holding types an enum keeps (CsharpType.holders); deeper, it keeps its immediate holder only
_HOLDER_LIMIT = 16


class _Frame:
    """One open block: kind (file, namespace, type, extension, function or block), the container and owner an item
    declared directly in it records, the name of the nearest enclosing function (empty without one), whether a
    suppression or generated attribute on an enclosing item covers its members, the namespace to restore when a
    namespace block closes, whether it is an expression block (opened inside a statement: the text after its } up to
    the ; continues that statement) and whether the blocks opened directly in it are expression blocks too (a
    property pattern, an initializer, a with or switch expression, but not a lambda body, which holds statements),
    and for an enum the index of its record among the types (-1 otherwise); for a type, holders, the names of the
    type and of the types that hold it, outermost first, taken once when the frame opens (None beyond _HOLDER_LIMIT
    names). Each frame holds its own data only, at most _HOLDER_LIMIT names of a chain, so deep nesting costs constant
    memory per block"""
    __slots__ = ("kind", "container", "owner", "function", "allowed", "restore", "expression", "inner", "index",
                 "holders")

    def __init__(self, kind: str, container: str, owner: str, function: str, allowed: bool, restore: str = "",
                 expression: bool = False, inner: bool = False, index: int = -1,
                 holders: Optional[Tuple[str, ...]] = ()):
        self.kind, self.container, self.owner, self.function = kind, container, owner, function
        self.allowed, self.restore, self.expression, self.inner = allowed, restore, expression, inner
        self.index, self.holders = index, holders


def _enum_members(body: str) -> Tuple[str, ...]:
    """The member names of an enum body (masked, without its braces): the name before the = of each comma-separated
    part, or the part's last word (an attribute before it left out)"""
    members = []
    for _, part in _split_top_level(body):
        assignment = part.find("=")
        named = _CONSTANT_NAME.search(part, 0, assignment if assignment >= 0 else len(part))
        if named is not None:
            members.append(named.group(1))
    return tuple(members)


class _Walk:
    """One walk over the masked source of a C# file, statement by statement (see csharp_symbols for what it
    records). Every ;, { and } ends a statement: pos is where the search for the next of them starts, statement
    where the current statement starts (after its attributes) and statement_end the token that ends it;
    attributes are those of the current statement as written, attribute_texts the same, masked; offsets is the
    offset map of the current statement, built when needed; brackets and parens are the pairs of the masked text,
    found on the first attribute and on the first for header; continued is the expression block that just closed,
    whose statement goes on to the ;; with the stack of the open blocks, the namespace in effect and the records"""
    __slots__ = ("code", "masked", "n", "newlines", "suppressions", "namespaces", "functions", "types", "constants",
                 "usings", "stack", "namespace", "pos", "statement", "statement_end", "attributes", "attribute_texts",
                 "offsets", "brackets", "parens", "continued", "weight")

    def __init__(self, code: str, masked: str, directives: List[Tuple[int, int]]):
        self.code, self.masked, self.n = code, masked, len(masked)
        self.newlines = newline_offsets(masked)
        self.suppressions = _Suppressions(code, directives, self.newlines)
        self.namespaces: List[CsharpNamespace] = []
        self.functions: List[CsharpFunction] = []
        self.types: List[CsharpType] = []
        self.constants: List[CsharpConstant] = []
        self.usings: List[CsharpUsing] = []
        self.stack: List[_Frame] = [_Frame("file", "", "", "", False)]
        self.namespace = ""
        # The weight of the namespaces the file builds and of the scopes its usings are resolved from (budgets.NameWeight:
        # a name too heavy to walk is code too complex; repair line R-E, 16-4 and 16-10)
        self.weight = NameWeight(Where("a namespace declaration", "the namespace declarations"))
        self.pos = self.statement = self.statement_end = 0
        self.attributes: List[str] = []
        self.attribute_texts: List[str] = []
        self.offsets: Optional[_Offsets] = None
        self.brackets: Optional[Dict[int, int]] = None
        self.parens: Optional[Dict[int, int]] = None
        self.continued: Optional[_Frame] = None

    def run(self) -> None:
        masked = self.masked
        self.boundary(0)
        while self.pos < self.n:
            found = _TOKEN.search(masked, self.pos)
            if found is None:
                break
            k, token = found.start(), found.group()
            self.statement_end = k
            if token == "}":
                self.close_block(k)
            else:
                text = " ".join(masked[self.statement:k].split())
                if self.continued is not None or (token == "{" and self.stack[-1].inner):
                    self.expression_block(token, text)
                elif token == ";":
                    if text:
                        self.declaration(text)
                else:
                    self.open_block(text)
            self.boundary(k + 1)

    # --- statements ---

    def boundary(self, at: int) -> None:
        """A statement ends at at: the next one starts there, after its attributes ([A, B(1)] [C]: a target such as
        method: or return: dropped, the attributes of the assembly and the module left out)"""
        code, masked = self.code, self.masked
        attributes, texts = [], []
        self.attributes, self.attribute_texts, self.offsets = attributes, texts, None
        while True:
            opened = _ATTRIBUTE_OPEN.match(masked, at)
            if opened is None:
                break
            if self.brackets is None:
                self.brackets = _bracket_pairs(masked)
            end = self.brackets.get(opened.end() - 1, -1)
            if end < 0:
                break
            inside = slice(opened.end(), end - 1)
            for offset, part in _split_top_level(masked[inside]):
                target = _ATTRIBUTE_TARGET.match(part)
                if target is not None and target.group(1) in _ATTRIBUTE_TARGETS:
                    if target.group(1) in _ITEM_FREE_TARGETS:
                        continue
                    offset, part = offset + target.end(), part[target.end():]
                if part.strip():
                    attributes.append(code[inside.start + offset:inside.start + offset + len(part)].strip())
                    texts.append(part.strip())
            at = end
        self.pos = self.statement = at
        header = _FOR_HEAD.match(masked, at)
        if header is not None:
            # The ; and the blocks of a for header (an initializer or a lambda in its iterator) are part of the
            # statement: the walk goes on after its ), so the { of the loop body follows the for keyword and opens a
            # statement block (a ( that nothing closes leaves the walk token by token, as before)
            if self.parens is None:
                self.parens = _paren_pairs(masked)
            self.pos = self.parens.get(header.end() - 1, at)

    def line(self, offset: int) -> int:
        """The line of the character at offset of the current statement's collapsed text (offsets asked in
        increasing order within one statement)"""
        if self.offsets is None:
            self.offsets = _Offsets(self.masked[self.statement:self.statement_end])
        return line_at(self.newlines, self.statement + self.offsets.at(offset))

    def item_allowed(self, name_line: int) -> bool:
        return (self.stack[-1].allowed or self.suppressions.allows(name_line)
                or _covers_naming(self.attribute_texts, self.attributes))

    # --- blocks ---

    def close_block(self, k: int) -> None:
        self.continued = None
        if len(self.stack) > 1:
            closed = self.stack.pop()
            if closed.kind == "namespace":
                self.namespace = closed.restore
            elif closed.index >= 0:
                # The } of an enum: its body, from the statement start (after the first member's attributes)
                members = _enum_members(self.masked[self.statement:k])
                self.types[closed.index] = self.types[closed.index]._replace(members=members)
            if closed.expression:
                self.continued = closed

    def expression_block(self, token: str, text: str) -> None:
        """The statement text that token ends is part of an expression, where nothing is declared: the text after an
        expression block continues its statement (no head up to the ;, and a { there opens another block of the
        same expression: the other branch of a ?:, a second lambda), and a { inside an expression block opens a
        block of it (an initializer in an initializer, a pattern in a switch arm)"""
        last, self.continued = self.continued, None
        if last is None:
            last = self.stack[-1]
        elif token != "{":
            return
        self.stack.append(_Frame("block", last.container, last.owner, last.function, last.allowed, "", True,
                                 not _lambda_body(text)))

    def open_block(self, text: str) -> None:
        """The { that ends the statement text: the body of a namespace, a type, an extension or a function, or any
        other block (a property, an accessor, a statement, a lambda, an initializer, a pattern)"""
        frame = self.stack[-1]
        if text and frame.kind in ("file", "namespace") and self.namespace_declared(text, True):
            return
        if text and frame.kind in ("file", "namespace", "type") and self.record_type(text, True):
            return
        if text and frame.kind == "type" and _EXTENSION.match(text):
            self.stack.append(_Frame("extension", "extension", frame.owner, "", frame.allowed))
            return
        if text and self.record_function(text, True):
            return
        expression = bool(text) and _opens_expression(text)
        self.stack.append(_Frame("block", frame.container, frame.owner, frame.function, frame.allowed, "", expression,
                                 expression and not _lambda_body(text)))

    # --- declarations ---

    def declaration(self, text: str) -> None:
        """The statement text that a ; ends: a file-scoped namespace, a using directive, a type or a delegate, the
        constants of a const, or a function without a block"""
        frame = self.stack[-1]
        if frame.kind in ("file", "namespace"):
            if self.namespace_declared(text, False):
                return
            using = _using_record(text, self.line(0), self.namespace)
            if using is not None:
                self.weight.add(self.namespace, ".")  # resolution tries every level of the scope for each using
                self.usings.append(using)
                return
        if frame.kind in ("file", "namespace", "type") and self.record_type(text, False):
            pass
        elif frame.kind == "type" and self.record_constants(text):
            pass
        else:
            self.record_function(text, False)

    def namespace_declared(self, text: str, braced: bool) -> bool:
        """Whether the statement text declares a namespace; recorded, and entered: a braced one with its frame, to
        the } that closes it, a file-scoped one for the rest of the file"""
        declared = _NAMESPACE.match(text)
        if declared is None:
            return False
        name = "".join(declared.group(1).split()).replace("@", "")
        self.namespaces.append(CsharpNamespace(name, self.line(0), braced))
        if braced:
            self.stack.append(_Frame("namespace", "", "", "", False, self.namespace))
            self.namespace = f"{self.namespace}.{name}" if self.namespace else name
        else:
            self.namespace = name
        self.weight.add(self.namespace, ".")
        return True

    def record_type(self, text: str, has_block: bool) -> bool:
        """Whether the statement text (collapsed) declares a type; recorded, and its frame pushed for a block"""
        frame = self.stack[-1]
        declared = _TYPE.match(text)
        if declared is not None:
            kind = " ".join(declared.group(2).split())
            if kind == "record class":
                kind = "record"
            name = declared.group(3)
            arity = _arity(text, declared.end())
            name_offset = declared.start(3)
            modifiers = tuple(declared.group(1).split())
        else:
            delegate = _DELEGATE.match(text)
            if delegate is None:
                return False
            head = _function_head(text[delegate.end():], True, "")
            if head is None or head[2] != "method":
                return False
            name, name_offset, _, _, paren = head
            name_offset += delegate.end()
            kind = "delegate"
            arity = _strip_trailing_generic(text[:paren + delegate.end()].rstrip())[1]
            modifiers = tuple(delegate.group(1).split())
        name_line = self.line(name_offset)
        allowed = self.item_allowed(name_line)
        in_type = frame.kind == "type"
        # A nested enum takes the chain of its holding frame (its immediate holder only beyond the limit)
        holders = "" if not in_type or kind != "enum" else \
            frame.owner if frame.holders is None else ".".join(frame.holders)
        self.types.append(CsharpType(name, name_line, kind, arity, modifiers, frame.container if in_type else "",
                                     frame.owner if in_type else "", self.namespace, tuple(self.attributes), allowed,
                                     holders=holders))
        if has_block:
            chain = (name,) if not in_type else \
                None if frame.holders is None or len(frame.holders) >= _HOLDER_LIMIT else frame.holders + (name,)
            self.stack.append(_Frame("type", kind, name, "", allowed,
                                     index=len(self.types) - 1 if kind == "enum" else -1, holders=chain))
        return True

    def record_function(self, text: str, block: bool) -> bool:
        """Whether the statement text declares a function: block says whether a { ended the statement (the
        function's body, or a lambda block inside its expression body: the function's frame is pushed either way),
        otherwise a ; did (an expression body, or a declaration without a body; inside a body only a local function
        with an expression body counts, since a statement ending in ; there is a call)"""
        frame = self.stack[-1]
        in_type = frame.kind in ("type", "extension")
        head = _function_head(text, in_type, frame.owner if frame.kind == "type" else "")
        if head is None:
            return False
        name, name_offset, kind, modifiers, paren = head
        has_body = block or _expression_body(text, paren)
        if not block and not in_type and not has_body:
            return False
        name_line = self.line(name_offset)
        if kind == "local" and frame.function:
            container, owner = "function", frame.function
        else:
            container, owner = frame.container, frame.owner
        test = kind == "method" and any(_is_test_attribute(a) for a in self.attribute_texts)
        allowed = self.item_allowed(name_line)
        self.functions.append(CsharpFunction(name, name_line, kind, container, owner, self.namespace, modifiers,
                                             tuple(self.attributes), has_body, test, allowed))
        if block:
            # The { of an expression body opens an expression block (a lambda, a property pattern); the function's
            # frame holds it either way, so a local function in a lambda belongs to the function
            arrow = _arrow_after(text, paren)
            self.stack.append(_Frame("function", "function", name, name, allowed, "", arrow,
                                     arrow and not _lambda_body(text)))
        return True

    def record_constants(self, text: str) -> bool:
        frame = self.stack[-1]
        declared = _CONST.match(text)
        if declared is None:
            return False
        kept = tuple(declared.group(1).split())
        for offset, part in _split_top_level(text[declared.end():]):
            assignment = part.find("=")
            named = _CONSTANT_NAME.search(part, 0, assignment) if assignment > 0 else None
            if named is None:
                continue
            name_line = self.line(declared.end() + offset + named.start(1))
            self.constants.append(CsharpConstant(named.group(1), name_line, frame.container, frame.owner,
                                                 self.namespace, kept, self.item_allowed(name_line)))
        return True


def _directives_blanked(masked: str, directives: List[Tuple[int, int]]) -> str:
    """The masked source with its preprocessor directives blanked: the masking keeps the directive names (#if,
    #region), so that a branch keyword is no part of the statement that follows it"""
    pieces, last = [], 0
    for start, end in directives:
        pieces.append(masked[last:start])
        pieces.append(_blank(masked[start:end]))
        last = end
    pieces.append(masked[last:])
    return "".join(pieces)


def csharp_symbols(code: str, masked: Optional[str] = None) -> CsharpSymbols:
    """The symbols of a C# file. Pass masked (mask_source(code, "csharp")) to reuse one masking; the offsets of the
    masked text are the offsets of code (a lone CR is one character either way). The preprocessor directives,
    which hold the #pragma warning suppressions, are read with a masking of their own when masked is passed and the
    code holds a #pragma."""
    directives: List[Tuple[int, int]] = []
    if masked is None:
        masked = mask_source(code, "csharp", None, directives)
    elif "#" in code:
        mask_source(code, "csharp", None, directives)
    if directives:
        masked = _directives_blanked(masked, directives)
    walk = _Walk(code, masked, directives)
    walk.run()
    first = walk.namespaces[0].name if walk.namespaces else ""
    return CsharpSymbols(first, walk.namespaces, walk.functions, walk.types, walk.constants, walk.usings)


class _Offsets:
    """The offsets in a statement's masked text of the characters of its whitespace-collapsed form
    (" ".join(raw.split())), for offsets asked in increasing order: the runs of whitespace are walked once per
    statement, so a statement declaring many items costs its length once"""
    __slots__ = ("raw", "index", "collapsed")

    def __init__(self, raw: str):
        self.raw, self.collapsed = raw, 0
        index, n = 0, len(raw)
        while index < n and raw[index].isspace():
            index += 1
        self.index = index

    def at(self, offset: int) -> int:
        raw, index, n = self.raw, self.index, len(self.raw)
        collapsed = self.collapsed
        while index < n and collapsed < offset:
            if raw[index].isspace():
                while index < n and raw[index].isspace():
                    index += 1
            else:
                index += 1
            collapsed += 1
        self.index, self.collapsed = index, collapsed
        return index


# A statement on a line that holds a recorded using directive or namespace declaration that may be one: at the start
# of the line or after a ;, { or }, the keyword that opens it; and the token that ends it
_DECLARATION_START = re.compile(r"(?:^|(?<=[;{}]))[ \t]*((?:global\s+)?using\b|namespace\b)", re.MULTILINE)
_DECLARATION_END = re.compile(r"[;{}]")


def _declarations_blanked(masked: str, symbols: CsharpSymbols) -> str:
    """The masked source with the using directives and namespace declarations that symbols records blanked (line
    breaks kept): on each line that holds one, every statement that opens with using, global using or namespace
    and that the recognizer reads as a directive or a namespace (_using_record, _NAMESPACE); a using statement or
    declaration (using (...), using var x = ..., using T x = ...) is no directive and keeps its names. Each
    statement is read up to its ;, { or }, so the cost is linear in the length of the source"""
    lines = sorted({using.line for using in symbols.usings} | {declared.line for declared in symbols.namespaces})
    if not lines:
        return masked
    newlines = newline_offsets(masked)
    pieces, last = [], 0
    for line in lines:
        start = newlines[line - 2] + 1 if line > 1 else 0
        end = newlines[line - 1] if line - 1 < len(newlines) else len(masked)
        for found in _DECLARATION_START.finditer(masked, start, end):
            begin = found.start(1)
            if begin < last:
                continue
            closing = _DECLARATION_END.search(masked, begin)
            stop = closing.start() if closing is not None else len(masked)
            text = " ".join(masked[begin:stop].split())
            if closing is not None and closing.group() == ";" and _using_record(text, line, "") is not None:
                stop += 1
            elif closing is None or closing.group() == "}" or _NAMESPACE.match(text) is None:
                continue
            pieces.append(masked[last:begin])
            pieces.append(_blank(masked[begin:stop]))
            last = stop
    pieces.append(masked[last:])
    return "".join(pieces)


def using_directive_texts(symbols: CsharpSymbols, code: str, masked: Optional[str] = None) -> List[Optional[str]]:
    """The masked text (whitespace collapsed, up to its ;) of each using directive that symbols records for code, in
    its order: on the directive's line, the statements that open with using or global using and that the recognizer
    reads as a directive (_using_record), the k-th of them for the k-th directive of that line; None for a directive
    whose text is not found there. Pass masked (mask_source(code, "csharp")) to reuse one masking"""
    if masked is None:
        masked = mask_source(str(code), "csharp")
    newlines = newline_offsets(masked)
    found: Dict[int, List[str]] = {}
    for line in sorted({using.line for using in symbols.usings}):
        start = newlines[line - 2] + 1 if line > 1 else 0
        end = newlines[line - 1] if line - 1 < len(newlines) else len(masked)
        texts, last = [], start
        for opened in _DECLARATION_START.finditer(masked, start, end):
            begin = opened.start(1)
            if begin < last or not opened.group(1).endswith("using"):
                continue
            closing = _DECLARATION_END.search(masked, begin)
            if closing is None or closing.group() != ";":
                continue
            text = " ".join(masked[begin:closing.start()].split())
            if _using_record(text, line, "") is not None:
                texts.append(text)
                last = closing.end()
        found[line] = texts
    result: List[Optional[str]] = []
    taken: Dict[int, int] = {}
    for using in symbols.usings:
        number = taken.get(using.line, 0)
        taken[using.line] = number + 1
        texts = found[using.line]
        result.append(texts[number] if number < len(texts) else None)
    return result
