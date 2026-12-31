"""The top-level scope of the rules file: how it is read, and the sentence the MCP instructions give of it. Split out of
config_normalize (then at its size limit) when scope took `!` entries (the designer's answer 36 of 2026-11-27): a file
is in scope when a glob without ! matches it, or the scope has none (ruling D8), and no ! entry matches it
(checkers.path_globs.path_in_scope). Detection by own files (scan.detect_by_files, the designer's answer 31) reads the
scope before the languages (scanning_options)."""
import re
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Dict, List, Optional

from .checkers.base import scope_parts, split_patterns


def _scope_item(item: str) -> bool:
    """Whether a scope item holds a glob, more than commas and blanks (config_normalize._holds_a_glob): after its first !
    when it starts with one (a bare ! takes nothing out)"""
    return bool((item[1:] if item.startswith("!") else item).replace(",", "").strip())


def normalize_scope(scope: Any, warn, key: str = "scope", leaves_out: bool = True,
                    more_than_widens: Optional[Callable[[List[str], str], bool]] = None,
                    is_evidence: Optional[Callable[[], bool]] = None) -> Optional[List[str]]:
    """scope: a list of globs, or one string. As with layer patterns (see split_patterns), a single string is split
    on commas, while each item of a list is one glob and is not split; every glob is stripped of surrounding
    whitespace. An item that is no string, or that holds nothing but commas and blanks (after the first ! of an
    exclusion), is a wrong item: it refuses the rules file (_refused_item), but for an exclusion with a note
    (_an_exclusion), which is dropped with a warning. None (with a warning) when the value is neither a list nor a
    string, or no item is left, a value wrong as a whole: the key is then dropped and every file is in scope, rather
    than an empty scope that would leave every file unchecked. key: the key the warnings name (second_opinion.files
    and second_opinion.protect are read as scope is); leaves_out: whether the list is asked at all (False in a section
    that names no second opinion), for the words of the warning; more_than_widens: whether the loss of an exclusion
    from the items kept does more than widen what the list covers (None: it never does); is_evidence: whether the
    project's languages are detected from the files of the list, so that a value wrong as a whole refuses the rules
    file too (the designer's letter 4 (b) of 2026-12-24: "a narrowing of that condition to the combination where scope
    feeds detection"; None: they never are)."""
    listed = not isinstance(scope, str)
    items = split_patterns(scope) if not listed else scope if isinstance(scope, list) else []
    kept = [item.strip() for item in items if isinstance(item, str) and _scope_item(item.strip())]
    dropped = [((*key.split("."), index) if listed else tuple(key.split(".")), item) for index, item in enumerate(items)
               if not (isinstance(item, str) and _scope_item(item.strip()))]
    refused = _refused_item(key, dropped, kept, more_than_widens)
    if refused is not None:
        warn(refused[1])
        dropped = [entry for entry in dropped if entry is not refused[0]]  # the others are named beside it (k1a3g-7)
    elif not kept:
        from .config_keys import EVIDENCE_REASON, EVIDENCE_WHOLE, wrong
        whole = f"{key} should be a non-empty list of glob patterns, ignored"
        evidence = is_evidence is not None and is_evidence()
        warn(wrong(whole, key, scope, problem=EVIDENCE_REASON, refusal=EVIDENCE_WHOLE) if evidence else whole)
    for message in _dropped_items(key, dropped, _NO_OPINION if not leaves_out else _REST if kept else _NONE_LEFT):
        warn(message)
    return kept or None


