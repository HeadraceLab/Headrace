"""
Config not read - the notes of the rules' settings that the loader does not read as written, recorded where the loader
meets them and said in every result (the designer's answers of 2026-12-07, 1c and 1e: "a change in what a result says,
caused by a setting that is not read, is said in the result")

What joins, in one sentence: every warning the rules loader writes about the shared rules file, a family file or the
enforcement section it read (each says that a setting is not read, dropped, ignored, skipped, or replaced by a
default, a floor or the level below) that changes what a result says, and the two facts of that kind the loader
writes no warning for, size.overrides set aside by a used top-level overrides list and a renamed section written
beside its new name; and a whole file not read: a hidden directory at the project root, other than the one read,
that holds a file that looks like rules (config_unread_directories, the designer's reply of 2026-12-09, section 4).
One note of another kind rides the same road because the road reaches every result once: the general line of the
custom patterns (ConfigManager._say_custom_patterns; the designer's answer 3 of 2026-12-17, reading (a)), which says
of the patterns that ARE read and in use that they run without a time limit, and how many passed the test for
backtracking (ledger row N-23; a third kind, not a setting dropped: the first look at line rd3, F9). A file that
cannot be loaded at all is no note: it is the result's own state (core_rules_file),
the enforcement file's as well. Left out by name (CHANGES_NO_RESULT): a warning whose setting changes nothing a result
says, a reason dropped from an overrides entry.

A note is the loader's own words: a note about the shared rules file without its path (the result names its rules
file; an output carries no machine's path), one about a family file after "rules file <path in the project>: ", as
rules check names one (the lead's rulings Q1 to Q4 of 2026-12-08). The warnings on the log stay as they are.
add_not_read_notes is the one function that puts the notes into a list of a result, once each.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterable, Iterator, List, NamedTuple, Optional

from . import config_keys
from .log import Said, verdict_level, write_log


class Verdict(NamedTuple):
    """The loader's verdict on a file it reads as settings, as a record (work order K11, field F1; ledger rows C04-4 and
    N-95): the file as rules check shows it (config_files.shown_as_given; None: no single file), the level rules check
    gives it (error unless its producer says warning: CONFIG.md, "every warning that loading would log"), and its words
    as rules check gives them. Made where the loader says the warning, beside the log line, so that rules check reads
    the verdicts and never the log's text"""
    file: Optional[str]
    level: str
    words: str


# The shared rules file outside the project as a note names it: by its role, never by a path of this machine (the
# lead's ruling of 2026-12-09 on the look's M1, on the designer's accepted ruling (2) of answer 7)
OUTSIDE_SHARED = "the rules file"
# The ends of the loader's warnings whose setting changes nothing a result says, so no note (the lead's ruling of
# 2026-12-08 on the look's L3): a reason of an overrides entry is shown by rules check only
CHANGES_NO_RESULT = ("reason should be a string, ignored",)
# The ConfigManager a read of the enforcement section records its notes on (collecting); None outside one
_COLLECTING: ContextVar = ContextVar("headrace_not_read_collecting", default=None)
# The ConfigManager whose read is under way, which a verdict made where no manager is in hand is recorded on (judged_by;
# collecting sets it too); None outside one
_JUDGING: ContextVar = ContextVar("headrace_not_read_judging", default=None)


def on_one_line(message: str, own_lines: str = "") -> str:
    """message as a verdict gives it: the part whose line breaks are Headrace's own (write_log's own_lines, a parse
    error's reason) on one line (visible.one_line), the rest whole, as rules check has always given a logged warning"""
    from .log import own_lines_split
    from .visible import one_line
    before, own, after = own_lines_split(message, own_lines or None)
    return before + one_line(own) + after if own else message


def file_named(make, name: str, shown: str, own_lines: str = "") -> "Said":
    """The words make(name) gives with the file's name (what the log says), carrying make(shown) as a verdict gives
    it (on_one_line with own_lines), the words with the file as rules check shows it (named_as): a warning whose words
    name its file in the middle"""
    made = Said(make(name))
    made.named = on_one_line(make(shown), own_lines)
    return made


def named_as(words) -> str:
    """The words of a warning with its file as rules check shows it (file_named), else the words themselves"""
    return getattr(words, "named", None) or str(words)


def record(manager, path, words: str) -> None:
    """Record on manager (a ConfigManager) the note of words, a fact about the rules file at path (None: the shared
    one), named as a note names it"""
    files = getattr(manager, "_files", None)  # the rules files in use (config_files.rules_files), read before loading
    shared = path is None or path in (getattr(files, "shared", None), getattr(manager, "loaded_from", None))
    _add(manager, words if shared else f"rules file {_shown(manager, path)}: {words}")


