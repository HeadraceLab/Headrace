"""
Config own keys - the one answer to "is this key of the rules unknown?": a key the table of keys (config_keys) does
not name at its level, unless it is the project's own, a key that begins with x- or . (a YAML anchor, a note to itself,
another tool's key), which is never reported (the designer's answer 7 (a) of 2026-12-08: "so that a typo is seen and a
convention is not nagged")

The rule (the lead's ruling of 2026-12-09 on that sentence): where the keys of a mapping are Headrace's own words (a
level of the table of keys, the families under languages, the kinds under size.severity, the form {append: [...]}, a
switch entry's id and enabled, a mapping of the r section), a key that begins with x- or . is the project's own: it is
not read, it is not reported (no warning of rules check, no note of a result; the JSON schema admits it by the one
pattern made of OWN_KEY_PREFIXES, config_schema_kinds.OWN_KEYS), and it does not change how the rest of the mapping is
read (without_own_keys). Where the keys or values are the project's own names (a layer's name, a path, a package),
every one is data and nothing here is asked.

Every reader that reports an unknown key asks here (unknown_key): rules check's lint of the rules files and the
enforcement configuration, the r section's loader, and so the notes of a result (config_lint.unknown_key_notes); every
reader that judges a mapping of Headrace's words by its keys reads it without the project's own (without_own_keys).
"""

from typing import Any, Container

# The beginnings of a key the project writes for itself
OWN_KEY_PREFIXES = ("x-", ".")


def own_key(key: Any) -> bool:
    """Whether key is the project's own: a string that begins with OWN_KEY_PREFIXES"""
    return isinstance(key, str) and key.startswith(OWN_KEY_PREFIXES)


def unknown_key(key: Any, known: Container) -> bool:
    """Whether key, a key of a mapping whose keys are known (from the table), is unknown: not known, and not the
    project's own (own_key)"""
    return key not in known and not own_key(key)


def without_own_keys(mapping: Any) -> Any:
    """A mapping of Headrace's words as its reader judges it: without the project's own keys (own_key), in its order;
    any other value as it is"""
    if not isinstance(mapping, dict) or not any(own_key(key) for key in mapping):
        return mapping
    return {key: value for key, value in mapping.items() if not own_key(key)}
