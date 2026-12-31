"""
CLI report languages - what the reports and the output of check say about several project languages: the Languages
line (the languages whose files are checked, the primary marked) and the sub-projects per family

Split out of cli_report.py, which re-exports every name (final check L12).
"""
from headrace.languages import languages_text
from headrace.visible import visible
# What the summary of check <dir> reads of several project languages, moved with the directory result to
# core_directory_summary (stream dir-move of 2026-11-29) and re-exported here
from headrace.core_directory_summary import (_several_languages, _subproject_roots,  # noqa: F401  (moved)
                                           PRIMARY_OWN_LANGUAGES, _checked_languages)


def marked(name: str, primary: str, scan_result) -> str:
    """A language as the Languages lines name it: "(primary)" after the primary, and with scan.detect_by_files true
    "(detected)" after a language the scan took from the files (the designer's answer 31): "go (detected)",
    "javascript (primary, detected)"""
    marks = [word for word, holds in (("primary", name == primary),
                                      ("detected", (scan_result.get("language_marks") or {}).get(name) == "detected"))
             if holds]
    return f"{name} ({', '.join(marks)})" if marks else name


def _languages_words(scan_result) -> str:
    """The report's Languages words (_checked_languages): languages_text, or each language marked (marked) when the
    scan carries language_marks"""
    names = _checked_languages(scan_result)
    if scan_result.get("language_marks") is None:
        return languages_text(names)
    return ", ".join(marked(name, names[0], scan_result) for name in names)


def _language_item(guard, scan_result) -> str:
    """The Markdown overview line of the language: "- **Language**: python", or with several project languages
    "- **Languages**: python (primary), go, rust, javascript" (_checked_languages)."""
    if _several_languages(scan_result):
        return f"- **Languages**: {_languages_words(scan_result)}"
    return f"- **Language**: {guard.language}"


def _language_paragraph(guard, scan_result, esc) -> str:
    """The HTML counterpart of _language_item"""
    if _several_languages(scan_result):
        return f"<p><strong>Languages</strong>: {esc(_languages_words(scan_result))}</p>"
    return f"<p><strong>Language</strong>: {esc(guard.language)}</p>"


def _subproject_rows(scan_result):
    """(family, root, manifest) of each sub-project, with several project languages only"""
    if not _several_languages(scan_result):
        return []
    return [(family, entry.get("root", ""), entry.get("manifest", ""))
            for family, entries in _subproject_roots(scan_result).items() for entry in entries]


def _subproject_lines(scan_result) -> list:
    """The Markdown "Sub-projects" section (none with one project language or without sub-projects)"""
    rows = _subproject_rows(scan_result)
    if not rows:
        return []
    return (["## Sub-projects\n", "| Family | Root | Manifest |", "|--------|------|----------|"]
            + [visible(f"| {family} | {root} | {manifest} |") for family, root, manifest in rows] + [""])


def _subproject_table(scan_result, esc) -> str:
    """The HTML "Sub-projects" table (empty with one project language or without sub-projects)"""
    rows = _subproject_rows(scan_result)
    if not rows:
        return ""
    cells = "".join(f"        <tr><td>{esc(family)}</td><td>{esc(root)}</td><td>{esc(manifest)}</td></tr>\n"
                    for family, root, manifest in rows)
    return ("    <h2>Sub-projects</h2>\n    <table>\n        <tr><th>Family</th><th>Root</th><th>Manifest</th></tr>\n"
            f"{cells}    </table>\n")
