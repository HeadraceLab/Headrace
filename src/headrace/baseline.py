"""
Baseline - the known findings of a project, kept in .headrace/baseline.json (written by headrace baseline)

A finding is identified by its fingerprint (file, type, subject). The subject holds no line number and no measured
value, so lines inserted above a finding, a grown measure, a longer list of other files or another interpreter version
leave it the same finding; the measure (file lines, a function's own lines, a container's lines, a class's methods)
is kept beside it. A duplicate body is the function that has it: which other functions share the body is no part of
the subject (design of the identities, ruling 1). At every gate (CoreChecker.make_result) the findings of a file are
marked known, new or worsened against the baseline's entries of that file, or, for a file without entries whose text
is the one recorded for a path with entries that no longer exists, against that path's (ruling 2): a known finding is
reported and not counted. A baseline that cannot be used (unreadable, not JSON, another format version, a malformed
entry) is never used: every finding counts. The file's formats are in baseline_file.
"""

import posixpath
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .baseline_file import (BASELINE_VERSION, DEFAULT_BASELINE_FILE, DIGEST_LENGTH, DIGESTS_FROM,  # noqa: F401
                            ENTRY_KEYS, MAX_BASELINE_BYTES, READ_VERSIONS, SEVERITY_RANK, TEST_FILE_SUBJECT,
                            VERSIONS_READ, Baseline, BaselineError, body_subject, entry_key, parse_baseline,
                            read_baseline, render, text_digest)
from .checkers.layer_pair import INSTALLED, STARTED
from .checkers.size import CLASS_FINDING
from . import config_loaded_files
from .safe_io import GIT_DIR_NAMES, _component_key
from .visible import SHOWN_LINE_CHARS, cut_text, noun_for, verb_for, visible
from .core_findings import (ACROSS_FILES, DUPLICATE_NAME, EMPTY, KIND, MEASURED, NOT_ACCEPTED, SAME_BODY, TEST_FILE,
                            WRITE_TIME, identity_of)

KNOWN, NEW, WORSENED = "known", "new", "worsened"
# A parse error is never known (rework B3-2): nothing else is checked in a file that does not parse, so a known one
# would let any unparsable content through; such a file is judged as without a baseline. Nor is a file or path error
# (queue row AZL-13, ruling U2): it says the file, or a path its check needs, could not be used (core_findings)
PARSE_ERROR, NEVER_KNOWN = KIND.parse_error, NOT_ACCEPTED
# Of those, the kinds that say the file was not read: such a file is judged as without a baseline. A finding only a
# check of code about to be written makes (WRITE_TIME, dependency_cycle) is never known either, but it says nothing of
# how the file was read: it alone is new, the file's other findings keep their marks (queue row AZL-62)
# (nor does a finding of a second opinion, never known because its provider may reword: the designer's answer 40)
UNREAD = tuple(kind for kind in NEVER_KNOWN if kind not in WRITE_TIME and kind != KIND.second_opinion)

# Size findings: (pattern at the start of the message, subject format, group of the measure)
_SIZE_SUBJECTS = (
    (re.compile(r"file exceeds \d+ lines? \((\d+) lines?\)"), "file", 1),
    (re.compile(r"container function '(.+?)' spans (\d+) lines?"), "container function '{}'", 2),
    (re.compile(r"function '(.+?)' has (\d+) lines? of its own"), "function '{}'", 2),
    (re.compile(r"function '(.+?)' exceeds \d+ lines? \((\d+) lines?\)"), "function '{}'", 2),
    # the nesting depth (size.max_nesting, answer 24): a known function that nests deeper is worsened
    (re.compile(r"function '(.+?)' exceeds \d+ levels? of nesting \((\d+) levels?\)"), "nesting of function '{}'", 2),
)
_DUPLICATION = re.compile(r"(.*?) name '(.+?)' is already defined in other files")
_SAME_BODY = re.compile(r"function '(.+?)' \(lines \d+-\d+, \d+ lines?\) has the same body as ")
# The tail of the last duplicate-body finding a file lists when the listing cap left functions out
# (checkers.duplication, duplication.content.max_findings): the gates lower the file's fixed count by it (ruling 7)
_LEFT_OUT = re.compile(r" \((\d+) more functions? of this file ha(?:s|ve) the same body as others\)$")
# The tail of a layer finding that rests on a directory above the importing file (checkers.layer_pair.started) says where
# Python was taken to start: the same import that main's own answer follows, or a stated root, is the same finding
_STARTED = re.compile(re.escape(STARTED) + ".*" + re.escape(INSTALLED) + ".*$", re.DOTALL)
_OWNED = ("function '", "container function '")  # the size subjects that name a function


