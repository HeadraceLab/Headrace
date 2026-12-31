"""
MCP instruction lines of the rules sections after the core ones (mcp_server._instruction_lines): the switches of the
dangerous calls and the unused imports, the check of new dependency cycles, and the r section of an R project, with
each check it turns on (decisions Addendum 11, D5; Addendum 15); and the size overrides line that follows the size
limits (A6). Plain text from the normalized configuration; a list is written through the caller's bounded lister. The
one writer of every word of the instructions that did not come from Headrace itself (_value, with _one_line; path_value
for a path by its origin), the table of the kinds of value (QUOTED) and the directory's form (_directory); the rule of a
quoted word they ask (quoted, the characters written as a quote) is visible's. Also the rules-file note of
the tool answers (ruling S3b of 2026-11-15): a session reads the rules file once, so when the file on disk is no
longer the one its guard read, enforcement_status and the answers of the checking tools carry one field with one
sentence that says so; without a change, nothing is added.
"""
import os
import re
import unicodedata
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Dict, Iterator, List, NamedTuple, Optional, Sequence, Union

from . import visible as _visible
from .visible import noun_for
# The rule of a quoted word moved to visible (K12, line Q); its names are handed on here under their old place for the
# readers of the instructions' tables, and every use asks visible at call time (_visible.quoted, _visible._plain)
from .visible import CONFUSABLES_OF_QUOTE, CONFUSABLES_SOURCE, WRITTEN_AS_QUOTE  # noqa: F401  (handed on)
from .visible import quoted, unquoted  # noqa: F401  (handed on)
from .mcp_r_line import r_line as _r_line
from .config import ConfigManager
from .config_enforcement import rules_files_note
from .mcp_answer import NOTED_TOOLS, RULES_NOTE
from .core_cycles import DEFAULT_ENABLED, DEFAULT_LAYERS, FAMILY_SEVERITY, SECTION
from . import core_findings
from .core_findings import cap_settings, instruction_switches, weights_clause
from .core_score import SEVERITY_SCORES

# A value copied from the rules file (a layer name, a pattern, a package, a number) is cut to this many characters
_VALUE_CHARS = 48
# The project directory in the first sentence (decision D10 of 2026-11-12) counts at this width inside the budget,
# whatever its length (the designer's answer 5 B of 2026-12-03, queue AZ13-5: the same rules give the same sentences
# wherever the project lies), and a longer one is shown as its trailing part (at_width; his answer 9 of 2026-12-05,
# which leaves the number to the lead's measurements). The designer's 2b of 2026-12-07 and 4 of 2026-12-08: the width
# is the smallest at or above the floor that holds his criterion 2 (no more left out than main bde211fd), each width
# measured, and it is chosen again by that rule whenever the always-sent lines or the sentences move the figures
# (tests/test_mcp_fitting.py measures 40, 50, 60, 80 and 120 and names the width the rule chooses). Measured on
# 2026-12-08 (the 840 at 1,500): before his wording A of the weights' sentence 40 failed it (1,944 pieces against
# 1,914) and 50 held; with A, 40 holds (1,872 / 4,938 against 1,914 / 6,306): 40. Measured again on 2026-12-13 (design
# A, py3.12), the size sentence naming the primary family where the families read have different limits (the lead's
# ruling M1 after the independent look): 40: 1,932 / 0; 50: 2,058 / 0; 60: 2,100 / 1,146; 80: 1,830 / 426; 120:
# 1,902 / 72 against 1,914 / 6,306, so the rule chooses 80. (Measured on 2026-12-12 on the texts of before design A,
# with every value that is free text, a path or a pattern quoted, his answer 1 of 2026-12-12: 40: 2,028 pieces / 0
# counted; 50: 2,058 / 5,196; 60: 1,950 / 30; 80: 1,842 / 648; 120: 1,944 / 0, so 80 there too.) Measured again on
# 2026-12-17 (ts3.12) with both together and his answers of that day (the directory quoted, the look-alikes of the
# quote written as quotes, no apostrophe of the server's own): 40: 2,070 pieces / 4,650 counted; 50: 1,950 / 30; 60:
# 2,010 / 936; 80: 1,866 / 216; 120: 2,022 / 0 against 1,914 / 6,306: 80 is the one width that holds, and the rule
# chooses it. Measured again on 2026-12-18 (aef528ed, ts3.12) with his answers 1 and 2 of 2026-12-17 (built-in defaults
# bare; the pointer due wherever the range above the size limits is not sent): 40: 1,968 / 0; 50: 2,070 / 474; 60:
# 2,112 / 5,220; 80: 1,830 / 426; 120: 1,890 / 6 against 1,914 / 6,306: 80 and 120 hold, and the rule chooses 80. The
# one place of the number
PATH_WIDTH = 80
# The floor (his 2b of 2026-12-07, kept by his 4 of 2026-12-08; its sentence as his answer 3 of 2026-12-10 corrects
# it): at 40 the project directory's own name still shows whole, so the width is never taken below it
PATH_WIDTH_FLOOR = 40
_ELLIPSIS = "..."
_AT_WIDTH: ContextVar = ContextVar("headrace_instructions_path_width", default=False)


def _held() -> str:
    """What stands for the directory, between its quotes, while the instructions are built at the width
    (at_fixed_width)"""
    return "\ue000" * PATH_WIDTH


