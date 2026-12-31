"""Whether two unbounded repetitions of a regex compete for the same characters (line R-D, ruling C7): an unbounded
repetition of single characters (a*, \\s+, [^x]*, (?:a|\\(...\\))*) followed, with only single characters or optional
parts between, by another unbounded repetition, where one character c is taken by the first, by every single
character between, and by the second. A run of c can then be split between the two in as many ways as it is long,
and a match that fails tries each split: the quadratic shape of \\s*(!)?\\s*, of ` *[ ,].*`, and of \\s*(?:x*&&)*.

A shape test for the patterns kept as regexes whose rewrite removed such a pair: a heuristic of the tests (nested
alternatives and repetitions of more than one item are read conservatively), not a proof, and not the product's.
"""
import re

try:  # Python 3.11 and later
    from re import _compiler as _sre_compile, _constants as _c, _parser as _sre_parse
except ImportError:  # Python 3.10
    import sre_compile as _sre_compile  # noqa
    import sre_constants as _c  # noqa
    import sre_parse as _sre_parse  # noqa

_PROBES = [chr(code) for code in range(128)] + [" ", "é", "²", " "]
_REPEATS = {_c.MAX_REPEAT, _c.MIN_REPEAT}
_SINGLE = {_c.LITERAL, _c.NOT_LITERAL, _c.ANY, _c.IN, _c.CATEGORY}


def _chars(state, item, flags):
    """The probe characters one single-character item matches"""
    sub = _sre_parse.SubPattern(state, [item])
    compiled = _sre_compile.compile(sub, flags)
    return frozenset(char for char in _PROBES if compiled.fullmatch(char))


def _body_chars(state, body, flags):
    """The characters an unbounded repetition of body takes one at a time: body a single character, a group of one,
    or alternatives of which the single-character ones count; None for any other body"""
    items = list(body)
    while len(items) == 1 and items[0][0] is _c.SUBPATTERN:
        items = list(items[0][1][-1])
    if len(items) != 1:
        return None
    op, av = items[0]
    if op in _SINGLE:
        return _chars(state, items[0], flags)
    if op is _c.BRANCH:
        found = frozenset()
        for branch in av[1]:
            if len(branch) == 1 and branch[0][0] in _SINGLE:
                found |= _chars(state, branch[0], flags)
        return found or None
    return None


def _flat(items):
    """The items with every group that is not repeated opened in place"""
    for op, av in items:
        if op is _c.SUBPATTERN:
            yield from _flat(av[-1])
        else:
            yield op, av


def _absorbs(state, items, taken, flags):
    """Whether, after a repetition that takes the characters taken, the items let another unbounded repetition take
    one of them"""
    for op, av in _flat(items):
        if op in _SINGLE:
            taken = taken & _chars(state, (op, av), flags)
            if not taken:
                return False
        elif op in _REPEATS:
            low, high, body = av
            chars = _body_chars(state, body, flags)
            if chars is not None:
                if high == _c.MAXREPEAT and taken & chars:
                    return True
                if low:
                    taken = taken & chars
                    if not taken:
                        return False
            else:
                if _absorbs(state, body, taken, flags):
                    return True
                if low:
                    return False
        elif op is _c.AT:
            continue
        elif op is _c.BRANCH:
            return any(_absorbs(state, branch, taken, flags) for branch in av[1])
        else:
            return False
    return False


def _sequences(items):
    """Every sequence of the parsed pattern: the pattern itself and the body of each group, alternative, repetition and
    lookaround, at any depth (with groups opened in place)"""
    flat = list(_flat(items))
    yield flat
    for op, av in flat:
        if op in _REPEATS:
            yield from _sequences(av[2])
        elif op is _c.BRANCH:
            for branch in av[1]:
                yield from _sequences(branch)
        elif op in (_c.ASSERT, _c.ASSERT_NOT):
            yield from _sequences(av[1])


def competing(regex, flags=0) -> bool:
    """Whether two unbounded repetitions of regex compete for one character (see the module docstring)"""
    if isinstance(regex, re.Pattern):
        regex, flags = regex.pattern, regex.flags
    parsed = _sre_parse.parse(regex, flags)
    state, flags = parsed.state, parsed.state.flags
    for sequence in _sequences(list(parsed)):
        for index, (op, av) in enumerate(sequence):
            if op in _REPEATS and av[1] == _c.MAXREPEAT:
                chars = _body_chars(state, av[2], flags)
                if chars and _absorbs(state, sequence[index + 1:], chars, flags):
                    return True
    return False
