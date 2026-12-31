"""
Core languages - the checkers of each language family, built from the effective rules of the language (a mixin of
CoreChecker; step D1 of rules per language, rulings M2, L1 and L2)

Every check of a file takes its settings from config_family.effective_rules for the file's language. A family without
rules of its own (languages) is checked by the checkers built for the shared rules, as before; the files of the
primary family by the checkers of the primary family's effective rules (CoreChecker's public attributes); the files of
another family that has a rule of its own for a check by a checker built for it, once per family. Naming, dependency
and duplication checkers stay per language (CoreChecker._checkers_for), as before.
"""

from typing import Any, Dict, Optional, Tuple

from .checkers.coverage import TestCoverageChecker
from .checkers.patterns import ForbiddenPatternChecker
from .checkers.size import WITHIN_RANGE, SizeChecker
from .config_class_methods import sized
from .checkers.unused_imports import UnusedImportsChecker
from .config_family import BY_FAMILY, effective_rules, family_rules, sets_a_limit, source_name, with_effect
from .config_path_rules import EffectiveRules, rules_for_path
from .config_keys import THRESHOLD_KEYS
from .checkers.base import RULE
from .config_sources import RULE_ID, RULE_SOURCE, key_source, per_path_source, rule_id, rule_path
from .languages import language_family

# The sections each family checker reads (the R structure checker and the patterns read the r section as well)
_SECTIONS = {"size": ("size",), "test": ("test_presence",), "pattern": ("forbidden_patterns", "r"),
             "unused": ("unused_imports",), "r": ("r",)}


class FileSizes:
    """The size settings of each file (CoreChecker.file_sizes): for_path(rel) is the size checker of the file's
    language family with the file's size.overrides entry laid over it, and that entry's pattern, as
    SizeChecker.for_path gives them; override_patterns are the patterns of size.overrides (shared by every family)"""

    def __init__(self, core):
        self._core = core

    def for_path(self, rel: str):
        return self._core.size_checker_of(rel).for_path(rel)

    @property
    def override_patterns(self):
        return self._core.shared_size_checker.override_patterns