def at_width(path: str, width: Optional[int] = None) -> str:
    """path as the instructions show it: whole when it is at most PATH_WIDTH characters (width, where one is given),
    else an ellipsis and as many whole last components as fit the width (".../work/project"); when even the last
    component does not fit, the ellipsis and the last characters of that component, PATH_WIDTH characters in all"""
    width = PATH_WIDTH if width is None else width
    if len(path) <= width:
        return path
    tail = ""
    for part in reversed(re.split(r"(?=[/\\])", path)):  # each component with the separator before it
        if len(_ELLIPSIS) + len(part) + len(tail) > width:
            break
        tail = part + tail
    return _ELLIPSIS + (tail or path[len(path) - width + len(_ELLIPSIS):])


def path_shown(project_path) -> str:
    """A directory as the instructions name it: absolute, on one line, without double quotes (_one_line, the
    transformations of a value of the rules file)"""
    try:
        absolute = os.path.abspath(project_path)
    except OSError:  # a relative path whose current directory was removed: as given (tail-5, H1's search)
        absolute = os.fspath(project_path)
    return _one_line(absolute)[0]


@contextmanager
def at_fixed_width() -> Iterator[None]:
    """Within the block the instructions name the directory by _held(), PATH_WIDTH characters (shown_in puts it back)"""
    token = _AT_WIDTH.set(True)
    try:
        yield
    finally:
        _AT_WIDTH.reset(token)


def _directory(project_path) -> str:
    """The project directory as the instructions write it, the one place of its form: as path_shown gives it (the
    transformations of a value), at the width (at_width), and quoted as a value is, its ' doubled (the designer's
    answer to question 4 of 2026-12-17: "The directory is the repository's word; the sentence around it is mine").
    A quote of the name, written twice, counts twice inside the width: the name is shown at the largest width at
    which it and its doubled quotes take no more than PATH_WIDTH characters, so the directory as written is never
    longer than PATH_WIDTH and its two quotes, the length it counts at inside the budget (_held)"""
    shown = path_shown(project_path)
    for width in range(PATH_WIDTH, len(_ELLIPSIS) - 1, -1):
        cut = at_width(shown, width)
        if len(cut) + cut.count("'") <= PATH_WIDTH:
            break
    return _visible.quoted(cut)


def _named_path(project_path) -> str:
    return _visible.quoted(_held()) if _AT_WIDTH.get() else _directory(project_path)


def shown_in(text: str, project_path) -> str:
    """text built at_fixed_width with the directory as the instructions write it (_directory)"""
    return text.replace(_visible.quoted(_held()), _directory(project_path))


def project_named(project_path) -> str:
    """"this project (<absolute path>)": the directory the server checks, as path_shown gives it"""
    return f"this project ({_named_path(project_path)})"


def workspace_sentence(start) -> str:
    """The first sentence of the instructions when the project is the client's workspace root (ruling A8.9 of
    2026-11-13): the roots arrive after initialize, so the rules summarized are those of the start directory"""
    return ("Headrace checks the project in the client workspace root (enforcement_status names the directory in use); "
            f"the rules below were read in {_named_path(start)}, the directory the server was started in.")


# What follows the values of a sentence when the project's families do not have the same
OTHER_VALUES = ", other values per language (headrace rules check --families)"


def checked_families(guard, without_family_rules: bool = False) -> List[str]:
    """The families the sentences of for_families are stated for: config_infer_families.walked_families (the families
    of the files the project's checks read, walked without a parse; [] without rules per language, unless
    without_family_rules (cycle_families))"""
    from .config_infer_families import walked_families
    return walked_families(guard, without_family_rules)


def cycle_families(guard, families: Sequence[str]) -> List[str]:
    """The families the sentence of new dependency cycles is stated for: families (checked_families), else, without
    rules per language, those of the files the checks read all the same (one walk), since the default level differs
    by family (the designer's reply 5, Q1; the lead's ruling M1 on its review)"""
    return list(families) if families else checked_families(guard, without_family_rules=True)


def for_families(config: Dict, families: Sequence[str], section: str, read: Callable[[Any, Any], Any], base: Any,
                 of_family: Callable[[str, Any], Any] = lambda family, values: values) -> tuple:
    """The one rule of a sentence that states a setting a language family may set (the lead's rulings on the review of
    the dependency_cycle finding, and AZL-42): (the values to state, the words that follow them). read(section value,
    base) gives the values of a section laid over base; the shared rules are read over base, the family rules of each
    of families (the languages section or a family file) over the shared ones, and of_family completes a family's
    values (its default level). When every family has the same values, they are stated, with no words after them;
    when the families differ, None with OTHER_VALUES, and the caller states the shared values; without families,
    None and no words"""
    shared = read(config.get(section), base)
    rules = config.get("languages") or {}
    found = set()
    for family in families:
        family_rules = rules.get(family)
        found.add(of_family(family, read(family_rules.get(section) if isinstance(family_rules, dict) else None,
                                         shared)))
    if len(found) == 1:
        return next(iter(found)), ""
    return None, OTHER_VALUES if found else ""


# What stands for the level of new dependency cycles where the project's families have different default levels
_PER_FAMILY = object()


