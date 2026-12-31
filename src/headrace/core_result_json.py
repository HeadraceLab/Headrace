"""The one serialiser of a check result (stage S1 of the structure plan): answer(layout, source, ...) builds the
dictionary of an entry point's answer by its layout (core_result_layouts.LAYOUTS), slot by slot, from the result
(source: a CheckResult, an EnforcementResult, report's entries of the files, or an object holding the values an
entry point has), the violations it shows, the values of its own keys (own), the values of fields computed apart
(computed: the counts of a directory, as cli_check_summary and cli_check_counts make them) and what else the answer
is made of (context: the results of a directory's files, the unreadable directories, the pre-write check, the
skipped-check notes; "check": the arguments of another layout's answer whose slots a splice slot of the layout gives,
as report --format json gives check's). A slot without a value is left out. Every structured entry point builds
its answer here and adds nothing but what its layout names: an own or computed value that no slot of the layout (or of
the layouts of its parts) names is a programming error, and answer() raises UnnamedKey for it.
"""
import json
from typing import Any, Callable, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence

from headrace.baseline import baseline_keys, counted, marks
from headrace.core_result_fields import BY_PATH
from headrace.core_result_layouts import (LAYOUTS, OPINION_SLOT, PARTS, SPLICE, VIOLATION_FORMS, VIOLATION_ORIGIN,
                                          VIOLATION_RANGE, VIOLATION_RULES, VIOLATION_TAILS, expanded, splice_slots,
                                          spliced)

ABSENT = object()


class UnnamedKey(KeyError):
    """A value handed to the serialiser that no slot of the layout names"""


class MissingVerdict(KeyError):
    """A result handed to the serialiser without one of its three verdict keys (risk_score, go_ahead, risk_level):
    a missing key never reads as a pass (ledger row C05b-17; the designer's "a silence never reads as a pass")"""


def _verdict_key(source: Any, key: str) -> Any:
    """The value of a verdict key of a result (a mapping's key or an object's attribute); MissingVerdict without it"""
    found = source.get(key, ABSENT) if isinstance(source, Mapping) else getattr(source, key, ABSENT)
    if found is ABSENT:
        raise MissingVerdict(f"the result of {_file_of(source)} has no {key}: a missing key never reads as a pass")
    return found


def _file_of(source: Any) -> str:
    found = source.get("file") if isinstance(source, Mapping) else getattr(source, "file", None)
    return str(found) if found else "a file"


class _Slot:
    """What a slot's computation sees: the source, the shown violations, the own values, the computed ones and the
    context"""
    __slots__ = ("source", "shown", "own", "computed", "context")

    def __init__(self, source, shown, own, computed, context):
        self.source, self.shown, self.own, self.computed, self.context = source, shown, own, computed, context


def violation(item, form: str = "standard") -> Dict:
    """A finding as an answer gives it: the keys of its form (VIOLATION_FORMS), its baseline marks, its tail and its
    rule (VIOLATION_RULES, where a rule makes it). The standard form of the MCP answers reads file with the default ""
    (as the MCP tools always did); the forms of check and report --format json read the attribute itself"""
    own = getattr(item, "__dict__", {})
    return {**{key: getattr(item, key, "") if key == "file" and form == "standard" else getattr(item, key)
               for key in VIOLATION_FORMS[form]}, **marks(item),
            **{key: getattr(item, key) for key in VIOLATION_TAILS.get(form, ())},
            **{key: own[key] for key in VIOLATION_RULES + VIOLATION_ORIGIN + VIOLATION_RANGE if key in own}}


def _if(condition: bool, value: Any) -> Any:
    return value if condition else ABSENT


def _risk_level(slot: _Slot) -> str:
    """The attribute when it is a non-empty str, otherwise derived from go_ahead and the score (contract C4)"""
    level = getattr(slot.source, "risk_level", None)
    if isinstance(level, str) and level:
        return level
    from headrace.core_score import risk_level_of
    return risk_level_of(bool(slot.source.go_ahead), int(slot.source.risk_score), 60)


def _if_set(slot: _Slot) -> Any:
    level = getattr(slot.source, "risk_level", None)
    return _if(isinstance(level, str) and bool(level), level)


def _reason(slot: _Slot) -> Any:
    reason = getattr(slot.source, "block_reason", None)
    return _if(bool(reason) and not slot.source.go_ahead, reason)


def _mode(mode: Any) -> Any:
    return mode if isinstance(mode, str) and mode else ABSENT


def _counted(slot: _Slot) -> List:
    return [item for item in slot.source.violations if counted(item)]


def counted_items(items: Iterable[Mapping]) -> List:
    """The findings of an enforcement result's list (mappings) that count: every one but a known one"""
    return [item for item in items if item.get("baseline") != "known"]


