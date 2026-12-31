"""
Repository regex - the one place where a regular expression the repository writes is admitted and run

Python's re has no time limit and holds the GIL while it matches, so a regex the repository writes is never run in
this process without one of two bounds:

- matched in a limited child (search_written): the regexes of an R package's .Rbuildignore and the exportPattern
  directives of its NAMESPACE, whose subjects (the package's paths, the names its R files define) are known when the
  model is built, go to one child interpreter per batch, with the limits of the trial-parse subprocess
  (parse_isolation._CHILD_LIMITS); a regex that gives no
  answer within PATTERN_SECONDS, or that is not reached before TOTAL_SECONDS (a child that is late to start takes
  that time too), is not used, and the caller names it in a warning; what a child said of a subject is kept for the
  process (_known);
- admitted (admitted_regex): where no child can be started, and for the custom regexes of forbidden_patterns, whose
  subjects are every line of every file, a regex is compiled here with every error of the compiler caught, and one
  that repeats a group holding a repetition so that one text can be cut into its iterations in many ways (such as
  (a+)+$, also behind a lookbehind: exponential on a run of its characters; see nested_repetition) is refused before
  anything runs it; the custom regexes then pass the probe of checkers.regex_probe as before.

A regex written for R is first translated (r_regex): the POSIX bracket classes ([[:alpha:]] and its eleven siblings,
which PCRE and R's own engine read and Python's re does not) become their ASCII members.

Every reason a regex is not used is a Reason: its words, and its kind, given where the reason is made (the roads that
say it ask the kind, never the words).
ask_limited_children is the one exchange with a limited child that answers item by item, each within its time and all
within a total: search_written uses it, and so does the probe of the custom patterns (checkers.regex_probe), which may
import this module (the layers keep this module below the checks). It tells apart a line, no line in an item's time
(the item's own verdict) and the child's end (no verdict of any item). Imports only the logger from the package at
load; parse_isolation and thread_mask when it starts a child.
"""
from collections import deque
import io
import json
import queue
import re
import subprocess
import time
from typing import Callable, Deque, Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

try:  # Python 3.11 and later
    from re import _compiler as _sre_compile, _constants as _sre_constants, _parser as _sre_parse
except ImportError:  # Python 3.10
    import sre_compile as _sre_compile  # noqa
    import sre_constants as _sre_constants  # noqa
    import sre_parse as _sre_parse  # noqa

from . import children
from .log import write_log

# How long one regex may take over all its subjects in the child, and the whole batch
PATTERN_SECONDS = children.default("regex item time")
TOTAL_SECONDS = children.default("regex total time")
# How much one batch may ask: the regexes times the subjects each is tried on (a .Rbuildignore of 64 KB against a
# package of 10,000 files would otherwise ask for 328 million pairs, the look of 2026-12-18, F3). A regex that would
# pass it is not tried and its reason says so (OVER_BOUND). After the join with line re this value is a row of
# budgets.TABLE: BATCH_PAIRS = budgets.limit("r-regex-batch-pairs")
BATCH_PAIRS = 1_000_000
# How long a child may take to say ready (the twin of checkers.regex_probe.PROBE_STARTUP_SECONDS). The wait is this or
# what is left of the total, whichever is less, so while the total is also 10 this value never binds by itself
STARTUP_SECONDS = children.default("regex start time")

# The POSIX bracket classes as PCRE reads them without Unicode properties: their ASCII members, written for a Python
# character set
POSIX_CLASSES = {
    "alnum": "0-9A-Za-z", "alpha": "A-Za-z", "blank": r" \t", "cntrl": r"\x00-\x1f\x7f", "digit": "0-9",
    "graph": r"!-~", "lower": "a-z", "print": r" -~", "punct": r"!-/:-@\[-`{-~", "space": r" \t\n\r\f\v",
    "upper": "A-Z", "xdigit": "0-9A-Fa-f",
}
_UNBOUNDED = _sre_constants.MAXREPEAT
_REPEATS = {_sre_constants.MAX_REPEAT, _sre_constants.MIN_REPEAT} | (
    {_sre_constants.POSSESSIVE_REPEAT} if hasattr(_sre_constants, "POSSESSIVE_REPEAT") else set())


