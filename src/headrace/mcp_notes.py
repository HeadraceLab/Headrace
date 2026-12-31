"""
MCP notes - the note of a rules file that cannot be loaded in the answers of the data tools (the designer's answer 1.3
B, the lead's Q2 of 2026-11-30): the tools that return data the rules file shapes carry the words of the finding every
check result carries then (core_rules_file) in `notes`, a list of strings, last; the key is absent while the rules
load, and generate_rules, which always gives its notes, adds the words to them. Also the instructions' sentence of
the files of the rules that cannot be loaded (gate_line: each file's path by the one writer of values,
mcp_sections.path_value; whether a sentence carries the gate's words, marked once beside the sentences, GATE_WORDS), and the one exit of the instructions (fitted, with one_line_each: the last net under the
rule every line is written by).
"""
import os
import unicodedata
from typing import Any, List, NamedTuple

from .core_rules_file import RULES_FILE, all_unloaded, finding, rules_unloaded_of_guard
from .guard_analysis import edge_note
from .mcp_answer import NOTES
from .mcp_sections import path_value, with_rules_note

# The data tools whose answer the rules file shapes (naming, layers, size limits, scope and scan settings)
DATA_TOOLS = frozenset({"check_naming", "check_dependency", "suggest_refactoring", "analyze_architecture",
                        "dependency_report", "scan_project", "visualize_dependencies", "visualize_cycles",
                        "generate_rules"})


# The data tools whose answer says the files that cannot be loaded itself, with the names of the repository in them as
# its notes write them (generate_rules: guard_analysis.generated_rules, design K12, line Q): no second copy is added
SAYS_ITS_OWN = frozenset({"generate_rules"})


def with_unloaded_note(tool_name: str, guard: Any, result: Any) -> Any:
    """result with the note when tool_name is one of DATA_TOOLS, result is an answer object (not an error) and the
    guard's rules file cannot be loaded; otherwise result itself"""
    if tool_name not in DATA_TOOLS or tool_name in SAYS_ITS_OWN or not isinstance(result, dict) or "error" in result:
        return result
    unloaded = all_unloaded(guard)
    if not unloaded:
        return result
    notes = list(result.get(NOTES) or [])
    others = {key: value for key, value in result.items() if key != NOTES}
    messages = [finding(each).message for each in unloaded]
    return {**others, NOTES: notes + [m for m in messages if m not in notes]}  # generate_rules gives them itself


# The tools whose answer reads the dependency edges of the project (the cycles, the diagrams, graph.json): each says
# the cuts that leave the edges short in one note (guard_analysis.edge_note) in its notes (H2 of 2026-12-12; N-258).
# scan_trend shows recorded snapshots, which name their own cut (trend.trend_report's notes)
EDGE_TOOLS = frozenset({"suggest_refactoring", "analyze_architecture", "dependency_report", "visualize_dependencies",
                        "visualize_cycles", "sync_export"})


def with_edge_notes(tool_name: str, guard: Any, result: Any) -> Any:
    """result with the one note of the cut edges added to its notes when tool_name is one of EDGE_TOOLS, result is an answer
    object (not an error) and the edges of the project are cut; otherwise result itself"""
    if tool_name not in EDGE_TOOLS or not isinstance(result, dict) or "error" in result:
        return result
    cut = edge_note(guard) if getattr(guard, "project_map", None) else []  # none without scan results
    if not cut:
        return result
    notes = list(result.get(NOTES) or [])
    others = {key: value for key, value in result.items() if key != NOTES}
    return {**others, NOTES: notes + [note for note in cut if note not in notes]}


def with_notes(tool_name: str, guard: Any, result: Any, session: Any = None) -> Any:
    """result with the notes of the session: a cut of the edges the answer read (with_edge_notes), the rules files
    changed since they were read (mcp_sections.with_rules_note), then the files that cannot be loaded
    (with_unloaded_note), then a file the session now loads, said once (mcp_retry.said_once)"""
    from .mcp_retry import said_once
    noted = with_edge_notes(tool_name, guard, result)
    return said_once(session, with_unloaded_note(tool_name, guard, with_rules_note(tool_name, guard, noted)))


def in_session(guard: Any) -> Any:
    """guard (a Headrace the MCP server made) with its rules file that cannot be loaded marked as read by a session, whose
    finding then says that the session tries the file again at each check (core_rules_file.SESSION); guard itself"""
    checker = getattr(guard, "_checker", None)
    for name in ("rules_unloadable", "enforcement_unloadable", "listing_unloadable"):
        unloaded = getattr(checker, name, None)
        if unloaded is not None:
            setattr(checker, name, unloaded._replace(session=True))
    families = getattr(checker, "family_unloadable", None)
    if families:
        checker.family_unloadable = {family: each._replace(session=True) for family, each in families.items()}
    return guard


