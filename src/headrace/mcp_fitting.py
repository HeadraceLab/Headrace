"""
The fitting of the MCP instructions to their budget (the designer's answer 2 of 2026-12-06, "D"): what is sent of the
instructions when the whole text does not fit. Nothing gives way to anything. The whole text (every line, every piece
of the summary, every deviation named) is sent where it fits, with no pointer. Where it does not, the short pointer's
room is set aside FIRST; then everything that may be left out is added in ONE written order (ORDER), each candidate
once, where the text with it is still within the budget. So whatever is left out is pointed to, no room is freed,
nothing is given back and nothing is searched for: one pass over a list that is made before the pass starts.

The order, as ORDER writes it and order_sentence says it: each line of the summary, from the top (never the lines that
are always sent, ALWAYS_SENT: the first line, the sentence that rules files are written by hand, the pass rule, a
required second opinion's sentence and the workflow; mcp_notes.NEVER_CUT); the weights of the risk score; the sentence
of the families with rules of their own, else its shorter form; the sentence of new dependency cycles, else its short
form; each switch as stated per language family; each changed setting by name, in the order of priority; the longer
rules sentence of family files; each list longer than the length it starts at, the length main gave it, the shorter
first; the longer pointer; the range above the size limits and the pointer to each language's limits (appended by
design A); what each switch that is on means for the verdict (appended by design K1, line C, and added after the
pass to the text it made: where it does not fit beside all of it, the pointer stands for it; _with_meaning). A candidate that does not fit is left out and the pass goes on with the next (the
designer's "each thing once, where it fits"). The lists are a decision of this order: they start at the length main gave
them, so no list is shorter than main sent it, and each longer list comes after every line, piece and deviation, so a
longer list never takes the room of one of them (before D the code gave the lists precedence over the pieces; the lead's
ruling of 2026-12-06, the designer's to confirm).

What makes the pointer due is one place, SHORT_FORM_SUFFICES: a shorter form of a sentence that is sent, or a list at
the length main gave it, is nothing left out, so a text that holds every line, every piece and every deviation's name
carries no pointer, and its longer forms follow where they fit. The size sentence without its range is not such a
form: where the range is not sent, the pointer is due (the designer's answer 2 of 2026-12-17).
"""
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from .config_deviations import key_deviations
from .languages import main_family_labels
from .mcp_deviations import POINTER, SHORT_POINTER, Sent, owned, said, state_lines
from .mcp_notes import NEVER_CUT
from . import mcp_sections
from .utils import write_log

# The number of items each list shows, the longest first; the rest are counted as "and N more"
LIST_LIMITS = (8, 5, 3, 2, 1)
# The lists start at the length main gave them before the pointer's room came first (main bde211fd: the first of
# LIST_LIMITS at which the summary's lines fit, under main's labels, its path counted at this many characters), so
# that no list is shorter than main sent it; each longer list is a candidate of the order (the lead's ruling of
# 2026-12-06 on the designer's first rule: what a project that wrote no rule can see, the program decides)
BASE_LIST_PATH_CHARS = 120


class Kind(NamedTuple):
    """A kind of candidate of the one order: its key, and the words the documents say it with"""
    key: str
    words: str