def r_regex(text: str) -> str:
    """A regex written for R as Python's re reads it: each POSIX class [:name:] inside a bracket expression becomes
    its ASCII members (POSIX_CLASSES); an unknown class name raises ValueError (PCRE refuses it too). Everything else
    is left as it is"""
    out, i, n = [], 0, len(text)
    while i < n:
        char = text[i]
        if char == "\\":
            out.append(text[i:i + 2])
            i += 2
            continue
        if char != "[":
            out.append(char)
            i += 1
            continue
        # A bracket expression: a leading ^ and a ] right after it (or after [) are members
        j = i + 1
        if j < n and text[j] == "^":
            j += 1
        if j < n and text[j] == "]":
            j += 1
        body = [text[i:j]]
        while j < n and text[j] != "]":
            if text[j] == "\\":
                body.append(text[j:j + 2])
                j += 2
            elif text.startswith("[:", j):
                end = text.find(":]", j + 2)
                if end < 0:
                    body.append(r"\[")
                    j += 1
                    continue
                name = text[j + 2:end]
                if name not in POSIX_CLASSES:
                    raise ValueError(f"unknown POSIX class [:{name}:]")
                body.append(POSIX_CLASSES[name])
                j = end + 2
            elif text[j] == "[":
                body.append(r"\[")
                j += 1
            else:
                body.append(text[j])
                j += 1
        out.append("".join(body))
        i = j
    return "".join(out)


# The kinds of the reasons a regex is not used (Reason.kind)
NOT_COMPILED = "not compiled"  # the compiler refuses it
NESTED = "nested"  # a repetition one text can cut into its iterations in many ways (nested_repetition)
DID_NOT_FINISH = "did not finish"  # no answer within PATTERN_SECONDS: kept for the process (_unfinished)
OUT_OF_TIME = "out of time"  # not reached before TOTAL_SECONDS of the batch
NO_CHILD = "no child"  # no child could be started for the rest of the batch
CHILD_ENDED = "child ended"  # the child ended after it said ready and before it answered
NO_ANSWER = "no answer"  # the child wrote a line that is no answer
OVER_BOUND = "over bound"  # the batch reached BATCH_PAIRS


class Reason(str):
    """Why a regex is not used: the words said (the string itself) and its kind (one of the kinds above), given
    together where the reason is made; detail, the compiler's own words for NOT_COMPILED ("" otherwise)"""
    kind: str
    detail: str

    def __new__(cls, kind: str, words: str, detail: str = "") -> "Reason":
        made = super().__new__(cls, words)
        made.kind = kind
        made.detail = detail
        return made


class _CannotTell(Exception):
    """A construct the analysis does not model (a back-reference, a lookaround inside a repeated group, a conditional):
    the regex is not refused"""


# The characters a set is tried on: Latin-1 and a few others (spaces, digits and letters of other scripts)
# (by code point: an ideographic space and a fullwidth digit are probe characters, not text shown to anyone), and
# every character the regex itself names (_named_chars): two sets can only meet on a character one of them holds, so
# a set of literals and ranges is tried on its own members whatever their script (the look of 2026-12-18, F11: (Ω+)+$
# was kept); the limit left is two categories (\w, \s, \d) that meet only outside these characters
_PROBE_CHARS = [chr(code) for code in list(range(256)) + [0x100, 0x430, 0x2028, 0x3000, 0xFF10, 0x1D7CE]]


def _named_chars(items, found: Set[str]) -> Set[str]:
    """The characters a parsed regex names: each literal, and both ends of each range with their neighbours"""
    for op, av in items:
        if op in (_sre_constants.LITERAL, _sre_constants.NOT_LITERAL):
            found.add(chr(av))
        elif op is _sre_constants.RANGE:
            found.update(chr(code) for code in (av[0] - 1, av[0], av[1], av[1] + 1) if 0 <= code <= 0x10FFFF)
        elif op is _sre_constants.IN:
            _named_chars(av, found)
        elif op in _REPEATS:
            _named_chars(av[2], found)
        elif op is _sre_constants.SUBPATTERN:
            _named_chars(av[-1], found)
        elif op is _sre_constants.BRANCH:
            for branch in av[1]:
                _named_chars(branch, found)
        elif op in (_sre_constants.ASSERT, _sre_constants.ASSERT_NOT):
            _named_chars(av[1], found)
        elif op is _sre_constants.GROUPREF_EXISTS:
            for branch in av[1:]:
                if branch is not None:
                    _named_chars(branch, found)
        elif getattr(_sre_constants, "ATOMIC_GROUP", None) is op:
            _named_chars(av, found)
    return found
