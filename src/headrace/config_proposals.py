"""
Config proposals - the frame and the registry of what headrace init and generate_rules propose from the project
(design-init-proposals.md, section 3, the model; its refresh of 2026-11-29, sections 1.2, 3 and 4; the lead's rulings
1 to 4, 10 and 12 of 2026-11-25 and L1 to L5, L7, L11 of 2026-11-29)

A proposal is a value written into a new rules file because a measurement of the project supports it: it names files
only by a mark the program gives them (config_proposal_marks), through globs (config_proposal_cover); it is written
only when the first check would otherwise report findings there (needed); it is said (a comment above its key and a
console line, written by headrace init, cli_init_proposals; a sentence of notes and an item of the key proposals of
generate_rules); and it takes nothing from a file without its mark. The registry, in its order:

- test_files_size: entries of the top-level overrides, reason "test files", severity info, for the test files with a
  size finding above info (ruling 2);
- vendored_code: entries of exemptions without checks, reason "vendored code", for the vendored files with a finding
  of any kind (rulings 3, L1);
- template_candidates: the candidates of the template used (RuleTemplate.candidates: django and laravel), each written
  verbatim as its exemptions entry where it matches a scanned file with a finding of the checks it names, after the
  vendored entries; an entry whose files earlier entries already take out of every check it names, or that would take
  no finding, is not written (the design, section 3 on templates, and ruling 5; the lead's rulings C1 to C4 of
  2026-11-30).

Generated code has no proposal (the designer's answer 4.3 of reply 10: file length is no longer checked for a
generated file, which was the one finding there).

The need is measured by the checks themselves (the directory result, core_directory) under the rules being written,
held in memory (config.rules_in_memory; ruling L4), or with a rules file under the rules in effect and their scope;
with a rules file a proposal is made only for a key the file leaves unwritten, whole (ruling L2). The guard is an
argument, as for layer_graph_infer.propose_layers: the engine imports no guard.
"""
import contextlib
import logging
import re
import threading
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from .config_proposal_cover import cover
from .config_proposal_globs import directory_globs_of_tests, name_globs_of_tests
from .config_proposal_marks import VENDORED_NAMES, project_marks
from .core_findings import KIND
from .visible import bounded_names, count_noun, verb_for

# The registry: (name, key written, reason of each entry, the entry's other values)
TEST_FILES, VENDORED, CANDIDATES = "test_files_size", "vendored_code", "template_candidates"
REGISTRY = ((TEST_FILES, "overrides", "test files", {"severity": "info"}),
            (VENDORED, "exemptions", "vendored code", {}),
            (CANDIDATES, "exemptions", None, {}))  # the reason and values: each candidate's own
# The keys a rules file writes that take a proposal's key, whole (ruling L2): size.overrides is the old name of overrides
_SET_BY = {"overrides": (("overrides",), ("size", "overrides")), "exemptions": (("exemptions",),)}
_UNMEASURED = re.compile(r"^function length for (.+?) \(")
_RANKS = {"error": 3, "warning": 2, "info": 1}
# The findings an exemption without checks leaves in place (CONFIG.md section 10: path errors and file violations are
# still reported)
_STAYS = (KIND.file, KIND.path)


class Proposal(NamedTuple):
    """A proposal made: its name, the key, the entries; files and findings: the marked files with a finding that the
    entries take, and their findings; not_named: the marked files with a finding no entry names; marked: the marked
    files the proposal considered; directories: the names of the vendored directories found (the directory rule);
    unmeasured: the languages whose function length the environment did not measure in those files; other: for
    vendored code, a file the scan marks vendored without such a directory; partly: the languages of unmeasured of
    which some functions were measured (tree-sitter read the others), whose clause says so (G9 of scope-empty);
    template: for the candidates of a template, its name"""
    name: str
    key: str
    entries: List[Dict]
    files: int
    findings: int
    not_named: int
    marked: int
    directories: List[str]
    unmeasured: List[str]
    other: bool = False
    partly: Tuple[str, ...] = ()
    template: str = ""

    def report(self) -> Dict:
        """The item of generate_rules' proposals key"""
        return {"proposal": self.name, "key": self.key, "files": self.files, "findings": self.findings,
                "entries": [dict(entry) for entry in self.entries], "not_named": self.not_named}


def _set_in_file(manager, key: str) -> bool:
    """Whether the rules file in effect holds key, or its old name, whatever its value, null included (ruling L2 and
    the lead's reading of 2026-11-30)"""
    raw = manager._raw_rules() if manager.loaded_from is not None else None
    data = raw[0] if raw else {}
    for path in _SET_BY[key]:
        value = data
        for part in path[:-1]:
            value = value.get(part) if isinstance(value, dict) else None
        if isinstance(value, dict) and path[-1] in value:
            return True
    return False