# THE ONE ORDER in which what may be left out is added (the designer's criterion 4: written once, here; the pass
# takes its candidates in this order, and docs/GUIDE.md, CONFIG.md and docs/API.md say order_sentence())
ORDER: Tuple[Kind, ...] = (
    Kind("lines", "each line of the summary, from the top"),
    Kind("weights", "the weights of the risk score"),
    Kind("families", "the sentence of the families with rules of their own, else its shorter form"),
    Kind("cycles", "the sentence of new dependency cycles, else its short form"),
    Kind("switches", "each switch as stated per language family"),
    Kind("deviations", "each changed setting by name, in the order of priority"),
    Kind("rules", "the longer rules sentence of family files"),
    Kind("lists", "each list longer than the length it starts at, the length main gave it, the shorter first"),
    Kind("pointer", "the longer pointer"),
    # appended by design A (the lead's answer of 2026-12-12 on ruling 12): what a check result's thresholds say too
    Kind("size", "the range above the size limits and the pointer to each language's limits"),
    # appended by design K1, line C (the lead's rulings of 2026-12-21): what a switch that is on means for the verdict,
    # added after the pass to the text the pass made, where it fits beside all of it (_with_meaning)
    Kind("levels", "what each switch that is on means for the verdict"),
)
# The kinds whose shortest form, where it is sent, leaves nothing out (the last change of the candidate: the cycles'
# short sentence, the short rules sentence, the list at the length main gave it), so that their longer forms alone
# never make the pointer due. The families' sentence is not one of them: given as its shorter form it is a piece
# left out by the count the designer's criterion 1 was read with (the lead's ruling B of 2026-12-06; ruling A adds
# "families" here, plain D empties the tuple). Nor is the size sentence: its plain form leaves out the range above the
# limits (the designer's answer 2 of 2026-12-17: "The clause stays 'where it fits', and
# a pointer is due whenever it is not sent")
SHORT_FORM_SUFFICES: Tuple[str, ...] = ("cycles", "rules", "lists")
# The lines that are always sent, whatever the budget, in the order of the text (mcp_notes.NEVER_CUT, the first line
# and the workflow); the pass takes them as they are and adds ORDER around them
ALWAYS_SENT: Tuple[str, ...] = ("the first line", "the sentence that rules files are written by hand", "the pass rule",
                                "a required second opinion's sentence", "the workflow")


def order_sentence() -> str:
    """The one order as the documents say it"""
    return (f"the lines that are always sent ({', '.join(ALWAYS_SENT)}) are kept and the short pointer's room is set "
            "aside first, then each of these is added once, in this order, where the text with it still fits: "
            f"{'; '.join(kind.words for kind in ORDER)}")


class _State(NamedTuple):
    """What a text holds of all that may be left out"""
    lines: frozenset  # the indexes of the lines sent, of those that may be left out
    weights: bool
    form: Optional[int]  # the families' sentence (0), its shorter form (1), neither
    cycle: Optional[int]  # the long sentence of new dependency cycles (0), the short one (1), neither
    switches: Tuple[bool, ...]  # for each switch of the switches line, whether it is stated per family
    named: frozenset  # the deviations named
    long: bool  # the longer rules sentence of family files
    limit: int  # the lists' length
    pointer: Optional[str]
    size: bool = False  # the size sentence's long form (its range and the pointer to each language's limits)
    levels: bool = False  # what each switch that is on means for the verdict (mcp_sections.switch_level_words)


# A change of a state: (what, its value); None: the form the text starts with
_Change = Optional[Tuple[str, Any]]


def _changed(state: _State, change: _Change) -> _State:
    if change is None:
        return state
    what, value = change
    if what == "line":
        return state._replace(lines=state.lines | {value})
    if what == "switch":
        return state._replace(switches=tuple(on or index == value for index, on in enumerate(state.switches)))
    if what == "named":
        return state._replace(named=state.named | {value})
    return state._replace(**{what: value})


def _may_be_left_out(lines: Sequence[str]) -> List[int]:
    """The indexes of the lines that may be left out, from the top: never the first line, the last (the workflow) or one
    of mcp_notes.NEVER_CUT (the pass rule with the state of the files that cannot be loaded, a required opinion's)"""
    return [index for index in range(1, len(lines) - 1) if not lines[index].startswith(NEVER_CUT)]


def _base_limit(lines_at: Callable[[int, bool], List[str]], budget: int) -> int:
    """The length the lists start at (BASE_LIST_PATH_CHARS)"""
    room = budget - max(0, BASE_LIST_PATH_CHARS - mcp_sections.PATH_WIDTH)
    with main_family_labels():
        for limit in LIST_LIMITS:
            if len("\n".join(lines_at(limit, False))) <= room:
                return limit
    return LIST_LIMITS[-1]


