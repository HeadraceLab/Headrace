"""
Config family - the rules of each language family in the shared rules file (languages), and the effective rules
of a language (step D1 of rules per language, CONFIG section "Rules per language")

normalize_languages_section reads the languages section of a configuration in place: its keys are the family names of
languages.FAMILY_NAMES (python, js, go, jvm, rust, php, csharp, swift, cpp, r), each a mapping of the
sections family rules may hold (config_keys.FAMILY_SECTIONS, with the keys config_keys.family_keys names), validated
by the normalizers of the shared sections. Every problem is logged as the same problem of the shared file is, with
languages.<family>. before the key, and the setting falls back to the level below, which the message names: the
shared rules where the shared value reaches the family, the built-in defaults where it does not (X4, RR5). A key the
table marks shared only, written in family rules, refuses the file that holds it, whatever its value; a null of it is
not written, and is said as not read (shared_keys_judged; the designer's letter 3 (b) of 2026-12-23). The result,
config["languages"], is keyed by the family names; it is absent when no family has a rule of its own.

effective_rules is the one function that gives the rules of a language: the shared rules, as far as they reach the
language's family (M3: the naming styles and test_presence.patterns of the shared file are the primary family's),
with the family's rules laid over them key by key. The path level (size.overrides, exemptions) is laid over the
result where it is matched, as before.
"""

import re
from typing import Callable, Dict, List, Optional, Tuple

from .config_keys import (BUILT_IN_RULES, FAMILY_FALLBACK, KEY_PATHS, FAMILY_SECTIONS, LANGUAGE, MISPLACED_KEY,
                          children, family_keys, family_level, row, wrong)
from .config_family_levels import _reaches, is_source, shared_sets, source_keys  # noqa: F401  (part of this API)
from .config_family_levels import (IN_EFFECT_WORDS, LEVEL_IN_EFFECT, SECTION_KINDS,  # noqa: F401  (this API)
                                   in_effect_words, not_read_words)
from .config_lists import laid_over_list, switches, with_appended
from .config_own_keys import without_own_keys
from .config_size import SIZE_KINDS, check_soft_thresholds
from .languages import FAMILY_NAMES, LANGUAGE_TITLES, RESERVED_FAMILY_NAMES, family_label, language_family

# The end of the message for a key that family rules may not hold
SHARED_ONLY = ("is shared by every language and is read from the shared rules only, ignored; "
               + LEVEL_IN_EFFECT)  # a key not allowed in family rules names the level in effect (answer G8)
# What the refusal of a key of the shared rules written in family rules says: it refuses the file that holds it,
# whatever its value (the designer's letter 3 (b) of 2026-12-23: "(b) is the structural case"); the
# refusal names the key, says it is read in the shared rules only, and gives the two ways out, with no words of a
# value in force
SHARED_ONLY_PROBLEM = "which is read in the shared rules only"
# The second way out says where in the shared rules file the key belongs (the look's k1a3d-4): at the top level for a
# top-level key, under its section for a key inside one
SHARED_ONLY_RIGHT = "nothing here: remove it from the family rules, or write it {where} the shared rules file"
# The end of the message for a section of the wrong type within languages
SHARED_FALLBACK = "should be a mapping, using the shared rules"
# What a family's list of which no entry is valid adds to its message: the shared list applies (G8, B6)
LIST_FALLBACK = "no entry is left, using the value of the shared rules"
# The end of a message about a bad value in family rules where the shared value does not reach the family (X4)
BUILT_IN_FALLBACK = "using the built-in defaults"
# languages given what language takes (names) names language; language given a mapping names languages
# (languages.LANGUAGE_GIVEN_A_MAPPING) (ruling V1 of the alignment with design 0.2; design 0.3, section 4)
LANGUAGES_GIVEN_NAMES = ("languages section should be a mapping of language families, using the shared rules (the "
                         "project's languages are set with language)")
_SECTION_LEAD = re.compile(r"(?<![\w.])(" + "|".join(FAMILY_SECTIONS) + r")\.")


def family_of_rule_name(name) -> Optional[str]:
    """The family a key of languages names (one of FAMILY_NAMES), None for any other key"""
    return name if isinstance(name, str) and name in FAMILY_NAMES else None


def _not_a_family(name) -> str:
    """The message for a key of languages that is no family's name: a reserved name (a language name that is not its
    family's) or an unknown one, both ignored (design 0.3, section 4)"""
    if name in RESERVED_FAMILY_NAMES:
        family = language_family(name)
        return (f"languages.{name} is reserved, not read ({LANGUAGE_TITLES[name]} belongs to the family "
                f"{family_label(family)}; use {family})")
    families = ", ".join(map(family_label, FAMILY_NAMES))
    return f"languages.{name} is not a language family, ignored (the families: {families})"


