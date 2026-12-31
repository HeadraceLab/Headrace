"""
MCP retry - one rule for the three files Headrace loads as settings in an MCP session (the designer's answer Q2 of
2026-11-30): while a session holds no settings of a file (the rules file, a family's rules file, the enforcement file
that existed and could not be loaded when the session read it), it tries the file again at each check, that is at
each tool call, before the tool runs; once the file loads (or is gone), the session's rules are read again and used
from then on, and the result of that call says so once, in `notes`. A retry changes exactly that one file (the lead's
invariant A): the session's guard is made while recording the state of every loaded file (recorded: its text, its
absence, the family files a directory lists), and a retry reads the rules again holding all of it but the files it
tries again, with the languages detected at the start; the change notes of the held files stay as they were.
"""
import os
from typing import Any, List, Tuple

from .config_loaded_files import ABSENT, LOADS as PARSES, UNLOADABLE, Held, holding, recording, state_of
from .core_rules_file import Unloaded, all_unloaded
from .mcp_answer import NOTES

LOADS = "The {kind} {path} now loads, and this session uses it from now on."
GONE = "The {kind} {path}, which could not be loaded, is gone, and this session checks without it from now on."
LISTED = "The {kind} {path} can now be listed, and this session uses them from now on."  # a plural: the family files
# The attribute of a session's guard that holds what it recorded at its making
RECORD = "_loaded_record"


def recorded(build, *args) -> Any:
    """build(*args) (a Headrace) with its enforcement layer, made while recording the state of every loaded file read,
    which the guard keeps (RECORD) for its retries"""
    from .enforcement import get_enforcement
    with recording() as record:
        guard = build(*args)
        if hasattr(guard, "_config_manager"):  # a Headrace (a test's stand-in is left as it is)
            get_enforcement(str(guard.project_path), guard)  # its layer reads the files now, as the guard does
            setattr(guard, RECORD, record)
    return guard


def _unloaded(guard) -> List[Tuple[Unloaded, str, str]]:
    """(the file that cannot be loaded, its path as read, its form) for each file of the guard that cannot be loaded"""
    manager, checker = getattr(guard, "_config_manager", None), getattr(guard, "_checker", None)
    if manager is None or checker is None:
        return []
    found = []
    if getattr(checker, "rules_unloadable", None) is not None and manager.unreadable_from:
        found.append((checker.rules_unloadable, manager.unreadable_from, "yaml"))
    enforcement = getattr(checker, "enforcement_unloadable", None)
    if enforcement is not None:  # the enforcement file, or the rules file read for its enforcement section: its own
        found.append((enforcement, os.path.join(guard.project_path, *enforcement.path.split("/")),
                      "yaml" if enforcement.path.endswith(".yaml") else "json"))
    if getattr(checker, "listing_unloadable", None) is not None:  # a directory of family files that cannot be listed
        found.append((checker.listing_unloadable, manager.family_files.found.directory or os.curdir, LISTING))
    paths = manager.family_files.found.family
    found += [(each, paths[family], "yaml") for family, each in (getattr(checker, "family_unloadable", None) or {}).items()
              if family in paths]
    return found


def _retried(found) -> set:
    return {os.path.abspath(str(path)) for _, path, _ in found}


def held_state(guard, found) -> Held:
    """What a retry holds: the guard's record without the files tried again (found), whose names a directory lists
    as the disk lists them now"""
    record, retried = getattr(guard, RECORD, None) or Held(), _retried(found)
    listings = {}
    for directory, names in record.listings.items():
        kept = {name for name in names if os.path.join(directory, name) not in retried}
        kept |= {os.path.basename(path) for path in retried
                 if os.path.dirname(path) == directory and os.path.lexists(path)}
        listings[directory] = tuple(sorted(kept))
    return Held({path: text for path, text in record.texts.items() if path not in retried},
                {path for path in record.absent if path not in retried}, listings)


def _carry_reads(old, new, found) -> None:
    """The new guard's reads of the files it held are the old guard's (what was first read of them)"""
    before, after, retried = old._config_manager, new._config_manager, _retried(found)
    if not (before.unreadable_from and os.path.abspath(before.unreadable_from) in retried):
        after.read_rules = before.read_rules
    families = getattr(after, "read_family", None)
    for family, read in (getattr(before, "read_family", None) or {}).items():
        path = before.family_files.found.family.get(family)
        if families is not None and path is not None and os.path.abspath(path) not in retried:
            families[family] = read
    if getattr(old._checker, "enforcement_unloadable", None) is None:
        after.read_enforcement = before.read_enforcement


def _replace(session, old, new) -> None:
    if session.guard is old:
        session.guard = new
    if getattr(session, "extra_guard", None) is old:
        session.extra_guard = new
    for root, guard in list(session.nested_guards.items()):
        if guard is old:
            session.nested_guards[root] = new


# The form of a directory of family files whose listing failed (core_rules_file.listing_unloaded_of)
LISTING = "listing"


