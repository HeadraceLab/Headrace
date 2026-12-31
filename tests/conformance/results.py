"""The list of the fields of a check result and of the entry points that return one (stage S0 of the structure plan,
list 2), read from the program's table since stage S1: headrace.core_result_fields (the rows) and headrace.core_result_facts
(what each entry point leaves out or gives with another value today, each with its fact). This module keeps only what
is test support: the reference each scope is compared with, the filters the value comparison applies, and the forms
the tests read the table's facts in.

NOT_RETURNED_BY: (scope, field, entry point) -> the reason of the cell "entry point does not return field", derived
from the table's LEAVES_OUT; EXTRAS: the keys that belong to one entry point's own answer (the table's OWN_KEYS) and
the fields an entry point places inside an object of its own (the table's PLACED, as "<object>.<field>"), listed so
that the completeness test knows them.
"""
from typing import Dict, Tuple

from headrace.core_result_facts import LEAVES_OUT  # noqa: F401
from headrace.core_result_fields import (ALL, ALWAYS, BOTH, BY_NAME, BY_PATH, COUNTED, DIRECTORY,  # noqa: F401
                                       ENTRY_POINTS, ERRORS_AND_WARNINGS, FIELDS, FILE, FILES_STATED, NAMING, NONE,
                                       NOT_A_CHECK_RESULT, NOT_AN_ENTRY_POINT, NOT_CHECKED_OWN, OWN_KEYS,
                                       PARTIAL, PARTIAL_NOT_CHECKED, PARTIAL_RETURNS,
                                       PLACED, RESULT_PLACE, SHOWN_STATED, VERDICT, EntryPoint, Field, entry_points,
                                       fields)

EXTRAS: Dict[str, Tuple[str, ...]] = {key: own.entries for key, own in OWN_KEYS.items()}
for (_scope, _entry, _path), _place in PLACED.items():
    EXTRAS[f"{_place}.{_path}"] = tuple(dict.fromkeys(EXTRAS.get(f"{_place}.{_path}", ()) + (_entry,)))
OPAQUE = tuple(field.path for field in FIELDS if field.keyed_by_data) + tuple(dict.fromkeys(
    f"{place}.{path}" for (_, _, path), place in PLACED.items() if path in BY_PATH and BY_PATH[path].keyed_by_data))


def at_place(output, scope: str, entry: str, path: str):
    """The part of an entry point's output that holds the field path: a write's check (RESULT_PLACE), where the table
    places a write's result, the output itself otherwise (and for the answer of a write that made no check, whose
    keys are the gate's words)"""
    if PLACED.get((scope, entry, path)) == RESULT_PLACE and isinstance(output, dict):
        return output.get(RESULT_PLACE, output)
    return output


def shown(entry: str, violations, scope: str = "file", stated_only: bool = True):
    """The violations (dictionaries) entry lists of a reference's, by its stated filter (all when not stated, unless
    stated_only is False)"""
    filters = {COUNTED: lambda v: v.get("baseline") != "known",
               ERRORS_AND_WARNINGS: lambda v: v.get("severity") in ("error", "warning"),
               NAMING: lambda v: v.get("type") == "naming", NONE: lambda v: False}
    entry_point = BY_NAME[(scope, entry)]
    if entry_point.shows == ALL or (stated_only and entry not in SHOWN_STATED):
        return list(violations)
    return [v for v in violations if filters[entry_point.shows](v)]


def check_project_entry(entry: dict, rules=()) -> dict:
    """An entry of check <dir> --format json's files as the MCP tool check_project gives it (the designer's answer 9
    (c) of 2026-12-22), stated here apart from the program: its file's own records of cuts (a record whose file is the
    entry's) and their lines only, bounded and counted as an MCP answer bounds them (bounded_skips), then
    skips_at_top_count, the number of its records that stand at the top of the answer instead, and skips_own_count, the
    number of its own; skips_count stays the number of every record of its file's result, as on main. Then
    notes_at_top_count, the number of its notes that are notes about the rules (rules: the loader's notes of the
    project, which the top of the answer gives once; the designer's answer 20 (c) of 2026-12-22)"""
    from headrace.core_result_json import bounded_skips
    records = entry.get("skips") or []
    own = [record for record in records if record["file"] == entry["file"]]
    lines = {record["note"] for record in records if record not in own} - {record["note"] for record in own}
    placed = bounded_skips({**entry, "skipped_checks": [note for note in entry.get("skipped_checks") or []
                                                        if note not in lines and note not in set(rules)],
                            "skips": own}, rules=rules)
    keys = list(placed)
    at = keys.index("skips_omitted" if "skips_omitted" in placed else "skips_count") + 1
    found = {key: placed[key] for key in keys[:at]}
    found["skips_count"] = len(records)
    found["skips_at_top_count"] = len(records) - len(own)
    found["skips_own_count"] = len(own)
    found["notes_at_top_count"] = sum(1 for note in entry.get("skipped_checks") or [] if note in set(rules))
    found.update({key: placed[key] for key in keys[at:]})
    return found


