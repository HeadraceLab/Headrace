"""
Config sources - where the value of a key is set, in one function (the designer's answer 2; design-finding-source
section 1, the lead's rulings S1, S4 and S8)

key_source names the source of the value of a key of the table of keys in the words of config_family.source_name and
family_source: `built-in defaults`, the shared file, `<shared file>: languages.<family>`, a family file, or an entry of
the per-path list (`overrides '<pattern>'`, `size.overrides '<pattern>'`). thresholds.sources (core_languages), the
view of `rules check --families` (config_lint_families) and the source of each finding (rule_source, written by
CoreChecker.name_rules) read it. A finding a rule makes carries rule_id, the key whose value makes it with the entry of
a list in brackets (layers[views].forbidden_dependencies[repositories], forbidden_patterns.custom[no-print]), stated
by the checker that makes it (checkers.base.ruled), and rule_source, resolved here; a finding no rule makes carries
neither. rule_pair writes the pair as every output for a person shows it, `<id> (<source>)`.
"""
from typing import Dict, Iterable, Optional, Tuple

from .config_keys import BUILT_IN_RULES, KEY_PATHS, SHARED, row

RULE_ID, RULE_SOURCE = "rule_id", "rule_source"
# The keys of duplicate bodies, a shared section whose switch follows the shared duplication.enabled where it is not
# written (ruling RW6)
CONTENT_PREFIX = "duplication.content."
CUSTOM = "forbidden_patterns.custom"


def rule_path(key: str) -> str:
    """The key of the table of keys a checker's statement names (checkers.base.ruled): its last [] left out
    (layers[].forbidden_dependencies[] -> layers[].forbidden_dependencies)"""
    return key[:-2] if key.endswith("[]") else key


def rule_id(key: str, entries: Tuple[str, ...]) -> str:
    """The rule id written from a checker's statement: each [] of key filled with its entry's name, in order
    (layers[].forbidden_dependencies[], (views, repositories) -> layers[views].forbidden_dependencies[repositories]).
    The id is written, never read back: its source is looked up from the statement itself"""
    parts = key.split("[]")
    return "".join(part + (f"[{entries[index]}]" if index < len(parts) - 1 else "") for index, part in
                   enumerate(parts))


def per_path_source(section: str, name: str, entries: Dict[str, Optional[Dict]],
                    shared: Optional[str]) -> Optional[str]:
    """The source of section.name set by an entry of the per-path level (entries: section -> the entry that applies to
    the file, or None), None when no entry that applies sets it: the entry that matches and does not set the key
    leaves the level below"""
    from .config_family import source_name
    entry = entries.get(section)
    if entry is not None and name in entry:
        return source_name(shared, pattern=entry["pattern"])
    return None


def _custom_source(config: Dict, family: Optional[str], entry: str, sources: Dict[str, str],
                   shared: Optional[str]) -> str:
    """The source of the custom pattern in effect with the id entry (ruling S8): a family's list merges by id, so the
    family's own entry wins over the shared one of the same id"""
    from .config_family import family_source, source_name
    own = ((((config.get("languages") or {}).get(family) or {}).get("forbidden_patterns") or {}).get("custom")
           if family else None)
    if any(isinstance(item, dict) and item.get("id") == entry for item in own or ()):
        return family_source(config, family, shared)
    listed = (config.get("forbidden_patterns") or {}).get("custom") or ()
    if any(isinstance(item, dict) and item.get("id") == entry for item in listed):
        return source_name(shared)
    return sources.get(CUSTOM, BUILT_IN_RULES)


def _written(config: Dict, path: str) -> bool:
    """Whether the shared rules write a shared-only key (layers, forbidden_packages, dependency_cycles.layers, ...)"""
    head, _, name = path.partition(".")
    value = config.get(head.removesuffix("[]"))
    if not name or head.endswith("[]"):
        return value is not None
    return isinstance(value, dict) and name in value


def key_source(config: Dict, path: str, sources: Dict[str, str], shared: Optional[str], family: Optional[str] = None,
               entry: Optional[str] = None, defaulted: Iterable[str] = ()) -> str:
    """The source of the value of the key path (a key of the table of keys) for a file: its entry in sources (the
    sources of the file's rules, config_path_rules.EffectiveRules.sources, its per-path level included) for a
    per-language key; for a shared-only key the shared file (shared, as rules_source names it) when it writes the key,
    else the built-in defaults (the layers as well when their section fell back, defaulted); the switch of duplicate
    bodies follows the shared duplication.enabled (RW6); a custom pattern (entry, its id) by the entry in effect"""
    from .config_family import source_name
    if path.startswith("layers"):
        return source_name(shared if "layers" not in defaulted and _written(config, "layers") else None)
    if path.startswith(CONTENT_PREFIX):
        duplication = config.get("duplication") or {}
        name = path[len(CONTENT_PREFIX):]
        written = name in (duplication.get("content") or {}) or (name == "enabled" and "enabled" in duplication)
        return source_name(shared if written else None)
    if path == CUSTOM and entry is not None:
        return _custom_source(config, family, entry, sources, shared)
    if path in sources:
        return sources[path]
    if path in KEY_PATHS and row(path).scope == SHARED:
        return source_name(shared if _written(config, path) else None)
    return BUILT_IN_RULES


# The forms of the pair in the outputs for a person (ruling S4): a line of check's text under the finding, the end of
# the message's line in the Markdown report and pre-commit; check's Markdown and the HTML report give it as a cell
RULE_LINE, RULE_TAIL = "Rule: {}", " [rule: {}]"


def rule_tail(finding) -> str:
    """RULE_TAIL of a finding's rule, "" for a finding no rule makes"""
    pair = rule_pair(finding)
    return RULE_TAIL.format(pair) if pair else ""


def rule_pair(finding) -> str:
    """The rule of a finding as every output for a person writes it (ruling S4): `<rule_id> (<rule_source>)`; "" for a
    finding no rule makes"""
    found = getattr(finding, "__dict__", {})
    if RULE_ID not in found:
        return ""
    return f"{found[RULE_ID]} ({found.get(RULE_SOURCE, BUILT_IN_RULES)})"