def _refused_item(key: str, dropped: List[tuple], kept: List[str], more_than_widens) -> Optional[tuple]:
    """(the first dropped item of key, its place and itself, that refuses the rules file; the refusal, config_not_read),
    None without one: the one place that decides it. One wrong item refuses the rules file (the designer's letter 7 (a)
    of 2026-12-22), whatever stands beside it and whether or not it names a file, but for the narrow case
    he confirmed (his Ruled 4 of 2026-12-23: "a non-string item that would only have dropped an exclusion
    widens coverage, so warn and drop it", and "keep refusal for every other wrong item"): an exclusion with a note
    (_an_exclusion) whose loss only widens what the list covers. Where more_than_widens says that its loss can do more,
    it refuses too, in the kind config_keys.EXCLUSION_LOST gives the key: protect was compared with it and without it,
    the scope that detection reads refuses by the rule (the looks k1a3g-1, k1a3g-x1 and k1a3l-1)"""
    from .config_keys import (EXCLUSION_LOST, ITEM_REASON, PATTERN_REASON, PATTERN_RIGHT, PATTERN_RIGHT_ALONE,
                              RIGHT_VALUES, WRONG_ITEM, wrong)

    def does_more(exclusion: dict) -> bool:
        return more_than_widens is not None and more_than_widens(kept, next(iter(exclusion)).strip())

    for entry in dropped:
        place, item = entry
        if _a_pattern_after_an_exclusion(item):
            right = PATTERN_RIGHT_ALONE if not kept or does_more(item) else PATTERN_RIGHT
            return entry, wrong(f"a wrong item of {key}", key, item, place, right, PATTERN_REASON, refusal=WRONG_ITEM)
        if not _an_exclusion(item):
            return entry, wrong(f"a wrong item of {key}", key, item, place, RIGHT_VALUES["glob"], ITEM_REASON,
                                refusal=WRONG_ITEM)
        if does_more(item):
            kind, lost = EXCLUSION_LOST[key]
            return entry, wrong(f"a wrong item of {key}", key, item, place, RIGHT_VALUES["exclusion"], lost,
                                refusal=kind)
    return None


def _dropped_items(key: str, dropped: List[tuple], words: str) -> List[Any]:
    """The loader's warnings about the items of key dropped (each its place and the item): the exclusions with a note
    whose loss only widens, and any item beside the one that refuses the file (_refused_item). EVERY one is named with
    its place (config_not_read.loader_warning puts the place and line before the words, said_at) at the level of a
    warning, with the level in effect (the designer's Ruled 4 of 2026-12-23; the look's k1a3d-3); words:
    what is said of an exclusion where the file is in force (any other item stands beside a refusal alone,
    _ITEM_REFUSED)"""
    from .config_keys import RIGHT_VALUES, wrong
    said: List[Any] = []
    for place, item in dropped:
        in_force = where_refused = _ITEM_REFUSED
        if _an_exclusion(item):
            note = _note_read(key, item)
            in_force, where_refused = words.format(key=key, note=note), _FILE_REFUSED.format(note=note)
        made = wrong(in_force, key, item, place, RIGHT_VALUES["glob"])
        made.said_at, made.level, made.where_refused = True, "warning", where_refused
        said.append(made)
    return said


# What the loader says of an exclusion with a note dropped from {key}, and the level in effect with it (Ruled
# 4): its loss only widens what the list covers (it "can" cover more: an exclusion that leads out of the project
# excluded nothing, k1a3h-6); {note}: _NOTE_READ
_REST = ("an exclusion that is no glob, dropped, so {key} can cover more than written{note}; the rules file is in force "
         "with the rest of {key}")
# where nothing of the list is left: the line of the value wrong as a whole stands before it (k1a3g-2)
_NONE_LEFT = "an exclusion that is no glob, dropped{note}; no item of {key} is left"
# where the section names no second opinion: the list is asked of nothing and closes nothing (k1a3g-x2)
_NO_OPINION = "an exclusion that is no glob, dropped{note}; no second opinion is named, so {key} has no effect"
# where the rules file is refused, for another item or another mistake (config_not_read.loader_warning asks; k1a3g-3):
# of an exclusion, and of any other item, which stands beside the one that refuses
_FILE_REFUSED = "an exclusion that is no glob, dropped{note}; the rules file is refused, so no value of it is in force"
_ITEM_REFUSED = "an item that is no glob, dropped; the rules file is refused, so no value of it is in force"
# What each of them says at {note} of an exclusion with a text after its colon: a colon typed for a comma makes an item
# such a text, and from a bare word alone (`docs`) a note and an item cannot be told apart (k1a3i-x1); a text that looks
# like a pattern refuses (_a_pattern_after_an_exclusion)
_NOTE_READ = ("; the text after the colon ({text}) was read as a note and is no item of {key}: write it as an item of its "
              "own if it was meant as one")


