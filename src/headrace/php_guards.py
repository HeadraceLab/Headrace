"""
PHP guards - the function_exists guards of the helper idiom and the alternative-syntax ifs, as the PHP walk meets them

A function declared under if (!function_exists('name')) is declared once whatever file declares it first, so the
walk (php_walk) records it as guarded. This module holds the patterns of the guard and of an if statement's
condition, and the guards open at a point of the walk: by a block, by an alternative-syntax if up to its endif, or
for one statement. Split out of php_walk, which re-exports the patterns; it imports only php_syntax.
"""
import re
from typing import Dict, List, Optional, Tuple

from .php_syntax import _after_unbraced_else, _closing_parentheses, _literal, php_lower

# The function_exists guard of the helper idiom: if (!function_exists('name')), the name a literal or
# __NAMESPACE__ . '\name', the call alone or one && conjunct of the condition (the other conjuncts hold no ||, no
# & or | and at most one level of parentheses), followed by { (a block), : (the alternative syntax up to its matching
# endif) or the one statement it guards. Every character class stops at ; { } so a match stays inside one statement,
# and no two repetitions compete for the same character: the blanks after the ( are the first conjunct's, or the
# blanks before the ! (a run of blanks such as a masked comment leaves, split between three repetitions before, made
# each try quadratic: finding N-8), so each try is linear in what it reads
_GUARD_CONJUNCT = r"(?:[^()&|;{}]|\([^();{}]*\))*"
_GUARD = re.compile(r"(?ai:if)\s*\((?:" + _GUARD_CONJUNCT + r"&&)*\s*!\s*\\?(?ai:function_exists)\s*\(\s*"
                    r"(?:((?ai:__NAMESPACE__))\s*\.\s*)?(['\"])([^'\"\n]*)\2\s*\)\s*(?:&&" + _GUARD_CONJUNCT
                    + r")*\)\s*([{:]?)")
# An if statement's condition, and the : after it that opens the alternative syntax
_IF_CONDITION = re.compile(r"(?ai:if)\s*\(")
_ALTERNATIVE_COLON = re.compile(r"\s*:(?!:)")


class _Guards:
    """The function_exists guards open at a point of the walk: open counts, by name, the blocks and alternative-syntax
    ifs that add each guard (a frame holds only its own guard, so deep guards cost constant memory and time per
    block); brace is the guard a { at that offset opens and statement the guard of the one statement starting at
    that offset; alternative lists the open alternative-syntax ifs, each up to its matching endif (the stack depth
    it was opened at, the name of its guard, None for any other if); closing holds the closing parentheses, found
    once when the first if needs them"""
    __slots__ = ("open", "brace", "statement", "alternative", "closing")

    def __init__(self):
        self.open: Dict[str, int] = {}
        self.brace: Tuple[int, str] = (-1, "")
        self.statement: Tuple[int, str] = (-1, "")
        self.alternative: List[Tuple[int, Optional[str]]] = []
        self.closing: Optional[Dict[int, int]] = None

    def hold(self, name: str) -> None:
        self.open[name] = self.open.get(name, 0) + 1

    def release(self, name: Optional[str]) -> None:
        if name is None:
            return
        left = self.open[name] - 1
        if left:
            self.open[name] = left
        else:
            del self.open[name]

    def hold_brace(self) -> str:
        """The { that brace names is reached: its guard, held from here on"""
        self.hold(self.brace[1])
        return self.brace[1]

    def block_closed(self, guard: Optional[str], depth: int) -> None:
        """A block closed and left depth blocks open: its own guard ends, and the alternative-syntax ifs opened
        inside it"""
        if guard is not None:
            self.release(guard)
        while self.alternative and self.alternative[-1][0] > depth:
            self.release(self.alternative.pop()[1])

    def read_if(self, code: str, masked: str, k: int, namespace: str, depth: int) -> None:
        """The if at k, read at stack depth depth: a function_exists guard (of a block, of an alternative-syntax if
        or of one statement), or any other alternative-syntax if"""
        guard = _GUARD.match(masked, k)
        if guard is not None:
            literal = _literal(code[guard.start(3):guard.end(3)])
            name = php_lower(((namespace + literal) if guard.group(1) else literal).lstrip("\\"))
            form = guard.group(4)
            if form == "{":
                self.brace = (guard.end() - 1, name)
            elif form == ":":
                self.alternative.append((depth, name))
                self.hold(name)
            else:
                self.statement = (guard.end(), name)
        elif not _after_unbraced_else(masked, k):
            condition = _IF_CONDITION.match(masked, k)
            if condition is not None:
                if self.closing is None:
                    self.closing = _closing_parentheses(masked)
                end = self.closing.get(condition.end() - 1)
                if end is not None and _ALTERNATIVE_COLON.match(masked, end):
                    self.alternative.append((depth, None))  # Any other if (...): up to its endif

    def endif(self, depth: int) -> None:
        if self.alternative and self.alternative[-1][0] == depth:
            self.release(self.alternative.pop()[1])

    def covers(self, own: Tuple[str, str], k: int) -> bool:
        """Whether a guard that names the function (own: its name, lower-cased, without and with its namespace) is
        open, or guards the one statement that starts at k"""
        return bool(self.open.get(own[0]) or self.open.get(own[1])) or (self.statement[0] == k
                                                                        and self.statement[1] in own)
