"""
Config path rules - the rules of one file (rules_for_path): the one composition of the four levels, the built-in
values of its language, the shared rules as far as they reach its family, its family's rules (config_family.
effective_rules) and its path, with the source of every value (design 0.3, section 2). The path level is the entry of
size.overrides, or of the top-level overrides list, whose size keys apply to the file, and the entry of the top-level
list whose naming keys apply to it (the designer's answer 41). Moved out of config_family to make room.
"""

from typing import Dict, List, NamedTuple, Optional, Tuple

from .config_family import effective_rules, family_rules, family_source, source_name
from .config_keys import FAMILY_SECTIONS, family_keys
from .config_sources import per_path_source
from .languages import language_family


class EffectiveRules(NamedTuple):
    """The rules of one file (rules_for_path): the effective rules, and for each value they give of a per-language key
    (section.key) the source of its value (source_name)"""
    rules: Dict
    sources: Dict[str, str]


def rules_for_path(config: Dict, rel: Optional[str], language: Optional[str], primary: str,
                   shared: Optional[str]) -> EffectiveRules:
    """The one composition of the four levels for the file at rel (design 0.3, section 2): the built-in values of
    its language, the shared rules as far as they reach its family, its family's rules (effective_rules, the level
    below by language) and the entries of the path level that apply to rel (the size entry, of size.overrides or of
    overrides, and the naming entry of overrides), which set the keys they name; with the source of every value.
    shared names the shared file (rules_source); rel None: no path level"""
    from .checkers.size import SizeChecker, in_effect, overlaid
    from .config_overrides import NAMING, SIZE, naming_entry, naming_overlaid
    rules = effective_rules(config, language, primary)
    styles = naming_entry(config, rel)
    if styles is not None:
        rules["naming"] = naming_overlaid(dict(rules.get("naming") or {}), styles)
    entry = SizeChecker(rules.get("size") or {}).override_entry(rel) if rel is not None else None
    if "size" in rules or entry is not None:  # the one overlay of the size check, and only what is in effect (RR2)
        size, family = rules.get("size") or {}, language_family(language) if language else None
        rules["size"] = in_effect({**overlaid(size, entry), **({"overrides": size["overrides"]} if "overrides" in size
                                                               else {})}, family)
    own, family = (family_rules(config, language), language_family(language)) if language else ({}, None)
    sources = {}
    for section in FAMILY_SECTIONS:
        for name in family_keys(section):
            if name not in (rules.get(section) or {}):
                continue  # no value given, no source (RR2)
            by_entry = per_path_source(section, name, {SIZE: entry, NAMING: styles}, shared)
            if by_entry is not None:
                sources[f"{section}.{name}"] = by_entry
            elif name in (own.get(section) or {}):
                sources[f"{section}.{name}"] = family_source(config, family, shared)
            else:  # an r key the shared file does not write is a built-in default (G2; review of D3, finding 6)
                written = getattr(config.get(section), "written", None) if section == "r" else None
                sources[f"{section}.{name}"] = source_name(shared if written is None or name in written else None)
    return EffectiveRules(rules, sources)


class InEffect(NamedTuple):
    """The value of a size limit in effect for the files of a family under no per-path entry (limit_in_effect): the
    value (None where the check is off or there is none), where it comes from ("own" for the family's own rules,
    "shared" for the shared section, "built-in" for the family's built-in value or the one a wrong value falls back
    to, "none" where the family has no such check), and not_valid: (the value the family's own rules write,) where
    it is not a valid one, so not in use (the fifth look's L1), else ()"""
    value: Optional[int]
    origin: str
    not_valid: tuple = ()


class _AsRead:
    """What config_class_methods.class_methods_limit asks of a ConfigManager, over rules as read whose languages
    section holds each family's rules as written (its family file's where that is read): the rules normalized
    (config), the rules as written with the shared file's name (_raw_rules), and no family file beside them (the
    family's rules are under languages already)"""
    family_data_read: Dict = {}

    def __init__(self, config: Dict, written: Dict, shared: Optional[str]):
        self.config, self._written, self._shared = config, written, shared

    def _raw_rules(self) -> Tuple[Dict, Optional[str]]:
        return self._written, self._shared