def _state(path, form, base, files=None):
    """The state of a file tried again (config_loaded_files.state_of; files: the rules files of the guard's
    configuration, _files, which the one reader asks whether path is the file a person named), or of a directory of
    family files that could not be
    listed: LOADS once it can be listed, UNLOADABLE (with the reason) while it cannot, ABSENT once it is gone"""
    if form != LISTING:
        return state_of(path, form, base, files)
    from .config_loaded_files import LOADS as THERE, READ, FileState, LoadFailure
    from .unsearchable import CANNOT_TELL, PRESENT, listing  # the one answer of a listing (the second look's L1)
    told = listing(path, base)
    if told.answer == CANNOT_TELL:
        return FileState(UNLOADABLE, failure=LoadFailure(READ, told.reason, told.reason))
    return FileState(THERE, {}) if told.answer == PRESENT else FileState(ABSENT)


def _files(guard):
    """The rules files of guard's configuration (ConfigManager.files_in_use), None when it holds none"""
    manager = getattr(guard, "_config_manager", None)
    return manager.files_in_use if manager is not None else None


def _now(guard, path, form):
    """(the state of a file tried again, the bytes read of it now; None where none were read)"""
    with recording() as now:
        state = _state(path, form, guard.project_path, _files(guard))
    return state, now.texts.get(os.path.abspath(str(path)))


def still_unloadable(guard, path, form, now) -> bool:
    """The one answer of a retry to "can this file be loaded now" (the look k1a1-3): it cannot be read or parsed
    (state_of), or it parses and holds the very bytes the guard could not load it with, a file the loader refused
    (config_not_read.REFUSAL_KINDS), which no build would load (the guard's record keeps those bytes: recorded,
    and _refused_again after a build that refused it again)"""
    state, data = now
    if state.state == UNLOADABLE:
        return True
    record = getattr(guard, RECORD, None)
    return state.state == PARSES and data is not None and record is not None and \
        record.texts.get(os.path.abspath(str(path))) == data


def retried(session, guard) -> Any:
    """The guard of this call: guard itself, or, when a file guard could not load now loads or is gone, the guard read
    again (replacing guard in the session) with the note said once in the call's result (pending_notes); a file still
    refused keeps the guard, with the reason of the file as it is now"""
    found = _unloaded(guard) if session is not None else []
    nows = [_now(guard, path, form) for _, path, form in found]
    if all(still_unloadable(guard, path, form, now) for (_, path, form), now in zip(found, nows)):
        _reasons_now(guard, found)
        return guard
    from .scanning import held_detection
    rules_retried = any(each.kind == "rules file" and each.family is None for each, _, _ in found)
    with holding(held_state(guard, found)), held_detection(None if rules_retried else guard._scanner.detected):
        fresh = session.build(str(guard.project_path))
    left = {each.path for each in all_unloaded(fresh)}
    notes = [(GONE if _state(path, form, guard.project_path, _files(guard)).state == ABSENT else LISTED if form == LISTING else LOADS).format(kind=each.kind, path=each.path)
             for each, path, form in found if each.path not in left]
    if not notes:  # it could not be loaded again after all: the session keeps what it holds, with the reasons of now
        _refused_again(guard, fresh, found, nows)
        return guard
    _carry_reads(guard, fresh, found)
    _replace(session, guard, fresh)
    session.pending_notes = list(getattr(session, "pending_notes", None) or []) + notes
    return fresh


def _refused_again(guard, fresh, found, nows) -> None:
    """After a build that could not load the files found either: each keeps the reason the fresh guard gives it now,
    and the guard's record the bytes it was refused with (still_unloadable then answers without a build)"""
    left = {each.path: each for each in all_unloaded(fresh)}
    record = getattr(guard, RECORD, None)
    for (each, path, _), (_, data) in zip(found, nows):
        if each.path in left:
            _reason_set(guard._checker, each, left[each.path].reason)
            if record is not None and data is not None:
                record.texts[os.path.abspath(str(path))] = data


def _reasons_now(guard, found) -> None:
    """The findings of the files that still cannot be loaded give the reason of the disk now (the review's L1)"""
    checker = guard._checker
    for each, path, form in found:
        state = _state(path, form, guard.project_path, _files(guard))
        if state.failure is not None and state.failure.reason != each.reason:
            _reason_set(checker, each, state.failure.reason)


def _reason_set(checker, each, reason: str) -> None:
    """The file each of checker that cannot be loaded, with reason"""
    if reason != each.reason:
        now = each._replace(reason=reason)
        if each is checker.rules_unloadable:
            checker.rules_unloadable = now
        elif each is checker.enforcement_unloadable:
            checker.enforcement_unloadable = now
        elif each is getattr(checker, "listing_unloadable", None):
            checker.listing_unloadable = now
        elif each.family is not None:
            checker.family_unloadable = {**checker.family_unloadable, each.family: now}


def said_once(session, result: Any) -> Any:
    """result with the notes pending in the session (retried) appended to its `notes`, once: an answer object that is
    no error takes them; otherwise they wait for the next"""
    pending = getattr(session, "pending_notes", None)
    if not pending or not isinstance(result, dict) or "error" in result:
        return result
    session.pending_notes = []
    return {**result, NOTES: list(result.get(NOTES) or []) + pending}