class _CoreLanguages:
    """CoreChecker's rules and checkers per language (see the module docstring)"""

    def rules_for_language(self, language: str) -> Dict:
        """The effective rules of a file of language (config_family.effective_rules), worked out once per language"""
        cache = self.__dict__.setdefault("_rules_by_language", {})
        if language not in cache:
            cache[language] = effective_rules(self.config, language, self.reach_language)
        return cache[language]

    def _init_family_checkers(self, rules_source: str) -> None:
        """The shared checkers (as before), the primary family's (the public attributes), and the project thresholds"""
        config, primary = self.config, self.language
        # the shared size settings over the primary family's built-in limits (each family has its own, design A), its
        # limit of methods per class the one answer of the project level (config_class_methods.sized)
        self.shared_size_checker = sized(config.get("size", {}), language_family(primary), self.config_manager,
                                         shared_only=True)
        # the shared test-file checker's language decides the reach of test_presence.patterns (reach_language)
        self._shared = {"size": self.shared_size_checker, "test": self._build("test", config, self.reach_language),
                        "pattern": self._build("pattern", config, primary),
                        "unused": UnusedImportsChecker(config.get("unused_imports", {}))}
        self._by_family: Dict[Tuple[str, str], Any] = {}
        self.size_checker = self.checker_of(primary, "size")
        self.test_checker = self.checker_of(primary, "test")
        self.pattern_checker = self.checker_of(primary, "pattern")
        self.unused_imports_checker = self.checker_of(primary, "unused")
        # Reported with every check result whose file has no thresholds of its own (see CheckResult.thresholds)
        self.thresholds: Dict[str, Any] = self.shared_size_checker.project_thresholds(rules_source)
        self._rules_source = rules_source
        self.file_sizes = FileSizes(self)

    def _own(self, language: Optional[str], kind: str) -> bool:
        """Whether the family of language has a rule of its own that the checker of kind reads"""
        own = family_rules(self.config, language) if language else {}
        return any(section in own for section in _SECTIONS[kind])

    def checker_of(self, language: Optional[str], kind: str):
        """The checker of kind (size, test, pattern, unused, r) for a file of language: one built for its family's
        effective rules when the family's rules (languages) set what that checker reads, or for size when the family is
        not the primary one (its built-in limits are its own, design A), else the one of the shared rules (None: a
        file of no language). The primary family's is the public attribute (size_checker, ...)."""
        family = language_family(language) if language else None
        # the size checker: a family's built-in limits are its own (the checker the shared one is, not its kind's name)
        other = (self._shared.get(kind) is self.shared_size_checker and family is not None
                 and family != language_family(self.language))
        if family is None or not (self._own(language, kind) or other):
            return self._r_shared() if kind == "r" else self._shared[kind]
        if (family, kind) not in self._by_family:
            self._by_family[(family, kind)] = self._build(kind, self.rules_for_language(language), language)
        return self._by_family[(family, kind)]

    def _build(self, kind: str, rules: Dict, language: str):
        if kind == "size":
            return sized(rules.get("size", {}), language_family(language), self.config_manager)
        if kind == "test":
            return TestCoverageChecker(self.project_path, language, rules.get("test_presence", {}),
                                       gitignore=self.gitignore)
        if kind == "unused":
            return UnusedImportsChecker(rules.get("unused_imports", {}))
        if kind == "r":
            from .checkers.r_structure import RStructureChecker
            from .config_r import r_settings
            return RStructureChecker(r_settings(rules), self.project_path)
        checker = ForbiddenPatternChecker(rules.get("forbidden_patterns"), r=rules.get("r"))
        if self.scope and "cpp" in {language_family(name) for name in self.languages}:
            checker.cpp_disk_definitions = self._cpp_disk_definitions
        return checker

    def _r_shared(self):
        """The checker of the r section for the shared rules, created on first use"""
        if "r" not in self._shared:
            self._shared["r"] = self._build("r", self.config, self.language)
        return self._shared["r"]

    def size_checker_of(self, rel: Optional[str]) -> SizeChecker:
        """The size checker of the file at rel (its language family's; the shared one for a file of no language)"""
        return self.checker_of(self.language_of(rel) if rel is not None else None, "size")

    def naming_checker_at(self, language: str, rel: Optional[str], checker):
        """The naming checker of the file at rel: checker (the language's, CoreChecker._checkers_for), or under an
        entry of the top-level overrides list that writes a naming key (config_overrides.naming_entry) one built for
        the language's naming rules with the entry's style keys laid over them, whose findings name the entry (D7);
        one per language and entry"""
        from .checkers.naming import NamingChecker
        from .config_overrides import SourcedNaming, naming_entry, naming_overlaid
        entry = naming_entry(self.config, rel)
        if entry is None:
            return checker
        cache = self.__dict__.setdefault("_naming_by_entry", {})
        key = (language, entry["pattern"].index)
        if key not in cache:
            naming = naming_overlaid(dict(self.rules_for_language(language).get("naming") or {}), entry)
            cache[key] = SourcedNaming(NamingChecker(naming, language, self.project_path), entry)
        return cache[key]

    def rules_for(self, rel: str) -> EffectiveRules:
        """The effective rules of the file at the project-relative path rel, with the source of every value
        (config_path_rules.rules_for_path: the one composition of the four levels); for a file whose methods per class
        runs off by default, size.max_class_methods is the limit the check uses (None while it is off: O2)"""
        language = self.language_of(rel)
        found = rules_for_path(self.config, rel, language, self.reach_language, self._rules_source)
        limit = self._class_limit(rel, language) if language else {}
        if limit:
            found = found._replace(rules={**found.rules, "size": {**(found.rules.get("size") or {}), **limit}})
        return found

    def _thresholds_of(self, checked: Optional[str]) -> Dict:
        """The thresholds a check result reports: those of the file the checks ran on (checked; its family's, and its
        own under size.overrides, SizeChecker.file_thresholds), with sources (the source of each value,
        rules_for) when its family's rules set a limit (design 0.3.3, decision 13); the project's for a result no
        check ran for (checked None)"""
        language = self.language_of(checked) if checked is not None else None
        sizes = self.checker_of(language, "size")
        project = self.thresholds if sizes is self.shared_size_checker else sizes.project_thresholds(self._rules_source)
        thresholds = sizes.file_thresholds(checked, project)
        if language is not None:
            thresholds.update(self._class_limit(checked, language))
        if language is not None and sets_a_limit(self.config, language):
            sources = self.rules_for(checked).sources
            thresholds["sources"] = {key: self._key_source(f"size.{key}", sources) if thresholds[key] is not None
                                     else source_name(None) for key in THRESHOLD_KEYS if key in thresholds}
        return thresholds

    def directory_thresholds(self, read: Optional[Dict[str, str]] = None) -> Dict:
        """The thresholds of a result for more than one file (check <dir>, design 0.3.3, decisions 14 and 15): the
        shared values with the project's source, as every project-level output shows them (designer's answer A5),
        and under BY_FAMILY, for each family the project reads (read, family -> language) whose rules write a limit or
        whose limits differ from the project's (its built-in values, design A, ruling 13), its limits in effect with an
        effect for it and the source of each, as a file of the family reports it; the one data set of the JSON key and
        of the text output's family lines"""
        shown = dict(self.thresholds)
        entries = {}
        for family, language in (read or {}).items():  # the families the project reads (config_family.families_read)
            limits = with_effect({**self.checker_of(language, "size").thresholds(), **self._class_limit(None, language)},
                                 family)
            if not sets_a_limit(self.config, language) and limits == with_effect(
                    {key: shown.get(key) for key in limits}, family):
                continue
            # every value with the source a file of the family (under no override) reports for it (answer G2)
            sources = rules_for_path(self.config, None, language, self.reach_language, self._rules_source).sources
            entries[family] = {**limits, "sources": {key: self._key_source(f"size.{key}", sources)
                                                     if limits[key] is not None else source_name(None)
                                                     for key in limits}}
        if entries:
            shown[BY_FAMILY] = entries
        return shown

    def _class_limit(self, rel: Optional[str], language: str) -> Dict[str, Optional[int]]:
        """{max_class_methods: the limit in effect} for a file of a language whose methods-per-class check runs off by
        default (None while it is off: the designer's reading 3 of 2026-12-05, "thresholds.max_class_methods becomes
        null while the check is off"); {} for the other languages, whose size checker's value stands"""
        from .core_class_methods import limit_for, runs_off_by_default
        return {"max_class_methods": limit_for(self, rel, language)} if runs_off_by_default(language) else {}

    def _key_source(self, path: str, sources: Dict[str, str], language: Optional[str] = None,
                    entry: Optional[str] = None) -> str:
        """The source of the key path for a file whose rules give sources (config_sources.key_source, the one function
        thresholds.sources, the view of rules check and rule_source read)"""
        return key_source(self.config, path, sources, self._rules_source,
                          family=language_family(language) if language else None, entry=entry,
                          defaulted=("layers",) if getattr(self, "default_layers", False) else ())

    def _level_sources(self, language: Optional[str]) -> Dict[str, str]:
        """The sources of the rules of a file of language without a per-path level (rules_for_path with no path),
        worked out once per language"""
        cache = self.__dict__.setdefault("_sources_by_language", {})
        if language not in cache:
            cache[language] = rules_for_path(self.config, None, language, self.reach_language,
                                             self._rules_source).sources
        return cache[language]

    def rule_source_of(self, rel: Optional[str], key: str, entries: Tuple[str, ...] = (),
                       language: Optional[str] = None, path_entries: Optional[Dict] = None) -> str:
        """The source of the rule a checker stated for a finding of the file at rel (key and entries, checkers.base.
        ruled; config_sources): the sources of its language's rules, with the entry of the per-path level that sets the
        key (path_entries, section -> the entry that applies to rel, path_entries_of; rel None: no path level)"""
        path = rule_path(key)
        if language is None:
            language = self.language_of(rel) if rel else self.language
        if language is None and path.startswith("r."):  # a project finding of the r section: the R family's rules
            language = "r"
        section, _, name = path.partition(".")
        by_entry = per_path_source(section, name, path_entries, self._rules_source) if rel and path_entries else None
        return by_entry or self._key_source(path, self._level_sources(language), language,
                                            entries[-1] if entries else None)

    def path_entries_of(self, rel: Optional[str]) -> Dict:
        """The entries of the per-path level that apply to the file at rel, by section (size: of overrides or of
        size.overrides; naming: of overrides), looked up once per file"""
        from .config_overrides import NAMING, SIZE, naming_entry
        if not rel:
            return {}
        return {SIZE: self.size_checker_of(rel).override_entry(rel), NAMING: naming_entry(self.config, rel)}

    def name_rules(self, violations, rel: Optional[str], language: Optional[str] = None) -> None:
        """Each finding a rule makes (one the checker stated a rule on, checkers.base.ruled) gets rule_id, written from
        the statement, and rule_source, the source of its rule for the file at rel (rule_source_of); both placed
        after its baseline marks (the designer's answer 2). The entries of the per-path level are looked up once"""
        entries_of_path = None
        for violation in violations:
            stated = violation.__dict__.pop(RULE, None)
            if stated is None:
                continue
            if entries_of_path is None:
                entries_of_path = self.path_entries_of(rel)
            key, entries = stated
            violation.__dict__.pop(RULE_ID, None)
            violation.__dict__.pop(RULE_SOURCE, None)
            violation.rule_id = rule_id(key, entries)
            violation.rule_source = self.rule_source_of(rel, key, entries, language, entries_of_path)
            if WITHIN_RANGE in violation.__dict__:  # the key added last stays last (design A; the designer's rule 4)
                violation.__dict__[WITHIN_RANGE] = violation.__dict__.pop(WITHIN_RANGE)

    def refresh_test_checkers(self) -> None:
        """Refresh the test file index of every test-file checker (Headrace.invalidate_cache)"""
        for checker in [self._shared["test"], *(c for (_, kind), c in self._by_family.items() if kind == "test")]:
            checker.refresh()
