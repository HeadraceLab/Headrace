"""
Trend - size trend snapshots of the scan results

Each full scan appends one snapshot to .headrace/cache/history.jsonl unless it equals the last one in every field but the
time (wish W10, ruling B6), one JSON object per line: the time, the number of
files and the files per language, the largest file and its line count, the files over max_file_lines, the functions,
the functions whose own lines exceed max_function_lines, the circular dependencies, and the two limits in effect
(each file is counted against its own limits under size.overrides, and size_overrides counts the entries when there
are any). The file keeps the newest HISTORY_LIMIT snapshots, or as many of the newest as fit in the bytes its reader
accepts (_history_cap); lines that cannot be read are skipped. headrace trend and the MCP tool
scan_trend show the history through trend_report and format_trend, a run of equal snapshots written before as one.
"""

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple, Union

from .config_keys import DEFAULT_SIZE
from .scanner import function_count, function_definitions_by_file
from .repository_files import ABSENT as NO_FILE, FILE_KINDS, TOO_LARGE, look_repository_file, read_repository_file
from .safe_io import same_entry
from .utils import ensure_cache_dir, error_reason, link_in_dir, safe_write_text, write_log
from .visible import (FIRST_NAMED, SHOWN_LINE_CHARS, count_noun, counted_rest, cut_shown, cut_text, named_then_counted,
                      noun_for, verb_for, visible)

HISTORY_DIR = Path(".headrace") / "cache"
HISTORY_NAME = "history.jsonl"
HISTORY_FILE = (HISTORY_DIR / HISTORY_NAME).as_posix()
# Where a history larger than the bound is kept, beside the new one; what stands at that name is never replaced
OLDER_NAME = "history.older.jsonl"
OLDER_FILE = (HISTORY_DIR / OLDER_NAME).as_posix()
# The number of snapshots the history keeps (the oldest are dropped first) and the number trend shows by default
HISTORY_LIMIT = 200
DEFAULT_LIMIT = 10
# The bound of the history file in bytes, the one its reader refuses a larger file by (_history_cap asks it; this name
# is for callers of the Python API). The write keeps to it (_newest_that_fit): only an earlier version of Headrace, or
# another program, leaves a larger history, which is not read. The next snapshot that is recorded keeps it as OLDER_FILE;
# where it cannot be given that name (_keep_beside), nothing is recorded
MAX_HISTORY_BYTES = FILE_KINDS["history"].cap

# The counts of a snapshot, in the order the change between two snapshots lists them
COUNT_FIELDS = ("files", "largest_file_lines", "files_over_limit", "functions", "functions_over_limit", "cycles")
_INT_FIELDS = COUNT_FIELDS + ("max_file_lines", "max_function_lines")

# One process may record from a tool call and from the background refresh at the same time
_lock = threading.Lock()


def _history_cap() -> int:
    """The largest history file the reader accepts, in bytes: the one number the read and the write both ask"""
    return FILE_KINDS["history"].cap


def _now() -> float:
    return time.time()