def normalize_languages_section(config: Dict, warn: Callable[[str], None], normalizers,
                                primary: Optional[str] = None, files: Optional[Dict[str, str]] = None,
                                shared=None) -> None:
    """config["languages"] read in place (see the module docstring); normalizers is the class of the shared
    normalizers (config_normalize._ConfigNormalize), whose sections config already holds normalized. files names the
    family files that are sources, by family (rules.<family>.yaml): an entry that is a source too is not read from
    the section, which is logged (ruling F3; design 0.3, section 4; the conflict exists when both are sources, R3-13);
    shared: the shared file as read, whose levels the messages name (config_family_levels)"""
    from .config_family_levels import all_families_level, section_level
    raw = config.pop("languages", None)
    if raw is None:
        return
    if not isinstance(raw, dict):
        level = all_families_level(config, language_family(primary), shared)
        warn(wrong((LANGUAGES_GIVEN_NAMES if isinstance(raw, (str, list)) else f"languages section {SHARED_FALLBACK}")
                   .replace("using the shared rules", f"using {level}", 1), "languages", raw))
        return
    result = {}
    for name, rules in without_own_keys(raw).items():  # an own key is no family, and not said
        family = family_of_rule_name(name)
        # a name that is no family: not read, and said, no refusal (the designer's letter 6 (b) of 2026-12-22: a later
        # version may know it, CONFIG.md's promise of a newer format)
        if family is None:
            warn(_not_a_family(name))
            continue
        if rules is None:
            continue
        if family in (files or {}) and is_source(family, rules):  # both sources: the conflict (R3-13)
            # the file beside the shared one, spelled here as the documents quote it (queue row DQ-2)
            warn(f"languages.{name} is not read: rules.{name}.yaml is used")
            # set aside or not, its keys of the shared rules are judged: nothing of one file's validity turns on
            # whether another file exists (the designer's letter 3 (b); the look's k1a3d-2)
            shared_keys_judged(f"languages.{name}.", rules,
                               _level_named(warn, family, primary, f"languages.{name}.", config, shared))
            continue
        if not isinstance(rules, dict):
            level = section_level(config, family, language_family(primary), shared)
            warn(wrong(f"languages.{name} section {SHARED_FALLBACK}".replace("the shared rules", level), "languages",
                       rules, ("languages", name), "a mapping of the family's sections"))
            continue
        family_rules_read(result, family, f"languages.{name}.", rules, config, warn, normalizers, primary,
                          shared=shared)
    if result:
        config["languages"] = result


def family_rules_read(result: Dict, family: str, lead: str, rules: Dict, config: Dict, warn, normalizers,
                      primary: Optional[str], source: Optional[str] = None, shared=None) -> None:
    """The rules of one family (the mapping rules, of a languages section or of a family file) normalized into
    result[family]: lead is what every message puts before a key (languages.<family>. for the section, nothing for a
    family file), source the family file it was read from (None: the section); shared: the shared rules file as read
    (None: none was read; config holds its sections normalized)"""
    named = _level_named(warn, family, primary, lead, config, shared)
    shared_keys_judged(lead, rules, named)
    normalized = _family_rules(lead, family, rules, config, named, normalizers)
    keys = source_keys(family, rules)
    if keys:  # a source: a key allowed and with an effect is written, valid or not (R3-00; answer G5 sharpened)
        result[family] = FamilyRules(normalized, written=_written_limits(keys), source=source)


class FamilyRules(dict):
    """The normalized rules of one family, a mapping of sections, and in written the limits (THRESHOLD_KEYS) its rules
    write, valid or not: the trigger of thresholds.sources, of the directory's entry and of its line (designer's
    answer G5); source is the family file they were read from, as the program prints paths (None: the languages
    section of the shared file); attributes, so that the mapping stays what it was"""

    def __init__(self, sections: Dict, written: tuple = (), source: Optional[str] = None):
        super().__init__(sections)
        self.written = written
        self.source = source


def _written_limits(keys: Tuple[str, ...]):
    """The limits (THRESHOLD_KEYS) among keys (source_keys: written, allowed and with an effect for the family, valid
    or not, a key with no value included), in the order of the keys"""
    from .config_keys import THRESHOLD_KEYS
    return tuple(key for key in THRESHOLD_KEYS if f"size.{key}" in keys)


def _level_named(warn, family: str, primary: Optional[str], key_lead: str, config: Dict, shared):
    """warn, with every message that names a level naming the one the value really comes from (config_family_levels;
    R3-12 with the lead's rulings): a wrong value falls back to "the value of the shared rules" only where the shared
    rules set it and it reaches the family, else to the built-in defaults; a key family rules may not hold names the
    shared rules only where the shared file sets it; a section of the wrong type names the level of its keys. shared:
    the shared file as read (None: no shared file); key_lead: what the messages put before a key"""
    from .config_family_levels import section_level
    pattern = re.compile(re.escape(key_lead) + r"(\w+)\.(\w+)")
    primary_family = language_family(primary)

    def named(message: str) -> None:
        written = message  # what the producer handed beside the words (config_not_read.carried)
        lead = pattern.match(message) or pattern.search(message)  # a list's message names the key inside
        path = ".".join(lead.groups()) if lead else ""
        if path in KEY_PATHS and row(path).scope == LANGUAGE and message.endswith(", ignored"):
            message = message[:-len("ignored")] + FAMILY_FALLBACK  # every wrong value names its level (RR5)
        if lead and message.endswith(FAMILY_FALLBACK) and not shared_sets(config, path, family, primary_family,
                                                                         shared):
            message = message[:-len(FAMILY_FALLBACK)] + BUILT_IN_FALLBACK  # no shared value: the built-in one
        subject = message[len(key_lead):].split(" ", 1)[0] if message.startswith(key_lead) else ""
        if message.endswith(LEVEL_IN_EFFECT):  # a key not read names what is in effect instead (N428, N537)
            message = not_read_words(key_lead, subject, message, shared)
        from .config_renamed import renamed_name  # a section written under its old name (q32 L2)
        if message.endswith(f" section {SHARED_FALLBACK}") and renamed_name(subject) in FAMILY_SECTIONS:
            message = message[:-len("the shared rules")] + section_level(config, family, primary_family, shared,
                                                                         (renamed_name(subject),))
        from .log import carried_from as carried
        warn(carried(written, message))
    return named