_SINGLE = {_sre_constants.LITERAL, _sre_constants.NOT_LITERAL, _sre_constants.ANY, _sre_constants.IN,
           _sre_constants.CATEGORY}


class _Reading:
    """The analysis of one parsed regex: the characters an item can start with, whether it can match the empty
    string, and the characters of the unbounded runs that can end it"""

    def __init__(self, parsed):
        self.state = parsed.state
        self.flags = parsed.state.flags
        self._sets = {}
        fixed = set(_PROBE_CHARS)
        self.probe_chars = _PROBE_CHARS + sorted(_named_chars(list(parsed), set()) - fixed)

    def chars(self, item) -> frozenset:
        """The probe characters one single-character item matches"""
        key = id(item)
        if key not in self._sets:
            sub = _sre_parse.SubPattern(self.state, [item])
            compiled = _sre_compile.compile(sub, self.flags)
            self._sets[key] = (item, frozenset(char for char in self.probe_chars if compiled.fullmatch(char)))
        return self._sets[key][1]

    def first(self, items) -> Tuple[frozenset, bool]:
        """(the characters items can start with, whether items can match the empty string)"""
        found = frozenset()
        for op, av in items:
            if op in _SINGLE:
                return found | self.chars((op, av)), False
            if op is _sre_constants.AT:
                continue
            if op is _sre_constants.SUBPATTERN:
                chars, empty = self.first(av[-1])
            elif op in _REPEATS:
                chars, empty = self.first(av[2])
                empty = empty or av[0] == 0
            elif op is _sre_constants.BRANCH:
                chars, empty = frozenset(), False
                for branch in av[1]:
                    branch_chars, branch_empty = self.first(branch)
                    chars, empty = chars | branch_chars, empty or branch_empty
            else:
                raise _CannotTell(op)
            found |= chars
            if not empty:
                return found, False
        return found, True

    def ending_runs(self, items) -> frozenset:
        """The characters an unbounded repetition that can end items takes (read from the end, through the parts that
        can be empty)"""
        found = frozenset()
        for op, av in reversed(list(items)):
            if op in _SINGLE:
                return found
            if op is _sre_constants.AT:
                continue
            if op is _sre_constants.SUBPATTERN:
                found |= self.ending_runs(av[-1])
                empty = self.first(av[-1])[1]
            elif op in _REPEATS:
                low, high, body = av
                found |= self.ending_runs(body)
                if high == _UNBOUNDED:
                    found |= self.first(body)[0]
                empty = low == 0 or self.first(body)[1]
            elif op is _sre_constants.BRANCH:
                empty = False
                for branch in av[1]:
                    found |= self.ending_runs(branch)
                    empty = empty or self.first(branch)[1]
            else:
                raise _CannotTell(op)
            if not empty:
                return found
        return found


def _holds_unbounded(items) -> bool:
    """Whether a parsed subpattern holds an unbounded repetition anywhere (lookarounds included)"""
    for op, av in items:
        if op in _REPEATS and (av[1] == _UNBOUNDED or _holds_unbounded(av[2])):
            return True
        if op is _sre_constants.SUBPATTERN and _holds_unbounded(av[-1]):
            return True
        if op is _sre_constants.BRANCH and any(_holds_unbounded(branch) for branch in av[1]):
            return True
        if op in (_sre_constants.ASSERT, _sre_constants.ASSERT_NOT) and _holds_unbounded(av[1]):
            return True
    return False