def cycle_sentence(config: Dict, families: Sequence[str] = (), short: bool = False) -> str:
    """The sentence of the dependency_cycle check (core_cycles) for the project's families (the family rules laid over
    the shared ones key by key, a family's default level where nothing sets one): the values when every family has
    the same, else the shared ones and a pointer to rules check --families (for_families). short: no longer than
    main's sentence, without that pointer and with family levels for a level set per family (Q1 and Q9's join)"""
    base = (DEFAULT_ENABLED, None, DEFAULT_LAYERS)
    values, other = for_families(
        config, families, SECTION, _cycle_values, base,
        lambda family, values: values if values[1] else (values[0], FAMILY_SEVERITY.get(family), values[2]))
    if values is None:
        shared = _cycle_values(config.get(SECTION), base)
        levels = sorted({FAMILY_SEVERITY.get(family) for family in families} or set(FAMILY_SEVERITY.values()))
        values = shared if shared[1] else (shared[0], levels[0] if len(levels) == 1 else _PER_FAMILY, shared[2])
    (enabled, severity, layers), other = values, "" if short else other
    if not enabled:
        return f"New dependency cycles (dependency_cycles.enabled): off{other}."
    layers_words = ", between layers too (dependency_cycles.layers)" if layers else ""
    if severity is _PER_FAMILY:  # the server's own words, no value of the rules file
        level = "family levels" if short else "at level set per language family"
    else:
        level = f"at level {_value(severity, LEVEL)}"
    return (f"New dependency cycles (dependency_cycles.enabled): on, {level} "
            f"(dependency_cycles.severity){layers_words}{other}.")


def _cycle_values(section, base: tuple) -> tuple:
    """(enabled, severity or None, layers) of a dependency_cycles section laid over base"""
    section = section if isinstance(section, dict) else {}
    return (section.get("enabled", base[0]) is not False, section.get("severity") or base[1],
            section.get("layers", base[2]) is True)


def _switch_sentence(config: Dict, words: str, section: str, key: str, families: Sequence[str] = (),
                     threshold: Any = None) -> str:
    """The sentence of one switch of the switches line: the shared value without families; with the project's
    families, the value by the rule of for_families among those the switch has an effect for (the table of keys).
    With threshold (the project's pass threshold), a switch that is on also says what that means for the verdict
    (switch_level_words; the piece LEVELS_PIECE, placed by with_pieces_placed where the fitting sends it), its level
    read as the switch is"""
    from .config_keys import row
    kind = next(kind for kind in core_findings.KINDS if kind.instructions_switch == words)
    level_key = kind.level_keys[0][0].rsplit(".", 1)[1]  # a key of the switch's own section (both rows today)

    def read(value: Any, base: tuple) -> tuple:
        value = value if isinstance(value, dict) else {}
        return value.get(key, base[0]) is True, value.get(level_key) or base[1]
    effect = row(f"{section}.{key}").families
    stated, other = for_families(config, [family for family in families if family in effect], section, read,
                                 (False, kind.severity))
    if stated is None:
        stated = read(config.get(section), (False, kind.severity))
    on, level = stated[:2]
    if not on:
        return f"{words} ({section}.{key}): off{other}."
    meaning = "" if threshold is None else f", {switch_level_words(kind, level, threshold)}"
    return f"{words} ({section}.{key}): on{meaning}{other}."


# How a level that does not block alone is made to block, the value to set in the switch's section (the designer's
# answer 4 of 2026-12-19: "not only 'set `severity: error` to block'", that as well; the lead's ruling of 2026-12-21:
# the value to set, which states no key at its default)
TO_BLOCK = "severity: error blocks on each"


def switch_level_words(kind, level: Any, threshold: Any) -> str:
    """What a check switched on means for the verdict, as the switches line says it (the designer's answer 4 of
    2026-12-19: "on" does not block by itself, "the sentence should say that plainly, not only 'set `severity: error`
    to block'"; design K1, line C): the level of its findings; at level error, that each finding blocks
    (core_score.decide); at another level, the points of one finding (core_score.SEVERITY_SCORES, the kind's points
    rule by severity), that they do not block alone, at the project's pass threshold how many a file with no other
    finding passes with (core_score.passing_count) or that the score never reaches the threshold, and how to make each
    block (TO_BLOCK). Every number from those tables, none written here. The level's key is not named: the column
    instructions of the table of keys names it where it is not its default (the deviations line; the designer's
    ruling Q9)"""
    from .core_score import passing_count
    head = f"at level {_value(level, LEVEL)}"
    if level == "error":
        return f"{head}: each finding blocks"
    points = SEVERITY_SCORES.get(level) if kind.points == core_findings.BY_SEVERITY else None
    if points is None:
        return head
    count = passing_count(points, threshold)
    if count == 0:
        return f"{head}, {points} points each: one alone reaches the pass threshold"
    head = f"{head}, {points} points each, not blocking alone: "
    if count is None:
        return f"{head}the score never reaches the pass threshold; {TO_BLOCK}"
    return f"{head}a file with no other finding passes with up to {count}; {TO_BLOCK}"


def switch_forms(config: Dict, families: Sequence[str], threshold: Any = None) -> List[tuple]:
    """For each switch of the switches line, (its shared sentence, its sentence stated for the families); with
    threshold, each with what a switch that is on means at that pass threshold (the piece LEVELS_PIECE)"""
    return [tuple(_switch_sentence(config, words, section, key, given, threshold) for given in ((), families))
            for words, section, key in instruction_switches()]


