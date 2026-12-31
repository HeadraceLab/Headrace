"""
Config lint - the findings of rules check: the lint of the rules file and the enforcement layer configuration
(lint_rules, rules_problems), shared by the command line (cli_rules prints them) and the MCP tools

Moved out of cli_rules.py, which re-exports every name, so that both may depend on it (the engine layer).
"""

import contextlib
import os
from pathlib import Path
from typing import List, Optional

from headrace.checkers.base import glob_match, ignore_pattern_matches, path_in_scope
from headrace.config_keys import ENFORCEMENT_FILE, LINTED_SECTIONS, children
from headrace.config_lint_globs import glob_names_nothing  # a glob that names nothing: config_lint_globs says it
from headrace.config_own_keys import unknown_key  # the one answer to "is this key unknown?" (x- and . are the project's)
from headrace.source_walk import walk_source_files

from .config_lint_problems import PROBLEM_LEVELS, R_UNKNOWN_KEY_TAIL  # noqa: F401  (R_UNKNOWN_KEY_TAIL re-exported)
from .config_lint_layers import (_lint_layers, RESERVED_LAYER_NAME, COMMA_IN_LIST_ITEM,  # noqa: F401  (moved there)
                                 GITIGNORE_EXEMPTION_HINT, lint_allowances)
from .config_lint_problems import RULES_YAML, ENFORCEMENT_JSON


# ---------- rules check: lint the rules file and the enforcement layer configuration ----------

# The keys the rules file reads, from the table of keys (config_keys): at the top level, in each mapping section
# whose keys rules check names (CONFIG sections 3 to 6 and 11 to 15), in the duplication.content block (CONFIG
# section 5), and in an entry of layers and of forbidden_patterns.custom (CONFIG sections 2 and 11)
RULES_TOP_LEVEL_KEYS = children("")


def _rules_section_keys() -> dict:
    """The keys each mapping section of the rules file reads (CONFIG sections 3 to 6 and 11 to 15)"""
    return {name: children(name) for name in LINTED_SECTIONS}


CONTENT_KEYS = children("duplication.content")
LAYER_ENTRY_KEYS = children("layers[]")
CUSTOM_PATTERN_KEYS = children("forbidden_patterns.custom[]")

ENFORCEMENT_TOP_LEVEL_KEYS = children("", ENFORCEMENT_FILE)  # the keys of enforcement.json (the table)


@contextlib.contextmanager
def _captured_warnings():
    """Collect the warnings the headrace logger emits in this thread while the configuration is read, instead of
    printing them: the lint reports each one itself. Per call (config_lint_problems.thread_capture): a lint running in
    another thread, or any other thread's logging, neither reaches this list nor is swallowed by it"""
    from headrace.config_lint_problems import thread_capture
    with thread_capture() as messages:
        yield messages


def _shown_path(path, root: Path) -> str:
    """A path as the lint shows it: config_files.shown_as_given, which a note of a result shares (config_not_read)"""
    from .config_files import shown_as_given
    return shown_as_given(path, root)


def _read_mapping(path, parse, files=None) -> Optional[dict]:
    """The top-level mapping of a configuration file, or None when it cannot be read or is not a mapping (the
    loader has already reported why); files: the rules files of the configuration (ConfigManager.files_in_use), asked
    by the one reader whether path is the file a person named (config_loaded_files.read_config_text)"""
    from headrace.config import read_config_text
    try:
        data = parse(read_config_text(path, files))
    except Exception:  # the loader reports read and parse failures
        return None
    return data if isinstance(data, dict) else None


def _parse_yaml(text: str):
    from headrace.config import RulesYamlLoader
    from .yaml_reading import load_yaml
    return load_yaml(text, RulesYamlLoader)


def _lint_top_level(raw: dict, shown: str, known, add) -> None:
    """Top-level keys the loaders do not read have no effect (often a typo)"""
    for key in raw:
        if not unknown_key(key, known):
            continue
        hint = ""
        if key == "safe_write" and known is RULES_TOP_LEVEL_KEYS:
            hint = f" (safe_write is read from {ENFORCEMENT_JSON})"
        add("warning", f"unknown top-level key '{key}' in {shown} has no effect{hint}")