# The instructions' words for each file of the session that cannot be loaded, after the pass rule (the lead's L3;
# the three files alike since the designer's answers Q1 to Q3): with enforcement.enabled false safe_write warns and
# writes, and the sentence says so (the second look's L5), but never while the rules file cannot be loaded, which closes
# every file of the project to safe_write (core_second_opinion_closed.NotLoaded; the lead's ruling of 2026-12-22 on
# k1a1-2): then the sentence says that enforcement_check alone warns; the session tries the file again at each check
# (Q2)
NOTHING_PASSES = ("While {subject} cannot be loaded, no check passes and no write goes through until a person "
                  "repairs it; the session tries it again at each check.")
NOTHING_PASSES_UNENFORCED = ("While {subject} cannot be loaded, no check passes until a person repairs it; safe_write "
                             "still writes, with a warning, since enforcement.enabled is false; the session tries it "
                             "again at each check.")
NOTHING_PASSES_CLOSED = ("While {subject} cannot be loaded, no check passes and no write goes through until a person "
                         "repairs it; enforcement_check warns, since enforcement.enabled is false; the session tries it "
                         "again at each check.")
# A family's file holds back the files of its family only
FAMILY_PASSES = ("While {subject} cannot be loaded, no file of the family {family} passes a check or a write until a "
                 "person repairs it; the session tries it again at each check.")
FAMILY_PASSES_UNENFORCED = ("While {subject} cannot be loaded, no file of the family {family} passes a check until a "
                            "person repairs it; the session tries it again at each check.")


# Several files that cannot be loaded, in one sentence (the lead's invariant D: the state is never cut, and costs a
# bounded number of characters); enforcement_status names them all in rules_problems
FOLDED = ("While {count} files of the rules cannot be loaded ({first} and {more} more: ask enforcement_status for the "
          "others), no check of a file they reach passes and no write of one goes through until a person repairs "
          "them; the session tries them again at each check.")
FOLDED_UNENFORCED = ("While {count} files of the rules cannot be loaded ({first} and {more} more: ask enforcement_status "
                     "for the others), no check of a file they reach passes until a person repairs them; safe_write "
                     "still writes, with a warning, since enforcement.enabled is false; the session tries them again "
                     "at each check.")
FOLDED_CLOSED = ("While {count} files of the rules cannot be loaded ({first} and {more} more: ask enforcement_status for "
                 "the others), no check of a file they reach passes and no write goes through until a person repairs "
                 "them; enforcement_check warns, since enforcement.enabled is false; the session tries them again at "
                 "each check.")
# Whether each sentence of a state carries the gate's words (that enforcement.enabled is false, so safe_write writes),
# marked once, here, beside the sentences (the lead's work order w81 of 2026-12-19 for line ra2, ruling 1): the
# deviation enforcement.enabled is left out of the instructions only where the record of what was sent holds a line
# made with a sentence marked True (mcp_deviations.Sent.gate_off), never because of the state alone. A sentence of a
# state that is not in this table cannot be sent (gate_line asks it by its key)
GATE_WORDS = {NOTHING_PASSES: False, NOTHING_PASSES_UNENFORCED: True, NOTHING_PASSES_CLOSED: True, FAMILY_PASSES: False,
              FAMILY_PASSES_UNENFORCED: False, FOLDED: False, FOLDED_UNENFORCED: True, FOLDED_CLOSED: True}


class Stated(NamedTuple):
    """A line of the summary that a state writes to, and whether a sentence it was made with carries the gate's words
    (GATE_WORDS; core_second_opinion.GATE_WORDS)"""
    line: str
    gate_off: bool = False


def gate_line(guard: Any, sentence: str) -> Stated:
    """The instructions' pass rule, followed by NOTHING_PASSES (NOTHING_PASSES_UNENFORCED when enforcement.enabled is
    false, as the enforcement layer reads it; NOTHING_PASSES_CLOSED then for the rules file, which closes every write)
    for each file of the guard that cannot be loaded, with whether a
    sentence it holds carries the gate's words (GATE_WORDS)"""
    unloaded = all_unloaded(guard)
    if not unloaded:
        return Stated(sentence)
    from .config_deviations import _enforcement
    from .languages import family_label
    rules = rules_unloaded_of_guard(guard)  # it closes every write, the switch notwithstanding
    enforced = _enforcement(guard)["enabled"]
    if len(unloaded) > 1:  # several files in one sentence: the state costs a bounded number of characters (D)
        first = unloaded[0]
        named = _named(first) if first.family is not None else _subject(first)
        folded = FOLDED if enforced else FOLDED_CLOSED if rules is not None else FOLDED_UNENFORCED
        return Stated(f"{sentence} " + folded.format(count=len(unloaded), first=named, more=len(unloaded) - 1),
                      GATE_WORDS[folded])
    said, gate_off = [], False
    for each in unloaded:
        if each.family is not None:
            template = FAMILY_PASSES if enforced else FAMILY_PASSES_UNENFORCED
            said.append(template.format(subject=_named(each), family=family_label(each.family)))
        else:
            template = NOTHING_PASSES if enforced else NOTHING_PASSES_CLOSED if each is rules else \
                NOTHING_PASSES_UNENFORCED
            said.append(template.format(subject=_subject(each)))
        gate_off = gate_off or GATE_WORDS[template]
    return Stated(" ".join([sentence] + said), gate_off)