def _family_rules(where: str, family: str, rules: Dict, config: Dict, warn, normalizers) -> Dict:
    """The normalized rules of one family (where: what the messages put before a key, see family_rules_read)"""
    lead = tuple(where.rstrip(".").split(".")) if where else ()  # the place of the family rules in their file

    def family_warn(message: str) -> None:
        from .log import carried_from as carried
        warn(_placed(carried(message, _SECTION_LEAD.sub(lambda match: f"{where}{match.group(1)}.", message, count=1)),
                     lead))

    result = {}
    for key, value in rules.items():
        if key not in FAMILY_SECTIONS:
            continue  # a key of the shared rules: shared_keys_judged; an unknown key: rules check names it
        if value is None:
            continue
        if key == "r" and family != "r":  # r is R's alone (design 0.3, section 3; RR4)
            warn(f"{where}r is read in the rules of the family r only, ignored; {LEVEL_IN_EFFECT}")
            continue
        if family not in row(key).families:
            continue  # a section without effect for the family is not read at all; rules check warns (R3-02, B10)
        if not isinstance(value, dict):
            from .config_renamed import written_name  # an old section that stands in, named as written (q32 L2)
            warn(wrong(f"{where}{written_name(rules, key)} section {SHARED_FALLBACK}", key, value,
                       (*lead, written_name(rules, key)), "a mapping of its keys"))
            continue
        section = {}
        for name, item in value.items():
            if name in children(key) and name not in family_keys(key):
                continue  # a key of the shared rules: shared_keys_judged
            elif name in family_keys(key) and family not in row(f"{key}.{name}").families:
                continue  # a key without effect for the family is not read at all; rules check warns (R3-02, B10)
            elif name in family_keys(key) or key == "r":  # an unknown key: rules check names it (r's: the loader)
                section[name] = item
        with family_level():  # the messages say that the shared value applies (ruling RW5)
            normalized = _normalized_section(key, section, family_warn, config, normalizers, where, family)
        if normalized:
            result[key] = normalized
    return result


def _normalized_section(key: str, section: Dict, warn, config: Dict, normalizers, where: str,
                        family: Optional[str] = None) -> Dict:
    """One section of a family normalized as the shared section is, with the list modes (config_lists): an append
    form is read as {append: <the entries, normalized as the list is>} (with_appended), and the entries of
    forbidden_patterns.custom that only switch a shared entry are kept beside the whole entries"""
    def normalize(values: Dict) -> Dict:
        held: List[str] = []  # the messages, so that a list that falls back says so (the check of round 3, finding 3)
        normalized = _NORMALIZE[key](key, dict(values), held.append, config, normalizers, where, family)
        kept = _without_emptied_lists(values, normalized)
        emptied = [f"{key}.{name}" for name in normalized if name not in kept]
        from .log import carried_from as carried
        for message in held:
            warn(carried(message, f"{message}; {LIST_FALLBACK}") if any(path in message for path in emptied)
                 else message)
        return kept

    switched = []
    if key == "forbidden_patterns" and isinstance(section.get("custom"), list):
        shared = (config.get("forbidden_patterns") or {}).get("custom") or []
        section["custom"] = list(section["custom"])
        switched = switches(section["custom"], {entry["id"] for entry in shared}, warn)
        if not section["custom"]:
            del section["custom"]
    result = with_appended(key, section, normalize, warn, shared=False)
    if switched:
        result["custom"] = switched + result.get("custom", [])
    return result


def shared_keys_judged(where: str, rules: Dict, warn) -> None:
    """Every key of the shared rules written in the family rules given as rules (where: what the messages put before a key,
    languages.<family>. or nothing for a family file), at their top level or inside a section family rules may hold,
    judged (_misplaced): the one place that finds them, asked of every languages entry and every family file, set
    aside or not"""
    lead = tuple(where.rstrip(".").split(".")) if where else ()
    for key, value in rules.items():
        if key not in FAMILY_SECTIONS:
            if key in children(""):
                _misplaced(where, lead, key, value, warn)
        elif isinstance(value, dict):
            for name, item in value.items():
                if name in children(key) and name not in family_keys(key):
                    _misplaced(where, lead, f"{key}.{name}", item, warn)


def _misplaced(where: str, lead: tuple, path: str, value, warn) -> None:
    """A key of the shared rules (path) written in family rules (where, lead: their words and place in the file): a
    refusal of the file that holds it, whatever its value (config_not_read.REFUSAL_KINDS); a null is not written,
    as for a section of the shared rules, and is said as not read"""
    words = f"{where}{path} {SHARED_ONLY}"
    if value is None:
        warn(words)
        return
    section, _, rest = path.partition(".")
    right = SHARED_ONLY_RIGHT.format(where=f"under {section} in" if rest else "at the top level of")
    warn(wrong(words, path, value, (*lead, *path.split(".")), right, SHARED_ONLY_PROBLEM,
               refusal=MISPLACED_KEY))


def _placed(message, lead: tuple):
    """message (config_keys.wrong) with its place in the file under the family rules' own (lead), when it carries one"""
    place = getattr(message, "place", None)
    if place is not None and lead:
        message.place = (*lead, *place)
    return message


def _without_emptied_lists(written: Dict, normalized: Dict) -> Dict:
    """normalized without a list that was written with entries and has none left: none of them was valid, so the
    shared value applies, as for a value of the wrong type; a list written empty is kept (ruling RW7)"""
    return {name: value for name, value in normalized.items()
            if not (value == [] and isinstance(written.get(name), list) and written[name])}


def _naming(key, section, warn, config, normalizers, where, family=None):
    return normalizers._normalize_naming(section, warn)


def _switches(key, section, warn, config, normalizers, where, family=None):
    return normalizers._normalize_switches(key, section, warn)


def _patterns(key, section, warn, config, normalizers, where, family=None):
    return normalizers._normalize_forbidden_patterns(section, warn)