def _measured(guard, paths: Sequence[str]) -> Dict[str, object]:
    """path -> the result of the check of each of paths, through the directory result of check ."""
    from .core_directory import directory_results
    from .core_directory_listing import directory_listing
    root = Path(guard.project_path)
    wanted = set(paths)
    listed, _ = directory_listing(guard, root, root)
    with guard.scan_snapshot():
        _, checked, _ = directory_results(guard, root, root, ".", [path for path in listed if path in wanted])
    return {result.file: result for result in checked}


def _removed(item, size_only: bool) -> bool:
    """Whether the proposal's entry takes finding item away in the first check after init (held by measurement,
    tests/test_init_proposals_second_look.py): an overrides entry a size finding above info (it reports it as info);
    an exemption without checks every finding of the file, its parse error included, but a file finding (a file that
    cannot be read) and a path finding, which stay"""
    if size_only:
        return item.type == KIND.size and _RANKS.get(item.severity, 0) > 1
    return item.type not in _STAYS


def _counted(results, files, size_only: bool):
    """(the files of files with a finding, the number of findings, the languages whose function length was not
    measured, those of them of which some functions could be: core_analysis_mode.function_length_unmeasured_here, the
    one home of that fact, never a note's text): every finding an exemption removes (not a parse_error, path or file
    finding, which no exemption takes away), or with size_only the size findings above info"""
    from . import core_analysis_mode
    from .language_table import ROWS
    with_findings, count, unmeasured, whole = [], 0, set(), set()
    for path in files:
        result = results.get(path)
        if result is None:
            continue
        found = [item for item in result.violations if _removed(item, size_only)]
        if found:
            with_findings.append(path)
            count += len(found)
        labels = {match.group(1) for note in getattr(result, "skipped_checks", None) or []
                  for match in [_UNMEASURED.match(str(note))] if match}
        unmeasured.update(labels)
        whole.update(label for label in labels
                     if any(core_analysis_mode.function_length_unmeasured_here(row.name, path) for row in ROWS
                            if row.label == label))
    return with_findings, count, sorted(unmeasured), tuple(sorted(unmeasured - whole))


def _forms(guard, files, kind: str):
    """(the name forms, the directory forms) of the languages of files for kind (test or vendored), in the
    order of the languages' first files and of each language's globs"""
    languages = []
    for path in sorted(files):
        language = guard._checker.language_of(path)
        if language not in languages:
            languages.append(language)
    names, directories = [], []
    for language in languages:
        if kind == "test":
            extra_names, extra_directories = name_globs_of_tests(language), directory_globs_of_tests(language)
        else:
            extra_names, extra_directories = (), tuple(f"**/{name}/**" for name in VENDORED_NAMES)
        names += [glob for glob in extra_names if glob not in names]
        directories += [glob for glob in extra_directories if glob not in directories]
    return names, directories


def _proposal(name: str, guard, marks, marked, findings_in, count, unmeasured, kind) -> Optional[Proposal]:
    """The proposal of the registry row name over the marked files, needed when findings_in holds a file"""
    if not findings_in:
        return None
    _, key, reason, values = next(row for row in REGISTRY if row[0] == name)
    names, directories = _forms(guard, marked, kind)
    marking = marks.marks_tests if kind == "test" else marks.marks_vendored
    found = cover(marks.files, set(marked), set(findings_in), names, directories, marking)
    if kind == "test" and found.not_named and marks.header_forms:
        # more files with findings than single entries: the test-named headers below include by their name forms
        found = cover(marks.files, set(marked), set(findings_in), names + list(marks.header_forms), directories,
                      marking)
    entries = [{"pattern": glob, "reason": reason, **values} for glob in found.globs]
    from .config_proposal_cover import matched
    named = {path for glob in found.globs for path in matched(glob, marks.files)}
    other = kind == "vendored" and any(path not in marks.vendored_dirs for path in marked)
    return Proposal(name, key, entries, sum(1 for path in findings_in if path in named),
                    sum(count[path] for path in findings_in if path in named), found.not_named, len(marked),
                    sorted({marks.vendored_dirs[path].rsplit("/", 1)[-1] for path in marked
                            if path in marks.vendored_dirs}), unmeasured[0], other, unmeasured[1])