def _ambiguous_repeats(items, reading: _Reading):
    """For each repetition in items that repeats (its maximum is above 1, bounded or not: (a+){2,64} repeats as
    (a+)+ does, the look at rd2, H1), at any depth: True when its group holds an unbounded repetition and one text can
    be cut into its iterations in many ways (see nested_repetition); a repetition the analysis cannot read yields
    nothing"""
    for op, av in items:
        if op in _REPEATS:
            low, high, body = av
            if high > 1 and _holds_unbounded(body):
                try:
                    first, empty = reading.first(body)
                    if empty or reading.ending_runs(body) & first:
                        yield True
                except _CannotTell:
                    pass
            yield from _ambiguous_repeats(body, reading)
        elif op is _sre_constants.SUBPATTERN:
            yield from _ambiguous_repeats(av[-1], reading)
        elif op is _sre_constants.BRANCH:
            for branch in av[1]:
                yield from _ambiguous_repeats(branch, reading)
        elif op in (_sre_constants.ASSERT, _sre_constants.ASSERT_NOT):
            yield from _ambiguous_repeats(av[1], reading)
        elif op is _sre_constants.GROUPREF_EXISTS:
            for branch in av[1:]:
                if branch is not None:
                    yield from _ambiguous_repeats(branch, reading)
        elif getattr(_sre_constants, "ATOMIC_GROUP", None) is op:
            yield from _ambiguous_repeats(av, reading)


def nested_repetition(regex: str, flags: int = 0) -> bool:
    """Whether a regex (that compiles) holds a repetition that can repeat more than once (with a bound or without),
    around a group that holds a repetition without a bound, where one text can be cut into the group's iterations in
    many ways: the group can
    match the empty string, or a run that can end one iteration can also take the first character of the next. So
    (a+)+$, (?<=x)(a+)+$, ([^x]+)*! and (\\w+,?)* are refused, and (\\.\\w+)*, (\\s+\\w+)* and (\\w+\\.)*\\w+
    are kept (each iteration starts with a character the run before it cannot take). Where the analysis cannot tell
    (a back-reference, a lookaround inside the repeated group, a conditional group), it does not refuse: the regex goes
    on to the probe"""
    try:
        parsed = _sre_parse.parse(regex, flags)
    except Exception:  # noqa: BLE001 - the caller has compiled it already
        return False
    return any(_ambiguous_repeats(list(parsed), _Reading(parsed)))


def _not_compiled(error: BaseException) -> Reason:
    detail = f"{error or type(error).__name__}"
    return Reason(NOT_COMPILED, f"cannot be compiled ({detail})", detail)


_COMPILER_ERRORS = (re.error, OverflowError, RecursionError, ValueError, TypeError)


def admitted_regex(regex: str, flags: int = 0) -> Tuple[Optional["re.Pattern"], Optional[Reason]]:
    """(the compiled regex, None), or (None, why it is not used): it does not compile (any error of the compiler,
    OverflowError and RecursionError included; NOT_COMPILED), or it nests an unbounded repetition inside another
    (NESTED)"""
    try:
        compiled = re.compile(regex, flags)
    except _COMPILER_ERRORS as error:
        return None, _not_compiled(error)
    if nested_repetition(regex, flags):
        return None, Reason(NESTED, "nests a repetition inside a repetition")
    return compiled, None


# ---------- matching in a limited child ----------

# Run in the child after the limits: one JSON line on stdin ({"subjects": [[subject, ...], ...], "items": [[regex,
# flags, the index of its list of subjects], ...]}: each list of subjects once, however many regexes it serves),
# "ready" first, then one line per item: the indices of the subjects the regex finds (re.search), or null when it does
# not compile there
_CHILD_SCRIPT = r"""
import json, re
sys.stdout.write("ready\n")
sys.stdout.flush()
request = json.loads(sys.stdin.readline())
for regex, flags, group in request["items"]:
    try:
        compiled = re.compile(regex, flags)
    except Exception:
        compiled = None
    subjects = request["subjects"][group]
    found = None if compiled is None else [index for index, subject in enumerate(subjects) if compiled.search(subject)]
    sys.stdout.write(json.dumps(found) + "\n")
    sys.stdout.flush()
"""


def _start_reader(proc, lines: "queue.Queue", name: str = "headrace-limited-child") -> None:
    """A daemon thread, born with SIGINT blocked (ruling F21), that puts each line the child writes on lines, then
    None at its end"""
    import threading
    from .thread_mask import start_with_sigint_blocked

    # the child's bytes read as its text, as the child writes it (each engine decodes its child's output itself)
    def read(stream=io.TextIOWrapper(proc.stdout, encoding="utf-8", errors="surrogateescape"), out=lines):
        try:
            for line in iter(stream.readline, ""):
                out.put(line)
        except Exception:  # whatever the read meets ends it as the child's end: never a traceback (k8l1-2)
            pass
        out.put(None)

    start_with_sigint_blocked(threading.Thread(target=read, daemon=True, name=name))


