"""
Config overrides - the top-level overrides list (the designer's answer 41 of 2026-11-27; design-rules-forms section 2,
rulings D4 to D7)

overrides is an ordered list of mappings, read from the shared rules only: a pattern (one glob, the syntax of layer
patterns, never split on commas), an optional reason, and keys of two groups: the size keys of an entry of
size.overrides (OVERRIDE_SIZE_KEYS) and the eight naming style keys (NAMING_STYLE_KEYS). For a file and a group, the
first entry whose pattern matches the file and that writes a key of the group applies; its keys of that group lie over
the file's settings key by key. An entry writes a key when the key is present with a value other than null, whatever
the value: a wrong value is dropped with a warning (the level below applies) and the entry still counts for its group.

The list is used when it holds an entry with a usable pattern (uses_overrides): size.overrides is then neither read nor
linted, and the size group's entries take its place in the normalized size section, so that every reader of the size
overrides (checkers.size.SizeChecker, the instructions, the results' thresholds) reads them unchanged; their patterns
are OverridesPattern, which names its key (entry_source). Otherwise size.overrides is read exactly as before (D4).
"""

import copy
from typing import Any, Callable, Dict, List, Optional, Union

from .checkers.base import RULE
from .checkers.size import OVERRIDE_SIZE_KEYS, OverridesPattern, entry_source  # noqa: F401  (part of this API)
from .config_keys import NAMING_STYLE_KEYS, children
from .core_findings import KIND

SIZE, NAMING = KIND.size, KIND.naming  # the groups are named as the sections and kinds they set
# The keys of each group (the design's section 2: no name is in both)
GROUP_KEYS = {SIZE: OVERRIDE_SIZE_KEYS, NAMING: NAMING_STYLE_KEYS}
# The keys an entry reads (the table of keys)
ENTRY_KEYS = children("overrides[]")
# The keys of an entry whose null the loader reads as not written (the schema allows it)
NULL_NOT_WRITTEN_KEYS = frozenset(f"overrides[].{key}" for keys in GROUP_KEYS.values() for key in keys)
# Both lists written and the top-level one used: the error of rules check, and the words the note of a check result
# begins with (set_aside_size_overrides)
BOTH_LISTS = "size.overrides is not read: overrides is used"
# What the note says of a value under size.overrides that is not a list (the designer's answer 1e of 2026-12-07: "N = 1
# would count something that is not an entry")
NOT_A_LIST_SET_ASIDE = "a value that is not a list set aside"
# The fact set_aside_size_overrides gives for such a value, in place of a count (set_aside_words words it)
NOT_A_LIST = "not a list"
# What a dropped style value of an entry leaves in effect
_NAMING_FALLBACK = "using the file's naming rules"


def entry_item(pattern: str, index: int) -> str:
    """An entry as a message about one of its values names it: by its position in its own list (index, for an entry
    of size.overrides) and its pattern"""
    if isinstance(pattern, OverridesPattern):
        return f"overrides item {pattern.index} ('{pattern}')"
    return f"size.overrides item {index} ('{pattern}')"


def _usable(entry: Any) -> bool:
    pattern = entry.get("pattern") if isinstance(entry, dict) else None
    return isinstance(pattern, str) and bool(pattern.replace(",", "").strip())


def _counts(entry: Dict) -> bool:
    """Whether an entry with a usable pattern counts for a group: it writes a key other than pattern and reason, known
    or not, with a value other than null (ruling L2)"""
    return any(value is not None for key, value in entry.items() if key not in ("pattern", "reason"))


def uses_overrides(config: Dict) -> bool:
    """Whether a rules mapping (as written or normalized) uses the top-level overrides list: a list with a usable
    entry, one with a usable pattern that counts for a group (_counts). Otherwise size.overrides stands in"""
    entries = config.get("overrides")
    return isinstance(entries, list) and any(_usable(entry) and _counts(entry) for entry in entries)


