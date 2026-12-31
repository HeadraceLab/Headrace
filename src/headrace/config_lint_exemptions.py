"""
Config lint exemptions - the rules check of the entries of exemptions (W19, ruling D2 of 2026-11-20)

A key of an entry that the entry does not read has no effect, so rules check names it; on an entry without checks
the loader drops the entry (a misspelt checks would exempt its files from every check) and says so itself. config_lint.lint_rules calls this module.
"""

from headrace.config_exemptions import EXEMPTION_ENTRY_KEYS
from headrace.config_own_keys import unknown_key


def lint_exemption_keys(raw: dict, add) -> None:
    """A warning for each key of an entry of exemptions (raw: the rules file as read) other than
    EXEMPTION_ENTRY_KEYS, the entry named by its position; an entry without checks that holds such a key is the
    loader's (config_exemptions.normalize_exemption drops it, an error of rules check), so not named twice"""
    entries = raw.get("exemptions")
    for index, entry in enumerate(entries if isinstance(entries, list) else [], 1):
        if isinstance(entry, dict) and "checks" not in entry:
            continue
        for key in entry if isinstance(entry, dict) else ():
            if unknown_key(key, EXEMPTION_ENTRY_KEYS):
                add("warning", f"unknown key '{key}' in exemptions item {index} has no effect")


def r_artifacts(root, config, index) -> list:
    """The files the r section's artifact rule reads (r.artifacts: a file with an artifact suffix, wherever it lies),
    walked with the scan's skip rules; empty without the section's artifacts (moved from cli_rules, now config_lint)"""
    from headrace.checkers.r_structure import misplaced_artifact
    from headrace.config_r import r_settings
    from headrace.source_walk import walk_source_files
    settings = r_settings(config)
    if settings is None or not isinstance(settings["artifacts"], dict):
        return []
    suffixes = {"allowed": [], "suffixes": settings["artifacts"].get("suffixes")}
    return [path for path in walk_source_files(root, None, gitignore=index)
            if misplaced_artifact(path, suffixes) is not None]