def fingerprint(violation, owners: Optional[Dict[Tuple[str, int], str]] = None) -> Tuple[str, Optional[int]]:
    """(subject, measure) of a finding by its kind's identity rule (design ruling 2, core_findings): size `file`,
    `function 'X'`, `container function 'X'` or `class 'X'` with the measured value; duplication `<kind> name 'X'`;
    duplicate_content `function 'X'` (the function that has the body, as the message names it); parse_error "",
    test_presence TEST_FILE_SUBJECT; dependency its message without the tail that names a directory above the importing file;
    every other type its message as is. owners (python_owners): a function's name
    with its enclosing classes and functions, `function 'A.run'`, where the records give them (rework B3-3)"""
    rule, message = identity_of(violation.type), violation.message
    if rule == MEASURED:
        # a class-like type over its methods limit: its keyword and name (a nameless one its keyword), as the one
        # reader of such a finding reads it (checkers.size.CLASS_FINDING; rule 3 of the designer's answers of
        # 2026-12-07: every keyword's subject has the form of a class's)
        found = CLASS_FINDING.match(message)
        if found:
            return (f"{found[1]} '{found[2]}'" if found[2] is not None else found[1]), int(found[3])
        for pattern, subject, group in _SIZE_SUBJECTS:
            match = pattern.match(message)
            if match:
                name = (owners or {}).get((match[1], violation.line), match[1]) if group == 2 else None
                return subject.format(name) if group == 2 else subject, int(match[group])
    elif rule == DUPLICATE_NAME:
        match = _DUPLICATION.match(message)
        if match:
            return f"{match[1]} name '{match[2]}'", None
    elif rule == SAME_BODY:
        match = _SAME_BODY.match(message)
        if match:
            return f"function '{match[1]}'", None
    elif rule == EMPTY:
        return "", None
    elif violation.type == KIND.dependency:
        return _STARTED.sub("", message), None
    return (TEST_FILE_SUBJECT if rule == TEST_FILE else message), None


def python_owners(tree) -> Dict[Tuple[str, int], str]:
    """(name, line) -> the dotted path of each function of a Python syntax tree within its classes and functions
    ("A.run", "outer.inner"; a top-level function its name), walked without recursion (rework B3-3)"""
    import ast
    owners: Dict[Tuple[str, int], str] = {}
    stack = [(tree, "")]
    while stack:
        node, prefix = stack.pop()
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                path = f"{prefix}.{child.name}" if prefix else child.name
                if not isinstance(child, ast.ClassDef):
                    owners[(child.name, child.lineno)] = path
                stack.append((child, path))
            else:
                stack.append((child, prefix))
    return owners


class SourceOwners(dict):
    """The owners of a file of another language than Python (core_baseline.method_owners, ruling R2 iii): a method's
    subject names its class; against a format 2 baseline (pairs with bare), when it has no entry of that subject but
    one of the bare name, the finding takes the bare subject, so such a baseline pairs as it always did"""


def needs_owners(violations: Iterable) -> bool:
    """Whether a function size finding is among violations (its subject names its class, rework B3-3)"""
    return any(identity_of(v.type) == MEASURED and v.message.startswith(_OWNED) for v in violations)


def owners_for(tree, violations: Iterable) -> Optional[Dict[Tuple[str, int], str]]:
    """python_owners of tree when a function size finding needs it (None otherwise, and without a tree)"""
    return python_owners(tree) if tree is not None and needs_owners(violations) else None


def finding_entry(violation, file: str, owners: Optional[Dict] = None) -> Dict:
    """The baseline entry of a finding of file (owners: python_owners of the file, rework B3-3)"""
    subject, measure = fingerprint(violation, owners)
    entry = {"file": file, "type": violation.type, "subject": subject}
    if measure is not None:
        entry["measure"] = measure
    entry["severity"] = violation.severity
    return entry


def _rank(severity: str) -> int:
    return SEVERITY_RANK.get(severity, 0)


def pairs(entries: Dict[Tuple[str, str], List[Dict]], violations: Iterable,
          owners: Optional[Dict] = None, bare: bool = False) -> Tuple[List[Tuple], List[Dict]]:
    """Per fingerprint, the findings (in line order) paired with the entries of one file (in their order): the list of
    (finding, its measure, its entry or None) and the entries left unpaired; bare: the entries are those of a format 2
    baseline, where a method's bare name pairs (SourceOwners)"""
    groups: Dict[Tuple[str, str], List] = {}
    for violation in sorted(violations, key=lambda v: v.line or 0):
        subject, measure = fingerprint(violation, owners)
        if bare and isinstance(owners, SourceOwners) and (violation.type, subject) not in entries:
            bare = fingerprint(violation)[0]
            subject = bare if (violation.type, bare) in entries else subject
        groups.setdefault((violation.type, subject), []).append((violation, measure))
    paired = [(violation, measure, old[index] if index < len(old) else None)
              for key, found in groups.items() for old in [entries.get(key, ())]
              for index, (violation, measure) in enumerate(found)]
    unpaired = [entry for key, old in entries.items() for entry in old[len(groups.get(key, ())):]]
    return paired, unpaired


def judge(violation, measure: Optional[int], old: Optional[Dict]) -> Tuple[str, object]:
    """(mark, was) of a finding paired with old (design ruling 3): new without an entry; worsened, with the old
    measure or severity, when the measure grew or the severity rose; known otherwise"""
    if old is None:
        return NEW, None
    if measure is not None and old.get("measure") is not None and measure > old["measure"]:
        return WORSENED, old["measure"]
    if _rank(violation.severity) > _rank(old["severity"]):
        return WORSENED, old["severity"]
    return KNOWN, None