def _note_read(key: str, exclusion: dict) -> str:
    """_NOTE_READ with the text an exclusion with a note (_an_exclusion) holds after its colon, in the one width of a
    quoted name (visible.bounded_names); "" where it holds none"""
    from .visible import bounded_names, shown_value, visible
    note, = exclusion.values()
    if not isinstance(note, str) or not note.strip():
        return ""
    return _NOTE_READ.format(text=bounded_names([note], shown=lambda text: visible(shown_value(text))), key=key)


# The marks by which a text after an exclusion's colon looks like a pattern, so that it may be an item of its own (the
# designer's letter 1 (b2) of 2026-12-24: "with marks `*`, `?`, `[` and `/`"). A note that holds one (`see docs/old`) is
# refused too, the cost he names; a bare word is read as a note, the limit he states
PATTERN_MARKS = frozenset("*?[/")


def _excluded_with(item: Any) -> Optional[tuple]:
    """(the value,) of a mapping of exactly one key that is an exclusion which names something (_scope_item: a bare !
    names nothing, j5a-1), as YAML makes one of '!src/tmp/**': a note; None for any other item"""
    if not isinstance(item, dict) or len(item) != 1:
        return None
    (text, value), = item.items()
    meant = str(text).strip()
    return (value,) if meant.startswith("!") and _scope_item(meant) else None


def _a_pattern_after_an_exclusion(item: Any) -> bool:
    """Whether a dropped item is an exclusion with a text after its colon that looks like a pattern (PATTERN_MARKS): no
    exclusion with a note, but one of "every other wrong item" (Ruled 4), since its loss can leave files out"""
    held = _excluded_with(item)
    return held is not None and isinstance(held[0], str) and not PATTERN_MARKS.isdisjoint(held[0])


def _an_exclusion(item: Any) -> bool:
    """Whether a dropped item is an exclusion with a note, the one place that says it: an exclusion (_excluded_with)
    with a plain note as its value: nothing, a number, true or false, or a text that does not look like a pattern
    (_a_pattern_after_an_exclusion). A value that is a list or a mapping may hold globs meant as items of their own
    ('!src/old/**': ['lib/**']), so such an item is none (k1a3i-1). Whether its loss only widens what the list covers,
    _refused_item asks"""
    held = _excluded_with(item)
    return held is not None and (held[0] is None or isinstance(held[0], (str, int, float))) and \
        not _a_pattern_after_an_exclusion(item)


def scope_lines(scope: List[str], listed: Callable[[List[str]], str]) -> List[str]:
    """The scope sentence of the MCP instructions (listed: how a list is shown there): the globs, then the exclusions
    the globs leave out ("every file" when there is no glob); no sentence without a scope"""
    if not scope:
        return []
    globs, exclusions = scope_parts(scope)
    if not exclusions:  # the entries as written, as before answer 36
        return [f"Scope: files matching {listed(scope)}; a file outside the scope passes without checks."]
    files = f"files matching {listed(globs)}," if globs else "every file"
    return [f"Scope: {files} except those matching {listed(exclusions)}; a file outside the scope passes without checks."]


# The advice a rules file gets when YAML read an unquoted value that starts with ! as a tag, such as the scope item
# - !src/generated/** (ruling D9 under the designer's answer 36); the tags of both forms, ! and !! (tag:yaml.org)
QUOTE_ADVICE = "; write it in quotes, as '{value}': YAML reads an unquoted value that starts with ! as a tag"
_UNKNOWN_TAG = re.compile(r"could not determine a constructor for the tag '(!.*|tag:yaml\.org,2002:.*)'")
_YAML_ORG = "tag:yaml.org,2002:"