def _size(key, section, warn, config, normalizers, where, family=None):
    """The size section of a family: each key validated as at top level, and the soft thresholds held to the limit
    of the level in effect (the family's own built-in one where no level writes one) as an entry of size.overrides is
    (config_size.check_soft_thresholds)"""
    soft = {name: section.pop(name) for name in ("warn_file_lines", "warn_function_lines") if name in section}
    result = normalizers._normalize_size(section, warn)
    result.update(soft)
    check_soft_thresholds(
        result, config.get("size") or {},
        lambda name, limit_key, limit, *others: warn(_soft_problem(
            f"size.{name} should be a positive integer less than {limit_key} ({limit}), ignored", name, soft,
            f"a positive integer less than {limit_key} ({limit})")),
        lambda *inherited: None,  # a shared soft threshold a family's limit undercuts: a warning of rules check (RR3)
        family=family)
    return result


def _soft_problem(words: str, name: str, written: Dict, right: str) -> str:
    """The words on a family's soft threshold: a value that is no positive integer is a wrong value (config_keys.wrong:
    its fallback drops the threshold); one not below its limit is not, since dropping it checks as much"""
    from .config_enforcement import _is_positive_int
    from .config_keys import wrong
    value = written.get(name)
    return words if _is_positive_int(value) else wrong(words, f"size.{name}", value, right=right)


def _r(key, section, warn, config, normalizers, where, family=None):
    """The r section of a family: the keys written and valid (a wrong one falls back to the shared value)"""
    from .config_r import normalize_r_section
    result = {}
    for name, value in section.items():
        problems = []
        normalized = normalize_r_section({name: value}, lambda message: problems.append(message) or warn(message))
        if not problems and value is not None:
            # A mapping keeps the keys written, so that it merges with the shared one key by key (ruling RW4)
            result[name] = ({inner: item for inner, item in normalized[name].items() if inner in value}
                            if isinstance(value, dict) else normalized[name])
    return result


_NORMALIZE = {"naming": _naming, "size": _size, "duplication": _switches, "test_presence": _switches,
              "unused_imports": _switches, "dependency_cycles": _switches, "forbidden_patterns": _patterns, "r": _r}


def effective_rules(config: Dict, language: str, primary: str) -> Dict:
    """The rules of a file of language in a project whose primary language is primary (M2): effective(F, K) = the
    family's value if its rules set K, else the shared value if the reach of K (the table's column) admits F, else
    the built-in value of the language (design 0.3, section 2.2). A list of the family goes by its list mode and a
    mapping merges key by key where the design says so (r's mappings, size.severity; _laid_over). Without family
    rules this is today's reduction: another family than the primary takes its language's built-in naming styles,
    and the shared test_presence.patterns reach only Python and JS/TS files besides the primary family's."""
    family, primary_family = language_family(language), language_family(primary)
    result = {key: value for key, value in config.items() if key != "languages"}
    for section in FAMILY_SECTIONS:  # the shared values as far as the reach column lets them reach the family
        values = result.get(section)
        if isinstance(values, dict) and any(not _reaches(section, key, family, primary_family) for key in values):
            result[section] = {key: value for key, value in values.items()
                               if _reaches(section, key, family, primary_family)}
    for section, values in family_rules(config, language).items():
        result[section] = _laid_over(section, result.get(section) or {}, values, family)
    return result


def _laid_over(section: str, below: Dict, values: Dict, family: Optional[str] = None) -> Dict:
    """A family's section laid over the one below, key by key: a list by its list mode (config_lists), a mapping
    replaces, except the mapping keys of r and size.severity, which merge key by key (RW4, V5); the body check keeps
    the shared switch (RW6); a soft threshold of size not below the limit in effect (the family's built-in one where
    neither level writes one) is left out (RW9)"""
    merged = {**below, **values}
    for key, value in values.items():  # the lists by their mode (config_lists)
        path = f"{section}.{key}"
        if path in KEY_PATHS and row(path).list_mode is not None:
            merged[key] = laid_over_list(path, below.get(key), value)
    if section == "r":
        merged.update((key, {**below[key], **value}) for key, value in values.items()
                      if isinstance(value, dict) and isinstance(below.get(key), dict))
    if section == "duplication" and "enabled" in values:
        # The body check (duplication.content, shared only) keeps the shared switch: a family's enabled concerns the
        # duplicate names alone (ruling RW6)
        merged["content"] = {"enabled": below.get("enabled", True), **(below.get("content") or {})}
    if section == "size" and isinstance(values.get("severity"), dict) and "severity" in below:
        # A mapping merges key by key; a single level of the level below stands for all three kinds (ruling V5)
        shared = below["severity"]
        merged["severity"] = {**(shared if isinstance(shared, dict) else dict.fromkeys(SIZE_KINDS, shared)),
                              **values["severity"]}
    if section == "size":
        from .config_keys import SIZE_SOFT_KEYS, size_default
        for soft, limit in SIZE_SOFT_KEYS:
            value = merged.get(soft)
            if value is not None and not (isinstance(value, int)
                                          and value < merged.get(limit, size_default(limit, family))):
                del merged[soft]
    return merged


class _ConfigFamily:
    """ConfigManager's effective rules of a language (a mixin; see config.ConfigManager)"""

    def rules_for_language(self, language: str) -> Dict:
        """The effective rules of a file of language (effective_rules): the shared rules as far as they reach its
        family, with its family's rules (languages) laid over them; the project's primary language decides how far
        the shared naming styles and test_presence.patterns reach (M3; reach_language: answer 7 of 2026-11-28)"""
        return effective_rules(self.config, language, self.reach_language or self.language)


# The key of a directory's thresholds that holds the limits of each family whose rules set one (design 0.3.3,
# section 6, decisions 14 and 15; the name settled by the team, open point 6)
BY_FAMILY = "by_family"


