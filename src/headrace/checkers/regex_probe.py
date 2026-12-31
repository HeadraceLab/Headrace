"""The custom regexes of forbidden_patterns: their one admission (admit_custom_patterns, called by the rules loader and
by ForbiddenPatternChecker given its section directly), the test for backtracking (the probe: each custom regex runs on
a few short lines made of its own characters in a limited child, through repository_regex's one exchange, and a regex
that backtracks too long is skipped; probe_custom_regexes), the record of what that test leaves out of a regex (the
parts it cannot read, which make a pattern "not tested", and the budgets it reaches, each said by untried_parts), and
the general line of the custom patterns in use (custom_patterns_line: a sentence of the result, whose facts are the
probe's). First split out of checkers/patterns.py, which re-exports the probe's names of that time; the names added
since (the record, the admission, the general line) are imported from here."""

import json
from typing import Dict, Iterable, List, Optional, Tuple

from .. import children


# ---------- custom regexes that cannot run away ----------
# Python's re has no timeout, and it holds the GIL while it matches, so a thread cannot stop a regex that backtracks
# for a very long time ((a+)+$ on a line of 30 a's and a b). Three things keep a custom pattern bounded:
# - a regex longer than MAX_CUSTOM_REGEX_CHARS is skipped (ConfigManager and ForbiddenPatternChecker);
# - a line is matched on its first MAX_CUSTOM_LINE_CHARS characters (_custom);
# - when the rules file is read, probe_custom_regexes runs each regex on a few short lines made of its own characters
#   (probe_inputs: runs of single characters, and for each repeated group a shortest match of what precedes it, a long
#   run of the group's characters and a tail that does not match; where a lookbehind or a lookahead stands before the
#   group, a line with the text it asks for before the run or after it; and probe_inputs_from_the_start: where the
#   group needs more than _PROBE_PREFIX_CHARS characters before it, a line that holds them all, tried once from its
#   start; a heuristic for the common backtracking shapes, not
#   a proof that a regex is fast) in a subprocess with the trial-parse subprocess's limits (parse_isolation._CHILD_LIMITS: its CPU
#   time is limited, so it ends even when this process is killed). A regex whose fastest of PROBE_RUNS runs on one
#   line exceeds PROBE_BUDGET_SECONDS, or that gives no answer within PROBE_PATTERN_SECONDS (the subprocess is killed
#   and a new one takes the remaining regexes), is skipped with a config warning; so is every regex not tested when
#   the probe reaches PROBE_TOTAL_SECONDS. The verdicts are kept for the process (_probe_verdicts), except "not tested
#   in time"; when no subprocess can be started, the regexes are kept untested. Nothing raises.
MAX_CUSTOM_REGEX_CHARS = 1000
MAX_CUSTOM_LINE_CHARS = 10_000
PROBE_LINE_CHARS = 256
PROBE_BUDGET_SECONDS = 0.005
PROBE_RUNS = 3
# The probe's children's limits are rows of the one table of child limits (children.LIMITS; line K8 L1)
PROBE_PATTERN_SECONDS = children.default("probe item time")
PROBE_STARTUP_SECONDS = children.default("probe start time")
PROBE_TOTAL_SECONDS = children.default("probe total time")
_PROBE_MAX_CHARACTERS = 6
_PROBE_TAILS = "\x00!#~"
_PROBE_CLASSES = {"d": "0", "w": "a", "s": " ", "D": "!", "W": "!", "S": "a"}
_PROBE_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "f": "\f", "v": "\v"}
_REGEX_META = set("^$*+?{}()|[].\\")
# The probe lines built from the parsed regex: at most this many repeated groups, and a prefix of at most this many
# characters before the run of a group's characters (prefix and run together are PROBE_LINE_CHARS long)
_PROBE_MAX_GROUPS = 8
_PROBE_PREFIX_CHARS = 64
_PROBE_MAX_DEPTH = 40
_PROBE_CATEGORIES = {"DIGIT": "0", "NOT_DIGIT": "!", "SPACE": " ", "NOT_SPACE": "a", "WORD": "a", "NOT_WORD": "!",
                     "LINEBREAK": "\n", "NOT_LINEBREAK": "a"}
_PROBE_CANDIDATES = "a0 !#~xZ_\x00"

# regex -> None (fine) or the reason it is skipped; only definitive verdicts are kept
_probe_verdicts: Dict[str, Optional[str]] = {}

# Run in the probe subprocess after the limits: one JSON line on stdin ({"budget", "runs", "items": [[regex,
# [lines]], ...]}), "ready" first, then one line per regex: the fastest time of the first line over the budget, or null.
# A line is a text, searched, or [text, position], tried once from the position (match): then the answer is
# [the time, the length of the text]
_PROBE_SCRIPT = r"""
import json, re, time
sys.stdout.write("ready\n")
sys.stdout.flush()
request = json.loads(sys.stdin.readline())
budget, runs = float(request["budget"]), int(request["runs"])
for regex, lines in request["items"]:
    slow = None
    try:
        compiled = re.compile(regex)
    except Exception:
        lines = []
    for text in lines:
        at = None
        if not isinstance(text, str):
            text, at = text
        best = None
        for _ in range(runs):
            started = time.perf_counter()
            if at is None:
                compiled.search(text)
            else:
                compiled.match(text, at)
            took = time.perf_counter() - started
            best = took if best is None else min(best, took)
            if best <= budget:
                break
        if best is not None and best > budget:
            slow = best if at is None else [best, len(text)]
            break
    sys.stdout.write(json.dumps(slow) + "\n")
    sys.stdout.flush()
"""


def probe_inputs(regex: str) -> List[str]:
    """The probe lines of a regex that are searched (see _lines; built once, within the regex's budget, _built)"""
    return [line for line in _built(regex)[0] if isinstance(line, str)]


