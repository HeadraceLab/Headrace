"""
Config lint families - the view per family of headrace rules check (step D3 of rules per language; design 0.3.3, 2.1,
2.2 and section 6, row "rules check")

For each language family of the project (families_read: a family whose files are checked and that has a source file
in scope), one info line naming the family, what it holds, and the sources each section in effect comes from, and one
info line per per-language key with an effect for the family: its value in effect, the source of that value (the
family's rules, the shared rules, or the built-in defaults, which the view makes visible) and the reach of the shared
value; the keys of duplicate bodies, shared keys, follow the family's other keys of duplication (S0 fact A-30). It is
printed when asked for (rules check --families), for any project, after a line naming where the primary family was
taken from and one naming the layers in effect, their count and names (S0 fact A-35); by default a project with
family rules gets one line per family that has rules instead, and a project without family rules main's output.
"""
import json
from typing import Collection, Dict, List, Optional

from .config_keys import (ALL_REACH, BUILT_IN_RULES, FAMILY_SECTIONS, NAMING_STYLE_KEYS, PRIMARY, UNSET, Follows,
                          family_keys, row)

FAMILY_HEADER = "family {family}{primary}: {sections}"
KEY_LINE = "{family}: {key} = {value} ({source}; reach {reach}: {reached})"
# The line of methods per class for a family of the seven whose check is off: no level writes size.max_class_methods
# for it (config_class_methods.class_methods_limit); the designer's words, answer 11 of 2026-12-08: the built-in value
# of the key table read as the check running at it
CLASS_METHODS_PATH = "size.max_class_methods"
CLASS_METHODS_OFF_LINE = ("{family}: size.max_class_methods = off (the built-in default for this family; set it to "
                          "switch the check on)")
# The methods-per-class state of a family without the check (go, rust, r): the key is not read for it (the designer's
# rulings 4 and 12 of 2026-12-14: the view says each family's state, from the key table's row)
CLASS_METHODS_NONE_LINE = "{family}: size.max_class_methods = no methods-per-class check for this family"
# A key the family's own rules set (ruling 7 and 11 of 2026-12-14): its value governs; beside a size limit the current
# built-in value where it differs (a project holds the values of its init day)
OWN_KEY_LINE = "{family}: {key} = {value} ({source}; the family's own value governs{shadow}{drift})"
DRIFT = "; the family's built-in value is {built_in}"  # the written value differs (the second look's L1)
# Beside it, the shared value the family's own value shadows (the designer's REVISION 5 and the lead's ruling 6 after
# the independent look: the view names the shared value that does not reach the family; a scalar only, as
# shadowed_lines)
SHADOW = "; the shared value {value} from {source} does not reach its files"
SAME_SHADOW = "; the shared value is the same"  # the same value in both places (later third version, section 3, part 2)
TEST_CONVENTIONS = "not set: the built-in test file conventions of the family"


def _shown(value) -> str:
    """A value as the view writes it: a string as it is, true and false, not set for None, a list or mapping as JSON"""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "not set"
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def built_in_value(path: str, language: str):
    """The built-in default of a per-language key for a file of language: the language's naming styles, the level of
    the dependency_cycle finding of its family, the default of the key table otherwise (None where nothing is set)"""
    from .checkers.naming import NamingChecker
    section, key = path.split(".", 1)
    if section == "naming" and key in NAMING_STYLE_KEYS:  # the checker's styles of the language; None: not checked
        return NamingChecker.LANGUAGE_DEFAULTS.get(language, {}).get(key)
    if path == "test_presence.enabled":  # an R file is checked for a test file only when enabled: true is written
        from .language_table import family_row_of_language_or_family
        # the test_presence_default of the language's family row (True outside the table)
        facts = family_row_of_language_or_family(language)
        return facts is None or facts.test_presence_default
    if path == "test_presence.patterns":
        return TEST_CONVENTIONS
    if path == "dependency_cycles.severity":  # the family's cell of the finding's row (core_cycles)
        from .core_cycles import FAMILY_SEVERITY
        from .languages import language_family
        return FAMILY_SEVERITY.get(language_family(language))
    if row(path).family_defaults:  # a size limit: the family's own built-in value (design A)
        from .languages import language_family
        default = row(path).default_for(language_family(language))
    else:
        default = row(path).default
    return None if isinstance(default, (type(UNSET), Follows)) else default  # a mark: nothing is set


