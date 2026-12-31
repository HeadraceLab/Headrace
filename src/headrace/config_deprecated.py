"""
Config deprecated - the deprecation entries of the table of keys (the lead's ruling on the designer's answers 41 and
32 of 2026-11-27; in the manner of core_result_fields.DEPRECATED for the result fields)

A key of the rules file that is still read for one tag and then removed (the designer's rule 4: add first, keep the
old one tag, remove at an announced change) has one entry here: its path in the table (config_keys.ROWS, where its
row stays until the removal, or config_keys.RENAMED_ROWS for a renamed section), the path that replaces it (None: no
replacement) and what reads it meanwhile. Derived from the entries: the info line of rules check for a written key
(deprecation_line, once per written key whose parent is not itself deprecated), the schema's deprecated mark
(config_schema), the deprecated rows of CONFIG.md and the tests (tests/test_config_deprecated.py). To deprecate a key,
add its entry (and one for each key below it, as the rows of size.overrides have); everything else follows.
"""

from typing import NamedTuple, Optional, Tuple

from .config_keys import RENAMED, RENAMED_ROWS, ROWS, row


class DeprecatedKey(NamedTuple):
    old: str  # the key's path in the table
    new: Optional[str]  # the path that replaces it, None: no replacement
    reads: str  # what reads the old key meanwhile


def _renamed(path: str) -> str:
    """The path of a renamed section's key under the new name (config_keys.RENAMED)"""
    section, _, rest = path.partition(".")
    return RENAMED[section] + (f".{rest}" if rest else "")


# size.overrides and the keys of its entries: the top-level overrides list replaces them (answer 41); until the next
# tag the loader reads them exactly as before when overrides is not used (ruling D4)
_SIZE_OVERRIDES = tuple(key.path for key in ROWS
                        if key.path == "size.overrides" or key.path.startswith("size.overrides[]."))
DEPRECATED_KEYS: Tuple[DeprecatedKey, ...] = tuple(
    DeprecatedKey(path, path.replace("size.overrides", "overrides", 1),
                  "read exactly as before, unless the top-level overrides list is used") for path in _SIZE_OVERRIDES) \
    + tuple(DeprecatedKey(key.path, _renamed(key.path),  # a renamed section and each key of it (answer 32)
                          f"read as {_renamed(key.path)}, unless {_renamed(key.path.split('.')[0])} is written as a "
                          "mapping in the same place") for key in RENAMED_ROWS)


def deprecated_entry(path: str) -> Optional[DeprecatedKey]:
    """The deprecation entry of a key, None when the key is not deprecated"""
    return next((entry for entry in DEPRECATED_KEYS if entry.old == path), None)


def deprecation_line(entry: DeprecatedKey, place: str = "") -> str:
    """The info line of rules check for a written deprecated key: until when it is read and what to write instead;
    place: where family rules hold the key (languages.<family>. for a languages entry), "" in a file's top level"""
    if entry.new is None:
        return f"{place}{entry.old} is read until the next tag and has no replacement"
    what = "the list" if row(entry.old).kind == "list" else "the key"
    if place:
        return f"{place}{entry.old} is read until the next tag; write {what} as {place}{entry.new}"
    where = "the top-level key" if "." not in entry.new.split("[]")[0] else "the key"
    return f"{entry.old} is read until the next tag; write {what} as {where} {entry.new}"


def written_deprecated(raw) -> Tuple[DeprecatedKey, ...]:
    """The entries of the deprecated keys raw (a rules file's mapping as written) holds with a value, a key of a list
    entry or of a deprecated section not separately (its list or section is named), in the order of the entries"""
    found = []
    for entry in DEPRECATED_KEYS:
        if "[]" in entry.old or ("." in entry.old and deprecated_entry(entry.old.rsplit(".", 1)[0]) is not None):
            continue
        node = raw
        for part in entry.old.split("."):
            node = node.get(part) if isinstance(node, dict) else None
        if node is not None:
            found.append(entry)
    return tuple(found)
