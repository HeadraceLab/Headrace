"""
Swift walk - the declaration walker of the Swift recognizer: one walk over the tokens of a masked source with a stack
of frames (swift_symbols' module docstring describes what it reads)

The walk is one state machine and stays whole here: the frames, the #if stack and the records, and what each statement
start does to them. The tokens it walks (swift_tokens) and the readers of the parts of a declaration head, which hold
nothing of the walk (swift_heads), are the modules below it; every name that moved there is re-exported from here. It
imports only swift_records, swift_tokens and swift_heads from Headrace, and budgets (the weight of the type paths it
builds).
"""
import re
from typing import Dict, Iterable, List, Optional, Tuple

from .budgets import NameWeight, Where, over_budget_cut
from .swift_records import (ACCESS_LEVELS, GATES_TRUNCATED, MAX_IF_DEPTH, TEST_ATTRIBUTE, _ACCESSOR_WORDS,  # noqa: F401
                            _DECLARATION_IMPORT_KINDS, _MAX_RUN, _MODIFIERS, _TAIL_WORDS, _TYPE_HEADS, Gates,
                            SwiftImport)
from .swift_tokens import _CONDITION_SPACE, _DIRECTIVES, _TOKEN, _Token, _pairs, _tokens  # noqa: F401
from .swift_heads import _GENERIC_STOP_WORDS, _HeadReader  # noqa: F401


# ---------- the walk ----------

class _Frame:
    """A frame of the walk: kind (file, type, func, block, paren, bracket), the dotted type path and the kind of the
    nearest type, the inheritance list of that type, the base name of the nearest function, the record it opened
    (an index into the walk's records, or -1), and for a subscript body whether only accessor specifiers were read"""
    __slots__ = ("kind", "type_path", "type_kind", "inherits", "function", "record", "accessors_only", "in_function",
                 "scope")

    def __init__(self, kind, type_path="", type_kind="", inherits=(), function="", record=-1, in_function=False):
        self.kind = kind
        self.type_path = type_path
        self.type_kind = type_kind
        self.inherits = inherits
        self.function = function
        self.record = record
        self.accessors_only = False
        self.in_function = in_function
        self.scope = -1  # The index of the generic scope this frame's body ends (walk.generic_scopes), or -1


_BRACE_FRAMES = frozenset({"file", "type", "func", "block"})


def _access(modifiers: Iterable[str]) -> str:
    for word in modifiers:
        if word in ACCESS_LEVELS:
            return word
    return "internal"


class _Record:
    """A record under construction: kind (type, func, const), its fields, and the line its declaration ends on"""
    __slots__ = ("kind", "fields", "line", "end", "category")

    def __init__(self, kind, fields, line, category):
        self.kind = kind
        self.fields = fields
        self.line = line
        self.end = line
        self.category = category  # type or identifier (the SwiftLint rule that exempts it)


# The frame each opening bracket pushes, and the frame a closing ) or ] ends (a } ends the innermost brace frame)
_OPENS = {"{": "block", "(": "paren", "[": "bracket"}
_ENDS = {")": "paren", "]": "bracket"}
# The kinds of token a declaration or a statement label can start with (an attribute, a word, a backticked name)
_HEAD_KINDS = frozenset({"at", "id", "bt"})


# What the #if past the limit leaves out, as the walk says it (the consequence of its cut): its stack ends in
# GATES_TRUNCATED, exclusive with every other (checkers/duplication_keys); said once a file, of every #if past the limit
_PAST_IF_DEPTH = ("it and every other #if past the limit are not followed: a type declared under any of them is never "
                  "compared by name for duplicates")


