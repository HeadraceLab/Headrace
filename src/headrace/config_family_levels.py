"""
Config family levels - the level a message of family rules names (the designer's second reply, G8; third reply, D2
point 5 and D3 point 13; R3-12 with the lead's reading 3 and rulings)

Every message that family rules produce and that names a level names the one the value really comes from: "the
shared rules" only where the shared rules set the value and it reaches the family, otherwise "the built-in defaults".
A key with a value (shared_sets) is judged as rules_for_path names its source; a key family rules may not hold
(shared only) by whether the shared file sets it (raw_sets); a set of keys (a section, an entry, a whole family file,
the languages section) by keys_level: the shared rules when every key of the set comes from them, the built-in
defaults when none does, and both levels, with the pointer to rules check --families, otherwise.

Which keys family rules as written set (source_keys, moved here from config_keys when that module was at the size
limit of the time) is the one rule of what is a source of family rules, read by the loader, the family files, the
lint, the deviations and init. This module imports only config_form, config_keys and languages, so config_family and
config_family_files can both use it (its functions import config_second_opinion's section name when they run).

What a key family rules may not hold names as in effect when it is not read (not_read_words, moved here from
config_family at its ceiling): a value its level, a section the section, the second opinion itself (IN_EFFECT_WORDS).
(The per-path limits written in family rules, in either form, are a refusal since the designer's letter 6 (b) of
2026-12-22, so the words that named the form the shared rules use, ruling L3 of q41, are gone.)
"""

from typing import Dict, Iterable, Optional, Tuple

from .config_form import appended
from .config_keys import FAMILY_SECTIONS, KEY_PATHS, family_keys, reaches, row
from .languages import FAMILY_NAMES

SHARED_RULES, BUILT_IN_DEFAULTS = "the shared rules", "the built-in defaults"
# The level of a set of keys of which some come from the shared rules and some from the built-in defaults
BOTH_LEVELS = "the shared rules and the built-in defaults (key by key: headrace rules check --families)"


# The end of every message naming the level in effect of a key that is not read (SHARED_ONLY, r in another family)
LEVEL_IN_EFFECT = "the level in effect is the shared rules"
# The kinds of the key table whose value holds keys, a section's: a mapping, a list of entries, the family rules of
# languages (the lead's ruling on N2 of the review of tail-5); every other kind is a value
SECTION_KINDS = ("mapping", "list", "family rules")
# What a key family rules may not hold names as in effect, by what the key is, where the shared rules set it and where
# they do not ({key}: its path): a value names the level, a section is named as a section, the second opinion as
# itself (the lead's rulings on second-opinion and on tail-5 item 5)
IN_EFFECT_WORDS = {
    "value": (LEVEL_IN_EFFECT, "the level in effect is the built-in defaults"),
    "section": ("the {key} section in effect is that of the shared rules",
                "the {key} section in effect is that of the built-in defaults"),
    "second_opinion": ("the second opinion in effect is that of the shared rules", "no second opinion is in effect"),
}
# The layers: with a shared rules file that writes none, no layers are configured and the layer check is off; the
# built-in layers are in effect only where no rules file is read (CONFIG.md, section 1; the designer's condition on his
# letter 6 (b) of 2026-12-22: a note that names a wrong source is worse than no note)
NO_LAYERS_IN_EFFECT = "no layers are configured, so the layer dependency check is off"


def in_effect_words(key: str, shared: bool) -> str:
    """What a shared-only key (its path) met in family rules names as in effect (IN_EFFECT_WORDS): shared, whether
    the shared rules set it; a section is a key whose value holds keys, by the table's kind (SECTION_KINDS)"""
    from .config_second_opinion import SECTION as SECOND_OPINION
    kind = "second_opinion" if key == SECOND_OPINION else \
        "section" if key in KEY_PATHS and row(key).kind in SECTION_KINDS else "value"
    return IN_EFFECT_WORDS[kind][0 if shared else 1].format(key=key)