def source_name(shared: Optional[str], family: Optional[str] = None, pattern: Optional[str] = None) -> str:
    """The one name of a value's source (design 0.3.3, section 6, "Source strings"): the entry of size.overrides
    (pattern), the languages section of the shared file for a family (family), the shared file
    (shared, as rules_source names it), or the built-in defaults (shared None; config_keys.BUILT_IN_RULES)"""
    if pattern is not None:
        from .checkers.size import entry_source
        return entry_source(pattern)
    if shared is None or shared == BUILT_IN_RULES:
        return BUILT_IN_RULES
    return f"{shared}: languages.{family}" if family is not None else shared


def family_subject(config: Dict, family: str) -> str:
    """Where a family's rules come from, as every output names it (ruling F6): the family file, as the program prints
    paths, when they come from one, else the section languages.<family> of the shared file"""
    file = getattr((config.get("languages") or {}).get(family), "source", None)
    return file if file is not None else f"languages.{family}"


def family_source(config: Dict, family: str, shared: Optional[str]) -> str:
    """The source string of a value a family's rules set (design 0.3.3, section 6, source strings): the family file,
    or the section of the shared file (shared, as rules_source names it; source_name), by family_subject"""
    subject = family_subject(config, family)
    return subject if subject != f"languages.{family}" else source_name(shared, family=family)


def family_key_lead(config: Dict, family: str) -> str:
    """What a message about a key of a family's rules puts before the key (family_subject): languages.<family>. for
    the section, "<family file>: " for a family file, whose keys lie at its top level"""
    subject = family_subject(config, family)
    return f"{subject}." if subject == f"languages.{family}" else f"{subject}: "


def sets_a_limit(config: Dict, language: Optional[str]) -> bool:
    """Whether the rules of the language's family write a value that thresholds report (THRESHOLD_KEYS), valid or not:
    the one trigger of thresholds.sources and of the directory's family lines and entries ("written", not "valid" or
    "different"; design 0.3.3, decisions 13 and 15; answer G5)"""
    return bool(language and getattr((config.get("languages") or {}).get(language_family(language)), "written", ()))


def with_effect(limits: Dict, family: str) -> Dict:
    """limits without the values that have no effect for the family's files, read from the key table's column of the
    families a key has an effect for (max_class_methods counts for Python and the seven whose check runs off by
    default, not for Go, Rust and R; designer's answer E-f)"""
    return {key: value for key, value in limits.items()
            if f"size.{key}" not in KEY_PATHS or family in row(f"size.{key}").families}


def families_read(paths, language_of: Callable[[str], Optional[str]]) -> Dict[str, str]:
    """The families the project reads: those whose files it checks (Python and JS/TS always, the project languages)
    and that have a file among paths (the project's source files), each with the language of its first file, in the
    order of the families; language_of gives the language a path is checked in (None: not checked). The one set of
    the directory's entries and lines, the baseline's record and the info "unused" (answers C8, G6; the check of
    round 3, findings 1 and 8)"""
    found: Dict[str, str] = {}
    for path in paths:
        language = language_of(path)
        family = language_family(language) if language else None
        if family is not None and family not in found:
            found[family] = language
    return {family: found[family] for family in FAMILY_NAMES if family in found}


def families_checked(languages) -> Tuple[str, ...]:
    """The families whose files a project of languages checks, in the order of the families: Python and JS/TS always
    (EVERY_SCAN_FAMILIES, whose files checkers.base.language_for_path names by their extensions alone), and the families
    of the project languages; a file of another family gets no language. families_read is this set narrowed to the
    families that have a file. Asked where a family's rules file is read for its files (core_rules_file: a family file
    that cannot be loaded blocks them; finding k1a1-20)"""
    from .language_table import EVERY_SCAN_FAMILIES
    from .languages import language_names
    named = {language_family(name) for name in (language_names(languages) if languages else ())}
    return tuple(family for family in FAMILY_NAMES if family in EVERY_SCAN_FAMILIES or family in named)


def families_with_rules(config: Dict, shared: Optional[str]) -> Dict[str, str]:
    """The families that have rules of their own (the sources of R3-00), in the order of the families, each with the
    source of its rules (family_source; shared: the shared file as rules_source names it): what enforcement_status
    names, only when some do (the designer's third reply, notes point 2)"""
    families = config.get("languages") or {}
    return {family: family_source(config, family, shared) for family in FAMILY_NAMES if family in families}


def guard_families_with_rules(guard) -> Dict[str, str]:
    """families_with_rules of a Headrace, the shared file named as its rules_source names it"""
    return families_with_rules(guard.config, guard._config_manager.rules_source)


def has_family_rules(config: Dict) -> bool:
    """Whether the rules config holds family rules written in a languages entry or a family file (the one answer of
    the composition; without them every output is main's)"""
    return bool(config.get("languages"))


def project_families(guard) -> Dict[str, str]:
    """families_read of a Headrace: the scanned files with its languages, with or without rules per language, since
    each family has built-in limits of its own (design A, ruling 13; a baseline records them, and the state of the
    families whose methods per class runs off by default, the lead's ruling NS11 A). The scan results the scanner
    holds are read where it holds them, so that the families read cost no walk of the tree (the one walk of check
    <dir>, report and pre-commit); else project_map"""
    held = getattr(getattr(guard, "_scanner", None), "_project_map", None)
    project_map = held if isinstance(held, dict) else guard.project_map
    paths = [entry.get("path") for entry in project_map.get("files") or [] if isinstance(entry, dict)]
    return scanned_families(paths, guard)


def scanned_families(paths, scanning) -> Dict[str, str]:
    """families_read with the languages and cpp_roots of scanning (a ProjectScanning or a Headrace)"""
    from .checkers.base import language_for_path
    return families_read(paths, lambda path: language_for_path(path, scanning.languages, scanning.cpp_roots))