def _timestamp(seconds: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


# The width of a time in a sentence or the table: the length of the time Headrace writes (one fact, read from the
# writer); a longer time of the history file is shown through visible.cut_shown (K6, C06-6)
TIME_CHARS = len(_timestamp(0))
# The widest count a count column of the table is padded to (the largest 64-bit count); a wider count is shown whole in
# its own row, which alone loses the alignment: a count is never cut (a cut number reads as another number)
COUNT_DIGITS = 19


def build_snapshot(project_map: Dict, max_file_lines: int = DEFAULT_SIZE["max_file_lines"],
                   max_function_lines: int = DEFAULT_SIZE["max_function_lines"], cycles: int = 0,
                   now: Optional[float] = None, limits_of: Optional[Callable[[str], Tuple[int, int]]] = None,
                   size_overrides: int = 0, exempt_kind: Optional[Callable[[str], Optional[str]]] = None,
                   by_family: Optional[Dict] = None, not_checked: Sequence[str] = (),
                   edges_cut: Optional[Dict] = None) -> Dict:
    """The snapshot of scan results: the largest file is the first by path among the longest of the files whose length
    the checks take (neither exempt nor generated); functions are counted
    per language family (as analyze_architecture counts them), and the functions over the limit are those of every
    language family whose function lengths the scan measures (FUNCTION_LENGTH_FAMILIES) whose own lines exceed
    max_function_lines: a leaf by its lines, a container by its own lines, or by its lines in all when no own lines
    are recorded; every definition counts, as the function length
    check reports every definition, a name a file defines more than once included. limits_of(path) gives a file's own
    (max_file_lines, max_function_lines) (size.overrides; the two limits otherwise), and size_overrides, the number of
    its entries, is recorded only when it is above 0 (decisions "Batch 2, A6", answer 3). exempt_kind(path) names the
    exemption that leaves a file out of the checks (CoreChecker.exempt_kind), or None: such a file counts toward
    neither over-limit count and is never the largest file, as check leaves it out, and left_out (exempt_counts) is recorded when it holds any file
    (the designer's reports, op-33). by_family, the limits of each family whose rules set some (config_family.families_limits, as
    the baseline records them), is recorded only when it holds one (the designer's third reply, notes point 3).
    not_checked, the notes of what the cycle count could not read (CoreChecker.edge_notes: the one note of the cuts
    that leave the edges short), is recorded only when it holds one: trend_report names such a snapshot; edges_cut, the
    whole of that cut for a program (resolution.edge_cut_value), beside it"""
    def limits(path: Any) -> Tuple[int, int]:
        return limits_of(str(path)) if limits_of is not None else (max_file_lines, max_function_lines)
    files = [entry for entry in (project_map or {}).get("files") or [] if isinstance(entry, dict)]
    exempt = exempt_kind or (lambda path: None)
    left_out = exempt_counts(project_map, exempt)
    # The files whose length is checked: not exempt, and not generated (the designer's answer 4.3 of 2026-11-29: no
    # count and no largest file from the length of a generated file)
    checked = [entry for entry in files if exempt(str(entry.get("path", ""))) is None and not entry.get("generated")]
    largest: Optional[Dict] = None
    for entry in sorted(checked, key=lambda entry: str(entry.get("path", ""))):
        if largest is None or entry.get("lines", 0) > largest.get("lines", 0):
            largest = entry
    languages: Dict[str, int] = {}
    for entry in files:
        if entry.get("language"):
            languages[entry["language"]] = languages.get(entry["language"], 0) + 1
    return {
        "timestamp": _timestamp(_now() if now is None else now),
        "files": len(files),
        "languages": dict(sorted(languages.items())),
        "largest_file_lines": largest.get("lines", 0) if largest else 0,
        "largest_file": str(largest.get("path", "")) if largest else None,
        "files_over_limit": sum(1 for entry in checked if entry.get("lines", 0) > limits(entry.get("path", ""))[0]),
        "functions": function_count(project_map or {}),
        "functions_over_limit": sum(1 for path, _, lines in function_definitions_by_file(project_map or {})
                                    if lines > limits(path)[1] and exempt(path) is None),
        "cycles": cycles,
        "max_file_lines": max_file_lines,
        "max_function_lines": max_function_lines,
        **({"size_overrides": size_overrides} if size_overrides > 0 else {}),
        **({"left_out": left_out} if left_out["total"] else {}),
        **({"by_family": by_family} if by_family else {}),
        **({"not_checked": list(not_checked)} if not_checked else {}),
        **({"edges_cut": edges_cut} if edges_cut else {}),
    }


def exempt_counts(project_map: Dict, exempt_kind: Callable[[str], Optional[str]]) -> Dict:
    """{"total": n, "by_kind": {kind: count}} of the files of project_map that exempt_kind gives a kind (largest
    first, ties by kind)"""
    counts: Dict[str, int] = {}
    for entry in (project_map or {}).get("files") or []:
        kind = exempt_kind(str(entry.get("path", ""))) if isinstance(entry, dict) else None
        if kind is not None:
            counts[kind] = counts.get(kind, 0) + 1
    return {"total": sum(counts.values()),
            "by_kind": dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))}


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _valid(snapshot: Any) -> bool:
    """A line of the history is used only when it holds every field with the right type"""
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("timestamp"), str):
        return False
    if not all(_is_count(snapshot.get(name)) for name in _INT_FIELDS):
        return False
    languages = snapshot.get("languages")
    if not isinstance(languages, dict) or not all(isinstance(k, str) and _is_count(v) for k, v in languages.items()):
        return False
    return snapshot.get("largest_file") is None or isinstance(snapshot.get("largest_file"), str)