def not_read_words(lead: str, key: str, message: str, shared) -> str:
    """message, which says that key (a path; lead before it) of family rules is not read and ends with LEVEL_IN_EFFECT,
    ending with what is in effect instead: in_effect_words, by whether the shared file sets the key; for the layers
    beside a shared file that writes none, NO_LAYERS_IN_EFFECT"""
    if key == "layers" and shared is not None and not raw_sets(shared, key):
        return message[:-len(LEVEL_IN_EFFECT)] + NO_LAYERS_IN_EFFECT
    return message[:-len(LEVEL_IN_EFFECT)] + in_effect_words(key, raw_sets(shared, key))


def _reaches(section: str, key: str, family: Optional[str], primary_family: Optional[str]) -> bool:
    """Whether the shared value of section.key reaches a file of family (the table's reach column; a key without a
    reach, such as a key of r the table does not hold, reaches every family)"""
    reach = row(f"{section}.{key}").reach if f"{section}.{key}" in KEY_PATHS else None
    return reach is None or reaches(reach, family, primary_family)


def shared_sets(config: Dict, path: str, family: Optional[str], primary_family: Optional[str],
                shared=True) -> bool:
    """Whether the shared rules (config's sections, when a shared file was read: shared is not None and not False) set
    the value of path (section.key) and it reaches a file of family, as rules_for_path names the source of the key"""
    section, key = path.split(".", 1)
    values = config.get(section) if shared is not None and shared is not False else None
    if not isinstance(values, dict) or key not in values:
        return False
    written = getattr(values, "written", None) if section == "r" else None
    return (written is None or key in written) and _reaches(section, key, family, primary_family)


def raw_sets(raw: Optional[Dict], path: str) -> bool:
    """Whether the shared file as read (raw, None without one) sets path (dotted), with a value: the level of a key
    family rules may not hold, which the loader holds in any case (scan) or not at all"""
    value = raw
    for part in path.split("."):
        if not isinstance(value, dict) or value.get(part) is None:
            return False
        value = value[part]
    return True


def family_paths(family: str, sections: Iterable[str] = FAMILY_SECTIONS) -> Tuple[str, ...]:
    """The keys (section.key) of sections that family rules may hold and that have an effect for family"""
    return tuple(f"{section}.{key}" for section in sections for key in family_keys(section)
                 if family in row(f"{section}.{key}").families)


def keys_level(config: Dict, pairs, primary_family: Optional[str], shared) -> str:
    """The level of a set of keys, pairs of (family, path): SHARED_RULES when the shared rules set every one and it
    reaches the family, BUILT_IN_DEFAULTS when none, BOTH_LEVELS otherwise"""
    found = {shared_sets(config, path, family, primary_family, shared) for family, path in pairs}
    return SHARED_RULES if found == {True} else BUILT_IN_DEFAULTS if True not in found else BOTH_LEVELS


def section_level(config: Dict, family: str, primary_family: Optional[str], shared,
                  sections: Iterable[str] = FAMILY_SECTIONS) -> str:
    """keys_level of the keys of family's sections (all of them: the whole entry or file)"""
    return keys_level(config, [(family, path) for path in family_paths(family, sections)], primary_family, shared)


def all_families_level(config: Dict, primary_family: Optional[str], shared) -> str:
    """keys_level of every family's keys: the level of a languages section that cannot be read"""
    return keys_level(config, [(family, path) for family in FAMILY_NAMES for path in family_paths(family)],
                      primary_family, shared)


def source_keys(family: str, rules) -> Tuple[str, ...]:
    """The keys (section.key, in the order of the key table) that rules, a family's rules as written (a languages entry
    or a family file's mapping), set and that are allowed in family rules and have an effect for family (the table's
    columns scope and families), valid or not, a key with no value included (the key is present), but not an empty
    append form ({append: []}), which adds nothing and is no line (the designer's note on reading 14 of 2026-12-03).
    The one rule of what is a source of family rules: one that can be read and sets such a key (the designer's third
    reply, R3-00)"""
    if not isinstance(rules, dict):
        return ()
    return tuple(f"{section}.{name}" for section in FAMILY_SECTIONS if isinstance(rules.get(section), dict)
                 for name in family_keys(section)
                 if name in rules[section] and family in row(f"{section}.{name}").families
                 and appended(rules[section][name]) != [])


def is_source(family: str, rules) -> bool:
    """Whether rules (as written, None when they cannot be read) are a source of the family's rules (source_keys)"""
    return bool(source_keys(family, rules))