def quote_advice(error: BaseException) -> str:
    """QUOTE_ADVICE for a YAML error about a tag no constructor reads, naming the whole value from the line the parser
    points to (up to a comment), else the tag as written; "" for any other error"""
    import yaml
    found = _UNKNOWN_TAG.fullmatch(str(getattr(error, "problem", "") or ""))
    if not isinstance(error, yaml.constructor.ConstructorError) or found is None:
        return ""
    tag = found.group(1)
    tag = "!!" + tag[len(_YAML_ORG):] if tag.startswith(_YAML_ORG) else tag
    mark = getattr(error, "problem_mark", None)
    buffer, pointer = getattr(mark, "buffer", None) or "", getattr(mark, "pointer", 0)
    rest = re.split(r"\s#", buffer[pointer:].split("\n", 1)[0].rstrip("\0"), maxsplit=1)[0]
    return QUOTE_ADVICE.format(value=rest.strip() if rest.startswith(tag) else tag)


# scan.detect_by_files and the scope of its evidence set from outside the rules file within the block of
# detect_by_files_as (None: the rules file's): headrace init reads them from the rules file it keeps while reading the
# project as one without a rules file
_DETECT_BY_FILES: ContextVar[Optional[tuple]] = ContextVar("headrace_detect_by_files", default=None)


@contextmanager
def detect_by_files_as(value: Optional[bool], scope: Optional[List[str]] = None):
    """Within the block, scanning_options takes value as scan.detect_by_files and scope as the scope of its evidence
    (value None: the rules file's key and scope)"""
    token = _DETECT_BY_FILES.set(None if value is None else (bool(value), scope))
    try:
        yield
    finally:
        _DETECT_BY_FILES.reset(token)


def detection_scope(manager) -> Optional[List[str]]:
    """The scope of the rules file as detection reads it before the languages are known (scan.detect_by_files: a file
    outside it is no evidence; the designer's answer 31): the top-level scope normalized as ConfigManager.get_scope
    reads it, its warnings left to the normalizing of the rules (None without a scope)"""
    raw = manager._raw_rules()
    return normalize_scope(raw[0].get("scope"), lambda message: None) if raw is not None else None


def detection_reads_scope(manager) -> bool:
    """Whether the languages are detected from the files of the rules file's scope: scan.detect_by_files is true and
    the file names no languages (named, nothing is detected: config_lint_detection.NO_EFFECT). An exclusion lost, or
    a scope wrong as a whole, can then change the evidence, not only what is checked (_refused_item). A question of
    the file alone, so that it is refused or not on every call alike: a language named by the caller (--language,
    HEADRACE_LANGUAGE, the API), which stops detection for that call too (guard.Headrace), is not asked (k1a3h-x1,
    k1a3h-9)"""
    return bool(manager.get_scan_config().get("detect_by_files")) and not manager.get_languages()


def scanning_options(manager) -> Dict[str, Any]:
    """The keyword arguments of ProjectScanning that the scan section gives (read before the languages): the two JS/TS
    switches, and scan.detect_by_files (detect_by_files_as overrides it) with the scope that bounds its evidence"""
    scan = manager.get_scan_config()
    override = _DETECT_BY_FILES.get()
    by_files = scan.get("detect_by_files", False) if override is None else override[0]
    scope = (detection_scope(manager) if override is None else override[1]) if by_files else None
    return {"js_workspaces": scan["js_workspaces"], "js_aliases": scan["js_aliases"], "detect_by_files": by_files,
            "detection_scope": scope}


def project_scanning(root, manager, index):
    """The ProjectScanning of rules check: the languages of the language key, else detected as check detects them
    (index: the .gitignore index or None; scanning_options)"""
    from .scanning import ProjectScanning
    return ProjectScanning(root, languages=manager.get_languages() or None, gitignore=index, **scanning_options(manager))