def _reached(reach: str, primary: str) -> str:
    """The families a shared value of the reach reaches, as the view words it"""
    from .languages import family_label
    if reach == ALL_REACH:
        return "the shared value reaches every family"
    families = [primary] if reach == PRIMARY else list(dict.fromkeys((primary, "python", "js")))
    names = [family_label(family) for family in families]
    return "the shared value reaches the files of " + (
        names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1])


# The keys of duplicate bodies the view names after the other keys of duplication: the check's switch and severity,
# shared keys (S0 fact A-30; the designer's reply 6, S0 group 3)
CONTENT_VIEW_KEYS = ["duplication.content.enabled", "duplication.content.severity"]


def _in_effect(config: Dict, effective, path: str, language: str, shared: str):
    """The value in effect of a key of the view for a file of language, and its source: a per-language key as
    rules_for_path gives it (effective); a key of duplicate bodies, a shared key, as the shared rules (config) give it,
    its switch following the shared duplication.enabled where it is not written (ruling RW6)"""
    from .config_sources import key_source  # the one source of a value (thresholds.sources and rule_source too)
    section, key = path.split(".", 1)
    source = key_source(config, path, effective.sources, shared)
    if path in CONTENT_VIEW_KEYS:
        duplication = config.get(section) or {}
        content, name = duplication.get("content") or {}, key.split(".", 1)[1]
        if name in content:
            return content[name], source
        if name == "enabled" and "enabled" in duplication:
            return duplication["enabled"], source
        path = "duplication.enabled" if name == "enabled" else path  # the default the switch follows
    elif key in (effective.rules.get(section) or {}):
        return effective.rules[section][key], source
    return built_in_value(path, language), source


def family_view(config: Dict, families: Dict[str, str], primary_language: str, shared: str,
                class_methods_off: Collection[str] = (), class_limits: Optional[Dict[str, int]] = None) -> List[str]:
    """The lines of the view for families (family: its first language, families_read), the project's rules config and
    primary language, and shared, the shared file as rules_source names it; class_methods_off: the families whose
    methods per class is off (CLASS_METHODS_OFF_LINE); class_limits: the limit of methods per class of a family whose
    check runs at a value the normalized rules do not hold (config_class_methods.class_methods_limit, the one answer;
    a wrong value refuses its file, which is in force nowhere, the designer's letter 11 (b) of 2026-12-22)"""
    from .config_family import family_source
    from .config_path_rules import rules_for_path
    from .languages import family_label, language_family
    primary = language_family(primary_language)
    lines = []
    for family, language in families.items():
        effective = rules_for_path(config, None, language, primary_language, shared)
        keys, sections = [], {}
        for section in FAMILY_SECTIONS:
            keys_of = [f"{section}.{key}" for key in family_keys(section)]
            for path in keys_of + CONTENT_VIEW_KEYS * (section == "duplication"):
                if family not in row(path).families:
                    if path == CLASS_METHODS_PATH:
                        keys.append(CLASS_METHODS_NONE_LINE.format(family=family_label(family)))
                    continue
                value, source = _in_effect(config, effective, path, language, shared)
                sections.setdefault(section, set()).add(source)
                if path == CLASS_METHODS_PATH and family in class_methods_off:
                    keys.append(CLASS_METHODS_OFF_LINE.format(family=family_label(family)))
                    continue
                if path == CLASS_METHODS_PATH and value is None:  # the limit the check runs at (design A: no longer
                    value = (class_limits or {}).get(family)      # one built-in for every family)
                if source == family_source(config, family, shared):  # the family's own value (rulings 7, 11)
                    built_in = built_in_value(path, language)
                    drift = DRIFT.format(built_in=_shown(built_in)) if row(path).family_defaults and (
                        built_in is not None and value != built_in) else ""
                    keys.append(OWN_KEY_LINE.format(family=family_label(family), key=path, value=_shown(value),
                                                    source=source, drift=drift,
                                                    shadow=_shadow(config, path, family, primary, shared)))
                    continue
                reach = row(path).reach or ALL_REACH  # a shared key reaches every family
                keys.append(KEY_LINE.format(family=family_label(family), key=path, value=_shown(value), source=source,
                                            reach=reach, reached=_reached(reach, primary)))
        shared_sources = (shared, BUILT_IN_RULES)
        named = "; ".join(f"{section} from " + ", ".join(sorted(found, key=lambda s: (s in shared_sources,
                                                                                    s == BUILT_IN_RULES)))
                          for section, found in sections.items())
        lines.append(FAMILY_HEADER.format(family=family_label(family), primary=" (primary)" if family == primary
                                          else "", sections=named))
        lines.extend(keys)
    return lines


