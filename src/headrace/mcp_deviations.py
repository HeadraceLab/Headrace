"""
MCP instruction lines of the deviations (the designer's ruling Q9 of 2026-11-24: name the deviations, not the
defaults). The 1,500 characters are for what an agent cannot learn from a result before it is refused; every result
carries its thresholds, so the defaults need no sentence. In the order of priority: (1) every line the summary sends
(mcp_server._instruction_lines); (2) the gate, whether enforcement blocks; (3) the silences, every check that
is off or whose severity is not its default; (4) the limits that differ from the built-in defaults; (5) the rules of
the families; (6) a fixed pointer to rules check --families and enforcement_status for the rest.

ONE list of deviations (queue ID-1, the lead's ruling of 2026-12-04): the entries are enforcement_status's,
config_deviations.key_deviations, and nothing here compares a value with its default. The instructions own an entry
(owned) that the key table marks if not default and none of the summary's sentences states (NAMED_HERE), one whose
optional piece of the summary was not sent (_STATED_BY_PIECE), a family's entry when the families' sentence was not sent,
the level of implicit globals (which the r line never states) and the sentence of a second opinion that is not
required. The deviations are one line before the workflow line (said): those the text names, in the order of
priority, the rest counted, "and N more: ask enforcement_status" (or, with none named, "N settings changed from the
built-in defaults: ask enforcement_status", never "and N more" after a colon). Where anything is left out, a deviation
or a line or piece of the summary, the pointer follows them (the designer's answer 9 of 2026-12-05: whatever is left
out is pointed to); with nothing left out there is none. Which deviations are named and which pointer is sent is
decided in one place, the fitting of the instructions to their budget (mcp_fitting). Whether a piece or a line that
states a setting was sent is what the fitting records it sent (Sent), never a search of the text, whose values could
hold the server's words (the lead's work order w70 of 2026-12-18, ruling 3).
"""
from typing import Any, Collection, Dict, List, NamedTuple, Optional, Sequence

from .config_keys import GATE as GATE_DIRECTION, LEVEL, LIMIT as LIMIT_DIRECTION, SWITCH
from .config_keys import IF_NOT_DEFAULT, ROWS, STATED_BY_MAIN, direction, row
from .config_deviations import _enforcement, key_deviations, part_deviates
from .mcp_sections import CYCLES_PIECE, FAMILIES_PIECE, WEIGHTS_PIECE
from .mcp_sections import LEVEL as LEVEL_VALUE, NUMBER, SWITCH as SWITCH_VALUE, TEXT, _listed, _value, weights_keys
from .mcp_sections import pass_sentence
from .mcp_notes import Stated, gate_line
from .visible import count_noun

GATE, SILENCE, LIMIT, FAMILIES = 2, 3, 4, 5
# The sentence of a second opinion the rules name (core_second_opinion.instruction_sentence): with required directly
# after the gate, without it below the checks that are off (the designer's addition A3), last of its priority
OPINION = "second_opinion"
HEAD = "Changed from the built-in defaults: "
POINTER = "For the rest: headrace rules check --families and enforcement_status."
# The pointer whose room is set aside first where the whole text does not fit; the long one takes its place where it
# fits (mcp_fitting; the short form: the lead's ruling of 2026-12-04, C on B)
SHORT_POINTER = "More: enforcement_status."
_GATE_OFF = " (safe_write and enforcement_check do not block)"
# The if-not-default keys whose value the summary's own sentences state (layers, size, overrides, packages, scope,
# exemptions, the cycles sentence, the families sentence, the r section's line, the weights: size.max_score), as the
# key table records them (config_keys.STATED_BY_MAIN)
_STATED_BY_SENTENCES = frozenset(path for path, stated in STATED_BY_MAIN.items() if stated == IF_NOT_DEFAULT)
# The keys named here, in the order of the key table
NAMED_HERE = tuple(key.path for key in ROWS
                   if key.instructions == IF_NOT_DEFAULT and key.path not in _STATED_BY_SENTENCES)