def _parse(data: bytes) -> List[Dict]:
    snapshots = []
    for line in data.splitlines():
        try:
            snapshot = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            continue
        if _valid(snapshot):
            snapshots.append(snapshot)
    return snapshots


def read_history(project_path: Union[str, Path]) -> List[Dict]:
    """The snapshots in .headrace/cache/history.jsonl, oldest first; lines that cannot be read are skipped. Empty, with
    a warning, when the file cannot be read (_history: larger than _history_cap(), the file or a directory on its
    way a symlink, whether it is there cannot be told), and without one when it is not there"""
    history, problem = _history(project_path)[:2]
    if problem is not None:
        write_log(problem, "warning")
    return history


class _Read(NamedTuple):
    """The history as read: its snapshots, the sentence that says why it cannot be read (None: read, or absent), and
    whether a new history may take its place (one too large to be read, once it is kept as OLDER_FILE and not before, and
    a symbolic link, which is replaced and never followed)"""
    history: List[Dict]
    problem: Optional[str] = None
    replaceable: bool = False
    denied: bool = False  # the problem's cause is a permission (trend_report raises a PermissionError too)
    too_large: bool = False  # larger than _history_cap(): replaced only once it is kept as OLDER_FILE


def _history(project_path: Union[str, Path]) -> _Read:
    """The history file of the project, read: an absent file is an empty history; a file whose presence cannot be told
    (unsearchable.presence) or that cannot be read gives the sentence that names why (IT-1, the grid's G-5)"""
    from .safe_io import UnsafePath
    from .unsearchable import ABSENT, CANNOT_TELL, presence
    root = Path(os.path.abspath(project_path))
    # Read by the one reader, no link followed (each line is decoded on its own, so a bad line is skipped)
    read = read_repository_file(root, HISTORY_FILE, FILE_KINDS["history"])
    if read.refusal is not None and read.refusal.kind == TOO_LARGE:
        return _Read([], _not_read(NAME_IS_FREE if _name_is_free(root) else _name_is_taken(root)), True, too_large=True)
    try:
        data = read.raise_for_refusal()
    except (OSError, ValueError) as e:
        told = presence(root / HISTORY_FILE, root)
        if told.answer == CANNOT_TELL:
            return _Read([], f"{HISTORY_FILE} cannot be read: {told.reason}", denied=told.denied)
        if isinstance(e, FileNotFoundError) and told.answer == ABSENT:
            return _Read([])
        # a symbolic link Headrace does not follow (UnsafePath) is replaced by the next snapshot, never written through
        return _Read([], f"{HISTORY_FILE} cannot be read ({error_reason(e) if isinstance(e, OSError) else e})",
                     isinstance(e, UnsafePath), isinstance(e, PermissionError))
    return _Read(_parse(data))


