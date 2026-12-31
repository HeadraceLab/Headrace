"""
Config renamed - the old names of a renamed section read for one tag (the designer's answer 32; reading Q32 of
2026-11-28): test_coverage, the section, each key in it, its finding kind and its exemption name, now test_presence
(config_keys.RENAMED)

A rules file's mapping as read is renamed before anything reads it (ConfigManager._load_yaml for the rules file and the
family files, config_lint for rules check): at its top level and in each entry of languages, an old section is read as
the new one; with both written in one place the new one is used when it is a mapping and the old one is not read, and
a new one that is null or no mapping lets the old one stand in, so that never neither is read. An old check name in
exemptions[].checks reads as the new one. lint_renamed gives rules check's lines on what was read, each after the
file it is in (rules file <file>: ...): one info line per old name read (config_deprecated.deprecation_line), the
error when both are written, the warning when the old one stands in for a new one that is no mapping. A level where an
old section stands in is a RenamedRules, whose written_as gives the name the file writes, so that a message of the
loader about the section names it as written (L1 and L2 of the review of q32).
"""

from typing import Callable, Dict, Optional

from .config_keys import RENAMED

BOTH_WRITTEN = "{place}{old} is not read: {place}{new} is used"
NO_MAPPING = "{place}{new} is not a mapping and is not read: {place}{old} is read in its place"
CHECK_NAME = "exemptions item {index}: the check name {old} is read until the next tag; write {new}"


class RenamedRules(dict):
    """A level of a rules file (its top level, a languages entry) in which an old section stands in for the new one:
    written_as maps the new name to the old name the file writes"""
    written_as: Dict[str, str] = {}


def written_name(mapping, name: str) -> str:
    """The name a level of a rules file writes a section under: its old name where the old section stands in"""
    return getattr(mapping, "written_as", {}).get(name, name)


def renamed_name(name):
    """A finding kind or check name under its new name (the name itself when it was not renamed)"""
    return RENAMED.get(name, name) if isinstance(name, str) else name


def _level(mapping: dict, place: str, add: Optional[Callable]) -> dict:
    """One level (a file's top level, a languages entry) with its old sections read as the new ones"""
    from .config_deprecated import deprecated_entry, deprecation_line
    written = dict(getattr(mapping, "written_as", {}))
    for old, new in RENAMED.items():
        if old not in mapping:
            continue
        # a null old section counts as not written, as a null new one does: the new one is kept when written
        used = isinstance(mapping.get(new), dict) or (mapping[old] is None and new in mapping)
        if add is not None and mapping[old] is not None:
            if used:
                add("error", BOTH_WRITTEN.format(place=place, old=old, new=new))
            else:
                if mapping.get(new) is not None:
                    add("warning", NO_MAPPING.format(place=place, old=old, new=new))
                add("info", deprecation_line(deprecated_entry(old), place))
        if not used and mapping[old] is not None:
            written[new] = old
        mapping = {(new if key == old else key): value for key, value in mapping.items()
                   if not (key == (old if used else new))}
    return _written_as(mapping, written)


def _written_as(mapping: dict, written: Dict[str, str]) -> dict:
    """mapping as a RenamedRules when an old section stands in (written: new name -> old name), else as it is"""
    if not written:
        return mapping
    renamed = RenamedRules(mapping)
    renamed.written_as = written
    return renamed


def _checks(entry, index: int, add: Optional[Callable]):
    """An exemptions entry with the old check names of its checks read as the new ones"""
    checks = entry.get("checks") if isinstance(entry, dict) else None
    if not isinstance(checks, list):
        return entry
    olds = list(dict.fromkeys(name.strip() for name in checks if isinstance(name, str) and name.strip() in RENAMED))
    if not olds:
        return entry
    if add is not None:
        for old in olds:
            add("info", CHECK_NAME.format(index=index, old=old, new=RENAMED[old]))
    return {**entry, "checks": [renamed_name(name.strip()) if isinstance(name, str) and name.strip() in RENAMED
                                else name for name in checks]}


def not_read_facts(note: Callable[[str], None]) -> Callable:
    """An add for lint_renamed that gives note the facts of an old or a new section not read (BOTH_WRITTEN,
    NO_MAPPING: the levels error and warning) and leaves out the info lines, which say an old name that is read"""
    return lambda level, message: note(message) if level != "info" else None


def lint_renamed(data, add: Optional[Callable] = None, shown: str = ""):
    """data (a rules file's or a family file's mapping as read; anything else is returned as it is) with the old names
    read as the new ones; add(level, message): rules check's lines on what was read, None: no lines; shown: the file
    as rules check names it, which each line names first"""
    if not isinstance(data, dict):
        return data
    if add is not None and shown:
        def named(level, message, add=add):
            return add(level, f"rules file {shown}: {message}")
        add = named
    data = _level(data, "", add)
    written = getattr(data, "written_as", {})
    languages = data.get("languages")
    if isinstance(languages, dict):
        data = {**data, "languages": {name: _level(rules, f"languages.{name}.", add) if isinstance(rules, dict)
                                      else rules for name, rules in languages.items()}}
    exemptions = data.get("exemptions")
    if isinstance(exemptions, list):
        data = {**data, "exemptions": [_checks(entry, index, add) for index, entry in enumerate(exemptions, 1)]}
    return _written_as(data, written)