# The kinds of value of a switch, a level or a list of exempt files: a deviation of one is a silence
_SILENCE_KINDS = frozenset(("bool", "level", "level or kinds", "globs", "globs with exclusions"))
# The keys that only one of the summary's optional pieces states (mcp_sections.with_pieces: the cycles sentence, the
# weights, the families' sentence or its pointer) or a line that is there only in a state of the project (the
# baseline's), with the piece or line that states it: such an entry is the instructions' own when the text did not
# send that piece or line (the review's M1), as the fitting records what it sent (Sent)
CYCLES, WEIGHTS, BASELINE = CYCLES_PIECE, WEIGHTS_PIECE, "baseline"
_STATED_BY_PIECE = {"dependency_cycles.enabled": CYCLES, "dependency_cycles.severity": CYCLES,
                    "dependency_cycles.layers": CYCLES,
                    # the weights name a cap where it caps (mcp_sections.weights_keys)
                    "duplication.max_score": WEIGHTS, "size.max_score": WEIGHTS,
                    # the file of the baseline, named by the sentence of a usable baseline (baseline.INSTRUCTIONS) and,
                    # where that sentence is not sent (no usable baseline, or no room), here: the designer's answer 2 of
                    # 2026-12-12, "A non-default file is a deviation and may be named. That is exactly `if not default`"
                    "baseline.file": BASELINE,
                    "languages": FAMILIES_PIECE}
# The key that a sentence of a state states where it was sent (the review of mcp-13, M2: one fact in one place): the
# gate off, in each sentence marked as carrying the gate's words where the sentences are written
# (mcp_notes.GATE_WORDS: the sentences of the files that cannot be loaded; core_second_opinion.GATE_WORDS: a required
# opinion's); whether one was sent is the fitting's record (Sent.gate_off), never the state (the lead's work order
# w81 of 2026-12-19, ruling 1)
_SAID_BY = frozenset(("enforcement.enabled",))
_ORDER = {key.path: index for index, key in enumerate(ROWS)}
# The list items a deviation shows before "and N more"
_ITEMS = 3


class Sent(NamedTuple):
    """What a text of the instructions sent, as the fitting records it (mcp_fitting): the optional pieces it holds
    (CYCLES, WEIGHTS, FAMILIES_PIECE: mcp_sections.with_pieces), the lines of the summary it holds, and whether one of
    them was made with a sentence marked as carrying the gate's words (state_lines)"""
    pieces: frozenset = frozenset()
    lines: tuple = ()
    gate_off: bool = False


def _stated(guard, path: str, sent: Sent) -> bool:
    """Whether what sent holds states the key at path (_STATED_BY_PIECE), from the record alone"""
    piece = _STATED_BY_PIECE[path]
    if piece == WEIGHTS:
        return WEIGHTS in sent.pieces and path in weights_keys(guard.config)
    if piece == BASELINE:
        from .baseline import instruction_lines
        return any(line in sent.lines for line in instruction_lines(getattr(guard, "_checker", None), _value))
    return piece in sent.pieces


class Deviation(NamedTuple):
    """An entry of enforcement_status's deviations the instructions own: its priority (GATE, SILENCE, LIMIT,
    FAMILIES), its key, the words that name it, and the family of a family's entry"""
    tier: int
    path: str
    words: str
    family: str = ""


def more_words(count: int) -> str:
    """The end of the deviations line when count of them did not fit (the designer's words)"""
    return f"and {count} more: ask enforcement_status"


def alone_words(count: int) -> str:
    """The deviations line when none of them fits: the count alone, never "and N more" after a colon (ID-1, K)"""
    return f"{count_noun(count, 'setting')} changed from the built-in defaults: ask enforcement_status."


def _tier(path: str) -> int:
    """The priority of a key: its direction (config_keys.direction) where it has one, else by its kind"""
    tier = {GATE_DIRECTION: GATE, SWITCH: SILENCE, LEVEL: SILENCE, LIMIT_DIRECTION: LIMIT}.get(direction(path))
    if tier is not None:
        return tier
    return SILENCE if row(path).kind in _SILENCE_KINDS else LIMIT


def _shown(value: Any, path: str) -> str:
    """The value of the key at path as the instructions write it: a switch as true or false; a number, a level and any
    other value each by its kind of value (mcp_sections.QUOTED says which are quoted)"""
    if isinstance(value, bool):
        return _value("true" if value else "false", SWITCH_VALUE)
    if isinstance(value, (int, float)):
        return _value(value, NUMBER)
    level = LEVEL_VALUE if row(path).kind in ("level", "level or kinds") else TEXT
    if isinstance(value, dict):
        return ", ".join(f"{_value(name, level)} {_shown(item, path)}" for name, item in value.items())
    if isinstance(value, (list, tuple)):
        return _listed(list(value), _ITEMS, level)
    return _value(value, level)


def _opinion(guard):
    return getattr(getattr(guard, "_checker", None), "second_opinion", None)