def loader_warning(manager, path, message: str) -> None:
    """The loader's warning about the setting message names in the rules file at path: a refusal when it is of one of
    the REFUSAL_KINDS (refused; refuse); else logged as before, recorded as a note (record), and as a verdict on the
    file (its level: message's, log.verdict_level)"""
    if refused(message):
        refuse(manager, path, message)
        return
    if getattr(message, "said_at", False):  # an item named with its place and line (config_scope: Ruled 4)
        from .log import say_or_hold
        say_or_hold(lambda: _item_said(manager, path, message))  # held to the end of the read: every refusal is known
        return
    _said(manager, path, message)


def _item_said(manager, path, message) -> None:
    """The loader's warning about one dropped item, its place and line before its words: those that name the level in
    effect, or where the rules file at path was refused for another mistake its where_refused, since no value of a
    refused file is in force (the look's k1a3g-3)"""
    from .log import carried_from
    words = message if refusal_of(manager, path) is None else message.where_refused
    _said(manager, path, carried_from(message, f"{item_at(message, path, getattr(manager, '_files', None))}, {words}"))


def _said(manager, path, message) -> None:
    """A loader warning that is no refusal: logged, recorded as a note and as a verdict on the file (loader_warning)"""
    write_log(f"rules file {path}: {message}", "warning")
    shown = _shown(manager, path)
    add_verdict(manager, shown, f"rules file {shown}: {message}", verdict_level(message))
    record(manager, path, message)


# The two openings of a refusal (refuse), its warning and its verdict: the file is one that cannot be loaded, as one
# that cannot be parsed is (design K1, line A1; the designer's P1 of 2026-12-20: the consequence for the rules of the
# tree being judged, a REFUSAL, never a fallback). REFUSED says an effect, and stands only where one was judged
# ("write the effect, not a label", the designer's words); REFUSED_STRUCTURAL is that of a rule about the file, which makes no
# claim of effect
REFUSED = "rules file cannot be loaded, a mistake in it would loosen the gate: {path} ({reason})"
REFUSED_STRUCTURAL = "rules file cannot be loaded: {path} ({reason})"


class RefusalKind(NamedTuple):
    """One kind of refusal: the opening of its line, and its name in the one list of the documents (CONFIG.md, "What
    refuses a rules file"; tests/test_refusal_kinds.py holds the two together)"""
    words: str
    listed: str


# Every kind of refusal of a rules file or a family file, by the name a site gives it (config_keys.wrong's refusal),
# in the order of the list in CONFIG.md. A sentence elsewhere that says why a file is refused points here or to that
# list
REFUSAL_KINDS = {
    # the key's column says that its fallback can check less (config_keys, on_wrong: LOOSENS)
    config_keys.WRONG_VALUE: RefusalKind(REFUSED, "a wrong value of a key that loosens"),
    # the list was compared with the exclusion and without it (core_second_opinion_closed.closed_by_exclusion_alone)
    config_keys.OPENING_EXCLUSION: RefusalKind(
        REFUSED, "an exclusion with a note in `second_opinion.protect` whose loss opens the project"),
    # the designer's letter 7 (a) of 2026-12-22, "one wrong item refuses the rules file", whatever its loss would do
    config_keys.WRONG_ITEM: RefusalKind(
        REFUSED_STRUCTURAL, "one wrong item of `scope`, `second_opinion.files` or `second_opinion.protect`"),
    # a question of the file alone, so nothing of the project is asked (config_scope.detection_reads_scope; k1a3l-1)
    config_keys.EVIDENCE_EXCLUSION: RefusalKind(
        REFUSED_STRUCTURAL, "an exclusion with a note in `scope` while the languages are detected from its files"),
    # the same question: scope "is also a gate input for language detection" (the designer's letter 4 (b) of 2026-12-24)
    config_keys.EVIDENCE_WHOLE: RefusalKind(
        REFUSED_STRUCTURAL, "a `scope` wrong as a whole while the languages are detected from its files"),
    # the designer's letter 3 (b) of 2026-12-23: whatever its value (k1a3d-1)
    config_keys.MISPLACED_KEY: RefusalKind(
        REFUSED_STRUCTURAL, "a key of the shared rules written in family rules"),
}
# The most characters of a value a refusal's reason shows as written, followed by ... beyond (a length rule)
SHOWN_VALUE_CHARS = 120
# The most characters of what is wrong and of a right value a refusal's reason shows (lists of names stay whole in
# every project of a common size, and a reason never grows without a bound)
SHOWN_WORDS_CHARS = 400


