"""
Config deviations - every key whose value in effect differs from its default, with its value and its source: the list
enforcement_status gives under deviations (the lead's step 1 under the designer's answer Q9 of 2026-11-24; triage
st-17), so that the MCP instructions' "and N more: ask enforcement_status" points to a tool that lists them. The
pieces the instructions' deviations line shares (mcp_deviations imports them: sets_something, the defaults, the
enforcement settings and rules, the cycles' default level) are here too, so that the engine imports no MCP module.

The keys are those of the key table (config_keys) that are no section and no key of a list entry (a list is listed
whole), each read where the program reads it:
- a key of the rules file from the normalized rules (guard.config), against the default the instructions compare with
  (mcp_deviations: a default that follows another key, test_presence.enabled per language, the level of the cycles per
  family), a naming style against the primary language's style, a mapping of r (normalized whole) against its
  default; its source the rules file as rules_source names it;
- the enforcement section and safe_write as the enforcement layer reads them: .headrace/enforcement.json, else the rules
  file's enforcement section; the rules against the default rules;
- language: the languages the rules file names, or HEADRACE_LANGUAGE (ENVIRONMENT) when the session took them from it;
  detected languages are the default;
- the rules of each family (a languages entry or a family file): each key they set that family rules may hold and that
  has an effect for the family (source_keys), against the built-in default for the family's files, with the
  family; its source the family file or the section of the shared file (config_family.family_source); only for a
  family the project reads (a family family_notes marks as not read has no value in effect), a list that appends
  nothing at its default.
An r key is listed only when R is a project language, as the instructions name it. version (a newer format is read as
the newest known one) and project (read by nothing) are never in effect away from their defaults.
"""
import os
from typing import Any, Dict, List, Optional, Tuple

from .config_family_levels import source_keys
from .config_keys import PER_LANGUAGE, ROWS, UNSET, Follows, row
from .config_overrides import uses_overrides
from .file_info import describe_error
from .result_notes import Cut
from .safe_io import without_machine_paths
from .utils import write_log
from .visible import SHOWN_LINE_CHARS, cut_text, visible

# The words of the record of deviations that could not be listed, and what the answer then lacks (_not_listed)
NOT_LISTED_WORDS = "the deviations from the defaults cannot be listed ({reason})"
NOT_LISTED_CONSEQUENCE = "deviations is null: which keys are away from their defaults is not known"


def _listed_rule(rule: dict) -> dict:
    """A rule as enforcement_status lists it: name, check type, threshold, whether it blocks"""
    return {"name": rule["name"], "type": rule["check_type"],
            "threshold": rule.get("threshold", row("enforcement.rules[].threshold").default),
            "blocking": rule.get("blocking", row("enforcement.rules[].blocking").default)}


def enforcement_rules(guard) -> Optional[list]:
    """The enforcement rules in effect as enforcement_status lists them (name, type, threshold, blocking), read as the
    enforcement layer reads them (the rules that can be used, else the default rules); None when they are the default
    rules"""
    from .config_enforcement import rule_problem
    from .config_enforcement_keys import DEFAULT_RULE_ENTRIES
    usable = [rule for rule in _enforcement(guard)["rules"] if rule_problem(rule) is None]
    listing = [_listed_rule(rule) for rule in usable or DEFAULT_RULE_ENTRIES]
    return listing if listing != [_listed_rule(rule) for rule in DEFAULT_RULE_ENTRIES] else None


def _enforcement(guard) -> dict:
    """The enforcement settings in effect (enabled, ignore_patterns), as the enforcement layer reads them: its
    configuration's one read (ConfigManager.enforcement_settings)"""
    return guard._config_manager.enforcement_settings()


def _written(config: Any, path: str) -> Tuple[bool, Any]:
    """(whether the normalized rules hold path, its value)"""
    node = config
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return False, None
        node = node[part]
    return True, node


