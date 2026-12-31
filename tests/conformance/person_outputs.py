"""Test support of the sixth table (headrace.core_person_outputs): the words of each column, computed from the
reference result of the same input (conformance.results.REFERENCE), and each filter of the table as a predicate on that
reference. A probe answers True or False, or None where the value has no words (absent, None, empty, or a count of
nothing that the output prints no line for); the text is compared with its HTML unescaped and its tags and Markdown
emphasis taken out, and with the symbols of the plain mode replaced on both sides, so that a probe holds in both
modes."""
import html
import re
from typing import Any, Callable, Dict, Optional

from conformance.result_calls import MISSING, present, value_at
from conformance.result_projects import MULTI_FILES
from headrace.core_person_outputs import FILTERS as STATED
from headrace.plain_symbols import plain_text
from headrace.utils import count_noun

ICONS = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}
# The conformance projects' language and the sub-projects of the multi variant (a value no structured answer carries)
PROJECT_LANGUAGE = "python"
# rust: the variant detected, where scan.detect_by_files makes src/tool.rs a Rust file of the project; a Rust language
# without a Cargo.toml has the root "." with the manifest Cargo.toml, as a named one has on main (review q31, L2,
# queued apart)
ROOTS = {"go": next(path for path in MULTI_FILES if path.endswith("go.mod")).split("/")[0],
         "r": next(path for path in MULTI_FILES if path.endswith("DESCRIPTION")).split("/")[0], "rust": "."}
MANIFESTS = {"go": next(path for path in MULTI_FILES if path.endswith("go.mod")),
             "r": next(path for path in MULTI_FILES if path.endswith("DESCRIPTION")), "rust": "Cargo.toml"}
CLOSING = ("✅ check passed", "❌ check did not pass", "⏭️ no staged file was checked")


def normal(text: str) -> str:
    """The text as the probes read it"""
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return plain_text(re.sub(r"\*\*([^*\n]+)\*\*", r"\1", text))


def _all(text: str, words) -> Optional[bool]:
    words = [plain_text(str(word)) for word in words]
    return all(word in text for word in words) if words else None


def _any(text: str, *words) -> bool:
    return any(plain_text(str(word)) in text for word in words)


class _Text(str):
    """A text whose `in` reads the words in the plain mode's form, as the text itself is read"""

    def __contains__(self, word) -> bool:
        return str.__contains__(self, plain_text(str(word)))


class Input:
    """One output and what its probes read: the reference (after the entry point's stated filters and the cell's
    filter), report's answer of the same target, and the row"""

    def __init__(self, text: str, reference: Dict, report: Optional[Dict], entry: str):
        self.text, self.reference, self.report, self.entry = _Text(normal(text)), reference, report or {}, entry
        self.cells = re.findall(r"<td>([^<]*)</td>", text)  # the HTML report's table cells

    def value(self, path: str) -> Any:
        return value_at(self.reference, path)


def _each_violation(shows: Callable) -> Callable:
    """A probe of each violation: shows(violation, given) is True, False or None (no words)"""
    def probe(given: Input):
        found = [shows(v, given) for v in given.reference.get("violations") or []]
        found = [item for item in found if item is not None]
        return all(found) if found else None
    return probe


def _words(*keys: str) -> Callable:
    return lambda v, given: _all(given.text, [v[key] for key in keys if v.get(key)])


def _line(v: Dict, given: Input):
    line = v.get("line") or 0
    if not line:
        return None
    return _any(given.text, f"line {line}", f"{v['file']}:{line}", f"| {line} |") or str(line) in given.cells


def _mark(v: Dict, given: Input):
    mark = v.get("baseline")
    words = ["[baseline]"] if mark == "known" else [f"[worsened, was {v.get('was')}]"] if mark == "worsened" else []
    return _all(given.text, words)


def _origin(v: Dict, given: Input):
    """The origin of a finding of a second opinion, in its tag; no words for every other finding"""
    return f"second_opinion: {v['source']}" in given.text if v.get("source") else None