class _BelowErrors:
    """A filter of the headrace logger that drops the records below ERROR logged in one thread"""

    def __init__(self, ident: int):
        self.ident = ident

    def filter(self, record) -> bool:
        # the calling thread, not record.thread, which is None when a host sets logging.logThreads = False
        return record.levelno >= logging.ERROR or threading.get_ident() != self.ident


@contextlib.contextmanager
def _below_errors_unsaid():
    """Within the block, the headrace logger says nothing below ERROR that the calling thread logs, and Python's own
    warnings (a project file parsed again: an invalid escape sequence) are not shown; an exception still propagates"""
    import warnings
    from .log import get_logger
    logger, unsaid = get_logger(), _BelowErrors(threading.get_ident())
    logger.addFilter(unsaid)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            yield
    finally:
        logger.removeFilter(unsaid)


def propose(guard, measuring, template: str = "", candidates: Sequence = (),
            edge_notes: Optional[List[str]] = None, shown=str) -> List[Proposal]:
    """The proposals for guard's project, in the registry's order: with a rules file in effect, measured under it
    (and only for the keys it leaves unwritten), else under the rules measuring() reads (a guard made inside
    config.rules_in_memory with the rules being written); candidates: those of the template named template
    (rule_templates_frameworks.TemplateCandidate); edge_notes, a list, receives the note of a cut of the edges the
    measurement read (resolution.edge_cut_notes of the measured guard, read inside the measurement, from its scan)"""
    manager = guard._config_manager
    with_file = manager.loaded_from is not None
    open_keys = {key for key in _SET_BY if not (with_file and _set_in_file(manager, key))}
    if not open_keys:
        return []
    # The measurement under the rules held in memory says no warning (the review's M2): what it would log below ERROR
    # (a scan warning said again, a template's layer that matches no file and is never written) is not the console of
    # init; an ERROR is still said (the lead's ruling on the review's note N4)
    with (contextlib.nullcontext() if with_file else _below_errors_unsaid()):
        measured_guard = guard if with_file else measuring()
        marks = project_marks(measured_guard)
        if edge_notes is not None:  # the one note of the measured guard's cut edges, its names through shown (line Q)
            from .resolution import edge_cut_notes
            edge_notes.extend(edge_cut_notes(measured_guard.project_map, measured_guard._checker.project_path,
                                             shown=shown))
        matched_by = _candidate_files(candidates if "exemptions" in open_keys else (), marks.files)
        results = _measured(measured_guard, sorted(marks.test | marks.vendored | {path for files in matched_by
                                                                                   for path in files}))
    per_file = {path: sum(1 for item in result.violations if _removed(item, False))
                for path, result in results.items()}
    found: List[Proposal] = []
    if "exemptions" in open_keys:
        vendored = sorted(marks.vendored)
        with_v, _, *unmeasured_v = _counted(results, vendored, False)
        found.append(_proposal(VENDORED, measured_guard, marks, vendored, with_v, per_file, unmeasured_v, "vendored"))
    exempt = _exempt_files(marks.files, [item for item in found if item is not None])
    if "overrides" in open_keys:
        tests = [path for path in sorted(marks.test) if path not in exempt]
        with_t, _, *unmeasured_t = _counted(results, tests, True)
        size = {path: sum(1 for item in results[path].violations
                          if item.type == KIND.size and _RANKS.get(item.severity, 0) > 1) for path in with_t}
        found.insert(0, _proposal(TEST_FILES, measured_guard, marks, sorted(marks.test), with_t, size, unmeasured_t,
                                  "test"))
    if matched_by:
        found.append(_candidates_proposal(template, candidates, matched_by, results, exempt))
    return [item for item in found if item is not None]


def _candidate_files(candidates: Sequence, files: Sequence[str]) -> List[List[str]]:
    """The scanned files each candidate matches; empty without candidates"""
    from .config_proposal_cover import matched
    return [matched(candidate.pattern, files) for candidate in candidates]


_EVERY_CHECK = "*"  # what a vendored exemption, without checks, takes from a file


def _candidates_proposal(template: str, candidates, matched_by, results, exempt) -> Optional[Proposal]:
    """The candidates of template written verbatim, in their order, each only where it takes a finding of the checks
    it names from a file that no earlier entry (the vendored exemptions in exempt, an earlier candidate) has already
    taken out of that check (the lead's rulings C3 and C4); its count is those findings"""
    taken = {path: {_EVERY_CHECK} for path in exempt}
    entries, with_findings, count, named = [], set(), 0, set()
    for candidate, files in zip(candidates, matched_by):
        checks = set(candidate.values["checks"])  # every candidate names its checks (tests/test_template_candidates.py)
        found = {path: [item for item in results[path].violations if item.type in checks and not (
                     taken.get(path, set()) & {_EVERY_CHECK, item.type})]
                 for path in files if path in results}
        found = {path: items for path, items in found.items() if items}
        if not found:
            continue
        entries.append(candidate.entry())
        with_findings.update(found)
        count += sum(len(items) for items in found.values())
        named.update(files)
        for path in files:
            taken.setdefault(path, set()).update(checks)
    if not entries:
        return None
    return Proposal(CANDIDATES, "exemptions", entries, len(with_findings), count, 0, len(named), [], [],
                    template=template)