def layers_sentence(layers: List[Dict], limit: int, from_file: bool = True) -> str:
    """The sentence of the instructions on the layers, each list cut at limit entries. from_file False: the layers are
    the built-in default layers (no rules file wrote them: ConfigManager.layers_from_file), the server's own words,
    whose names, patterns and forbidden dependencies are of the kind BUILT_IN, written bare"""
    kind = TEXT if from_file else BUILT_IN
    from .checkers.base import split_patterns
    if not layers:
        return "Layers: none configured, so layer dependencies are not checked."
    clauses = []
    for layer in layers[:limit]:
        forbidden = list(layer.get("forbidden_dependencies") or [])
        packages = list(layer.get("forbidden_packages") or [])
        rules = (([f"depend on {_listed(forbidden, limit, kind)}"] if forbidden else [])
                 + ([f"import {_packages(packages, limit)}"] if packages else []))
        rule = f"must not {' or '.join(rules)}" if rules else "has no forbidden dependencies"
        clauses.append(f"{_value(layer['name'], kind)} ({_listed(split_patterns(layer['pattern']), limit, kind)}) {rule}")
    if len(layers) > limit:
        clauses.append(f"and {len(layers) - limit} more layers")
    return f"Layers: {'; '.join(clauses)}."


def size_sentences(guard) -> tuple:
    """The plain size sentence of a Headrace's instructions and its long form (size_sentence): the limits in effect of
    the primary family's files, its family rules included, read through the functions the check reads
    (config_family.limits_of_family: config_class_methods.sized), so that the class clause is there exactly where its
    check runs, with the number it runs at, and the range is the family's (the lead's ruling 1 after the second look
    at design A); the family named, and the pointer due, where another family the project's checks read
    (config_infer_families.walked_family_languages) has other limits"""
    from .config_family import limits_of_family, with_effect
    from .config_infer_families import walked_family_languages
    from .languages import language_family
    manager, config, primary = guard._config_manager, guard.config, language_family(guard.language)
    limits = limits_of_family(config, guard.language, guard.reach_language, manager)
    others = any(limits_of_family(config, language, guard.reach_language, manager) != with_effect(limits, family)
                 for family, language in walked_family_languages(guard).items() if family != primary)
    return size_sentence(limits, primary, others), size_sentence(limits, primary, others, long=True)


def size_sentence(thresholds: Dict, primary: Optional[str] = None, others: bool = False, long: bool = False) -> str:
    """The sentence of the instructions on the size limits: the project's (the primary family's, thresholds). Where the
    project reads another family whose limits differ (others) it names the primary family (primary) as the one whose
    limits it gives, in every form (the lead's ruling M1 after the independent look at design A: a sentence true of
    one family alone is never sent as the project's). Its long form (long) adds the range above them
    (size.range_percent) where there is one, and with others the pointer to enforcement_status, which gives each
    family's (design A, ruling 12); the long form is the last kind of the fitting's order (mcp_fitting), sent where it
    fits, since a check result's thresholds say the same, and where it is not sent the pointer is due (the designer's
    answer 2 of 2026-12-17: "The clause stays 'where it fits', and a pointer is due whenever it is not sent"). It names no language whose methods per class is off by
    default (the designer's 11f of 2026-12-07: a default, not a deviation; the matrix cell, rules check and the note of
    the result say it): a primary family whose check is off has no class clause"""
    def limit(key: str, unit: str, soft: str = "") -> str:
        text = f"{_value(thresholds[key], NUMBER)} {unit}"
        return f"{text} (soft threshold {_value(thresholds[soft], NUMBER)})" if thresholds.get(soft) is not None else text
    limits = [limit('max_file_lines', 'lines per file', 'warn_file_lines'),
              limit('max_function_lines', 'lines per function', 'warn_function_lines')]
    if thresholds.get("max_class_methods") is not None:
        limits.append(limit('max_class_methods', 'methods per class'))
    percent = thresholds.get("range_percent") or 0
    ranged = f"; up to {_value(percent, NUMBER)} % over a limit is an info finding" if percent and long else ""
    named = others and primary
    pointer = " The limits of another language are given by enforcement_status." if named and long else ""
    whose = f" ({primary})" if named else ""
    return f"Size limits{whose}: {', '.join(limits)}{ranged}.{pointer}"


def family_rules_sentence(manager, project, unreadable) -> Optional[str]:
    """The rules sentence of the instructions when family files are found and no shared rules file is read (the
    designer's Part B 2; the lead's rulings: also when the shared file cannot be read, unreadable naming it): the
    family files, and the built-in defaults wherever they set nothing. None without family files; project None: the
    roots case, whose sentence names the rules only (R8-7)"""
    from .config_files import DEFAULTS_UNDER_FAMILY_FILES, family_files_words
    family = family_files_words(manager)
    if not family:
        return None
    subject = f"Headrace checks {project} with" if project else "The rules are those of"
    if unreadable:
        family += f"), as {unreadable} could not be loaded (headrace rules check tells why"
    else:
        family = "no shared rules file; " + family
    return f"{subject} the family files ({family}); {DEFAULTS_UNDER_FAMILY_FILES}."


def section_lines(config: Dict, languages: Sequence[str], listed: Callable[[Sequence[Any]], str]) -> List[str]:
    """The switches line (the switch of each kind whose row names it for the instructions, core_findings: the
    dangerous calls and the unused imports, each as the shared rules give it; with_pieces states them for
    the project's families, adds what each that is on means and the sentence of new dependency cycles), and the r
    section's line when r is a project language"""
    lines = [" ".join(_switch_sentence(config, words, section, key) for words, section, key in instruction_switches())]
    return lines + (_r_line(config, listed) if "r" in languages else [])


