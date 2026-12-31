"""
Config size - the normalizing of size.overrides (CONFIG section 4), called by config_normalize's _normalize_size

size.overrides is an ordered list of mappings: pattern (one glob, the syntax of layer patterns and exemptions, never
split on commas), an optional reason (a string, shown by rules check only), and any of the size keys
(OVERRIDE_SIZE_KEYS). The first entry whose pattern matches a file gives that file its size settings: the top-level
size section with the entry's keys laid over it (see checkers.size.SizeChecker.for_path). Every value is validated as
at top level; a wrong one is dropped with a warning and the value of size applies.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Dict, Iterator, List, Optional

from .checkers.size import OVERRIDE_SIZE_KEYS, SIZE_KINDS  # noqa: F401  (SIZE_KINDS is re-exported to config_normalize)
from .checkers.size import RANGE_PERCENT_BOUNDS, is_range_percent
from .config_enforcement import _is_positive_int
from .config_keys import LEVELS as _LEVELS, SIZE_KEYS as _LIMIT_KEYS, size_default, wrong
from .config_keys import SIZE_OPTIONAL_KEYS as _OPTIONAL_KEYS, SIZE_SOFT_KEYS as _SOFT_KEYS, children
from .config_own_keys import without_own_keys

# The keys an entry of size.overrides reads (the table of keys, config_keys)
OVERRIDE_ENTRY_KEYS = children("size.overrides[]")
# The words of an entry's soft threshold that is dropped, main's: one the entry gives its own limit for, here, with no
# "or than" part; one it gives no limit of the same kind for, in the one judgement (config_family.judge_shared_soft),
# with the families' written limits it could have met (the lead's ruling 9 after the fifth look at design A: main's
# RW1 words and verdict, design A's numbers)
ENTRY_SOFT_WORDS = ("{where}: {key} should be a positive integer less than {limit_key} ({limit}){others}, using the value "
                    "of size")


def families_too(limit_key: str, others) -> str:
    """The "or than" part of ENTRY_SOFT_WORDS: the families' written limits an entry's soft threshold could have met,
    sorted, as main wrote them ("" where there are none)"""
    return f" or than a family's {limit_key} ({', '.join(map(str, others))})" if others else ""


class SoftPending:
    """What the normalizing of the shared size section leaves to the one judgement of a shared soft threshold
    (config_family.judge_shared_soft, after the family rules are read; the lead's ruling 1 after the third look at
    design A): wrong, the shared soft thresholds that are no positive integer, dropped by the normalizing and worded
    with the limit in effect of the project's primary family, (soft, limit_key, place); places, the place of each
    shared soft threshold that is one; inherited, an entry's words about a shared soft threshold not below the entry's
    own limit, (soft, value, say, place), said only where that shared soft threshold is kept; entry_wrong, (where, key,
    limit_key, place), an entry's soft threshold with no limit of the same kind that is no positive integer, dropped by
    the normalizing; entries, (where, key, limit_key, pattern, value, place), an entry's soft threshold with no limit
    of the same kind, judged like the shared level (ruling 5 after the third look). place: the place in the order of
    the loader's words where the normalizing would have said them (log.reserved_place; the lead's ruling 7 after the
    fourth look), None outside a held read"""

    def __init__(self):
        self.places: Dict[str, object] = {}
        self.wrong: List[tuple] = []
        self.entry_wrong: List[tuple] = []
        self.entries: List[tuple] = []
        self.inherited: List[tuple] = []


_SOFT_PENDING: ContextVar[Optional[SoftPending]] = ContextVar("headrace_soft_pending", default=None)


@contextmanager
def soft_pending() -> Iterator[SoftPending]:
    """Read the rules with the soft thresholds of the shared size section and of its entries left to the one judgement
    (SoftPending), which the loader gives after the family rules are read, inside the block; what is said within it is
    held (log.held) and said at the block's end in the order of the rules' sections, the judgement's words at the
    places reserved for them (the lead's ruling 7 after the fourth look)"""
    from .log import held
    pending = SoftPending()
    token = _SOFT_PENDING.set(pending)
    try:
        with held():
            yield pending
    finally:
        _SOFT_PENDING.reset(token)


def shared_soft(result: Dict, key: str, limit_key: str) -> None:
    """A shared soft threshold as the normalizing meets it: its place in the loader's words reserved for the one
    judgement; one that is no positive integer (the one test of the normalizing) dropped, its words left to that
    judgement (SoftPending.wrong). Outside a load (no soft_pending) it is kept for that judgement"""
    from .log import reserved_place
    pending = _SOFT_PENDING.get()
    if pending is None:
        return
    place = reserved_place()
    if _is_positive_int(result[key]):
        pending.places[key] = place
    else:
        pending.wrong.append((key, limit_key, place, _soft_data(None, key, result[key])))
        del result[key]


def said_at(place, say: Callable[[], None]) -> None:
    """say at its reserved place (SoftPending), now where none was reserved"""
    if place is None:
        say()
    else:
        place.append(say)


def _inherited_said(key: str, inherited, say: Callable[[], None]) -> None:
    """An entry's words about the shared soft threshold key (inherited) not below its own limit: said, at their place,
    once the one judgement keeps that threshold (SoftPending.inherited), at once outside a load"""
    from .log import reserved_place
    pending = _SOFT_PENDING.get()
    if pending is None:
        say()
    else:
        pending.inherited.append((key, inherited, say, reserved_place()))


def normalize_size_overrides(size: Dict, warn: Callable[[str], None]) -> Dict:
    """The normalized size section (size, its other keys already normalized) with size.overrides normalized in place:
    null counts as not written, a value that is not a list is dropped with a warning, and each entry is normalized
    (_normalized_entry); an entry without a usable pattern is skipped"""
    if "overrides" not in size:
        return size
    entries = size["overrides"]
    if entries is None:
        del size["overrides"]
    elif not isinstance(entries, list):
        warn(wrong("size.overrides should be a list of mappings with pattern, ignored", "size.overrides", entries,
                   right="a list of mappings with pattern"))
        del size["overrides"]
    else:
        normalized = (normalized_entry(entry, index, size, warn) for index, entry in enumerate(entries, 1))
        size["overrides"] = [entry for entry in normalized if entry is not None]
    return size


def normalized_entry(entry: Any, index: int, size: Dict, warn, name: str = "size.overrides") -> Optional[Dict]:
    """One entry of size.overrides (index counts from 1), or None when it has no pattern string with more than commas
    and blanks. Keys the entry does not read are kept (rules check names them). name: the list the entry is of, as the
    messages name it (the top-level overrides list, config_overrides, reads its size keys here too)"""
    pattern = entry.get("pattern") if isinstance(entry, dict) else None
    entry_key, place = f"{name}[]", (*name.split("."), index - 1)  # the key of an entry's row, its place in the file
    if not isinstance(pattern, str) or not pattern.replace(",", "").strip():
        warn(wrong(f"{name} item {index} should be a mapping with pattern (string), skipped", f"{entry_key}.pattern",
                   entry if not isinstance(entry, dict) else pattern, place + ("pattern",) * isinstance(entry, dict),
                   "a mapping with pattern, a glob such as src/**"))
        return None
    result = dict(entry, pattern=pattern if pattern == pattern.strip() else pattern.strip())  # keeps its class
    where = f"{name} item {index} ('{result['pattern']}')"
    if "reason" in result and not isinstance(result["reason"], str):
        warn(wrong(f"{where}: reason should be a string, ignored", f"{entry_key}.reason", result["reason"],
                   place + ("reason",)))
        del result["reason"]
    if "range_percent" in result and not is_range_percent(result["range_percent"]):
        low, high = RANGE_PERCENT_BOUNDS
        warn(wrong(f"{where}: range_percent should be an integer from {low} to {high}, using the value of size",
                   f"{entry_key}.range_percent", result["range_percent"], place + ("range_percent",)))
        del result["range_percent"]
    for name_ in _LIMIT_KEYS + _OPTIONAL_KEYS:
        if name_ in result and not _is_positive_int(result[name_]):
            warn(wrong(f"{where}: {name_} should be a positive integer, using the value of size",
                       f"{entry_key}.{name_}", result[name_], place + (name_,)))
            del result[name_]
    if isinstance(result.get("severity"), dict):
        result["severity"] = without_own_keys(result["severity"])  # the project's own keys are not read
    if "severity" in result and not _valid_severity(result["severity"]):
        warn(wrong(f"{where}: severity should be {' / '.join(_LEVELS)}, or a mapping of {' / '.join(SIZE_KINDS)} to "
                   "one of them, using the value of size", f"{entry_key}.severity", result["severity"],
                   place + ("severity",)))
        del result["severity"]
    if "container_severity" in result and result["container_severity"] not in _LEVELS:
        warn(wrong(f"{where}: container_severity should be {' / '.join(_LEVELS)}, using the value of size",
                   f"{entry_key}.container_severity", result["container_severity"], place + ("container_severity",)))
        del result["container_severity"]
    # a soft threshold with no limit of the same kind in the entry is judged like the shared level (_entry_soft_later),
    # its words at the place of the loop's
    later = frozenset(key for key, limit_key in _SOFT_KEYS if key in result and limit_key not in result)
    check_soft_thresholds(
        result, size,
        lambda key, limit_key, limit: warn(ENTRY_SOFT_WORDS.format(where=where, key=key, limit_key=limit_key,
                                                                   limit=limit, others="")
                                           if _is_positive_int(result.get(key)) else
                                           wrong(ENTRY_SOFT_WORDS.format(where=where, key=key, limit_key=limit_key,
                                                                         limit=limit, others=""),
                                                 f"{entry_key}.{key}", result.get(key), place + (key,),
                                                 f"a positive integer less than {limit_key} ({limit})")),
        lambda key, inherited, limit_key, limit: _inherited_said(key, inherited, lambda: warn(
            f"{where}: {key} ({inherited}) of size is not below {limit_key} ({limit}) of this override, no soft "
            "threshold applies")),
        later=later, on_later=lambda key, limit_key: _entry_soft_later(result, where, key, limit_key,
                                                                       (entry_key, place)))
    return result


def _entry_soft_later(result: Dict, where: str, key: str, limit_key: str, at=None) -> None:
    """An entry's soft threshold that the entry gives no limit of the same kind for, left to the one judgement
    (SoftPending): one that is no positive integer is dropped here and worded there, one that is is judged there
    against the limits in effect of the project's families (the entry's pattern does not narrow them: the lead's
    ruling 5 after the third look). Outside a load (no soft_pending) it is kept for that judgement"""
    from .log import reserved_place
    pending = _SOFT_PENDING.get()
    if pending is None:
        return
    place = reserved_place()
    if not _is_positive_int(result[key]):
        pending.entry_wrong.append((where, key, limit_key, place, _soft_data(at, key, result[key])))
        del result[key]
    else:
        pending.entries.append((where, key, limit_key, result, result[key], place, _soft_data(at, key, result[key])))


def _soft_data(at, key: str, value):
    """What a soft threshold's words hand beside them when the judgement says them (config_keys.wrong): the row's key,
    the value as written and the place in the file; at: (the key of the entry's row, the entry's place), None for the
    shared level"""
    entry_key, place = at if at is not None else ("size", ("size",))
    return f"{entry_key}.{key}", value, (*place, key)


def soft_words(words: str, data, limit_key: str, limit, others: str = "") -> str:
    """The words of the one judgement of a soft threshold with what it hands beside them (_soft_data,
    config_keys.wrong), the right value naming the limit the judgement names (others: the words of the families'
    written limits it adds)"""
    return wrong(words, *data, right=f"a positive integer less than {limit_key} ({limit}){others}")


def _valid_severity(value: Any) -> bool:
    """A level, or a mapping of size kinds to levels (a kind left out is warning, as at top level)"""
    if isinstance(value, dict):
        return all(kind in SIZE_KINDS and level in _LEVELS for kind, level in value.items())
    return isinstance(value, str) and value in _LEVELS


def check_soft_thresholds(result: Dict, size: Dict, own_problem, inherited_problem, family: Optional[str] = None,
                          later: frozenset = frozenset(), on_later: Optional[Callable[[str, str], None]] = None) -> None:
    """The soft thresholds of a more specific level of size settings (an entry of size.overrides, or the size section
    of a family's rules) against that level's limit in effect (its own, or the one of size, or the default): its own
    warn_* not below it is dropped (own_problem(key, limit_key, limit) says so); an inherited one not below a limit the
    level writes gives no soft threshold (inherited_problem(key, inherited, limit_key, limit) says so). One rule for every level that
    changes a limit (ruling L3d of rules per language). family: the family of the level's files (a family's size
    section), whose built-in limit applies where no level writes one; None: an entry of size.overrides, whose own soft
    thresholds with no limit of the same kind in the entry (later) are judged by config_family.judge_shared_soft
    against the limits of the project's families (the lead's ruling 5 after the third look; main's "or than a family's"
    of RW1 is gone with it); on_later(key, limit_key) is called for each of them at its place in the loop"""
    for key, limit_key in _SOFT_KEYS:
        built_in = None if family is None else size_default(limit_key, family)
        limit = result.get(limit_key, size.get(limit_key, built_in))
        if key in later and on_later is not None:
            on_later(key, limit_key)  # left to the one judgement, at this place in the order of the words
        if key in result and key not in later and not (_is_positive_int(result[key]) and result[key] < limit):
            own_problem(key, limit_key, limit)
            del result[key]
        inherited = size.get(key)
        # only where the level writes the limit itself (a limit of the level below meets the shared soft threshold in
        # the one judgement, config_family.judge_shared_soft)
        if key not in result and limit_key in result and _is_positive_int(inherited) and inherited >= limit:
            inherited_problem(key, inherited, limit_key, limit)