# What follows "exceeds ... bytes and is not read" of a history larger than the bound, in the trend's answers and in the
# scan's: what a scan does with it, or why nothing more is recorded (the lead's rulings on look n299a-1, -2, -5). The trend
# does not try the name, so its words name both conditions: that the scan records a snapshot, and that it can give the name
NAME_IS_FREE = (f"the next scan that records a snapshot and can give this history the name {OLDER_FILE} keeps it there and "
                "starts a new one; a scan that cannot records nothing and gives the reason among its warnings or in the log")
_WHILE_BOTH = "so nothing more is recorded while both are there"
KEPT_ALREADY = f"a file has the name {OLDER_FILE} already, under which Headrace keeps an earlier history, {_WHILE_BOTH}"
NAME_TAKEN = (f"something that is no regular file has the name {OLDER_FILE}, under which it would be kept, "
              f"{_WHILE_BOTH}")
CANNOT_KEEP = f"it cannot be kept as {OLDER_FILE} ({{reason}}), so nothing more is recorded while that is so"


def _not_read(what_follows: str) -> str:
    return f"{HISTORY_FILE} exceeds {_history_cap()} bytes and is not read; {what_follows}"


def _older_history(root: Path) -> Optional[bool]:
    """Whether a file that can be a kept history has the name OLDER_FILE (what it holds is not looked at): None when
    nothing has that name, False when what has it is no regular file (a directory, a link), by the look of the one
    reader (nothing is opened)"""
    refusal = look_repository_file(root, OLDER_FILE, FILE_KINDS["history"])
    if refusal is not None and refusal.kind == NO_FILE:
        return None
    return refusal is None or refusal.kind == TOO_LARGE


def _name_is_free(root: Path) -> bool:
    """Whether the history can be kept at OLDER_FILE: nothing has that name, or the history itself has it already (a
    scan was stopped before it wrote the new history: safe_io.link_in_dir)"""
    return _older_history(root) is None or same_entry(root / HISTORY_FILE, root / OLDER_FILE)


def _name_is_taken(root: Path) -> str:
    return KEPT_ALREADY if _older_history(root) else NAME_TAKEN


def _keep_beside(root: Path, directory: Path) -> Optional[str]:
    """Keep the history, larger than the bound, as OLDER_FILE too (safe_io.link_in_dir: in one step that never replaces
    what has that name); the write that follows then replaces it at its own name alone. None when that is done, else
    what follows "is not read" in the sentence that says why it is not"""
    try:
        link_in_dir(directory, HISTORY_NAME, OLDER_NAME)
    except FileExistsError:
        return _name_is_taken(root)
    except OSError as e:
        return CANNOT_KEEP.format(reason=error_reason(e))
    write_log(f"{HISTORY_FILE} is larger than the {_history_cap()} bytes that are read: it is kept as {OLDER_FILE} "
              "before a new history is written", "warning")
    return None


def _same(first: Dict, second: Dict) -> bool:
    """Whether two snapshots are equal in every field but the timestamp"""
    return ({key: value for key, value in first.items() if key != "timestamp"}
            == {key: value for key, value in second.items() if key != "timestamp"})


def _as_written(snapshot: Dict) -> Dict:
    """snapshot as the history file gives it back (? for a character of a path that UTF-8 cannot encode)"""
    return json.loads(json.dumps(snapshot, ensure_ascii=False).encode("utf-8", errors="replace").decode("utf-8"))


def _runs_as_one(history: List[Dict]) -> List[Dict]:
    """history with each run of snapshots equal but for the timestamp given as its first"""
    kept: List[Dict] = []
    for snapshot in history:
        if not kept or not _same(kept[-1], snapshot):
            kept.append(snapshot)
    return kept


def _line(snapshot: Dict) -> bytes:
    """The line of snapshot in the history file. A path that holds bytes that are not UTF-8 (lone surrogates from
    os.fsdecode) gets ? in their place"""
    return (json.dumps(snapshot, ensure_ascii=False) + "\n").encode("utf-8", errors="replace")