def _lint_section_keys(raw: dict, shown: str, add, prefix: str = "") -> None:
    """Keys inside naming, size, duplication, test_presence, unused_imports and forbidden_patterns that the section
    does not read, and keys of an entry of layers or forbidden_patterns.custom that the entry does not read, have no
    effect. An entry is named by its name (layers) or id (custom), or by its position when it has none. prefix names
    the level before each section (languages.<family>. for family rules, config_lint_languages)."""
    for section, known in _rules_section_keys().items():
        values = raw.get(section)
        if not isinstance(values, dict):
            continue
        for key in values:
            if unknown_key(key, known):
                add("warning", f"unknown key '{key}' in the {prefix}{section} section of {shown} has no effect")
    duplication = raw.get("duplication")
    content = duplication.get("content") if isinstance(duplication, dict) else None
    for key in content if isinstance(content, dict) else ():
        if unknown_key(key, CONTENT_KEYS):
            add("warning", f"unknown key '{key}' in the duplication.content section of {shown} has no effect")
    patterns = raw.get("forbidden_patterns")
    entries = (("layer", "name", raw.get("layers"), LAYER_ENTRY_KEYS),
               (f"{prefix}forbidden_patterns.custom item", "id",
                patterns.get("custom") if isinstance(patterns, dict) else None, CUSTOM_PATTERN_KEYS))
    for label, name_key, items, known in entries:
        for index, item in enumerate(items if isinstance(items, list) else [], 1):
            if not isinstance(item, dict):
                continue
            name = item.get(name_key)
            where = f"{label} '{name}'" if isinstance(name, str) and name.strip() else f"{label} {index}"
            for key in item:
                if unknown_key(key, known):
                    add("warning", f"unknown key '{key}' in {where} of {shown} has no effect")


# The info rules check gives when scan.gitignore is false
GITIGNORE_OFF_INFO = "scan.gitignore is false: the files the .gitignore files ignore are scanned and checked"


def _lint_scope(scope: Optional[List[str]], every_file: List[str], files: List[str], exemptions: List[dict],
                add, dropped: Optional[List[str]] = None, artifacts: List[str] = (), root: Optional[Path] = None) -> None:
    """A scope should match some scanned source file (files: the files the scan collects in scope, out of every_file),
    and each exemption some scanned file; otherwise the setting has no effect. A scope list item or an exemption
    pattern is one glob and is not split on commas, so one that contains a comma and matches no file (in scope or
    not) is named too: most likely a list that was meant to be split (an item that matches files holds a literal comma
    of a path). An exemption that matches none of them but a file the .gitignore files left out (dropped) says
    so (GITIGNORE_EXEMPTION_HINT). An exemption that matches an artifact of the r section in scope (artifacts) is in
    effect as well, since the artifact findings honour it."""
    from headrace.config import exemption_reason
    from headrace.config_lint_scope import lint_scope_items  # the scope items, and the ! entries (answer 36)
    lint_scope_items(scope, every_file, files, add, (COMMA_IN_LIST_ITEM, GITIGNORE_EXEMPTION_HINT), dropped, root)
    for exemption in exemptions:
        matched = any(exemption_reason([exemption], path) is not None for path in list(files) + list(artifacts))
        if "," in exemption["pattern"] and not any(exemption_reason([exemption], path) is not None
                                                   for path in every_file):
            add("warning", f"exemption '{exemption['pattern']}': {COMMA_IN_LIST_ITEM}")
        if not matched and not glob_names_nothing(exemption["pattern"], root, "exemptions[].pattern"):  # else the one
            hint = GITIGNORE_EXEMPTION_HINT if any(exemption_reason([exemption], path) is not None
                                                   for path in dropped or ()) else ""
            add("warning", f"exemption '{exemption['pattern']}' matches no scanned file{hint}")


