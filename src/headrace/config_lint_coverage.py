"""
Config lint coverage - rules check's warnings on an item that leaves everything out (design K1, line C; the designer's
answer 5 (a) of 2026-12-19: "`**` and `*` may be meant, so a warning naming what they cover is the right form — the
silence, not the pattern, is the fault"; ledger row C04-5)

What an item covers is measured, never told by its spelling (the lead's ruling of 2026-12-19, part three): an entry of
`exemptions` or an item of `enforcement.ignore_patterns` covers every scanned file when it matches each file of the
walk rules check already makes (config_lint._lint_matches: the source files in scope), so `**`, `**/*`, `*` (a file
name) and `src/**` where every file lies under src are caught alike; nothing is covered when the walk finds no file.
An item of a list of names (naming.ignore, duplication.ignore, duplication.content.ignore,
forbidden_patterns.ignore_names, matched as fnmatch matches, config_lint._lint_ignore) covers every name when it
matches every non-empty string: by fnmatch's rules, exactly a pattern of `*` with at most one `?` (a name has one
character at least); a fixed character, a second `?` or a class leaves some name out (a class of every character is
not looked for).
"""
from typing import Callable, Dict, List, Sequence

from .visible import count_noun

# The words after the item of a list of names that covers every name
EVERY_NAME = "covers every name: the check reports no name"


def _every_file(n: int) -> str:
    return f"covers every scanned file ({count_noun(n, 'file')})"


def lint_exemptions_coverage(exemptions: Sequence[Dict], files: Sequence[str], add: Callable) -> None:
    """A warning for each entry of exemptions that matches every file of files (the scanned files in scope), naming
    what it leaves out: every check (an entry without checks), or the checks it names"""
    from .config import exemption_reason
    if not files:
        return
    for entry in exemptions:
        if all(exemption_reason([entry], path) is not None for path in files):
            what = ("no file is checked" if "checks" not in entry
                    else f"the checks it names ({', '.join(entry['checks'])}) run for no file")
            add("warning", f"exemption '{entry['pattern']}' {_every_file(len(files))}: {what}")


def lint_ignore_patterns_coverage(patterns: Sequence[str], files: Sequence[str], add: Callable) -> None:
    """A warning for each item of enforcement.ignore_patterns that matches every file of files, as every entry point
    matches it (checkers.base.ignore_pattern_matches)"""
    from .checkers.base import ignore_pattern_matches
    if not files:
        return
    for item in patterns:
        if all(ignore_pattern_matches(item, path) for path in files):
            add("warning", f"ignore_patterns '{item}' {_every_file(len(files))}: no file is checked")


def covers_every_name(pattern: str) -> bool:
    """Whether an fnmatch pattern matches every name (every non-empty string): it is made of * and at most one ?, and
    holds one * at least unless it is a lone ? (which matches the names of one character only)"""
    stars = pattern.count("*")
    marks = pattern.count("?")
    return stars + marks == len(pattern) and stars > 0 and marks <= 1


def name_coverage_warnings(section: str, patterns: List[str], add: Callable, prefix: str = "") -> None:
    """A warning for each item of the list of names of section (its key named after prefix) that covers every name"""
    for pattern in patterns:
        if covers_every_name(pattern):
            add("warning", f"{prefix}{section} pattern '{pattern}' {EVERY_NAME}")