def _newest_that_fit(history: List[Dict]) -> List[bytes]:
    """The lines of the newest snapshots of history, oldest first: at most HISTORY_LIMIT, and at most _history_cap()
    bytes in all, so that the next read accepts what is written. A snapshot is kept whole or not at all; empty when the
    newest alone is larger than that"""
    lines: List[bytes] = []
    room = _history_cap()
    for snapshot in reversed(history[-HISTORY_LIMIT:]):
        line = _line(snapshot)
        room -= len(line)
        if room < 0:
            break
        lines.append(line)
    return lines[::-1]


class Recorded(NamedTuple):
    """What record_snapshot did: whether the history holds the snapshot (or one equal to it), and the sentence for the
    answer of the scan where the bound is why it does not (NOT_RECORDED; None otherwise)"""
    kept: bool
    not_recorded: Optional[str] = None


# The sentence of a scan the trend did not record for the bound, nothing being written: the snapshot alone is larger than
# the history file may be, or a history larger than that cannot be kept beside a new one (_not_read)
NOT_RECORDED = "the size trend did not record this scan: {why}"
SNAPSHOT_TOO_LARGE = ("its snapshot takes {size} bytes, more than the {cap} that {file} may hold, so the history stays as it "
                      "was")


def _refused(why: str) -> Recorded:
    sentence = NOT_RECORDED.format(why=why)
    write_log(sentence, "warning")
    return Recorded(False, sentence)


def append_snapshot(project_path: Union[str, Path], snapshot: Dict, merge_same_minute: bool = False) -> bool:
    """Append snapshot to the history and keep the newest HISTORY_LIMIT, or as many of the newest as fit in
    _history_cap() bytes (_newest_that_fit); a snapshot equal to the last one in every
    field but the timestamp is not appended (the last keeps its time); with merge_same_minute, a last snapshot taken
    within the same minute is replaced instead, and the snapshot is not appended either when it equals the one that is
    then last (rework RW4), so that no two adjacent snapshots are equal but for the time. The history is written as UTF-8, with ? for any character of a path
    that UTF-8 cannot encode (errors="replace"). A snapshot that alone is larger than the bound changes nothing, and a
    history larger than the bound is kept as OLDER_FILE before the new one is written; where something has that name
    already, or it cannot be kept, nothing is written. Returns False when the
    snapshot was not recorded (the reason is logged; record_snapshot gives the scan's answer its sentence), True
    otherwise"""
    return record_snapshot(project_path, snapshot, merge_same_minute).kept


def record_snapshot(project_path: Union[str, Path], snapshot: Dict, merge_same_minute: bool = False) -> Recorded:
    """append_snapshot, with the sentence a scan's answer carries where the bound is why it was not recorded"""
    with _lock:
        return _record(Path(os.path.abspath(project_path)), snapshot, merge_same_minute)


def _record(root: Path, snapshot: Dict, merge_same_minute: bool) -> Recorded:
    read = _history(root)
    history = read.history
    if read.problem is not None and not read.too_large:
        write_log(read.problem, "warning")
        if not read.replaceable:  # a history that cannot be read is never taken for an empty one and written over
            return Recorded(False)
    if history and _same(history[-1], _as_written(snapshot)):
        return Recorded(True)
    if merge_same_minute and history and history[-1]["timestamp"][:16] == snapshot["timestamp"][:16]:
        history.pop()
    if not history or not _same(history[-1], _as_written(snapshot)):
        history = history + [snapshot]
    lines = _newest_that_fit(history)
    if not lines:
        return _refused(SNAPSHOT_TOO_LARGE.format(size=len(_line(history[-1])), cap=_history_cap(), file=HISTORY_FILE))
    try:
        directory = ensure_cache_dir(root / HISTORY_DIR, root=root)
        why_not = _keep_beside(root, directory) if read.too_large else None
        if why_not is not None:
            if not _history(root).too_large:  # another process kept it since it was read: its new history is the one
                return _record(root, snapshot, merge_same_minute)
            return _refused(_not_read(why_not))
        safe_write_text(root, HISTORY_FILE, b"".join(lines).decode("utf-8"))
    except (OSError, ValueError, TypeError) as e:
        write_log(f"failed to write {HISTORY_FILE}: {error_reason(e)}", "warning")
        return Recorded(False)
    return Recorded(True)