def families_limits(config: Dict, read: Dict[str, str], primary: str, manager=None,
                    every_off: Optional[bool] = None) -> Dict[str, Dict]:
    """The limits in effect (THRESHOLD_KEYS, those with an effect for the family) of each family the project reads
    (families_read) whose rules set one or whose limits differ from the project's (the primary family's: a family's
    built-in values differ, design A, ruling 13), by the family's name, in the order of the families: what a baseline
    records per family (ruling V9). manager: the ConfigManager of the rules, whose rules as written give the limit of
    methods per class (config_class_methods.sized). every_off (by default: with a manager, a baseline's record and rules
    check's view of it): each family read whose methods per class runs off by default has its limit of methods per
    class, None while the check is off, whether or not its rules set a limit (the lead's ruling NS11 A: switching the
    check on changes the record); the trend lists a family only where its limits differ"""
    found = {}
    project = project_limits(config, primary, manager)
    for family, language in read.items():
        limits = limits_of_family(config, language, primary, manager)
        if sets_a_limit(config, language) or limits != with_effect(project, family):
            found[family] = limits
        if manager is not None and every_off is not False:
            from .core_class_methods import OFF_BY_DEFAULT
            if family in OFF_BY_DEFAULT:
                found.setdefault(family, {})["max_class_methods"] = limits["max_class_methods"]
    return found


def project_limits(config: Dict, primary: Optional[str], manager=None) -> Dict:
    """The limits in effect for the shared rules (THRESHOLD_KEYS) of a project whose primary language is primary: the
    shared values over the primary family's built-in ones, as the project's thresholds report them; manager: the
    ConfigManager of the rules, whose rules as written give the limit of methods per class (config_class_methods.sized;
    None: the settings alone)"""
    from .config_class_methods import sized
    return sized(config.get("size") or {}, language_family(primary) if primary else None, manager,
                 shared_only=True).thresholds()


def limits_of_family(config: Dict, language: str, primary: Optional[str], manager=None) -> Dict:
    """The limits in effect of a file of language (no per-path level) with an effect for its family: its effective
    rules over its family's built-in values; manager as project_limits"""
    from .config_class_methods import sized
    family = language_family(language)
    return with_effect(sized(effective_rules(config, language, primary).get("size") or {}, family, manager)
                       .thresholds(), family)


def other_family_limits(recorded: Dict, config: Dict, paths, scanning, manager=None) -> List[str]:
    """The families (family_label) whose limits differ from those a baseline recorded (its thresholds' by_family),
    among the families read (scanned_families of the project's source files, paths); manager as families_limits"""
    before = recorded.get(BY_FAMILY) or {}
    now = families_limits(config, scanned_families(paths, scanning), scanning.reach_language, manager)
    return [family_label(family) for family in FAMILY_NAMES if before.get(family) != now.get(family)]


def family_rules(config: Dict, language: str) -> Dict:
    """The rules of the language's family written under languages (normalized), {} when it has none"""
    return dict((config.get("languages") or {}).get(language_family(language)) or {})


# The words of a shared soft threshold a family's files do not read, in a project that reads more than one family (main's
# single note has no place for a family: the family is named after the limit; the lead's ruling 2 after the second
# look at design A), one wording for every result and rules check (ruling 4 after the third look); in a project of one
# family, where it lies below no family's limit, and where it is no positive integer, main's own words
SOFT_UNUSED = "size.{soft} should be a positive integer less than {limit_key} ({limit}), ignored"
SOFT_UNUSED_FOR_FAMILY = ("size.{soft} should be a positive integer less than {limit_key} ({limit}) for the family "
                          "{family}, ignored for that family's files")


# What a shared soft threshold dropped at load adds to main's words (the designer's ruling 9 and his third version,
# section 11: a dropped threshold says which limits it was judged against and where they came from; always, by the
# lead's ruling 5 after the independent look): the one limit, or the largest of those compared
JUDGED_AGAINST = " (judged against {limits})"
JUDGED_AGAINST_LARGEST = " (judged against the largest of: {limits})"


def judged_against(compared: List[Tuple[int, str]], raised: bool) -> str:
    """The words a drop adds for the limits compared ((value, source), shared_soft_limits'): JUDGED_AGAINST for main's
    limit alone, JUDGED_AGAINST_LARGEST where a family's own limit raised it (raised)"""
    limits = ", ".join(f"{value} from {source}" for value, source in compared)
    return (JUDGED_AGAINST_LARGEST if raised else JUDGED_AGAINST).format(limits=limits)


def shared_soft_limits(config: Dict, languages, limit_key: str,
                       shared_name: Optional[str] = None) -> Tuple[int, List[Tuple[int, str]], bool]:
    """The limit a shared soft threshold is judged against when the rules are read, with what it was taken from:
    (limit, [(value, source)] of the limits compared, whether a family's own written limit raised it). The lead's
    reading (a) of the designer's ruling 9 (2026-12-14): main's limit - the shared limit written, else the largest
    built-in value (config_keys.size_default) among the families of the project's languages (manager.languages; python
    where there are none) - raised by a family's own written limit above it (a languages section or a family file,
    family_source), never lowered by one. Only the families of the project's languages can raise it: a family that
    is read but outside the project's languages does not (the lead's ruling 8; this piece reports the two sets,
    judged_sets_lines, and does not unify them). So pinning holds (a family's own value, not the table, keeps a
    threshold below it), and no project judged against main's limit loses a threshold it kept. The sources: the shared file (as
    rules_source names it, shared_name), "built-in defaults of <family>", a family's own source"""
    from .config_keys import size_default
    shared = config.get("size") or {}
    written = config.get("languages") or {}
    families = dict.fromkeys(language_family(name) for name in languages or ()) or {"python": None}
    if limit_key in shared:
        basis, source = shared[limit_key], source_name(shared_name)
    else:
        values = {family: size_default(limit_key, family) for family in families}
        basis = max(values.values())
        source = f"{BUILT_IN_RULES} of {next(family for family, value in values.items() if value == basis)}"
    compared, raised = [(basis, source)], False
    for family in families:
        value = ((written.get(family) or {}).get("size") or {}).get(limit_key)
        if _positive(value) and value > basis:
            compared.append((value, family_source(config, family, shared_name)))
            raised = True
    return max(value for value, _ in compared), compared, raised