def _shadow(config: Dict, path: str, family: str, primary: str, shared: str) -> str:
    """SHADOW for the key path a family writes itself where the shared section writes a scalar value that would reach
    the family (the reach column), else """""
    from .config_keys import APPEND_EVERY_LEVEL, KEY_PATHS, MERGE_BY_ID, reaches
    section, name = path.split(".", 1)
    values = config.get(section)
    if path not in KEY_PATHS or not isinstance(values, dict) or name not in values:
        return ""
    value = values[name]
    merged = row(path).list_mode in (MERGE_BY_ID, APPEND_EVERY_LEVEL) or isinstance(value, (dict, list))
    if merged or not row(path).reach or not reaches(row(path).reach, family, primary):
        return ""
    own = ((config.get("languages") or {}).get(family) or {}).get(section, {})
    if isinstance(own, dict) and own.get(name) == value:
        return SAME_SHADOW
    return SHADOW.format(value=_shown(value), source=shared)


# The line of rules check, by default, for each family that has rules (R3-15), and the view's line naming where the
# primary family comes from (R3-24)
FAMILY_LINE = "family {family}: rules from {source}; the view: rules check --families"
# The view's line naming the layers in effect, their count and their names, whenever the view prints (S0 fact A-35)
LAYERS_LINE = "layers: {count}{names}, from {source}"
# The info of rules check when the detection fell back to Python (no marker, no language key) and the scan finds source
# files of another family (the designer's answer of 2026-11-28, item 7, "the addition": the fallback is not silent)
FALLBACK_LINE = ("no language marker: the primary language is taken as python; shared naming reaches python files only; "
                 "name the language in `language`")
# Rulings 11 and 12 and the empty repository of the designer's version 2.0 (2026-12-14): a shared value a family's own
# value shadows; no family with written size limits, and whether init found a language (the designer's third
# version, section 9); a family read whose limits nobody wrote
SHADOWED_LINE = ("{key} of the family {family}: its own value {own} governs; the shared value {shared} does not reach "
                 "its files")
# The same value in both places (after a preset, which writes each block and the shared size: the designer's version
# third version, section 3, part 2): no line that implies a difference where there is none
SAME_VALUE_LINE = "{key} of the family {family}: its own value {own} is also the shared value"
# Every source file of the project outside the scope (the designer's answer of the evening, section 3: the silence the scope
# would leave): no file is checked; by whether a size limit is written anywhere in the rules
OUT_OF_SCOPE_LINES = {
    False: ("every source file of the project is outside the scope, so no file is checked; no size limit is written, "
            "so every family is held to the built-in defaults"),
    True: ("every source file of the project is outside the scope, so no file is checked; the size limits written "
           "in the rules apply to the files the scope takes in")}