def hidden_bodies(violations: Iterable) -> int:
    """How many duplicate bodies of the file the listing cap left out, as the last listed finding says (ruling 7);
    0 when none"""
    for violation in violations:
        if identity_of(violation.type) == SAME_BODY:
            match = _LEFT_OUT.search(violation.message)
            if match:
                return int(match[1])
    return 0


def fixed_count(unpaired: List[Dict], violations: List) -> int:
    """The entries no finding pairs with, less the duplicate bodies the listing cap hides (ruling 7), which the gate
    does not list and so cannot pair; never below 0"""
    bodies = sum(1 for entry in unpaired if identity_of(entry["type"]) == SAME_BODY)
    return len(unpaired) - min(bodies, hidden_bodies(violations))


def match_file(baseline: Baseline, file: str, violations: Iterable, tree=None,
               owners: Optional[SourceOwners] = None, entries_of: Optional[str] = None) -> Dict[str, int]:
    """Mark each finding of file known, new or worsened (design ruling 3): per fingerprint the current findings and
    the baseline's entries are paired in line order (pairs, judge); unpaired entries are fixed (fixed_count). tree:
    Python's syntax tree, owners: the methods' classes in another language (ruling R2 iii); entries_of: the path
    whose entries the file is judged against when it is not its own (a moved file, ruling 2), named in the counts as
    moved_from. Returns the counts"""
    counts: Dict = {KNOWN: 0, NEW: 0, WORSENED: 0, "fixed": 0}
    violations = list(violations)
    unread = any(violation.type in UNREAD for violation in violations)
    # A file that does not parse or could not be checked is judged as without a baseline (rework B3-2, ruling U2); a
    # write-time finding alone is new (AZL-62)
    for violation in (violations if unread else [v for v in violations if v.type in WRITE_TIME]):
        violation.__dict__.pop("was", None)
        violation.baseline = NEW
        counts[NEW] += 1
    if unread:
        return counts
    violations = [violation for violation in violations if violation.type not in WRITE_TIME]
    paired, unpaired = pairs(baseline.by_file.get(entries_of or file, {}), violations,
                             owners if owners is not None else owners_for(tree, violations), baseline.version == 2)
    for violation, measure, old in paired:
        mark, was = judge(violation, measure, old)
        violation.__dict__.pop("was", None)
        violation.baseline = mark
        if was is not None:
            violation.was = was
        counts[mark] += 1
    counts["fixed"] = fixed_count(unpaired, violations)
    if entries_of is not None and entries_of != file:
        counts["moved_from"] = entries_of
    return counts


def moved_candidate(baseline: Baseline, file: str, digest: str, exists: Callable[[str], bool]) -> Optional[str]:
    """The path with entries that no longer exists whose recorded digest is the text's (ruling 2): among several the
    one of the same file name, else the first in path order; None when there is none"""
    gone = [path for path in baseline.by_digest.get(digest, ()) if path != file and not exists(path)]
    same = [path for path in gone if path.rsplit("/", 1)[-1] == file.rsplit("/", 1)[-1]]
    return (same or gone or [None])[0]


def fully_read(violations: Iterable, notes: Iterable) -> bool:
    """Whether the checks read the whole file in this run (rework B3-1, B3-9; cli_baseline.fully_checked): no parse
    error, no file or path error (queue row AZL-13, ruling U2) and no note that something about this file could not
    be measured (checkers.base.Unmeasured, decided by the note's producer); a note that a check is off, not
    configured or does not exist for the language does not count"""
    from .checkers.base import Unmeasured
    return not any(v.type in UNREAD for v in violations) and not any(isinstance(n, Unmeasured) for n in notes)


def fixed_across_files(baseline: Baseline, file: str, violations: List, exempt: Iterable[str] = ()) -> int:
    """The fixed entries of file of the kinds whose findings exist by what other files hold (core_findings
    ACROSS_FILES; not those of exempt, the kinds the file is exempt from, which are never fixed), less the duplicate
    bodies the cap hides: what the directory check does not count while a file of the family was not fully checked
    (ruling 6 ii, rule 2.3)"""
    held = {key: entries for key, entries in baseline.by_file.get(file, {}).items()
            if key[0] in ACROSS_FILES and key[0] not in exempt}
    found = [v for v in violations if v.type in ACROSS_FILES]
    return fixed_count(pairs(held, found)[1], violations) if held else 0


def clear_marks(violations: Iterable) -> None:
    """Remove the marks of an earlier match (a baseline that cannot be used marks nothing)"""
    for violation in violations:
        violation.__dict__.pop("baseline", None)
        violation.__dict__.pop("was", None)


def counted(violation) -> bool:
    """Whether a finding counts toward the score and the verdict: every finding but a known one"""
    return getattr(violation, "baseline", None) != KNOWN


def tag(violation) -> str:
    """The text output's tag of a marked finding: "[baseline]" (known), "[worsened, was 55]", or "" """
    mark = getattr(violation, "baseline", None)
    if mark == KNOWN:
        return "[baseline]"
    if mark == WORSENED:
        return f"[worsened, was {getattr(violation, 'was', '')}]"
    return ""