def shared_soft_limit(config: Dict, languages, limit_key: str) -> int:
    """main's limit for a shared soft threshold, the number say_wrong_soft names for a value that is no positive
    integer (part A's ruling 10, kept by the lead's reading (a)): the shared limit written, else the largest built-in
    value among the families of the project's languages; a family's own written limit does not enter it"""
    from .config_keys import size_default
    shared = config.get("size") or {}
    if limit_key in shared:
        return shared[limit_key]
    families = dict.fromkeys(language_family(name) for name in languages or ()) or {"python": None}
    return max(size_default(limit_key, family) for family in families)


def _shared_name(manager) -> Optional[str]:
    """The shared rules file as rules_source names it, while the rules are being read (rules_source itself reads
    them): the project-relative path of loaded_from, or the path as given; None without one"""
    loaded = getattr(manager, "loaded_from", None)
    if loaded is None:
        return None
    inside = manager.path_in_project(loaded) if hasattr(manager, "path_in_project") else None
    return inside if inside is not None else str(loaded)


def judge_shared_soft(config: Dict, manager, warn, pending) -> None:
    """The one judgement of the soft thresholds of size against limits when the rules are read, called by the loader
    once the family rules are read (the normalizing tests only that a value is a positive integer): main's load-time
    rule with design A's built-in values where main read its one default (the lead's ruling 10 after the sixth look).
    The shared size section's against shared_soft_limits (the shared limit written, else the largest built-in value
    among the families of the project's languages - manager.languages, a ConfigManager made without them reading its
    language, python by default - raised by a family's own written limit above it, never lowered by one: the lead's
    reading (a) of the designer's ruling 9); an entry's that the entry gives no limit of the same kind for against
    entry_soft_limits (_judge_entry_soft), the shared level's limit or a family's written one (RW1). Where a family's
    own limit is not above a kept threshold, the per-family warning and note say so (soft_unused_for_families); the
    check itself reads limits_of_family. A value that is no positive integer is said in main's words with main's
    number (say_wrong_soft, shared_soft_limit); one not below its limit is dropped in main's words followed by the
    limits it was compared with and where each came from (judged_against; the lead's ruling 5: always; rules check
    gives both as errors, every result as notes). An entry's
    words about a shared soft threshold not below its own limit are said only where the threshold is kept. Each word is
    said at the place the normalizing reserved for it (config_size.said_at; ruling 7 after the fourth look). warn: the
    loader's warning"""
    from .config_keys import SIZE_SOFT_KEYS
    from .config_size import said_at
    primary, reach = say_wrong_soft(config, manager, warn, pending)
    shared = config.get("size") or {}
    for soft, limit_key in SIZE_SOFT_KEYS:
        if soft in shared:
            limit, judged, raised = shared_soft_limits(config, manager.languages, limit_key, _shared_name(manager))
            if not shared[soft] < limit:
                message = SOFT_UNUSED.format(soft=soft, limit_key=limit_key, limit=limit) + judged_against(judged, raised)
                said_at(pending.places.get(soft), lambda message=message: warn(message))
                del shared[soft]
    _judge_entry_soft(config, primary, reach, warn, pending)
    kept = config.get("size") or {}
    for soft, value, say, place in pending.inherited:
        if kept.get(soft) == value:
            said_at(place, say)


def say_wrong_soft(config: Dict, manager, warn, pending) -> Tuple[str, str]:
    """The words of each shared soft threshold that is no positive integer (pending.wrong, dropped by the normalizing),
    at their reserved places, with the number a drop would name (shared_soft_limit), and of each such entry's
    (pending.entry_wrong) in main's words (entry_soft_limits); the first step of
    judge_shared_soft, and what the loader says where the load fails before the judgement, so that they are not lost
    (review5 L2). Once only (pending.wrong_said). Returns (primary language, reach language)"""
    from .config_size import said_at
    primary = manager.language or "python"
    reach = manager.reach_language or primary
    if not getattr(pending, "wrong_said", False):
        pending.wrong_said = True
        from .config_size import soft_words  # each with its key, value and place (config_keys.wrong; line A1)
        for soft, limit_key, place, data in pending.wrong:
            limit = shared_soft_limit(config, manager.languages, limit_key)
            message = soft_words(SOFT_UNUSED.format(soft=soft, limit_key=limit_key, limit=limit), data, limit_key,
                                 limit)
            said_at(place, lambda message=message: warn(message))
        from .config_size import ENTRY_SOFT_WORDS, families_too
        for where, key, limit_key, place, data in pending.entry_wrong:  # an entry's, in main's words
            limit, others = entry_soft_limits(config, primary, reach, limit_key)  # (_judge_entry_soft)
            message = soft_words(ENTRY_SOFT_WORDS.format(where=where, key=key, limit_key=limit_key, limit=limit,
                                                         others=families_too(limit_key, others)), data, limit_key,
                                 limit, families_too(limit_key, others))
            said_at(place, lambda message=message: warn(message))
    return primary, reach