def probe_inputs_from_the_start(regex: str) -> List[Tuple[str, int]]:
    """The probe lines of a regex that are tried once from a position (the text, the position): one for each repeated
    group that needs more than _PROBE_PREFIX_CHARS characters before it (see _reach_lines); none for a regex that
    cannot be parsed"""
    return [line for line in _built(regex)[0] if not isinstance(line, str)]


def _sre_parser():
    try:
        from re import _parser  # Python 3.11 and later
    except ImportError:
        import sre_parse as _parser
    return _parser


def _op(node) -> str:
    return getattr(node[0], "name", str(node[0]))


def _set_contains(items, char: str) -> bool:
    """Whether a parsed character set ([...] without its NEGATE) holds char"""
    code = ord(char)
    for item in items:
        op, value = _op(item), item[1]
        if op == "LITERAL" and value == code:
            return True
        if op == "RANGE" and value[0] <= code <= value[1]:
            return True
        if op == "CATEGORY":
            name = getattr(value, "name", str(value)).replace("CATEGORY_", "")
            plain = name.replace("NOT_", "")
            test = {"DIGIT": str.isdigit, "SPACE": str.isspace, "WORD": lambda c: c.isalnum() or c == "_",
                    "LINEBREAK": lambda c: c == "\n"}.get(plain)
            if test is not None and bool(test(char)) != name.startswith("NOT_"):
                return True
    return False


def _set_char(items) -> Optional[str]:
    """A character a parsed character set matches"""
    negate = any(_op(item) == "NEGATE" for item in items)
    rest = [item for item in items if _op(item) != "NEGATE"]
    if not negate:
        for item in rest:
            op, value = _op(item), item[1]
            if op == "LITERAL":
                return chr(value)
            if op == "RANGE":
                return chr(value[0])
            if op == "CATEGORY":
                return _PROBE_CATEGORIES.get(getattr(value, "name", str(value)).replace("CATEGORY_", ""))
    return next((c for c in _PROBE_CANDIDATES if _set_contains(rest, c) != negate), None)


def _atom_char(node) -> Optional[str]:
    op, value = _op(node), node[1]
    if op == "LITERAL":
        return chr(value)
    if op == "NOT_LITERAL":
        return "a" if value != ord("a") else "b"
    if op == "ANY":
        return "a"
    if op == "IN":
        return _set_char(value)
    return None


# ---------- the record of what the probe lines of one regex leave out (the look of 2026-12-18, F2, F11, F12; the
# lead's order w72, point 4, and his ruling (c) of that day) ----------

# The parts the test cannot read: never looked at, so a regex that holds one is "not tested" (the general line says
# so; custom_patterns_line). Each is recorded where the walk meets it
UNREAD_KIND = "a part of a kind the test does not know ({})"
UNREAD_SET = "a character set the test finds no character for"
UNREAD_REFERENCE = ("a reference to a group (a back-reference or a conditional) before or around a repeated group (the "
                    "test writes no text for what the group captured)")
UNREAD_LOOKBEHIND = "a repetition inside a lookbehind (the test writes no line into one)"
UNREAD_PARSE = "the regex as the parser reads it (it raised while the test walked it)"

# The cuts: a part read and tried up to a stated bound, each said pattern by pattern by a sentence of untried_parts
CUT_GROUPS, CUT_CHARACTERS, CUT_DEPTH, CUT_LOOKAHEAD, CUT_LINES = "groups", "characters", "depth", "lookahead", "lines"

# The lines of one regex hold at most PROBE_LINE_CHARS characters for each of _PROBE_BASE_LINES lines (about the most
# the lines of single characters and of _PROBE_MAX_GROUPS groups make) and for each character of the regex: a bound
# that grows with the regex (one regex of 98 characters asked for 457,077 characters of lines, the look's F12)
_PROBE_BASE_LINES = 72
# The records kept for the process (regex -> its record), so that the warnings of a load do not build the lines again;
# at most this many, cleared whole then
_RECORDS_LIMIT = 4096
_records: Dict[str, "_Record"] = {}


def probe_line_budget(regex: str) -> int:
    """The characters the probe lines of regex may hold together"""
    return PROBE_LINE_CHARS * (_PROBE_BASE_LINES + len(regex))


class _Record:
    """What the probe lines of one regex leave out, each recorded where it is made: unread, the parts the test cannot
    read (UNREAD_*), and cuts, the budgets reached (CUT_*: the kind and the facts its sentence says)"""

    def __init__(self) -> None:
        self.unread: List[str] = []
        self.cuts: Dict[str, Tuple] = {}
        self.repetitions = 0  # every repeated item the walk reached (none inside a lookbehind)

    def cannot_read(self, what: str) -> None:
        if what not in self.unread:
            self.unread.append(what)

    def cut(self, kind: str, *facts) -> None:
        self.cuts.setdefault(kind, facts)

    def take(self, other: "_Record") -> None:
        """What another record of the same walk found (the text before a group); a reference to a group there is a
        part the test cannot read only before a repeated group, which _repeated_groups decides"""
        for kind, facts in other.cuts.items():
            self.cut(kind, *facts)
        for what in other.unread:
            if what != UNREAD_REFERENCE:
                self.cannot_read(what)


_REPEATS = ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT")
_LOOKAROUNDS = ("ASSERT", "ASSERT_NOT")
# The kinds of node whose match depends on what a group captured (the parser's group references: a back-reference, a
# conditional on a group). One rule for all of them: the test writes no text a group captured, so a repeated group the
# regex reaches through such a node, after it or inside it, is a part the test cannot read (UNREAD_REFERENCE: recorded
# by _shortest where it meets the node, and by _repeated_groups for what the node holds)
_ON_A_CAPTURE = ("GROUPREF", "GROUPREF_EXISTS")
# Every kind of node the parser gives (Python 3.10 to 3.15) and what it holds: the subsequences of a node that holds
# some, or None for a leaf. A kind not in this table is a part the test cannot read (UNREAD_KIND), never passed over
_HOLDS = {
    "LITERAL": None, "NOT_LITERAL": None, "ANY": None, "IN": None, "AT": None, "GROUPREF": None,
    "SUBPATTERN": lambda value: [value[-1]], "ATOMIC_GROUP": lambda value: [value],
    "BRANCH": lambda value: list(value[1]),
    "GROUPREF_EXISTS": lambda value: [part for part in value[1:] if part is not None],
    "ASSERT": lambda value: [value[1]], "ASSERT_NOT": lambda value: [value[1]],
    "MAX_REPEAT": lambda value: [value[2]], "MIN_REPEAT": lambda value: [value[2]],
    "POSSESSIVE_REPEAT": lambda value: [value[2]],
}


