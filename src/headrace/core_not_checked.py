"""
Core not checked - the counts and the verdict words of the files no check ran for, shared by check <dir>, report and
pre-commit (rework RV of 2026-11-13, rulings RV2 to RV4): a result no check ran for has the risk level "not_checked"
(ruling RV5); its kind names it in the counts, and its reason in a verdict.

Moved out of the command line (cli_not_checked, which re-exports every name) with the directory result, so that the
MCP tools may use it as well (stream dir-move of 2026-11-29).
"""
from typing import Dict, Iterable

from headrace.visible import verb_for
from headrace.utils import count_noun

# The verdict of a directory under which no file was checked, and the line of the files no check ran for
NOTHING_CHECKED = "⏭️ not checked: no file under {path} was checked"
NOT_CHECKED_COUNT = "{files} not checked ({kinds})"
# What a refusal of a file adds when no check ran for it: a rule whose threshold is 0 acts on every file, and "0/100"
# must not read as a verdict (the designer's note on reading 2 of 2026-11-29), in the enforcement messages, the line
# pre-commit prints per file and the listing of check <dir>
NOT_CHECKED_SAID = "; the file was not checked"
NOT_CHECKED_LISTED = " (not checked)"
# The kind of a result for which no check ran, by the start of its skipped_checks note (the first that matches); a
# note none of them starts gives NO_CHECKS_KIND (a file of a type no language of the project reads)
NO_CHECKS_KIND = "no checks for its type"
# The kind of a file under a directory the scan skips, which the pre-commit check names (D1-q)
SKIPPED_DIRECTORY_KIND = "under a skipped directory"
# The kind of a file outside the scope in every count of the files not checked: one word, read by the counts, the
# baseline's reasons and the SARIF log (the review's L7); its note is core_scope.OUTSIDE_SCOPE_NOTE
OUTSIDE_SCOPE_KIND = "outside the scope"
# The kind of a file that the run does not check and names for one line alone, its first note: the dependency cycle check
# of the commit did not run for it, a changed file, or did not run at all (cli_cycles.note_the_rest)
NAMED_ALONE_KIND = "not among the files checked"
_NAMED_ALONE_START = "the dependency cycle check of "
# The same where no file can be named and the result is of a directory, by its summary: counted as a path, never as a file
NAMED_PATH_KIND = "no file to name"
NAMED_PATH_SUMMARY = "\u23ed\ufe0f not checked: the path {path}"


def _kinds():
    from headrace.core_scope import IGNORE_PATTERNS_NOTE, OUTSIDE_SCOPE_NOTE
    from headrace.skip_notes import GITIGNORED_FILE_NOTE, MINIFIED_FILE_SKIP, SWIFT_MANIFEST_NOTE
    return ((OUTSIDE_SCOPE_NOTE, OUTSIDE_SCOPE_KIND), (GITIGNORED_FILE_NOTE, "ignored by .gitignore"),
            ("file under a directory the scan skips", SKIPPED_DIRECTORY_KIND), ("file exempt:", "exempt"),
            (IGNORE_PATTERNS_NOTE, "ignore_patterns"), (MINIFIED_FILE_SKIP, "minified"),
            (SWIFT_MANIFEST_NOTE, "package manifest"), (_NAMED_ALONE_START, NAMED_ALONE_KIND))


def _field(result, key, default=None):
    """A field of a check result, or of report's dictionary of one"""
    return result.get(key, default) if isinstance(result, dict) else getattr(result, key, default)


def is_not_checked(result) -> bool:
    """Whether no check ran for the result: its risk level is skip_notes.NOT_CHECKED_LEVEL (ruling RV5)"""
    from headrace.skip_notes import NOT_CHECKED_LEVEL
    return _field(result, "risk_level") == NOT_CHECKED_LEVEL


def not_checked_kind(result) -> str:
    """The kind of a result no check ran for, as the count of NOT_CHECKED_COUNT names it ("exempt",
    "ignore_patterns", "under a skipped directory", ...)"""
    # the whole summary, with the result's own file: a file may be named as the summary of a path begins
    if _field(result, "summary") == NAMED_PATH_SUMMARY.format(path=_field(result, "file")):
        return NAMED_PATH_KIND
    notes = _field(result, "skipped_checks") or []
    note = notes[0] if notes else ""
    return next((kind for start, kind in _kinds() if note.startswith(start)), NO_CHECKS_KIND)