def entry_soft_limits(config: Dict, primary: str, reach: str, limit_key: str) -> Tuple[int, List[int]]:
    """The limits an entry's soft threshold that the entry gives no limit of the same kind for is judged against, main's
    two (RW1): the shared level's limit (the shared limit written, else the primary family's built-in value,
    config_keys.size_default, where main read its one default; the lead's ruling 10 after the sixth look) and the
    limits the families' rules (a languages section or a family file) write for limit_key, sorted (limits_of_family of
    those families, which is the written value). It differs from the shared level's (shared_soft_limit) because main
    judged the two levels so, and the head keeps main's verdicts (rulings 9 and 10)"""
    from .config_keys import size_default
    from .languages import LANGUAGE_NAMES
    shared = config.get("size") or {}
    limit = shared[limit_key] if limit_key in shared else size_default(limit_key, language_family(primary))
    written = config.get("languages") or {}
    others = sorted(limits_of_family(config, next(name for name in LANGUAGE_NAMES if language_family(name) == family),
                                     reach)[limit_key]
                    for family in FAMILY_NAMES if limit_key in ((written.get(family) or {}).get("size") or {}))
    return limit, others


def _judge_entry_soft(config: Dict, primary: str, reach: str, warn, pending) -> None:
    """judge_shared_soft's judgement of an entry's soft threshold that the entry gives no limit of the same kind for, as
    main judged it (the lead's ruling 9 after the fifth look at design A): against entry_soft_limits, the shared
    level's limit or a family's written one; dropped where it lies below none of them, in main's words
    (config_size.ENTRY_SOFT_WORDS with families_too), from every list that holds the entry (size.overrides, and the
    top-level overrides list whose size keys it holds, found by the entry itself and its own pattern object); one
    that is no positive integer is said in the same words by say_wrong_soft"""
    from .checkers.size import OverridesPattern
    from .config_size import ENTRY_SOFT_WORDS, families_too, said_at
    for where, key, limit_key, entry, value, place, _data in pending.entries:
        limit, others = entry_soft_limits(config, primary, reach, limit_key)
        if value >= max([limit, *others]):  # not below any limit: dropping it checks as much (no refusal)
            message = ENTRY_SOFT_WORDS.format(where=where, key=key, limit_key=limit_key, limit=limit,
                                              others=families_too(limit_key, others))
            said_at(place, lambda message=message: warn(message))
            pattern = entry["pattern"]
            for listed in ((config.get("size") or {}).get("overrides"), config.get("overrides")):
                for item in listed if isinstance(listed, list) else ():
                    if item is entry or (isinstance(pattern, OverridesPattern) and isinstance(item, dict)
                                         and item.get("pattern") is pattern):
                        item.pop(key, None)


def soft_unused_for_families(config: Dict, reach_language, read: Callable[[], Dict[str, str]]) -> List[str]:
    """The words (SOFT_UNUSED_FOR_FAMILY) of each shared soft threshold that a family's files do not read, one per
    threshold and family, for every family whose files the check reads (read(): family -> the language of its first
    file, asked only where the shared rules write a soft threshold), each against that family's limit in effect
    (limits_of_family), whether or not the family is one of the project's languages; a family whose own rules write
    the threshold is not reached. The one source of the note of every result (soft_unused_notes) and of rules check's
    warning per family (config_lint_languages): the lead's rulings 4 and 6 after the third and fourth looks"""
    from .config_keys import SIZE_SOFT_KEYS
    shared = config.get("size") or {}
    softs = [(soft, limit_key) for soft, limit_key in SIZE_SOFT_KEYS if _positive(shared.get(soft))]
    if not softs:
        return []
    families = read()
    found = []
    for soft, limit_key in softs:
        for family in (name for name in FAMILY_NAMES if name in families):
            language = families[family]
            if soft in (family_rules(config, language).get("size") or {}):
                continue
            limit = limits_of_family(config, language, reach_language)[limit_key]
            if not shared[soft] < limit:
                found.append(SOFT_UNUSED_FOR_FAMILY.format(soft=soft, limit_key=limit_key, limit=limit,
                                                           family=family_label(family)))
    return found


# The designer's ruling 10 (his third version, section 11): the load-time judge of a shared soft threshold takes the
# families of the project languages, the per-family warning the families whose files are read; this piece does not
# unify the two sets, it names the families in one set only
JUDGED_SETS_LINE = ("size.{soft} is judged when the rules are read for the families of the project languages and "
                    "warned for each family whose files are read; {differ}")


def judged_sets_lines(config: Dict, languages, read: Callable[[], Dict[str, str]]) -> List[str]:
    """One JUDGED_SETS_LINE per shared soft threshold written, where the two sets of families differ: the families of
    the project's languages (languages; python where there are none, as shared_soft_limits) and those whose files the
    check reads (read)"""
    from .config_keys import SIZE_SOFT_KEYS
    shared = config.get("size") or {}
    softs = [soft for soft, _ in SIZE_SOFT_KEYS if _positive(shared.get(soft))]
    if not softs:
        return []
    judged = set(language_family(name) for name in languages or ()) or {"python"}
    warned = set(read())
    parts = [f"in the {which} set only: {', '.join(family_label(f) for f in FAMILY_NAMES if f in only)}"
             for which, only in (("first", judged - warned), ("second", warned - judged)) if only]
    return [JUDGED_SETS_LINE.format(soft=soft, differ="; ".join(parts)) for soft in softs] if parts else []


def _positive(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def soft_unused_notes(manager, warn, read: Callable[[], Dict[str, str]]) -> None:
    """The note of every result and the loader's warning (warn, config_not_read.loader_warning) for each message of
    soft_unused_for_families (read: the families whose files the check reads); called once per load by Headrace (the
    ones read by no family of the project's languages the loader has dropped)"""
    for message in soft_unused_for_families(manager.config, manager.reach_language or manager.language, read):
        warn(message)