NO_LANGUAGE_LINE = ("no language was detected (no source file of a project language was found): every family is "
                    "held to the built-in defaults")
READ_WITHOUT_LIMITS_LINE = ("the family {family} is read but has no size limits written: it is held to the built-in "
                            "defaults")
PRIMARY_BASIS = ("primary family {family}: taken from {basis}; a check started with --language or HEADRACE_LANGUAGE may "
                 "take another")


def project_view(root, scanning, index, scope, manager, add, asked: bool = False, files=None) -> None:
    """rules check's lines per family: asked (rules check --families), the full view of any project, its first line
    naming where the primary family was taken from (the language key of the shared file, or the scan), then the
    families the project reads among its source files in scope, each with the lines of family_view; otherwise one line
    per family that has rules (a source, R3-00: config["languages"]), naming the source and the option, and nothing
    for a project without family rules (main's output). All added as infos"""
    from .config_family import family_source, scanned_families
    from .languages import FAMILY_NAMES, family_label, language_family
    fallback_line(root, scanning, index, scope, add, files)
    from .config_lint_detection import lint_detection  # scan.detect_by_files (the designer's answer 31)
    lint_detection(scanning, manager, add, manager.rules_source)
    if not asked:
        families = manager.config.get("languages") or {}
        for family in (family for family in FAMILY_NAMES if family in families):
            add("info", FAMILY_LINE.format(family=family_label(family),
                                           source=family_source(manager.config, family, manager.rules_source)))
        for line in shadowed_lines(manager):
            add("info", line)
        for line in written_limits_lines(root, scanning, index, scope, manager, files):
            add("info", line)
        return
    files = _source_files(root, scanning, index, scope) if files is None else files
    keyed = manager.get_languages() and manager.loaded_from is not None
    from .config_lint_detection import OWN_FILES_BASIS, primary_from_files
    scanned = OWN_FILES_BASIS if primary_from_files(scanning) else "the scan"  # scan.detect_by_files (answer 31)
    add("info", PRIMARY_BASIS.format(family=family_label(language_family(scanning.reach_language)),
                                     basis=f"the language key of {manager.rules_source}" if keyed else scanned))
    layers = [layer["name"] for layer in manager.config.get("layers") or []]
    add("info", LAYERS_LINE.format(count=len(layers), names=f" ({', '.join(layers)})" if layers else "",
                                   source=manager.rules_source if manager.layers_from_file else BUILT_IN_RULES))
    families = scanned_families(files, scanning)
    from .config_class_methods import class_methods_limit  # the one answer of "off" (written nowhere: S1)
    from .core_class_methods import OFF_BY_DEFAULT
    limits = {family: class_methods_limit(manager, None, family, OFF_BY_DEFAULT) for family in families
              if family in OFF_BY_DEFAULT}
    off = [family for family, limit in limits.items() if limit is None]
    for line in family_view(manager.config, families, scanning.reach_language, manager.rules_source, off, limits):
        add("info", line)


def _shared_written(manager) -> Dict:
    """The shared rules as written (the rules file's mapping), {} without one"""
    raw = manager._raw_rules()
    return raw[0] if raw is not None and isinstance(raw[0], dict) else {}