def _exempt_files(files, proposals: Sequence[Proposal]) -> set:
    """The files the exemptions of proposals match"""
    from .config_proposal_cover import matched
    return {path for item in proposals for entry in item.entries for path in matched(entry["pattern"], files)}


def placed(rules: Dict, proposals: Sequence[Proposal]) -> Dict:
    """rules with the entries of proposals under their keys,
    each entry and list an object of its own (no YAML anchor), the keys at their place in the table's order (the
    lead's ruling L11: layers, naming, size, test_presence, exemptions, overrides); keys the table does not hold
    (languages and the report keys) stay after them"""
    from .config_keys import children
    lists: Dict[str, List[Dict]] = {}
    for item in proposals:
        lists.setdefault(item.key, []).extend(dict(entry) for entry in item.entries)
    order = {name: index for index, name in enumerate(children(""))}
    keys = list(rules) + [key for key in ("exemptions", "overrides") if key in lists and key not in rules]
    ranked = sorted(keys, key=lambda key: (order.get(key, len(order)), keys.index(key)))
    return {key: (list(rules.get(key) or []) + lists[key]) if key in lists else rules[key] for key in ranked}


def _named(languages: Sequence[str]) -> str:
    return languages[0] if len(languages) == 1 else ", ".join(languages[:-1]) + " and " + languages[-1]


def _without_function_length(languages: Sequence[str], partly: Sequence[str] = ()) -> str:
    """", counted without function length for Swift" (ruling L3) for a language none of whose functions was measured;
    ", counted without the Swift functions whose length could not be measured" for one of which some were (partly);
    "" when every function was measured"""
    whole = [language for language in languages if language not in partly]
    parts = ([f"function length for {_named(whole)}"] if whole else []) + (
        [f"the {_named(list(partly))} functions whose length could not be measured"] if partly else [])
    return f", counted without {' and without '.join(parts)}" if parts else ""


def not_named_text(item: Proposal) -> str:
    """"7 more vendored files with findings are not named" ("" when every one is named)"""
    if not item.not_named:
        return ""
    kind = {TEST_FILES: "test", VENDORED: "vendored"}[item.name]
    return (f"{count_noun(item.not_named, f'more {kind} file', plural=f'more {kind} files')} with findings "
            f"{verb_for(item.not_named, 'is')} not named")


def proposal_sentence(item: Proposal, shown=str) -> str:
    """The sentence of a proposal (a note of generate_rules; headrace init prints it after note: ), the globs and names
    from the project through shown"""
    sentence = getattr(item, "sentence", None)  # a names proposal says itself (config_proposal_names.NamesProposal)
    if sentence is not None:
        return sentence(shown)
    globs = bounded_names([entry["pattern"] for entry in item.entries], shown)  # the one rule of 22 (c)
    more = not_named_text(item)
    more = f"; {more}" if more else ""
    measured = _without_function_length(item.unmeasured, item.partly)
    if item.name == CANDIDATES:
        return (f"proposed exemptions from {candidate_checks(item)} for the candidates of the template "
                f"{item.template}: {count_noun(item.findings, 'finding')} in {count_noun(item.files, 'file')} "
                f"({globs})")
    if item.name == TEST_FILES:
        findings = count_noun(item.findings, "size finding", plural="size findings")
        marked = count_noun(item.marked, "test file", plural="test files")
        return (f"proposed overrides for test files: {findings} in {item.files} of {marked} "
                f"{verb_for(item.findings, 'is')} reported as info{measured} ({globs}){more}")
    where = (count_noun(item.files, "file") if item.files == item.marked
             else f"{item.files} of {item.marked} vendored files")
    return (f"proposed exemptions for vendored code: {count_noun(item.findings, 'finding')} in {where}{measured} "
            f"({globs}){more}")


def candidate_checks(item: Proposal) -> str:
    """The checks the entries of a candidates proposal name, in their order"""
    named = []
    for entry in item.entries:
        for check in entry["checks"]:
            named += [check] if check not in named else []
    return _named(named)