def not_checked_reason(result) -> str:
    """The reason in the summary of a result no check ran for: the <reason> of "⏭️ not checked, <reason>: <path>",
    "exempt from checks (<reason>)" and "exempted from checks by ignore_patterns"; "" for another summary"""
    from headrace.core_rules_file import without_failing  # the failing words of a file the finding holds back
    summary, file = str(_field(result, "summary", "") or ""), str(_field(result, "file", "") or "")
    summary = without_failing(result, summary)
    start, end = "⏭️ not checked, ", f": {file}"
    if summary.startswith(start) and summary.endswith(end):
        return summary[len(start):-len(end)]
    if summary.startswith(f"⏭️ exempt from checks: {file} ("):
        return "exempt from checks" + summary[len(f"⏭️ exempt from checks: {file}"):]
    if summary == f"⏭️ exempted from checks by ignore_patterns: {file}":
        return "exempted from checks by ignore_patterns"
    return ""


def not_checked_counts(results: Iterable, links: Iterable = ()) -> Dict:
    """{"total": n, "by_kind": {kind: count}} of the results no check ran for (largest first, ties by kind), with the
    symbolic links the scan did not enter (links: source_links.LinkNotEntered) under the kind SYMLINK_KIND (queue row
    AZ14-2: a count of links, since the files behind them were not read)"""
    from headrace.source_links import SYMLINK_KIND
    counts: Dict[str, int] = {}
    for result in results:
        if is_not_checked(result):
            kind = not_checked_kind(result)
            counts[kind] = counts.get(kind, 0) + 1
    links = len(list(links))
    if links:
        counts[SYMLINK_KIND] = links
    by_kind = dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))
    return {"total": sum(counts.values()), "by_kind": by_kind}


def not_checked_line(counts: Dict) -> str:
    """"2 files not checked (exempt 1, ignore_patterns 1)" for not_checked_counts, "1 file and 1 symbolic link not
    checked (exempt 1, symlink 1)" with links (the lead's ruling 4 on AZ14-2), "1 path not checked (no file to name 1)" for
    a result of a directory (NAMED_PATH_KIND); "" when there is none"""
    from headrace.source_links import SYMLINK_KIND
    if not counts["total"]:
        return ""
    kinds = ", ".join(f"{kind} {count}" for kind, count in counts["by_kind"].items())
    links = counts["by_kind"].get(SYMLINK_KIND, 0)
    paths = counts["by_kind"].get(NAMED_PATH_KIND, 0)
    files = counts["total"] - links - paths
    counted = " and ".join(([count_noun(files, "file")] if files else [])
                           + ([count_noun(links, "symbolic link", plural="symbolic links")] if links else [])
                           + ([count_noun(paths, "path")] if paths else []))
    return NOT_CHECKED_COUNT.format(files=counted, kinds=kinds)


def links_reason(reason: str, links: Iterable) -> str:
    """The reason of a verdict under which no file was checked, with the line that names the links the scan did not
    enter after it (source_links.links_line; the designer's entry 2, detail 2: the verdict line gives the reason)"""
    from headrace.source_links import links_line
    return ", ".join(part for part in (reason, links_line(links)) if part)


def refusal_reason(result) -> str:
    """The block_reason of a result that does not pass, ending with NOT_CHECKED_SAID when no check ran for it"""
    reason = _field(result, "block_reason") or ""
    return reason + NOT_CHECKED_SAID if is_not_checked(result) else reason


def not_checked_marked(name: str, result) -> str:
    """name (a file as a listing shows it), NOT_CHECKED_LISTED after it when no check ran for result"""
    return name + (NOT_CHECKED_LISTED if is_not_checked(result) else "")


def listed_name(result) -> str:
    """The file of a result in a listing of the files that do not pass, NOT_CHECKED_LISTED after one no check ran for"""
    return not_checked_marked(str(_field(result, "file")), result)


def not_checked_refused(results: Iterable, threshold: float) -> str:
    """", of which 1 does not pass at threshold 0" after the count of the files no check ran for, when some of them do
    not pass without a finding (only a threshold of 0 refuses a file of risk 0); "" otherwise"""
    from headrace.core_score import threshold_text
    refused = sum(1 for result in results if is_not_checked(result) and not _field(result, "go_ahead", True)
                  and not _field(result, "violations"))  # one a finding refuses (the rules file's) is counted apart
    if not refused:
        return ""
    return f", of which {refused} {verb_for(refused, 'does')} not pass at threshold {threshold_text(threshold)}"


def not_checked_apart(counts: Dict, directories: int = 0) -> str:
    """The words of what was not checked beside the checked files, one sentence for every output of a directory's
    verdict (check <dir>, report <dir>): the files not checked (not_checked_line), then the directories a file switched
    off (directories_line), joined by "; "; "" for neither"""
    return "; ".join(part for part in (not_checked_line(counts), directories_line(directories) if directories else "")
                     if part)


def directories_line(count: int) -> str:
    """"1 directory not checked", "3 directories not checked": the directories a file switched off (design K5, line
    L1), counted on their own, never among the files not checked (the lead's ruling)"""
    return f"{count_noun(count, 'directory')} not checked"


