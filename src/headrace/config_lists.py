"""
Config lists - the list modes of family rules (design 0.3, section 2.3; the column list_mode of config_keys)

A list of a family replaces the shared one (replace). The form {append: [...]} has one meaning, "adds to what the next
level down gives" (the designer's answer 4.2 and his Q1 of 2026-12-01): the key table's list mode says where a list
takes it (appends): the suppressing lists (config_keys.SUPPRESSING_LISTS) in family rules only, where it keeps the
shared entries and adds its own; test_presence.patterns at every level, since a built-in lookup lies below the shared
one (APPEND_EVERY_LEVEL): shared, it adds to the built-in lookup of each family the list reaches; in a family's rules,
to the shared list where it reaches the family, else to the family's built-in lookup. config_form holds the form's
shape (appended, its one test, which the checkers read too); with_appended takes the form out of a section before it is normalized (split_appended), has its entries read
as the list is, and puts it back.
forbidden_patterns.custom merges by id (merge by id): an entry of the family whose id is a shared entry's replaces
it, an entry of only id and enabled switches the shared entry off or on for the family, an entry not mentioned is
inherited, a new id is added and must be a whole entry. laid_over_list gives the list in effect at a level for each
mode, an append form where the level below is the built-in lookup;
dropped_entries the shared entries a family's replacing list leaves out (a warning of rules check).
"""

from typing import Callable, Dict, List, Optional

from .config_form import append_form, appended
from .config_keys import APPEND, APPEND_EVERY_LEVEL, KEY_PATHS, fallback, row
from .config_own_keys import without_own_keys

# The refusal of the form where the key table reads it in family rules alone (the suppressing lists in the shared file)
SHARED_REFUSAL = ("{path}: {{append: [...]}} adds to the level below, which the shared rules do not have: write it in "
                  "a family's rules (rules.<family>.yaml or languages.<family>), {fallback}")
# The keys of a custom entry that only switches a shared entry (merge by id)
SWITCH_KEYS = frozenset(("id", "enabled"))


def appends(path: str, shared: bool) -> bool:
    """Whether the list at path takes the append form at a level (shared: the shared rules, else a family's), by the
    key table's list mode: a suppressing list in family rules only, APPEND_EVERY_LEVEL at both levels"""
    mode = row(path).list_mode if path in KEY_PATHS else None
    return mode == APPEND_EVERY_LEVEL or (mode == APPEND and not shared)


def split_appended(section_name: str, section: Dict, warn: Callable[[str], None], shared: bool = False) -> Dict:
    """The values of the append form of the lists of a section that take it at the level (appends), taken out of
    section ({name: the entries written}); the form of a list that takes it in family rules alone is dropped at the
    shared level with SHARED_REFUSAL. Another mapping for a suppressing list is dropped with a message (the
    shared value applies); for a list that takes the form at every level, and for any other key, it is left to the
    section's normalizer, which reports it as a wrong value"""
    found = {}
    for name in [name for name, value in section.items() if isinstance(value, dict)]:
        path = f"{section_name}.{name}"
        if not appends(path, shared):
            if appends(path, shared=False) and appended(section[name]) is not None:  # read in family rules alone
                del section[name]
                warn(SHARED_REFUSAL.format(path=path, fallback=fallback("ignored")))
            continue
        entries = appended(section[name])
        if entries is not None:
            found[name] = entries
            del section[name]
        elif row(path).list_mode == APPEND:
            del section[name]
            warn(f"{path} should be a list of strings or {{append: [...]}}, {fallback('ignored')}")
    return found