def known_tail(violations: Iterable) -> str:
    """The summary's tail (design ruling 7): "; N known finding(s) from the baseline not counted", or "" when no
    finding is known"""
    from .utils import count_noun
    known = sum(1 for violation in violations if not counted(violation))
    return f"; {count_noun(known, 'known finding', plural='known findings')} from the baseline not counted" if known else ""


# The note of a result whose baseline cannot be used (design ruling 8)
UNUSABLE_NOTE = "baseline ({shown} cannot be used: {reason}; every finding is counted)"
# The note of a baseline file the rules name (baseline.file) that does not exist (rework B3-8); the reason it carries
MISSING_NOTE = "baseline ({shown} does not exist; every finding is counted)"
MISSING = "does not exist"
# How the note names a rules key baseline that cannot be used
RULES_KEY = "the rules key baseline"
# The line of a file judged against the entries of a path that no longer exists (ruling 2), and the line of a
# directory check where entries of files that no longer exist stand beside new findings of files without entries
JUDGED_AS = "baseline: {file} is judged as {old} (same content; headrace baseline --update records the new path)"
UPDATE_HINT = ("baseline: {gone} no longer {exist} and {fresh} without entries {have} new findings; after a rename, "
               "headrace baseline --update moves the entries to the new path (from git, or --moved OLD NEW)")


def baseline_setting(value) -> Tuple[Optional[str], Optional[str]]:
    """The rules key baseline (decisions "Batch 3, A10" point 1) read: (project-relative path of the baseline file,
    None), (None, None) when it is switched off (enabled: false), or (None, reason) when the key cannot be used. Not
    written: the default file. The path is baseline_path's, also when the key is switched off"""
    if value is not None and not isinstance(value, dict):
        return None, "it should be a mapping"
    enabled = (value or {}).get("enabled", True)
    if not isinstance(enabled, bool):
        return None, "baseline.enabled should be true or false"
    rel, problem = baseline_path(value)
    return (None, problem) if problem is not None else ((rel, None) if enabled else (None, None))


# The refusals of baseline_path, the first that applies in this order (the lead's ruling 1 on line R-B, 2026-12-12);
# the first, a value holding a NUL, which the system cannot take as a path at all (design K1, line A2, row C05b-18:
# one reason at the gate and in rules check; the lead's ruling on k1a2-3: every other character a file system accepts,
# U+200C, U+200D, U+00AD, a tab, is a path, as on main)
NUL = "\0"
NOT_A_PATH = "baseline.file is not a path: it holds a NUL character (U+0000)"
NOT_INSIDE = "baseline.file should be a path inside the project"
IN_GIT_DIRECTORY = "baseline.file should be outside the Git directory (.git)"
NOT_JSON = "baseline.file should name a .json file"
BASELINE_SUFFIX = ".json"
# Headrace's own settings, which --force would replace so that the gate reads its built-in rules (the lead's ruling on
# the look's M1 of 2026-12-17: "A gate setting must never be loosened by a mistake", the designer): every file the
# table of the files Headrace loads as settings names that a baseline's path could name (the lead's ruling 1 of w71)
NOT_OWN = "baseline.file should not name Headrace's own {kind} ({path})"


def names_json(rel: str) -> bool:
    """Whether a path's name ends in .json, in ASCII and any case: the one name a baseline file may have"""
    end = rel[-len(BASELINE_SUFFIX):]
    return end.isascii() and end.lower() == BASELINE_SUFFIX


def own_files() -> Tuple["config_loaded_files.LoadedFile", ...]:
    """The rows of the table of the files Headrace loads as settings (config_loaded_files.LOADED_FILES, read at each
    call) whose file a baseline's path could name: a row with a path of its own whose name ends in .json (a family's
    row has none: its file is a .yaml, config_files.family_path), whatever the row is called"""
    return tuple(row for row in config_loaded_files.LOADED_FILES if row.path is not None and names_json(row.path))


def inside_project(path) -> Optional[str]:
    """path read as a project-relative POSIX path (a backslash is a slash, ./ and a .. after a named part are counted
    out), or None when it names no path inside the project: not a string, blank, absolute, the project itself,
    beginning with .. or with a drive letter. The path is normalised before it is judged, beside the one rule of a written
    path (project_paths) and as the from of allowed_dependencies is: ./C:/x names nothing here (CONFIG.md, section 2)"""
    if not isinstance(path, str) or not path.strip():
        return None
    rel = posixpath.normpath(path.replace("\\", "/"))
    if posixpath.isabs(rel) or rel in (".", "..") or rel.startswith("../") or re.match(r"[A-Za-z]:", rel):
        return None
    return rel