def _named(each) -> str:
    """A family file as the instructions name it: its project-relative path by the one writer (path_value: quoted when
    it did not come from Headrace itself, its own fixed name bare; the designer's answer 5 of 2026-12-18), or, outside
    the project, the words every output uses for such a file (the review's L3)"""
    if os.path.isabs(each.path) or each.path.startswith("../"):
        return f"a {each.kind} outside the project"
    return path_value(each.path, each.own)


def _subject(each) -> str:
    """The file as the instructions name it: the rules file without its path (their first line names it), another by
    its project-relative path, written as _named writes it (the instructions never name a place outside the project)"""
    if each.kind == RULES_FILE or os.path.isabs(each.path) or each.path.startswith("../"):
        return f"the {each.kind}"
    return f"the {each.kind} {path_value(each.path, each.own)}"


class Unsendable(ValueError):
    """A line of the instructions that the last net refuses (one_line_each); the summary says so in its own words
    (mcp_server.UNSENT_SUMMARY), never that the rules could not be read"""


def one_line_each(lines: List[str]) -> None:
    """Unsendable when a line of the instructions holds a line break (a character of Unicode category C, or the line
    and paragraph separators U+2028 and U+2029, categories Zl and Zp), any other character of category C (a control,
    format, surrogate, private-use or unassigned character) or a double quote: the rule every value is written by
    (mcp_sections._value; docs/GUIDE.md: "on one line"), held here for every line whoever made it. A last net only: the
    rule is made true where the lines are made (every value by the one writer, no sentence of the server's own with
    such a character or a quote: tests/test_instructions_paths_by_origin.py), so no line of the server reaches it.
    It counts no quotes: whether a quote is the boundary of a value is decided by construction, never by a parity of
    quotes at the exit (the lead's work order w70 of 2026-12-18, ruling 2). The one character let through is the
    placeholder of the project directory (mcp_sections.at_fixed_width), put back after the join. The error names the
    line by its place and the character by its code point, never its text"""
    from .mcp_sections import _held
    held = _held()[0]
    for index, line in enumerate(lines):
        for character in line:
            if character == '"' or character != held and _breaks_a_line(character):
                raise Unsendable(f"line {index + 1} of {len(lines)} of the instructions holds U+{ord(character):04X}, "
                                 "which no line of the instructions may hold; the instructions are not sent")


def _breaks_a_line(character: str) -> bool:
    """Whether a character may not stand in a line of the instructions: Unicode category C, and the line and
    paragraph separators U+2028 and U+2029 (categories Zl and Zp), which are not of category C but break a line all
    the same, and a line break is what this check is there to stop"""
    category = unicodedata.category(character)
    return category.startswith("C") or category in ("Zl", "Zp")


# The sentence directly after the rules sentence that says the rules are written by hand (the designer's answer of
# 2026-12-07: "the opening instructions say now that the YAML must be configured by hand"; the lead's words, one short
# form true in every state of the rules: a rules file in or outside the project, family files, none)
RULES_BY_HAND = "Rules files are written by hand (headrace rules check validates them)."
# The lines of the instructions that are sent whatever the budget (the lead's invariant D of 2026-11-30), beside the
# first line (which rules apply) and the last (the workflow): the sentence that the rules are written by hand, the
# pass rule with the state of the files that cannot be loaded, and the required second opinion's line (the
# designer's R24). Every other line may be left out by the fitting (mcp_fitting), whole
NEVER_CUT = (RULES_BY_HAND, "A check passes", "second_opinion ")


def fitted(lines: List[str], max_chars: int) -> str:
    """The lines joined, the middle ones cut with ... when the text would be longer than max_chars (only when the
    lines that are always sent, NEVER_CUT, do not fit by themselves). The one exit of the instructions: every line is
    first held to their rule (one_line_each), so that no line is sent that a value of the repository could have broken"""
    one_line_each(lines)
    text = "\n".join(lines)
    if len(text) <= max_chars:
        return text
    room = max(max_chars - len(lines[0]) - len(lines[-1]) - 5, 0)
    return "\n".join([lines[0], "\n".join(lines[1:-1])[:room].rstrip() + "...", lines[-1]])[:max_chars]