def _inside(node, record: Optional[_Record] = None) -> List[list]:
    """The one walk of the parsed regex: the subsequences a node holds, for every kind of node (_HOLDS); a kind the
    table does not know holds nothing the test reads, and is recorded as a part it cannot read"""
    op = _op(node)
    if op not in _HOLDS:
        if record is not None:
            record.cannot_read(UNREAD_KIND.format(op))
        return []
    holds = _HOLDS[op]
    return [] if holds is None else [list(part) for part in holds(node[1])]


def _behind(node) -> bool:
    """Whether a node is a lookbehind"""
    return _op(node) in _LOOKAROUNDS and node[1][0] < 0


def _children(node, record: Optional[_Record] = None) -> List[list]:
    """The subsequences a match runs through: those of _inside, without what a lookaround holds"""
    return [] if _op(node) in _LOOKAROUNDS else _inside(node, record)


def _walked_into(node, record: Optional[_Record] = None) -> List[list]:
    """The subsequences the probe walks into when it collects the repetitions to build lines for: those of _children,
    and what a lookahead holds (the regex runs a repetition inside a lookahead when it reaches the lookahead, ledger row
    N-24). What a lookbehind holds is read by _repeated_groups, which records a repetition there as a part the test
    cannot read: no line is written into a lookbehind (its text has to stand before the position)"""
    if _op(node) in _LOOKAROUNDS and not _behind(node):
        return _inside(node, record)
    return _children(node, record)


def _holds_repetition(items, depth: int = 0) -> bool:
    """Whether a parsed sequence holds an item repeated more than once, at any depth"""
    for node in items:
        if depth > _PROBE_MAX_DEPTH:
            return True
        if _op(node) in _REPEATS and node[1][1] > 1:
            return True
        if any(_holds_repetition(part, depth + 1) for part in _inside(node)):
            return True
    return False