def baseline_path(value) -> Tuple[Optional[str], Optional[str]]:
    """Where the baseline file the rules key baseline names may be, decided here once for the command that writes it,
    every gate, rules check and the agent's protection of it (line R-B of the repair of 2026-12-12): (its
    project-relative path, None), the default when the key names none, whether or not the key is switched off; or
    (None, reason). It is a path inside the project, no component of it is the Git directory (compared as
    safe_io._component_key compares the components of a write path: case, a format character and Windows' trailing
    dots and spaces count for nothing; git~1 is the Windows short name), its name ends in .json (in ASCII, any case),
    so no Git hook, Git configuration file or source file can be named, and it is none of Headrace's own settings files
    a baseline's path could name (own_files, from the table of the files Headrace loads: the write gate's enforcement
    file), its parts compared alike. A value holding a NUL is no path at all (NOT_A_PATH), the first refusal, so the
    gate and rules check give that one reason. value: the key's mapping, or None"""
    written = (value or {}).get("file", DEFAULT_BASELINE_FILE)
    if isinstance(written, str) and NUL in written:
        return None, NOT_A_PATH
    rel = inside_project((value or {}).get("file", DEFAULT_BASELINE_FILE))
    if rel is None:
        return None, NOT_INSIDE
    if any(_component_key(part) in GIT_DIR_NAMES for part in rel.split("/")):
        return None, IN_GIT_DIRECTORY
    if not names_json(rel):
        return None, NOT_JSON
    parts = [_component_key(part) for part in rel.split("/")]
    for own in own_files():
        if parts == [_component_key(part) for part in own.path.split("/")]:
            return None, NOT_OWN.format(kind=own.kind, path=own.path)
    return rel, None


def untold_baseline(told) -> str:
    """The reason a baseline file whose state cannot be told (unsearchable.presence answered CANNOT_TELL) cannot be
    read: the one sentence the gate and rules check give for it, whatever the cause (the lead's ruling on k1a2-3)"""
    return f"cannot be read ({told.reason})"


def names_a_file(value) -> bool:
    """Whether the rules key baseline names a file (its file is written), which says a missing file (rework B3-8)"""
    return isinstance(value, dict) and value.get("file") is not None


def recount(violations: Iterable, fixed: int = 0, moved_from: Optional[str] = None) -> Dict[str, int]:
    """The counts of findings already marked (a result rebuilt from some of its findings keeps their marks and the
    path it was judged as)"""
    counts: Dict = {KNOWN: 0, NEW: 0, WORSENED: 0, "fixed": fixed}
    for violation in violations:
        mark = getattr(violation, "baseline", None)
        if mark in counts:
            counts[mark] += 1
    if moved_from is not None:
        counts["moved_from"] = moved_from
    return counts


def tagged(violation) -> str:
    """The tag of a marked finding followed by a space ("[baseline] "), as the outputs put it before its message; ""
    for a finding that is not known or worsened"""
    text = tag(violation)
    return f"{text} " if text else ""


def marks(violation) -> Dict:
    """The JSON keys of a marked finding: baseline (known, new, worsened) and was (worsened); empty when unmarked"""
    found = {key: violation.__dict__[key] for key in ("baseline", "was") if key in violation.__dict__}
    return found


def total_counts(counts: Iterable[Optional[Dict]], moves: Optional[Dict[str, str]] = None) -> Optional[Dict]:
    """The baseline counts of several results added up, with moves (each file judged as another path, to that path)
    as moved_from when there are any; None when none of the counts has any"""
    present = [item for item in counts if item]
    if not present:
        return None
    total = {"file": present[0]["file"], KNOWN: 0, NEW: 0, WORSENED: 0, "fixed": 0}
    for item in present:
        for key in (KNOWN, NEW, WORSENED, "fixed"):
            total[key] += item.get(key, 0)
    if moves:
        total["moved_from"] = dict(sorted(moves.items()))
    return total


def moved_files(results: Iterable) -> Dict[str, str]:
    """file -> the path it was judged as, over results (objects with a file and baseline counts, or report's records)"""
    found = {}
    for result in results:
        counts = result.get("baseline") if isinstance(result, dict) else result.__dict__.get("baseline")
        if isinstance(counts, dict) and isinstance(counts.get("moved_from"), str):
            found[result["file"] if isinstance(result, dict) else result.file] = counts["moved_from"]
    return found


def judged_lines(file: str, counts: Optional[Dict]) -> List[str]:
    """The JUDGED_AS lines of a result's baseline counts: one when the file was judged as another path, one per such
    file of a directory; none otherwise"""
    moved = (counts or {}).get("moved_from")
    if isinstance(moved, str):
        return [JUDGED_AS.format(file=file, old=moved)]
    return [JUDGED_AS.format(file=item, old=old) for item, old in sorted((moved or {}).items())]


def baseline_keys(result) -> Dict:
    """{"baseline": counts} of a result (or enforcement result) that carries baseline counts; empty otherwise (no
    baseline, or one that cannot be used), so the output is as without the feature (design ruling 6)"""
    counts = getattr(result, "__dict__", {}).get("baseline")
    return {"baseline": counts} if counts is not None else {}


INSTRUCTIONS = ("A baseline{file} holds {known}; they are reported but only new or worsened findings count toward the "
                "verdict.")


def instruction_lines(checker, shown: Callable[[Any], str]) -> List[str]:
    """The MCP instructions' sentence on a usable baseline (design ruling 11); none without one. The file is named only
    when baseline.file is not the default (the designer's answer 2 of 2026-12-12: name the deviations, not the
    defaults), written as the instructions write a value of the rules file (shown: mcp_sections._value)"""
    state = checker.baseline_state() if hasattr(checker, "baseline_state") else None
    if state is None or state[1] is None:
        return []
    from .utils import count_noun
    named = "" if state[0] == DEFAULT_BASELINE_FILE else f" ({shown(state[0])})"
    return [INSTRUCTIONS.format(file=named, known=count_noun(len(state[1].entries), "known finding", plural="known findings"))]