def _default(config: Any, path: str, languages) -> Any:
    """The default of path: the row's, or the value in effect of the key it follows; for test_presence.enabled (true,
    except for R files, which are checked only when true is written) false when R is the only project language, None
    (either value differs for some files) when R comes with another language, and true otherwise"""
    default = row(path).default
    if isinstance(default, Follows):
        held, value = _written(config, default.path)
        return value if held else _default(config, default.path, languages)
    if default is PER_LANGUAGE:
        return (False if set(languages) == {"r"} else None) if "r" in languages else True
    return default


def sets_something(value: Any) -> bool:
    """Whether a value written for a key whose default is UNSET sets something: not an empty value (None, "", an
    empty list or mapping, which the checks read as nothing set), nor a family list that appends nothing
    ({append: []}). The one predicate of the instructions and of enforcement_status's deviations"""
    from .config_form import appended
    if appended(value) is not None:
        return sets_something(appended(value))
    return value not in (None, "", [], {}, ())


def _differs(value: Any, default: Any) -> bool:
    """Whether value is not default; a dict of values (per name) differs where any of them does, and a value differs
    from a dict of defaults (per family) where it is not every one of them"""
    if isinstance(value, dict) and not isinstance(default, dict):
        return any(level != default for level in value.values())
    if isinstance(default, dict) and not isinstance(value, dict):
        return any(level != value for level in default.values())
    return value != default


def part_deviates(path: str, value: Any, part: str) -> bool:
    """Whether the part (a key such as severity) of a mapping key's value in effect (r.implicit_globals) differs from
    the key table's default for that part: the one comparison the instructions need of a part (the review of mcp-13,
    M3: nothing outside the key table's readers compares a value with its default)"""
    default = row(path).default[part]
    return _differs(value.get(part, default) if isinstance(value, dict) else default, default)


def cycle_levels(guard) -> dict:
    """The default in effect of the shared dependency_cycles.severity (its default is per language family, ruling Q1):
    {family: its default level} for each family that reads the shared level, one whose own rules set none, among the
    families the cycles sentence is stated for (the families the checks read, walked_families, or without rules per
    language those of the files the checks read all the same: mcp_sections.cycle_families); the row of the check's
    default without any such family"""
    from .config_infer_families import walked_families
    from .core_cycles import DEFAULT_SEVERITY, FAMILY_SEVERITY, SECTION
    rules = guard.config.get("languages") or {}
    own = {family for family, values in rules.items()
           if isinstance(values, dict) and isinstance(values.get(SECTION), dict) and values[SECTION].get("severity")}
    families = walked_families(guard) or walked_families(guard, True)
    return {family: FAMILY_SEVERITY.get(family, DEFAULT_SEVERITY)
            for family in families if family not in own} or {"": DEFAULT_SEVERITY}


# The source of the languages HEADRACE_LANGUAGE names
ENVIRONMENT = "environment (HEADRACE_LANGUAGE)"
# The keys read elsewhere than in the normalized rules, or never in effect away from their defaults
_ELSEWHERE = frozenset(("version", "project", "language", "languages", "enforcement.rules", "enforcement.enabled",
                        "enforcement.ignore_patterns", "safe_write.allow_extensions"))
_SECTIONS = frozenset(key.path.rsplit(".", 1)[0] for key in ROWS if "." in key.path)
# The keys of the rules listed, in the order of the key table
_RULES_KEYS = tuple(key.path for key in ROWS if "[]" not in key.path and key.path not in _SECTIONS
                    and key.path not in _ELSEWHERE)


