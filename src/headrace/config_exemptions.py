"""
Config exemptions - the entries of the top-level exemptions of the rules file, and which checks they exempt a file from

An entry is a mapping with pattern (one glob), reason (a non-empty string) and, optionally, checks: a non-empty list
of the check names of EXEMPTIBLE_CHECKS (W19, rulings D1-D3 of 2026-11-20). An entry without checks exempts its files
from every check; several entries that match one file exempt it from the union of what they name, and the reason
shown for a check is that of the first entry that names it.
"""

from typing import Any, Dict, Iterable, List, Optional

from .checkers.base import glob_match
from .config_keys import children
from .core_findings import BUILT_IN_EXEMPTIBLE, EXEMPTIBLE, NOTE_PREFIXES
from .result_notes import COMMIT_STEP, OLD_SIDE, STATED_RULES
from .visible import value_kind

# The checks an exemption can name: the violation types a file's checks give (ruling D1; parse_error, path and file
# cannot be exempted), in the order of the checks: the exemptible kinds of the table (core_findings)
EXEMPTIBLE_CHECKS = EXEMPTIBLE
# The keys an entry of exemptions reads (rules check warns about any other, ruling D2; the table of keys, config_keys)
EXEMPTION_ENTRY_KEYS = children("exemptions[]")


_kind = value_kind  # what was given, in the one vocabulary of the messages (visible.value_kind)


def _checks_problem(checks: Any) -> Optional[str]:
    """Why checks is not a non-empty list of known check names, or None"""
    if not isinstance(checks, list) or not checks:
        return f"checks should be a non-empty list of check names, not {_kind(checks)}"
    for index, name in enumerate(checks, 1):
        if not isinstance(name, str):
            return f"checks item {index} should be a check name, not {_kind(name)}"
        if name.strip() not in EXEMPTIBLE_CHECKS:
            return f"unknown check '{name.strip()}' in checks (known checks: {', '.join(EXEMPTIBLE_CHECKS)})"
    return None


def normalize_exemption(index: int, entry: Any, warn) -> Optional[Dict]:
    """One entry of exemptions (index counts from 1): {"pattern", "reason"} stripped of surrounding whitespace, with
    "checks" (the names in their first order, each once) when the entry gives it; None, with a warning, for an entry
    that is not a mapping, has no pattern (a string with more than commas and blanks; it is not split on commas) or no
    reason (a non-empty string), whose checks is not a non-empty list of known names, or that has no checks and holds
    a key it does not read (a misspelt checks would exempt its files from every check: the strict side is no
    exemption; C04-5, the designer's answer 5 (a) of 2026-12-19), so that every exemption in effect states why the
    file is exempt and from what"""
    if not isinstance(entry, dict):
        warn(f"exemptions item {index} should be a mapping with pattern and reason, skipped")
        return None
    pattern = entry.get("pattern")
    if not isinstance(pattern, str) or not pattern.replace(",", "").strip():  # as config_normalize._holds_a_glob
        warn(f"exemptions item {index} is missing pattern (string), skipped")
        return None
    reason = entry.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        warn(f"exemption {pattern.strip()} has no reason, skipped")
        return None
    result = {"pattern": pattern.strip(), "reason": reason.strip()}
    from .config_own_keys import unknown_key
    unread = [key for key in entry if unknown_key(key, EXEMPTION_ENTRY_KEYS)]
    if "checks" not in entry and unread:  # a misspelt checks would exempt from every check (C04-5, answer 5 (a))
        from .config_keys import wrong
        warn(wrong(f"exemption {pattern.strip()}: '{unread[0]}' is no key of an entry, and without checks the entry "
                   "would exempt its files from every check, skipped", "exemptions[].checks", entry.get(unread[0]),
                   ("exemptions", index - 1, unread[0]), "checks, a list of check names"))
        return None
    if "checks" in entry:
        problem = _checks_problem(entry["checks"])
        if problem is not None:
            warn(f"exemption {pattern.strip()}: {problem}, skipped")
            return None
        result["checks"] = list(dict.fromkeys(name.strip() for name in entry["checks"]))
    return result


