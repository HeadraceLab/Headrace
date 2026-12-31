"""
Swift tokens - the tokens of a masked Swift source and the pairs of its brackets, as the declaration walker reads them
(swift_walk; swift_symbols' module docstring describes what the walk reads)

Moved unchanged out of swift_walk, which re-exports every name, as swift_symbols does. It imports nothing from Headrace.
"""
import re
from typing import List, NamedTuple, Sequence


# One token of the masked source: a line break, other whitespace (skipped), a backticked name, a name (a $ allowed
# after its first character: _$id, as macros generate), a number, an attribute, a # word (a directive at the start
# of its line), a $ name, a punctuation mark, an operator (a run of operator characters, or one starting with ..), or
# any other character
_TOKEN = re.compile(r"""
    (?P<nl>\n)
  | (?P<ws>[ \t\r\f\v]+)
  | `(?P<bt>[^`\n]*)`
  | (?P<id>[^\W\d][\w$]*)
  | (?P<num>\d\w*)
  | @(?P<at>[^\W\d]\w*)
  | \#(?P<hash>[^\W\d]\w*)
  | (?P<dollar>\$\w*)
  | (?P<p>[{}()\[\];:,\\"])
  | (?P<op>\.\.[^\w\s(){}\[\];:,@\#"`\\$]*|[^\w\s(){}\[\];:,.@\#"`\\$']+)
  | (?P<dot>\.)
  | (?P<other>.)
""", re.VERBOSE)
_DIRECTIVES = frozenset({"if", "elseif", "else", "endif"})
# The whitespace an #if condition drops: after ( and !, before ), and between a name and its (
_CONDITION_SPACE = re.compile(r"(?<=[(!]) | (?=\))|(?<=\w) (?=\()")


class _Token(NamedTuple):
    kind: str  # nl, id, bt (a backticked name), num, at, hash, dir, dollar, p (punctuation), op, dot, other
    text: str
    start: int
    end: int
    line: int


def _tokens(masked: str) -> List[_Token]:
    """The tokens of a masked Swift source in one pass; a #if, #elseif, #else or #endif with only whitespace before it
    on its line is one dir token holding the directive and its condition (whitespace collapsed: runs to one space,
    none after ( and ! or before ), none between a name and its (), the rest of the line consumed"""
    tokens: List[_Token] = []
    append = tokens.append
    line, i, n = 1, 0, len(masked)
    line_start = True
    match = _TOKEN.match
    while i < n:
        found = match(masked, i)
        kind = found.lastgroup
        end = found.end()
        if kind == "nl":
            append(_Token("nl", "\n", i, end, line))
            line += 1
            line_start = True
        elif kind == "ws":
            pass
        else:
            if kind == "hash" and line_start and found.group("hash") in _DIRECTIVES:
                stop = masked.find("\n", end)
                stop = n if stop == -1 else stop
                condition = _CONDITION_SPACE.sub("", " ".join(masked[end:stop].split()))
                append(_Token("dir", found.group("hash") + "\0" + condition, i, stop, line))
                end = stop
            else:
                append(_Token(kind, found.group(kind) if kind in ("bt", "at", "hash") else found.group(), i, end,
                              line))
            line_start = False
        i = end
    return tokens


def _pairs(tokens: Sequence[_Token]) -> List[int]:
    """For each (, [ and { token, the index of its closing token (-1 when it is never closed); one pass with one
    stack, a closer of another kind than the innermost opener being ignored"""
    pairs = [-1] * len(tokens)
    stack: List[int] = []
    closers = {")": "(", "]": "[", "}": "{"}
    for index, token in enumerate(tokens):
        if token.kind != "p":
            continue
        text = token.text
        if text in "([{":
            stack.append(index)
        elif text in closers:
            if stack and tokens[stack[-1]].text == closers[text]:
                pairs[stack.pop()] = index
    return pairs
