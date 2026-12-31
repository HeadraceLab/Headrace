"""
Core rules file - the finding of a rules file that exists and cannot be loaded (the designer's answer 1.3 B of
2026-11-29): while the rules file (.headrace/rules.yaml, or the file --config or HEADRACE_CONFIG names) cannot be loaded as
a whole (no permission, a symbolic link that leads nowhere or to itself, not a regular file, not UTF-8, not valid YAML,
not a mapping, too large), every check result carries one error-level finding of the kind rules_file that names the
file and the reason and says that a person must repair it, so that no file passes on the built-in defaults. A finding
no rule makes; the table of kinds (core_findings) gives it 100 points, keeps it out of every baseline and out of the
exemptions. The three files behave alike (the designer's answers Q1 and Q3 of 2026-11-30): the enforcement file
(.headrace/enforcement.json) that cannot be loaded gives the same finding to every result, and a family's rules file
(rules.<family>.yaml) to the results of the files of that family only.
"""
from typing import Dict, List, NamedTuple, Optional

from .checkers.base import Violation
from .config_loaded_files import ABSENT, ENFORCEMENT_FILE, LOADED, RULES_FILE, UNLOADABLE, state_of  # noqa: F401
from .core_findings import KIND

MESSAGE = ("the {kind} {path} cannot be loaded ({reason}): no {files} passes until a person repairs it (the agent's "
           "tools cannot write it); headrace rules check tells what is wrong")
SUGGESTION = "repair {path} by hand (headrace rules check names the problem), then check again"
# Added to the suggestion in an MCP session, which tries a file it holds no settings of again at each check (the
# designer's answer Q2 of 2026-11-30; mcp_retry): the finding must not send a person in a circle
SESSION = ("; this session tries to load the {kind} again at each check, and uses it from the first check after the "
           "repair")
# Where the enforcement file lies, as the outputs name it (the table of the loaded files)
ENFORCEMENT_PATH = LOADED["enforcement"].path


class Unloaded(NamedTuple):
    """A file that could not be loaded: the path as the outputs name it (project-relative inside the project, as given
    outside it) and the reason in the words of its warning"""
    path: str
    reason: str
    session: bool = False  # read by an MCP session (mcp_notes.in_session), which tries the file again at each check
    kind: str = RULES_FILE  # the noun of its row of the loaded files (config_loaded_files.LOADED_FILES)
    family: Optional[str] = None  # a family's rules file: the family whose files it blocks; None: every file
    # whether path is Headrace's own fixed name at its default place (.headrace/), decided where the file was found
    # (config_files.RulesFiles.given): such a path is the server's word, any other (a rules file named at launch and
    # the files beside it) the user's (the designer's answer 5 of 2026-12-18)
    own: bool = False


def _at_default_place(manager) -> bool:
    """Whether the rules files of a ConfigManager were found at Headrace's default place, nothing named at launch
    (ConfigManager.rules_named_at_launch): their paths are then its own fixed names (Unloaded.own)"""
    return not manager.rules_named_at_launch


def unloaded_of(manager) -> Optional[Unloaded]:
    """The rules file a ConfigManager could not load, None when it loaded one or there is none"""
    manager.config  # reading the rules sets unreadable_from
    path = getattr(manager, "unreadable_from", None)
    if path is None:
        return None
    inside = manager.path_in_project(path)
    return Unloaded(inside if inside is not None else str(path), manager.unloaded_reason or "",
                    own=_at_default_place(manager))


def enforcement_unloaded_of(project_path, manager=None) -> Optional[Unloaded]:
    """The project's enforcement file when it exists (a symbolic link that leads nowhere included) and cannot be loaded
    as a whole (config_loaded_files.state_of); else, with manager, the file of the enforcement section (the project's
    rules file, LOADED["enforcement-section"]) when the enforcement file is not there, the rules file in use is
    another (--config, HEADRACE_CONFIG) and it cannot be loaded; None otherwise"""
    import os
    files = getattr(manager, "files_in_use", None)  # the configuration's record of the file a person named (w74, 3)
    path = os.path.join(project_path, *ENFORCEMENT_PATH.split("/"))
    state = state_of(path, base=project_path, files=files)
    if state.state == UNLOADABLE:
        return Unloaded(ENFORCEMENT_PATH, state.failure.reason, kind=LOADED["enforcement"].kind, own=True)
    section = LOADED["enforcement-section"].path
    full = os.path.abspath(os.path.join(project_path, *section.split("/")))
    # a file that loads and is refused: a mistake in it would loosen the gate (config_enforcement.enforcement_refusal;
    # design K1, line A1); the enforcement section of the rules file when it is the source (no enforcement file)
    from .config_enforcement import enforcement_refusal
    source, row = (path, "enforcement") if state.state != ABSENT else (full, "enforcement-section")
    refusal = enforcement_refusal(source, files)  # None for a file that does not load (state_of)
    if refusal is not None:
        return Unloaded(LOADED[row].path, refusal, kind=LOADED[row].kind, own=True)
    if manager is None or state.state != ABSENT or not getattr(manager, "config_path", None) or \
            os.path.abspath(manager.loaded_from or getattr(manager, "unreadable_from", None) or "") == full:
        return None
    state = state_of(full, base=project_path, files=files)
    return Unloaded(section, state.failure.reason, kind=LOADED["enforcement-section"].kind, own=True) \
        if state.state == UNLOADABLE else None