def with_appended(section_name: str, section: Dict, normalize: Callable[[Dict], Dict], warn: Callable[[str], None],
                  shared: bool) -> Dict:
    """section normalized by normalize, the append form of each of its lists that takes it at the level taken out
    first (split_appended), its entries normalized as the list is, and put back as {append: <the entries>}; an append
    form whose entries are all wrong is dropped as the list would be. An empty form ({append: []}) adds nothing, so it
    is no line at all: valid for every list that takes the form at the level and gone before any reader sees it (the
    designer's note on reading 14 of 2026-12-03); the plain empty list keeps the list's own rule"""
    section = dict(section)
    found = {name: entries for name, entries in split_appended(section_name, section, warn, shared).items()
             if entries != []}
    result = normalize(section)
    for name, entries in found.items():
        normalized = normalize({name: entries})
        if name in normalized:  # a string is one entry, as the key takes it at the shared level (RR1)
            value = normalized[name]
            result[name] = append_form([value] if isinstance(value, str) else value)
    return result


def switches(custom: List, shared_ids, warn: Callable[[str], None]) -> List[Dict]:
    """The entries of a family's forbidden_patterns.custom that only switch a shared entry (id and enabled), taken out
    of custom in place; one whose id the shared rules do not hold is skipped with a message (a new id needs a whole
    entry), one whose enabled is no boolean likewise"""
    found = []
    for entry in [entry for entry in custom if isinstance(entry, dict) and "regex" not in entry
                  and set(without_own_keys(entry)) <= SWITCH_KEYS and "enabled" in entry]:
        custom.remove(entry)
        name = entry.get("id")
        shown = name if isinstance(name, str) else "?"
        if not isinstance(entry["enabled"], bool):
            warn(f"forbidden_patterns.custom item '{shown}': enabled should be true or false, {fallback('ignored')}")
        elif not isinstance(name, str) or name.strip() not in shared_ids:
            warn(f"forbidden_patterns.custom item '{shown}' switches no pattern of the shared rules (a new id needs "
                 "a whole entry with regex), skipped")
        else:
            found.append({"id": name.strip(), "enabled": entry["enabled"]})
    return found


def _items(value) -> List:
    """A value of a list as the list of its entries: a list, one string as one entry (RR1), nothing else; the
    functions of this module iterate a list and nothing else"""
    return [value] if isinstance(value, str) else list(value) if isinstance(value, list) else []


def laid_over_list(path: str, below, value):
    """The list in effect for a family that sets path to value over below (the value of the level below, None when
    it sets none): the append form adds to what the level below gives (an append form there: the built-in lookup
    with its entries; nothing there, for a list whose mode is APPEND_EVERY_LEVEL: the built-in lookup, so the form
    stays; else the list below), custom merges by id, any other list replaces"""
    entries = appended(value)
    if entries is not None and not isinstance(entries, list):
        return below  # a normalized form holds a list; anything else is no value of this level
    if entries is not None:
        lookup = appended(below)
        lookup = lookup if isinstance(lookup, list) else None
        if lookup is None and below is None and row(path).list_mode == APPEND_EVERY_LEVEL:
            return append_form(entries)
        base = list(lookup if lookup is not None else _items(below))
        added = base + [item for item in entries if item not in base]
        return append_form(added) if lookup is not None else added
    if path == "forbidden_patterns.custom":
        return merged_by_id(list(below or []), value)
    return value


def merged_by_id(below: List[Dict], family: List[Dict]) -> List[Dict]:
    """forbidden_patterns.custom of a family merged into the list below by id (see the module docstring)"""
    result = [dict(entry) for entry in below]
    places = {entry["id"]: index for index, entry in enumerate(result)}
    for entry in family:
        if entry["id"] not in places:
            places[entry["id"]] = len(result)
            result.append(dict(entry))
        elif set(without_own_keys(entry)) <= SWITCH_KEYS:  # the project's own keys are not read
            result[places[entry["id"]]]["enabled"] = entry["enabled"]
        else:
            result[places[entry["id"]]] = dict(entry)
    return result


def dropped_entries(shared: Optional[List], family) -> List:
    """The entries of a shared suppressing list that a family's list leaves out when it replaces it (none for the
    append form)"""
    family = [family] if isinstance(family, str) else family  # one string is one entry (RR1)
    if not isinstance(family, list):
        return []
    return [item for item in (shared or []) if item not in family]