def _decides(given: Input):
    """The end of the reason of a result the second opinion decides; no words where it decides nothing"""
    value = given.value("second_opinion")
    if not isinstance(value, dict) or not value.get("decides"):
        return None
    return f"the second opinion of '{value['source']}' decides: without its findings this file passes" in given.text


def _ran(given: Input):
    """The one line of a result whose program ran (design K9, line A): its command and program; no words where none
    ran"""
    value = given.value("second_opinion")
    if not isinstance(value, dict) or "command" not in value:
        return None
    return "Second opinion: ran " in given.text and str(value.get("program")) in given.text


def _severity(v: Dict, given: Input):
    return _any(given.text, v["severity"], ICONS[v["severity"]])


def _verdict(given: Input):
    """pre-commit: the file's line under its messages; the others: the Verdict line's symbol (a pass or nothing
    checked, or does not pass)"""
    value, file = given.value("go_ahead"), given.reference.get("file")
    if given.entry.startswith("cli.pre-commit"):
        return f"{file} passes (" in given.text if value else f"{file} does not pass (" in given.text
    symbols = re.findall(r"^\W*Verdict: (\S+)", given.text, re.M)
    expected = (plain_text("✅"), plain_text("⏭️")) if value else (plain_text("❌"),)
    return len(symbols) == 1 and symbols[0] in expected


def _risk(given: Input):
    value, file = given.value("risk_score"), given.reference.get("file")
    if given.entry.startswith("cli.pre-commit"):
        return _any(given.text, f"{file} passes ({value}/100", f"{file} does not pass ({value}/100")
    return re.search(rf"^\W*Risk score: {value}/100$", given.text, re.M) is not None


def _limit(words: str) -> Callable:
    def probe(given: Input, value):
        return None if value is None else words.format(value) in given.text
    return probe


def _words_of(path: str, words: Callable) -> Callable:
    def probe(given: Input):
        value = given.value(path)
        return None if not present(value) or value in (None, [], {}) else words(given, value)
    return probe


def _files(words: Callable) -> Callable:
    def probe(given: Input):
        return _all(given.text, [word for entry in given.reference.get("files") or [] for word in words(entry, given)])
    return probe


def _file_heading(entry: Dict, given: Input):
    label = "✅ pass" if entry["go_ahead"] else "❌ does not pass"
    if given.entry == "cli.report.markdown":
        return [f"{entry['file']} (risk score {entry['risk_score']}/100, {label})"]
    return [f"{entry['file']} ({entry['risk_score']}/100)"]


def _not_checked(given: Input, value):
    from headrace.core_not_checked import not_checked_line
    return None if not value.get("total") else not_checked_line(value) in given.text


def _unread(given: Input, value):
    from headrace.source_extensions import unread_line
    if not value.get("total"):
        return None
    return unread_line(f"x{extension}" for extension, count in value["by_extension"].items()
                       for _ in range(count)) in given.text


def _sources(given: Input, value):
    return _all(given.text, [value[key] for key in ("max_file_lines", "max_function_lines", "max_class_methods")])


def _checked(given: Input, value):
    return (f"{value} checked file passes" if value == 1 else f"all {value} checked files pass") in given.text


def _own(key: str, words: Callable) -> Callable:
    def probe(given: Input):
        value = value_at(given.report, key)
        return None if value is MISSING else words(given, value)
    return probe


def _found(given: Input, value):
    if given.entry == "cli.check.text":
        return None if not value else f"Found {count_noun(value, 'violation')}" in given.text
    return f"Total violations: {value}" in given.text


_THRESHOLDS = {"thresholds.max_file_lines": "file {} lines", "thresholds.max_function_lines": "function {} lines",
               "thresholds.max_class_methods": "class {} methods", "thresholds.warn_file_lines": "warn at {}",
               "thresholds.warn_function_lines": "warn at {}"}