def family_unloaded_of(manager, languages) -> Dict[str, Unloaded]:
    """The family files a ConfigManager found and could not load, by family, for the families whose files the project
    checks (config_family.families_checked: Python and JS/TS always, and the families of the project's languages; a
    file for a family the project does not read has no file to block: the designer's answer Q1)"""
    from .config_family import families_checked
    read = set(families_checked(languages))
    record = manager.family_files
    reasons = getattr(manager, "family_unloaded_reasons", None) or {}
    return {family: Unloaded(record.shown(family) or path, reasons.get(family, ""), family=family,
                             own=_at_default_place(manager))
            for family, path in record.unreadable.items() if family in read}


# The family files of a directory that cannot be listed (the lead's ruling 2 of 2026-12-01): whether any is there cannot
# be told, so the finding is on every file and names no family
FAMILY_FILES, ANY_FAMILY = "family files", "rules.<family>.yaml"


def listing_unloaded_of(manager) -> Optional[Unloaded]:
    """The family files of a ConfigManager whose directory could not be listed, None otherwise"""
    record = manager.family_files.found
    if not getattr(record, "unlisted", None):
        return None
    import os
    inside = manager.path_in_project(record.directory or os.curdir)
    shown = (inside if inside is not None else str(record.directory)).rstrip("/")
    return Unloaded(f"{shown}/{ANY_FAMILY}" if shown not in ("", ".") else ANY_FAMILY, record.unlisted,
                    kind=FAMILY_FILES, own=_at_default_place(manager))


def unloaded_into(checker, manager, project_path, languages=()) -> None:
    """Sets on a CoreChecker the files of its rules that cannot be loaded (a Headrace does so as it is made): the rules
    file and the enforcement file, whose finding every result carries, and the family files of the project's
    languages, whose finding the files of their family carry"""
    checker.rules_unloadable = unloaded_of(manager)
    checker.enforcement_unloadable = enforcement_unloaded_of(project_path, manager)
    checker.family_unloadable = family_unloaded_of(manager, languages)
    checker.listing_unloadable = listing_unloaded_of(manager)
    import os
    # the files an MCP session tries again (mcp_retry) whose change config_enforcement.rules_files_note would else
    # report: the rules file, .headrace/enforcement.json and the family files; the enforcement section's file read under
    # --config is not watched there, so it is not named (IT-2: its entry had no effect)
    enforcement = checker.enforcement_unloadable
    manager.tried_again = {os.path.abspath(path) for path in [manager.unreadable_from, os.path.join(
        project_path, *enforcement.path.split("/")) if enforcement and enforcement.kind != LOADED["enforcement-section"].kind else None,
        *manager.family_files.unreadable.values()] if path}


def _files(family: Optional[str]) -> str:
    if family is None:
        return "file"
    from .languages import family_label
    return f"file of the family {family_label(family)}"


class _Finding(Violation):
    """The finding of a file that cannot be loaded, which keeps the file it was made for (the fold of the outputs for a
    person reads it: the second look's M1, one source for the kind of a group, never a second reading of the words). A
    slot, not a field: no output that writes a finding's fields or its __dict__ shows it"""
    __slots__ = ("unloaded",)


def unloaded_of_finding(violation) -> Optional[Unloaded]:
    """The file that cannot be loaded a finding was made for (finding), None for any other finding"""
    return getattr(violation, "unloaded", None) if isinstance(violation, _Finding) else None


def finding(unloaded: Unloaded, shown=None) -> Violation:
    """The finding every check result carries while the file cannot be loaded (its file is the result's, set by the
    result builder), with the file it was made for (_Finding.unloaded); its message names a file named at launch (the
    user's word, Unloaded.own false), when shown is given (the notes of generate_rules: design K12, line Q), by
    visible.bounded_names through shown (the one rule of width of the designer's 22 (c); the MCP tool quotes it);
    Headrace's own fixed name, and the path of every other output (shown None), as it is"""
    from .visible import bounded_names
    path = unloaded.path if unloaded.own or shown is None else bounded_names([unloaded.path], shown)
    return _carrying(unloaded, Violation(type="rules_file", severity="error",  # a literal, as every producer writes it
                     message=MESSAGE.format(kind=unloaded.kind, path=path, reason=unloaded.reason,
                                            files=_files(unloaded.family)),
                     suggestion=SUGGESTION.format(path=unloaded.path) + (
                         SESSION.format(kind=unloaded.kind) if unloaded.session else "")))


def _carrying(unloaded: Unloaded, made: Violation) -> Violation:
    """made as a _Finding that keeps unloaded"""
    import dataclasses
    carried = _Finding(**{field.name: getattr(made, field.name) for field in dataclasses.fields(made)})
    carried.unloaded = unloaded
    return carried


