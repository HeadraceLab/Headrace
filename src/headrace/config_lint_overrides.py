"""
Config lint overrides - the findings of rules check on the per-path lists (the designer's answer 41; design-rules-forms
section 2, rulings D4 and D5): the top-level overrides list entry by entry, size.overrides as before, and which of the
two is read

When the top-level list is used (config_overrides.uses_overrides) and size.overrides is written too, size.overrides is
not read, an error, and it is not linted. Otherwise size.overrides is linted as before (config_lint), its keyless entry
described as it applies (D4), and a deprecated key that is written gets its info line (config_deprecated).
"""

from typing import List, Optional

from headrace.checkers.base import glob_match, language_for_path
from headrace.config_keys import children, row
from headrace.config_lint_globs import glob_names_nothing
from headrace.config_lint_layers import COMMA_IN_LIST_ITEM, GITIGNORE_EXEMPTION_HINT
from headrace.config_own_keys import unknown_key
from headrace.config_overrides import BOTH_LISTS, GROUP_KEYS, NAMING, SIZE, uses_overrides
from headrace.languages import language_family

NO_GROUP_KEY = "sets no size or naming key and has no effect"
_ENTRY_KEYS = children("overrides[]")


def lint_lists(raw: dict, add, shown: str = "") -> None:
    """Which list is read: with both written, the error; with size.overrides alone, the info line of each deprecated
    key written (one, size.overrides), after the file it is in (rules file <shown>: ...), as for every line on a
    deprecated key (config_renamed)"""
    from headrace.config_deprecated import deprecation_line, written_deprecated
    size = raw.get("size")
    if uses_overrides(raw) and isinstance(size, dict) and size.get("overrides") is not None:
        add("error", BOTH_LISTS)
        return
    for entry in written_deprecated(raw):
        add("info", (f"rules file {shown}: " if shown else "") + deprecation_line(entry))


def lint_overrides(config: dict, files: tuple, dropped: Optional[List[str]], shown: str, scanning, add,
                   lint_styles=None, root=None) -> None:
    """The entries of the top-level list, in order: an info line with each entry's keys by group; a key no entry reads;
    a pattern with a comma that matches no file; one that matches no scanned file in scope, or whose files earlier
    entries take for every group it writes (or for one, named); an entry with no key of either group; a key that has
    an effect for no file it matches. files: (every source file, those in scope)"""
    every_file, in_scope = files
    taken = {SIZE: set(), NAMING: set()}
    for entry in config.get("overrides") or []:
        pattern = entry["pattern"]
        groups = [group for group in (SIZE, NAMING) if group in pattern.groups]
        if groups:
            add("info", f"overrides '{pattern}' sets " + "; ".join(
                f"{group}: {', '.join(key for key in GROUP_KEYS[group] if key in entry) or 'no valid key'}"
                for group in groups))
        overrides_entry_keys(entry, shown, add)
        if lint_styles is not None:  # each alternative of a style, as under naming.<key> (config_lint's own lint)
            lint_styles(entry, f"overrides item {pattern.index} ('{pattern}'): ", add, "error", "")
        if "," in pattern and not any(glob_match(pattern, path) for path in every_file):
            add("warning", f"overrides '{pattern}': {COMMA_IN_LIST_ITEM}")
        matched = {path for path in in_scope if glob_match(pattern, path)}
        if not matched and glob_names_nothing(pattern, root, "overrides[].pattern"):
            pass  # config_lint_globs says it (the lead's ruling of 2026-12-01)
        elif not matched:
            hint = GITIGNORE_EXEMPTION_HINT if any(glob_match(pattern, path) for path in dropped or ()) else ""
            add("warning", f"overrides '{pattern}' matches no scanned file{hint}")
        else:
            _shadowed(pattern, groups, matched, taken, add)
            _without_effect(entry, matched, scanning, add)
        for group in groups:
            taken[group] |= matched
        if not groups:
            add("warning", f"overrides '{pattern}' {NO_GROUP_KEY}")


def overrides_entry_keys(entry, shown: str, add) -> None:
    """A key of an entry of the top-level overrides list that no entry reads (it counts the entry for both groups,
    ruling L1)"""
    for key in entry:
        if unknown_key(key, _ENTRY_KEYS):
            add("warning", f"unknown key '{key}' in overrides item '{entry['pattern']}' of {shown}"
                           " has no effect, and no later entry applies to its files")


def _shadowed(pattern: str, groups: list, matched: set, taken: dict, add) -> None:
    """The warning of an entry whose files earlier entries take: in every group it writes, as size.overrides words
    it; in some of them, naming those"""
    hidden = [group for group in groups if matched <= taken[group]]
    if hidden and hidden == groups:
        add("warning", f"overrides '{pattern}': every file it matches is matched by an earlier override, so it has no "
                       "effect")
    for group in hidden if hidden != groups else ():
        add("warning", f"overrides '{pattern}': every file it matches is matched by an earlier override that sets a "
                       f"{group} key, so its {group} keys have no effect")


def _without_effect(entry: dict, matched: set, scanning, add) -> None:
    """A key of the entry that has an effect for no family of the files it matches (macros over Python files): once"""
    families = {language_family(language) for language in (language_for_path(path, scanning.languages,
                                                                              scanning.cpp_roots) for path in matched)
                if language}
    for group in (SIZE, NAMING):  # a group is named as the section of its keys, whose rows give the families
        for key in GROUP_KEYS[group]:
            if key in entry and families and not families & set(row(f"{group}.{key}").families):
                add("warning", f"overrides '{entry['pattern']}': {key} has no effect for any file it matches")