def refusal_kind(message) -> Optional[RefusalKind]:
    """The kind of refusal a loader warning is, None where it is none: the one place that decides whether it refuses the
    file and in which words, and the one that asks the column on_wrong (the lead's ruling of 2026-12-20 on line A1,
    point 1). A site hands its key, value and place (config_keys.wrong), and the kind it found where the column does
    not say it"""
    key = getattr(message, "key", None)
    if key is None:
        return None
    name = getattr(message, "refusal", None)
    if name is None and config_keys.on_wrong_of(key) == config_keys.LOOSENS:
        name = config_keys.WRONG_VALUE
    return REFUSAL_KINDS[name] if name is not None else None


def refused(message) -> bool:
    """Whether a loader warning is a refusal (refusal_kind)"""
    return refusal_kind(message) is not None


def refuse(manager, path, message) -> None:
    """The rules file at path cannot be loaded for the setting message names (refused): logged, a verdict of rules check
    (in the opening of its kind, refusal_kind, with the reason refused_words gives), and the file's first reason kept on
    manager (refusals, by the absolute path), which the loader reads to make the file one that cannot be loaded
    (ConfigManager); no note, since a file not loaded is the result's own state (core_rules_file)"""
    import os
    reason = refused_words(message, path, getattr(manager, "_files", None))
    words = refusal_kind(message).words
    write_log(words.format(path=path, reason=reason), "warning")
    add_verdict(manager, _shown(manager, path), words.format(path=_shown(manager, path), reason=reason))
    manager.__dict__.setdefault("refusals", {}).setdefault(os.path.abspath(str(path)), reason)


def refusal_of(manager, path) -> Optional[str]:
    """The reason the rules file at path was refused on manager's read (refuse), None when it was not"""
    import os
    return (getattr(manager, "refusals", None) or {}).get(os.path.abspath(str(path)))


def refused_words(message, path, files=None) -> str:
    """The reason of a refusal, in the words the lead's condition asks (2026-12-19): the key's place, its line, the
    value as written, what is wrong with it where the value alone does not show it, and what a right value looks like:
    "<place> at line <n> is <value>[, <problem>]; a right value is <right>";
    "line not known" where the file's text does not give it (key_line)"""
    problem = getattr(message, "problem", None)
    return (item_at(message, path, files) + (f", {_cut(problem, SHOWN_WORDS_CHARS)}" if problem else "")
            + f"; a right value is {_cut(message.right, SHOWN_WORDS_CHARS)}")


def item_at(message, path, files=None) -> str:
    """"<place> at line <n> is <value>" of the value message (config_keys.wrong) names in the rules file at path:
    its place, its line ("line not known" where the file's text does not give it, key_line) and the value as written"""
    line = None
    try:
        from .config_loaded_files import read_config_text
        from .yaml_reading import key_line
        line = key_line(read_config_text(path, files), message.place)
    except (OSError, ValueError):  # a file that cannot be read again gives no line
        pass
    at = f"line {line}" if line is not None else "line not known"
    return f"{place_words(message.place)} at {at} is {_as_written(message.value)}"


def _cut(text: str, limit: int = 0) -> str:
    """text cut to limit characters (SHOWN_VALUE_CHARS by default), ... beyond, and escaped once: a reason stays one
    bounded safe line"""
    from .visible import visible
    text, limit = str(text), limit or SHOWN_VALUE_CHARS
    return visible(text if len(text) <= limit else text[:limit] + "...")


def _as_written(value) -> str:
    """A value as a refusal shows it, in the words of the file: a string quoted as written (visible.shown_value), null
    for a value missing or null, any other value as YAML writes it in one flow (true, 5, [a, b], {a: 1}); cut and
    escaped once (_cut)"""
    from .visible import shown_value
    if isinstance(value, str):
        return _cut(shown_value(value))
    if value is None:
        return "null (or missing)"
    try:
        import yaml
        text = yaml.safe_dump(value, default_flow_style=True, width=10 ** 6, allow_unicode=True).strip()
        text = text.removesuffix("...").strip()
    except Exception:  # a value YAML cannot write (none read from a file is one): its kind
        from .visible import value_kind
        text = value_kind(value)
    return _cut(text)


def place_words(place) -> str:
    """The place of a key as a reason names it: its names joined by dots, a position of a list counted from 1 in
    brackets (layers[2].forbidden_dependencies)"""
    words = ""
    for part in place:
        words += f"[{part + 1}]" if isinstance(part, int) else (f".{part}" if words else str(part))
    return words


def file_warning(manager, path, rest: str) -> None:
    """The loader's warning that the rules file at path is not read (rest follows the path: "rules file <path> <rest>"),
    logged as before and recorded as a note that names the file in the project, and as a verdict on the file (its
    level: rest's, level_of)"""
    write_log(f"rules file {path} {rest}", "warning")
    shown = _shown(manager, path)
    add_verdict(manager, shown, f"rules file {shown} {rest}", verdict_level(rest))
    _add(manager, f"rules file {shown} {rest}")