_UNREAD, _NOT_CHECKED = _words_of("unread_sources", _unread), _words_of("files_not_checked", _not_checked)
_PAIRS = _words_of("layer_violations", lambda given, value: _all(given.text, [
    f"{pair['source']} -> {pair['target']} {pair['count']}" for pair in value["by_pair"]]))
_ANALYSIS = lambda given: "Analysis: " in given.text  # noqa: E731
PROBES: Dict[str, Callable[[Input], Optional[bool]]] = {
    "file": lambda given: str(given.value("file")) in given.text,
    "risk_score": _risk, "go_ahead": _verdict,
    "summary": lambda given: str(given.value("summary")) in given.text,
    "violations[].type": _each_violation(_words("type")),
    "violations[].severity": _each_violation(_severity),
    "violations[].message": _each_violation(_words("message")),
    "violations[].line": _each_violation(_line),
    "violations[].file": _each_violation(_words("file")),
    "violations[].suggestion": _each_violation(_words("suggestion")),
    "violations[].baseline": _each_violation(_mark), "violations[].was": _each_violation(_mark),
    # the rule of a finding in the one written form <id> (<source>) (ruling S4); a finding no rule makes: no words
    **{f"violations[].{name}": _each_violation(lambda v, given: _all(given.text, [
        f"{v['rule_id']} ({v['rule_source']})"]) if v.get("rule_id") else None) for name in ("rule_id", "rule_source")},
    "violations[].source": _each_violation(_origin),
    "second_opinion": _decides, "second_opinion.source": _decides, "second_opinion.decides": _decides,
    **{f"second_opinion.{name}": _ran for name in ("command", "program", "enabled_by")},
    "skipped_checks": lambda given: _all(given.text, given.value("skipped_checks") or []),
    # the records of cuts (design K3): each shown as its note, a line among the skipped checks; none: no input
    **{path: (lambda given: _all(given.text, [record["note"] for record in given.value("skips")])
              if given.value("skips") else None) for path in ("skips", "skips[].note")},
    **{path: _words_of(path, _limit(words)) for path, words in _THRESHOLDS.items()},
    # the nesting limit, "nesting 1 level" (answer 24; the conformance variant nesting)
    "thresholds.max_nesting": _words_of("thresholds.max_nesting",
                                        lambda given, value: f"nesting {count_noun(value, 'level')}" in given.text),
    # the range above the limits, "range 10 %" (design A; none at 0)
    "thresholds.range_percent": _words_of("thresholds.range_percent",
                                          lambda given, value: None if not value else f"range {value} %" in given.text),
    "thresholds.source": lambda given: str(given.value("thresholds.source")) in given.text,
    "thresholds.sources": _words_of("thresholds.sources", _sources),
    "thresholds.overrides": _words_of("thresholds.overrides",
                                      lambda given, value: count_noun(len(value), "size override",
                                                                      plural="size overrides") in given.text),
    "thresholds.override": _words_of("thresholds.override",
                                     lambda given, value: f"size.overrides '{value}'" in given.text),
    "thresholds.by_family": _words_of("thresholds.by_family", lambda given, value: _all(
        given.text, [f"Thresholds of {family}" for family in value])),
    "score_points": _words_of("score_points", lambda given, value: _all(
        given.text, [f"{kind} {points}" for kind, points in value.items()])),
    "block_reason": _words_of("block_reason", lambda given, value: value in given.text),
    "analysis_mode": _ANALYSIS, "files[].analysis_mode": _ANALYSIS, "analysis_modes": _ANALYSIS,
    "baseline.known": _words_of("baseline.known", lambda given, value: None if not value else _any(
        given.text, f"{count_noun(value, 'known finding', plural='known findings')} from the baseline not counted",
        f"Known findings from the baseline, not counted: {value}")),
    "baseline.moved_from": _words_of("baseline.moved_from", lambda given, value: _all(given.text, [
        f"judged as {path}" for path in (value.values() if isinstance(value, dict) else [value])])),
    "files[].file": _files(lambda entry, given: [entry["file"]]),
    "files[].risk_score": _files(_file_heading),
    "files[].go_ahead": _files(lambda entry, given: _file_heading(entry, given)
                               if given.entry == "cli.report.markdown" else [entry["file"]]),
    "layer_violations.by_pair": _PAIRS, "layer_violations.by_pair[].source": _PAIRS,
    "layer_violations.by_pair[].target": _PAIRS, "layer_violations.by_pair[].count": _PAIRS,
    **{path: _words_of("unmeasured_functions", lambda given, value: (
        f"tree-sitter could not read {count_noun(value['total'], 'function')}" in given.text))
       for path in ("unmeasured_functions", "unmeasured_functions.total", "unmeasured_functions.files",
                    "unmeasured_functions.by_language")},
    "unread_sources": _UNREAD, "unread_sources.total": _UNREAD, "unread_sources.by_extension": _UNREAD,
    # the symbolic links the scan did not enter (AZ14-2): each named with where it leads, as source_links words it
    **{path: _words_of("links_not_entered", lambda given, value: _all(given.text, [
        f"{entry['path']} (" for entry in value])) for path in (
        "links_not_entered", "links_not_entered[].path", "links_not_entered[].target", "links_not_entered[].state",
        "links_not_entered[].reason")},
    # the directories a file switched off (design K5, line L1): each named by its line
    **{path: _words_of("directories_not_entered", lambda given, value: _all(given.text, [
        entry["note"] for entry in value[:5]])) for path in (
        "directories_not_entered", "directories_not_entered[].path", "directories_not_entered[].by",
        "directories_not_entered[].rule", "directories_not_entered[].note")},
    "files_checked": _words_of("files_checked", _checked),
    "files_not_checked": _NOT_CHECKED, "files_not_checked.total": _NOT_CHECKED,
    "files_not_checked.by_kind": _NOT_CHECKED,
    "languages": _words_of("languages", lambda given, value: _all(given.text, list(value))),
    "subprojects": _words_of("subprojects", lambda given, value: _all(given.text, list(value))),
    # the Languages line marks a detected language "(detected)", or "(primary, detected)", and no named one
    "language_marks": _words_of("language_marks", lambda given, value: all(
        (any(f"{name} ({words}detected)" in given.text for words in ("", "primary, ")) if mark == "detected"
         else f"{name} (detected)" not in given.text and f"{name} (primary, detected)" not in given.text)
        for name, mark in value.items())),
    "project_findings": _words_of("project_findings", lambda given, value: _any(
        given.text, f"Project findings ({value})", count_noun(value, "project finding", plural="project findings"))),
    "base": _words_of("base", lambda given, value: f"{value['revision']}" in given.text),
    "base.revision": _words_of("base", lambda given, value: f"{value['revision']}" in given.text),
    "base.files": _words_of("base", lambda given, value: count_noun(value["files"], "file") in given.text),
    "total_files": _own("total_files", lambda given, value: f"Files: {value}" in given.text),
    "total_functions": _own("total_functions", lambda given, value: f"Functions: {value}" in given.text),
    "total_cycles": _own("total_cycles", lambda given, value: f"Circular dependencies: {value}" in given.text),
    "total_violations": _own("summary.total_violations", _found),
    "suggestions": _own("suggestions", lambda given, value: _all(given.text, [entry["suggestion"]
                                                                               for entry in value])),
    "project path": lambda given: "Project path: /" in given.text,
    "project language": lambda given: _any(given.text, f"Language: {PROJECT_LANGUAGE}",
                                           f"Languages: {PROJECT_LANGUAGE}"),
    "sub-project roots": _words_of("subprojects", lambda given, value: _all(given.text, [
        ROOTS[family] for family in value])),
    "sub-project manifests": _words_of("subprojects", lambda given, value: _all(given.text, [
        MANIFESTS[family] for family in value])),
    "closing line": lambda given: _any(given.text, *CLOSING),
}
# The columns whose words are their keys' (each held by its own cell)
CONTAINERS = ("violations", "thresholds", "baseline", "files", "layer_violations")


