"""
Config lint languages - the rules check of the family rules of the rules file (languages; rulings L3a to L3c of step
D1 of rules per language and RW3 of its rework)

The sections inside languages.<family> are linted by the code that lints the shared sections (config_lint: the keys
of a section and of a forbidden_patterns.custom entry, a style name that is no style, an ignore or override_bases
pattern that can match nothing), each finding with languages.<family>. before the section. Besides, an unknown key
of a family is a warning, and so is a key the table says has no effect for the family's files; family rules of a
family no scanned source file belongs to are an info (unused). Problems the loader reports (a value of the wrong
kind, a shared-only key, a reserved or unknown family name) are errors, as for the shared file. config_lint.lint_rules
calls this module.
"""

from headrace.config_keys import FAMILY_SECTIONS, SUPPRESSING_LISTS, children, family_keys, row
from headrace.config_form import appended
from headrace.config_lists import dropped_entries
from headrace.config_own_keys import unknown_key
from headrace.languages import FAMILY_NAMES, family_label, language_family, languages_text


def family_files_in_effect(manager, add, shown) -> None:
    """lint_rules' infos naming each family file in use (read), after the shared file's; shown(path) names a path as
    the lint shows it (step D2 of rules per language)"""
    record = manager.family_files if manager is not None else None
    for family, path in (record.loaded.items() if record is not None else ()):
        add("info", f"rules file of the family {family_label(family)}: {shown(path)}")


def lint_family_file_keys(record, add, shown, read, lints) -> None:
    """The warnings on the keys of each family file read, as for the languages section: an unknown top-level key, a
    section or key without effect for the family, the keys of a section and the style values; read(path) is the
    file's mapping (None: the loader has reported why); each finding's file is the family file"""
    from headrace.config_lint_problems import bound
    for family, path in record.loaded.items():
        raw = read(path)
        if isinstance(raw, dict):
            _lint_family(shown(path), family, raw, shown(path), bound(add, shown(path)), lints)


def lint_languages_section(raw: dict, shown: str, add, lints, replaced=()) -> None:
    """The warnings on the keys of the languages section of the rules file as read (raw); shown names the file;
    lints is (lint_section_keys, lint_style_values) of config_lint; replaced: the families whose family file is a
    source, whose entry is not linted when it is a source too (it is not read; the conflict says so, R3-13)"""
    from headrace.config_family_levels import is_source
    section = raw.get("languages")
    if not isinstance(section, dict):
        return
    for name, rules in section.items():
        if name not in FAMILY_NAMES:  # a reserved or unknown name: an error the loader reports
            continue
        if name in replaced and is_source(name, rules):
            continue
        if isinstance(rules, dict):
            _lint_family(f"languages.{name}", name, rules, shown, add, lints)


def _lint_family(where: str, family: str, rules: dict, shown: str, add, lints) -> None:
    """The keys of one family's rules: where is languages.<family> for the section, the family file's path for a
    family file (whose keys lie at its top level)"""
    lint_section_keys, lint_style_values = lints
    in_file = where == shown
    lead, section_lead = (f"{where}: ", "") if in_file else (f"{where}.", f"{where}.")
    sections = {}
    for key, values in rules.items():
        if unknown_key(key, children("")):
            add("warning", f"unknown top-level key '{key}' in {shown} has no effect" if in_file
                else f"unknown key '{key}' in {where} of {shown} has no effect")
        elif key == "r" and family != "r":  # not read: the loader reports it as an error (RR4)
            continue
        elif key in FAMILY_SECTIONS and family not in row(key).families and values is not None:
            add("warning", f"{lead}{key} {_no_effect(family)}")  # not read at all, of any type (R3-02)
        elif key in FAMILY_SECTIONS and isinstance(values, dict):
            # The keys family rules may hold and the unknown ones (the loader reports the shared-only keys)
            sections[key] = {name: value for name, value in values.items()
                             if name in family_keys(key) or name not in children(key)}
            for name in sections[key]:
                if name in children(key) and family not in row(f"{key}.{name}").families:
                    add("warning", f"{lead}{key}.{name} {_no_effect(family)}")
    lint_section_keys(sections, shown, add, section_lead)
    lint_style_values(sections.get("naming"), lead, add)