def _lint_size_overrides(config: dict, every_file: List[str], files: List[str], dropped: Optional[List[str]],
                         shown: str, add, root=None, writes=lambda position: False) -> None:
    """size.overrides (design A6 rulings 15-17), entry by entry: a key the entry does not read; a pattern with a comma
    that matches no file; a pattern that matches no scanned file in scope (files; with GITIGNORE_EXEMPTION_HINT when
    it matches a file the .gitignore files left out, dropped), or whose files an earlier entry all takes; an entry
    that sets no size key, described as it applies: its files keep the limits of size (ruling D4), but not one that
    writes max_class_methods as written, a null included (writes(position): config_class_methods.size_entry_writes)"""
    from headrace.config_size import OVERRIDE_SIZE_KEYS
    size = config.get("size")
    taken: set = set()
    for position, entry in enumerate((size.get("overrides") or []) if isinstance(size, dict) else []):
        pattern = entry["pattern"]
        _size_override_keys(entry, shown, add)
        if "," in pattern and not any(glob_match(pattern, path) for path in every_file):
            add("warning", f"size.overrides '{pattern}': {COMMA_IN_LIST_ITEM}")
        matched = {path for path in files if glob_match(pattern, path)}
        if not matched:
            hint = GITIGNORE_EXEMPTION_HINT if any(glob_match(pattern, path) for path in dropped or ()) else ""
            if not glob_names_nothing(pattern, root, "size.overrides[].pattern"):  # else config_lint_globs says it
                add("warning", f"size.overrides '{pattern}' matches no scanned file{hint}")
        elif matched <= taken:
            add("warning", f"size.overrides '{pattern}': every file it matches is matched by an earlier override, so "
                           "it has no effect")
        taken |= matched
        if not any(key in entry for key in OVERRIDE_SIZE_KEYS) and not writes(position):
            add("warning", f"size.overrides '{pattern}' sets no size key: the files it matches keep the limits of size, "
                           "and no later entry applies to them")  # read as before, said as it applies (ruling D4)


def _size_override_keys(entry: dict, shown: str, add) -> None:
    """A key of an entry of size.overrides that the entry does not read"""
    from headrace.config_size import OVERRIDE_ENTRY_KEYS
    for key in entry:
        if unknown_key(key, OVERRIDE_ENTRY_KEYS):
            add("warning", f"unknown key '{key}' in size.overrides item '{entry['pattern']}' of {shown} has no effect")


def _lint_ignore_patterns(patterns: List[str], every_file: List[str], files: List[str], add, root=None) -> None:
    """enforcement.ignore_patterns, as exemptions: each item should match some scanned file (files: those in scope),
    and an item is one glob, not split on commas, so one that contains a comma and matches no file (in scope or not)
    is named too. An item matches as at every entry point (see ignore_pattern_matches)."""
    for item in patterns:
        if "," in item and not any(ignore_pattern_matches(item, path) for path in every_file):
            add("warning", f"ignore_patterns '{item}': {COMMA_IN_LIST_ITEM}")
        named_nothing = glob_names_nothing(item, root, "enforcement.ignore_patterns")  # the one warning says it
        if not any(ignore_pattern_matches(item, path) for path in files) and not named_nothing:
            add("warning", f"ignore_patterns '{item}' matches no scanned file")


def _lint_naming_styles(raw: dict, add) -> None:
    """naming.<key>: every member of a style value (camelCase|snake_case) should be a style name the naming check
    knows; an unknown one beside a known one constrains nothing (NamingStyle leaves it out); a value with no known
    style name at all the loader reports, and the default applies (AZL-21)"""
    _lint_style_values(raw.get("naming"), "", add)