# The size keys of an entry of size.overrides as the instructions write them: (limit key, soft key, unit)
_OVERRIDE_LIMITS = (("max_file_lines", "warn_file_lines", "lines per file"),
                    ("max_function_lines", "warn_function_lines", "lines per function"),
                    ("max_class_methods", None, "methods per class"),
                    ("max_nesting", None, "levels of nesting per function"))  # answer 24


DEFAULT_LAYERS_LINE = ("None of these built-in default layers matches a file of this project, so no layer rule applies; "
                       "run headrace init to write layers for it.")
_WILDCARDS = frozenset("*?[{")
# The directory entries the walks of default_layers_lines may list in all
_LAYER_WALK_ENTRIES = 2_000


def _has_directory(root: str, parts: Sequence[str], gitignore) -> bool:
    """Whether root holds the directory of parts, each name as written (as layer globs match it), that the scan
    enters (source_walk.should_skip_dir with the .gitignore index gitignore)"""
    from .source_walk import should_skip_dir
    parent = root
    for part in parts:
        try:
            if not any(entry.name == part and entry.is_dir(follow_symlinks=False) for entry in os.scandir(parent)):
                return False
        except OSError:
            return False
        if should_skip_dir(parent, part, root, gitignore=gitignore):
            return False
        parent = os.path.join(parent, part)
    return True


def default_layers_lines(manager: ConfigManager, layers: Sequence[Dict], guard) -> List[str]:
    """[DEFAULT_LAYERS_LINE] when the layers are the built-in defaults and no file the scan would take (a file of the
    project's languages that no skipped directory and no .gitignore keeps out) lies in one of them, as the skip note
    of check decides from the scanned files (claims op-06, wo-17); [] otherwise. Built before any scan: the
    directories each pattern starts with are listed, at most _LAYER_WALK_ENTRIES entries in all, and a walk that
    lists more counts as a match"""
    from .checkers.base import split_patterns
    from .detected_languages import BudgetSpent, WalkBudget
    from .source_walk import walk_source_files
    if manager.layers_from_file or not layers:
        return []
    root, budget = os.fspath(guard.project_path), WalkBudget(_LAYER_WALK_ENTRIES)
    extensions = guard._scanner.get_supported_extensions()
    for layer in layers:
        for pattern in split_patterns(layer.get("pattern", "")):
            fixed = []
            for part in pattern.replace("\\", "/").split("/"):
                if not part or set(part) & _WILDCARDS:
                    break
                fixed.append(part)
            if not fixed:
                return []
            if not _has_directory(root, fixed, guard._gitignore):
                continue
            try:
                files = walk_source_files(root, extensions, gitignore=guard._gitignore, start="/".join(fixed),
                                          budget=budget)
            except BudgetSpent:
                return []
            if any(guard.dep_checker.layer_of(rel) != "unknown" for rel in files):
                return []
    return [DEFAULT_LAYERS_LINE]


def size_override_lines(config: Dict, listed: Callable[[Sequence[Any]], str], limit: int,
                        set_aside: Union[int, str, None] = None) -> List[str]:
    """The line after the size limits when size.overrides has entries (design A6 ruling 12): each of the first limit
    entries with the size keys it sets, then the number of the others; none without entries. Under the top-level
    overrides list, its size group's entries, and the line of naming overrides after it (mcp_overrides). listed(items, limit)
    writes values from the rules file on one line (mcp_server._listed). set_aside: the entries written under
    size.overrides that the top-level list sets aside, the fact config_overrides.set_aside_size_overrides gives (a
    count, or a value that is not a list), said in the line's head in the words of the result's note (set_aside_words;
    the designer's 1c of 2026-12-07), and given a line of their own, "Size overrides: none (N entries set aside).",
    where the top-level list holds no size entry (the lead's rulings)"""
    from .config_overrides import set_aside_words
    from .mcp_overrides import naming_override_lines  # the naming group of the top-level list (answer 41)
    aside = set_aside_words(set_aside) if set_aside else ""
    size = config.get("size")
    entries = size.get("overrides") if isinstance(size, dict) else None
    if not isinstance(entries, list) or not entries:
        none = [f"Size overrides: none ({aside})."] if aside else []
        return none + naming_override_lines(config, listed, limit)
    clauses = [f"{listed([entry['pattern']], limit)} ({', '.join(_override_keys(entry)) or 'no size key'})"
               for entry in entries[:limit]]
    if len(entries) > limit:
        clauses.append(f"and {len(entries) - limit} more")
    head = f"first match applies; {aside}" if aside else "first match applies"
    return [f"Size overrides ({head}): {'; '.join(clauses)}.", *naming_override_lines(config, listed, limit)]


def _override_keys(entry: Dict) -> List[str]:
    """The size keys an entry of size.overrides sets, written as the size limits sentence writes them, each value by the
    one rule of the instructions (_value; validated numbers and levels, so the text is theirs)"""
    parts = []
    for key, soft, unit in _OVERRIDE_LIMITS:
        if key in entry:
            parts.append(f"{_value(entry[key], NUMBER)} {unit}"
                         + (f" (soft threshold {_value(entry[soft], NUMBER)})" if soft in entry else ""))
        elif soft in entry:
            parts.append(f"soft threshold {_value(entry[soft], NUMBER)} {unit}")
    severity = entry.get("severity")
    if isinstance(severity, dict):
        parts.append("severity " + ", ".join(f"{_value(kind, LEVEL)} {_value(level, LEVEL)}" for kind, level in severity.items()))
    elif severity is not None:
        parts.append(f"severity {_value(severity, LEVEL)}")
    if "container_severity" in entry:
        parts.append(f"container severity {_value(entry['container_severity'], LEVEL)}")
    if "range_percent" in entry:  # the range above the entry's limits (design A, ruling 4)
        parts.append(f"range {_value(entry['range_percent'], NUMBER)} %")
    return parts