def _opinion(source: Any) -> Any:
    """The second opinion of a result, as an attribute or (an enforcement result's mapping) a key; a copy"""
    found = source.get(OPINION_SLOT) if isinstance(source, Mapping) else getattr(source, OPINION_SLOT, None)
    return dict(found) if isinstance(found, dict) else ABSENT


# The number of records of cuts an MCP answer's skips holds (the designer's answer 10 (c): bounded for an agent,
# whose context pays for every record, with the count beside; complete in the command line's JSON and SARIF)
SKIPS_SHOWN = 20


def skip(record: Any) -> Dict:
    """One record of a cut as an answer a program reads gives it (result_notes.Cut.as_object); a record an answer already
    gave (a mapping, as the API's enforcement result holds it) as it is"""
    return dict(record) if isinstance(record, Mapping) else record.as_object()


def skips_shown(records: Iterable[Any]) -> List[Dict]:
    """The first SKIPS_SHOWN of records as an MCP answer gives them: each as skip() gives it, without files, the whole
    list of a record that counts cuts of the dependency edges, in one file or in several (the designer's letter 22 (c) of
    2026-12-22 keeps the whole value for programs; an agent reads the bounded sentence, its note)"""
    return [{key: item for key, item in skip(record).items() if key != "files"}
            for record in list(records)[:SKIPS_SHOWN]]


def notes_of(source: Any) -> List[str]:
    """Every note a result names (its attribute or, for a mapping, its key skipped_checks), in its order"""
    found = source.get("skipped_checks") if isinstance(source, Mapping) else getattr(source, "skipped_checks", None)
    return list(found or ())


def skips_of(source: Any) -> List[Dict]:
    """Every record of a cut a result names (its attribute or, for a mapping, its key skips), each as skip() gives it"""
    found = source.get("skips") if isinstance(source, Mapping) else getattr(source, "skips", None)
    return [skip(record) for record in found or ()]


# The context key of a write's answer that holds the records of the cuts the check before the write named and the check
# after it does not (enforcement._read_before_the_write): the answer gives them, with their lines, before those of the
# check after the write, so that the bound of an MCP answer never leaves one out (the command the bound names need not
# give it: the content is on disk now, and a plain check compares no edges (CONFIG.md, "A check that ran on less,
# recorded in the result"); docs/API.md says which commands do)
CUTS_BEFORE = "cuts_before"


def cuts_before(context: Mapping) -> List[Dict]:
    """The records an answer's context holds under CUTS_BEFORE, [] without the key (a blocked write, whose check is the one
    made before it)"""
    return [skip(record) for record in context.get(CUTS_BEFORE) or ()]


class Listed(NamedTuple):
    """What the list of the other name of a write through a link gives (enforcement._other_name): its lines and its
    records, and whether that name stands first among the names the write was judged under (the name written, then the
    place it reaches), so that its lines stand before the check's"""
    lines: Sequence[str] = ()
    records: Sequence[Any] = ()
    first: bool = False


# The context key of a write's answer that holds the Listed of its other name, absent for a write under one name
OTHER_NAME = "other_name"


def _write_was_checked(slot: _Slot) -> bool:
    """Whether the lists of a write's answer have a check to speak of: one the write blocked or wrote after"""
    return slot.context.get("check") is not None and slot.own.get("action") in ("blocked", "written")


def lines_of_a_write(slot: _Slot) -> List[str]:
    """The skipped_checks of a write's answer: the lines of the records the check before the write alone named
    (CUTS_BEFORE), then the check's, with those of the other name of a write through a link before or after them
    (Listed.first), each line once"""
    if not _write_was_checked(slot):
        return []
    carried, check = [record["note"] for record in cuts_before(slot.context)], notes_of(slot.context["check"])
    other = slot.context.get(OTHER_NAME)
    if other is None:
        return carried + check
    return list(dict.fromkeys(carried + (list(other.lines) + check if other.first else check + list(other.lines))))


def records_of_a_write(slot: _Slot) -> List[Dict]:
    """The skips of a write's answer: the records of lines_of_a_write, in the same order, each once"""
    if not _write_was_checked(slot):
        return []
    carried, check = cuts_before(slot.context), skips_of(slot.context["check"])
    other = slot.context.get(OTHER_NAME)
    if other is None:
        return carried + check
    theirs = [skip(record) for record in other.records]
    return list({json.dumps(record, sort_keys=True): record  # the record as JSON, its key: no text for a person
                 for record in carried + (theirs + check if other.first else check + theirs)}.values())


# The way that gives every item of a bounded list of an answer about files on disk; an answer about content handed in
# (check_new_code, pre_flight_check, enforcement_check, check_naming, a blocked write) has none: no command reads
# content that is not on disk (finding k3road-15)
EVERY_ONE = "check --format json and --format sarif give every one"