def _bounded_note(history: List[Dict]) -> Optional[str]:
    """BOUNDED_NOTE where the bytes, not the count, are what limits history: fewer than HISTORY_LIMIT snapshots, and no
    room for one more as large as the largest of them; None otherwise"""
    sizes = [len(_line(snapshot)) for snapshot in history]
    if not 0 < len(sizes) < HISTORY_LIMIT or sum(sizes) + max(sizes) <= _history_cap():
        return None
    return BOUNDED_NOTE.format(file=HISTORY_FILE, held=count_noun(len(sizes), "snapshot"), size=sum(sizes),
                               cap=_history_cap(), limit=HISTORY_LIMIT)


def trend_report(project_path: Union[str, Path], limit: int = DEFAULT_LIMIT, leave_out: Sequence[str] = ()) -> Dict:
    """The last limit snapshots (oldest first), the number of snapshots the history file holds (snapshots_count),
    their number once a run of equal ones counts as one (total; snapshots_folded says so where the two differ), the
    change of each count from the first to the last snapshot shown (empty without snapshots), and with two snapshots
    or more, last_change, the change from the one before the last to the last. A run of snapshots equal but for the
    timestamp (as a history written before W10 holds them) is shown, and counted, as its first; the keys leave_out
    names are taken out of each snapshot before that, so that no two neighbours differ in nothing but the time (the
    MCP tool scan_trend leaves edges_cut out, so its total can be less than snapshots_count). snapshots_bounded says that
    the bytes of the history leave no room for one more snapshot as large as its largest, so that the oldest can be
    dropped before there are HISTORY_LIMIT, and older_history that a file has the name OLDER_FILE, under which Headrace
    keeps an earlier history larger than the bound (what the file holds is not looked at); each stands only where it is so. Raises
    unsearchable.CannotTell with the sentence when the history cannot be read: "no snapshots" is said only of a
    history that can be read (IT-1, the grid's G-5)"""
    from .unsearchable import cannot_tell_error, project_or_refused
    project_or_refused(project_path)  # a project whose contents cannot be told: the state, alike (round 2, L4)
    root = Path(os.path.abspath(project_path))
    read = _history(project_path)
    history, problem = read.history, read.problem
    if problem is not None:
        raise cannot_tell_error(problem, read)  # a PermissionError too where a permission is the cause (reading 6)
    held, bounded = len(history), _bounded_note(history)
    if leave_out:
        history = [{key: value for key, value in snapshot.items() if key not in leave_out} for snapshot in history]
    history = _runs_as_one(history)
    shown = history[-limit:] if limit > 0 else []
    change = {name: shown[-1][name] - shown[0][name] for name in COUNT_FIELDS} if shown else {}
    report: Dict = {"snapshots": shown, "snapshots_count": held}
    if held != len(history):  # said in the answer: total is not the number of snapshots in the file
        report["snapshots_folded"] = FOLDED_NOTE.format(file=HISTORY_FILE, held=count_noun(held, "snapshot"),
                                                        total=len(history), fields=" and ".join(("the time", *leave_out)),
                                                        left=LEFT_OUT_OF_THE_ANSWER if leave_out else "")
    if bounded is not None:  # a budget reached is named in the result (the designer's answer of 2026-12-12)
        report["snapshots_bounded"] = bounded
    if _older_history(root):
        report["older_history"] = OLDER_NOTE.format(file=OLDER_FILE, cap=_history_cap())
    report.update(total=len(history), change=change)
    if len(shown) >= 2:
        report["last_change"] = {name: shown[-1][name] - shown[-2][name] for name in COUNT_FIELDS}
    cut = [snapshot["timestamp"] for snapshot in shown if snapshot.get("not_checked")]
    if cut:  # a count read from cut edges is not compared with others as if both were whole (H2 of 2026-12-12)
        recorded = [note for snapshot in shown for note in snapshot.get("not_checked") or () if isinstance(note, str)]
        times = named_then_counted(cut_text(time, TIME_CHARS) for time in cut)  # the first five, the rest counted
        report["notes"] = [CUT_CYCLES_NOTE.format(times=times, count=count_noun(len(cut), "snapshot"))] + \
            [cut_text(note, SHOWN_LINE_CHARS) for note in dict.fromkeys(recorded)]
    return report