def _shortest(items, depth: int = 0, limit: int = _PROBE_PREFIX_CHARS, behind: bool = False, before: str = "",
              record: Optional[_Record] = None) -> str:
    """A shortest text a parsed sequence matches (approximate: lookaheads match nothing), cut to limit
    (_PROBE_PREFIX_CHARS). With behind, a lookbehind gives the shortest text it asks for, unless the text so far
    (before, the end of the text that stands before the sequence, and what the sequence gave) already ends with it;
    only the last _PROBE_PREFIX_CHARS characters are compared (_end), so a long text is not joined again at every
    group. A node that depends on what a group captured (_ON_A_CAPTURE: a back-reference gives no text, a conditional
    the text of its no-branch), a set with no character found and a node of a kind the walk does not know are recorded
    (record) as parts the test cannot read; a walk deeper than _PROBE_MAX_DEPTH is a cut"""
    text = ""
    for node in items:
        if len(text) >= limit:
            break
        if depth > _PROBE_MAX_DEPTH:
            if record is not None:
                record.cut(CUT_DEPTH)
            break
        op = _op(node)
        if op in _ON_A_CAPTURE and record is not None:
            record.cannot_read(UNREAD_REFERENCE)
        char = _atom_char(node)
        if char is not None:
            text += char
        elif op in _REPEATS:
            low = min(node[1][0], limit)
            if low:
                part = _shortest(node[1][2], depth + 1, limit, behind, _end(before, text, behind), record)
                text += (part * min(low, limit // len(part) + 1))[:limit] if part else ""
        elif op in ("SUBPATTERN", "ATOMIC_GROUP"):
            text += _shortest(_children(node)[0], depth + 1, limit, behind, _end(before, text, behind), record)
        elif op == "BRANCH":
            ends = _end(before, text, behind)
            text += min((_shortest(alt, depth + 1, limit, behind, ends, record) for alt in _children(node)),
                        key=len, default="")
        elif op == "GROUPREF_EXISTS":
            parts = _children(node)
            text += _shortest(parts[-1], depth + 1, limit, behind, _end(before, text, behind), record) \
                if len(parts) > 1 else ""
        elif behind and op == "ASSERT" and node[1][0] < 0:
            asked = _shortest(list(node[1][1]), depth + 1, limit, record=record)
            text += "" if _end(before, text, behind).endswith(asked) else asked
        elif record is not None:
            if op == "IN":
                record.cannot_read(UNREAD_SET)
            else:
                _inside(node, record)  # a kind the table does not know is recorded there
    return text[:limit]


def _end(before: str, text: str, wanted: bool = True) -> str:
    """The last _PROBE_PREFIX_CHARS characters of before followed by text (what a lookbehind's text is compared
    with), without joining the two whole; nothing when not wanted (no lookbehind is read)"""
    if not wanted:
        return ""
    return (before[-_PROBE_PREFIX_CHARS:] + text[-_PROBE_PREFIX_CHARS:])[-_PROBE_PREFIX_CHARS:]


def _asked_ahead(items, depth: int = 0, record: Optional[_Record] = None) -> str:
    """The shortest texts the lookaheads of a parsed sequence ask for, one after another (those inside its groups and
    repetitions too), to one character past _PROBE_PREFIX_CHARS, so that the caller sees that the text was longer
    than the line can carry (a cut, CUT_LOOKAHEAD)"""
    most = _PROBE_PREFIX_CHARS + 1
    text = ""
    for node in items:
        if len(text) >= most:
            break
        if depth > _PROBE_MAX_DEPTH:
            if record is not None:
                record.cut(CUT_DEPTH)
            break
        if _op(node) == "ASSERT" and node[1][0] > 0:
            text += _shortest(list(node[1][1]), depth + 1, most, record=record)
        for child in _children(node, record):
            text += _asked_ahead(child, depth + 1, record)
    return text[:most]


def _chars(items, found: List[str], depth: int = 0, most: int = _PROBE_MAX_CHARACTERS,
           record: Optional[_Record] = None) -> List[str]:
    """The characters a parsed sequence can match (one per atom, in order, at most most: _PROBE_MAX_CHARACTERS); a
    set with no character found is recorded as a part the test cannot read, a walk past _PROBE_MAX_DEPTH as a cut"""
    for node in items:
        if len(found) >= most:
            break
        if depth > _PROBE_MAX_DEPTH:
            if record is not None:
                record.cut(CUT_DEPTH)
            break
        char = _atom_char(node)
        if char is not None:
            if char not in found:
                found.append(char)
        elif _op(node) == "IN" and record is not None:
            record.cannot_read(UNREAD_SET)
        else:
            for child in _children(node, record):
                _chars(child, found, depth + 1, most, record)
    return found


def _repeated_groups(items, prefix: str, out: List[Tuple[str, list]], depth: int = 0,
                     record: Optional[_Record] = None, blind: bool = False) -> None:
    """(shortest match of what precedes it, its parsed sequence) for each item repeated more than once, outermost
    first, the first _PROBE_MAX_GROUPS of them; those inside a lookahead too (_walked_into), after a shortest match of
    what precedes the lookahead. With a record, the walk goes on past the budget and counts every repetition
    (record.repetitions), records a walk past _PROBE_MAX_DEPTH as a cut, a repetition inside a lookbehind and a group
    reached through a node that depends on what a group captured (_ON_A_CAPTURE, after it or inside it; blind: its
    text before is not written) as parts the test cannot read"""
    for index, node in enumerate(items):
        if depth > _PROBE_MAX_DEPTH:
            if record is not None:
                record.cut(CUT_DEPTH)
            return
        if len(out) >= _PROBE_MAX_GROUPS and record is None:
            return
        op = _op(node)
        repeated = op in _REPEATS and node[1][1] > 1
        if _behind(node):
            if record is not None and _holds_repetition(node[1][1], depth + 1):
                record.cannot_read(UNREAD_LOOKBEHIND)
            continue
        children = _walked_into(node, record)
        if not repeated and not children:
            continue
        before, seen = prefix, _Record()
        if len(out) < _PROBE_MAX_GROUPS:
            before = (prefix + _shortest(items[:index], depth + 1, record=seen))[:_PROBE_PREFIX_CHARS]
            if record is not None:
                record.take(seen)
        behind_a_reference = blind or UNREAD_REFERENCE in seen.unread
        if repeated:
            if record is not None:
                record.repetitions += 1
                if behind_a_reference:
                    record.cannot_read(UNREAD_REFERENCE)
            if len(out) < _PROBE_MAX_GROUPS:
                out.append((before, list(node[1][2])))
        for child in children:
            _repeated_groups(child, before, out, depth + 1, record, behind_a_reference or op in _ON_A_CAPTURE)


def _reached_groups(items, reach: str, ahead: str, out: List[Tuple[str, str]], depth: int = 0,
                    record: Optional[_Record] = None, cut: bool = False) -> None:
    """(the whole text that stands before it, the text its lookaheads ask for after it) for each item repeated more
    than once, the same items in the same order as _repeated_groups gives them: the text before is a shortest match
    of what precedes the item, whole (to the MAX_CUSTOM_LINE_CHARS a line is matched on, not cut to a prefix's
    _PROBE_PREFIX_CHARS; a group behind more than that is never reached by a check either), with the shortest text of
    each lookbehind on the way (_shortest, behind); the text after is that of the lookaheads on the way (_asked_ahead),
    cut to _PROBE_PREFIX_CHARS: a repeated item whose lookaheads ask for more is recorded as a cut (CUT_LOOKAHEAD). The
    texts are built only for an item that is repeated or holds other items (a regex is mostly single characters, which
    need none)"""
    for index, node in enumerate(items):
        if len(out) >= _PROBE_MAX_GROUPS or depth > _PROBE_MAX_DEPTH:
            return
        if _behind(node):
            continue  # as _repeated_groups walks: no line goes into a lookbehind
        repeated = _op(node) in _REPEATS and node[1][1] > 1
        children = _walked_into(node)
        if not repeated and not children:
            continue
        before = (reach + _shortest(items[:index], depth + 1, MAX_CUSTOM_LINE_CHARS, True,
                                    reach[-_PROBE_PREFIX_CHARS:]))[:MAX_CUSTOM_LINE_CHARS]
        after = ahead + _asked_ahead(items[:index], depth + 1, record)
        longer = cut or len(after) > _PROBE_PREFIX_CHARS
        after = after[:_PROBE_PREFIX_CHARS]
        if repeated:
            if longer and record is not None:
                record.cut(CUT_LOOKAHEAD)
            out.append((before, after))
        for child in children:
            _reached_groups(child, before, after, out, depth + 1, record, longer)


def _leading_lookbehind(items) -> int:
    """The length of the text the lookbehinds at the very start of a parsed regex ask for: the regex's own match
    begins after it"""
    asked = ""
    for node in items:
        if _op(node) == "ASSERT" and node[1][0] < 0:
            found = _shortest(list(node[1][1]))
            asked += "" if asked.endswith(found) else found
        elif _op(node) not in ("ASSERT", "ASSERT_NOT", "AT"):
            break
    return len(asked)


def _group_chars(body: list, record: _Record) -> List[str]:
    """The characters of a repeated group the lines try: at most _PROBE_MAX_CHARACTERS; a group that names more is a
    cut (CUT_CHARACTERS)"""
    chars = _chars(body, [], 0, _PROBE_MAX_CHARACTERS + 1, record)
    if len(chars) > _PROBE_MAX_CHARACTERS:
        record.cut(CUT_CHARACTERS)
    return chars[:_PROBE_MAX_CHARACTERS]


def _runs(chars: List[str], size: int) -> List[str]:
    """A run of size characters of each character, and of all of them in turn"""
    runs = [char * size for char in chars]
    if len(chars) > 1:
        runs.append(("".join(chars) * (size // len(chars) + 1))[:size])
    return runs


def _character_lines(regex: str):
    """The lines of single characters: for each of the first few characters the regex can match literally (escapes
    such as \\d and \\w stand for a character of their class, . for a letter), that character repeated
    PROBE_LINE_CHARS times, alone and followed by a character it does not have; and the same for all of them in turn"""
    found: List[str] = []
    i, in_class = 0, False
    while i < len(regex) and len(found) < _PROBE_MAX_CHARACTERS:
        char, picked = regex[i], None
        if char == "\\" and i + 1 < len(regex):
            i += 1
            escaped = regex[i]
            picked = _PROBE_CLASSES.get(escaped) or _PROBE_ESCAPES.get(escaped)
            if picked is None and not escaped.isalnum():
                picked = escaped
        elif in_class:
            if char == "]":
                in_class = False
            elif char not in "^-":
                picked = char
        elif char == "[":
            in_class = True
        elif char == ".":
            picked = "a"
        elif char not in _REGEX_META:
            picked = char
        if picked is not None and picked not in found:
            found.append(picked)
        i += 1
    if not found:
        found = ["a"]
    tail = next((char for char in _PROBE_TAILS if char not in found), "\x00")
    together = "".join(found) * (PROBE_LINE_CHARS // len(found))
    for run in [char * PROBE_LINE_CHARS for char in found] + ([together] if len(found) > 1 else []):
        yield run
        yield run + tail


def _lines(regex: str, record: _Record):
    """Every probe line of a regex, in order, made one at a time (_built takes them within the regex's budget): the
    lines of single characters (_character_lines); then, from the parsed regex, for each repeated group (the first
    _PROBE_MAX_GROUPS, _repeated_groups) a shortest match of what precedes it, a run of the group's characters (each
    alone, and all in turn) up to PROBE_LINE_CHARS, then a character that does not match; then the lines of what
    stands before a group that those lines do not carry (_reach_lines: searched ones, then the ones tried once from a
    position, as (text, position)). A line is text, searched, or (text, position), tried once from the position"""
    yield from _character_lines(regex)
    items = list(_sre_parser().parse(regex))
    groups: List[Tuple[str, list]] = []
    _repeated_groups(items, "", groups, 0, record)
    if record.repetitions > len(groups):
        record.cut(CUT_GROUPS, len(groups), record.repetitions)
    every = _chars(items, [], 0, _PROBE_MAX_CHARACTERS, record)
    group_chars = [_group_chars(body, record) for _, body in groups]
    for (prefix, _body), chars in zip(groups, group_chars):
        if chars:
            tail = next((c for c in _PROBE_TAILS if c not in every and c not in chars), "\x00")
            for run in _runs(chars, PROBE_LINE_CHARS - len(prefix)):
                yield prefix + run + tail
    yield from _reach_lines(items, groups, group_chars, every, record)


def _reach_lines(items, groups, group_chars, every, record: _Record):
    """The probe lines that carry what stands before a repeated group and the lines of the groups do not (the lead's
    ruling of 2026-12-17 on ledger row N-16: a group behind a lookbehind, behind a lookahead that asks for text
    further on, or behind more than _PROBE_PREFIX_CHARS characters was never entered by a probe line): searched lines
    first, then lines tried once from a position.

    For each repeated group whose whole text before it (_reached_groups) differs from the prefix of its line of
    today, or whose lookaheads ask for a text: that text before, a run of the group's characters (each alone, and all
    in turn), a character that does not match, then the lookaheads' text; and a second line with the lookaheads' text
    right after the run. While the text before is at most _PROBE_PREFIX_CHARS long, the line is as long as every
    probe line and is searched. A longer one is written whole, with a run of PROBE_LINE_CHARS - _PROBE_PREFIX_CHARS
    characters as far as the MAX_CUSTOM_LINE_CHARS of a matched line leave room, and is tried once from where the
    regex's own match begins (match, not search: a search reads a long prefix again from every start, and an honest
    pattern would be skipped for the length of its prefix); a group that no run can follow within a matched line
    gets no line (no check reaches it either). Every line is text the regex as written can meet, so a regex skipped
    for one of them did take that long on it"""
    reached: List[Tuple[str, str]] = []
    _reached_groups(items, "", "", reached, 0, record)
    start = _leading_lookbehind(items)
    once: List[Tuple[str, int]] = []
    for (prefix, _body), (reach, ahead), chars in zip(groups, reached, group_chars):
        if not chars or (reach == prefix and not ahead):
            continue  # nothing stands before the group that its line of today does not carry
        tail = next((c for c in _PROBE_TAILS if c not in every and c not in chars), "\x00")
        whole = len(reach) > _PROBE_PREFIX_CHARS
        size = min(PROBE_LINE_CHARS - _PROBE_PREFIX_CHARS, MAX_CUSTOM_LINE_CHARS - len(reach) - len(tail)) if whole \
            else PROBE_LINE_CHARS - len(reach) - len(ahead)
        if size < 1:
            continue
        for run in _runs(chars, size):
            for line in [reach + run + tail + ahead] + ([reach + run + ahead] if ahead else []):
                if whole:
                    once.append((line[:MAX_CUSTOM_LINE_CHARS], start))  # tried after the searched lines
                else:
                    yield line
    yield from once


def _built(regex: str) -> Tuple[List, _Record]:
    """The probe lines of a regex (_lines), each once, taken in order while they fit its budget (probe_line_budget: a
    line that does not fit ends the lines, a cut, CUT_LINES), and the record of what they leave out, kept for the
    process (_records). Built in this one place: the probe builds them once for every child it starts. A regex the
    parser cannot walk keeps the lines made before, and its record says so (UNREAD_PARSE). Nothing raises"""
    record, lines, seen, used = _Record(), [], set(), 0
    budget = probe_line_budget(regex)
    made = _lines(regex, record)
    try:
        for line in made:
            if line in seen:
                continue
            text = line if isinstance(line, str) else line[0]
            if used + len(text) > budget:
                record.cut(CUT_LINES, len(lines), budget)
                break
            seen.add(line)
            lines.append(line)
            used += len(text)
    except Exception:  # RecursionError and the parser's errors included: the lines made before still probe the regex
        record.cannot_read(UNREAD_PARSE)
    finally:
        made.close()
    if len(_records) >= _RECORDS_LIMIT:
        _records.clear()
    _records[regex] = record
    return lines, record


def _record_of(regex: str) -> _Record:
    """The record of a regex's probe lines: kept for the process, or made now"""
    return _records[regex] if regex in _records else _built(regex)[1]


def unread_parts(regex: str) -> List[str]:
    """The parts of a regex the test for backtracking cannot read (the UNREAD_* the walk recorded): a regex that holds
    one is not tested, whatever the probe said (tested_for_backtracking); [] for a regex it reads whole"""
    return list(_record_of(regex).unread)


def tested_for_backtracking(regex: str) -> bool:
    """Whether the probe of this process tried regex and let it pass (a verdict kept for the process, whichever load
    made it), and the test reads every part of it (unread_parts); False for a regex it has not tried (no separate
    process could be started for it) and for one with a part it cannot read"""
    return regex in _probe_verdicts and _probe_verdicts[regex] is None and not unread_parts(regex)


# The general line of the custom patterns in use (ledger row N-23; the designer's answer 3 of 2026-12-17, reading
# (a): "N custom patterns passed the test for backtracking; they run without a time limit", with the pointer to the
# guide's item that names the kinds the test does not see; the lead's rulings of 2026-12-18: the patterns not tested
# because no separate process could be started are said in a sentence of their own, and both counts in one sentence
# when both kinds are in use, so that a check gives one line). Until the custom patterns run with a time limit
CUSTOM_LINE_POINTER = "(see the list of parts known not to be linear in docs/GUIDE.md's Known limitations)"


def custom_patterns_line(passed: int, untested: int, unreadable: int = 0) -> Optional[str]:
    """The one line of a check whose rules hold passed custom patterns in use that the probe let pass, untested ones
    it could not try (no separate process), and unreadable ones the test cannot read whole (unread_parts; the lead's
    ruling (c) of 2026-12-18: such a pattern is not tested, and the line says why); the causes of the patterns not
    tested in one parenthesis; None when there is none in use"""
    from ..visible import count_noun, noun_for, verb_for
    not_tested = untested + unreadable
    total = passed + not_tested
    if total == 0:
        return None
    runs = f"{noun_for(total, 'it', 'they')} {verb_for(total, 'runs', 'run')}"
    causes = (["no separate process could be started"] if untested else []) + \
        ([f"the test cannot read every part of {noun_for(unreadable, 'it', 'them')}"] if unreadable else [])
    why = f"({'; '.join(causes)})"
    if not not_tested:
        said = f"{count_noun(passed, 'custom pattern', plural='custom patterns')} passed the test for backtracking"
    elif not passed:
        said = (f"{count_noun(not_tested, 'custom pattern', 'was', plural='custom patterns')} not tested for "
                f"backtracking {why}")
    else:  # both counts in one sentence, as the lead ruled it word for word
        said = (f"{count_noun(passed, 'custom pattern', plural='custom patterns')} passed the test for backtracking "
                f"and {not_tested} {verb_for(not_tested, 'was')} not tested {why}")
    return f"forbidden_patterns.custom: {said}; {runs} without a time limit {CUSTOM_LINE_POINTER}"


# How the sentences of untried_parts end (config_lint_problems reads a loader's message that ends so as a warning:
# the regex is in use)
UNTRIED_TAIL = "was not tried, and the regex runs without a time limit"


def untried_parts(regex: str) -> List[str]:
    """What the probe's budgets left untried in a regex, one sentence for each budget its lines reached, read from the
    record made where each cut is made (_built; the lead's ruling of 2026-12-17 on the designer's condition "a pattern
    dropped, a budget reached or a file not used must be named in the result", and his order w72, point 4): the
    probe builds its group lines for the first _PROBE_MAX_GROUPS repetitions it meets, no deeper than
    _PROBE_MAX_DEPTH, tries _PROBE_MAX_CHARACTERS of the characters of each, writes _PROBE_PREFIX_CHARS characters of
    what a lookahead asks for, and builds lines within the regex's budget of characters (probe_line_budget). A regex
    past a budget stays in use: the caller names it with the sentence. [] for a regex within the budgets, and for one
    that cannot be parsed (it is refused elsewhere)"""
    cuts = _record_of(regex).cuts
    said = []  # each sentence written whole, as CONFIG.md quotes it, and ending with UNTRIED_TAIL
    if CUT_GROUPS in cuts:
        built, every = cuts[CUT_GROUPS]
        said.append(f"the test for backtracking built its lines for {built} of the {every} repetitions of this "
                    "regex (+, *, or a bound above 1); a text that is slow only in another of them was not tried, "
                    "and the regex runs without a time limit")
    if CUT_CHARACTERS in cuts:
        said.append(f"the test for backtracking tried {_PROBE_MAX_CHARACTERS} of the characters of a repeated group "
                    "of this regex that names more; a text that is slow only on another of them was not tried, and "
                    "the regex runs without a time limit")
    if CUT_DEPTH in cuts:
        said.append(f"the test for backtracking read this regex to a depth of {_PROBE_MAX_DEPTH} groups; a text that "
                    "is slow only in a part nested deeper was not tried, and the regex runs without a time limit")
    if CUT_LOOKAHEAD in cuts:
        said.append(f"the test for backtracking wrote {_PROBE_PREFIX_CHARS} characters of a longer text that a "
                    "lookahead of this regex asks for; a text that is slow only with the whole of it was not tried, "
                    "and the regex runs without a time limit")
    if CUT_LINES in cuts:
        built, budget = cuts[CUT_LINES]
        said.append(f"the test for backtracking built {built} of its lines for this regex within their budget of "
                    f"{budget:,} characters; a text that is slow only on a line it did not build was not tried, and "
                    "the regex runs without a time limit")
    return said


def _slow_reason(took: float, chars: int = PROBE_LINE_CHARS) -> str:
    """Why a regex over the budget on a line of chars characters is skipped"""
    return (f"regex backtracks too much (it took {took * 1000:.0f} ms, more than {PROBE_BUDGET_SECONDS * 1000:g} ms, "
            f"on a test line of {chars} characters made of its own characters)")


def _timed_out_reason(longest: int = PROBE_LINE_CHARS) -> str:
    """Why a regex that gave no answer in its time is skipped; longest is its longest test line, said when a line
    tried from its start is longer than the others (which line did not finish is not known)"""
    line = f"a test line of {PROBE_LINE_CHARS} characters" if longest <= PROBE_LINE_CHARS + 1 else \
        f"a test line of at most {longest} characters"
    return (f"regex backtracks too much (it did not finish within {PROBE_PATTERN_SECONDS:g} seconds on {line} made of "
            "its own characters)")


def _untested_reason() -> str:
    return f"regex could not be tested for backtracking within {PROBE_TOTAL_SECONDS:g} seconds"


def _ended_reason() -> str:
    """Why a regex left when the probe's child ended is skipped (nothing is said of the regex it was on, nor kept)"""
    return "regex could not be tested for backtracking (its test process ended before it answered)"


def _no_answer_reason() -> str:
    """Why a regex whose answer from the probe's child is no answer is skipped (not kept: it says nothing of the
    regex)"""
    return "regex could not be tested for backtracking (its test process gave no answer it could read)"


def _is_verdict(value) -> bool:
    """Whether a value read from the probe's child is a verdict its script writes: null, the time of a line over the
    budget, or [that time, the length of a line tried from its start]"""
    def number(part) -> bool:
        return isinstance(part, (int, float)) and not isinstance(part, bool)
    return value is None or number(value) or (isinstance(value, list) and len(value) == 2 and number(value[0])
                                              and isinstance(value[1], int) and not isinstance(value[1], bool))


# The one admission of a custom pattern (the first look's F5, the lead's order w72 point 5, ledger row N-32): the
# loader (config_normalize) and ForbiddenPatternChecker given its section directly both call admit_custom_patterns,
# so "may this custom pattern run?" is decided here once. Its kinds of their own (the others are repository_regex's)
TOO_LONG = "too long"
MATCHES_EMPTY = "matches empty"


def _refusal(regex: str):
    """(the compiled regex, None), or (None, why a custom regex is refused before the probe, a Reason of
    repository_regex): over MAX_CUSTOM_REGEX_CHARS, not compiled or a nested repetition (admitted_regex), a match of
    an empty line"""
    from ..repository_regex import Reason, admitted_regex
    if len(regex) > MAX_CUSTOM_REGEX_CHARS:
        return None, Reason(TOO_LONG, "regex is longer than the cap")
    compiled, why = admitted_regex(regex)
    if compiled is None:
        return None, why
    if compiled.search("") is not None:
        return None, Reason(MATCHES_EMPTY, "regex matches an empty line")
    return compiled, None


def _refused_problem(why) -> str:
    """What is wrong with a custom regex refused before the probe, as a refusal of its rules file says it beside the
    value (config_keys.wrong's problem), by the kind of its reason"""
    from ..repository_regex import NESTED, NOT_COMPILED
    if why.kind == TOO_LONG:
        return "which is longer than 1,000 characters"
    if why.kind == NOT_COMPILED:
        return f"which cannot be compiled ({why.detail})"
    if why.kind == NESTED:
        return ("which nests a repetition inside a repetition, so it backtracks too much; rewrite it so that each "
                "repetition of the group starts with a character the repetition before it cannot take, as in "
                "\\w+(\\.\\w+)* for (\\w+\\.?)+, or without the outer repetition, as in a+$ for (a+)+$")
    return "which matches an empty line, so it would match every line"


def _refused_sentence(name: str, why) -> str:
    """The sentence of a custom regex refused before the probe, by the kind of its reason, each written whole: the
    documents quote them (tests/test_doc_quotes_match_source.py)"""
    from ..repository_regex import NESTED, NOT_COMPILED
    if why.kind == TOO_LONG:  # MAX_CUSTOM_REGEX_CHARS, with its comma: the documents quote this warning
        return f"forbidden_patterns.custom item '{name}': regex is longer than 1,000 characters, skipped"
    if why.kind == NOT_COMPILED:
        return f"forbidden_patterns.custom item '{name}': regex cannot be compiled ({why.detail}), skipped"
    if why.kind == NESTED:
        return (f"forbidden_patterns.custom item '{name}': regex backtracks too much (it nests a repetition inside a "
                "repetition), skipped; rewrite it so that each repetition of the group starts with a character the "
                "repetition before it cannot take, as in \\w+(\\.\\w+)* for (\\w+\\.?)+, or without the outer "
                "repetition, as in a+$ for (a+)+$")
    return (f"forbidden_patterns.custom item '{name}': regex matches an empty line, so it would match every line, "
            "skipped")


def admit_custom_patterns(items: List[Tuple], say) -> List[Tuple[str, "object", object]]:
    """The one admission of custom patterns: for each (id, regex, what the caller keeps with it[, the item's place in
    the file, for the key and place a refusal hands beside its words: config_keys.wrong]), in order, the
    refusals before the probe (_refusal), then the probe of the rest together (probe_custom_regexes; a regex it skips
    is refused), then, for each one kept, a sentence for each budget the test reached (untried_parts: it stays in
    use). Every refusal and every budget is said through say(message), in the words the documents quote
    ("forbidden_patterns.custom item '<id>': <why>, skipped"); the loader says it as a warning of the rules file, the
    class writes it to the log. Returns (id, the compiled regex, what the caller keeps) of the patterns in use"""
    from ..config_keys import wrong  # a refused regex is a wrong value, its key and place handed beside the words
    readable = []
    for name, regex, kept, *place in items:
        at = (*place[0], "regex") if place else None
        compiled, why = _refusal(regex)
        if compiled is None:
            say(wrong(_refused_sentence(name, why), "forbidden_patterns.custom[].regex", regex, at,
                      problem=_refused_problem(why)))
        else:
            readable.append((name, regex, compiled, kept, at))
    slow, failed = _probed(regex for _, regex, _, _, _ in readable)
    if failed is not None:  # the loader's verdict (rules check's error), the class's log line
        from ..log import said_as
        say(said_as(failed, "error"))
    admitted = []
    for name, regex, compiled, kept, at in readable:
        if regex in slow:
            # the probe's verdict is a measurement in time on this machine, not a reading of the file: a skip, said
            # as before, never a refusal (a refusal would make the gate depend on the machine's load; for the lead)
            say(f"forbidden_patterns.custom item '{name}': {slow[regex]}, skipped")
            continue
        for untried in untried_parts(regex):
            from ..log import said_as  # it stays in use: a warning of rules check
            say(said_as(f"forbidden_patterns.custom item '{name}': {untried}", "warning"))
        admitted.append((name, compiled, kept))
    return admitted


def probe_custom_regexes(regexes: Iterable[str]) -> Dict[str, str]:
    """{regex: why it is skipped} for the regexes that backtrack too much on their probe lines, or that could not be
    tested in time (see the comment above); every other regex is fine. Never raises: a failure of the probe as a whole
    leaves every regex untested, and the admission says it (_probed, admit_custom_patterns)"""
    return _probed(regexes)[0]


def _probed(regexes: Iterable[str]) -> Tuple[Dict[str, str], Optional[str]]:
    """(probe_custom_regexes's answer, the words of the probe's failure as a whole or None): the failure is said by
    the one admission through its say, so that the loader makes it a verdict of the rules file, as every other thing
    it says of a custom pattern (finding k1a1-13: written to the log alone it fell out of rules check)"""
    try:
        return _probe(list(dict.fromkeys(regexes))), None
    except Exception as error:  # the probe must not stop the rules file from loading
        return {}, f"the custom pattern probe failed, the patterns are used untested: {type(error).__name__}: {error}"


def _probe(regexes: List[str]) -> Dict[str, str]:
    """The probe's exchange with its limited children (repository_regex.ask_limited_children, the one exchange): one
    answer per regex, each within PROBE_PATTERN_SECONDS (a regex that gives none is skipped and its verdict kept), all
    within PROBE_TOTAL_SECONDS (the regexes left are skipped as not tested in time, not kept); a child that ends says
    nothing of the regex it was on (the regexes left are skipped as not tested, not kept); a line that is no answer
    (read_answer, the R side's reading) skips its regex, not kept, and a new child takes the rest; where no subprocess
    can be started, the regexes left are used untested"""
    from collections import deque
    from ..repository_regex import NOT_AN_ANSWER, ask_limited_children, read_answer

    waiting = [regex for regex in regexes if regex not in _probe_verdicts]
    built = {regex: _built(regex)[0] for regex in waiting}  # once, for every child the exchange starts
    lines = {regex: [line if isinstance(line, str) else list(line) for line in found] for regex, found in built.items()}
    longest = {regex: max(len(line[0]) for line in found if not isinstance(line, str))
               for regex, found in built.items() if any(not isinstance(line, str) for line in found)}
    pending = deque(range(len(waiting)))
    unanswered: List[str] = []  # the regexes whose answer was no answer: skipped, not kept

    def request(left) -> str:
        return json.dumps({"budget": PROBE_BUDGET_SECONDS, "runs": PROBE_RUNS,
                           "items": [[waiting[k], lines[waiting[k]]] for k in left]}) + "\n"

    def answer(k: int, line: str) -> bool:
        took = read_answer(line, _is_verdict)
        if took is NOT_AN_ANSWER:  # as the R side reads it: the child is not trusted any more
            unanswered.append(waiting[k])
            return False
        if isinstance(took, list):  # a line tried from its start: [the time, the length of the line]
            _probe_verdicts[waiting[k]] = _slow_reason(float(took[0]), int(took[1]))
        else:
            _probe_verdicts[waiting[k]] = _slow_reason(float(took)) if took else None
        return True

    def timed_out(k: int) -> None:  # its own limit, not the total one: remembered
        _probe_verdicts[waiting[k]] = _timed_out_reason(longest.get(waiting[k], PROBE_LINE_CHARS))

    how = ask_limited_children(_PROBE_SCRIPT, pending, request, answer, timed_out, PROBE_PATTERN_SECONDS,
                               PROBE_TOTAL_SECONDS, PROBE_STARTUP_SECONDS, "headrace-pattern-probe")
    reasons = {regex: _probe_verdicts[regex] for regex in regexes if _probe_verdicts.get(regex)}
    reasons.update({regex: _no_answer_reason() for regex in unanswered})
    left = [waiting[k] for k in pending]
    if how.ended:
        reasons.update({regex: _ended_reason() for regex in left})
    elif how.out_of_time:
        reasons.update({regex: _untested_reason() for regex in left})
    # Left over because no subprocess ran: used untested
    return reasons