def bound_words(listed: str, count: int, unit: str, on_disk: bool, ways: Optional[Iterable[str]] = None) -> Any:
    """The one sentence of an MCP answer's bound (the designer's condition on his answer 10 (c): the bound is stated
    in the answer, the rest said to be left out), when the list `listed` holds fewer of its `count` items than there
    are: how many it lists, how many it leaves out and, for files on disk, the way that gives every one; ways, when
    given, say instead where the items left out can be had (notes_omitted: one clause per kind of note;
    bounded_warnings; an empty ways names no place)"""
    if count <= SKIPS_SHOWN:
        return ABSENT
    sentence = f"{listed} lists the first {SKIPS_SHOWN} of {count} {unit} and leaves out the other {count - SKIPS_SHOWN}"
    if ways is not None:
        return "; ".join((sentence, *ways))
    return f"{sentence}; {EVERY_ONE}" if on_disk else sentence


# The way that gives every note about the rules files (about_the_rules), whatever was handed in: headrace rules check
# lints the same files and names each setting not read in the same words (the lead's ruling LR-W K6 1, agreed by the
# designer: Ruled 14 of 2026-12-22); the records' sentence with it in the place of the check command
RULES_EVERY_ONE = "headrace rules check gives every one"
# What the bound of the notes of an answer about content handed in says of the notes it leaves out that are not about
# the rules: no command reads that content (the designer's condition on his answer 21 (a) of 2026-12-22)
HANDED_IN = "the content was handed in and no command gives the rest"
# The context key of an answer that holds the notes about the rules files of its call (about_the_rules), and the one
# that holds the notes about the project on disk (about_the_project)
RULES = "notes_about_the_rules"
PROJECT = "notes_about_the_project"
# The way that gives every note about the project on disk: the top of the project's answer
PROJECT_EVERY_ONE = "check . --format json and --format sarif give every one"


def notes_omitted(notes: Iterable[str], rules: Iterable[str], on_disk: bool, project: Iterable[str] = ()) -> Any:
    """The bound of an MCP answer's notes stated in words (the designer's answer 21 (a) of 2026-12-22: the first
    SKIPS_SHOWN lines, a count beside, the bound stated), when notes are more than it lists (bound_words decides
    when): bound_words' sentence, then, for each kind of note it leaves out, where every one of them can be had: the
    notes about the rules files (rules) by headrace rules check, whatever was handed in; for content on disk
    (on_disk) every other note by the check command; for content handed in, the notes about the project on disk
    (project) by check . --format json (the lead's ruling of 2026-12-23 on k6c2-2), the notes of the content by none.
    One clause when one kind is left out; one per kind otherwise ("one answer may carry two sentences about the rest,
    one per kind of note": Ruled 14, agreed; with the project's, up to three)"""
    from headrace.visible import count_noun, visible
    notes = list(notes)
    rules_said = {said for note in rules for said in (note, visible(note))}
    project_said = set() if on_disk else {said for note in project for said in (note, visible(note))} - rules_said
    left = notes[SKIPS_SHOWN:]
    of_rules = sum(1 for note in left if note in rules_said)
    of_project = sum(1 for note in left if note in project_said and note not in rules_said)
    others = len(left) - of_rules - of_project
    kinds = [(count, alone, with_count) for count, alone, with_count in (
        (of_rules, RULES_EVERY_ONE, f"{RULES_EVERY_ONE} of the {count_noun(of_rules, 'note')} about the rules files"),
        (of_project, PROJECT_EVERY_ONE, f"{PROJECT_EVERY_ONE} of the {count_noun(of_project, 'note')} about the project"),
        (others, EVERY_ONE if on_disk else HANDED_IN,
         f"{EVERY_ONE} of the other {others}" if on_disk else f"of the other {others}, {HANDED_IN}")) if count]
    ways = [kinds[0][1]] if len(kinds) == 1 else [with_count for _, _, with_count in kinds]
    return bound_words("skipped_checks", len(notes), "notes", on_disk, ways)


# The place that gives every line an MCP scan answer leaves out of its warnings, in words (the lead's ruling of
# 2026-12-23 on line N of design K6: no command of the command line was shown to give every one, the Python API does). Of a
# list made from the scan's warnings, the API's scan results: they give every warning of the scan, which every line left
# out is, but not the line the tool adds itself (scan_tools.unmeasured_first), which stands first and is always listed; of
# dependency_report's list, which holds the one note of the cut dependency edges too, the API's dependency report,
# whose list it is
SCAN_WAY = "Headrace.scan_project() of the Python API gives every warning of the scan"
REPORT_WAY = "Headrace.get_dependency_report(diagrams=()) of the Python API gives every one"


