"""
Config fallback - what RuleUI shows and starts from where no rules file exists: the rules in effect for the project,
found as a check without a rules file finds them (the lead's rulings of 2026-11-29 on designer10-fallback)

The naming is the defaults of the language the shared rules reach (config_reach.reach_language, with the project's
.gitignore index, as the check reads it); the size limits are the built-in ones the checks use.
"""

from typing import Dict, List, Tuple


# The page's note in a project whose first init infers its naming (C++, R): the fallback keeps the language's defaults,
# since the inference reads every file of the language (measured: up to 1.2 s on the reference copies, the lead's
# ruling 2 on designer10-fallback: "else the page says so")
INFERRED_NAMING_NOTE = ("No rules file: the naming shown is the default styles of {language}. A first headrace init "
                        "writes the styles the project's own names use instead; a rules file written from here "
                        "(update_config, apply_template) keeps the styles shown, and init does not infer them again.")
# The page's note where a family file sets values of its own (the lead's ruling 8 on the review of followups-1130)
FAMILY_FILE_NOTE = ("The family file {path} sets values of its own, shown here; update_config, export_config and "
                    "apply_template write the shared rules file .headrace/rules.yaml.")


def reach_of(project_path) -> str:
    """The language the shared rules reach, read as a check without a rules file reads it"""
    from .config_reach import reach_language
    from .detected_languages import detect_languages
    from .gitignore import GitignoreIndex
    index = GitignoreIndex(project_path)
    detected = detect_languages(project_path, gitignore=index)
    return reach_language(project_path, tuple(detected.languages), index, detected.file_counts)


def language_naming(project_path) -> Dict:
    """The naming defaults of the language the shared rules reach (reach_of)"""
    from .checkers.naming import NamingChecker
    return NamingChecker.default_naming(reach_of(project_path))


def fallback_note(project_path) -> str:
    """INFERRED_NAMING_NOTE for a project whose reach's family has its naming inferred by init (the table of
    languages' naming_inferred: C++, R), "" otherwise"""
    from .language_table import family_row_of_language_or_family
    from .languages import LANGUAGE_TITLES
    row = family_row_of_language_or_family(reach_of(project_path))
    return INFERRED_NAMING_NOTE.format(language=LANGUAGE_TITLES[row.name]) if row is not None and row.naming_inferred \
        else ""


def fallback_config(project_path) -> Dict:
    """load_config's answer without a rules file: the naming in effect (language_naming) and no size section, so that
    nothing written from it holds a built-in limit: each family's built-in limits lie under the rules
    (config_keys.size_default; design A; not the template strict's, the lead's ruling 3 on designer10-fallback)"""
    return {"naming": language_naming(project_path)}


def to_write(config: Dict, fallback: bool) -> Dict:
    """The rules a writer of RuleUI starts from (update_config, apply_template, export_config): config, load_config's
    answer, and where it is the fallback (no rules file: fallback) the values in effect as init writes them, without a
    max_class_methods nothing writes (config_class_methods.as_written, rule S2)"""
    from .config_class_methods import as_written
    if fallback:
        size = as_written(dict(config.get("size") or {}), None)
        return {**config, "size": size} if size else {key: value for key, value in config.items() if key != "size"}
    return config


def _family_rules(project_path, family: str, config: Dict, language: str):
    """(the family file's rules as the loader normalizes them, its path as shown) of the family's file under .headrace,
    or ({}, None) when there is none, it cannot be read as a mapping, or the loader takes no value of it (the check
    then uses none either: rules check names what is wrong). Normalized by config_family.family_rules_read with the
    rules file's normalizers, as ConfigManager reads a family file, its warnings left to rules check (the lead's
    ruling 1 on the second look at followups-1130)"""
    import os
    from .config_enforcement import RulesYamlLoader
    from .config_family import family_rules_read
    from .config_files import FAMILY_FILE
    from .config_normalize import _ConfigNormalize
    from .repository_files import FILE_KINDS, read_repository_text
    from .yaml_reading import load_yaml
    shown = f".headrace/{FAMILY_FILE.format(family)}"
    try:
        data = load_yaml(read_repository_text(project_path, os.path.join(".headrace", FAMILY_FILE.format(family)),
                                              FILE_KINDS["rules_preview"]), RulesYamlLoader)
    except Exception:  # absent, unreadable or not YAML: no family values (the page is a preview)
        return {}, None
    if not isinstance(data, dict) or not data:
        return {}, None
    read: Dict = {}
    from .config_not_read import refused
    refusals = []  # a family file the loader refuses is not used by the checks: nor shown here
    family_rules_read(read, family, "", data, config, lambda message: refusals.append(refused(message)),
                      _ConfigNormalize, language, source=shown)
    if any(refusals):
        return {}, None
    own = read.get(family) or {}
    return (own, shown) if any(own.get(section) for section in ("naming", "size")) else ({}, None)


def page_fallback(project_path, config: Dict) -> Tuple[Dict, List[str]]:
    """What the preview page shows without a rules file, and its notes: the rules in effect for the language the
    shared rules reach, composed by the one function that composes a file's rules (config_path_rules.rules_for_path)
    from config (load_config's fallback) and that family's file where it sets values, with FAMILY_FILE_NOTE then, and
    INFERRED_NAMING_NOTE (fallback_note) for C++ and R. Reads the family file, no source (the lead's ruling 8)"""
    from .config_path_rules import rules_for_path
    from .languages import language_family
    language = reach_of(project_path)
    own, shown_path = _family_rules(project_path, language_family(language), config, language)
    composed = rules_for_path({**config, "languages": {language_family(language): own}} if own else config, None,
                              language, language, None).rules
    from .config_keys import SIZE_KEYS, size_default
    sizes = {**config.get("size", {}), **(composed.get("size") or {})}  # the family's built-in where nothing is written
    shown = {"naming": {**config.get("naming", {}), **(composed.get("naming") or {})},
             "size": {key: sizes.get(key, size_default(key, language_family(language))) for key in SIZE_KEYS}}
    notes = [FAMILY_FILE_NOTE.format(path=shown_path)] if shown_path else []
    return shown, notes + [note for note in [fallback_note(project_path)] if note]