def _lint_style_values(values, prefix: str, add, level: str = "warning", section: str = "naming.") -> None:
    """_lint_naming_styles for one naming section (values), its keys named after prefix (languages.<family>. for
    family rules); an entry of overrides gives its own prefix, no section, and the level error (answer 41)"""
    from headrace.checkers.naming import STYLE_CHECKS, style_members
    from headrace.config import NAMING_STYLE_KEYS
    if not isinstance(values, dict):
        return
    for key in NAMING_STYLE_KEYS:
        value = values.get(key)
        if not isinstance(value, str):
            continue
        members = style_members(value)
        if not any(member in STYLE_CHECKS for member in members):
            continue  # no style in it: the loader reports it, and the default applies (AZL-21)
        for member in members:
            if member not in STYLE_CHECKS:
                add(level, f"{prefix}{section}{key}: '{member}' is not a known style and constrains nothing (known "
                               f"styles: {', '.join(STYLE_CHECKS)})")


def _lint_ignore(config: dict, add, prefix: str = "") -> None:
    """naming.ignore, duplication.ignore and duplication.content.ignore: every pattern should be able to match a
    name; and these and forbidden_patterns.ignore_names: a pattern that covers every name is said
    (config_lint_coverage; prefix: as for _lint_section_keys)"""
    from headrace.config_lint_coverage import name_coverage_warnings
    duplication = config.get("duplication")
    content = duplication.get("content") if isinstance(duplication, dict) else None
    patterns = config.get("forbidden_patterns")
    for section, values, key in (("naming", config.get("naming"), "ignore"), ("duplication", duplication, "ignore"),
                                 ("duplication.content", content, "ignore"),
                                 ("forbidden_patterns", patterns, "ignore_names")):
        ignore = values.get(key) if isinstance(values, dict) else None
        if ignore is None:
            continue
        items = [ignore] if isinstance(ignore, str) else [p for p in ignore if isinstance(p, str)]
        if key == "ignore":
            for pattern in items:
                if not pattern.strip():
                    add("warning", f"{prefix}{section}.ignore has an empty pattern, which matches no name")
                elif "/" in pattern:
                    add("warning", f"{prefix}{section}.ignore pattern '{pattern}' contains '/' and never matches a "
                                   "name")
        name_coverage_warnings(f"{section}.{key}", items, add, prefix)


def _lint_override_bases(config: dict, add, prefix: str = "") -> None:
    """naming.override_bases: every pattern should be able to match a base class (design A9, ruling 3; prefix: as for
    _lint_section_keys)"""
    naming = config.get("naming")
    patterns = naming.get("override_bases") if isinstance(naming, dict) else None
    if patterns is None:
        return
    for pattern in [patterns] if isinstance(patterns, str) else [p for p in patterns if isinstance(p, str)]:
        if not pattern.strip():
            add("warning", f"{prefix}naming.override_bases has an empty pattern, which matches no base class")
        elif "/" in pattern:
            add("warning", f"{prefix}naming.override_bases pattern '{pattern}' contains '/' and never matches a base "
                           "class")