class Exchange(NamedTuple):
    """How ask_limited_children ended: started, a child said ready; late, a child the machine started did not say
    ready in its time; ended, a child ended after it said ready and before it answered an item; out_of_time, the total
    ran out with items left"""
    started: bool
    late: bool
    ended: bool
    out_of_time: bool


_NO_TIME = object()  # what _next_line gives when no line came within the time (None is the child's end)
NOT_AN_ANSWER = object()  # what read_answer gives for a line that is no answer


def read_answer(line: str, fits: Callable[[object], bool]):
    """A line of a limited child read as the answer of one item, the one reading of both callers of
    ask_limited_children: its JSON value when the value is of the form the caller's child writes (fits), otherwise
    NOT_AN_ANSWER (a line that is no JSON, or of another form); the caller then says the item got no answer and
    returns False, so the child is not trusted any more"""
    try:
        value = json.loads(line)
    except ValueError:
        return NOT_AN_ANSWER
    return value if fits(value) else NOT_AN_ANSWER


def _next_line(lines: "queue.Queue", seconds: float):
    """The child's next line within seconds; None at its end; _NO_TIME when nothing came in the time"""
    try:
        return lines.get(timeout=max(seconds, 0.0))
    except queue.Empty:
        return _NO_TIME


def ask_limited_children(script: str, pending: Deque[int], request: Callable[[Deque[int]], str],
                         answer: Callable[[int, str], bool], timed_out: Callable[[int], None], item_seconds: float,
                         total_seconds: float, startup_seconds: float, name: str) -> Exchange:
    """The one exchange with limited children (the trial-parse subprocess's limits, parse_isolation._CHILD_LIMITS)
    that answer item by item. A child runs script with its memory limit and its seconds as arguments, says ready, reads
    the line request(pending) gives, and writes one line for each item in order. Each item waits item_seconds and all
    total_seconds; the items are taken off pending as they are settled:
    - a line: answer(item, line); a False answer means the child is no longer trusted, and a new one takes the rest;
    - no line within item_seconds: timed_out(item), the item's own verdict; a new child takes the rest;
    - the child's end: no verdict of any item; a new child takes the rest when the one that ended answered at least one
      item, otherwise the exchange stops (ended), so that an item a child cannot survive is not tried again and again.
    A child that the machine starts but that is not ready in min(startup_seconds, the time left) is late, and the
    exchange stops. No child is tried when this interpreter cannot run one (parse_isolation), when the
    system refuses to create the process, or after a child that ended or said something else before it was ready.
    Nothing here raises for the child's sake"""
    from . import parse_isolation

    started = late = ended = False
    deadline = time.monotonic() + total_seconds
    if not pending:
        return Exchange(False, False, False, False)
    usable, _detail = parse_isolation.python_child_check()
    if usable is False:
        return Exchange(False, False, False, False)
    while pending and time.monotonic() < deadline and not ended:
        text = request(pending)
        try:
            proc = children.start(parse_isolation.isolated_python() + [
                "-c", parse_isolation._CHILD_LIMITS + script, str(parse_isolation.isolation_memory_limit_bytes()),
                str(max(deadline - time.monotonic(), 0.1))])
        except (OSError, ValueError, subprocess.SubprocessError):
            break
        lines: "queue.Queue" = queue.Queue()
        why = children.DONE
        _start_reader(proc, lines, name=name)
        try:
            ready = _next_line(lines, min(startup_seconds, deadline - time.monotonic()))
            if ready is _NO_TIME:
                late = True  # started by the machine and not ready in its time
                break
            if ready is None or ready.strip() != "ready":
                break  # it ended, or said something else: no child here
            started = True
            # the request within the exchange's time: a child that does not read it cannot hold the exchange (the
            # fault of C11-8 (a), the lead's ruling 2 on line K8 L1); its input stays open, as the exchange always
            # kept it (a child reads its request line and answers; the input is closed when the child is ended)
            fed = children.feed_within(proc, text.encode("utf-8", "surrogateescape"), deadline, close=False)
            if fed == children.LATE:
                why = children.LIMIT
                break
            if fed == children.REFUSED:
                break
            answered = 0
            while pending:
                wait = min(item_seconds, deadline - time.monotonic())
                line = _next_line(lines, wait)
                if line is _NO_TIME:
                    why = children.LIMIT
                    if wait >= item_seconds:  # its own time, not the total's: the item's verdict
                        timed_out(pending.popleft())
                    break
                if line is None:  # the child ended: nothing is said of the item it was on
                    ended = not answered
                    break
                answered += 1
                if not answer(pending.popleft(), line):
                    break
        except BaseException:
            why = children.INTERRUPT
            raise
        finally:
            children.end(proc, why)
            children.close_streams(proc)
    return Exchange(started, late, ended, bool(pending) and time.monotonic() >= deadline)


