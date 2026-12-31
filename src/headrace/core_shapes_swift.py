"""
Swift shapes - whether a Swift source holds a shape of function the function length check does not measure (moved out
of core_function_shapes, whose module docstring describes the reading; language_checks.UNMEASURED_SHAPES)
"""
from bisect import bisect_left, bisect_right
from functools import lru_cache
from typing import FrozenSet

from .source_masking import mask_source
from .swift_records import _ACCESSOR_WORDS
from .swift_walk import _Walk, _tokens

_OBSERVERS = frozenset({"willSet", "didSet"})
# The words a protocol requirement's braces may hold beside the accessor specifiers (typed throws' (...) is skipped)
_REQUIREMENT_WORDS = _ACCESSOR_WORDS | {"__consuming"}

# The words that open a statement whose braces hold statements of the code around them (not a closure's)
_CONTROL_WORDS = frozenset({"if", "else", "guard", "do", "catch", "switch", "for", "while", "repeat", "defer"})


def _stops(tokens) -> tuple:
    """(the nesting level before each token: the ( and [ opened before it less the ) and ] closed, counted from the
    file's start; nesting level -> the indices, in order, of the tokens a property head stops at when they lie on the
    head's own level: a line break, an =, a ;, a } or a {), in one pass over the tokens"""
    levels, stops, level = [0] * (len(tokens) + 1), {}, 0
    for j, token in enumerate(tokens):
        levels[j] = level
        if token.kind == "p" and token.text in "([":
            level += 1
        elif token.kind == "p" and token.text in ")]":
            level -= 1
        elif token.kind == "nl" or token.text in ("=", ";", "}", "{"):
            stops.setdefault(level, []).append(j)
    levels[len(tokens)] = level
    return levels, stops


class _ShapeWalk(_Walk):
    """The Swift walk, which also notes whether a statement in a type body, at file level or in a control statement's
    braces of top-level code declares a computed property (not in a function, nor in a closure)"""

    computed = False
    heads = None  # the line breaks a property head went on over -> whether that head is a computed property
    opened = (-1, "")  # the offset and the first word of the statement read last
    closures = None  # id of a block frame that is a closure's body or lies in one -> the frame (kept: ids stay unique)
    levels = None  # the nesting level before each token (_stops), built at the first property head
    stops = None  # nesting level -> the indices of the tokens a property head stops at on that level (_stops)
    closers = None  # the indices of the ) tokens, built at the first typed throws of a protocol requirement

    def statement(self, i: int):
        top = self.frames[-1]
        self.opened = (self.tokens[i].start, self.tokens[i].text)
        if not self.computed and not top.in_function and (len(self.frames) == 1 or top.kind == "type" or (
                top.kind == "block" and (self.closures is None or id(top) not in self.closures))):
            self.computed = self._computed_at(i)
        return super().statement(i)

    def push(self, kind: str, **fields):
        top = self.frames[-1]
        frame = super().push(kind, **fields)
        if kind == "block" and (self.closures and id(top) in self.closures or self.opened[1] not in _CONTROL_WORDS
                                or not self.starts or self.starts[-1][0] != self.opened[0]):
            self.closures = self.closures or {}
            self.closures[id(frame)] = frame
        return frame

    def _computed_at(self, i: int) -> bool:
        tokens = self.tokens
        prefix = self.prefix(i) if tokens[i].kind == "at" or tokens[i].text != "var" else (i, [], [])
        if prefix is None or prefix[0] >= self.n or tokens[prefix[0]].text != "var":
            return False
        if self.heads is None:
            self.heads, self.levels, self.stops = {}, *_stops(tokens)
        # The head goes on to the first token after the var at the var's own nesting (the ( and [ opened less those
        # closed, counted from the file's start: equal levels are nesting 0 from the var) that is a line break, an =,
        # a ;, a } or a {; found by bisection among the stops of that level, so a head with a ) and no ( before it,
        # or an ( never closed, is not read token by token to the file's end (finding C05a-4)
        level, passed, found = self.levels[prefix[0] + 1], [], False
        stops = self.stops.get(level, ())
        for index in range(bisect_right(stops, prefix[0]), len(stops)):
            j = stops[index]
            token = tokens[j]
            if token.kind == "nl":
                if j in self.heads:  # a head continued over this line break was read to its end before
                    found = self.heads[j]
                    break
                passed.append(j)
                if not self.continues(j):  # the recognizer's own rule for every head (a type's included)
                    break
            elif token.text == "{":
                found = self._holds_a_body(j, self.frames[-1].type_kind == "protocol")
                break
            else:  # =, ; or }
                break
        for j in passed:  # what follows a line break at the level of the head is the same for every head through it
            self.heads[j] = found
        return found

    def _holds_a_body(self, j: int, requirement: bool) -> bool:
        """Whether the braces opened at token j are a computed property's body: they start with no observer and, in a
        protocol (requirement), hold more than accessor specifiers (elsewhere the grammar reads accessor specifiers
        and empty braces as a body)"""
        first, tokens, k, previous = True, self.tokens, j + 1, ""
        while k < self.n:  # by index: a copy of the remaining tokens per var would be quadratic
            token = tokens[k]
            k += 1
            if token.kind == "nl":
                continue
            if token.kind == "p" and token.text == "}":
                return not requirement
            if first and token.text in _OBSERVERS:
                return False
            if not requirement:
                return True
            if previous == "throws" and token.text == "(":  # typed throws: throws(MyError), to the next )
                if self.closers is None:
                    self.closers = [index for index, closer in enumerate(tokens) if closer.text == ")"]
                after = bisect_left(self.closers, k)  # by bisection: a ( never closed is not read again per var
                k, previous = (self.closers[after] if after < len(self.closers) else self.n) + 1, ")"
                continue
            if token.text not in _REQUIREMENT_WORDS:
                return True
            first, previous = False, token.text
        return False


@lru_cache(maxsize=8)
def swift_shapes(code: str) -> FrozenSet[str]:
    """The unmeasured shapes a Swift source holds: computed property, operator function (one walk for both)"""
    walk = _ShapeWalk(_tokens(mask_source(code, "swift")))
    walk.run()
    operator = any(record.kind == "func" and record.fields["kind"] == "operator" and record.fields["has_body"]
                   for record in walk.records)
    return frozenset(name for name, held in (("computed property", walk.computed), ("operator function", operator))
                     if held)