def lint_rules(root: Path, config_path: Optional[str] = None, families: bool = False) -> List[dict]:
    """Lint the rules file and the enforcement layer configuration in effect for the project at root (the same files,
    read the same way, as check). Returns the findings in order, each {"level": error|warning|info, "message": ...,
    "file": the project-relative path of the file the problem is in, or None (config_lint_problems)}:
    info names the files in effect; every problem the loaders report (the setting falls back to its default, such as
    size.warn_* not below max_* or an exemptions entry without a reason) is an error unless the loader says a warning
    (its verdict's level: a dropped item of scope, for one), with the rules file named by its project-relative path; layer patterns that match no scanned file, a scope that matches no scanned source
    file, exemptions and enforcement.ignore_patterns items that match no scanned file, scope list items, exemption
    patterns, items of layer pattern lists and ignore_patterns items that contain a comma and match no file, unknown
    keys (top-level, within a section, or within a layer or custom pattern entry) and enforcement sections that have
    no effect are warnings; a layer that lies outside scope is an info; families: config_lint_families' view follows."""
    from headrace.config import ConfigManager, enforcement_config_path
    from headrace.gitignore import GitignoreIndex
    from headrace.config_reach import scanning_reach
    from headrace.config_scope import project_scanning
    from headrace.config_lint_problems import FindingList, verdict_findings
    root = Path(root)
    add = FindingList()  # each finding with the file of its problem (config_lint_problems; None: no single file)
    # The scan section is read first (it decides which files detection sees); detection and its walks run outside
    # the capture, so a .gitignore cap is reported once, from limits_reached, never as a rules-file error. The capture
    # keeps the loader's lines off the terminal; rules check reads the loader's verdicts (config_not_read.Verdict), never
    # the lines' text (work order K11, field F1)
    with _captured_warnings():
        manager = ConfigManager(root, config_path)
        gitignore_on = manager.get_scan_config()["gitignore"]
        manager.get_languages()  # the language key, read as check reads it
    index = GitignoreIndex(root) if gitignore_on else None
    scanning = project_scanning(root, manager, index)  # the languages as check reads them
    with _captured_warnings():
        manager.language = scanning.language
        manager.languages = scanning.languages
        manager.gitignore = index
        # the shared rules' reach (answer 7 of 2026-11-28)
        reach = scanning_reach(scanning)
        manager.reach_language = reach
        scanning.reach_language = reach
        config = manager.config
        enforcement_path = enforcement_config_path(root)
        enforcement_section = manager.get_enforcement_config()
        from headrace.config_lint_enforcement import read_rules_and_safe_write
        read_rules_and_safe_write(manager, enforcement_path)  # every rule and safe_write, as the layer reads them
        ignore_patterns = manager.get_ignore_patterns()
    scope = manager.get_scope()
    project_rules = root / RULES_YAML
    # The files in effect, the problems the loaders reported, the unknown keys, then the matches on the scanned files
    _lint_files_in_effect(manager.loaded_from, root, project_rules, config_path, enforcement_path, enforcement_section,
                          gitignore_on, add, manager)
    add.findings.extend(verdict_findings(manager))  # every verdict of the loader, its level and file its own
    if manager.custom_patterns_line is not None:  # true of every project with a custom pattern in use: an info
        add("info", manager.custom_patterns_line)
    add.file = _shown_path(manager.loaded_from or project_rules, root)  # the shared rules' findings: the rules file
    _lint_unknown_keys(manager, root, project_rules, enforcement_path, add)
    files = _lint_matches(root, scanning, index, scope, manager, config, ignore_patterns, add, enforcement_path)
    add.file = None
    from headrace.config_lint_families import project_view  # the view per family (D3): with family rules, or asked for
    project_view(root, scanning, index, scope, manager, add, families, files)  # on the same walk
    return add.findings


def _lint_files_in_effect(loaded, root: Path, project_rules: Path, config_path: Optional[str], enforcement_path,
                          enforcement_section, gitignore_on: bool, add, manager=None) -> None:
    """lint_rules' infos: the rules files and the enforcement configuration in effect, .gitignore when it is off,
    the layer check when the rules in effect (manager.config) configure no layers, and a schema copy that differs"""
    from headrace.config_files import DEFAULTS_UNDER_FAMILY_FILES, family_files_words, no_shared_file_words
    from headrace.config_loaded_files import present  # a file that cannot be told to be there is there (invariant C)
    if loaded:
        add("info", f"rules file: {_shown_path(loaded, root)}")
    elif present(project_rules) or (config_path and present(config_path)):  # it cannot be read (or told): the
        family = family_files_words(manager)  # family files are read all the same (the lead's ruling on Part B 2)
        add("info", f"{family}; {DEFAULTS_UNDER_FAMILY_FILES}" if family else "the built-in default rules apply")
    else:  # with family files and no shared file, they are named (R3-11), their rules over the defaults (Part B 2)
        named = no_shared_file_words(manager)
        add("info", (f"{named}; {DEFAULTS_UNDER_FAMILY_FILES}" if named else
                     "no rules file, the built-in default rules apply") + " (headrace init creates one)")
    from headrace.config_lint_languages import family_files_in_effect
    family_files_in_effect(manager, add, lambda path: _shown_path(path, root))
    if enforcement_path is None or (enforcement_path.name != "enforcement.json" and not enforcement_section):
        add("info", "no enforcement configuration, the built-in enforcement rules apply")
    elif enforcement_path.name == "enforcement.json":
        add("info", f"enforcement configuration: {ENFORCEMENT_JSON}")
    else:
        add("info", f"enforcement configuration: the enforcement section of {RULES_YAML}")
    if not gitignore_on:
        add("info", GITIGNORE_OFF_INFO)
    if manager is not None and not manager.config.get("layers"):
        add("info", LAYERS_OFF_INFO)
    if manager is not None:  # each language of the seven read whose methods per class is off, in the note's words
        from headrace.core_class_methods import off_titles
        from headrace.skip_notes import CLASS_METHODS_OFF_LANGUAGE
        for title in off_titles(manager, manager.languages or ()):
            add("info", CLASS_METHODS_OFF_LANGUAGE.format(title=title))
    from headrace.config_lint_schema_copies import lint_schema_copies  # the project's copies of the schemas (Q7 d)
    lint_schema_copies(root, add, manager.files_in_use if manager is not None else None)