# An answer of search_written for one item: the set of subject indices found, or the reason the regex is not used
Answer = Tuple[Optional[Set[int]], Optional[Reason]]

# The regexes that did not finish within PATTERN_SECONDS in a child of this process ((regex, flags) -> the reason
# said): none is tried again while the process lives, as the probe keeps its verdicts
# (checkers.regex_probe._probe_verdicts), so a session waits for a slow regex once and not at every look-up; the
# reason is given again at every look-up (a kept verdict is no silence) and says how long the regex stays unused.
# "Could not be tried" says nothing of the regex and is not kept. At most KNOWN_LIMIT verdicts: cleared whole then
_unfinished: Dict[Tuple[str, int], Reason] = {}


def _did_not_finish(regex: str, flags: int) -> Reason:
    """Keep that a regex did not finish in its time (_unfinished), and give the reason said of it"""
    if len(_unfinished) >= KNOWN_LIMIT:
        _unfinished.clear()
    _unfinished[(regex, flags)] = Reason(DID_NOT_FINISH, f"did not finish within {PATTERN_SECONDS:g} seconds and is "
                                                         "not tried again until Headrace is started again")
    return _unfinished[(regex, flags)]


def _in_child(items: List[Tuple[str, int, int]], groups: List[Sequence[str]]) -> Optional[List[Answer]]:
    """The answers of the items (regex, flags, the index of its list of subjects in groups) from limited children
    (ask_limited_children: a regex that does not answer in its time is not used and kept as such, and a new child
    takes the rest; the rest after TOTAL_SECONDS is not used either; a child that ends says nothing of the regex it
    was on). A child that the machine starts but that does not say ready in its time is a limit reached: the regexes
    it would have run are not used ("could not be tried"), never matched in this process without a limit. None only
    when no child can be started at all: this interpreter cannot run as a child (parse_isolation.python_child_check
    says so; its None, no verdict this time, is not that), the system refuses to create the process, or the child ends
    before it says ready (the caller then admits in this process)"""
    answers: List[Optional[Answer]] = [None] * len(items)
    pending: Deque[int] = deque(range(len(items)))

    def request(left: Deque[int]) -> str:
        used = sorted({items[k][2] for k in left})
        where = {group: index for index, group in enumerate(used)}
        return json.dumps({"subjects": [list(groups[group]) for group in used],
                           "items": [[items[k][0], items[k][1], where[items[k][2]]] for k in left]}) + "\n"

    def answer(k: int, line: str) -> bool:
        found = read_answer(line, lambda value: value is None or isinstance(value, list))
        if found is NOT_AN_ANSWER:
            answers[k] = (None, Reason(NO_ANSWER, "got no answer the child could give"))
            return False
        answers[k] = (None, Reason(NOT_COMPILED, "cannot be compiled")) if found is None else (set(found), None)
        return True

    def timed_out(k: int) -> None:
        answers[k] = (None, _did_not_finish(items[k][0], items[k][1]))
        for other in [other for other in pending if items[other][:2] == items[k][:2]]:  # the same regex again
            answers[other] = answers[k]
            pending.remove(other)

    how = ask_limited_children(_CHILD_SCRIPT, pending, request, answer, timed_out, PATTERN_SECONDS, TOTAL_SECONDS,
                               STARTUP_SECONDS, "headrace-repository-regex")
    if not how.started and not how.late:
        return None
    if how.ended:
        why = Reason(CHILD_ENDED, "could not be tried (the child process ended before it answered)")
    elif how.out_of_time:
        why = Reason(OUT_OF_TIME, f"could not be tried within {TOTAL_SECONDS:g} seconds")
    else:
        why = Reason(NO_CHILD, "could not be tried (no child process could be started)")
    for k in pending:
        answers[k] = (None, why)
    return answers  # type: ignore[return-value]