def checked_files_pass(count: int) -> str:
    """"1 checked file passes", "all 3 checked files pass": the files that pass when others were not checked"""
    return "1 checked file passes" if count == 1 else f"all {count} checked files pass"


def no_file_checked(path: str, reason: str = "") -> str:
    """The sentence about the files of a directory (or a report) under which no file was checked but a project
    finding was made (follow-up tail T2): NOTHING_CHECKED's sentence after its "not checked:" head, with the reason
    when there is one"""
    return nothing_checked(path, reason).split(": ", 1)[1]


def nothing_checked(path: str, reason: str = "") -> str:
    """The verdict of a directory (or a report) under which no file was checked, with the reason when there is one"""
    verdict = NOTHING_CHECKED.format(path=path)
    return f"{verdict}, {reason}" if reason else verdict


# The reason of a directory every file of which is outside the scope (the designer's words, answer 1.1 of 2026-11-29)
EVERY_FILE_OUTSIDE_SCOPE = "every file is outside the scope of the rules file"
_OUTSIDE_SCOPE_REASON = "outside the scope of the rules file"


def common_reason(results: Iterable) -> str:
    """The reason (not_checked_reason) the results no check ran for share, "" when they give none or several; files
    all outside the scope give EVERY_FILE_OUTSIDE_SCOPE"""
    reasons = {not_checked_reason(result) for result in results if is_not_checked(result)}
    reason = reasons.pop() if len(reasons) == 1 else ""
    return EVERY_FILE_OUTSIDE_SCOPE if reason == _OUTSIDE_SCOPE_REASON else reason


def among_failing(counts: Dict, failing: int) -> str:
    """"2 of them not checked (ignore_patterns 2)": the files no check ran for, said of the failing files that do not
    pass, when they are among them (a not-checked file carries the finding of a rules file that cannot be loaded; the
    lead's L1 of 2026-11-30); "it was not checked (...)" when one file does not pass (the second look's L6); "" when
    there is none"""
    if not counts["total"]:
        return ""
    kinds = ", ".join(f"{kind} {count}" for kind, count in counts["by_kind"].items())
    return f"{'it was' if failing == 1 else str(counts['total']) + ' of them'} not checked ({kinds})"


def _outside_only(result) -> bool:
    """Whether result is that of a file outside the scope: its one note, no finding"""
    from headrace.core_scope import OUTSIDE_SCOPE_NOTE
    return list(_field(result, "skipped_checks") or []) == [OUTSIDE_SCOPE_NOTE] and not _field(result, "violations")


def outside_the_rules(result):
    """result, passing when it is the result of a file outside the scope (_outside_only): a file outside the scope is
    outside the rules, so no enforcement rule acts on it, at threshold 0 as at any other, in a directory's answer (the
    lead's ruling on H1 of the review of scope-empty) and checked alone (the designer's answer Q6 B of 2026-11-30)"""
    if _outside_only(result):
        result.go_ahead, result.block_reason = True, None
    return result


def passed_outside_the_rules(result) -> bool:
    """Whether result is that of a file outside the scope that outside_the_rules passed: no rule of the enforcement
    layer acts on it (Q6 B); an exempt file is not one, and the rules still act on it"""
    return _outside_only(result) and bool(_field(result, "go_ahead"))


def failing_not_checked(sources) -> bool:
    """Whether a result no check ran for does not pass by a finding it carries (the rules file's, while it cannot be
    loaded); one a rule at threshold 0 refuses without a finding is not (not_checked_refused counts those)"""
    return any(is_not_checked(r) and not _field(r, "go_ahead", True) and _field(r, "violations") for r in sources)


# What the answer of a write adds for a file a required second opinion was not asked about (G-3 of queue GS-1)
NOT_ASKED_WORDS = "; the second opinion of '{name}' was not asked: {reason}"


def not_asked_words(guard, result) -> str:
    """NOT_ASKED_WORDS for the result of a file a required opinion was not asked about (no check runs for it, it is
    outside second_opinion.files, or an exemption exempts it from the check: required reaches none of them), "" for
    every other: the answer says why, so that a silence never reads as the opinion's pass (G-3)"""
    from headrace.core_second_opinion import NOT_ASKED
    from headrace.core_second_opinion_reasons import OUTSIDE_FILES_NOTE
    opinion = getattr(getattr(guard, "_checker", guard), "second_opinion", None)
    field = getattr(result, "second_opinion", None)
    if opinion is None or not opinion.required or not isinstance(field, dict) or field.get("state") != NOT_ASKED:
        return ""
    if is_not_checked(result):
        reason = not_checked_reason(result) or "no check runs for the file"
    elif OUTSIDE_FILES_NOTE in (_field(result, "skipped_checks") or ()):
        reason = "the file is outside second_opinion.files"
    else:
        reason = "an exemption exempts the file from the check second_opinion"
    return NOT_ASKED_WORDS.format(name=field["source"], reason=reason)