class Warned(NamedTuple):
    """The warnings of an MCP answer as the tool that makes the list hands them to its bound (bounded_warnings), with
    what it alone knows of them: way, the place that gives every line past the bound (SCAN_WAY, REPORT_WAY; "" for a
    list no place was shown to give)"""
    lines: List[str]
    way: str = ""


def bounded_warnings(warned: Warned) -> Dict:
    """The warnings of an MCP scan answer as it gives them (line N of design K6; the designer's Ruled 13 of
    2026-12-22, agreed: "One bound of 20 with a count stated first, for every project-level warning in MCP scan
    answers"): the first SKIPS_SHOWN lines of the whole list, in its order, no line exempt (the lead's ruling of
    2026-12-23: Ruled 13 is of the whole list); warnings_count, the number of every line of the list, those left out
    included; and, when lines are left out, warnings_omitted: bound_words' sentence with the place that gives every one
    of them. A list handed with no place has the sentence with none"""
    lines = list(warned.lines)
    found: Dict = {"warnings": lines[:SKIPS_SHOWN], "warnings_count": len(lines)}
    omitted = bound_words("warnings", len(lines), "warnings", True, [warned.way] if warned.way else [])
    if omitted is not ABSENT:
        found["warnings_omitted"] = omitted
    return found


def _notes_omitted(slot: _Slot, notes: Iterable[str], on_disk: bool) -> Any:
    return notes_omitted(notes, slot.context.get(RULES, ()), on_disk, slot.context.get(PROJECT, ()))


def _carried(slot: _Slot, key: str) -> Any:
    """The value the source itself carries under key (a mapping's key or an object's attribute), ABSENT without one"""
    return slot.source.get(key, ABSENT) if isinstance(slot.source, Mapping) else getattr(slot.source, key, ABSENT)


def _skips_omitted(count: int, on_disk: bool = True) -> Any:
    """The bound of an MCP answer's skips stated in words, when it holds fewer records than there are"""
    return bound_words("skips", count, "records", on_disk)


def bounded_skips(part: Mapping, on_disk: bool = True, rules: Iterable[str] = (), project: Iterable[str] = ()) -> Dict:
    """A part of an answer the API built (a write's check) as an MCP answer gives it: its notes bounded, with their
    count and the bound in words after them (core_result_layouts.MCP_NOTES; rules: the notes about the rules files,
    which headrace rules check gives), its skips bounded, with their count and the bound in words after them, by
    the slots of core_result_layouts.MCP_SKIPS (on_disk: whether the content it judged is on disk, so that a command
    gives every record); the rest as it is"""
    from headrace.core_result_layouts import MCP_NOTES, MCP_NOTES_HANDED, MCP_SKIPS, MCP_SKIPS_HANDED
    listed = {"skips": MCP_SKIPS if on_disk else MCP_SKIPS_HANDED,
              "skipped_checks": MCP_NOTES if on_disk else MCP_NOTES_HANDED}
    if not any(isinstance(part.get(key), list) for key in listed):
        return dict(part)
    slot = _Slot(part, None, {}, {}, {RULES: tuple(rules), PROJECT: tuple(project)})
    found: Dict = {}
    for key, item in part.items():
        if key not in listed or not isinstance(item, list):
            found[key] = item
            continue
        for name in listed[key]:
            given = _value(name, slot)
            if given is not ABSENT:
                found[name.partition("@")[0]] = given
    return found


def merged(given: Dict, added: Dict) -> Dict:
    """given with the values of added: a key given has keeps its place and takes added's value; a key it has not
    follows the key added gives before it (skipped_checks_count right after skipped_checks), or, with none before
    it in given, ends the answer. The one maker of the order of an answer two layouts give (the API's answer of a write
    and what the MCP tool safe_write adds to it), whichever road refuses the path"""
    after: Dict[Any, list] = {}
    previous = None
    for key in added:
        if key in given:
            previous = key
        else:
            after.setdefault(previous, []).append(key)
    found: Dict = {}
    for key, item in given.items():
        found[key] = added.get(key, item)
        found.update((name, added[name]) for name in after.get(key, ()))
    found.update((name, added[name]) for name in after.get(None, ()))
    return found


def about_the_rules(guard: Any) -> tuple:
    """The notes about the rules files: the loader's notes of the settings it did not read as written
    (config_manager.not_read_notes, in the order it met them), which headrace rules check gives every one of, whatever
    was handed in (the lead's ruling LR-W K6 1, agreed by the designer: Ruled 14 of 2026-12-22); none for a guard
    without a loader"""
    manager = getattr(guard, "_config_manager", None)
    if manager is None:
        manager = getattr(getattr(guard, "_checker", None), "config_manager", None)
    return tuple(getattr(manager, "not_read_notes", None) or ())