def _in_process(items: List[Tuple[str, int, int]], groups: List[Sequence[str]]) -> List[Answer]:
    """The answers of the items (as _in_child takes them) in this process, each regex admitted first (admitted_regex)"""
    answers: List[Answer] = []
    for regex, flags, group in items:
        compiled, why = admitted_regex(regex, flags)
        answers.append((None, why) if compiled is None else
                       ({index for index, subject in enumerate(groups[group]) if compiled.search(subject)}, None))
    return answers


# What the children said, kept for the process ((regex, flags, subject) -> found or not), so that the single-file
# look-ups of a session ask once for each path. It never holds more than KNOWN_LIMIT answers: a full one is cleared
# before the next batch, and a batch is remembered only as far as there is room (a scan of a large package is
# answered whole and remembered in part)
KNOWN_LIMIT = 1 << 16
_known: Dict[Tuple[str, int, str], bool] = {}


def _over_bound() -> Reason:
    return Reason(OVER_BOUND, f"was not tried: its batch reached the bound of {BATCH_PAIRS:,} pairs of a regex and a "
                              "subject that one batch may ask")


def search_written(items: List[Tuple[str, int, Sequence[str]]]) -> List[Answer]:
    """For each (regex, flags, subjects): the indices of the subjects the regex finds (re.search), or why it is not
    used; matched in limited children (_in_child), or admitted and matched here when no child can be started. A regex
    that does not compile in this process is not sent, nor one that did not finish earlier in this process
    (_unfinished: its reason is given again), nor one whose subjects a child has all answered for already, nor one that
    would take the batch past BATCH_PAIRS (each regex counts its subjects; such a regex is not walked here either).
    A list of subjects that several items share (the same object: the lines of one .Rbuildignore, the exportPatterns
    of one package) is sent once, so the request grows with the regexes plus the subjects, and only the child runs a
    regex on their product; this process's own pass (the memo of answers read for each regex and subject, the count
    toward the bound) is linear in the pairs, up to BATCH_PAIRS. Never raises"""
    answers: List[Optional[Answer]] = [None] * len(items)
    groups: List[Sequence[str]] = []
    group_of: Dict[int, int] = {}  # id of a list of subjects -> its index in groups
    asked, sent = [], []  # the item indices asked and what goes to the child: (regex, flags, group)
    pairs = 0
    for k, (regex, flags, subjects) in enumerate(items):
        try:
            re.compile(regex, flags)
        except _COMPILER_ERRORS as error:
            answers[k] = (None, _not_compiled(error))
            continue
        if (regex, flags) in _unfinished:  # before the memo of answers: one verdict for a regex, whatever the subject
            answers[k] = (None, _unfinished[(regex, flags)])
            continue
        if pairs + len(subjects) > BATCH_PAIRS:
            answers[k] = (None, _over_bound())
            continue
        pairs += len(subjects)
        known = [_known.get((regex, flags, subject)) for subject in subjects]
        answers[k] = ({index for index, found in enumerate(known) if found}, None)
        if None in known:
            group = group_of.setdefault(id(subjects), len(groups))
            if group == len(groups):
                groups.append(subjects)
            asked.append(k)
            sent.append((regex, flags, group))
    if sent:
        try:
            found = _in_child(sent, groups)
        except Exception as error:  # noqa: BLE001 - a failure of the child falls back to this process
            write_log(f"the repository regex child failed, matching in this process: {type(error).__name__}",
                      "warning")
            found = None
        if found is None:
            found = _in_process(sent, groups)
        if len(_known) >= KNOWN_LIMIT:
            _known.clear()
        for k, (regex, flags, group), (hits, why) in zip(asked, sent, found):
            if hits is None:
                answers[k] = (None, why)
                continue
            subjects = groups[group]
            for position in range(min(len(subjects), KNOWN_LIMIT - len(_known))):
                _known[(regex, flags, subjects[position])] = position in hits
            answers[k] = (set(hits), None)
    return answers  # type: ignore[return-value]