class _Walk(_HeadReader):
    """One walk over the tokens of a masked source (see the module docstring)"""

    def __init__(self, tokens: List[_Token]):
        super().__init__(tokens)
        self.frames: List[_Frame] = [_Frame("file")]
        # The weight of the type paths the file builds, nested types included (budgets.NameWeight: a name too heavy to
        # walk is code too complex; repair line R-E, the Swift form of 16-10)
        self.weight = NameWeight(Where("a type or extension declaration", "the type and extension declarations"))
        self.gates: List[list] = []  # [if line, branch, condition, the #if and #elseif conditions]
        self.ignored_gates = 0  # The #if levels opened past MAX_IF_DEPTH, counted so their #endif closes them
        self.gates_cache: Optional[Gates] = None  # The tuple of the current stack, shared by the records under it
        # The records of where the walk reached a row of budgets.TABLE ("#if depth"), each row once a file (the file
        # left out)
        self.cuts: list = []
        self.records: List[_Record] = []
        self.imports: List[SwiftImport] = []
        # (offset of a statement start, index of the record declared there or -1): read for swift-format-ignore
        self.starts: List[Tuple[int, int]] = []
        self.generic_names: Dict[str, None] = {}  # The generic parameter names of the heads read (ordered set)
        # [first offset, last offset, names] of each declaration that introduces generic parameters
        self.generic_scopes: List[list] = []

    # --- helpers ---

    def gate_tuple(self) -> Gates:
        """The current #if stack as records carry it: built once per change of the stack, so every record under one
        stack shares one tuple"""
        if self.gates_cache is None:
            gates = tuple((frame[0], frame[1], frame[2]) for frame in self.gates)
            self.gates_cache = gates + (GATES_TRUNCATED,) if self.ignored_gates else gates
        return self.gates_cache

    def record(self, kind: str, fields: dict, line: int, category: str) -> int:
        self.records.append(_Record(kind, fields, line, category))
        return len(self.records) - 1

    # --- the walk ---

    def run(self) -> None:
        tokens, n, frames, starts, records = self.tokens, self.n, self.frames, self.starts, self.records
        at_start = True
        label_pending = False
        i = 0
        while i < n:
            token = tokens[i]
            top = frames[-1]
            kind = token.kind
            if kind == "nl" or kind == "dir":
                if kind == "dir":
                    self.directive(token)
                if top.kind in _BRACE_FRAMES:
                    at_start = True
                i += 1
                continue
            if top.kind == "func" and top.accessors_only and not (kind == "id" and token.text in _ACCESSOR_WORDS) \
                    and not (kind == "p" and token.text in ";}"):
                top.accessors_only = False
            if at_start and top.kind in _BRACE_FRAMES:
                starts.append((token.start, len(records)))
                outcome = self.statement(i) if kind in _HEAD_KINDS else None
                if outcome is not None:
                    i, at_start, label = outcome
                    label_pending = label_pending or label
                    continue
            at_start = False
            if kind == "p":
                text = token.text
                if text in _OPENS:
                    self.push(_OPENS[text])
                    at_start = text == "{"
                elif text == "}":
                    self.close_brace(token)
                    at_start = True
                elif text in _ENDS:
                    if top.kind == _ENDS[text]:
                        frames.pop()
                elif text == ";":
                    at_start = top.kind in _BRACE_FRAMES
                elif text == ":" and label_pending and top.kind == "block":
                    at_start = True
                    label_pending = False
            elif kind == "id" and token.text == "in" and top.kind in _BRACE_FRAMES:
                at_start = True  # The in that closes a closure's parameter clause (or a for-in's sequence follows)
            i += 1

    def push(self, kind: str, **fields) -> _Frame:
        top = self.frames[-1]
        frame = _Frame(kind, top.type_path, top.type_kind, top.inherits, top.function,
                       in_function=top.in_function or top.kind == "func")
        for name, value in fields.items():
            setattr(frame, name, value)
        self.frames.append(frame)
        return frame

    def close_brace(self, token: _Token) -> None:
        """A }: the frames up to and including the innermost brace frame are closed (an unclosed ( or [ inside it with
        them); a stray } at file level is ignored"""
        while len(self.frames) > 1:
            frame = self.frames.pop()
            if frame.kind in _BRACE_FRAMES:
                if frame.scope >= 0:
                    self.generic_scopes[frame.scope][1] = token.start
                if frame.record >= 0:
                    record = self.records[frame.record]
                    record.end = token.line
                    if frame.accessors_only:
                        record.fields["has_body"] = False
                return

    def directive(self, token: _Token) -> None:
        name, _, condition = token.text.partition("\0")
        if self.ignored_gates:  # Inside an #if past MAX_IF_DEPTH: only the nesting is counted
            if name == "if":
                self.ignored_gates += 1
            elif name == "endif":
                self.ignored_gates -= 1
                self.gates_cache = None
            return
        self.gates_cache = None
        if name == "if":
            if len(self.gates) == MAX_IF_DEPTH:
                self.ignored_gates = 1
                # said where it is reached, once a file and row (the lead's ruling 1 on k16qt-2), as the C++ walk does
                if all(kept.rule != "#if depth" for kept in self.cuts):
                    self.cuts.append(over_budget_cut("", "#if depth", _PAST_IF_DEPTH, "swift", at=token.line,
                                                     own=True))
            else:
                self.gates.append([token.line, 0, condition, [condition]])
        elif name in ("elseif", "else") and self.gates:
            frame = self.gates[-1]
            frame[1] += 1
            if name == "elseif":
                frame[2] = condition
                frame[3].append(condition)
            else:
                # Every earlier condition negated after an #elseif, or after an #if that is a single os(X) (C-6,
                # R2B-5), else "else"
                earlier = frame[3]
                frame[2] = " && ".join(f"!({first})" for first in earlier) \
                    if len(earlier) > 1 or re.fullmatch(r"os\(\s*\w+\s*\)", earlier[0]) else "else"
        elif name == "endif" and self.gates:
            self.gates.pop()

    # --- statements ---

    def statement(self, i: int):
        """A statement start at token i: (the index to go on from, whether the walk is at a statement start there,
        whether a case or default label waits for its :) when this reads something, or None to read token i as an
        ordinary token"""
        tokens = self.tokens
        token = tokens[i]
        if token.kind == "at" or token.text in _MODIFIERS:  # Else no attribute or modifier: prefix is not called
            prefix = self.prefix(i)
            if prefix is None or prefix[0] >= self.n:
                return None
            j, attributes, modifiers = prefix
            token = tokens[j]
        else:
            j, attributes, modifiers = i, [], []
        top = self.frames[-1]
        if token.kind != "id":
            if not attributes and not modifiers and token.kind == "bt" and self.is_p(j + 1, ":"):
                return j + 2, True, False  # A statement label
            return None
        word = token.text
        if word == "import" and len(self.frames) == 1:
            return self.import_directive(j, attributes)
        if word == "func":
            return self.function(j, "func", attributes, modifiers)
        if word in ("init", "deinit", "subscript"):
            if top.kind != "type":
                return None
            return self.function(j, word, attributes, modifiers)
        if word in _TYPE_HEADS:
            return self.type_head(j, word, attributes, modifiers)
        if word == "typealias":
            return self.type_alias(j, attributes, modifiers)
        if word == "case":
            if top.kind == "type" and top.type_kind == "enum":
                return self.enum_cases(j)
            if top.kind == "block" and not attributes and not modifiers:
                return j + 1, False, True
            return None
        if word == "default" and top.kind == "block" and not attributes and not modifiers:
            return j + 1, False, True
        if word == "let":
            if len(self.frames) == 1 or (top.kind == "type" and "static" in modifiers):
                return self.constant(j, modifiers)
            return None
        if not attributes and not modifiers and self.is_p(j + 1, ":") and top.kind in ("block", "func", "file"):
            return j + 2, True, False  # A statement label (outer:)
        return None

    def constant(self, j: int, modifiers: List[str]):
        """The let at token j, at file level (kind let) or static in a type body (kind static): the first name of the
        statement is a constant; None when no name follows it or the name is _"""
        name = self.name_at(j + 1)
        if name is None or name == "_":
            return None
        top = self.frames[-1]
        kind = "let" if len(self.frames) == 1 else "static"
        self.record("const", {"name": name, "kind": kind,
                              "container": "" if kind == "let" else top.type_path,
                              "access": _access(modifiers), "gates": self.gate_tuple()},
                    self.tokens[j + 1].line, "identifier")
        return j + 2, False, False

    def type_alias(self, j: int, attributes: List[str], modifiers: List[str]):
        """The typealias at token j: a type with no body, named by the next token; None when no name follows"""
        name = self.name_at(j + 1)
        if name is None:
            return None
        self.add_type(name, self.tokens[j + 1].line, "typealias", attributes, modifiers, (), "")
        return j + 2, False, False

    def import_directive(self, j: int, attributes: List[str]):
        tokens = self.tokens
        line = tokens[j].line
        k = j + 1
        kind = "module"
        if self.is_word(k, *_DECLARATION_IMPORT_KINDS) and self.name_at(k + 1) is not None:
            kind = tokens[k].text
            k += 1
        parts: List[str] = []
        while k < self.n and tokens[k].kind in ("id", "bt") and len(parts) < _MAX_RUN:
            parts.append(tokens[k].text)
            k += 1
            if k < self.n and tokens[k].kind == "dot" and tokens[k].line == line:
                k += 1
                continue
            break
        if not parts:
            return k, False, False
        path = ".".join(parts)
        if "testable" in attributes:
            kind, recorded = "testable", "testable:" + path
        elif "_exported" in attributes:
            kind, recorded = "exported", "exported:" + path
        elif kind != "module":
            recorded = f"{kind}:{path}"
        else:
            recorded = path
        gates = self.gate_tuple()
        self.imports.append(SwiftImport(recorded, parts[0], kind, line,
                                        any("canImport(" in frame[2] for frame in gates), gates))
        return k, False, False

    def generic_scope(self, first: int, names: List[str], last: int) -> int:
        """Record a declaration that introduces the generic parameters names, from offset first to offset last (the
        end of the file until its body closes): the index of its scope, or -1 when it introduces none"""
        if not names:
            return -1
        for name in names:
            self.generic_names[name] = None
        self.generic_scopes.append([first, last, tuple(names)])
        return len(self.generic_scopes) - 1

    def function(self, j: int, keyword: str, attributes: List[str], modifiers: List[str]):
        tokens = self.tokens
        top = self.frames[-1]
        generics: List[str] = []
        named = self.function_name(j, keyword, generics)
        if named is None:
            return None
        base, kind, line, k = named
        k = self.parameters_at(k)
        if k < self.n and tokens[k].kind == "op" and tokens[k].text.startswith("<"):
            end = self.generic_end(k, generics)
            if end < 0:
                return None
            k = self.parameters_at(end)
        if keyword == "deinit":
            labels: Optional[List[str]] = None
        else:
            if not self.is_p(k, "(") or self.pairs[k] < 0:
                return None
            labels = self.labels(k, keyword)
            k = self.pairs[k] + 1
        name = base if labels is None else base + "(" + "".join(label + ":" for label in labels) + ")"
        if kind == "func" and top.kind not in ("type", "file"):
            kind = "local"
        body, k = self.body_start(k)
        index = self.add_function(name, base, kind, line, labels, body >= 0, attributes, modifiers)
        if body < 0:
            self.generic_scope(tokens[j].start, generics, tokens[k].start if k < self.n else 1 << 62)
            return k, False, False
        frame = self.push("func", function=base, record=index)
        frame.scope = self.generic_scope(tokens[j].start, generics, 1 << 62)
        frame.accessors_only = keyword == "subscript"
        return body + 1, True, False

    def add_function(self, name: str, base: str, kind: str, line: int, labels: Optional[List[str]], has_body: bool,
                     attributes: List[str], modifiers: List[str]) -> int:
        """Record a function in the frame the walk is in: its container is the enclosing function for a local function
        (and for any function outside a type body), else the type; a test is an @Test function, or a test... method
        without parameters of a type that inherits a ...TestCase"""
        top = self.frames[-1]
        if kind == "local" or top.kind != "type":
            if top.function:
                container, container_kind = top.function, "func"
            else:
                container, container_kind = top.type_path, top.type_kind
        else:
            container, container_kind = top.type_path, top.type_kind
        test = TEST_ATTRIBUTE in attributes or (
            kind == "func" and base.startswith("test") and labels == [] and top.kind == "type"
            and any(name_.rsplit(".", 1)[-1].endswith("TestCase") for name_ in top.inherits))
        return self.record("func", {
            "name": name, "base": base, "kind": kind, "container": container, "container_kind": container_kind,
            "has_body": has_body, "attributes": tuple(attributes), "modifiers": tuple(modifiers),
            "access": _access(modifiers), "gates": self.gate_tuple(), "test": test}, line, "identifier")

    def type_head(self, j: int, keyword: str, attributes: List[str], modifiers: List[str]):
        tokens = self.tokens
        named = self.type_name(j, keyword)
        if named is None:
            return None
        name, line, k = named
        generics: List[str] = []
        if k < self.n and tokens[k].kind == "op" and tokens[k].text.startswith("<"):
            # A declaration's generic parameters; an extension head's <...> holds generic arguments (SE-0361)
            end = self.generic_end(k, None if keyword == "extension" else generics)
            if end < 0:
                return None
            k = end
        inherits, body, k = self.inheritance(k)
        index = self.add_type(name, line, keyword, attributes, modifiers, tuple(inherits),
                              name if keyword == "extension" else "")
        if body < 0:
            self.generic_scope(tokens[j].start, generics, tokens[k].start if k < self.n else 1 << 62)
            return k, False, False
        top = self.frames[-1]
        path = name if keyword == "extension" or not top.type_path else f"{top.type_path}.{name}"
        self.weight.add(path, ".")
        frame = self.push("type", type_path=path, type_kind=keyword, inherits=tuple(inherits), function="",
                          record=index)
        frame.scope = self.generic_scope(tokens[j].start, generics, 1 << 62)
        return body + 1, True, False

    def add_type(self, name, line, kind, attributes, modifiers, inherits, extended) -> int:
        top = self.frames[-1]
        nested = top.kind != "file" or len(self.frames) > 1
        container = top.type_path if kind != "extension" else ""
        return self.record("type", {
            "name": name, "kind": kind, "access": _access(modifiers), "modifiers": tuple(modifiers),
            "attributes": tuple(attributes), "inherits": inherits, "container": container if nested else "",
            "nested": nested and kind != "extension", "gates": self.gate_tuple(), "extended": extended},
            line, "type")

    def enum_cases(self, j: int):
        """case a, b(Int) = 1, c in an enum body: one constant per item; the index after the last item"""
        tokens = self.tokens
        top = self.frames[-1]
        enum = self.records[top.record] if top.record >= 0 else None
        access = enum.fields["access"] if enum is not None else "internal"
        gates = enum.fields["gates"] if enum is not None else self.gate_tuple()
        k = j + 1
        while k < self.n:
            name = self.name_at(k)
            if name is None:
                break
            self.record("const", {"name": name, "kind": "case", "container": top.type_path, "access": access,
                                  "gates": gates}, tokens[k].line, "identifier")
            k += 1
            if self.is_p(k, "(") and self.pairs[k] >= 0:
                k = self.pairs[k] + 1
            while k < self.n and not (tokens[k].kind == "p" and tokens[k].text in ",;{}") and tokens[k].kind != "nl" \
                    and tokens[k].kind != "dir":
                if tokens[k].kind == "p" and tokens[k].text in "([" and self.pairs[k] >= 0:
                    k = self.pairs[k]
                k += 1  # A raw value
            if self.is_p(k, ","):
                k = self.next_index(k + 1, True)
                continue
            break
        return k, False, False