def about_the_project(guard: Any) -> tuple:
    """The notes about the project on disk that a result of content handed in names beside the notes about the rules:
    those the guard names outside a check (Headrace.not_read_notes: detection's kept notes, the root's record, the
    scan map's notes, such as the line of a record of another file) less the notes about the rules. check . --format
    json gives every one of them at its top (the lead's ruling of 2026-12-23 on finding k6c2-2: such a note never says
    that no command gives the rest)"""
    rules = set(about_the_rules(guard))
    return tuple(note for note in getattr(guard, "not_read_notes", None) or () if note not in rules)


def notes_context(guard: Any) -> Dict:
    """The context an MCP answer's notes are bounded in: the notes about the rules files and about the project on disk
    of the call (notes_omitted names where every note of each kind can be had)"""
    return {RULES: about_the_rules(guard), PROJECT: about_the_project(guard)}


def notes_at_top(guard: Any) -> tuple:
    """The notes an MCP answer about many files (the MCP tool check_project) gives once at its top and no longer in
    each entry of its files: the notes about the rules files (about_the_rules; the designer's answer 20 (c) of
    2026-12-22, "the MCP answers carry the advice once at the top"). The one place that decides which notes go there
    (the lead's ruling of 2026-12-23 on K6 C2b, items 2 and 15: the other notes every result lists, of the files of
    the project not used and detection's kept ones, stay in each entry)"""
    return about_the_rules(guard)


# The context key of an answer about many files that holds the notes its top gives once (notes_at_top)
AT_TOP = "notes_at_top"


def _own(slot: _Slot, at_top: bool = True) -> Any:
    """What of the result of an entry of a directory's answer is its file's own: the one judge's answer
    (result_notes.of_the_file), the names compared in the form the product gives a name it judged (normalize_name,
    C07-6 and K2 line 2: a backslash is part of a name on macOS and Linux); with at_top, the notes the top of the
    answer gives once (the answer's context AT_TOP, notes_at_top) handed to the judge as the loader's, so that they are
    no file's own"""
    from headrace import result_notes
    from headrace.checkers.path_globs import normalize_name
    source = slot.source
    return result_notes.of_the_file(source.file, getattr(source, "skipped_checks", None) or (),
                                    getattr(source, "skips", None) or (),
                                    getattr(slot, "context", {}).get(AT_TOP, ()) if at_top else (),
                                    normalize=normalize_name)


def _notes_at_top_count(slot: _Slot) -> int:
    """The number of the notes of an entry's result that the top of the answer gives once instead (notes_at_top): those
    the one judge takes out of the entry's notes when it is handed them, and only those"""
    return len(_own(slot, at_top=False).notes) - len(_own(slot).notes)


def _computed(key: str) -> Callable:
    return lambda slot: slot.computed.get(key, ABSENT)


def _baseline(source: Any) -> Any:
    return baseline_keys(source).get("baseline", ABSENT)


def _write_time_of(slot: _Slot) -> List:
    from headrace.core_result_written import write_time
    return write_time(slot.context)


def _written(slot: _Slot, index: int, otherwise: Callable) -> Any:
    """A value of the answer of a write that took place (core_result_written.verdict): its index, or otherwise(slot)
    without write-time findings"""
    from headrace.core_result_written import verdict
    found = verdict(slot.source, slot.context)
    return otherwise(slot) if found is None else found[index]


def _written_check(slot: _Slot) -> Any:
    from headrace.core_result_written import write_time, written_check
    sentence = slot.own.get("post_check", ABSENT)
    return sentence if sentence is ABSENT or not write_time(slot.context) else written_check(sentence, slot.source,
                                                                                            slot.context)