# The pass rule's words before its threshold (with_pieces adds the weights to the line that starts with them)
_PASSES = "A check passes when it has no error-level violation and its risk score is below "


def pass_sentence(threshold: Any) -> str:
    """The pass rule of the instructions"""
    return f"{_PASSES}{_value(threshold, NUMBER)}."


def weights_sentence(config: Dict) -> str:
    """The weights of the risk score as docs/GUIDE.md states them, in the designer's wording A of 2026-12-08 (his answer
    3 (i)), the three weights the score's own (SEVERITY_SCORES) and its cap too (core_findings.SCORE_CAP), with the
    project's duplication.max_score (ruling A9 of 2026-11-20) and size.max_score where it is below 100; the
    instructions add it to the pass line where it fits (mcp_fitting; rework RW1)"""
    caps = {key: _value(value, NUMBER) for key, value in cap_settings(config).items()}  # the cap keys of the table
    weights = ", ".join(f"{severity} {points}" for severity, points in SEVERITY_SCORES.items())
    return f"Risk score: {weights} ({weights_clause(caps)}), cap {core_findings.SCORE_CAP}; score_points: points per type."


def weights_keys(config: Dict) -> frozenset:
    """The cap keys the weights' sentence names a value of (weights_sentence: each capped kind whose cap applies,
    core_findings.cap_applies), the keys that sentence states where it is sent (mcp_deviations)"""
    caps = cap_settings(config)
    return frozenset(key for name, key in core_findings.capped() if core_findings.cap_applies(name, caps.get(key)))


def languages_sentence(config: Dict) -> str:
    """The sentence of the instructions that names the families with rules of their own (languages, in the order of
    the languages), "" without any; the instructions add it, else its shorter form, where it fits (mcp_fitting; ruling L7 of
    rules per language)"""
    from .languages import FAMILY_NAMES, family_label
    families = config.get("languages") or {}
    names = [family_label(family) for family in FAMILY_NAMES if family in families]
    if not names:
        return ""
    listed = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
    return (f"Rules per language ({_family_sources(families)}) apply to the files of {listed}, laid over the rest of "
            "the rules.")


def _family_sources(families: Dict) -> str:
    """Where the family rules of a project come from, as the instructions say it: the languages section, the family
    files, or both (the review of step D2, finding 3)"""
    files = {getattr(rules, "source", None) is not None for rules in families.values()}
    return "languages and family files" if len(files) == 2 else "family files" if True in files else "languages"


# The short form of the sentence naming the families with rules of their own (designer's answer G1)
LANGUAGES_POINTER = "Family rules apply (languages): see thresholds.sources of a checked file."


def languages_pointer(sentence: str) -> str:
    """The short form of the families' sentence, with where their rules come from (LANGUAGES_POINTER)"""
    where = re.match(r"Rules per language \(([^)]*)\)", sentence or "")
    return LANGUAGES_POINTER.replace("(languages)", f"({where.group(1)})") if where else LANGUAGES_POINTER


# The optional pieces with_pieces places, by name (the names the record of what was sent holds: mcp_deviations.Sent)
WEIGHTS_PIECE, FAMILIES_PIECE, CYCLES_PIECE, LEVELS_PIECE = "weights", "families", "cycles", "levels"


class Placed(NamedTuple):
    """The lines with_pieces_placed made, and the optional pieces it placed in them (by name: what the fitting records
    as sent, mcp_deviations.Sent)"""
    lines: List[str]
    pieces: frozenset


def with_pieces_placed(lines: List[str], config: Dict, families: Sequence[str], cycled_families: Sequence[str],
                       weights: bool, form: Optional[int], cycle: Optional[int], switches: Sequence[bool],
                       levels: Any = None) -> Placed:
    """lines (the summary's lines without a piece, the workflow last) with the pieces asked for, each in its one
    place, and the pieces it placed (a piece whose line was left out is not placed): the weights after the pass rule
    (weights); the families' sentence (form 0) or its shorter form (form 1) as a line before the workflow; the sentence
    of new dependency cycles (cycle 0) or its short form (cycle 1) at the end of the switches line; each switch of that
    line stated for the project's families (switches: one flag per switch of switch_forms); and with levels (the
    project's pass threshold) what each switch that is on means for the verdict, after its value (switch_level_words;
    design K1, line C). Which pieces a text holds is the fitting's choice (mcp_fitting), never made here; what was
    placed is reported here, where it is placed, and nowhere else (the lead's work order w81 of 2026-12-19, ruling 2)"""
    passes, head = _PASSES, instruction_switches()[0][0]
    plain = switch_forms(config, families)
    meant = switch_forms(config, families, levels) if levels is not None else plain
    made, placed = [], set()
    for line in lines:
        if weights and line.startswith(passes):
            line = f"{line} {weights_sentence(config)}"
            placed.add(WEIGHTS_PIECE)
        if line.startswith(head):
            if cycle is not None:
                line = f"{line} {cycle_sentence(config, cycled_families, bool(cycle))}"
                placed.add(CYCLES_PIECE)
            for (shared, stated), (shared_meant, stated_meant), on in zip(plain, meant, switches):
                sent, meaning = (stated, stated_meant) if on else (shared, shared_meant)
                line = line.replace(shared, sent, 1)
                if meaning != sent:
                    line = line.replace(sent, meaning, 1)
                    placed.add(LEVELS_PIECE)
        made.append(line)
    sentence = languages_sentence(config)
    if form is not None and sentence and made:
        made[-1:-1] = [(sentence, languages_pointer(sentence))[form]]
        placed.add(FAMILIES_PIECE)
    return Placed(made, frozenset(placed))


