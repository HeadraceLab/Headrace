"""
Swift heads - how the parts of a declaration head read in the tokens of a masked Swift source: the attributes and
modifiers before it, the name of a function or a type, a generic parameter list, the argument labels of a parameter
list, the inheritance list of a type, the { that opens a body, and whether a line break continues a head

The reader holds the tokens with the pairs of their brackets and nothing of the walk (no frame, no #if stack, no
record): each method answers from the tokens alone. The declaration walker (swift_walk._Walk) extends it and keeps the
whole state machine; swift_walk and swift_symbols re-export every name. It imports only swift_records and swift_tokens
from Headrace.
"""
from typing import List, Optional, Tuple

from .swift_records import _MAX_RUN, _MODIFIERS, _TAIL_WORDS
from .swift_tokens import _Token, _pairs

# The words a head's line may end in that require more of it on the next line (continues)
_LINE_END_WORDS = frozenset({"where", "var", "let", "some", "any"})
_GENERIC_STOP_WORDS = frozenset({"func", "struct", "class", "enum", "protocol", "extension", "actor", "init",
                                 "deinit", "subscript", "var", "typealias", "import", "associatedtype"})


class _HeadReader:
    """The tokens of a masked source with the pairs of their brackets, and the readers of the parts of a declaration
    head (see the module docstring)"""

    def __init__(self, tokens: List[_Token]):
        self.tokens = tokens
        self.n = len(tokens)
        self.pairs = _pairs(tokens)
        # The index of the first token at or after each index that is no line break (one backward pass)
        self.after_lines = [0] * (self.n + 1)
        self.after_lines[self.n] = self.n
        for index in range(self.n - 1, -1, -1):
            self.after_lines[index] = self.after_lines[index + 1] if tokens[index].kind == "nl" else index

    # --- the tokens ---

    def next_index(self, j: int, skip_lines: bool = False) -> int:
        """The index of the first token at or after j that is no line break (when skip_lines), or j"""
        if skip_lines and j < self.n:
            return self.after_lines[j]
        return j

    def is_word(self, j: int, *words: str) -> bool:
        return j < self.n and self.tokens[j].kind == "id" and self.tokens[j].text in words

    def is_p(self, j: int, text: str) -> bool:
        return j < self.n and self.tokens[j].kind == "p" and self.tokens[j].text == text

    def adjacent_paren(self, j: int) -> bool:
        """Whether token j is a ( written directly after the token before it"""
        return self.is_p(j, "(") and j > 0 and self.tokens[j - 1].end == self.tokens[j].start

    def name_at(self, j: int) -> Optional[str]:
        """The name token j holds (an identifier or a backticked name), or None"""
        if j < self.n and self.tokens[j].kind in ("id", "bt"):
            return self.tokens[j].text
        return None

    def continues(self, j: int) -> bool:
        """Whether the line break at token j continues a signature or a type head: the next line starts with {, ->,
        where, throws, rethrows, async, a . (a dotted name), a : or a , (no statement starts with either), a <, > or &
        (a type's generic argument list or composition goes on) or a binary operator (== in a where clause), or the
        line ends in ->, < (an open generic
        argument list), a comma, a colon, &, = or where, in var or let (a binding's pattern follows), in some or any
        (a type follows) or in a . (a member's name follows). Queue row SW-1: the grammar's rule, one for every head"""
        before = self.tokens[j - 1] if j > 0 else None
        if before is not None and (before.kind == "op" and (before.text.endswith(("->", "<"))
                                                            or before.text in ("&", "=", "=="))
                                   or before.kind == "p" and before.text in (",", ":")
                                   or before.kind == "id" and before.text in _LINE_END_WORDS
                                   or before.kind == "dot"):
            return True
        k = self.next_index(j, True)
        if k >= self.n:
            return False
        token = self.tokens[k]
        return (token.kind == "p" and token.text in ("{", ":", ",")) \
            or (token.kind == "op" and (token.text.startswith("->") or token.text[0] in "<>&" or self.binary(k))) \
            or (token.kind == "id" and token.text in _TAIL_WORDS) or token.kind == "dot"

    def binary(self, k: int) -> bool:
        """Whether the operator at token k has whitespace after it, as a binary operator has at a line's start (a
        prefix operator is written against its operand)"""
        return k + 1 >= self.n or self.tokens[k + 1].kind == "nl" or self.tokens[k + 1].start > self.tokens[k].end

    def parameters_at(self, k: int) -> int:
        """Token k follows a function's name or its generic parameter list, where the grammar requires a parameter
        list (or, after the name, a generic parameter list): the index of the ( or < that opens it on a later line, or
        k (queue row SW-1)"""
        after = self.next_index(k, True)
        if after != k and after < self.n and (self.is_p(after, "(") or self.tokens[after].kind == "op"
                                              and self.tokens[after].text.startswith("<")):
            return after
        return k

    # --- the parts of a head ---

    def prefix(self, i: int) -> Optional[Tuple[int, List[str], List[str]]]:
        """The attributes and modifiers a statement starts with at token i: (the index after them, the attributes by
        name, the modifiers), or None when either run is longer than _MAX_RUN or an attribute's argument list never
        closes. class is a modifier only before func, var, let, subscript, init or another modifier"""
        tokens = self.tokens
        j = i
        attributes: List[str] = []
        while j < self.n and tokens[j].kind == "at":
            if len(attributes) == _MAX_RUN:
                return None
            attributes.append(tokens[j].text)
            j += 1
            if self.adjacent_paren(j):
                if self.pairs[j] < 0:
                    return None
                j = self.pairs[j] + 1
            j = self.next_index(j, True)
        modifiers: List[str] = []
        while j < self.n and tokens[j].kind == "id" and tokens[j].text in _MODIFIERS:
            word = tokens[j].text
            if word == "class":
                k = self.next_index(j + 1, True)
                if not (k < self.n and tokens[k].kind == "id"
                        and (tokens[k].text in _MODIFIERS or tokens[k].text in ("func", "var", "let", "subscript",
                                                                                   "init"))):
                    break
            if len(modifiers) == _MAX_RUN:
                return None
            modifiers.append(word)
            j += 1
            if self.adjacent_paren(j) and self.pairs[j] == j + 2 and self.is_word(j + 1, "set", "unsafe", "safe"):
                j += 3
            j = self.next_index(j, True)
        return j, attributes, modifiers

    def generic_end(self, j: int, collected: Optional[List[str]] = None) -> int:
        """Token j is an operator starting with <: the index after the generic parameter list it opens (nested <>
        counted, -> left alone), or -1 when it never closes before a {, }, ;, a declaration keyword (which never
        stands in a generic parameter list; let does, in value generics <let count: Int>) or the end. collected, when
        given, receives the parameter names once the list closes (a declaration's own parameter clause; an extension
        head's <...> holds arguments and collects nothing)"""
        depth = 0
        tokens = self.tokens
        names: List[str] = []  # The parameter names: a name after the opening < or a , of the list's own level
        expect = False
        while j < self.n:
            token = tokens[j]
            kind = token.kind
            if kind == "op":
                text = token.text.replace("->", "")
                depth += text.count("<") - text.count(">")
                if depth <= 0:
                    if collected is not None:
                        collected.extend(names)
                    return j + 1
                expect = depth == 1 and text.endswith("<")
            elif kind == "p" and token.text in "{};":
                return -1
            elif kind == "p" and token.text in "([" and self.pairs[j] >= 0:
                j = self.pairs[j]
                expect = False
            elif kind == "id" and token.text in _GENERIC_STOP_WORDS:
                return -1  # A declaration keyword never stands in a generic parameter list
            elif expect and kind in ("id", "bt"):
                if not (kind == "id" and token.text == "let"):  # <let count: Int>: a value generic's name follows
                    names.append(token.text)
                    expect = False
            elif kind == "p" and token.text == ",":
                expect = depth == 1
            elif kind != "nl":
                expect = False
            j += 1
        return -1

    def labels(self, open_index: int, keyword: str) -> List[str]:
        """The argument labels of the parameter list opened at token open_index: per parameter, the first name before
        its : at the list's own level (_ for none), or _ for a single name in a subscript"""
        tokens = self.tokens
        close = self.pairs[open_index]
        labels: List[str] = []
        names: List[str] = []
        seen_colon = False
        j = open_index + 1
        empty = True
        while j < close:
            token = tokens[j]
            if token.kind == "p" and token.text in "([{" and self.pairs[j] >= 0:
                j = self.pairs[j] + 1
                empty = False
                continue
            if token.kind == "p" and token.text == ",":
                labels.append(self.label_of(names, keyword))
                names, seen_colon = [], False
            elif token.kind == "p" and token.text == ":":
                seen_colon = True
            elif not seen_colon and token.kind in ("id", "bt"):
                names.append(token.text)
            if token.kind != "nl":
                empty = False
            j += 1
        if not empty:
            labels.append(self.label_of(names, keyword))
        return labels

    @staticmethod
    def label_of(names: List[str], keyword: str) -> str:
        if not names:
            return "_"
        if len(names) == 1:
            return "_" if keyword == "subscript" else names[0]
        return names[0]

    def function_name(self, j: int, keyword: str, generics: List[str]) -> Optional[Tuple[str, str, int, int]]:
        """The name of the function head whose keyword is token j: (the base name, the kind, the line of the name, the
        index after it), or None when no name follows. A func is named by a name or by an operator (kind operator;
        func +<T>: the < opens the generic parameters, which generics receives); init, deinit and subscript are named
        by their keyword, init with its ? or !"""
        tokens = self.tokens
        k = self.next_index(j + 1, True)
        if keyword == "func":
            if k >= self.n:
                return None
            name_token = tokens[k]
            kind = keyword
            if name_token.kind in ("id", "bt"):
                base = name_token.text
                k += 1
            elif name_token.kind == "op" and name_token.text != "=":
                base = name_token.text
                kind = "operator"
                k += 1
                if len(base) > 1 and base.endswith("<") and self.name_at(k) is not None:
                    base = base[:-1]  # func +<T>(...): the < opens the generic parameters
                    end = self.generic_end(k - 1, generics)
                    if end < 0:
                        return None
                    k = end
            else:
                return None
            return base, kind, name_token.line, k
        if keyword == "init" and k < self.n and tokens[k].kind == "op" and tokens[k].text[0] in "?!":
            if len(tokens[k].text) == 1:
                k += 1  # init? and init!
            elif tokens[k].text[1] == "<":  # init?<T>(...): the < opens the generic parameters
                k = self.generic_end(k, generics)
                if k < 0:
                    return None
        return keyword, keyword, tokens[j].line, k

    def body_start(self, k: int) -> Tuple[int, int]:
        """The body of the function whose signature goes on at token k: (the index of the first { outside parentheses
        and brackets, -1 when the statement ends before one; the index the search stopped at)"""
        tokens = self.tokens
        body = -1
        while k < self.n:
            token = tokens[k]
            if token.kind == "p":
                if token.text == "{":
                    body = k
                    break
                if token.text in "([":
                    if self.pairs[k] < 0:
                        break
                    k = self.pairs[k] + 1
                    continue
                if token.text in ";})]":
                    break
            elif token.kind == "nl":
                if not self.continues(k):
                    break
            elif token.kind == "dir":
                break
            k += 1
        return body, k

    def type_name(self, j: int, keyword: str) -> Optional[Tuple[str, int, int]]:
        """The name of the type head whose keyword is token j: (the name, its line, the index after it), or None when
        no name follows. An extension is named by the extended type as written, dotted (Foo.Bar), the sugared
        [Element] by Array and [Key: Value] by Dictionary"""
        tokens = self.tokens
        k = self.next_index(j + 1, True)
        name = self.name_at(k)
        sugared = False
        if name is None and keyword == "extension" and self.is_p(k, "[") and self.pairs[k] > 0:
            # extension [Element] and extension [Key: Value]: the sugared Array and Dictionary
            close = self.pairs[k]
            colons = any(t.kind == "p" and t.text == ":" for t in tokens[k + 1:close])
            line, name, sugared = tokens[k].line, "Dictionary" if colons else "Array", True
            k = close
        elif name is None or (name == "in" and tokens[k].kind == "id"):
            return None  # { actor in: a closure parameter named actor, no head
        else:
            line = tokens[k].line
        k += 1
        if keyword == "extension" and not sugared:
            parts = [name]
            while k + 1 < self.n and tokens[k].kind == "dot" and self.name_at(k + 1) is not None:
                parts.append(tokens[k + 1].text)
                k += 2
            name = ".".join(parts)
        return name, line, k

    def inheritance(self, k: int) -> Tuple[List[str], int, int]:
        """The inheritance list and where clause of a type head from token k up to its body: (the inherited names, a
        dotted one whole; the index of the { that opens the body, -1 when the statement ends before one; the index the
        reading stopped at)"""
        tokens = self.tokens
        inherits: List[str] = []
        expect_name = False
        angle = 0
        body = -1
        in_where = False
        while k < self.n:
            token = tokens[k]
            if token.kind == "p":
                if token.text == "{":
                    body = k
                    break
                if token.text in "([":
                    if self.pairs[k] < 0:
                        break
                    k = self.pairs[k] + 1
                    continue
                if token.text in ";})]":
                    break
                if token.text == ":" and not inherits and not in_where and angle == 0:
                    expect_name = True
                elif token.text == "," and angle == 0 and not in_where and inherits:
                    expect_name = True
            elif token.kind == "nl":
                if not self.continues(k):
                    break
            elif token.kind == "dir":
                break
            elif token.kind == "op":
                text = token.text.replace("->", "")
                angle = max(0, angle + text.count("<") - text.count(">"))
            elif token.kind == "id" and token.text == "where" and angle == 0:
                in_where = True
                expect_name = False
            elif expect_name and token.kind in ("id", "bt"):
                name, k = self.dotted_name(k)
                inherits.append(name)
                expect_name = False
            k += 1
        return inherits, body, k

    def dotted_name(self, k: int) -> Tuple[str, int]:
        """The name at token k with the names that follow it after a dot (A.B.C, at most _MAX_RUN parts): (the dotted
        name, the index of its last token)"""
        tokens = self.tokens
        parts = [tokens[k].text]
        while k + 2 < self.n and tokens[k + 1].kind == "dot" and self.name_at(k + 2) is not None \
                and len(parts) < _MAX_RUN:
            parts.append(tokens[k + 2].text)
            k += 2
        return ".".join(parts), k