def unread_directory(manager, sentence: str, file: Optional[str] = None) -> None:
    """A hidden directory of the root whose rules nobody reads, in its sentence (config_unread_directories): logged as
    a warning, as the loader's are, recorded as a note, and as a verdict of level warning on the file found (file)"""
    write_log(sentence, "warning")
    add_verdict(manager, file, sentence, "warning")
    _add(manager, sentence)


def logged_verdict(manager, message: str, file: Optional[str], words: Optional[str] = None, level: str = "error",
                   own_lines: str = "") -> None:
    """A warning of the loader that is no note (a file not loaded, a rules file named and not there, family files that
    cannot be listed): logged as message (own_lines as write_log takes them), and a verdict on file (shown as rules
    check shows it) in words (message where None); manager None: the manager whose read is under way (judged_by)"""
    write_log(message, "warning", own_lines)
    add_verdict(manager if manager is not None else _JUDGING.get(), file, message if words is None else words, level)


def add_verdict(manager, file: Optional[str], words: str, level: str = "error") -> None:
    """The verdict Verdict(file, level, words) appended to manager's verdicts (its own list, made at the first), in the
    order of the log (within a held read, at its end); nothing without a manager"""
    if manager is None:
        return
    from .log import say_or_hold
    say_or_hold(lambda: manager.__dict__.setdefault("verdicts", []).append(Verdict(file, level, str(words))))


def verdicts(manager) -> List[Verdict]:
    """The verdicts of manager's reads so far, in order"""
    return list(getattr(manager, "verdicts", None) or [])


@contextmanager
def judged_by(manager) -> Iterator[None]:
    """Within the block, a verdict made where no manager is in hand (logged_verdict with None, enforcement_note's
    road) is manager's"""
    token = _JUDGING.set(manager)
    try:
        yield
    finally:
        _JUDGING.reset(token)


@contextmanager
def collecting(manager) -> Iterator[None]:
    """Within the block, a warning of the enforcement section's reader (enforcement_note) is a note of manager"""
    token = _COLLECTING.set(manager)
    try:
        with judged_by(manager):
            yield
    finally:
        _COLLECTING.reset(token)


def enforcement_note(message: str) -> None:
    """The enforcement section's warning message (it names its file by name) recorded as a note of the manager whose
    read is under way (collecting); nothing outside one"""
    manager = _COLLECTING.get()
    if manager is not None:
        _add(manager, message)


def enforcement_verdict(file: Optional[str], words: str, level: str = "error") -> None:
    """The verdict of a warning of the enforcement configuration's reader, on file (as rules check shows it), at level,
    recorded on the manager whose read is under way (judged_by); nothing outside one"""
    add_verdict(_JUDGING.get(), file, words, level)


def _add(manager, note: str) -> None:
    """note appended to manager's notes (its own list, made at the first note), once; none for a warning that changes
    no result (CHANGES_NO_RESULT); within a held read of the rules (log.held), at its end, in the order of the log"""
    from .log import say_or_hold
    say_or_hold(lambda: _added(manager, note))


def _added(manager, note: str) -> None:
    if note.endswith(CHANGES_NO_RESULT):
        return
    notes = manager.__dict__.setdefault("not_read_notes", [])
    seen = manager.__dict__.setdefault("_not_read_seen", set())  # each once without searching the list (R-E, C03-5)
    if note not in seen:
        seen.add(note)
        notes.append(note)


def _shown(manager, path) -> str:
    """A rules file as rules check shows it (config_files.shown_as_given): in the project, its project-relative path;
    elsewhere, as given (a --config the person typed, echoed back as rules check and thresholds.source do)"""
    from .config_files import shown_as_given
    return shown_as_given(path, manager.project_path)


def shared_shown(manager) -> str:
    """The shared rules file (manager.loaded_from, else .headrace/rules.yaml) as a note names it where it must be named
    (an unknown key's line, config_lint.unknown_key_notes): its project-relative path in the project, as rules check
    names it; OUTSIDE_SHARED outside it, whether given absolute or relative"""
    from .config_files import relative_as_given
    from .config_keys import RULES_FILE
    return relative_as_given(manager.loaded_from or f".headrace/{RULES_FILE}", manager.project_path) or OUTSIDE_SHARED


def add_not_read_notes(skipped: List[str], notes: Iterable[str]) -> None:
    """The notes of the rules' settings not read (ConfigManager.not_read_notes) added to a result's list, each once
    (a set beside the list, so that N notes cost N, not N squared: repair line R-E, C03-5)"""
    present = set(skipped)
    for note in notes:
        if note not in present:
            present.add(note)
            skipped.append(note)