# The info of rules check when the rules in effect configure no layers (decision D4 of 2026-11-12; exit code unchanged)
LAYERS_OFF_INFO = "the layer dependency check is off because no layers are configured"

def _lint_unknown_keys(manager, root: Path, project_rules: Path, enforcement_path, add) -> None:
    """lint_rules' warnings on the keys of the rules files and of enforcement.json, and on an enforcement section that
    has no effect (_lint_keys), then on the globs and the second opinion's command"""
    from headrace.config_lint_problems import bound
    raw = _lint_keys(manager, root, project_rules, enforcement_path, add, refused_too=True)
    from headrace.config_lint_globs import lint_globs  # every glob key: a glob that names nothing (the lead, 12-01)
    lint_globs(raw or {}, manager.get_ignore_patterns(), root, add,
               bound(add, _shown_path(enforcement_path, root)) if enforcement_path is not None else add)
    from headrace.config_lint_second_opinion import lint_second_opinion
    lint_second_opinion(manager.config, add, root, raw)  # the command the rules name, never run here (answer 40)


# The beginnings of rules check's finding of an unknown key (the one class unknown_key_notes keeps)
UNKNOWN_KEY_FINDINGS = ("unknown key '", "unknown top-level key '")


def unknown_key_notes(manager) -> None:
    """The unknown keys (config_own_keys.unknown_key) of the rules files and the enforcement configuration manager
    reads, recorded as its notes (config_not_read.record), one line per key in the words of rules check: rules check's
    own key lints (_lint_keys, and the entry keys of overrides, size.overrides and the layers' allowances) run with an
    add that keeps the findings that begin with UNKNOWN_KEY_FINDINGS (the designer's answer 7 (a) of 2026-12-08; the
    lead's ruling: once per load, called by Headrace's constructor). A family file with no family's name is not read, and
    its keys are not linted: its own note is the existing one. None inside rules_in_memory (no file is in use)"""
    from headrace.config import _RULES_IN_MEMORY, enforcement_config_path
    from headrace.config_lint_layers import allowance_keys
    from headrace.config_lint_overrides import overrides_entry_keys, uses_overrides
    from headrace.config_not_read import record, shared_shown
    if _RULES_IN_MEMORY.get() is not None:
        return
    root = Path(manager.project_path)
    written, shown = _shown_path(manager.loaded_from or RULES_YAML, root), shared_shown(manager)  # outside: no path

    def add(level, message, *file):
        if message.startswith(UNKNOWN_KEY_FINDINGS):  # rules check's words, the shared file named as a note names it
            record(manager, None, message.replace(f" {written} has no effect", f" {shown} has no effect"))
    _lint_keys(manager, root, root / RULES_YAML, enforcement_config_path(root), add,
               manager.as_parsed)  # the files as the load parsed them, not read again
    config = manager.config
    size = config.get("size")
    if not uses_overrides(config) and isinstance(size, dict):
        for entry in size.get("overrides") or ():
            _size_override_keys(entry, shown, add)
    for entry in config.get("overrides") or ():
        overrides_entry_keys(entry, shown, add)
    for layer in config.get("layers") or () if manager.layers_from_file else ():
        for allowance in layer.get("allowed_dependencies") or ():
            allowance_keys(layer, allowance, shown, add)