# The note a check a file is exempt from leaves in skipped_checks (ruling D4), in place of the check's own notes
EXEMPT_CHECK_NOTE = "{check} (file exempt from this check: {reason})"
# The beginnings of the skipped_checks notes each check gives of itself (core_skips, skip_notes, r_globals), for every
# name of EXEMPTIBLE_CHECKS in its order (an empty tuple: the check gives no note of its own): an exempted check
# leaves only its exemption note (ruling D4, rework RW9); the table's note prefixes (core_findings)
CHECK_NOTE_PREFIXES = NOTE_PREFIXES


def exempt_checks(exemptions: Iterable[Dict], rel: str) -> Dict[str, str]:
    """check name -> reason of the checks the exemptions that match the project-relative path rel exempt it from, in
    the order of EXEMPTIBLE_CHECKS: the union of what the matching entries name (an entry without checks names every
    check), each with the reason of the first entry that names it (ruling D3); empty when none matches"""
    found: Dict[str, str] = {}
    for exemption in exemptions or []:
        if glob_match(exemption["pattern"], rel):
            for check in exemption.get("checks") or EXEMPTIBLE_CHECKS:
                found.setdefault(check, exemption["reason"])
    return {check: found[check] for check in EXEMPTIBLE_CHECKS if check in found}


def _every_built_in(found: Dict[str, str], opinion: bool = False) -> bool:
    """Whether found (exempt_checks) holds every check: every check of the built-in engine and, in a project whose
    rules name a second opinion (opinion), the opinion too (the lead's ruling of 2026-11-30: an entry silences the
    opinion only without checks or when its checks name it, design 1.2); such a file is not checked at all"""
    return all(check in found for check in BUILT_IN_EXEMPTIBLE) and (not opinion or "second_opinion" in found)


def full_exemption_reason(exemptions: Iterable[Dict], rel: str, opinion: bool = False) -> Optional[str]:
    """The reason of a file (project-relative path rel) that the matching exemptions together exempt from every check:
    that of the first matching entry without checks, else that of the first matching entry; None when the file is
    exempt from some checks or none"""
    exemptions = list(exemptions or [])
    if not _every_built_in(exempt_checks(exemptions, rel), opinion):
        return None
    matching = [exemption for exemption in exemptions if glob_match(exemption["pattern"], rel)]
    return next((exemption["reason"] for exemption in matching if "checks" not in exemption), matching[0]["reason"])


def partial_exemption(exemptions: Iterable[Dict], rel: str, opinion: bool = False) -> Dict[str, str]:
    """exempt_checks of a file exempt from some checks but not every one; empty otherwise (a file exempt from every
    check is not checked at all)"""
    if not any("checks" in exemption for exemption in exemptions or []):
        return {}
    found = exempt_checks(exemptions, rel)
    return found if not _every_built_in(found, opinion) else {}


def exempt_cut(partial: Dict[str, str], record) -> bool:
    """Whether the checks a file is exempt from (partial_exemption) cover the cut record (result_notes.Cut): each check
    it leaves short, by its KIND name, is one of them. A cut of every check (no check named) is never covered: a file
    exempt from every check is not checked at all. Nor is the record of a commit-time cycle step that did not run
    (COMMIT_STEP): an exemption speaks of cycles that are found, and does not say that the only judge of new ones may be
    missing with no word (the designer's answers of 2026-12-24 and 2026-12-26); nor the record of one that cannot tell an old
    cycle from a new one, for the same reason (OLD_SIDE; his letter of 2026-12-27); nor the record of an entry of import_roots or
    installed_names (STATED_RULES: one record speaks for many files; his letter of 2026-12-28). By the names, never by the words of the note (the prefixes of
    CHECK_NOTE_PREFIXES are for the notes that are not cuts)"""
    return (record.rule not in (COMMIT_STEP, OLD_SIDE, *STATED_RULES) and bool(record.checks)
            and all(check in partial for check in record.checks))


def exempt_notes(partial: Dict[str, str], skipped: List[str]) -> List[str]:
    """skipped without the notes of the checks of partial (partial_exemption) and with one EXEMPT_CHECK_NOTE for each
    of them, in their order, each once"""
    prefixes = tuple(prefix for check in partial for prefix in CHECK_NOTE_PREFIXES.get(check, ()))
    kept = [note for note in skipped if not (prefixes and str(note).startswith(prefixes))]
    notes = [EXEMPT_CHECK_NOTE.format(check=check, reason=" ".join(reason.split()))
             for check, reason in partial.items()]
    return kept + [note for note in notes if note not in kept]