def _item(guard, entry: Dict[str, Any], sent: Optional[Sent]) -> Optional[Deviation]:
    """The item of an entry of the status's list the instructions own, None for an entry they do not: sent, what the
    text sent (None: every optional piece taken as sent)"""
    path, value, family = entry["key"], entry["value"], entry.get("family") or ""
    if family or path in _STATED_BY_PIECE:  # stated by an optional piece where it was sent
        if sent is None or _stated(guard, "languages" if family else path, sent):
            return None
        if family:
            from .languages import family_label
            return Deviation(FAMILIES, path, f"{path} {_shown(value, path)} ({family_label(family)})", family)
        return Deviation(_tier(path), path, f"{path} {_shown(value, path)}")
    if path == "r.implicit_globals":  # the r line states the switch, never the level (the key table compares it)
        on = isinstance(value, dict) and value.get("enabled") is True
        return Deviation(SILENCE, path, f"r.implicit_globals.severity {_value(value.get('severity'), LEVEL_VALUE)}") \
            if on and part_deviates(path, value, "severity") else None
    if path in ("second_opinion.command", "second_opinion.required"):
        opinion = _opinion(guard)
        if opinion is not None and opinion.required:
            return None  # a line of the summary itself (state_lines)
        if path == "second_opinion.command" and opinion is not None:
            from .core_second_opinion import instruction_sentence
            return Deviation(SILENCE, OPINION, instruction_sentence(guard, _value))
        return Deviation(SILENCE, path, f"{path} {_shown(value, path)}")
    if path not in NAMED_HERE or sent is not None and path in _SAID_BY and sent.gate_off:
        return None
    if path == "enforcement.rules":  # the rules in effect, by name
        return Deviation(_tier(path), path, f"{path} {_listed([rule['name'] for rule in value], _ITEMS)}")
    gate_off = _GATE_OFF if path == "enforcement.enabled" and not value else ""
    return Deviation(_tier(path), path, f"{path} {_shown(value, path)}{gate_off}")


def owned(guard, entries: Sequence[Dict[str, Any]], sent: Optional[Sent] = None) -> List[Deviation]:
    """The entries of enforcement_status's list (entries) that the instructions own (_item), given what the text sent
    (Sent, the fitting's record; None: every optional piece): in the order of priority, the gate's switch first, within a
    priority in the order of the key table, the opinion's sentence last, a family's entries after the shared ones,
    family by family"""
    from .languages import FAMILY_NAMES
    found = [item for item in (_item(guard, entry, sent) for entry in entries) if item is not None]
    families = {name: index for index, name in enumerate(FAMILY_NAMES)}
    return sorted(found, key=lambda item: (item.tier, item.path != "enforcement.enabled",
                                           families.get(item.family, -1),
                                           len(_ORDER) if item.path == OPINION else _ORDER[item.path]))


def deviations(guard, sent: Optional[Sent] = None) -> List[Deviation]:
    """The instructions' items of the one list of deviations, config_deviations.key_deviations (owned)"""
    return owned(guard, key_deviations(guard), sent)


def state_lines(guard) -> List[Stated]:
    """The lines of the summary a state writes to, each with whether a sentence it was made with carries the gate's
    words (mcp_notes.Stated): the pass rule with the sentences of the files that cannot be loaded (mcp_notes.gate_line),
    and the sentence of a required second opinion, directly after it (the lead's ruling on the second look,
    2026-11-30: written before anything that can be cut, A3). The summary writes these lines (mcp_server), and the
    fitting records from them whether a line it kept says that the gate is off (Sent.gate_off)"""
    from .core_second_opinion import instruction_stated
    lines = [gate_line(guard, pass_sentence(guard.go_ahead_threshold))]
    opinion = _opinion(guard)
    if opinion is not None and opinion.required:
        sentence, gate_off = instruction_stated(guard, _value, not _enforcement(guard)["enabled"])
        lines.append(Stated(sentence + ".", gate_off))
    return lines


def said(found: Sequence[Deviation], named: Collection[Deviation]) -> List[str]:
    """The line of the deviations: those of found that are in named by their words, in found's order (the order of
    priority), the rest counted, "and N more: ask enforcement_status"; with none named, the count alone
    (alone_words); no line when found is empty. Which deviations a text names is the fitting's choice (mcp_fitting)"""
    words = [item.words for item in found if item in named]
    rest = len(found) - len(words)
    items = words + ([more_words(rest)] if rest and words else [])
    return [f"{HEAD}{'; '.join(items)}."] if items else [alone_words(rest)] if rest else []