def set_aside_size_overrides(config: Dict) -> Union[int, str, None]:
    """Before the size section is read: when the top-level list is used, size.overrides is not read (nor warned
    about); the size section is read without it. Returns the fact, once: the number of items written under
    size.overrides, usable or not (the designer's answers of 2026-12-06, section 1), or NOT_A_LIST for a value that is
    not a list (his answer 1e of 2026-12-07); None when the key is read or nothing is written under it (null, an empty
    list). The manager keeps it (size_overrides_set_aside) and records its note (set_aside_note)"""
    size = config.get("size")
    if not (uses_overrides(config) and isinstance(size, dict) and "overrides" in size):
        return None
    entries = size["overrides"]
    config["size"] = {key: value for key, value in size.items() if key != "overrides"}
    if not isinstance(entries, list):
        return None if entries is None else NOT_A_LIST
    return len(entries) or None


def set_aside_words(fact: Union[int, str]) -> str:
    """The words of the fact set_aside_size_overrides gives, for both its readers, the note of a result (set_aside_note)
    and the MCP instructions' Size overrides line (mcp_sections.size_override_lines): "2 entries set aside" or
    NOT_A_LIST_SET_ASIDE (the lead's ruling of 2026-12-08: one wording in one place)"""
    from .visible import count_noun
    return NOT_A_LIST_SET_ASIDE if fact == NOT_A_LIST else f"{count_noun(fact, 'entry')} set aside"


def set_aside_note(fact: Union[int, str]) -> str:
    """The note a result says of the fact (config_not_read), in the words of rules check (BOTH_LISTS)"""
    return f"{BOTH_LISTS} ({set_aside_words(fact)})"


def normalize_overrides(config: Dict, warn: Callable[[str], None]) -> None:
    """The top-level overrides of config (the other sections already normalized) normalized in place: a value that is
    not a list is dropped with a warning, each entry is normalized (_entry); when the list is used, the size group's
    entries become the size section's overrides"""
    if "overrides" not in config:
        return
    entries = config["overrides"]
    if not isinstance(entries, list):
        from .config_keys import wrong
        warn(wrong("overrides should be a list of mappings with pattern, ignored", "overrides", entries,
                   right="a list of mappings with pattern"))
        del config["overrides"]
        return
    used = uses_overrides(config)
    normalized = [entry for entry in (_entry(entry, index, config, warn) for index, entry in enumerate(entries, 1))
                  if entry is not None]
    config["overrides"] = normalized
    if used:
        size = dict(config.get("size") or {})
        size["overrides"] = [{"pattern": entry["pattern"], **{key: entry[key] for key in OVERRIDE_SIZE_KEYS
                                                               if key in entry}}
                             for entry in normalized if SIZE in entry["pattern"].groups]
        config["size"] = size


def _entry(entry: Any, index: int, config: Dict, warn) -> Optional[Dict]:
    """One entry (index counts from 1), or None when it has no usable pattern; a key of a group or an unknown key with
    the value null is not written. A key the entry does not read is kept (rules check names it) and counts the entry
    for both groups, so that the levels below apply to its files and no later entry does (ruling L1)"""
    from .config_size import normalized_entry
    if not _usable(entry):
        from .config_keys import wrong
        warn(wrong(f"overrides item {index} should be a mapping with pattern (string), skipped", "overrides[].pattern",
                   entry.get("pattern") if isinstance(entry, dict) else entry,
                   ("overrides", index - 1, *(("pattern",) if isinstance(entry, dict) else ())),
                   "a mapping with pattern, a glob such as src/**"))
        return None
    written = {key: value for key, value in entry.items() if not (value is None and key not in ("pattern", "reason"))}
    pattern = OverridesPattern(entry["pattern"].strip())
    pattern.index = index
    unknown = any(key not in ENTRY_KEYS for key in written)
    pattern.groups = frozenset(group for group, keys in GROUP_KEYS.items()
                               if unknown or any(key in written for key in keys))
    result = normalized_entry(dict(written, pattern=pattern), index, config.get("size") or {}, warn, "overrides")
    _drop_wrong_styles(result, f"overrides item {index} ('{pattern}')", warn, index)
    return result