def shown_files(entry: str, files):
    """The entries of a directory's files entry lists of a reference's, by its stated filter of the files
    (FILES_STATED: check_project's summary, the failing files of highest risk, ties in path order, at most 50); all
    when it states none"""
    if entry.startswith("mcp."):  # an MCP answer bounds each entry's records of cuts and counts them (design K3),
        # and check_project's gives each entry its file's own (the designer's answer 9 (c) of 2026-12-22)
        from headrace.core_result_json import bounded_skips
        place = check_project_entry if entry.startswith("mcp.check_project") else bounded_skips
        files = [place(item) if isinstance(item, dict) else item for item in files]
    if entry not in FILES_STATED:
        return list(files)
    failing = sorted((item for item in files if not item.get("go_ahead")), key=lambda e: (-e["risk_score"], e["file"]))
    return failing[:50]


# The entry points that print the notes of the files they check merged as check <dir> merges them (step 5 of the
# result design, the designer's answer 10 A): pre-commit, staged and on the working tree
MERGED_NOTES = ("cli.pre-commit", "cli.pre-commit.worktree")


def shown_notes(entry: str, notes, scope: str = "file", file: str = ""):
    """The skipped_checks notes entry gives of a reference's: an entry point that shows naming findings only (the MCP
    tool check_naming) gives the notes of the naming check, "naming (...)" and "all checks (...)" (AZL-27), and the note
    of a file the project leaves out (AZL-30: outside scope, ignored by .gitignore, under a directory the scan skips,
    exempt from every check, matched by ignore_patterns); pre-commit (MERGED_NOTES) the notes of the file (file)
    merged as check <dir> merges them on its Skipped lines, but the two it prints on lines of their own (the lead's
    ruling G2: a baseline that cannot be used or does not exist, a file under a directory the scan skips); the others
    give all"""
    if entry in MERGED_NOTES:
        from types import SimpleNamespace
        from headrace.baseline import UNUSABLE_NOTE
        from headrace.core_directory_summary import directory_skips
        from headrace.core_scope import SKIPPED_DIRECTORY_NOTE
        apart = (UNUSABLE_NOTE.split("{")[0], SKIPPED_DIRECTORY_NOTE.split("{")[0])
        return [note for note in directory_skips([SimpleNamespace(file=file, skipped_checks=list(notes))])
                if not str(note).startswith(apart)]
    if BY_NAME[(scope, entry)].shows != NAMING:
        return list(notes)
    from headrace.core_scope import IGNORE_PATTERNS_NOTE, SKIPPED_DIRECTORY_NOTE
    from headrace.skip_notes import GITIGNORED_FILE_NOTE
    left_out = ("file outside scope", GITIGNORED_FILE_NOTE, SKIPPED_DIRECTORY_NOTE.split("{")[0], "file exempt: ",
                IGNORE_PATTERNS_NOTE)
    return [note for note in notes if note.startswith(("naming (", "all checks (") + left_out)]


# The column "which entry points return it today": (field, entry point) -> the fact of an entry point of the field's
# scope that does not return it, with the field named after it so that the cells of one fact can be counted together
# NOT_RETURNED_BY derives its strict expected failures from LEAVES_OUT of src/headrace/core_result_facts.py; an entry is
# added only by the lead, with a reason, seen by an independent look (L2), and is written there.
NOT_RETURNED_BY: Dict[Tuple[str, str, str], str] = {
    (scope, path, entry): f"{fact} (field {path})"
    for (scope, entry), absent in LEAVES_OUT.items() for path, fact in absent.items()}


def fact_of(reason: str) -> str:
    """The fact of a cell's reason (without the field it names)"""
    return reason.split(" (field ")[0]


# The reference of each scope: the value every other entry point is compared with
REFERENCE = {FILE: "api.check_file", DIRECTORY: "cli.check.json"}
