"""The #if gates of the C++ recognizer (cpp_symbols.py): conditions in their normal form, and whether two gate lists
can never hold in one build (cpp_gates_exclusive, design 2.9, R29). Split out of cpp_symbols.py unchanged;
cpp_symbols re-exports every name. It imports budgets alone of the package (the frame of a stack cut at the row "#if
depth")."""

import functools
import re
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from .budgets import gates_truncated


# The frame that ends an #if stack cut at the row "#if depth" of the one table (budgets.TABLE), built there from the
# row's limit (line K16 Qt, N-89): a record that carries it is exclusive with every other (cpp_gates_exclusive), and
# its scan entry keeps the record of the cut (scan_entries/cpp)
GATES_TRUNCATED = gates_truncated("cpp")

_SPACES = re.compile(r"\s+")
_DEFINED = re.compile(r"\bdefined\s*(?:\(\s*([^\W\d]\w*)\s*\)|([^\W\d]\w*))")
_CONDITION_SPACE = re.compile(r"(?<=[(!]) | (?=\))")


def _condition(text: str) -> str:
    text = _SPACES.sub(" ", text).strip()
    text = _DEFINED.sub(lambda m: f"defined({m.group(1) or m.group(2)})", text)
    return _CONDITION_SPACE.sub("", text)


# ---------- exclusive gates (design 2.9, R29) ----------

_PLATFORM_ATOMS = frozenset({"defined(_WIN32)", "defined(_WIN64)", "defined(__linux__)", "defined(__APPLE__)"})
_WINDOWS_ATOMS = frozenset({"defined(_WIN32)", "defined(_WIN64)"})


def _normal(condition: str) -> str:
    """The condition with whitespace collapsed and its balanced outer parentheses removed (all pairs in one pass)"""
    return _strip_outer(_condition(str(condition)))


def _matches(text: str) -> Dict[int, int]:
    """The index of the ) that closes each ( of text (unbalanced ones left out), in one pass"""
    found: Dict[int, int] = {}
    stack: List[int] = []
    for index, ch in enumerate(text):
        if ch == "(":
            stack.append(index)
        elif ch == ")" and stack:
            found[stack.pop()] = index
    return found


def _strip_outer(text: str) -> str:
    if not text.startswith("("):
        return text
    closing = _matches(text)
    low, high = 0, len(text)
    while low < high and text[low] == "(" and closing.get(low) == high - 1:
        low, high = low + 1, high - 1
        while low < high and text[low] == " ":
            low += 1
        while high > low and text[high - 1] == " ":
            high -= 1
    return text[low:high]


_ATOM = re.compile(r"defined\(\w+\)|\w+")


def _is_atom(text: str) -> bool:
    """One atom (Addendum 8 item 1): defined(X), an identifier or number, a parenthesized group, or ! before one"""
    text = text.lstrip("! ")
    if _ATOM.fullmatch(text):
        return True
    return text.startswith("(") and _matches(text).get(0) == len(text) - 1


def _split_top(condition: str, operator: str) -> List[str]:
    parts, depth, last = [], 0, 0
    index = 0
    while index < len(condition):
        ch = condition[index]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0 and condition.startswith(operator, index):
            parts.append(condition[last:index].strip())
            index += len(operator)
            last = index
            continue
        index += 1
    parts.append(condition[last:].strip())
    return [_normal(part) for part in parts]


def _negation_of(condition: str) -> Optional[str]:
    """The condition C when condition is !C with C a single atom (!defined(X), !X, !(A || B)), normalized; else
    None: !A || B is no negation of A || B, nor !A > 1 of A > 1 (Addendum 8 item 1)"""
    if condition.startswith("!"):
        inner = condition[1:].strip()
        if _is_atom(inner):
            return _normal(inner)
    return None


class _GateFacts(NamedTuple):
    normal: str
    negation: Optional[str]      # C when the condition is !C
    negated_atoms: Optional[Tuple[str, ...]]  # the atoms of an && chain of negated atoms, sorted
    disjuncts: Tuple[str, ...]   # the parts of an || chain (one part when there is none)
    conjuncts: Tuple[str, ...]   # the parts of an && chain (one part when there is none)
    negated_parts: Tuple[str, ...]  # C for each conjunct that is !C
    platforms: Tuple[str, ...]   # the conjuncts that are platform atoms


@functools.lru_cache(maxsize=4096)  # a condition's facts once, however many stacks hold it (finding 14-5)
def _facts(condition) -> _GateFacts:
    normal = _normal(str(condition))
    conjuncts = _split_top(normal, "&&")
    negated_atoms = None
    if len(conjuncts) > 1:
        chain = [_negation_of(part) for part in conjuncts]
        if None not in chain:
            negated_atoms = tuple(sorted(chain))
    negations = [_negation_of(part) for part in conjuncts]
    return _GateFacts(normal, _negation_of(normal), negated_atoms, tuple(_split_top(normal, "||")), tuple(conjuncts),
                      tuple(negation for negation in negations if negation is not None),
                      tuple(part for part in conjuncts if part in _PLATFORM_ATOMS))