# The sentence of trend_report's snapshots_folded, given only where total is less than snapshots_count, the number of
# snapshots the history file holds (the designer's answer of 2026-12-24: the fold and the difference stand "in the tool's
# own answer, not only in the documents, so an agent reading total does not take it for the number of snapshots in the
# file"); {fields}: what the snapshots of a run may differ in, the time and the keys left out of the answer
FOLDED_NOTE = ("{file} holds {held} and total counts {total}: each run of snapshots equal but for {fields}{left} counts as "
               "one and is given as its first")
LEFT_OUT_OF_THE_ANSWER = ", which this answer leaves out,"

# The sentences of trend_report's snapshots_bounded and older_history, which headrace trend prints too (ledger row N-299)
BOUNDED_NOTE = ("{file} holds {held} in {size} bytes; one more as large as its largest does not fit in the {cap} bytes that "
                "are read: the oldest are dropped where a new snapshot does not fit, before there are {limit}")
OLDER_NOTE = ("{file} is not read: Headrace keeps under that name an earlier history larger than the bound of {cap} bytes, "
              "whose snapshots are not counted here; it does not need the file")

# The note of trend_report and headrace trend when a snapshot shown records not_checked (edges its cycles were counted
# on may be cut: a search through Rust glob uses stopped at its limit, a source file not read, a Rust use statement
# past its limit), naming the first five times and counting the rest; it names no cause: the notes the snapshots
# recorded follow it, each different one once (resolution.edge_cut_notes; the second look's k2scanb-2), cut to
# SHOWN_LINE_CHARS (headrace trend shows the first five of them and RECORDED_REST for the others)
CUT_CYCLES_NOTE = ("The cycles of {count} ({times}) were counted on dependency edges that may be incomplete, for the "
                   "reasons its not_checked records (below): such a count may be lower than the project's, so a change "
                   "of cycles to or from it is not a measured change.")
RECORDED_REST = "{rest}: headrace trend --format json gives each snapshot whole"


def _signed(value: int) -> str:
    return f"+{value}" if value > 0 else str(value)


def history_notes(report: Dict) -> List[str]:
    """What the report says of the history file itself (snapshots_bounded, older_history), one sentence each: lines of
    the text of headrace trend, and notes on standard error beside its list (--format json)"""
    return [report[key] for key in ("snapshots_bounded", "older_history") if report.get(key)]


