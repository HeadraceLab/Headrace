"""Passing over code in the C++ declaration walk (cpp_walk.py): balanced brackets, template arguments and whole
statements (_Scan), and the readers of an argument list (its count, its parameters, the name a test head gives).
Split out of cpp_walk.py; cpp_walk and cpp_symbols re-export every name moved out of cpp_walk.py."""

from typing import List, Tuple

from .cpp_records import _Token
from .cpp_declarators import _literal_text
from .cpp_walk_directives import _Directives


_MAX_RUN = 64
_TYPE_LIKE_STARTS = frozenset({"...", "::", "["})


class _Scan(_Directives):
    def balanced(self, j: int, opening: str, closing: str) -> int:
        """tokens[j] is opening: the index of its balancing closing (n when unbalanced); directives inside are read
        as inside a head.

        Every opening the scan passes is matched on the way (a stack) and kept in pairs, n for those still open at
        the end, so no bracket is scanned for twice: a head read again, or a head inside one read before (a section
        head whose ( never closes, finding 14-12), costs one look-up. A kept pair stays true: the scan processed every
        directive it met (skip_dir, each once), after which the tokens read from any index it passed are fixed
        (a passed-over branch is jumped, every other directive is one token)."""
        tokens = self.tokens
        if j >= self.n or tokens[j].kind == "dir" or tokens[j].text != opening:
            return self._balanced_from(j, opening, closing)
        pairs = self.pairs.setdefault(opening + closing, {})
        if j in pairs:
            return pairs[j]
        opened: List[int] = []
        while j < self.n:
            if tokens[j].kind == "dir":
                j = self.skip_dir(j)
                continue
            text = tokens[j].text
            if text == opening:
                if j in pairs:  # matched by an earlier scan: its closing (or n) is known
                    if pairs[j] >= self.n:
                        break
                    j = pairs[j] + 1
                    continue
                opened.append(j)
            elif text == closing:
                pairs[opened.pop()] = j
                if not opened:
                    return j
            j += 1
        for k in opened:  # open to the end
            pairs[k] = self.n
        return self.n

    def _balanced_from(self, j: int, opening: str, closing: str) -> int:
        """balanced for a j that is no opening (the count of openings less closings from j reaching 0 at a closing),
        scanned as it always was"""
        depth = 0
        tokens = self.tokens
        while j < self.n:
            if tokens[j].kind == "dir":
                j = self.skip_dir(j)
                continue
            text = tokens[j].text
            if text == opening:
                depth += 1
            elif text == closing:
                depth -= 1
                if depth == 0:
                    return j
            j += 1
        return self.n

    def angle_end(self, j: int) -> int:
        """tokens[j] is <: the index of the > that closes it (nested <> counted, ( ) and [ ] passed over); an
        unclosed < stops at the next {, } or ; (RB-3), which is returned"""
        depth = 0
        tokens = self.tokens
        while j < self.n:
            if tokens[j].kind == "dir":
                j = self.skip_dir(j)
                continue
            text = tokens[j].text
            if text == "<":
                depth += 1
            elif text == ">":
                depth -= 1
                if depth == 0:
                    return j
            elif text == "(":
                j = self.balanced(j, "(", ")")
            elif text == "[":
                j = self.balanced(j, "[", "]")
            elif text in ("{", "}", ";"):
                return j
            j += 1
        return self.n

    def skip_statement(self, j: int) -> int:
        """Pass over the rest of a statement to its ; (braces, parentheses and brackets balanced); a } that closes
        the enclosing block ends it without being consumed"""
        while j < self.n:
            if self.tokens[j].kind == "dir":
                j = self.skip_dir(j)
                continue
            text = self.tokens[j].text
            if text == ";":
                return j + 1
            if text == "}":
                return j
            if text == "{":
                j = self.balanced(j, "{", "}") + 1
                continue
            if text == "(":
                j = self.balanced(j, "(", ")") + 1
                continue
            if text == "[":
                j = self.balanced(j, "[", "]") + 1
                continue
            j += 1
        return self.n


def _count_arguments(walk: _Scan, opening: int, close: int) -> int:
    """The number of comma-separated arguments between tokens opening and close (nested brackets counted); 0 when
    there is none"""
    depth = 0
    count = 0
    seen = False
    for token in walk.live(opening + 1, close):
        text = token.text
        if text in ("<", "(", "[", "{"):
            depth += 1
        elif text in (">", ")", "]", "}"):
            depth -= 1
        elif text == "," and depth == 0:
            count += 1
        seen = True
    return count + 1 if seen else 0


def _parameters(walk: _Scan, opening: int, close: int) -> Tuple[int, bool]:
    """The parameter count of a list (an empty list and void count 0) and whether each parameter starts with a
    type-like token (the most vexing parse)"""
    tokens = walk.live(opening + 1, close)
    if not tokens or len(tokens) == 1 and tokens[0].text == "void":
        return 0, True
    count = 1
    depth = 0
    starts = [tokens[0]]
    for index, token in enumerate(tokens):
        text = token.text
        if text in ("(", "[", "{", "<"):
            depth += 1
        elif text in (")", "]", "}", ">"):
            depth = max(0, depth - 1)
        elif text == "," and depth == 0:
            count += 1
            if index + 1 < len(tokens):
                starts.append(tokens[index + 1])
    type_like = all(token.kind == "id" or token.text in _TYPE_LIKE_STARTS for token in starts)
    return count, type_like


def _argument_name(walk: _Scan, opening: int, close: int, googletest: bool) -> str:
    """The name of a test or section head: Suite.Name for a GoogleTest head with two identifier arguments, else the
    first string-literal argument with its quotes stripped (read from the source), else the first argument's
    text"""
    arguments: List[List[_Token]] = [[]]
    depth = 0
    for token in walk.live(opening + 1, close):
        if token.text in ("(", "[", "{", "<") and token.kind == "op":
            depth += 1
        elif token.text in (")", "]", "}", ">") and token.kind == "op":
            depth = max(0, depth - 1)
        if token.text == "," and depth == 0:
            arguments.append([])
            continue
        arguments[-1].append(token)
    arguments = [argument for argument in arguments if argument]
    if googletest and len(arguments) == 2 and all(len(a) == 1 and a[0].kind == "id" for a in arguments):
        return f"{arguments[0][0].text}.{arguments[1][0].text}"
    for argument in arguments:
        strings = [token for token in argument if token.kind == "str"]
        if strings and len(strings) == len(argument):
            text = "".join(_literal_text(walk.code, token) for token in strings)
            return text
    if not arguments:
        return ""
    first = arguments[0]
    return walk.code[first[0].start:first[-1].start + len(first[-1].text)].strip()