def _negations_exclusive(first: Sequence[_GateFacts], second: Sequence[_GateFacts]) -> bool:
    """Rule (b) between any frame of first and any frame of second, by set lookups (linear in the frame count): one
    is the negation of the other or of one of its && conjuncts, or a conjunct of one negates the other or one of its
    conjuncts (item 18: an #elif's gate), or (De Morgan) an && chain of negated atoms against the || chain of the
    same atoms"""
    for mine, theirs in ((first, second), (second, first)):
        parts = {facts.normal for facts in theirs}
        parts.update(part for facts in theirs for part in facts.conjuncts)
        if any(negation in parts for facts in mine for negation in facts.negated_parts):
            return True
        chains = {tuple(sorted(facts.disjuncts)) for facts in theirs if len(facts.disjuncts) > 1}
        if any(facts.negated_atoms is not None and facts.negated_atoms in chains for facts in mine):
            return True
    return False


def _platforms_exclusive(first: _GateFacts, second: _GateFacts) -> bool:
    """Rule (c): a platform atom (the condition or one of its && conjuncts, item 18) against another platform atom
    (likewise) or an || of other platform atoms"""
    for a, b in ((first, second), (second, first)):
        for atom in a.platforms:
            if all(other in _PLATFORM_ATOMS and other != atom and not {atom, other} <= _WINDOWS_ATOMS
                   for other in b.disjuncts):
                return True
            if any(other != atom and not {atom, other} <= _WINDOWS_ATOMS for other in b.platforms):
                return True
    return False


def cpp_gates_all_exclusive(forward, back) -> bool:
    """Whether every stack of forward is exclusive with every stack of back (cpp_gates_exclusive; an empty stack is
    exclusive with none). Decided at once when one condition is the negation of a frame (or of an && conjunct of one)
    in every stack of one side and is a frame (or a conjunct of one) in every stack of the other: rule (b) then holds
    for every pair. Otherwise every pair is compared, as before (finding 14-5: two headers that include each other
    under K stacks each)"""
    forward, back = list(forward), list(back)
    if not forward or not back or not all(forward) or not all(back):
        return False
    for mine, theirs in ((forward, back), (back, forward)):
        common = None
        for stack in mine:
            negated = {negation for frame in stack for negation in _facts(frame[2]).negated_parts}
            common = negated if common is None else common & negated
        for stack in theirs:
            if not common:
                break
            parts = set()
            for frame in stack:
                facts = _facts(frame[2])
                parts.add(facts.normal)
                parts.update(facts.conjuncts)
            common &= parts
        if common:
            return True
    return all(cpp_gates_exclusive(first, second) for first in forward for second in back)


def cpp_gates_exclusive(first, second) -> bool:
    """Whether two C++ records' #if stacks (tuples of (if line, branch, condition) frames, CppType.gates) are
    exclusive, so the two are never compiled together: (b) between any frame of one stack and any frame of the
    other, whatever the other frames (Addendum 6 item 7: an include guard or another outer #if around one of them
    only), one condition is defined(X) and the other !defined(X), one X and the other !X or !(X), one C and the
    other !(C) (a leading ! negates a single atom only: !A || B is no negation of A || B, Addendum 8 item 1), or one
    an && chain of negated atoms and the other the || chain of the same atoms (De Morgan, R29); or (c) at some depth
    at which every shallower frame of the two has the same condition, one is a platform atom (defined(_WIN32),
    defined(_WIN64), defined(__linux__), defined(__APPLE__)) and the other another platform atom or an || of other
    platform atoms (_WIN32 and _WIN64 are not exclusive with each other). Conditions are compared with whitespace
    collapsed and outer parentheses removed; each frame is normalized once, so the cost is linear in the stacks'
    text. A record without a stack is never exclusive with another; a truncated stack (GATES_TRUNCATED) is exclusive
    with every other. (The rule for two branches of one #if and its same_file parameter are removed, Addendum 9 and
    Addendum 10 item 1: no caller passed True.)"""
    if any(stack and tuple(stack[-1]) == GATES_TRUNCATED for stack in (first, second)):
        return True
    if not first or not second:
        return False
    mine = [_facts(frame[2]) for frame in first]
    theirs = [_facts(frame[2]) for frame in second]
    if _negations_exclusive(mine, theirs):
        return True
    for a, b in zip(mine, theirs):
        if _platforms_exclusive(a, b):
            return True
        if a.normal != b.normal:
            return False
    return False