def _grammar_own(reference: Dict) -> bool:
    from headrace.core_analysis_mode import analysis_line
    files = reference.get("files") or [reference]
    return analysis_line([(entry.get("file", ""), entry.get("analysis_mode")) for entry in files]) is not None


def _project_language(reference: Dict) -> bool:
    """Whether pre-commit gives the file's notes: not for a staged file of a language the project does not check
    (src/tool.rs), which has no note; its closing line counts it among the files not checked when the check passes,
    and names the files that do not pass when it does not (README, "Skipped checks")"""
    from headrace.core_not_checked import NO_CHECKS_KIND, not_checked_kind
    return reference.get("risk_level") != "not_checked" or not_checked_kind(reference) != NO_CHECKS_KIND


def _skipped_directory(reference: Dict) -> bool:
    from headrace.core_scope import SKIPPED_DIRECTORY_NOTE
    return any(str(note).startswith(SKIPPED_DIRECTORY_NOTE.split("{")[0]) for note in reference.get("skipped_checks")
               or [])


def _keep(reference: Dict, key: str, keep: Callable) -> Dict:
    return {**reference, key: [item for item in reference.get(key) or [] if keep(item)]}


# filter -> (the reference, report's answer) -> the two as the cell shows them, or None where the cell shows nothing
FILTERS: Dict[str, Callable] = {
    "header line": lambda ref, report: ref if any(v["severity"] in ("error", "warning")
                                                  for v in ref.get("violations") or []) else None,
    "errors and warnings": lambda ref, report: _keep(ref, "violations", lambda v: v["severity"] in ("error",
                                                                                                   "warning")),
    "own reader": lambda ref, report: ref if _grammar_own(ref) else None,
    "checked": lambda ref, report: ref if ref.get("risk_level") != "not_checked" else None,
    "not checked": lambda ref, report: ref if ref.get("risk_level") == "not_checked" else None,
    "skipped directory": lambda ref, report: ref if _skipped_directory(ref) else None,
    "project limits": lambda ref, report: ref if not {"override", "sources"} & set(ref.get("thresholds") or {})
    else None,
    "project language": lambda ref, report: ref if _project_language(ref) else None,
    "several languages": lambda ref, report: ref if ref.get("languages") else None,
    "all pass": lambda ref, report: ref if ref.get("go_ahead") else None,
    "does not pass": lambda ref, report: _keep(ref, "files", lambda entry: not entry["go_ahead"]),
    "findings": lambda ref, report: _keep(ref, "files", lambda entry: entry["violations_count"]),
}
# A filter on report's own keys: (the reference, report's answer) -> report's answer as the cell shows it
REPORT_FILTERS: Dict[str, Callable] = {
    "cycles": lambda report: _keep(report, "suggestions", lambda entry: entry.get("type") == "circular_dependency"),
}
# Every filter of the table has its predicate here (a new filter needs one)
UNREAD_FILTERS = sorted(set(STATED) - set(FILTERS) - set(REPORT_FILTERS))


def staged_notes(references) -> list:
    """The notes pre-commit prints for the files staged together (each conformance input stages one more file in the
    same repository): their notes merged as check <dir> merges them, less the two it prints on lines of their own (the
    lead's ruling G2) and the files of a language the project does not check (_project_language)"""
    from types import SimpleNamespace
    from headrace.baseline import UNUSABLE_NOTE
    from headrace.core_directory_summary import directory_skips
    from headrace.core_scope import SKIPPED_DIRECTORY_NOTE
    apart = (UNUSABLE_NOTE.split("{")[0], SKIPPED_DIRECTORY_NOTE.split("{")[0])
    results = [SimpleNamespace(file=ref.get("file", ""), skipped_checks=list(ref.get("skipped_checks") or []))
               for ref in references if _project_language(ref)]
    return [note for note in directory_skips(results) if not str(note).startswith(apart)]