def _lint_keys(manager, root: Path, project_rules: Path, enforcement_path, add, parsed=None,
               refused_too: bool = False) -> Optional[dict]:
    """The keys of the rules files and of the enforcement configuration in effect, and an enforcement section that has
    no effect; returns the rules file as read (None without one); parsed: the files as already parsed, by their
    absolute path (the load's, ConfigManager.as_parsed), read and parsed here otherwise; refused_too: a rules file
    refused (config_not_read.refuse: it parses, and is refused for one of the REFUSAL_KINDS) is linted as well, so that
    rules check names its other problems in the same run (rules check's own lints)"""
    read = lambda path, parse: (parsed or {}).get(os.path.abspath(path)) or _read_mapping(path, parse, manager.files_in_use)  # noqa: E731
    from headrace.config_lint_problems import bound
    from headrace.config_not_read import refusal_of
    loaded = manager.loaded_from or (manager.unreadable_from if refused_too and manager.unreadable_from
                                     and refusal_of(manager, manager.unreadable_from) else None)
    from headrace.config_renamed import lint_renamed  # the old names read as the new ones, named (answer 32)
    raw = lint_renamed(read(loaded, _parse_yaml), add, _shown_path(loaded, root)) if loaded else None
    if raw is not None:
        shown = _shown_path(loaded, root)
        _lint_top_level(raw, shown, RULES_TOP_LEVEL_KEYS, add)
        _lint_section_keys(raw, shown, add)
        from headrace.config_lint_exemptions import lint_exemption_keys
        lint_exemption_keys(raw, add)
        from headrace.config_lint_overrides import lint_lists
        lint_lists(raw, add, shown)  # which per-path list is read (answer 41)
        _lint_naming_styles(raw, add)
        from headrace.config_lint_languages import lint_languages_section
        lint_languages_section(raw, shown, add, (_lint_section_keys, _lint_style_values), manager.family_files.sources)
        if "enforcement" in raw:
            is_project_file = os.path.abspath(loaded) == os.path.abspath(project_rules)
            if not is_project_file:
                add("warning", f"the enforcement section of {shown} has no effect; enforcement settings are read "
                               f"from {ENFORCEMENT_JSON} or {RULES_YAML}")
            elif enforcement_path is not None and enforcement_path.name == "enforcement.json":
                add("warning", f"the enforcement section of {RULES_YAML} has no effect, "
                               f"because {ENFORCEMENT_JSON} exists")
    from headrace.config_lint_languages import lint_family_file_keys
    lint_family_file_keys(manager.family_files, add, lambda path: _shown_path(path, root),
                          lambda path: lint_renamed(read(path, _parse_yaml),
                                                    bound(add, _shown_path(path, root)), _shown_path(path, root)),
                          (_lint_section_keys, _lint_style_values))
    from headrace.config_lint_enforcement import lint_enforcement_keys  # every level of the source in effect (cfg item 4)
    if enforcement_path is not None:
        shown = _shown_path(enforcement_path, root)
        lint_enforcement_keys(enforcement_path, shown, read, _parse_yaml, _lint_top_level, bound(add, shown))
    return raw