def snapshot_thresholds(thresholds: Dict, overrides: Optional[List[Dict]] = None, families=None) -> Dict:
    """The size limits a baseline records: thresholds without source and overrides_count (ruling W-1), overrides (the
    entries of size.overrides with their limits, ruling 10, A6), by_family (each family's that its rules set, V9)"""
    found = {key: value for key, value in thresholds.items() if key not in ("source", "overrides_count")}
    return {**found, **({"overrides": overrides} if overrides else {}), **({"by_family": families} if families else {})}


OTHER_LIMITS = "the baseline was taken under other size limits; headrace baseline --force takes a new one"
# The range a record without one was taken at: before design A every limit had its hard edge (range 0)
RANGE_BEFORE = 0


def with_range_read(thresholds: Dict) -> Dict:
    """The size limits a baseline recorded (a copy), a record without range_percent read as taken at the hard edge
    (RANGE_BEFORE; the lead's ruling M4 after the independent look at design A): the project's and, in by_family, each
    family's limits (an entry that records the limit of methods per class alone is left as it is)"""
    found = dict(thresholds)
    if not found or "range_percent" in found:
        return found
    found["range_percent"] = RANGE_BEFORE
    families = found.get("by_family")
    if isinstance(families, dict):
        found["by_family"] = {family: {**limits, "range_percent": RANGE_BEFORE}
                              if isinstance(limits, dict) and "max_file_lines" in limits
                              and "range_percent" not in limits else limits for family, limits in families.items()}
    return found
# The environment a baseline was taken in differs from today's (rework B3-6)
OTHER_ENVIRONMENT = "the baseline was taken {how} the tree-sitter extra; headrace baseline --force takes a new one"
SWITCHED_OFF = "baseline: switched off (baseline.enabled is false)"
# The baseline file git ignores, as rules check and headrace baseline say it (the designer's choice (a) of
# 2026-12-21, section 2): the file, the line and the pattern as `git check-ignore -v` gives them, and a remedy. No
# guess is made from a pattern whether a negated line would bring the file back (the lead's ruling of 2026-12-26): git
# re-includes nothing of an ignored directory, and which pattern ignores a directory only git decides. The command
# works whatever the pattern is; the line is given for the file sync.holds_older_gitignore knows alone, where a test
# holds it against git; a name printed with an escape gets no command, since a shell would read other characters
IGNORED = "{rel} is ignored by git ({source}:{line}: {pattern}), so it is not committed beside the rules file: "
IGNORED_BY_OLDER_FILE = IGNORED + ("add the line !baseline.json to {source} after line {line}, or commit it once with "
                                   "`git add -f -- {path}` ({places})")
IGNORED_BY_GIT = IGNORED + "commit it once with `git add -f -- {path}`, or change that rule ({places})"
IGNORED_NO_COMMAND = IGNORED + ("change that rule (no command is given: the name holds a character that cannot be "
                                "written in one here; {places})")
# From where the paths of the sentence count: with a command, the file of the rule and the path of the command; without
# one, the file of the rule alone
_UNTOLD_PLACE = ("the file of the rule from the top of the repository: git could not say where the project lies in it: "
                 "{why}")
FROM_PROJECT = ("both paths from the project directory", "the file of the rule from the project directory")
BY_WHOLE_PATH = ("the path of the command from the project directory", "the file of the rule by its whole path")
FROM_TOP = (f"{BY_WHOLE_PATH[0]}, {_UNTOLD_PLACE}", _UNTOLD_PLACE)
# Git gave no clean answer: said, never read as "not ignored" (the designer's answer 11 of 2026-12-22)
NOT_ASKED = "git could not be asked whether it ignores {rel}, so that is not known: {why}"
NO_FORM = "its answer is not in the form expected"
UNUSABLE = "{words} (git cannot use a .git at {place})"
NOT_TOLD = "it cannot be told whether a .git stands at or above the project ({reason})"
_GIT_ANSWER_CAP = 1024 * 1024  # bytes of git's answer read: one record, or one path
# Git's words where it finds no repository it can use (unsearchable.repository_at tells whether one is there); a .git
# that names a directory that is gone has others, and is a failure
_NO_REPOSITORY = b"not a git repository (or any"


def _git_text(data: bytes) -> str:
    """What git printed, as text: the bytes that are not UTF-8 kept as os.fsdecode keeps them on POSIX, on every system
    (on Windows os.fsdecode raises for them)"""
    return data.decode("utf-8", "surrogateescape")


def _git_failure(ran) -> str:
    """Why git, which ended with no clean answer, gave none: its first line that says so, with the names that follow it
    (git_runs.with_names), else how it ended"""
    from .git_runs import with_names
    printed = _git_text(ran.err_head).splitlines()
    lines = [with_names(printed, number) for number, line in enumerate(printed) if line.strip()]
    said = [line.split(":", 1)[1].strip() for line in lines if line.startswith(("fatal:", "error:"))]
    if said or lines:
        return cut_text((said or lines)[0], SHOWN_LINE_CHARS)
    if ran.exit_code < 0:
        return f"it was ended by signal {-ran.exit_code}"
    return f"it ended with exit status {ran.exit_code} and gave no reason"