def lint_family_values(config: dict, add, lints, scanned) -> None:
    """The warnings on the values of each family's normalized rules (config["languages"]) that the shared sections
    draw as well; lints is (lint_ignore, lint_override_bases) of config_lint. scanned is (the project's source files,
    the scanning): family rules of a family none of them belongs to are an info, unused (design 0.3, section 4).
    A finding on a family file's rules has that file as its file"""
    from headrace.config_family import family_key_lead, family_subject
    families = config.get("languages") or {}
    for family, rules in families.items():
        lead = family_key_lead(config, family)  # languages.<family>. or "<family file>: " (ruling F6)
        family_add = _family_add(config, family, add)
        for lint in lints:  # the entries of an append form are linted as a list
            lint(_appended_as_lists(rules), family_add, lead)
        for path in SUPPRESSING_LISTS:
            section, name = path.split(".")
            dropped = dropped_entries((config.get(section) or {}).get(name), (rules.get(section) or {}).get(name))
            if dropped:
                from headrace.visible import shown_value  # class E: a value as written, one escape where printed
                family_add("warning", f"{lead}{path} replaces the shared list and drops "
                                      f"{', '.join(shown_value(item) for item in dropped)} for the family "
                                      f"{family_label(family)} (write {{append: [...]}} to keep the shared entries)")
    files, scanning = scanned
    from headrace.config_family import scanned_families
    found = scanned_families(files, scanning)
    _lint_overrides_per_family(config, scanning, add, lambda: found)
    checked = {"python", "js"} | {language_family(name) for name in scanning.languages}
    for family in (family for family in FAMILY_NAMES if family in families and family not in found):
        if family not in checked:  # its files get no checks in this project, on disk or not (answer C8)
            _family_add(config, family, add)("info", f"{family_subject(config, family)}: the files of the family "
                        f"{family_label(family)} are not checked in this "
                        "project (it is neither Python nor JavaScript/TypeScript, nor one of the project languages, "
                        f"{languages_text(scanning.languages)}), its rules are unused")
        else:
            _family_add(config, family, add)("info", f"{family_subject(config, family)}: no scanned source file "
                        "belongs to the family "
                        f"{family_label(family)}, its rules are unused")


def _lint_overrides_per_family(config: dict, scanning, add, read) -> None:
    """The three pairs of a soft threshold against a limit of another level, one rule (design 0.3, section 2.4; RR3):
    the soft threshold is not used where it does not lie below the limit it meets, the rest applies, and each is a
    warning per family: an entry's against the family's limit, the shared one against a family's lower limit, a
    family's own against an entry's lower limit. One that fits no level is dropped at load (config_size), an error;
    so is a shared one that lies below the limit of none of the project's families it reaches, or is no positive
    integer (config_family.judge_shared_soft, in main's words with main's "rules file <path>: "). The shared one is
    warned for a family in the words of every result's note, for a family whose files the check reads (read: those
    families; config_family.soft_unused_for_families, the lead's ruling 4 after the third look); every limit is the
    one the check reads (config_family.limits_of_family)"""
    from headrace.config_family import (family_key_lead, family_rules, judged_sets_lines, limits_of_family,
                                        soft_unused_for_families)
    from headrace.config_keys import SIZE_SOFT_KEYS
    from headrace.config_overrides import entry_item
    shared = config.get("size") or {}
    entries = list(enumerate(shared.get("overrides") or [], 1))
    for message in soft_unused_for_families(config, scanning.reach_language, read):
        add("warning", message)
    for message in judged_sets_lines(config, scanning.languages, read):
        add("info", message)
    scanned = read()  # the families whose files the check reads (the lead's ruling 6 after the fourth look)
    for family in (family for family in FAMILY_NAMES if family in scanned):
        language = scanned[family]
        limits, own = limits_of_family(config, language, scanning.reach_language), family_rules(
            config, language).get("size") or {}
        shown = family_label(family)
        for soft, limit_key in SIZE_SOFT_KEYS:
            limit = limits[limit_key]  # the family's limit in effect, as the check reads it
            for index, entry in entries:
                where = entry_item(entry["pattern"], index)  # of size.overrides or of overrides
                if soft in entry and entry[soft] >= entry.get(limit_key, limit):
                    add("warning", f"{where}: {soft} ({entry[soft]}) is not below {limit_key} "
                                   f"({entry.get(limit_key, limit)}) for the family {shown}, so it is ignored for "
                                   "that family's files")
                elif soft in own and soft not in entry and limit_key in entry and own[soft] >= entry[limit_key]:
                    _family_add(config, family, add)("warning", f"{family_key_lead(config, family)}size.{soft} "
                                   f"({own[soft]}) is not below "
                                   f"{limit_key} ({entry[limit_key]}) of {where}, so it is ignored for that family's "
                                   "files under it")


def _family_add(config: dict, family: str, add):
    """add for a finding on a family's rules: its file the family file when they come from one (family_subject), else
    the file of the phase (the rules file)"""
    from headrace.config_lint_problems import bound
    source = getattr((config.get("languages") or {}).get(family), "source", None)
    return bound(add, source) if source is not None else add


def _appended_as_lists(rules: dict) -> dict:
    """Family rules with each append form ({append: [...]}) as its list of entries"""
    return {section: {name: value if appended(value) is None else appended(value)
                      for name, value in values.items()} if isinstance(values, dict) else values
            for section, values in rules.items()}


def _no_effect(family: str) -> str:
    return f"has no effect for the files of the family {family_label(family)}"