def _drop_wrong_styles(result: Dict, where: str, warn, index: int = 1) -> None:
    """The style keys of an entry read by the very function that reads naming.<key> (config_naming): a value keeps
    what that function keeps (the valid alternatives of a|b); one it drops is dropped here, with its warning in the
    entry's words, so the level below applies and the entry still counts for the naming group"""
    from .config_naming import normalize_naming_styles
    styles = {key: result[key] for key in NAMING_STYLE_KEYS if key in result}
    kept = normalize_naming_styles(styles, lambda message: warn(_entry_style(
        message, f"{where}: {message.removeprefix('naming.')}".replace(", using the default value",
                                                                      f", {_NAMING_FALLBACK}"), index)))
    for key in styles:
        if key not in kept:
            del result[key]


def _entry_style(message, words: str, index: int) -> str:
    """words, an entry's warning on a style rewritten from message (config_naming's), with the key and place of the
    entry's own row beside them (config_keys.wrong), not the naming section's"""
    from .log import carried_from
    made = carried_from(message, words)
    key = getattr(message, "key", None)
    if key is not None:
        name = key.split(".", 1)[1]
        made.key, made.place = f"overrides[].{name}", ("overrides", index - 1, name)
    return made


def naming_entries(config: Dict) -> List[Dict]:
    """The entries of the top-level list that write a naming key, in order"""
    return [entry for entry in config.get("overrides") or []
            if isinstance(entry, dict) and NAMING in getattr(entry.get("pattern"), "groups", ())]


def naming_entry(config: Dict, rel: Optional[str]) -> Optional[Dict]:
    """The entry whose naming keys apply to the file at the project-relative path rel: the first that matches it and
    writes a naming key (None without a path, as check_naming without one)"""
    from .checkers.base import glob_match
    if not rel:
        return None
    return next((entry for entry in naming_entries(config) if glob_match(entry["pattern"], rel)), None)


def naming_overlaid(naming: Dict, entry: Optional[Dict]) -> Dict:
    """A file's naming settings with the style keys of its entry laid over them, key by key"""
    return {**naming, **{key: entry[key] for key in NAMING_STYLE_KEYS if key in (entry or {})}}


class SourcedNaming:
    """The naming checker of the files of one entry: the file's naming rules with the entry's style keys laid over
    them. A naming finding whose style key the entry sets ends by naming the entry, in the words of a size finding;
    a finding of another key takes its style from below and reads as without the entry (ruling D7). The checker
    names the key each finding was judged by (its rule, checkers.naming_languages.style_keyed)"""

    def __init__(self, checker, entry: Dict):
        self._checker, self._suffix = checker, f"; set by overrides '{entry['pattern']}'"
        self._keys = frozenset(key for key in NAMING_STYLE_KEYS if key in entry)

    def __getattr__(self, name: str):
        return getattr(self._checker, name)

    def check(self, *args, **kwargs):
        violations = self._checker.check(*args, **kwargs)
        for violation in violations:
            key = violation.__dict__.get(RULE, ("",))[0].removeprefix("naming.")
            if key in self._keys and not violation.message.endswith(self._suffix):
                violation.message += self._suffix
        return violations


def lists_as_read(config: Dict, size: Dict) -> Dict:
    """The size section (size, as the rules give it) and the per-path list under the key it was read from, a copy
    (generate_rules keeps them; question 41): size.overrides, or the top-level overrides list, its patterns plain"""
    size = copy.deepcopy(size)
    if not uses_overrides(config):
        return {"size": size}
    size.pop("overrides", None)  # the size group's entries; without other size keys each family's built-ins apply
    entries = [{key: str(value) if key == "pattern" else copy.deepcopy(value) for key, value in entry.items()}
               for entry in config["overrides"]]
    return {"size": size, "overrides": entries}