_PLAIN: Dict[str, Callable] = {
    "file": lambda slot: slot.source.file,
    "risk_score": lambda slot: slot.source.risk_score,
    "go_ahead": lambda slot: slot.source.go_ahead,
    "risk_level": lambda slot: slot.source.risk_level,
    "summary": lambda slot: slot.source.summary,
    "skipped_checks": lambda slot: list(getattr(slot.source, "skipped_checks", None) or []),
    "skips": lambda slot: skips_of(slot.source),
    "thresholds": lambda slot: dict(getattr(slot.source, "thresholds", None) or {}),
    "score_points": lambda slot: dict(getattr(slot.source, "score_points", None) or {}),
    "block_reason": _reason,
    "baseline": lambda slot: _baseline(slot.source),
    # a result without a mode (no check ran for the file) has no key
    "analysis_mode": lambda slot: _mode(getattr(slot.source, "analysis_mode", None)),
}
# only a result of a project whose rules name a second opinion has the key (core_second_opinion)
_PLAIN[OPINION_SLOT] = lambda slot: _opinion(slot.source)
_VARIANTS: Dict[str, Callable] = {
    "risk_level@derived": _risk_level,
    "risk_level@if_set": _if_set,
    "risk_level@get": lambda slot: _verdict_key(slot.source, "risk_level"),
    "baseline@if_attribute": lambda slot: _if("baseline" in slot.source.__dict__,
                                              slot.source.__dict__.get("baseline")),
    "baseline@without_moves": lambda slot: _if("baseline" in slot.source.__dict__, _without_moves(
        slot.source.__dict__.get("baseline"))),
    # the pre-write check's counts; with force=True, which makes no pre-write check, the written file's (step 3)
    "baseline@pre": lambda slot: _baseline(slot.context.get("pre") or slot.source),
    "check@enforcement": lambda slot: _enforcement_part(slot.context.get("check")),
    "skipped_checks@write": lines_of_a_write,
    # report --format json: the notes of the whole and of each file, given with the report's verdict (AZL-20)
    "skipped_checks@notes": lambda slot: _if("notes" in slot.context, list(slot.context.get("notes") or ())),
    "skipped_checks@entry": lambda slot: _if("notes" in slot.context, list(slot.source.get("skipped_checks") or [])),
    # the records of cuts: the first SKIPS_SHOWN in an MCP answer, every one counted, the bound stated when it cuts
    "skips@bounded": lambda slot: skips_shown(skips_of(slot.source)),
    "skips_count@all": lambda slot: len(skips_of(slot.source)),
    "skips_omitted@bounded": lambda slot: _skips_omitted(len(skips_of(slot.source))),
    # an entry of check_project's files: the records of its result that the top of the answer gives once (answer 9 (c)
    # of 2026-12-22)
    "skips_at_top_count@others": lambda slot: _own(slot).others,
    # and the number of the notes about the rules its result names, which the top of the answer gives once (the
    # designer's answer 20 (c) of 2026-12-22; a key of its own, not a wider skips_at_top_count: LR-W K6 2)
    "notes_at_top_count@rules": _notes_at_top_count,
    # and its own: the notes and records of its result less those (and less the notes the top gives once), bounded,
    # counted and the bound stated
    "skips@bounded_own": lambda slot: skips_shown(_own(slot).records),
    "skips_own_count@of_the_file": lambda slot: len(_own(slot).records),
    "skips_omitted@bounded_own": lambda slot: _skips_omitted(len(_own(slot).records)),
    # the same for content handed in, not read from disk: no command gives the rest (k3road-15)
    "skips_omitted@handed": lambda slot: _skips_omitted(len(skips_of(slot.source)), on_disk=False),
    # a write's: on disk when it was written, handed in when it was not
    "skips_omitted@write": lambda slot: _skips_omitted(len(skips_of(slot.source)),
                                                       on_disk=getattr(slot.source, "action", None) == "written"),
    "skips_omitted@carried": lambda slot: _carried(slot, "skips_omitted"),
    # the number of the notes an MCP answer could list (the designer's answer 21 (a) of 2026-12-22: "a count key
    # added first and kept"), beside its skipped_checks: of the result, of an enforcement result, of a source no check
    # runs for (check_dependency), of an entry of check_project's files (its own)
    # and their first SKIPS_SHOWN, the bound stated in words when it leaves some out (one bound for the notes and the
    # records: "one bound for both lists is the simpler rule to state", the designer's answer 21 (a))
    "skipped_checks@bounded": lambda slot: notes_of(slot.source)[:SKIPS_SHOWN],
    "skipped_checks@bounded_carried": lambda slot: list(slot.source.skipped_checks)[:SKIPS_SHOWN],
    "skipped_checks@bounded_if_given": lambda slot: _if(hasattr(slot.source, "skipped_checks"), list(
        getattr(slot.source, "skipped_checks", None) or ())[:SKIPS_SHOWN]),
    "skipped_checks@bounded_own": lambda slot: list(_own(slot).notes)[:SKIPS_SHOWN],
    "skipped_checks_omitted@bounded": lambda slot: _notes_omitted(slot, notes_of(slot.source), True),
    "skipped_checks_omitted@handed": lambda slot: _notes_omitted(slot, notes_of(slot.source), False),
    "skipped_checks_omitted@carried": lambda slot: _carried(slot, "skipped_checks_omitted"),
    "skipped_checks_omitted@handed_carried": lambda slot: _notes_omitted(slot, slot.source.skipped_checks, False),
    "skipped_checks_omitted@if_given": lambda slot: (_notes_omitted(slot, slot.source.skipped_checks, True)
                                                     if hasattr(slot.source, "skipped_checks") else ABSENT),
    "skipped_checks_omitted@bounded_own": lambda slot: _notes_omitted(slot, _own(slot).notes, True),
    # a write's: on disk when it was written, handed in when it was not (the lead's ruling of 2026-12-23 on K6 C2c)
    "skipped_checks_omitted@write": lambda slot: _notes_omitted(slot, notes_of(slot.source),
                                                                getattr(slot.source, "action", None) == "written"),
    "skipped_checks_count@all": lambda slot: len(notes_of(slot.source)),
    "skipped_checks_count@carried": lambda slot: len(slot.source.skipped_checks),
    "skipped_checks_count@if_given": lambda slot: _if(hasattr(slot.source, "skipped_checks"),
                                                      len(getattr(slot.source, "skipped_checks", None) or ())),
    "skipped_checks_count@of_the_file": lambda slot: len(_own(slot).notes),
    # check_project's directories a file switched off: the first SKIPS_SHOWN, and their number
    "directories_not_entered@bounded": lambda slot: _if("directories_not_entered" in slot.computed, list(
        slot.computed.get("directories_not_entered") or ())[:SKIPS_SHOWN]),
    "directories_not_entered_count@computed_all": lambda slot: _if("directories_not_entered" in slot.computed, len(
        slot.computed.get("directories_not_entered") or ())),
    # and the bound stated, as skips_omitted states it for the records (k3road-1)
    "directories_not_entered_omitted@bounded": lambda slot: bound_words(
        "directories_not_entered", len(slot.computed.get("directories_not_entered") or ()), "directories", True),
    # check_dependency's, given beside its skipped_checks only (a source no check runs for)
    "skips@bounded_if_given": lambda slot: _if(hasattr(slot.source, "skipped_checks"),
                                               skips_shown(skips_of(slot.source))),
    "skips_count@if_given": lambda slot: _if(hasattr(slot.source, "skipped_checks"), len(skips_of(slot.source))),
    "skips_omitted@if_given": lambda slot: (_skips_omitted(len(skips_of(slot.source)))
                                            if hasattr(slot.source, "skipped_checks") else ABSENT),
    # the records of the check a write made, for a file it blocked or wrote, as skipped_checks@write gives its notes
    "skips@write": records_of_a_write,
    "score_points@carried": lambda slot: dict(slot.source.score_points),
    "score_points@if_any": lambda slot: _if(bool(_PLAIN["score_points"](slot)), _PLAIN["score_points"](slot)),
    "block_reason@carried": lambda slot: _if(bool(getattr(slot.source, "block_reason", None)),
                                             getattr(slot.source, "block_reason", None)),
    "block_reason@or_none": lambda slot: (None if _verdict_key(slot.source, "go_ahead")
                                          else getattr(slot.source, "block_reason", None)),
    "violations@counted": lambda slot: [violation(item) for item in _counted(slot)],
    "violations@all": lambda slot: [violation(item) for item in slot.source.violations],
    "violations@shown": lambda slot: [violation(item, "check") for item in slot.shown],
    "violations@objects": lambda slot: slot.source.violations,
    "violations@carried": lambda slot: slot.source.violations,
    "violations@attributes": lambda slot: [item.__dict__ for item in slot.source.violations],
    "violations@counted_items": lambda slot: counted_items(slot.source.violations),
    "violations@report": lambda slot: [violation(item, "report") for item in slot.shown],
    "violations@none": lambda slot: [],
    "violations_count@counted": lambda slot: len(_counted(slot)),
    "violations_count@all": lambda slot: len(slot.source.violations),
    "violations_count@get": lambda slot: len(slot.source.get("violations", [])),
    "file@item": lambda slot: slot.source["file"],
    "risk_score@get": lambda slot: _verdict_key(slot.source, "risk_score"),
    "risk_score@or_zero": lambda slot: slot.source.risk_score if slot.source else 0,
    "risk_score@refused": lambda slot: 100,
    "risk_score@written": lambda slot: _written(slot, 1, lambda slot: slot.source.risk_score),
    "post_check@written": _written_check,
    "violations@written": lambda slot: _if(bool(_write_time_of(slot)), list(slot.source.violations) + _write_time_of(slot)),
    "score_points@written": lambda slot: _written(slot, 0, lambda slot: dict(slot.source.score_points)),
    "block_reason@written": lambda slot: _written(slot, 3, _VARIANTS["block_reason@carried"]) or ABSENT,
    "baseline@or_none": lambda slot: slot.source.__dict__.get("baseline"),
    "go_ahead@get": lambda slot: _verdict_key(slot.source, "go_ahead"),
    "summary@report": lambda slot: answer("cli.report.json:summary", None, own=slot.own["summary"],
                                          computed=slot.computed, _part=True),
    "files@report": lambda slot: [answer("cli.report.json:files[]", entry, context={
        **slot.context, "check": _entry_check(slot.context.get("check_files"), entry)}, _part=True)
        for entry in slot.source],
    "files@check": lambda slot: _if(slot.context.get("files") is not None, [
        answer("cli.check.json:files[]", entry, _part=True) for entry in slot.context.get("files") or ()]),
    "files@counted": lambda slot: [answer("mcp.check_project:files[]", entry, _part=True, context={
        AT_TOP: slot.context.get(AT_TOP, ()), RULES: slot.context.get(RULES, ()), PROJECT: slot.context.get(PROJECT, ())})
        for entry in slot.context.get("files") or ()],
    "unreadable_dirs": lambda slot: _if(bool(slot.context.get("unreadable_dirs")),
                                        list(slot.context.get("unreadable_dirs") or ())),
}