def with_pieces(lines: List[str], config: Dict, families: Sequence[str], cycled_families: Sequence[str],
                weights: bool, form: Optional[int], cycle: Optional[int], switches: Sequence[bool],
                levels: Any = None) -> List[str]:
    """The lines of with_pieces_placed"""
    return with_pieces_placed(lines, config, families, cycled_families, weights, form, cycle, switches, levels).lines


# The kinds of value the instructions write: TEXT, a string a rules file can make free text (a name, a pattern, a glob,
# a package, a style, a path the rules name); PATH, the path of a file of the rules that did not come from Headrace
# itself (a rules file named at launch, the files beside it, the directory they are looked for in); NUMBER, a
# validated number (a limit, a threshold, a cap, a percent); LEVEL, a validated level or check kind; SWITCH, a switch
# written as its value (true, false) among the changed settings; BUILT_IN, a text of a built-in default that no rules
# file wrote (the names, patterns and forbidden dependencies of the built-in default layers), the server's own word;
# OWN, the path of a file of the rules found at Headrace's default place, its own fixed name (.headrace/rules.yaml,
# .headrace/rules.<family>.yaml, .headrace/enforcement.json), the server's own word. Whether a path is PATH or OWN was
# decided where the file was found (ConfigManager.rules_named_at_launch, core_rules_file.Unloaded.own) and is asked
# through path_value, never told by looking at the path where it is written
TEXT, PATH, NUMBER, LEVEL, SWITCH, BUILT_IN, OWN = "text", "path", "number", "level", "switch", "built-in", "own name"
# The one place that says, for every kind, whether its values are quoted (the designer's answer 1 of 2026-12-12: "Quote
# every value", so that a value cannot be read as one of the server's own clauses; his answer 5 of 2026-12-18:
# a quote "means 'not Headrace's word'"): free text, a path or a pattern a rules
# file wrote, and a path given at launch, are quoted; Headrace's own fixed names at their default place are not; a validated number, level or switch, which cannot carry a clause, is not (his answer to
# question 1 of 2026-12-17: "(a), bare, with one condition", _holds_no_text); a built-in default is not, the server's
# own word (his answer 1 of 2026-12-17: "Only a value a rules file wrote is quoted. A
# quote then means 'the repository's word' and nothing else", which takes back the lead's ruling of 2026-12-12 that
# quoted a built-in default as the same key from a rules file). Every value of a kind is written through _value with
# its kind (tests/test_instructions_values_quoted.py holds it). A kind not in the table is refused. Never through the
# table: the server's own words and counts (on and off of a switch's sentence, the score's own weights and cap, "and 4
# more", the number of a baseline's findings), which are no values of the rules
QUOTED = {TEXT: True, PATH: True, NUMBER: False, LEVEL: False, SWITCH: False, BUILT_IN: False, OWN: False}


def path_value(path: str, own: bool) -> str:
    """The path of a file of the rules as the instructions write it: by _value, as Headrace's own fixed name (OWN) when
    own (the file was found at its default place), else as a path given by the user (PATH)"""
    return _value(path, OWN if own else PATH)


def _one_line(text: str, most: Optional[int] = None) -> tuple:
    """(text on one line, whether that is the whole of it): each character by visible._plain, a combining mark that would sit
    on a quote or on nothing of the line (at its start, after a blank, after a quote) as a space, a backslash or a
    double combining mark directly before a quote, or at the end where the closing quote follows (visible._before_a_quote), as
    a space, a run of whitespace as one space, none at the ends. A combining mark that belongs to a letter inside the
    value stays. With most, the walk ends as soon as more than most characters of the line are known, and the answer
    is then (those characters, False); nothing of text is left unread before that is known, however long text is, so a
    line of at most most characters is always given whole"""
    made: List[str] = []
    gap = False
    for character in text:
        character = _visible._plain(character)
        if (gap or not made or made[-1] == "'") and unicodedata.category(character).startswith("M"):
            character = " "
        if character == "'" and not gap and made and _visible._before_a_quote(made[-1]):
            made.pop()
            gap = bool(made) and made[-1] != " "
        if character.isspace():
            gap = bool(made)
            continue
        if gap:
            made.append(" ")
            gap = False
        made.append(character)
        if most is not None and len(made) > most:
            return "".join(made), False
    while made and (_visible._before_a_quote(made[-1]) or made[-1] == " "):  # the closing quote follows
        made.pop()
    return "".join(made), True