def format_trend(report: Dict) -> str:
    """The text of headrace trend: a table of the snapshots, one line with the change from the first to the last, and
    with three snapshots or more, one with the last change (from the snapshot before the last to the last); last, what
    the report says of the history file itself (snapshots_bounded, older_history)"""
    snapshots = report.get("snapshots") or []
    of_the_file = history_notes(report)
    if not snapshots:
        return "\n".join([f"No scan snapshots yet. Each full scan, such as headrace check ., records one in "
                          f"{HISTORY_FILE}.", *of_the_file])
    header = ("Time", "Files", "Functions", "Files>limit", "Functions>limit", "Cycles", "Largest file")
    # The values of the history file are the project's: each cell as visible writes it, so a row keeps its line; the
    # time cut to TIME_CHARS and the largest file to SHOWN_LINE_CHARS, a count whole (K6, C06-6)
    rows = [header] + [(cut_shown(s["timestamp"], TIME_CHARS),) + tuple(visible(str(s[name])) for name in (
        "files", "functions", "files_over_limit", "functions_over_limit", "cycles")) + (
        cut_shown(f"{s['largest_file_lines']} {s['largest_file']}", SHOWN_LINE_CHARS) if s["largest_file"] else "-",)
        for s in snapshots]
    # A column is as wide as its widest cell within its bound, so that no cell widens every other row beyond it
    bounds = (TIME_CHARS,) + (COUNT_DIGITS,) * (len(header) - 2)
    widths = [max(len(row[i]) for row in rows if len(row[i]) <= bound) for i, bound in enumerate(bounds)]
    lines = ["  ".join(cell.ljust(width) for cell, width in zip(row, widths)) + "  " + row[-1] for row in rows]
    count = len(snapshots)
    lines.append("")
    lines.append(f"Change over {count_noun(count, 'snapshot')}: {_changes(report.get('change') or {})}")
    if count >= 3 and report.get("last_change"):  # with two, it would repeat the line above (rework RW3)
        lines.append(f"Last change: {_changes(report['last_change'])}")
    lines.extend(_note_lines(report.get("notes") or []))  # cycles counted on cut edges (the times: the file's)
    families = _recorded_families(snapshots)
    if families:  # the one note of a history that records the limits of families (R3-04; review of D4, item 5)
        held = len(families)
        lines.append(FAMILY_LIMITS_NOTE.format(families=_family_names(families), family=noun_for(held, "family"),
                                               has=verb_for(held, "has"), its=noun_for(held, "its", "their")))
    return "\n".join(lines + of_the_file)


def _note_lines(notes: List[str]) -> List[str]:
    """The lines of trend_report's notes: CUT_CYCLES_NOTE, then the first FIRST_NAMED notes the snapshots recorded, each
    through visible.cut_shown at SHOWN_LINE_CHARS, and one line RECORDED_REST for the others"""
    if not notes:
        return []
    recorded = notes[1:]
    lines = [visible(notes[0])] + [cut_shown(note, SHOWN_LINE_CHARS) for note in recorded[:FIRST_NAMED]]
    rest = len(recorded) - FIRST_NAMED
    if rest > 0:
        lines.append(RECORDED_REST.format(rest=counted_rest(rest, "note recorded by the snapshots",
                                                            "notes recorded by the snapshots")))
    return lines


def _recorded_families(snapshots: List[Dict]) -> List[str]:
    """The families of every shown snapshot that records by_family, in the order of the families (an unknown name
    last, in the order found)"""
    from .languages import FAMILY_NAMES
    found = list(dict.fromkeys(name for s in snapshots if isinstance(s.get("by_family"), dict)
                               for name in s["by_family"]))
    return sorted(found, key=lambda name: FAMILY_NAMES.index(name) if name in FAMILY_NAMES else len(FAMILY_NAMES))


# The note of headrace trend when a snapshot records the limits of families (the designer's third reply, notes point 3;
# his wording, Part B 7)
FAMILY_LIMITS_NOTE = ("Counts of files and functions over limit are measured against each file's family limits (the "
                      "{family} {families} {has} limits of {its} own).")


def _family_names(families: List[str]) -> str:
    from .languages import family_label
    names = [visible(family_label(name)) if isinstance(name, str) else "?" for name in families]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _changes(change: Dict) -> str:
    """The counts of a change as format_trend writes them: "files +1, functions 0, ..., largest file -3 lines" """
    return (f"files {_signed(change.get('files', 0))}, functions {_signed(change.get('functions', 0))}, "
            f"files over limit {_signed(change.get('files_over_limit', 0))}, "
            f"functions over limit {_signed(change.get('functions_over_limit', 0))}, "
            f"cycles {_signed(change.get('cycles', 0))}, "
            f"largest file {_signed(change.get('largest_file_lines', 0))} lines")
