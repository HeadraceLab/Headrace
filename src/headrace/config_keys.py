"""
Config keys - the one table of the keys of the rules file and of .headrace/enforcement.json (step D0 of rules per
language; brief cfg of 2026-11-23)

ROWS holds one row for every key of the rules file down to the leaf, the keys of list entries included (written
with [], such as layers[].name): the path; the kind of the value, as far as today's validators tell kinds apart; the
default, or a mark (PER_LANGUAGE, UNSET, REQUIRED, INHERITED, SECTION, DETECTED, RULE_POSITION, COMMAND_NAME, Follows); whether the
key is shared only or may be set per language (SHARED, LANGUAGE); the language families it has an effect for, read
from the checkers; and the heading of the section of CONFIG.md that documents it; the files the key may be written in
(the rules file, .headrace/enforcement.json, or both: the enforcement section), the choices of a key of a few words,
and whether the key is a blocking switch of the gate. The lists of keys that rules check and the loader use are
derived from it (children, the tuples below); the validators stay where they are, and the columns scope and families
decide which keys family rules may hold and have an effect for (family_keys, config_family_levels.source_keys, the
family rules of config_family). tests/test_config_keys.py and tests/test_config_keys_conformance.py hold the table to
the program and to CONFIG.md.

This module imports only languages.py (and log, the foundation, inside wrong), so the configuration modules and the
checkers can all import it.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator, NamedTuple, Optional, Tuple

from .language_table import FAMILY_ROW, family_row
from .languages import FAMILY_NAMES
from .config_keys_instructions import (ALWAYS, DIRECTION_KINDS, DIRECTIONS, GATE, IF_NOT_DEFAULT,  # noqa: F401
                                     INSTRUCTIONS_VALUES, LEVEL, LIMIT, NEVER, OTHER, STATED_BY_MAIN, SWITCH,
                                     _DIRECTION, derived_instructions, direction)  # (moved there, re-exported)

# The name of the built-in source of the rules, as thresholds.source and every source string give it (ConfigManager.
# rules_source, config_family.source_name)
BUILT_IN_RULES = "built-in defaults"
# The levels of a finding, in the order every listing of findings shows them
LEVELS = ("error", "warning", "info")
# The language families, in the order of the languages (js for JavaScript and TypeScript, jvm for Java and Kotlin)
FAMILIES: Tuple[str, ...] = FAMILY_NAMES
ALL_FAMILIES = FAMILIES
SHARED, LANGUAGE = "shared", "language"


class _Mark:
    """A default that is not a value: its name says what applies"""

    def __init__(self, name: str):
        self.name = name

    def __repr__(self) -> str:
        return self.name


PER_LANGUAGE = _Mark("per language")  # each language's own value (checkers.naming, checkers.coverage, core_cycles)
UNSET = _Mark("not set")  # the key is absent: nothing is set, no check of it runs
REQUIRED = _Mark("required")  # a list entry without the key is skipped
INHERITED = _Mark("inherited")  # the value of the enclosing setting (size for an override, the section for a pattern)
SECTION = _Mark("the defaults of its keys")  # a section: each key has its own default
DETECTED = _Mark("detected")  # the project's languages are detected
DEFAULT_ENFORCEMENT_RULES = _Mark("the default enforcement rules")  # the three rules of EnforcementLayer.DEFAULT_RULES
RULE_POSITION = _Mark("rule_<n>")  # an enforcement rule's name: rule_ and its position in the list (rule_1)
COMMAND_NAME = _Mark("the file name of the command's first element")  # second_opinion.name (config_second_opinion)

# The newest format of the rules file this Headrace reads: the value of its version key, which is 1 where it is not
# written (config_version; the designer's reply of 2026-11-24, Q7)
FORMAT_VERSION = 1

# The files a key may be written in: the rules file (and the family files beside it), and .headrace/enforcement.json,
# which holds the enforcement section (read in place of the rules file's) and safe_write (brief cfg, item 1)
RULES_FILE, ENFORCEMENT_FILE = "rules.yaml", "enforcement.json"


class Follows(NamedTuple):
    """A default that is the value of another key"""
    path: str


# The kinds of value, in the words of the validators
KINDS = frozenset((
    "mapping", "list", "style", "strings", "positive int", "soft limit", "level", "level or kinds", "bool", "score",
    "test patterns", "names", "globs", "glob", "layer pattern", "layer names", "packages", "text", "string", "regex",
    "pattern languages", "checks", "language names", "project path", "any", "check type", "threshold", "extensions",
    "family rules",  # the languages section: each family's rules, the keys a family file may hold
    "globs with exclusions",  # scope: globs, and the entries that start with ! (the designer's answer 36)
    "optional limit",  # a positive integer; not set: no check (size.max_nesting, the designer's answer 24)
    "argument list",  # 1 to 32 non-empty strings, a program and its arguments, never a shell line (answer 40)
    "source name",  # the name a second opinion's findings carry: 1 to 40 letters, digits, ".", "_", "-" (answer 40)
    "range percent",  # an integer from 0 to 50: the range above a size limit (size.range_percent, design A)
    "import roots",  # directories of the project, or {files, roots} for a part of it (import_roots, row C07-5)
    "first names",  # the first names of imports (installed_names)
    "baseline path",  # a project path outside the Git directory whose name ends in .json (baseline.baseline_path, R-B)
))

# Which reader of the configuration validates each top-level section (and so every key below it)
LOADERS = {
    "rules": "ConfigManager._normalize (config_normalize, config_r)",
    "scan": "ConfigManager.get_scan_config",
    "languages": "ConfigManager.get_languages",
    "baseline": "baseline.baseline_setting, at each use",
    "enforcement": "config_enforcement.load_enforcement_config (a rule: config_enforcement_keys.normalized_rule)",
    "safe_write": "config_enforcement_keys.load_safe_write (at a write: enforcement_policy._allowed_extensions)",
    "version": "config_version.format_version (from ConfigManager._load_config)",
    "none": "read by nothing",
}
_LOADER_OF = {"scan": "scan", "language": "languages", "baseline": "baseline", "enforcement": "enforcement",
              "project": "none", "safe_write": "safe_write", "version": "version"}


# The reach of a per-language key (design 0.3, section 2.2): which families the shared file's value reaches, measured
# on main and pinned by tests/test_config_keys_reach.py
PRIMARY, PRIMARY_PY_JS, ALL_REACH = "primary", "primary+py/js", "all"
REACHES = (PRIMARY, PRIMARY_PY_JS, ALL_REACH)


# The list mode of a list of a per-language section (design 0.3, section 2.3): a family's list replaces the shared one;
# custom merges by id; a suppressing list replaces, or keeps the shared entries with {append: [...]} in family rules;
# test_presence.patterns takes {append: [...]} at every level: a built-in lookup lies below the shared one (4.2)
REPLACE, MERGE_BY_ID, APPEND, APPEND_EVERY_LEVEL = "replace", "merge by id", "replace or append", "every level"
LIST_MODES = (REPLACE, MERGE_BY_ID, APPEND, APPEND_EVERY_LEVEL)
_LIST_KINDS = ("list", "strings", "test patterns", "names")


class Key(NamedTuple):
    """One row of the table"""
    path: str
    kind: str
    default: Any
    scope: str
    families: Tuple[str, ...]
    doc: str
    reach: Optional[str] = None  # per-language keys outside a list entry: one of REACHES
    cache: bool = False  # a value a family sets would enter a scan cache or its signature: shared only (design 2.5, A4)
    list_mode: Optional[str] = None  # a list of a per-language section: one of LIST_MODES
    provenance: Tuple[str, ...] = ()  # where a result reports the source of the value (design 0.3, section 6)
    files: Tuple[str, ...] = (RULES_FILE,)  # the files the key may be written in (RULES_FILE, ENFORCEMENT_FILE)
    choices: Tuple[str, ...] = ()  # the values a key of a choice may take (check_type)
    # A blocking switch of the gate: a wrong value is read as blocking (the decision of 2026-11-25 on enforcement.json)
    blocking_switch: bool = False
    instructions: str = "never"  # whether the MCP instructions name the key: one of INSTRUCTIONS_VALUES (ruling Q9)
    # The families whose built-in default differs from default: ((family, default), ...); max_class_methods is not
    # set for the seven languages beyond Python (entry 4 of 2026-12-03; the lead's ruling NS12 A of 2026-12-07)
    family_defaults: Tuple[Tuple[str, Any], ...] = ()
    # What a wrong value does to the gate: TIGHTENS or LOOSENS (on_wrong below; design K1, line A1)
    on_wrong: str = ""

    def default_for(self, family: Optional[str]) -> Any:
        """The built-in default of the key for a file of family (None: the shared default)"""
        return dict(self.family_defaults).get(family, self.default)

    @property
    def loader(self) -> str:
        """The name of the reader that validates the key (a key of LOADERS)"""
        return _LOADER_OF.get(self.path.split(".")[0].removesuffix("[]"), "rules")


BUILT_IN_LAYERS = (
    {"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"]},
    {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": ["views"]},
    {"name": "repositories", "pattern": "src/repositories/**", "forbidden_dependencies": ["views", "services"]},
    {"name": "models", "pattern": "src/models/**", "forbidden_dependencies": []},
)

_ALL = FAMILIES
# The families whose reader checks the names of constants (the family rows' checks_constants: every family but R)
_CONSTANTS = tuple(family for family in FAMILIES if FAMILY_ROW[family].checks_constants)
_CONTAINERS = ("python", "js", "jvm")  # the families whose functions can be containers (nested named functions)
_COMMON_NAMES = ("python", "js", "go", "jvm", "rust")  # the families with lists of common names
S, L = SHARED, LANGUAGE

# The built-in size values of each language family, the one table of them (defragmentation part A, the lead's rulings
# 1 to 3 and 10 of 2026-12-12; design-A-limits-by-language-20261212): (lines per file, lines per function, methods per
# class). PROVISIONAL: each family's file value flags the share of its code files that 500 flags in the median family
# (the 92nd percentile, rounded up to 50) and its function value the 97th percentile of its functions (rounded up to
# 5), never below the values of before; Python's file value is a round 1000 below the measured 1250, and go, jvm, js
# and r rest on thin samples. UNSET: the methods-per-class check is off until a value is written (NS12); None: the
# family has no methods-per-class check. NO_FAMILY: a file of no family, and the class value reported for the
# families without a class check (the values of before). Every built-in size value is read from here (size_default)
FAMILY_SIZES = {
    "python": (1000, 70, 30), "js": (500, 50, UNSET), "go": (500, 65, None), "jvm": (500, 50, UNSET),
    "rust": (1100, 50, None), "php": (500, 50, UNSET), "csharp": (500, 70, UNSET), "swift": (500, 55, UNSET),
    "cpp": (850, 50, UNSET), "r": (650, 70, None),
}
NO_FAMILY_SIZES = (500, 50, 20)
_SIZE_LIMIT_NAMES = ("max_file_lines", "max_function_lines", "max_class_methods")
# The range above a size limit by default, in percent (size.range_percent, ruling 4): a count above the limit and
# within the range is an info finding; 0 gives the hard edge of before
DEFAULT_RANGE_PERCENT = 10
# The families of methods per class (language_checks: Python, and the class walk's off by default; held equal to the
# cells by tests/test_config_keys_checks.py), and the families whose built-in default is "not set" (NS12), read from
# the table
_CLASS_OFF = tuple(family for family, values in FAMILY_SIZES.items() if values[2] is UNSET)
_CLASSES = ("python",) + _CLASS_OFF

# The section headings of CONFIG.md
_LOAD, _LANG = "Error handling", "Project languages (`language`)"
_LAYERS, _PACKAGES = "2. Layers (`layers`)", "Forbidden packages"
_ALLOWED = "Allowed dependencies (`allowed_dependencies`)"
_START = "Where Python starts, and which names are installed (`import_roots`, `installed_names`)"
_NAMING, _SIZE, _OVERRIDES = "3. Naming (`naming`)", "4. Size limits (`size`)", "Per-path limits (`size.overrides`)"
_DUP, _CONTENT = "5. Duplicate detection (`duplication`)", "Duplicate bodies (`duplication.content`)"
_TESTS, _TEST_PATTERNS = "6. Test-file check (`test_presence`)", "Project test conventions (`patterns`)"
_ENF, _ENF_RULES = "8. Enforcement layer configuration (`enforcement.json`)", "Enforcement rules (`enforcement.rules`)"
_EXTENSIONS = "Additional extensions `safe_write` can write (`safe_write.allow_extensions`)"
_SCOPE_EXEMPTIONS = "10. Scope and exemptions (`scope`, `exemptions`)"
_PATTERNS, _CUSTOM = "11. Forbidden patterns (`forbidden_patterns`)", "Custom patterns (`custom`)"
_UNUSED, _SCAN, _R = "12. Unused imports (`unused_imports`)", "13. Scan settings (`scan`)", "14. R structure (`r`)"
_BASELINE = "15. Baseline of known findings (`baseline`, `.headrace/baseline.json`)"
_CYCLES = "16. Dependency cycles (`dependency_cycles`)"
_SECOND = "18. A second opinion (`second_opinion`)"

ROWS: Tuple[Key, ...] = tuple(Key(*fields) for fields in (
    ("version", "positive int", 1, S, _ALL, "The format version (`version`)"),
    ("layers", "list", list(BUILT_IN_LAYERS), S, _ALL, _LAYERS),
    ("layers[].name", "text", REQUIRED, S, _ALL, _LAYERS),
    ("layers[].pattern", "layer pattern", REQUIRED, S, _ALL, _LAYERS),
    ("layers[].forbidden_dependencies", "layer names", [], S, _ALL, _LAYERS),
    ("layers[].forbidden_packages", "packages", UNSET, S, _ALL, _PACKAGES),
    # one file of the layer may depend on one forbidden layer, with a reason (the designer's answer 39 of 2026-11-27)
    ("layers[].allowed_dependencies", "list", UNSET, S, _ALL, _ALLOWED),
    ("layers[].allowed_dependencies[].from", "project path", REQUIRED, S, _ALL, _ALLOWED),
    ("layers[].allowed_dependencies[].to", "text", REQUIRED, S, _ALL, _ALLOWED),
    ("layers[].allowed_dependencies[].reason", "text", REQUIRED, S, _ALL, _ALLOWED),
    ("naming", "mapping", SECTION, L, _ALL, _NAMING),
    ("naming.files", "style", PER_LANGUAGE, L, _ALL, _NAMING),
    ("naming.classes", "style", PER_LANGUAGE, L, _ALL, _NAMING),
    ("naming.functions", "style", PER_LANGUAGE, L, _ALL, _NAMING),
    ("naming.constants", "style", PER_LANGUAGE, L, _CONSTANTS, _NAMING),
    ("naming.macros", "style", "UPPER_SNAKE_CASE", L, ("cpp",), _NAMING),
    ("naming.namespaces", "style", "snake_case", L, ("cpp",), _NAMING),
    ("naming.enum_cases", "style", "PascalCase", L, ("php",), _NAMING),
    ("naming.variables", "style", "snake_case", L, ("r",), _NAMING),
    ("naming.ignore", "strings", UNSET, L, _ALL, _NAMING),
    ("naming.override_bases", "strings", UNSET, L, ("python",), _NAMING),
    ("size", "mapping", SECTION, L, _ALL, _SIZE),
    ("size.max_file_lines", "positive int", NO_FAMILY_SIZES[0], L, _ALL, _SIZE),
    ("size.max_function_lines", "positive int", NO_FAMILY_SIZES[1], L, _ALL, _SIZE),
    ("size.max_class_methods", "positive int", NO_FAMILY_SIZES[2], L, _CLASSES, _SIZE),
    # the nesting depth of a function; not set: no check (the designer's answer 24 of 2026-11-27)
    ("size.max_nesting", "optional limit", UNSET, L, _ALL, _SIZE),
    ("size.warn_file_lines", "soft limit", UNSET, L, _ALL, _SIZE),
    ("size.warn_function_lines", "soft limit", UNSET, L, _ALL, _SIZE),
    # the range above the three limits, in percent (not above max_nesting; ruling 4 of design A): after the keys of
    # before, as thresholds gives it
    ("size.range_percent", "range percent", DEFAULT_RANGE_PERCENT, L, _ALL, _SIZE),
    ("size.severity", "level or kinds", "warning", L, _ALL, _SIZE),
    ("size.container_severity", "level", "info", L, _CONTAINERS, _SIZE),
    ("size.max_score", "score", 100, S, _ALL, _SIZE),
    ("size.overrides", "list", UNSET, S, _ALL, _OVERRIDES),
    ("size.overrides[].pattern", "glob", REQUIRED, S, _ALL, _OVERRIDES),
    ("size.overrides[].reason", "string", UNSET, S, _ALL, _OVERRIDES),
    ("size.overrides[].max_file_lines", "positive int", INHERITED, S, _ALL, _OVERRIDES),
    ("size.overrides[].max_function_lines", "positive int", INHERITED, S, _ALL, _OVERRIDES),
    ("size.overrides[].max_class_methods", "positive int", INHERITED, S, _CLASSES, _OVERRIDES),
    ("size.overrides[].max_nesting", "optional limit", INHERITED, S, _ALL, _OVERRIDES),
    ("size.overrides[].warn_file_lines", "soft limit", INHERITED, S, _ALL, _OVERRIDES),
    ("size.overrides[].warn_function_lines", "soft limit", INHERITED, S, _ALL, _OVERRIDES),
    ("size.overrides[].range_percent", "range percent", INHERITED, S, _ALL, _OVERRIDES),
    ("size.overrides[].severity", "level or kinds", INHERITED, S, _ALL, _OVERRIDES),
    ("size.overrides[].container_severity", "level", INHERITED, S, _CONTAINERS, _OVERRIDES),
    ("duplication", "mapping", SECTION, L, _ALL, _DUP),
    ("duplication.enabled", "bool", True, L, _ALL, _DUP),
    ("duplication.severity", "level", "warning", L, _ALL, _DUP),
    ("duplication.skip_common_names", "bool", True, L, _COMMON_NAMES, _DUP),
    ("duplication.ignore", "strings", UNSET, L, _ALL, _DUP),
    ("duplication.max_score", "score", 20, S, _ALL, _DUP),
    ("duplication.content", "mapping", SECTION, S, _ALL, _CONTENT),
    ("duplication.content.enabled", "bool", Follows("duplication.enabled"), S, _ALL, _CONTENT),
    ("duplication.content.severity", "level", "info", S, _ALL, _CONTENT),
    ("duplication.content.min_lines", "positive int", 8, S, _ALL, _CONTENT),
    ("duplication.content.min_tokens", "positive int", 40, S, _ALL, _CONTENT),
    ("duplication.content.max_findings", "positive int", 10, S, _ALL, _CONTENT),
    ("duplication.content.include_tests", "bool", False, S, _ALL, _CONTENT),
    ("duplication.content.ignore", "strings", UNSET, S, _ALL, _CONTENT),
    ("test_presence", "mapping", SECTION, L, _ALL, _TESTS),
    # true, except for R files, which are checked only when enabled: true is written
    ("test_presence.enabled", "bool", PER_LANGUAGE, L, _ALL, _TESTS),
    ("test_presence.severity", "level", "info", L, _ALL, _TESTS),
    ("test_presence.patterns", "test patterns", PER_LANGUAGE, L, _ALL, _TEST_PATTERNS),
    ("unused_imports", "mapping", SECTION, L, ("python",), _UNUSED),
    ("unused_imports.enabled", "bool", False, L, ("python",), _UNUSED),
    ("unused_imports.severity", "level", "info", L, ("python",), _UNUSED),
    ("dependency_cycles", "mapping", SECTION, L, _ALL, _CYCLES),
    ("dependency_cycles.enabled", "bool", True, L, _ALL, _CYCLES),
    # each family's own level (core_findings, the cells of dependency_cycle; the designer's reply 5, Q1)
    ("dependency_cycles.severity", "level", PER_LANGUAGE, L, _ALL, _CYCLES),
    # whether a commit and the changes since a revision are checked (the designer's answer 22 of 2026-11-27)
    ("dependency_cycles.commits", "bool", True, L, _ALL, _CYCLES),
    ("dependency_cycles.layers", "bool", False, S, _ALL, _CYCLES),
    ("enforcement", "mapping", SECTION, S, _ALL, _ENF),
    ("enforcement.rules", "list", DEFAULT_ENFORCEMENT_RULES, S, _ALL, _ENF_RULES),
    ("enforcement.rules[].name", "text", RULE_POSITION, S, _ALL, _ENF_RULES),
    ("enforcement.rules[].check_type", "check type", REQUIRED, S, _ALL, _ENF_RULES),
    ("enforcement.rules[].description", "string", "", S, _ALL, _ENF_RULES),
    ("enforcement.rules[].threshold", "threshold", 60, S, _ALL, _ENF_RULES),
    ("enforcement.rules[].blocking", "bool", True, S, _ALL, _ENF_RULES),
    ("enforcement.rules[].auto_fix", "bool", False, S, _ALL, _ENF_RULES),
    ("enforcement.enabled", "bool", True, S, _ALL, "Disabling the enforcement layer (`enforcement.enabled`)"),
    ("enforcement.ignore_patterns", "globs", UNSET, S, _ALL, "Exempt files (`enforcement.ignore_patterns`)"),
    ("scope", "globs with exclusions", UNSET, S, _ALL, _SCOPE_EXEMPTIONS),
    ("exemptions", "list", UNSET, S, _ALL, _SCOPE_EXEMPTIONS),
    ("exemptions[].pattern", "glob", REQUIRED, S, _ALL, _SCOPE_EXEMPTIONS),
    ("exemptions[].reason", "text", REQUIRED, S, _ALL, _SCOPE_EXEMPTIONS),
    ("exemptions[].checks", "checks", UNSET, S, _ALL, _SCOPE_EXEMPTIONS),
    ("project", "any", UNSET, S, (), _LOAD),
    ("forbidden_packages", "packages", UNSET, S, _ALL, _PACKAGES),
    # which file a Python import loads (row C07-5; the designer's answer 1 (a) of 2026-12-28)
    ("import_roots", "import roots", UNSET, S, ("python",), _START),
    ("installed_names", "first names", UNSET, S, ("python",), _START),
    ("forbidden_patterns", "mapping", SECTION, L, _ALL, _PATTERNS),
    ("forbidden_patterns.dangerous_calls", "bool", False, L, _ALL, _PATTERNS),
    ("forbidden_patterns.ignore_names", "names", UNSET, L, _ALL, _PATTERNS),
    ("forbidden_patterns.custom", "list", UNSET, L, _ALL, _CUSTOM),
    ("forbidden_patterns.severity", "level", "warning", L, _ALL, _PATTERNS),
    ("forbidden_patterns.custom[].id", "text", REQUIRED, L, _ALL, _CUSTOM),
    ("forbidden_patterns.custom[].regex", "regex", REQUIRED, L, _ALL, _CUSTOM),
    ("forbidden_patterns.custom[].languages", "pattern languages", UNSET, L, _ALL, _CUSTOM),
    ("forbidden_patterns.custom[].message", "text", UNSET, L, _ALL, _CUSTOM),
    ("forbidden_patterns.custom[].severity", "level", INHERITED, L, _ALL, _CUSTOM),
    ("forbidden_patterns.custom[].enabled", "bool", True, L, _ALL, _CUSTOM),
    ("scan", "mapping", SECTION, S, _ALL, _SCAN),
    ("scan.gitignore", "bool", True, S, _ALL, _SCAN),
    ("scan.js_workspaces", "bool", True, S, ("js",), _SCAN),
    ("scan.js_aliases", "bool", True, S, ("js",), _SCAN),
    ("scan.detect_by_files", "bool", False, S, _ALL, _SCAN),
    ("language", "language names", DETECTED, S, _ALL, _LANG),
    ("r", "mapping", UNSET, L, ("r",), _R),
    ("r.top_level", "list", [], L, ("r",), _R),
    ("r.targets_file", "bool", False, L, ("r",), _R),
    ("r.implicit_globals", "mapping", {"enabled": False, "severity": "warning", "nse_functions": []}, L, ("r",), _R),
    ("r.side_effects", "list", [], L, ("r",), _R),
    ("r.file_targets", "bool", False, L, ("r",), _R),
    ("r.closure_writes", "bool", False, L, ("r",), _R),
    ("r.read_only", "strings", [], L, ("r",), _R),
    ("r.artifacts", "mapping", None, L, ("r",), _R),
    ("r.numbered_files", "strings", [], L, ("r",), _R),
    ("r.entry_points", "strings", [], L, ("r",), _R),
    ("r.require", "mapping", {"renv_lock": False, "gitignored": []}, L, ("r",), _R),
    ("baseline", "mapping", SECTION, S, _ALL, _BASELINE),
    ("baseline.enabled", "bool", True, S, _ALL, _BASELINE),
    ("baseline.file", "baseline path", ".headrace/baseline.json", S, _ALL, _BASELINE),
    ("languages", "family rules", UNSET, S, _ALL, "Rules per language (`languages`)"),
    ("safe_write", "mapping", SECTION, S, _ALL, _EXTENSIONS),
    ("safe_write.allow_extensions", "extensions", UNSET, S, _ALL, _EXTENSIONS),
    # a check the project configures, made by a program the rules name (the designer's answer 40; shared only)
    ("second_opinion", "mapping", SECTION, S, _ALL, _SECOND),
    ("second_opinion.command", "argument list", UNSET, S, _ALL, _SECOND),
    ("second_opinion.required", "bool", False, S, _ALL, _SECOND),
    ("second_opinion.name", "source name", COMMAND_NAME, S, _ALL, _SECOND),
    ("second_opinion.files", "globs with exclusions", UNSET, S, _ALL, _SECOND),
    ("second_opinion.protect", "globs with exclusions", UNSET, S, _ALL, _SECOND),  # closed to safe_write (Q5)
))

# The top-level overrides list (the designer's answer 41): pattern and reason as an entry of size.overrides, the size
# keys copied from their rows there, the naming style keys inherited from the file's naming (the families of their
# naming rows); shared only, after exemptions. The rows of size.overrides stay for one tag (config_deprecated)
_PER_PATH = "17. Per-path rules (`overrides`)"
_COPIED = tuple(key._replace(path=key.path.replace("size.overrides", "overrides", 1), doc=_PER_PATH) for key in ROWS
                if key.path == "size.overrides" or key.path.startswith("size.overrides[]."))
_AFTER = max(index for index, key in enumerate(ROWS) if key.path.split("[]")[0] == "exemptions") + 1
_STYLES = tuple(Key(f"overrides[].{key.path[7:]}", "style", INHERITED, S, key.families, _PER_PATH)
                for key in ROWS if key.kind == "style")
ROWS = ROWS[:_AFTER] + _COPIED + _STYLES + ROWS[_AFTER:]

# The keys whose shared value is not all families': the naming styles reach the primary family only, the shared
# test_presence.patterns the primary family and Python and JavaScript/TypeScript files
_NARROW_REACH = {**{f"naming.{name}": PRIMARY for name in ("files", "classes", "functions", "constants", "macros",
                                                           "namespaces", "enum_cases", "variables")},
                 "test_presence.patterns": PRIMARY_PY_JS}


def _with_reach(key: Key) -> Key:
    """A row with its reach: a per-language key that is no section and no key of a list entry has one"""
    if key.scope != LANGUAGE or "[]" in key.path or (key.kind == "mapping" and "." not in key.path):
        return key
    return key._replace(reach=_NARROW_REACH.get(key.path, ALL_REACH))


# The keys a value of which, set by a family, would enter the key of the cached scan entries (ProjectScanning.
# _entry_key): the families of the project, and the thresholds the scan hashes function
# bodies at, or none when the body check is off (DuplicationChecker.scan_thresholds). duplication.enabled is not one:
# only its shared value enters the key, as the default content.enabled follows (designer's answer A4)
_CACHE_KEYS = frozenset(("language", "duplication.content.enabled", "duplication.content.min_lines",
                         "duplication.content.min_tokens"))
# The lists of the per-language sections that leave things out of a check (names, bodies, calls), the list that
# merges by id, and the test-file names that add to the built-in lookup (config_lists.appends)
_LIST_MODE = {"naming.ignore": APPEND, "duplication.ignore": APPEND, "forbidden_patterns.ignore_names": APPEND,
              "forbidden_patterns.custom": MERGE_BY_ID, "test_presence.patterns": APPEND_EVERY_LEVEL}


def _with_list_mode(key: Key) -> Key:
    """A row with its list mode: every list of a per-language section has one (replace unless _LIST_MODE says)"""
    if key.scope != LANGUAGE or key.kind not in _LIST_KINDS or "[]" in key.path:
        return key
    return key._replace(list_mode=_LIST_MODE.get(key.path, REPLACE))


# The values every check result reports in thresholds, whose sources it reports in thresholds.sources (a file) and
# thresholds.by_family (a directory) when the rules of a family set one: the limits and soft thresholds of size
_THRESHOLDS = tuple(f"size.{name}" for name in ("max_file_lines", "max_function_lines", "max_class_methods",
                                                "max_nesting", "warn_file_lines", "warn_function_lines",
                                                "range_percent"))
# The keys a finding names as its rule, whose source it reports in violations[].rule_source (the designer's answer 2):
# the keys of the findings table's column rule_ids (core_findings, held equal by tests/test_config_sources.py)
_RULE_KEYS = ("naming.files", "naming.classes", "naming.functions", "naming.constants", "naming.macros",
              "naming.namespaces", "naming.enum_cases", "naming.variables", "r.numbered_files",
              "layers[].forbidden_dependencies", "layers[].forbidden_packages", "forbidden_packages",
              *(path for path in _THRESHOLDS if path != "size.range_percent"),  # the range makes no finding of its own
              "duplication.enabled", "duplication.content.enabled", "test_presence.patterns", "test_presence.enabled",
              "forbidden_patterns.custom", "forbidden_patterns.dangerous_calls", "r.closure_writes",
              "unused_imports.enabled", "r.top_level", "r.targets_file", "r.entry_points", "r.require",
              "r.implicit_globals", "r.side_effects", "r.read_only", "r.artifacts", "dependency_cycles.enabled",
              "dependency_cycles.layers")
_PROVENANCE = {path: ("thresholds.sources",) * (path in _THRESHOLDS) + ("violations[].rule_source",) * (
    path in _RULE_KEYS) for path in _THRESHOLDS + _RULE_KEYS}
# The files of the keys of .headrace/enforcement.json, by their top-level key; every other key is the rules file's
_FILES = {"enforcement": (RULES_FILE, ENFORCEMENT_FILE), "safe_write": (ENFORCEMENT_FILE,)}
# The choices of a key whose value is one of a few words: the check types enforcement.py compares a rule's with
_CHOICES = {"enforcement.rules[].check_type": ("pre-write", "post-write")}
# The blocking switches of the gate, each true when it blocks
_BLOCKING_SWITCHES = ("enforcement.rules[].blocking", "enforcement.enabled", "second_opinion.required")


def _family_sizes(path: str) -> Tuple[Tuple[str, Any], ...]:
    """The family_defaults of a size limit of the shared or family rules (FAMILY_SIZES), () for any other key"""
    name = path.removeprefix("size.")
    if name not in _SIZE_LIMIT_NAMES or "." in name:
        return ()
    index = _SIZE_LIMIT_NAMES.index(name)
    return tuple((family, values[index]) for family, values in FAMILY_SIZES.items() if values[index] is not None)


ROWS = tuple(_with_list_mode(_with_reach(key))._replace(
    cache=key.path in _CACHE_KEYS, provenance=_PROVENANCE.get(key.path, ()),
    files=_FILES.get(key.path.split(".")[0], (RULES_FILE,)), choices=_CHOICES.get(key.path, ()),
    blocking_switch=key.path in _BLOCKING_SWITCHES, instructions=derived_instructions(key.path, key.kind),
    family_defaults=_family_sizes(key.path)) for key in ROWS)
# ---------- What a wrong value does to the gate (the column on_wrong) ----------
# design K1, line A1 (the lead's ruling of 2026-12-19, section 7, and his ruling on the count, section 10; the
# designer's P1 of 2026-12-20). TIGHTENS: the fallback of a wrong value (the default, a strict value, or the value
# dropped) checks as much as any right value would, or more. LOOSENS: the fallback can check less than a right value the
# person meant, so the gate could move by a mistake: a level; a limit or threshold whose finding can reach a verdict; a
# key whose wrong value turns a check off or leaves a file, a name or a rule out; an entry that adds a rule. A mistake on
# a LOOSENS key makes its file "cannot be loaded" (config_not_read.refusal_kind, the one function that asks this
# column); one on a TIGHTENS key keeps its fallback, its note and its rules-check error, unless the site that found it
# names a kind of refusal of its own (wrong's refusal): the column speaks of the value as a whole.
TIGHTENS, LOOSENS = "tightens", "loosens"
ON_WRONG = (TIGHTENS, LOOSENS)
_LEVEL_KINDS = ("level", "level or kinds")
_LIMIT_KINDS = ("positive int", "soft limit", "optional limit", "range percent", "threshold", "score")
# The rows whose on_wrong neither their kind nor their direction decides, each with its reason
_ON_WRONG_BY_HAND = {
    **dict.fromkeys(("layers[].name", "layers[].pattern"), (LOOSENS, "an entry without it is dropped, with its rules")),
    "layers[].forbidden_dependencies": (LOOSENS, "a wrong value forbids nothing, or less than was written"),
    "layers[].forbidden_packages": (LOOSENS, "a wrong value forbids no package, or fewer"),
    "forbidden_packages": (LOOSENS, "a wrong value forbids no package, or fewer"),
    "import_roots": (LOOSENS, "a wrong root can read an import as another file, or as none"),
    "installed_names": (LOOSENS, "a wrong name can take an import of the project's own file for an installed one"),
    "layers[].allowed_dependencies[].from": (TIGHTENS, "a wrong allowance is dropped: nothing is allowed"),
    "layers[].allowed_dependencies[].to": (TIGHTENS, "a wrong allowance is dropped: nothing is allowed"),
    "layers[].allowed_dependencies[].reason": (TIGHTENS, "a wrong allowance is dropped: nothing is allowed"),
    "version": (TIGHTENS, "the file is read as the newest format; no check moves"),
    "size.overrides[].pattern": (LOOSENS, "an entry without it is dropped, with its limits and levels"),
    "overrides[].pattern": (LOOSENS, "an entry without it is dropped, with its limits, levels and styles"),
    "size.overrides[].reason": (TIGHTENS, "a reason moves nothing that is checked"),
    "overrides[].reason": (TIGHTENS, "a reason moves nothing that is checked"),
    "duplication.skip_common_names": (LOOSENS, "its fallback, true, leaves the common names out"),
    "duplication.content.include_tests": (LOOSENS, "its fallback, false, leaves the test files out"),
    "test_presence.enabled": (LOOSENS, "its fallback is off for the files of R"),
    "test_presence.patterns": (LOOSENS, "the built-in patterns can take a file for a test that the written ones would "
                                        "not"),
    "dependency_cycles.layers": (LOOSENS, "its fallback, false, turns the check of the layers' cycles off"),
    "dependency_cycles.enabled": (TIGHTENS, "its fallback, true, keeps the check on"),
    "unused_imports.enabled": (LOOSENS, "its fallback, false, turns the check off"),
    "forbidden_patterns.dangerous_calls": (LOOSENS, "its fallback, false, turns the check off"),
    **dict.fromkeys(("forbidden_patterns.custom[].id", "forbidden_patterns.custom[].regex"),
                    (LOOSENS, "a pattern without it is dropped")),
    "forbidden_patterns.custom[].languages": (LOOSENS, "a wrong language is left out, with its files"),
    "forbidden_patterns.custom[].message": (TIGHTENS, "a message moves nothing that is checked"),
    "enforcement.rules[].name": (TIGHTENS, "a rule without a usable name is named by its position"),
    "enforcement.rules[].check_type": (LOOSENS, "a rule without a usable check type is dropped"),
    "enforcement.rules[].description": (TIGHTENS, "a description moves nothing that is checked"),
    "enforcement.rules[].auto_fix": (TIGHTENS, "auto_fix moves nothing that is checked"),
    "scope": (TIGHTENS, "a wrong scope is dropped: every file is checked (one that detection reads: EVIDENCE_WHOLE)"),
    "exemptions[].pattern": (TIGHTENS, "a wrong exemption is dropped: the files are checked"),
    "exemptions[].reason": (TIGHTENS, "a wrong exemption is dropped: the files are checked"),
    "exemptions[].checks": (TIGHTENS, "a wrong exemption is dropped: the files are checked"),
    "project": (TIGHTENS, "read by nothing"),
    "scan.gitignore": (LOOSENS, "its fallback, true, leaves the files the .gitignore files ignore unchecked"),
    "scan.js_workspaces": (TIGHTENS, "its fallback, true, resolves the most imports"),
    "scan.js_aliases": (TIGHTENS, "its fallback, true, resolves the most imports"),
    "scan.detect_by_files": (LOOSENS, "its fallback, false, can detect fewer languages"),
    "language": (LOOSENS, "the detected languages can be fewer than the written ones"),
    "baseline.enabled": (TIGHTENS, "a wrong value: the baseline is not used, and every finding counts"),
    "baseline.file": (TIGHTENS, "a wrong value: the baseline is not used, and every finding counts"),
    "languages": (LOOSENS, "the family rules hold the keys of the sections, LOOSENS keys among them"),
    "safe_write.allow_extensions": (TIGHTENS, "a wrong value adds no extension: safe_write writes less"),
    "second_opinion.command": (TIGHTENS, "a wrong command names an opinion that cannot be asked, so that required "
                                         "still blocks"),
    "second_opinion.name": (TIGHTENS, "a name moves nothing that is checked"),
    "second_opinion.files": (TIGHTENS, "a wrong value is dropped: the opinion is asked of every file"),
    "second_opinion.protect": (TIGHTENS, "a wrong value closes every file to safe_write"),
    "size.max_score": (TIGHTENS, "its default, 100, is the top of its range"),
    "r.implicit_globals": (LOOSENS, "a wrong value turns the check off"),
    "r.artifacts": (LOOSENS, "a wrong value turns the check off"),
    "r.require": (LOOSENS, "a wrong value turns the check off"),
    "r.top_level": (LOOSENS, "a wrong value turns the check off"),
    "r.side_effects": (LOOSENS, "a wrong value turns the check off"),
    "r.read_only": (LOOSENS, "a wrong value turns the check off"),
    "r.numbered_files": (LOOSENS, "a wrong value turns the check off"),
    "r.entry_points": (LOOSENS, "a wrong value turns the check off"),
    "r.targets_file": (LOOSENS, "a wrong value turns the check off"),
}


def _derived_on_wrong(key: "Key") -> Optional[str]:
    """The on_wrong of a row that its kind or its direction decides, None for one they do not: a blocking switch
    tightens (its strict value blocks); a level or a style loosens; a limit loosens (a right value could be lower, or
    higher where more is stricter); a switch that is on by default tightens and one that is off loosens; a list a switch
    holds leaves things out, so dropping it tightens; the enforcement rules loosen"""
    if key.blocking_switch:
        return TIGHTENS
    if key.kind in _LEVEL_KINDS + ("style",) or key.kind in _LIMIT_KINDS:
        return LOOSENS
    if direction(key.path) == SWITCH:
        if key.kind != "bool":
            return TIGHTENS
        return TIGHTENS if key.default is True or isinstance(key.default, Follows) else LOOSENS
    return LOOSENS if direction(key.path) == GATE else None


def _with_on_wrong(rows: Tuple["Key", ...]) -> Tuple["Key", ...]:
    """The rows with their on_wrong: by hand, else derived from the kind and direction (_derived_on_wrong); a row with
    keys below it (a section, a list of entries) from those keys, never by hand. A row neither decides raises: every row
    has its value"""
    def below(key):
        return [other for other in rows if other.path.startswith((key.path + ".", key.path + "[]."))]

    def own(key):
        found = below(key)
        if found:
            return LOOSENS if any(own(other) == LOOSENS or other.blocking_switch for other in found) else TIGHTENS
        value = _ON_WRONG_BY_HAND.get(key.path, (None,))[0] or _derived_on_wrong(key)
        if value is None:
            raise ValueError(f"the row {key.path} has no on_wrong: write it in _ON_WRONG_BY_HAND with its reason")
        return value
    return tuple(key._replace(on_wrong=own(key)) for key in rows)


ROWS = _with_on_wrong(ROWS)

# The kinds of refusal of a rules file (config_not_read.REFUSAL_KINDS, which holds the words of each and says why): the
# first is read from the column on_wrong; a site that finds one of the others names it (wrong's refusal)
WRONG_VALUE, MISPLACED_KEY, WRONG_ITEM = "wrong value", "misplaced key", "wrong item"
OPENING_EXCLUSION, EVIDENCE_EXCLUSION = "exclusion that opens", "exclusion of the evidence"
EVIDENCE_WHOLE = "evidence wrong as a whole"

# Why one wrong item of a list (scope, second_opinion.files, second_opinion.protect) refuses the rules file, in the
# words of its refusal: by the rule, whatever the loss of the item would do (the designer's letter 7 (a) of
# 2026-12-22), while a value wrong as a whole is dropped and covers every file (its row's on_wrong,
# TIGHTENS), but for a scope that detection reads (EVIDENCE_REASON)
ITEM_REASON = ("an item that is no glob, so the files it was to name cannot be known, and one wrong item refuses the rules "
               "file")
# The same of an exclusion whose text after the colon looks like a pattern, and what a right value is (the designer's
# letter 1 (b2) of 2026-12-24: the text can be a lost inclusion; config_scope.PATTERN_MARKS)
PATTERN_REASON = ("an exclusion with a text after its colon that looks like a pattern (it holds *, ?, [ or /), which may "
                  "be an item of its own, and one wrong item refuses the rules file")
PATTERN_RIGHT = "the pattern as an item of its own, or a note without those marks"
# The same where that exclusion with a plain note would not do either (it refuses, or nothing else stays in the list): a
# reason names no right value that is none (k1a3n-1)
PATTERN_RIGHT_ALONE = "the pattern as an item of its own, and the exclusion alone, without a note after it"
# Why a scope wrong as a whole refuses it while detection reads the scope (his letter 4 (b) of 2026-12-24)
EVIDENCE_REASON = ("no list of globs; scan.detect_by_files reads the project's languages from the files of the scope, "
                   "so without a scope they would be read from every file")
# Why one exclusion with a note refuses it, for the keys where its loss can do more than widen what the list covers (the
# looks k1a3g-1 and k1a3g-x1 of 2026-12-24): each with its kind of refusal and with what is lost, in the words of its
# refusal. Whether it refuses in the file at hand is asked where the item is judged (config_scope._refused_item);
# elsewhere the item is dropped with a warning (the designer's Ruled 4)
EXCLUSION_LOST = {
    "scope": (EVIDENCE_EXCLUSION,
              "an exclusion that is no glob; scan.detect_by_files reads the project's languages from the files of the "
              "scope, so without the exclusion the files it names could change which rules reach which files"),
    "second_opinion.protect": (OPENING_EXCLUSION,
                               "an exclusion that is no glob; no other item of the list closes a file of the project, so "
                               "without the exclusion it would close no file instead of every file but those its "
                               "exclusions name"),
}

# What a right value of each kind looks like, as the reason of a refusal says it (the lead's condition of 2026-12-19:
# the key, the value as written, the line, and a right value); a site may say it more closely (wrong's right)
RIGHT_VALUES = {
    "mapping": "a mapping of its keys", "list": "a list of entries", "style": "a naming style, such as snake_case",
    "strings": "a list of strings", "positive int": "a positive integer, such as 400",
    "soft limit": "a positive integer below the limit of its kind", "level": "error, warning or info",
    "level or kinds": "error, warning or info, or a mapping of file, function, class or nesting to one of them",
    "bool": "true or false", "score": "an integer from 0 to 100", "test patterns": "a list of test-file patterns, such "
    "as [tests/test_{name}.py]", "names": "a list of names", "globs": "a list of globs", "exclusion": "an exclusion alone, without a "
    "note after it, such as '!docs/**'", "glob": "a glob, such as "
    "src/**", "layer pattern": "a glob or a list of globs, such as src/views/**", "layer names": "a list of the names "
    "of the layers of the file", "packages": "a list of package names, such as [requests]", "text": "a non-empty "
    "string", "string": "a string", "regex": "a regular expression that compiles and passes the backtracking test",
    "pattern languages": "a language of the patterns, or a list of them", "checks": "a list of check names",
    "language names": "a language name, or a list of them", "project path": "a path inside the project",
    "any": "any value", "check type": "pre-write or post-write", "threshold": "a number not less than 0, such as 60",
    "extensions": "a list of extensions", "family rules": "a mapping of language families to their rules",
    "globs with exclusions": "a list of globs", "optional limit": "a positive integer, such as 4",
    "argument list": "a list of 1 to 32 non-empty strings", "source name": "a name of letters, digits, '.', '_' or '-'",
    "import roots": "a list of directories, such as [backend]", "first names": "a list of first names of imports, such "
    "as [redis]", "range percent": "an integer from 0 to 50", "baseline path": "a path inside the project that ends in .json",
}


def wrong(words: str, key: str, value: Any = None, place: Optional[tuple] = None, right: Optional[str] = None,
          problem: Optional[str] = None, refusal: Optional[str] = None):
    """The words of a loader warning about a wrong value of key (a path of the table), with the key, the value as
    written, its place in the file (the parts of its path: a name for a key, a position from 0 for an item of a list;
    the parts of key where None), what a right value looks like (RIGHT_VALUES of the key's kind where None) and, where
    the value alone does not show it, what is wrong with it (problem: "which names no layer: repositorys") beside them
    as data (log.Said): a site hands them, and config_not_read, the one that asks the column on_wrong, decides (the
    lead's ruling of 2026-12-20 on line A1, point 1); refusal: the kind of refusal the site found
    (config_not_read.REFUSAL_KINDS), which refuses the file whatever the key's column says; None: the column decides"""
    from .log import Said
    made = Said(words)
    made.key, made.value, made.refusal = key, value, refusal
    made.place = tuple(place) if place is not None else tuple(key.split("."))
    made.right = right if right is not None else RIGHT_VALUES.get(row(key).kind, "a value of its kind")
    made.problem = problem
    return made


# The renamed names (the designer's answer 32): a section's old name, which is also the old name of its finding kind
# and of its exemption name, read for one tag as the new one (config_renamed). The old rows, copied from the new
# section's, stay in the table until the removal (row, config_deprecated) and take no part in ROWS or KEY_PATHS, so
# nothing derived from them holds them
RENAMED = {"test_coverage": "test_presence"}
RENAMED_ROWS = tuple(key._replace(path=old + key.path[len(new):]) for old, new in RENAMED.items() for key in ROWS
                     if key.path.split(".")[0] == new)
_BY_PATH = {key.path: key for key in ROWS}
KEY_PATHS = frozenset(_BY_PATH)
_BY_PATH.update((key.path, key) for key in RENAMED_ROWS)
# The keys of thresholds whose sources a result reports (the provenance column), in the order of thresholds
THRESHOLD_KEYS = tuple(key.path.split(".", 1)[1] for key in ROWS if "thresholds.sources" in key.provenance)
# The suppressing lists, which take the append form in family rules (design 0.3, section 2.3), from the column
SUPPRESSING_LISTS = tuple(key.path for key in ROWS if key.list_mode == APPEND)


def reaches(reach: str, family: str, primary_family: str) -> bool:
    """Whether a shared value of the reach reaches a file of family in a project whose primary family is
    primary_family (design 0.3, section 2.2): primary+py/js reaches the families whose row has py_js_reach (Python
    and JavaScript/TypeScript), a field of its own, not the families every scan reads (the designer, 2026-12-14)"""
    if reach == ALL_REACH or family == primary_family:
        return True
    if reach != PRIMARY_PY_JS:
        return False
    row = family_row(family)
    return row is not None and row.py_js_reach


class GlobComparison(NamedTuple):
    """How the globs of a key are compared with the project's paths (the third look's L2 and L3): folded, in any case
    and Unicode form (protect: a name closes by every name that reaches it); anywhere, a glob without a / is a file
    name at any depth (ignore_patterns), else every glob is anchored at the project root, a bare name a root path.
    And what a glob of the key that names nothing does (the lead's ruling of 2026-12-02 03:10, class A: the level of
    rules check's line follows its consequence): its level, info where it loosens nothing (a template writes the
    places its framework uses, which a project may not have), a warning where it leaves something open; and the
    consequence in words. exclusion_level: the level of an exclusion (a glob that starts with !) that names nothing,
    since such an exclusion reopens nothing (the lead's ruling of 2026-12-02, L2 of the last look at 889b4167)"""
    folded: bool = False
    anywhere: bool = False
    level: str = "info"
    consequence: str = ""
    exclusion_level: str = "info"


# Every key of the table whose kind is a path glob or a list of them, with its comparison and the consequence of a
# glob that names nothing: read by the closing of second_opinion.protect (core_second_opinion_closed) and by
# config_lint_globs (checkers.path_globs.names_nothing and the level of its line)
GLOB_COMPARISON = {
    "layers[].pattern": GlobComparison(consequence="the layer holds no file there, so no dependency rule is loosened"),
    "size.overrides[].pattern": GlobComparison(consequence="no file there gets other limits"),
    "enforcement.ignore_patterns": GlobComparison(anywhere=True, consequence="no file there is left unchecked"),
    "scope": GlobComparison(level="warning", consequence="scope keeps its own answer: a scope that keeps no source "
                                                         "file is its error"),
    "exemptions[].pattern": GlobComparison(consequence="no file there is exempted"),
    "overrides[].pattern": GlobComparison(consequence="no file there gets other limits or styles"),
    "second_opinion.files": GlobComparison(consequence="the opinion is asked of no file there"),
    "second_opinion.protect": GlobComparison(folded=True, level="warning",
                                             consequence="it protects nothing, so the provider stays open there"),
}


def on_wrong_of(key: str) -> str:
    """What a mistake on key does to the gate (TIGHTENS or LOOSENS): its row's on_wrong"""
    return row(key).on_wrong


def row(path: str) -> Key:
    """The row of a key (KeyError for a path the table does not hold)"""
    return _BY_PATH[path]


def children(parent: str, file: str = RULES_FILE) -> Tuple[str, ...]:
    """The names of the keys directly under parent ("" for the top level; "layers[]" for the keys of a layers
    entry) that file (RULES_FILE or ENFORCEMENT_FILE) may hold, in the order of the table"""
    prefix = f"{parent}." if parent else ""
    return tuple(key.path[len(prefix):] for key in ROWS
                 if key.path.startswith(prefix) and "." not in key.path[len(prefix):] and file in key.files)


def _of_kind(parent: str, kind: str) -> Tuple[str, ...]:
    return tuple(name for name in children(parent) if row(f"{parent}.{name}").kind == kind)


# The naming style keys (macros and namespaces are read for C++ only, enum_cases for PHP only, variables for R only)
NAMING_STYLE_KEYS = _of_kind("naming", "style")
# The size limits, and each optional soft threshold of size with the limit it must stay below
SIZE_KEYS = _of_kind("size", "positive int")
SIZE_SOFT_KEYS = tuple((name, "max_" + name.removeprefix("warn_")) for name in _of_kind("size", "soft limit"))
# The optional limits of size: no default, no check where none is in effect (max_nesting)
SIZE_OPTIONAL_KEYS = _of_kind("size", "optional limit")
# The built-in limits of a file of no family (NO_FAMILY_SIZES); a file's own are size_default's, by its family
DEFAULT_SIZE = {name: row(f"size.{name}").default for name in SIZE_KEYS}


def size_default(name: str, family: Optional[str]) -> Optional[int]:
    """The built-in value of the size limit name (max_file_lines, max_function_lines, max_class_methods) for a file of
    family (FAMILY_SIZES; None: a file of no family); None where the family's methods-per-class check is off"""
    value = row(f"size.{name}").default_for(family)
    return None if value is UNSET else value


def largest_size_default(name: str) -> int:
    """The largest built-in value of the size limit name over the families: what a soft threshold of a level that
    sets no limit of its own must lie below to be in effect for some family's files"""
    values = [size_default(name, family) for family in (None, *FAMILIES)]
    return max(value for value in values if value is not None)


def range_end(limit: int, percent: int) -> int:
    """The end of the range above a size limit: floor(limit x (100 + percent) / 100), the largest count still within
    the range (ruling 4 of design A)"""
    return limit * (100 + percent) // 100
# The sections the loader's _normalize validates (a null value there counts as not written)
NULL_DROPPED_SECTIONS = tuple(name for name in children("") if row(name).loader == "rules")
# The sections of switches: those _normalize validates that hold both enabled and severity
SWITCH_SECTIONS = tuple(name for name in NULL_DROPPED_SECTIONS if {"enabled", "severity"} <= set(children(name)))
# The mapping sections whose unknown keys rules check names itself (the r section's are named by its loader, the
# enforcement section's by config_lint_enforcement, which lints the enforcement configuration in effect)
LINTED_SECTIONS = tuple(name for name in children("")
                        if row(name).kind == "mapping" and name not in ("r", "enforcement"))
# The sections family rules (languages.<family>) may hold, and the keys of each: the keys the table marks per language
FAMILY_SECTIONS = tuple(name for name in children("") if row(name).scope == LANGUAGE)


def family_keys(section: str) -> Tuple[str, ...]:
    """The keys of a section that family rules may hold (the table's scope column)"""
    return tuple(name for name in children(section) if row(f"{section}.{name}").scope == LANGUAGE)


# The end of a message about a wrong value in family rules (languages): what applies instead (ruling RW5)
FAMILY_FALLBACK = "using the value of the shared rules"
_FAMILY_LEVEL: ContextVar[bool] = ContextVar("headrace_family_level", default=False)


def fallback(shared: str) -> str:
    """The end of a message about a wrong value, the one place that words it for both levels: shared, the words of
    the shared rules (the default applies, a check is turned off); within family rules FAMILY_FALLBACK, since the
    value of the shared rules applies there"""
    return FAMILY_FALLBACK if _FAMILY_LEVEL.get() else shared


@contextmanager
def family_level() -> Iterator[None]:
    """Read family rules: the normalizers' messages end with FAMILY_FALLBACK (see fallback)"""
    token = _FAMILY_LEVEL.set(True)
    try:
        yield
    finally:
        _FAMILY_LEVEL.reset(token)