def _value(value: Any, kind: str = TEXT) -> str:
    """A value from the rules file as the instructions write it: a whole float as an integer (60.0 as 60); on one line
    (_one_line: control and format characters as spaces, runs of whitespace as one space, double quotes as single
    ones); cut with ... after _VALUE_CHARS characters; then quoted (quoted) when QUOTED says so for its kind, or
    when the value is not of the type or closed set of a kind QUOTED leaves bare (_holds_no_text). The
    characters are counted on the value after those transformations and before its quotes, whatever its length as
    written (the designer's answer 1 of 2026-12-12: "Count the 48 characters on the value after your transformations
    (one line, control and format characters as spaces, " as ') and before the surrounding quotes and escapes"):
    nothing is cut before they are made, so what is shown is the whole value or ends in ..., never a part of it
    given as the whole (his "not a silent cut")"""
    if kind not in QUOTED:
        raise ValueError(f"no rule says whether a value of kind {kind!r} is quoted (mcp_sections.QUOTED)")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text, whole = _one_line(str(value), _VALUE_CHARS)
    text = (text or "?") if whole else text[:_VALUE_CHARS - 3].rstrip() + "..."
    return text if not QUOTED[kind] and _holds_no_text(value, kind) else _visible.quoted(text)


def _holds_no_text(value: Any, kind: str) -> bool:
    """Whether value is of the type or the closed set of its kind: a number that is a number, a level that is one of
    the levels of a finding or of the kinds of a size finding a level is given for, a switch that is true or false.
    The ground on which a kind is written without quotes, held where the value is written, whatever checked it before
    (the designer's condition of 2026-12-17: "a closed set or a numeric/boolean type with no path from free text. If
    any field printed bare can still receive an arbitrary string, it is back in the hole, and quoting it is cheap
    again"): any other value given as such a kind is written as a text is, quoted. A built-in default's text is one of
    the texts of the built-in default layers (config_keys.BUILT_IN_LAYERS), a closed set no rules file reaches; an own
    name is one of the fixed names of the files of the rules at Headrace's default place (_own_names)"""
    if kind == OWN:
        return isinstance(value, str) and value in _own_names()
    if kind == BUILT_IN:
        from .config_keys import BUILT_IN_LAYERS
        return isinstance(value, str) and any(value in (layer["name"], layer["pattern"], *layer["forbidden_dependencies"])
                                              for layer in BUILT_IN_LAYERS)
    if kind == NUMBER:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == LEVEL:
        from .checkers.size import SIZE_KINDS
        from .config_keys import LEVELS
        return isinstance(value, str) and value in LEVELS + SIZE_KINDS
    return kind == SWITCH and isinstance(value, str) and value in ("true", "false")


def _own_names() -> frozenset:
    """Headrace's own fixed names of the files of the rules at their default place, project-relative: the rules file
    and the enforcement file (config_loaded_files.LOADED_FILES), each family's file and the family files of the
    directory (config_files.family_path), a closed set no rules file and no launch reaches"""
    from .config_files import family_path
    from .config_loaded_files import LOADED_FILES
    from .core_rules_file import ANY_FAMILY
    from .languages import FAMILY_NAMES
    families = [family_path(family) for family in FAMILY_NAMES]
    return frozenset([row.path for row in LOADED_FILES if row.path] + families + [f".headrace/{ANY_FAMILY}"])


def _listed(items: Sequence[Any], limit: int, kind: str = TEXT) -> str:
    """The first limit items, comma-separated, each by _value, and the number of the others"""
    shown = ", ".join(_value(item, kind) for item in items[:limit])
    rest = len(items) - min(len(items), limit)
    return f"{shown} and {rest} more" if rest else shown


def exemptions_line(exemptions: Sequence[Dict], limit: int) -> List[str]:
    """The exemptions sentence (W19, ruling D9): the patterns exempt from every check, then the patterns exempt from
    some checks, each with its checks (in the order of config_exemptions.EXEMPTIBLE_CHECKS); each list cut after
    limit items with "and N more"; no sentence without exemptions"""
    from .config_exemptions import EXEMPTIBLE_CHECKS
    full = [entry["pattern"] for entry in exemptions if "checks" not in entry]
    partial = [f"{_value(entry['pattern'])} ({', '.join(c for c in EXEMPTIBLE_CHECKS if c in entry['checks'])})"
               for entry in exemptions if "checks" in entry]
    if not full and not partial:
        return []
    rest = len(partial) - min(len(partial), limit)
    named = ", ".join(partial[:limit]) + (f" and {rest} more" if rest else "")
    head = "(each with a reason in the rules file):"
    if not partial:
        return [f"Exempt from every check {head} {_listed(full, limit)}."]
    if not full:
        return [f"Exempt from the checks named {head} {named}."]
    return [f"Exempt from every check {head} {_listed(full, limit)}; from the checks named: {named}."]


def _packages(items: Sequence[Any], limit: int) -> str:
    return f"the {noun_for(len(items), 'package')} {_listed(items, limit)}"




def with_rules_note(tool_name: str, guard: Any, result: Any) -> Any:
    """result with the note when tool_name is one of NOTED_TOOLS, result is an answer object (not an error) and the
    guard's rules file or enforcement file changed after it was read; otherwise result itself"""
    if tool_name not in NOTED_TOOLS or not isinstance(result, dict) or "error" in result:
        return result
    manager = getattr(guard, "_config_manager", None)
    note = rules_files_note(manager) if isinstance(manager, ConfigManager) else None
    return result if note is None else {**result, RULES_NOTE: note}