def _entries(guard) -> List[Dict[str, Any]]:
    """enforcement_status's deviations; none when they cannot be read: a summary never fails for them"""
    try:
        return key_deviations(guard)
    except Exception as e:  # the lines are sent without the deviations
        write_log(f"cannot state the deviations in the MCP instructions: {type(e).__name__}: {e}", "warning")
        return []


def _candidates(guard, families: Sequence[str], base: Sequence[str], rules: bool, limit: int,
                deviations: Sequence, long_size: Optional[str] = None) -> List[Tuple[str, List[_Change]]]:
    """The candidates of the pass, in the order of ORDER: (kind, its changes, the longest form first, the first that
    fits taken). base: the summary's lines the text starts from; rules: whether family files give a longer rules
    sentence; limit: the lists' length there; deviations: the deviations the instructions own with no piece sent;
    long_size: the size sentence's long form where it differs from the plain one (None: it does not)"""
    config = guard.config
    # each switch's (shared, stated per family) forms, and the same with what a switch that is on means: a switch is
    # stated per family where either differs (a family may set its own level while the plain forms agree: k1c2-1)
    plain = mcp_sections.switch_forms(config, families)
    meant = mcp_sections.switch_forms(config, families, guard.go_ahead_threshold)
    made: Dict[str, List[List[_Change]]] = {
        "lines": [[("line", index)] for index in _may_be_left_out(base)],
        "weights": [[("weights", True)]],
        "families": [[("form", 0), ("form", 1)]] if mcp_sections.languages_sentence(config) else [],
        "cycles": [[("cycle", 0), ("cycle", 1)]],
        "switches": [[("switch", index)] for index, forms in enumerate(zip(plain, meant))
                     if any(stated != shared for shared, stated in forms)],
        "deviations": [[("named", item)] for item in deviations],
        "rules": [[("long", True), None]] if rules else [],
        "lists": [[("limit", longer), None] for longer in reversed(LIST_LIMITS[:LIST_LIMITS.index(limit)])],
        "pointer": [[("pointer", POINTER)]],
        "size": [[("size", True), None]] if long_size is not None else [],
        "levels": [[("levels", True)]] if meant != plain else [],
    }
    return [(kind.key, changes) for kind in ORDER for changes in made[kind.key]]


def _sufficient(kind: str, changes: List[_Change]) -> _Change:
    """The change of a candidate with which nothing of it is left out (SHORT_FORM_SUFFICES)"""
    return changes[-1] if kind in SHORT_FORM_SUFFICES else changes[0]


def _fits(lines: Sequence[str], budget: int) -> bool:
    return len("\n".join(lines)) <= budget