def _lint_matches(root: Path, scanning, index, scope, manager, config, ignore_patterns, add,
                  enforcement_path=None) -> List[str]:
    """lint_rules' findings on the scanned files: the .gitignore caps (in no single file), scope, exemptions,
    ignore_patterns (in the enforcement configuration at enforcement_path), layers, and the ignore section. Returns
    the source files in scope (a copy), which the view per family reads instead of walking the project again"""
    from headrace.config_lint_problems import bound
    # The source files of the project, and those check scans: only the ones in scope
    every_file = walk_source_files(root, scanning.get_supported_extensions(), gitignore=index)
    files = [path for path in every_file if path_in_scope(scope, path)]
    walked = list(files)  # for the view per family, as walked (nothing below can change it)
    dropped = None
    if index is not None:
        listed = set(every_file)
        dropped = [path for path in walk_source_files(root, scanning.get_supported_extensions(), gitignore=None)
                   if path not in listed]
        for text in index.limits_reached():
            add("warning", text, None)
    from headrace.config_lint_exemptions import r_artifacts
    artifacts = [path for path in r_artifacts(root, config, index) if path_in_scope(scope, path)]
    _lint_scope(scope, every_file, files, manager.get_exemptions(), add, dropped, artifacts, root)
    from headrace.config_lint_coverage import lint_exemptions_coverage, lint_ignore_patterns_coverage
    lint_exemptions_coverage(manager.get_exemptions(), files, add)  # what ** and * cover (design K1, line C)
    from headrace.config_python_start import lint_python_start
    lint_python_start(config, manager.python_start_twice, files, add)
    shown = _shown_path(manager.loaded_from or RULES_YAML, root)
    from headrace.config_lint_overrides import lint_overrides, uses_overrides
    if not uses_overrides(config):  # the top-level list is read, size.overrides is not (answer 41, ruling L2)
        from headrace.config_class_methods import size_entry_writes
        _lint_size_overrides(config, every_file, files, dropped, shown, add, root,
                             lambda position: size_entry_writes(manager, position))
    lint_overrides(config, (every_file, files), dropped, shown, scanning, add, _lint_style_values, root)
    ignore_add = bound(add, _shown_path(enforcement_path, root)) if enforcement_path is not None else add
    _lint_ignore_patterns(ignore_patterns, every_file, files, ignore_add, root)
    lint_ignore_patterns_coverage(ignore_patterns, files, ignore_add)
    if manager.layers_from_file and config.get("layers"):
        outside = [path for path in every_file if not path_in_scope(scope, path)]
        _lint_layers(config["layers"], files, outside, scanning.languages, add, root)
        lint_allowances(config["layers"], files, dropped, scanning.languages, add,
                        _shown_path(manager.loaded_from, root))
    _lint_ignore(config, add)
    _lint_override_bases(config, add)
    from headrace.config_lint_nesting import lint_nesting_level
    lint_nesting_level(config, add, {family: _shown_path(path, root) for family, path in  # answer 24
                                     manager.family_files.loaded.items()})
    from headrace.config_lint_languages import lint_family_values
    lint_family_values(config, add, (_lint_ignore, _lint_override_bases), (files, scanning))  # and unused
    from headrace.baseline import lint_baseline
    lint_baseline(root, config, scanning, add, files, manager)  # the baseline (design ruling 10)
    return walked


def rules_problems(root, levels=PROBLEM_LEVELS, config_path: Optional[str] = None) -> List[dict]:
    """The findings of rules check (lint_rules, the list it prints, without its version line) at the given levels, in
    its order: by default its errors and warnings (the designer's answer 11; an info is no problem)"""
    wanted = set(levels)
    return [finding for finding in lint_rules(Path(root), config_path) if finding["level"] in wanted]


def rules_problems_key(guard) -> dict:
    """{"rules_problems": [...]} for enforcement_status when rules check reports an error or a warning for the guard's
    project, else {} (absence means none; the designer's answer 11). The lint runs on each call with objects of its
    own: it reads the configuration and walks the project afresh, and writes nothing onto the guard"""
    config_path = getattr(getattr(guard, "_config_manager", None), "config_path", None)
    problems = rules_problems(guard.project_path, config_path=config_path)
    return {"rules_problems": problems} if problems else {}