def _without_moves(counts: Any) -> Any:
    """Baseline counts without moved_from (None as it is)"""
    return counts if not isinstance(counts, dict) else {key: value for key, value in counts.items() if key != "moved_from"}


def _entry_check(results: Optional[Mapping], entry: Mapping) -> Optional[Mapping]:
    """The check of report's entry of a file to splice: check's result of the same file (a directory report hands
    them over by file), none for a one-file report, whose entry is frozen"""
    found = (results or {}).get(entry["file"])
    return None if found is None else {"source": found}


def _check_slot(context: Mapping) -> Optional[_Slot]:
    """What the slots a splice gives see: the arguments of the spliced layout's own answer (context "check": source,
    shown, computed, context), None when the answer has none"""
    check = context.get("check")
    if not check:
        return None
    shown = check.get("shown")
    return _Slot(check.get("source"), list(shown) if shown is not None else None, {}, check.get("computed") or {},
                 check.get("context") or {})


def _enforcement_part(check: Any) -> Any:
    """A write's check: the enforcement result of the check the write made, by its layout; none without a check"""
    if check is None:
        return ABSENT
    return answer("api.safe_write:check", check, own={"passed": check.passed, "message": check.message,
                                                      "action_taken": check.action_taken}, _part=True)


def _value(name: str, slot: _Slot) -> Any:
    """The value of one slot of a layout, ABSENT when the answer has none"""
    key, _, how = name.partition("@")
    if name in _VARIANTS:
        return _VARIANTS[name](slot)
    if how == "computed":
        return _computed(key)(slot)
    if how == "if_given":
        return _if(hasattr(slot.source, key), _PLAIN[key](slot) if hasattr(slot.source, key) else None)
    if how == "own" or key not in BY_PATH:
        return slot.own.get(key, ABSENT)
    return _PLAIN[key](slot)