def _asked_git(root, words: List[str], answers: Tuple[int, ...], given: Optional[bytes] = None
               ) -> Tuple[Optional[bytes], Optional[str]]:
    """(what git printed, None) where it ended with one of the exit statuses that are answers; (None, None) in the two
    states that are no failure: no git program on the search path, and no repository around root, which git says in
    its words (exit status 128; asked for in English) and unsearchable.repository_at confirms; (None, why) for
    every other outcome: a git that cannot be started, the limit of time, a refusal of the repository, a damaged one,
    any other end, a status 1 with nothing printed among them (no answer of git's is empty with it)"""
    import os
    from . import children
    from .host_programs import git_command
    from .unsearchable import ABSENT, CANNOT_TELL, STANDS, repository_at
    from .utils import error_reason
    try:
        program = git_command()
    except OSError as error:  # none on the search path, or one that is there and may not be run (cli_git tells them so)
        none_there = isinstance(error, FileNotFoundError)
        return None, None if none_there else f"it cannot be started ({error_reason(error)})"
    seconds = children.default("git ignore time")
    ran = children.run_once([program, "-C", str(root), *words], seconds=seconds, input=given, cap=_GIT_ANSWER_CAP,
                            env={**os.environ, "LC_ALL": "C"})
    if isinstance(ran, children.NotStarted):
        return None, f"it cannot be started ({ran.detail})"
    if isinstance(ran, children.OverOutput):
        return None, f"its answer is longer than {_GIT_ANSWER_CAP} bytes"
    if not isinstance(ran, children.Finished):
        return None, f"it did not answer within {seconds:g} seconds"
    if ran.exit_code in answers and (ran.out or ran.exit_code == 0):
        return ran.out, None
    if ran.exit_code == 128 and _NO_REPOSITORY in ran.err_head:
        repository = repository_at(root)
        if repository.answer == ABSENT:
            return None, None
        if repository.answer == CANNOT_TELL:
            return None, NOT_TOLD.format(reason=repository.reason)
        if repository.answer == STANDS:
            return None, UNUSABLE.format(words=_git_failure(ran), place=repository.place)
    return None, _git_failure(ran)


def _read_as_a_pattern(rel: str) -> bool:
    """Whether git reads rel, given as a path, as a pattern of paths"""
    return any(sign in rel for sign in "*?[")


def _for_a_shell(rel: str) -> str:
    """rel as the path of a git command typed in a POSIX shell: quoted where the shell asks for it, and named literally
    where git would read it as a pattern or as its own signs of a path"""
    import shlex
    return shlex.quote(f":(literal){rel}" if rel.startswith(":") or _read_as_a_pattern(rel) else rel)


def _rule_of(root, rel: str) -> Tuple[Optional[List[str]], Optional[str]]:
    """([the file, the line, the pattern] of the rule by which git ignores rel, None), (None, None) where it does not
    ignore it or in a state that is no failure, (None, why) where git gave no clean answer. git check-ignore looks for
    the path in its index first, since a tracked file is not ignored, and reads it there as a pattern, with no sign or
    switch for a literal name (measured, git 2.54.0): for a name with such a sign the rule is asked without the index,
    and the index with the literal name"""
    import os
    pattern_name = _read_as_a_pattern(rel)
    question = ["check-ignore"] + ["--no-index"] * pattern_name + ["-v", "-z", "--non-matching", "--stdin"]
    out, failure = _asked_git(root, question, (0, 1), b"./" + os.fsencode(rel) + b"\0")  # ./: a leading : is a name
    if out is None:
        return None, failure
    fields = [_git_text(field) for field in out.split(b"\0")]  # the file, the line, the pattern, the path, the end
    if len(fields) != 5:
        return None, NO_FORM
    if not fields[0] or fields[2].startswith("!"):
        return None, None
    if pattern_name:
        held, failure = _asked_git(root, ["--literal-pathspecs", "ls-files", "--cached", "-z", "--", rel], (0,))
        if held is None:
            return None, failure or NO_FORM
        if held:
            return None, None
    return fields[:3], None


def ignored_warning(root, rel: str) -> Optional[str]:
    """The one sentence on git and the baseline rel: that git ignores it, with the rule and a remedy that works, or
    that git could not be asked and why; None when git does not ignore it (a tracked file, one forced in with `git
    add -f`, and one a negated pattern keeps), and in the two states that are no failure (_asked_git). The one place that
    decides it, for rules check, enforcement_status and headrace baseline. Git is asked, no ignore file is read for the
    answer (_rule_of); where it ignores the file by a rule inside the repository, it is asked once more, for where
    the project lies in it, since git names the rule's file from the top"""
    rule, failure = _rule_of(root, rel)
    if rule is None:
        return NOT_ASKED.format(rel=rel, why=failure) if failure else None
    source, line, pattern = rule
    words, places, why = IGNORED_BY_GIT, FROM_PROJECT, None
    if posixpath.isabs(source) or re.match(r"[A-Za-z]:", source):
        places = BY_WHOLE_PATH
    else:
        out, failure = _asked_git(root, ["rev-parse", "--show-prefix"], (0,))
        if out is None:
            places, why = FROM_TOP, failure or NO_FORM
        else:
            source = posixpath.relpath("/" + source, "/" + _git_text(out).rstrip("\n"))
            from .sync import GITIGNORE, holds_older_gitignore  # the file's writer knows what it wrote
            if (source, rel) == (GITIGNORE.as_posix(), DEFAULT_BASELINE_FILE) and holds_older_gitignore(root):
                words = IGNORED_BY_OLDER_FILE
    written = visible(rel) == rel
    return (words if written else IGNORED_NO_COMMAND).format(
        rel=rel, source=source, line=line, pattern=pattern, path=_for_a_shell(rel),
        places=places[0 if written else 1].format(why=why))