def shadowed_lines(manager) -> List[str]:
    """SHADOWED_LINE for every key a family's own rules write while the shared rules write a value that would reach
    the family (the reach column; ruling 11): output only, nothing changes. A value that is a list or a mapping (merged
    with the shared one by its key's mode, or kind by kind) is not named: a scalar value shadows the shared one"""
    from .config_keys import KEY_PATHS, MERGE_BY_ID, APPEND_EVERY_LEVEL, reaches
    from .languages import FAMILY_NAMES, family_label, language_family
    shared, families = _shared_written(manager), manager.config.get("languages") or {}
    primary = language_family(manager.reach_language or manager.language)
    lines = []
    for family in (family for family in FAMILY_NAMES if family in families):
        for section, values in (families[family] or {}).items():
            if not isinstance(values, dict) or not isinstance(shared.get(section), dict):
                continue
            for key, own in values.items():
                path = f"{section}.{key}"
                merged = row(path).list_mode in (MERGE_BY_ID, APPEND_EVERY_LEVEL) or isinstance(
                    own, (dict, list)) if path in KEY_PATHS else True  # a value as a whole: a scalar shadows
                if key in shared[section] and path in KEY_PATHS and not merged and row(path).reach and reaches(
                        row(path).reach, family, primary):
                    line = SHADOWED_LINE if own != shared[section][key] else SAME_VALUE_LINE  # his later third version, section 3, part 2
                    lines.append(line.format(key=path, family=family_label(family), own=_shown(own),
                                             shared=_shown(shared[section][key])))
    return lines


def written_limits_lines(root, scanning, index, scope, manager, files=None) -> List[str]:
    """Which case of the size limits the project is, said by rules check so that it survives a save that drops the
    rules file's comments (the designer's later third version, section 3, parts 3 and 4): where no source file of a project
    language is found and no limit is written, NO_LANGUAGE_LINE (init found no language); where some family's rules
    write a limit, the fallback sentence of the block's comment (config_size_block.FALLBACK) and
    READ_WITHOUT_LIMITS_LINE for each family the checks read whose limits no level writes; nothing where the shared
    size writes a limit (it reaches every family without its own) or for a project without either"""
    from .config_family import scanned_families
    from .config_size_block import FALLBACK, LIMIT_KEYS, writes_a_limit
    from .languages import family_label
    if manager.loaded_from is None:
        return []
    families = manager.config.get("languages") or {}
    shared = manager.config.get("size") or {}
    own = {family for family, rules in families.items()
           if any(key in ((rules or {}).get("size") or {}) for key in LIMIT_KEYS)}
    written = writes_a_limit(manager.config)  # the one answer of whether limits are written (fourth look, L2)
    files = _source_files(root, scanning, index, scope) if files is None else files
    every = files or _source_files(root, scanning, index, None)  # every source file, scope left aside (second look, M3)
    if every and not files:  # the project's source files are all outside the scope (the designer's answer of the evening, section 3)
        return [OUT_OF_SCOPE_LINES[written]]
    if any(key in shared for key in LIMIT_KEYS):
        return []
    if not own:
        return [] if every or written else [NO_LANGUAGE_LINE]
    return [f"{FALLBACK[0].upper()}{FALLBACK[1:]}"] + [READ_WITHOUT_LIMITS_LINE.format(family=family_label(family))
                                                       for family in scanned_families(files, scanning)
                                                       if family not in own]


def _source_files(root, scanning, index, scope) -> list:
    """The source files in scope that the scan reads (lint_rules hands over the walk of its matches instead)"""
    from .checkers.base import path_in_scope
    from .source_walk import walk_source_files
    return [path for path in walk_source_files(root, scanning.get_supported_extensions(), gitignore=index)
            if path_in_scope(scope, path)]


def fallback_line(root, scanning, index, scope, add, files=None) -> None:
    """FALLBACK_LINE as an info, once, for a project whose primary is the detection's fallback to Python
    (the detection's fallback flag: no root marker, nothing named; the fact the ruling Q35 reads) with the reach on Python, when
    the source files in scope that the scan reads hold a file of another family; nothing for any other project"""
    from .config_family import scanned_families
    from .languages import language_family
    if not getattr(scanning.detected, "fallback", False) or language_family(scanning.reach_language) != "python":
        return
    files = _source_files(root, scanning, index, scope) if files is None else files
    if any(family != "python" for family in scanned_families(files, scanning)):
        add("info", FALLBACK_LINE)