def value(name: str, source: Any, default: Any = None) -> Any:
    """The value one slot gives for source (default when the slot has none): what an entry point reads of its answer
    before it is built, as pre_flight_check its risk level"""
    found = _value(name, _Slot(source, None, {}, {}, {}))
    return default if found is ABSENT else found


# The layouts of the parts of an answer (core_result_layouts.PARTS)
_PARTS = PARTS


def _named(layout: str) -> set:
    """The keys the slots of a layout and of the layouts of its parts name"""
    names = set()
    for name in spliced(layout):
        names.add(name.partition("@")[0])
        if name in _PARTS:
            names |= _named(_PARTS[name])
    return names


def _check_named(layout: str, own: Mapping, computed: Mapping) -> None:
    named = _named(layout)
    for kind, values in (("own", own), ("computed", computed)):
        unnamed = [key for key in values if key not in named]
        if unnamed:
            raise UnnamedKey(f"layout {layout} names no slot for the {kind} value(s) {', '.join(map(str, unnamed))}")
    for name in LAYOUTS[layout]:  # the own values of a part given as one mapping (report's summary object)
        key = name.partition("@")[0]
        if name in _PARTS and isinstance(own.get(key), Mapping):
            _check_named(_PARTS[name], own[key], {key: value for key, value in computed.items()
                                                    if key in _named(_PARTS[name])})


def answer(layout: str, source: Any, *, shown: Optional[Iterable] = None, own: Optional[Mapping] = None,
           computed: Optional[Mapping] = None, context: Optional[Mapping] = None, _part: bool = False) -> Dict:
    """The dictionary of an answer by its layout: each slot's value in the layout's order, a slot without a value left
    out; an own or computed value no slot names raises UnnamedKey (a part of an answer is checked with its whole)"""
    own, computed = own or {}, computed or {}
    if not _part:
        _check_named(layout, own, computed)
    slot = _Slot(source, list(shown) if shown is not None else None, own, computed, context or {})
    found: Dict = {}
    for name in expanded(layout):
        if name.startswith(SPLICE):  # the slots of another layout, from the arguments of its own answer
            inner = _check_slot(slot.context)
            if inner is not None and not _part:
                _check_named(name[len(SPLICE):], {}, inner.computed)
            pairs = [] if inner is None else [(item, _value(item, inner)) for item in splice_slots(layout, name)]
        else:
            pairs = [(name, _value(name, slot))]
        found.update((item.partition("@")[0], value) for item, value in pairs if value is not ABSENT)
    return found
