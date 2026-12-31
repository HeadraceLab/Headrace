"""
Config class methods - the limit of methods per class in effect for a file (the design of 2026-12-04, rules S1, S4
and S5; the lead's rulings L10 and B of 2026-12-04): what the limit in effect for a file is, as one answer.

Set means written (S1): a value of size.max_class_methods written in a rules file in effect for the file, at one of
its levels, the most specific first: the entry of size.overrides or of the top-level overrides list that applies to
the file, its family's rules (the family file, or the family's languages entry), the shared size section. The limit is
the value of the most specific level that writes a valid one (a positive integer), as for every size key. For Python
nothing changes: written nowhere, its built-in limit (config_keys.FAMILY_SIZES). For a family the check serves off by
default (the seven languages beyond Python, given by the caller: the cell of the table of languages states them):
written nowhere, no limit (the check is off). Any other family: no limit (not made). A wrong value refuses the file
that holds it (design K1, line A1), and a refused file is in force nowhere (the designer's letter 11 (b) of
2026-12-22): its values are read as not written (_shared_in_force, _family_value), so the limit falls to the built-in
state, off for the seven where nothing in force writes one. (S5, the designer's reading of 2026-12-05 that a wrong
value runs the check at Python's built-in limit, was written of a file that is read; its fallback is gone.)

A written value is read from the rules as written, since a wrong one is dropped when they are read: a key present
counts, a null included (the loader reports it as a wrong value), except in an entry of the top-level overrides list,
whose null is not written (the designer's answer 41). The check of the seven (core_class_methods) calls it; Python's
size check finds its limit in the rules it composes.
"""

from typing import Any, Collection, Dict, List, Optional

from .config_enforcement import _is_positive_int
from .config_keys import row, size_default

PATH = "size.max_class_methods"
_KEY = PATH.split(".", 1)[1]
_NOT_WRITTEN = object()


def limit_of(written: List[Any], built_in: Optional[int]) -> Optional[int]:
    """The limit of the values written at the levels that reach a file, the most specific first (_NOT_WRITTEN where
    a level writes none): the first valid one, else the built-in limit (None: no limit). A level of the rules in force
    holds no wrong value, since a wrong value refuses its file (letter 11 (b))"""
    values = [value for value in written if value is not _NOT_WRITTEN]
    valid = next((value for value in values if _is_positive_int(value)), None)
    if valid is not None:
        return valid
    return built_in


def class_methods_limit(manager, rel: Optional[str], family: str, off_by_default: Collection[str],
                        shared_only: bool = False) -> Optional[int]:
    """The limit of methods per class in effect for the file at the project-relative path rel (None: no path level)
    of family, under the rules manager (a ConfigManager) reads; off_by_default: the families the check serves off by
    default. None: no limit (off, or not made for the family). shared_only: the limit of the project level, the shared
    rules over the family's built-in one (no family or path level; design A item 12).

    The one answer of the limit in effect (the lead's ruling HIGH 1 after the independent look at design A): the check
    and every output that states the limit read it (sized below builds the size checkers they read), so a wrong value
    written gives the same number everywhere"""
    if family in off_by_default:
        built_in = None
    elif family in row(PATH).families:
        built_in = size_default(_KEY, family)
    else:
        return None
    config = manager.config  # read: the family files as read are kept beside it
    shared = _shared_in_force(manager)
    levels = [] if shared_only else [_entry_value(config, shared, rel), _family_value(manager, shared, family)]
    return limit_of(levels + [_value(shared.get("size"))], built_in)


def sized(settings: Dict, family: Optional[str], manager, shared_only: bool = False):
    """The size checker (checkers.size.SizeChecker) of the size settings of a level (settings, normalized) for files of
    family, its limit of methods per class the one answer (class_methods_limit) where the family has the check and the
    rules as written are known (manager, a ConfigManager; None: the settings alone decide, as for a checker made from a
    mapping); shared_only: the project level (class_methods_limit)"""
    from .checkers.size import SizeChecker
    if manager is None or family not in row(PATH).families:
        return SizeChecker(settings, family)
    # off by default: the families whose built-in value is none (the key table, held equal to the cells of the table
    # of languages, core_class_methods.OFF_BY_DEFAULT, by tests/test_config_keys_checks.py)
    off = [name for name in row(PATH).families if size_default(_KEY, name) is None]
    return SizeChecker(settings, family, class_limit=class_methods_limit(manager, None, family, off,
                                                                        shared_only=shared_only))


def _shared_in_force(manager) -> Dict:
    """The shared rules file as written where it is in force, {} where it is not: no file, one that cannot be parsed,
    or one the loader refused (config_not_read.refusal_of), whose values are in use nowhere (the designer's letter 11
    (b) of 2026-12-22; the look k1a1-4). Read after manager.config, which decides the refusal"""
    from .config_not_read import refusal_of
    raw = manager._raw_rules()
    if raw is None or not isinstance(raw[0], dict) or refusal_of(manager, raw[1]) is not None:
        return {}
    return raw[0]