def lint_baseline(root, config: Dict, scanning, add, files=(), manager=None) -> None:
    """rules check's findings on the baseline (design ruling 10): the rules key or the file that cannot be used
    (errors), its size (info), other size limits and files that no longer exist (warnings); nothing without one.
    A finding on the baseline file has that file (rel) as its file; one on the rules key, the file of add's phase"""
    from .utils import count_noun
    raw = config.get("baseline")
    rel, problem = baseline_setting(raw)
    if problem is not None:
        add("error", f"{RULES_KEY} cannot be used: {problem}")
        return
    if rel is None:
        add("info", SWITCHED_OFF)
        return
    from .unsearchable import ABSENT, CANNOT_TELL, presence  # is it there: one that cannot be told is not missing
    told = presence(root / rel, root)
    if told.answer == ABSENT:
        if names_a_file(raw):  # a named file that does not exist (rework B3-8)
            add("warning", f"{rel} does not exist; every finding is counted (headrace baseline creates it)")
        return
    if told.answer == CANNOT_TELL:  # the gate's reason (untold_baseline)
        add("error", f"{rel} cannot be used: {untold_baseline(told)}; every finding is counted", rel)
        return
    try:
        baseline = read_baseline(root, rel)
    except BaselineError as e:
        add("error", f"{rel} cannot be used: {e}; every finding is counted", rel)
        return
    add("info", f"baseline: {baseline.summary()}", rel)
    ignored = ignored_warning(root, rel)
    if ignored is not None:
        add("warning", ignored, rel)
    from .config_class_methods import sized  # the project's limits: over the primary family's built-in ones
    from .languages import language_family
    sizes = sized(config.get("size") or {}, language_family(getattr(scanning, "language", None)), manager,
                  shared_only=True)
    recorded = with_range_read(baseline.thresholds)
    families = recorded.pop("by_family", None)
    if recorded and recorded != snapshot_thresholds(sizes.project_thresholds(""), sizes.override_settings()):
        add("warning", OTHER_LIMITS, rel)
    from .config_family import other_family_limits  # and those of each family read that sets one (V9)
    for family in other_family_limits({"by_family": families}, config, files, scanning, manager):
        add("warning", OTHER_LIMITS.replace("limits;", f"limits of the family {family};"), rel)
    from . import tree_sitter_parser
    if baseline.tree_sitter is not None and baseline.tree_sitter != tree_sitter_parser.TREE_SITTER_AVAILABLE:
        add("warning", OTHER_ENVIRONMENT.format(how="with" if baseline.tree_sitter else "without"), rel)
    gone = [file for file in baseline.files if presence(root / file, root).answer == ABSENT]
    if gone:
        shown = ", ".join(gone[:3]) + (", ..." if len(gone) > 3 else "")
        verb, pronoun = verb_for(len(gone), "exists"), noun_for(len(gone), "its", "their")
        add("warning", f"the baseline names {count_noun(len(gone), 'file')} that no longer {verb} ({shown}); "
                       f"headrace baseline --update moves or removes {pronoun} entries", rel)


def known_line(violations: Iterable) -> str:
    """The known count as the text and Markdown outputs print it (rework B3-7): "3 known findings from the baseline
    not counted"; "" when no finding is known"""
    return known_tail(violations)[2:]


def counted_of(violations: Iterable, severity: str) -> int:
    """The counted findings (every one but a known one) of a severity"""
    return sum(1 for violation in violations if violation.severity == severity and counted(violation))


def group_header(icon: str, file: str, group: List, noun: str) -> str:
    """pre-commit's header of a file's findings of one severity (rework B3-7): the counted ones, "❌ a.py: 1 error",
    with ", and 2 known from the baseline" when some are known, or "ℹ️  a.py: 2 known errors from the baseline" when
    only known ones are there; as before without a baseline"""
    from .utils import count_noun
    new = sum(1 for violation in group if counted(violation))
    known = len(group) - new
    if not new:
        return f"ℹ️  {file}: {count_noun(known, 'known ' + noun, plural='known ' + noun_for(2, noun))} from the baseline"
    return f"{icon} {file}: {count_noun(new, noun)}" + (f", and {known} known from the baseline" if known else "")


def known_paragraph(violations: Iterable) -> str:
    """The HTML report's known count after its total (rework B3-7); "" when no finding is known"""
    known = sum(1 for violation in violations if not counted(violation))
    return f"\n    <p><strong>Known findings from the baseline, not counted</strong>: {known}</p>" if known else ""