def with_finding(unloaded: List[Unloaded], violations: List[Violation]) -> List[Violation]:
    """violations with the findings of the files that cannot be loaded first (each once: a result rebuilt from findings
    that hold them is left as it is)"""
    held = {v.message for v in violations if v.type == KIND.rules_file}
    added = [made for made in map(finding, unloaded) if made.message not in held]
    return added + list(violations) if added else violations


def unloaded_for(checker, file_path: str) -> List[Unloaded]:
    """The files that cannot be loaded whose finding the result of file_path carries: the rules file and the
    enforcement file for every result, a family's rules file for the files of its family inside the scope"""
    found = every_file_unloaded(checker)
    families: Dict[str, Unloaded] = getattr(checker, "family_unloadable", None) or {}
    if families:
        from .languages import family_of_path
        family = family_of_path(str(file_path))
        # a file outside the scope stays outside the rules: the scope is the shared rules file's, which loaded (the
        # lead's reading 5); without a shared rules file there is no scope and in_scope says so
        in_scope = getattr(checker, "in_scope", None)
        found += [families[family]] if family in families and (in_scope is None or in_scope(file_path)) else []
    return found


def every_file_unloaded(guard) -> List[Unloaded]:
    """The files that cannot be loaded whose finding every result carries (the rules file, the enforcement file, the
    family files of a directory that cannot be listed)"""
    checker = getattr(guard, "_checker", guard)
    return [u for u in (getattr(checker, "rules_unloadable", None), getattr(checker, "enforcement_unloadable", None),
                        getattr(checker, "listing_unloadable", None)) if u is not None]


def all_unloaded(guard) -> List[Unloaded]:
    """Every file of the guard that cannot be loaded: the rules file, the enforcement file, the family files"""
    checker = getattr(guard, "_checker", guard)
    return every_file_unloaded(guard) + list((getattr(checker, "family_unloadable", None) or {}).values())


# The words a failing summary starts with (failing_summary), and the summary without them (core_not_checked reads the
# reason of a file no check ran for through them: the lead's ruling on _E1, class A)
FAILING = "❌ high risk ({score}/100): "


def without_failing(result, summary: str) -> str:
    """summary without the failing words failing_summary put before it (FAILING, whatever the score: a summary read
    back from an output carries no score of its own), as it is otherwise"""
    head, tail = FAILING.split("{score}")
    if summary.startswith(head):
        score, _, rest = summary[len(head):].partition(tail)
        if score.isdigit() and rest:
            return rest
    return summary


def failing_summary(result, summary: str) -> str:
    """The summary of a result no check ran for (summary, "⏭️ not checked, ..."), which does not pass when it carries
    the finding: "❌ high risk (100/100): " before it then, as a directory with only project findings says it"""
    if not any(v.type == KIND.rules_file for v in result.violations):
        return summary
    return FAILING.format(score=result.risk_score) + summary


def unloaded_of_guard(guard) -> Optional[Unloaded]:
    """The first file of a guard (a Headrace or a CoreChecker) that cannot be loaded and whose finding every result
    carries (the rules file, else the enforcement file), None otherwise"""
    return next(iter(every_file_unloaded(guard)), None)


def rules_unloaded_of_guard(guard) -> Optional[Unloaded]:
    """The rules file a guard could not load, None otherwise"""
    return getattr(getattr(guard, "_checker", guard), "rules_unloadable", None)


def unloadable_refusal(guard) -> Optional[str]:
    """What headrace baseline says when it refuses to write: "error: " and the finding's message, one line per file,
    while a file of the guard cannot be loaded (the rules file, the enforcement file, a family file: a baseline made
    then would record findings under rules that are not the project's as known; the lead's ruling M2 of 2026-11-30,
    the designer's note on R11); None otherwise"""
    found = all_unloaded(guard)
    return "\n".join(f"error: {finding(unloaded).message}" for unloaded in found) if found else None


def with_reason(result):
    """result, or a copy whose block_reason says the state its findings have words for: the message of the rules
    file's finding when it carries one (the lead's L2), and the finding of a required second opinion that was not
    given at its end (G-2 of queue GS-1): the reason check_project's summary gives for a file that does not pass,
    which lists no findings"""
    import copy
    from .core_second_opinion_reasons import REQUIRED
    found = next((v for v in result.violations if v.type == KIND.rules_file), None)
    if found is not None:
        copied = copy.copy(result)
        copied.block_reason = found.message
        return copied
    head = REQUIRED.split(": {reason}")[0]
    required = next((v for v in result.violations if v.type == KIND.second_opinion
                     and v.message.startswith(head.format(name=v.__dict__.get("source", "")) + ":")), None)
    if required is None or required.message in (result.block_reason or ""):
        return result
    copied = copy.copy(result)
    copied.block_reason = f"{result.block_reason}; {required.message}" if result.block_reason else required.message
    return copied