def _value(section: Any, null_written: bool = True) -> Any:
    """The value of the key a mapping (a size section or an entry) writes, _NOT_WRITTEN where it writes none"""
    if not isinstance(section, dict) or _KEY not in section or (section[_KEY] is None and not null_written):
        return _NOT_WRITTEN
    return section[_KEY]


def _family_value(manager, shared: Dict, family: str) -> Any:
    """The value the family's rules write: its family file where it is read and is a source of the family's rules (the
    file replaces the languages entry, R3-10; the key has an effect for the family, so writing it makes the file a
    source), else its languages entry; a family file the loader refused writes nothing in effect (k1a1-4), and a
    languages entry it set aside (both were sources, R3-13) stays set aside: the loader dropped the family's rules
    (config_family_files._refused_family_files), so nothing of either is in force (the look's k1a3-1)"""
    from .config_family_levels import source_keys
    from .config_not_read import refusal_of
    files = getattr(manager, "family_data_read", None) or {}
    found = getattr(getattr(getattr(manager, "family_files", None), "found", None), "family", None) or {}
    refused = bool(found.get(family)) and refusal_of(manager, found[family]) is not None
    data = None if refused else files.get(family)
    if isinstance(data, dict) and source_keys(family, data):
        return _value(data.get("size"))
    replacing = getattr(manager, "family_files_replacing", None)
    if refused and callable(replacing) and family in replacing():
        return _NOT_WRITTEN  # the entry the refused file set aside does not come back by its refusal (letter 11 (b))
    section = shared.get("languages")
    entry = section.get(family) if isinstance(section, dict) else None
    return _value(entry.get("size")) if isinstance(entry, dict) else _NOT_WRITTEN


def _entry_value(config: Dict, shared: Dict, rel: Optional[str]) -> Any:
    """The value the entry of the per-path level that applies to rel writes: the entry the size check finds
    (SizeChecker.override_entry over the rules as read), looked up as written: an entry of the top-level list by its
    position (OverridesPattern.index), one of size.overrides among the entries with a usable pattern"""
    from .checkers.size import OverridesPattern, SizeChecker
    from .config_overrides import _usable
    size = config.get("size") or {}
    entry = SizeChecker(size).override_entry(rel) if rel is not None else None
    if entry is None:
        return _NOT_WRITTEN
    if isinstance(entry["pattern"], OverridesPattern):
        written = shared.get("overrides")
        index = entry["pattern"].index - 1
        return _value(written[index], null_written=False) if isinstance(written, list) else _NOT_WRITTEN
    position = next(index for index, item in enumerate(size["overrides"]) if item is entry)
    written = (shared.get("size") or {}).get("overrides") if isinstance(shared.get("size"), dict) else None
    usable = [item for item in written if _usable(item)] if isinstance(written, list) else []
    return _value(usable[position]) if position < len(usable) else _NOT_WRITTEN


def shared_writes(manager) -> bool:
    """Whether the shared size section of the rules as written writes max_class_methods (written means chosen, S1; the
    rules in effect hold no built-in limit, design A)"""
    raw = manager._raw_rules()
    shared = raw[0] if raw is not None and isinstance(raw[0], dict) else {}
    return _value(shared.get("size")) is not _NOT_WRITTEN


def size_entry_writes(manager, position: int) -> bool:
    """Whether the entry of size.overrides at position among those the loader reads (the usable ones, as the size
    check finds them) writes max_class_methods as written, a null included (S5; the lead's ruling L3 of round 2: the
    lint and this function say one thing)"""
    from .config_overrides import _usable
    raw = manager._raw_rules()
    shared = raw[0] if raw is not None and isinstance(raw[0], dict) else {}
    written = (shared.get("size") or {}).get("overrides") if isinstance(shared.get("size"), dict) else None
    usable = [item for item in written if _usable(item)] if isinstance(written, list) else []
    return position < len(usable) and _value(usable[position]) is not _NOT_WRITTEN


def as_written(size: Dict, raw) -> Dict:
    """The size section generate_rules writes (size: the size section in effect, a copy) without max_class_methods
    where the shared rules as read (raw: (mapping, path), None without a rules file) do not write it (S2: written means
    chosen; the shared level holds no built-in limit since design A, so this is a guard that nothing unwritten is
    written)"""
    shared = raw[0] if raw is not None and isinstance(raw[0], dict) else {}
    if _value(shared.get("size")) is _NOT_WRITTEN:
        size.pop(_KEY, None)
    return size