def read_as_the_check(config: Dict, language: Optional[str]) -> Dict:
    """config (rules as read, each family's rules as written under languages) with the sections the size limits come
    from normalized by the loader's own functions, in the loader's order (ConfigManager._normalize, then
    normalize_languages_section): a value that is not valid is dropped there, as the check drops it, so the level
    below it holds; size.overrides set aside where the top-level list is used, whose size entries then stand in it;
    language: the family rules' language as the loader is given it (None: the languages section is left out). Nothing
    is said (the loader says it when the check reads the rules)"""
    import copy
    from .config_family import normalize_languages_section
    from .config_normalize import _ConfigNormalize
    from .config_overrides import normalize_overrides, set_aside_size_overrides
    quiet = lambda message: None  # noqa: E731
    read = copy.deepcopy(dict(config))
    set_aside_size_overrides(read)
    if "size" in read:
        read["size"] = _ConfigNormalize._normalize_size(read["size"], quiet) if isinstance(read["size"], dict) else {}
    normalize_overrides(read, quiet)
    if language is None:
        read.pop("languages", None)
    else:
        normalize_languages_section(read, quiet, _ConfigNormalize, language)
    return read


def limit_in_effect(config: Dict, family: str, key: str, shared: Optional[str]) -> InEffect:
    """The size limit key in effect for a file of family under no per-path entry (InEffect), as the check holds it:
    config (rules as read, each family's rules as written under languages; shared names the shared file as the
    sources name it) read as the check reads it (read_as_the_check), and the value asked of the function the check
    asks (config_family.limits_of_family, with the limit of methods per class of config_class_methods, whose wrong
    value falls back as the check's does); where it comes from by the sources of the one composition (rules_for_path),
    so that a sentence about the value before a change asks the place that knows (the lead's ruling after the fourth
    look; the fifth look's L1: a value written but not valid is not the value in effect, and is named as not valid)"""
    from .config_enforcement import _is_positive_int
    from .config_family import limits_of_family
    from .config_keys import row
    from .languages import LANGUAGE_NAMES
    if family not in row(f"size.{key}").families:
        return InEffect(None, "none")
    language = next(name for name in LANGUAGE_NAMES if language_family(name) == family)
    read = read_as_the_check(config, language)
    value = limits_of_family(read, language, language, _AsRead(read, config, shared)).get(key)
    source = rules_for_path(read, None, language, language, shared).sources.get(f"size.{key}")
    origin = "built-in" if source is None else "shared" if source == shared else "own"
    section = config.get("languages")
    entry = section.get(family) if isinstance(section, dict) else None
    own = entry.get("size") if isinstance(entry, dict) else None
    not_valid = isinstance(own, dict) and key in own and not _is_positive_int(own[key])
    return InEffect(value, origin, (own[key],) if not_valid else ())


def size_entries(config: Dict, keys, root) -> List[Tuple[str, Tuple[str, ...]]]:
    """The entries of the per-path level that in fact keep a file of the project at root at their own value of one of
    keys (size limits): the entry the size check finds for a source file in the scope (SizeChecker.override_entry, the
    check's own resolution of a path: the first entry that matches takes the file), as the check reads them
    (read_as_the_check: an entry of size.overrides, or of the top-level overrides list where it is used; a value that
    is not valid is dropped), with a valid value of one of keys: (the entry as every output names it,
    checkers.size.entry_source; the keys it writes), in the entries' order. An entry that no file of the project
    reaches, its files all taken by an earlier entry or none matched, keeps none (the look at defrag/f, L1)"""
    from .checkers.base import path_in_scope
    from .checkers.size import SizeChecker, entry_source
    from .gitignore import GitignoreIndex
    from .languages import LANGUAGE_NAMES, scan_extensions
    from .source_walk import walk_source_files
    read = read_as_the_check(config, None)
    size = read.get("size") or {}
    entries = size.get("overrides") or []
    if not entries:
        return []
    checker, scope = SizeChecker(size), config.get("scope")
    files = walk_source_files(root, scan_extensions(LANGUAGE_NAMES), gitignore=GitignoreIndex(root))
    reached = {id(entry) for entry in (checker.override_entry(rel) for rel in files
                                       if not scope or path_in_scope(scope, rel)) if entry is not None}
    found = [(entry_source(entry["pattern"]), tuple(key for key in keys if key in entry)) for entry in entries
             if id(entry) in reached]
    return [(name, written) for name, written in found if written]