def fitted_lines(guard, lines_at: Callable[[int, bool], List[str]], budget: int,
                 sizes: Optional[Tuple[str, str]] = None) -> List[str]:
    """The lines of the instructions within budget characters. lines_at(list length, longer rules sentence): the
    summary's lines without a piece (mcp_server._instruction_lines after the workspace sentence). The whole text
    where it fits, then its longer forms where they fit; else the lines that are always sent and the short pointer,
    then the candidates of ORDER added where the text with them fits, each tried once (when even the start does not
    fit, the lines are returned as they are: mcp_notes.fitted cuts the middle)"""
    config, families = guard.config, mcp_sections.checked_families(guard)
    cycled, entries, summaries = mcp_sections.cycle_families(guard, families), _entries(guard), {}
    plain_size, long_size = mcp_sections.size_sentences(guard) if sizes is None else sizes  # (plain, long)

    def summary(limit: int, long: bool) -> List[str]:
        if (limit, long) not in summaries:
            summaries[(limit, long)] = lines_at(limit, long)
        return summaries[(limit, long)]

    limit = _base_limit(lines_at, budget)
    base = summary(limit, False)
    optional = frozenset(_may_be_left_out(base))
    # the lines made with a sentence that carries the gate's words (mcp_deviations.state_lines), as the summary writes them
    gate_off = frozenset(stated.line for stated in state_lines(guard) if stated.gate_off)

    def text(state: _State) -> List[str]:
        kept = [line for index, line in enumerate(summary(state.limit, state.long))
                if index not in optional or index in state.lines]
        placed = mcp_sections.with_pieces_placed(kept, config, families, cycled, state.weights, state.form,
                                                 state.cycle, state.switches,
                                                 guard.go_ahead_threshold if state.levels else None)
        sent = Sent(placed.pieces, (), any(line in gate_off for line in kept))
        kept = placed.lines
        pointer = [state.pointer] if state.pointer else []
        if state.size:
            kept = [long_size if line == plain_size else line for line in kept]
        # what the text sent, as the fitting knows it: the pieces placed and the lines kept (mcp_deviations.Sent)
        return kept[:-1] + said(owned(guard, entries, sent._replace(lines=tuple(kept))), state.named) + pointer + \
            kept[-1:]

    candidates = _candidates(guard, families, base, summary(limit, True) != base, limit, owned(guard, entries, Sent()),
                             long_size if long_size != plain_size else None)
    meaning = any(kind == "levels" for kind, _ in candidates)
    candidates = [(kind, changes) for kind, changes in candidates if kind != "levels"]  # added after the pass
    start = _State(frozenset(), False, None, None, (False,) * len(mcp_sections.switch_forms(config, families)),
                   frozenset(), False, limit, None)
    content = [(kind, changes) for kind, changes in candidates if kind != "pointer"]
    whole = start
    for kind, changes in content:
        whole = _changed(whole, _sufficient(kind, changes))
    def passed(state: _State, trials: List[Tuple[str, List[_Change]]]) -> _State:
        for _, changes in trials:
            for change in changes:
                trial = _changed(state, change)
                if change is not None and _fits(text(trial), budget):
                    state = trial
                    break
        return state

    def pointed() -> _State:  # the short pointer's room set aside first, then ORDER where it fits
        return passed(start._replace(pointer=SHORT_POINTER), candidates)

    if _fits(text(whole), budget):  # nothing is left out: no pointer, and each longer form once, where it fits
        state = passed(whole, [(kind, changes[:changes.index(_sufficient(kind, changes))]) for kind, changes in content])
    else:
        state = pointed()
    return text(_with_meaning(state, meaning, lambda state: _fits(text(state), budget), pointed))


def _with_meaning(state: _State, meaning: bool, fits: Callable[[_State], bool],
                  pointed: Callable[[], _State]) -> _State:
    """The text of the pass (state, every piece sent as it was before design K1, line C) with what each switch that is
    on means for the verdict ADDED where it fits beside all of it (the last kind of ORDER; the lead's rulings of
    2026-12-21): with it where it fits; where it does not, the text of the pass, with the pointer standing for it where
    the pass sent none (the longer where it fits, else the short); and only where not even the short pointer fits, the
    window: the pointer stands and the range above the size limits gives way (the designer's "whatever is left out is
    pointed to"). Where the window frees no room either (no range is sent: size.range_percent 0, or a project whose
    size sentence has no long form), the text is that of the pass with the short pointer's room set aside first
    (pointed: the else branch of fitted_lines), with the meaning where it fits beside it, so that the text stays within
    the budget and what is left out is pointed to (finding k1c2-2: it was the text of the pass with the pointer, over the
    budget, whose pointer mcp_notes.fitted then cut away). meaning: whether a switch is on (the candidate "levels")"""
    if not meaning:
        return state
    if fits(state._replace(levels=True)):
        return state._replace(levels=True)
    if state.pointer:
        return state
    for base in (state, state._replace(size=False)):  # the window: the range gives way to the pointer
        for pointer in (POINTER, SHORT_POINTER):
            if fits(base._replace(pointer=pointer)):
                return base._replace(pointer=pointer)
    fallback = pointed()  # the window frees nothing: the pass with the pointer's room set aside first
    return fallback._replace(levels=True) if fits(fallback._replace(levels=True)) else fallback