def _plain(value: Any) -> Any:
    """value as JSON holds it (a family's rules or a tuple of the normalized rules as a mapping or a list)"""
    if isinstance(value, dict):
        return {str(name): _plain(item) for name, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        items = [_plain(item) for item in value]
        return sorted(items) if isinstance(value, (set, frozenset)) else items
    return value


def _deviates(value: Any, default: Any) -> bool:
    """Whether value, as the normalized rules hold it, differs from default: something set where nothing is (UNSET;
    mcp_deviations.sets_something, the instructions' one predicate), else mcp_deviations._differs (the mappings of r
    are normalized whole, so they compare whole)"""
    return sets_something(value) if default is UNSET else _differs(value, default)


def _style(language: Optional[str], name: str) -> Any:
    from .checkers.naming import NamingChecker
    return NamingChecker.default_naming(language or "").get(name, UNSET)


def _shared_default(guard, path: str) -> Any:
    default = row(path).default
    from .languages import language_family
    built_ins = []  # the distinct built-in values of the families the project reads (a value may not be hashable)
    for name in guard.languages or ():
        value = row(path).default_for(language_family(name))
        built_ins += [] if value in built_ins else [value]
    if any(row(path).default_for(language_family(name)) is UNSET for name in guard.languages or ()):
        return UNSET  # a family the project reads has no built-in value (NS12): a written value switches it on
    if row(path).family_defaults and guard.languages:  # a size limit: each family's own built-in (design A)
        return row(path).default_for(language_family(guard.languages[0])) if len(built_ins) == 1 else UNSET
    if path == "dependency_cycles.severity":
        return cycle_levels(guard)
    if default is PER_LANGUAGE and path.startswith("naming."):
        return _style(guard.reach_language, path.split(".", 1)[1])  # the shared naming's (answer 7 of 2026-11-28)
    if default is PER_LANGUAGE and path != "test_presence.enabled":
        return UNSET  # each language's own value: anything written replaces it
    return _default(guard.config, path, tuple(guard.languages or ()))


def _entry(path: str, value: Any, source: str, family: Optional[str] = None) -> Dict[str, Any]:
    return {"key": path, **({"family": family} if family else {}), "value": _plain(value), "source": source}


def _rules_entries(guard, source: str) -> List[Dict[str, Any]]:
    """The keys of the shared rules away from their defaults, in the order of the key table"""
    found, r_project = [], "r" in (guard.languages or ())
    for path in _RULES_KEYS:
        if path.startswith("r.") and not r_project:
            continue
        held, value = _written(guard.config, path)
        if path == "size.max_class_methods" and held:  # held only where a rules file writes it (S1)
            from .config_class_methods import shared_writes
            held = shared_writes(guard._config_manager)
        if path == "size.overrides" and uses_overrides(guard.config):
            continue  # the size group of the top-level list, listed under the name written (answer 41)
        if held and _deviates(value, _shared_default(guard, path)):
            found.append(_entry(path, value, source))
    return found


def _language_entry(guard, source: str) -> List[Dict[str, Any]]:
    """The languages a session was given or the rules file names (detected ones are the default)"""
    from .config_infer import env_languages
    from .scanning import named_languages
    languages = list(guard.languages or ())
    named = env_languages(os.environ.get("HEADRACE_LANGUAGE"))
    if named and list(named_languages(named)) == languages:
        return [_entry("language", languages, ENVIRONMENT)]
    held, value = _written(guard.config, "language")
    return [_entry("language", languages, source)] if held and value else []


def _enforcement_entries(guard) -> List[Dict[str, Any]]:
    """enforcement.rules, enforcement.enabled, enforcement.ignore_patterns and safe_write.allow_extensions as the
    enforcement layer reads them, with the file it reads them from"""
    from .config_enforcement import enforcement_config_path
    from .config_enforcement_keys import load_safe_write
    from .config_files import shown_path
    path = enforcement_config_path(guard.project_path)
    if path is None:
        return []
    source = shown_path(guard.project_path, path)
    settings, found = _enforcement(guard), []
    rules = enforcement_rules(guard)
    if rules is not None:
        found.append(_entry("enforcement.rules", rules, source))
    if settings["enabled"] is not True:
        found.append(_entry("enforcement.enabled", settings["enabled"], source))
    if settings["ignore_patterns"]:
        found.append(_entry("enforcement.ignore_patterns", settings["ignore_patterns"], source))
    extensions = load_safe_write(path, lambda message: None, guard._config_manager.files_in_use) \
        if path.name != "rules.yaml" else ()
    if extensions:
        found.append(_entry("safe_write.allow_extensions", sorted(extensions), source))
    return found


def _family_default(family: str, path: str) -> Any:
    from .core_cycles import DEFAULT_SEVERITY, FAMILY_SEVERITY
    from .languages import LANGUAGE_NAMES, language_family
    default = row(path).default
    if path == "dependency_cycles.severity":
        return FAMILY_SEVERITY.get(family, DEFAULT_SEVERITY)
    if path == "test_presence.enabled":  # the family row's test_presence_default (True outside the table)
        from .language_table import family_row
        facts = family_row(family)
        return facts is None or facts.test_presence_default
    if default is PER_LANGUAGE and path.startswith("naming."):
        language = next((name for name in LANGUAGE_NAMES if language_family(name) == family), None)
        return _style(language, path.split(".", 1)[1])
    return UNSET if default is PER_LANGUAGE else row(path).default_for(family)  # NS12: max_class_methods of the seven


def _family_entries(guard, rules_source: str) -> List[Dict[str, Any]]:
    """The keys each family's rules set away from the family's defaults, family by family, for the families the
    project reads (the walk family_notes compares with)"""
    from .config_family import family_source
    from .languages import FAMILY_NAMES
    from .config_infer_families import walked_families
    families = guard.config.get("languages") or {}
    if not families:
        return []
    read = set(walked_families(guard))  # a family not read has no value in effect (family_notes names it)
    found = []
    for family in (name for name in FAMILY_NAMES if name in families and name in read):
        rules, source = families[family], family_source(guard.config, family, rules_source)
        for path in source_keys(family, rules):
            held, value = _written(rules, path)
            if held and _deviates(value, _family_default(family, path)):
                found.append(_entry(path, value, source, family))
    return found


def key_deviations(guard) -> List[Dict[str, Any]]:
    """Every key whose value in effect differs from its default: {key, value, source}, with family for a family's
    rules; the shared keys in the order of the key table (language and the enforcement keys at their rows), then each
    family's"""
    source = guard._config_manager.rules_source
    found = _rules_entries(guard, source) + _language_entry(guard, source) + _enforcement_entries(guard)
    order = {key.path: index for index, key in enumerate(ROWS)}
    found.sort(key=lambda item: order[item["key"]])
    return found + _family_entries(guard, source)


def deviations_key(guard) -> Dict[str, Any]:
    """{"deviations": key_deviations(guard)} when some key deviates, else {} (an additive key, as family_notes): no key
    says that every key is at its default. When they cannot be read the status does not fail for them, and does not
    read as if none deviated (ledger row C04-6): _not_listed, with a warning in the log"""
    try:
        found = key_deviations(guard)
    except Exception as e:  # whatever the reading of one key raises
        reason = without_machine_paths(describe_error(e), [guard.project_path])
        write_log(f"cannot list the deviations in enforcement_status: {reason}", "warning")
        return _not_listed(reason)
    return {"deviations": found} if found else {}


def _not_listed(reason: str) -> Dict[str, Any]:
    """The keys of a status whose deviations could not be listed: deviations null, the line that says why in
    skipped_checks, and its record in skips, both as every MCP answer gives notes and records, through the one bound,
    with their counts (core_result_json.bounded_skips). The record is never handed to the check in hand: its checks are
    empty, since the status runs no check"""
    from .core_result_json import bounded_skips
    record = Cut(cause="error", rule="deviations", consequence=NOT_LISTED_CONSEQUENCE,
                 words=NOT_LISTED_WORDS.format(reason=cut_text(reason, SHOWN_LINE_CHARS)))
    return {"deviations": None, **bounded_skips({"skipped_checks": [visible(record.note())], "skips": [record]})}
