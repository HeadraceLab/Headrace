"""
Core findings - the kinds of findings (stage S2 of the structure plan): one row per `type` a violation carries, and
everything the program says or computes per kind derived from the rows

A row states the kind's name, the checker that makes it, its languages, its default severity and the keys that change
it, its points rule, whether an exemption may name it and which skipped_checks notes that covers, how the baseline
identifies a finding of it and whether a baseline may accept one, and the words the outputs use for it. The weights
(core_score), the exemption names (config_exemptions), the baseline (baseline), explain_violation (its texts in
core_findings_texts), the recommendations of pre_flight_check and the instructions' lines that name kinds (mcp_sections) read these rows. What the documents and the instructions
do not say of a kind today is stated in core_findings_facts. The checkers write the name of the kind they make
(they cannot import the engine); every such name is a row (tests/test_conformance_findings.py).
"""
from typing import Dict, NamedTuple, Optional, Tuple

from .language_table import PROGRAM, READER

# The points rules (core_score): by severity (error 30, warning 10, info 5); 0 at info, by severity otherwise; 100 for
# each finding; by severity, the kind's findings of a file together at most the value of the row's cap key. In this
# order the instructions' weights sentence names the rules of their own (mcp_sections.weights_sentence)
BY_SEVERITY, ZERO_AT_INFO, CAPPED, FULL = "by severity", "0 at info", "capped by the row's cap key", "100 each"
POINTS_RULES = (BY_SEVERITY, ZERO_AT_INFO, CAPPED, FULL)
# The identity rules of the baseline (baseline.fingerprint): the subject a finding is paired by
MEASURED = "file, function 'X', container function 'X' or class 'X', with the measure"
DUPLICATE_NAME = "<kind> name 'X'"
SAME_BODY = "function 'X', the function that has the body"
TEST_FILE = "test file (whatever the message)"
EMPTY = "an empty subject"
MESSAGE = "the message"
# The recommendation pre_flight_check gives for a kind's findings: one per finding, from the finding itself
# (checkers.base.parse_error_recommendation), in place of the finding's own suggestion
PER_FINDING = "one per finding, in place of its suggestion"
# The fix explain_violation adds by the message (tools/explain_tools): naming.override_bases for a function name; the
# sharing advice of the language of the files a duplicate-name message names
OVERRIDE_BASES, LANGUAGE_SHARING = "naming.override_bases for a function name", "sharing by the files' language"


class Kind(NamedTuple):
    """One kind of finding"""
    name: str
    check: Tuple[str, ...]  # the modules that make it (relative to src/headrace)
    section: Optional[str]  # the key of the table of keys whose families are the kind's languages (None: no section)
    severity: str  # the default severity, as the checker gives it
    # every key that sets the level of the kind's findings, with the findings it applies to (empty: the level is
    # fixed); each key is a key of the table of keys (config_keys) or a key of one of its mappings, and holds in the
    # family rules as well (languages.<family>, the family files)
    level_keys: Tuple[Tuple[str, str], ...]
    switch: Optional[str]  # the key that turns the check on or off (None: always on)
    points: str  # the points rule (POINTS_RULES)
    identity: str  # the baseline's identity rule
    baseline_accepts: bool  # whether a baseline may take a finding of the kind as known
    exemptible: bool  # whether an exemption's checks may name it (the name is the kind's)
    note_label: Optional[str]  # the words a skipped_checks note of its check begins with (None: no check's)
    note_prefixes: Optional[Tuple[str, ...]]  # the beginnings of the notes an exemption of it covers (None: no check's)
    readme_check: Optional[str]  # its row of docs/GUIDE.md's "What Headrace checks" (None: no row names it)
    readme_feature: Optional[str]  # its row of docs/GUIDE.md's "Features" (None: no row names it)
    # where the default severity differs by language: (family, severity, which findings)
    severity_by_family: Tuple[Tuple[str, str, str], ...] = ()
    # the checks of the table of languages (language_checks) that make the kind: its languages are theirs
    runs_as: Tuple[str, ...] = ()
    languages: Optional[Tuple[str, ...]] = None  # the families of a kind no such check makes (None: every family)
    cap_key: Optional[str] = None  # the key of the cap of a CAPPED kind
    weight: Optional[str] = None  # its words in the instructions' weights sentence ({cap}: the cap's value)
    instructions_switch: Optional[str] = None  # the words that name its switch in the instructions' switches line
    recommendation: Optional[str] = None  # what pre_flight_check recommends for its findings (PER_FINDING or a text)
    extra_fix: Optional[str] = None  # the fix explain_violation adds by the message
    # made by a step of the engine for code about to be written (it compares the write with the scan), and by no check
    # of the file on disk alone (pre-commit and check --base make it by comparing with a revision): the answer of a
    # write that took place carries the pre-write check's findings of the kind
    write_time: bool = False
    # its findings exist by what other files hold (a partner of a duplicate, the definer of an implicit global): the
    # baseline's ratchet keeps an entry of it while a file of the family was not fully checked (design of the
    # identities, rule 2.3), and the directory check counts none such as fixed (ruling 6)
    across_files: bool = False
    # of a CAPPED kind: whether a cap of 100 still caps its points and is named in the weights sentence (duplication,
    # as on main) or means no cap, the points counted in full and the cap unnamed (size, whose default 100 is the
    # score of before; the design of the identities, section 4)
    capped_at_100: bool = True
    # the keys of the table of keys a finding of the kind may name as its rule (rule_id, the designer's answer 2), an
    # entry of a list written [] (empty: no rule makes a finding of the kind, ruling S2), and where two keys could
    # claim one finding, which it names (ruling S-a; None: no two keys could)
    rule_ids: Tuple[str, ...] = ()
    rule_choice: Optional[str] = None
    # the engine of a kind no check of the table of languages makes (runs_as empty), for the files of its families
    # (language_table.READER: the reader of the file's language; AST; PROGRAM); None for a kind its checks make, whose
    # engines are their cells, and for a kind of a check that could not look at its file
    engine: Optional[str] = None


_R = "checkers/r_structure.py"
_R_LEVELS = "R structure"
_EVERY = "every finding of the kind"
# A soft-threshold notice (above warn_file_lines or warn_function_lines, within the limit) is info whatever these keys
# say: no key sets its level
_SIZE_LEVELS = (("size.severity", "every size finding but a container note and a soft-threshold notice (a mapping sets "
                                  "file, function, class and nesting findings each)"),
                ("size.container_severity", "the note of a container function, one that spans the lines of the "
                                            "functions it holds"),
                ("size.overrides[].severity", "the size findings of a file an entry of size.overrides matches, but its "
                                              "container notes and soft-threshold notices"),
                ("size.overrides[].container_severity", "the container notes of a file an entry of size.overrides "
                                                        "matches"),
                ("overrides[].severity", "the size findings of a file whose size keys an entry of overrides sets, but "
                                         "its container notes and soft-threshold notices"),
                ("overrides[].container_severity", "the container notes of a file whose size keys an entry of "
                                                   "overrides sets"))
KINDS: Tuple[Kind, ...] = (
    Kind("naming", ("checkers/naming.py", "checkers/naming_languages.py", "checkers/naming_r.py", _R), "naming",
         "warning", (), None, BY_SEVERITY, MESSAGE, True, True, "naming", ("naming (",), "Naming", "Naming",
         (("r", "info", "a numbered file name (r.numbered_files)"),), ("naming",), extra_fix=OVERRIDE_BASES),
    Kind("dependency", ("checkers/dependency_languages.py", "checkers/dependency_packages.py", "checkers/layer_pair.py"),
         "layers", "error", (), "layers", BY_SEVERITY, MESSAGE, True, True,
         "layer dependencies", ("layer dependencies (",), "Layer dependencies", "Layer dependencies",
         (("r", "warning", "an undeclared package, library() in package code"),), ("layer dependencies",)),
    Kind("size", ("checkers/size.py",), "size", "warning", _SIZE_LEVELS, None, CAPPED, MEASURED, True, True,
         "function length", ("file length", "function length", "nesting depth", "methods per class"), "Size limits",
         "Size limits",
         runs_as=("file length", "function length", "methods per class", "nesting depth"), cap_key="size.max_score",
         weight="size findings at most {cap} together", capped_at_100=False),
    Kind("duplication", ("checkers/duplication.py",), "duplication", "warning", (("duplication.severity", _EVERY),),
         "duplication.enabled", CAPPED, DUPLICATE_NAME, True, True, "duplicate detection", ("duplicate detection (",),
         "Duplicate names", "Duplicate detection", runs_as=("duplicate names",), cap_key="duplication.max_score",
         weight="duplicate names at most {cap} together", extra_fix=LANGUAGE_SHARING, across_files=True),
    Kind("duplicate_content", ("checkers/duplication.py", "checkers/duplication_content.py"), "duplication.content",
         "info", (("duplication.content.severity", _EVERY),), "duplication.content.enabled", ZERO_AT_INFO, SAME_BODY,
         True, True, "duplicate bodies", ("duplicate bodies",), "Duplicate bodies", "Duplicate bodies",
         runs_as=("duplicate bodies",), weight="a duplicate body at info 0", across_files=True),
    Kind("test_presence", ("checkers/coverage_rules.py",), "test_presence", "info",
         (("test_presence.severity", _EVERY),), "test_presence.enabled", BY_SEVERITY, TEST_FILE, True, True,
         "test file check", ("test file check (",), "Test files", "Test-file check", runs_as=("test-file check",),
         recommendation="consider adding tests"),
    Kind("pattern", ("checkers/patterns.py",), "forbidden_patterns", "warning",
         (("forbidden_patterns.severity", "every finding of a built-in pattern, and of a custom pattern without a "
                                          "severity of its own"),
          ("forbidden_patterns.custom[].severity", "the findings of that custom pattern")),
         "forbidden_patterns.dangerous_calls", BY_SEVERITY, MESSAGE, True, True,
         "forbidden patterns", ("forbidden patterns (",), "Forbidden patterns", "Forbidden patterns",
         runs_as=("forbidden patterns",), instructions_switch="Dangerous-call patterns"),
    Kind("unused_import", ("checkers/unused_imports.py",), "unused_imports", "info",
         (("unused_imports.severity", _EVERY),), "unused_imports.enabled", BY_SEVERITY, MESSAGE, True, True, None, (),
         "Unused imports", "Unused imports", runs_as=("unused imports",), instructions_switch="Unused imports check"),
    Kind("script_structure", (_R, "checkers/r_targets.py"), "r", "warning", (), "r.top_level", BY_SEVERITY,
         MESSAGE, True, True, None, (), _R_LEVELS, _R_LEVELS,
         (("r", "error", "a source() call outside the entry points, the project's requirements"),),
         ("script_structure",)),
    Kind("implicit_global", ("checkers/r_globals.py",), "r", "warning",
         (("r.implicit_globals.severity", "every implicit global but a name a reached file defines as a value"),),
         "r.implicit_globals", BY_SEVERITY, MESSAGE, True, True, "implicit globals", ("implicit globals",), _R_LEVELS,
         _R_LEVELS,
         (("r", "info", "a name a reached file defines as a value, whatever r.implicit_globals.severity says"),),
         ("implicit_global",), across_files=True),
    Kind("side_effect", (_R,), "r", "warning", (), "r.side_effects", BY_SEVERITY, MESSAGE, True, True, None, (),
         _R_LEVELS, _R_LEVELS, (("r", "error", "a write into a read_only directory"),), ("side_effect",)),
    Kind("artifact_placement", (_R,), "r", "warning", (), "r.artifacts", BY_SEVERITY, MESSAGE, True, True, None, (),
         _R_LEVELS, _R_LEVELS, runs_as=("artifact_placement",)),
    # Every family, each family's default one cell (the designer's reply 5, Q1: warning where the files of one module
    # refer to each other without an import). A cycle between files that a write would newly close (core_cycles), or
    # a commit or the changes since a revision (cli_cycles, design-cycle-followups.md part 1)
    Kind("dependency_cycle", ("core_cycles.py",), "dependency_cycles", "error",
         (("dependency_cycles.severity", "every finding but that of a commit-time step that did not run or cannot tell whether a cycle is new (error)"),),
         "dependency_cycles.enabled", BY_SEVERITY, MESSAGE, False, True,
         "dependency cycles", ("dependency cycles",), "Dependency cycles",
         "Dependency cycles",
         (("python", "error", _EVERY), ("js", "error", _EVERY), ("go", "error", _EVERY), ("jvm", "warning", _EVERY),
          ("rust", "warning", _EVERY), ("php", "warning", _EVERY), ("csharp", "warning", _EVERY),
          ("swift", "warning", _EVERY), ("cpp", "error", _EVERY), ("r", "error", _EVERY)), write_time=True,
         engine=READER),
    Kind("parse_error", ("checkers/base.py",), None, "error", (), None, BY_SEVERITY, EMPTY, False, False, None, None,
         "Parse errors", "Parse error", languages=None, recommendation=PER_FINDING, engine=READER),
    Kind("file", ("cli_commands.py", "core.py"), None, "error", (), None, FULL, MESSAGE, False, False, None, None,
         "Unreadable files and unusable paths", "Unreadable files and unusable paths"),
    Kind("path", ("checkers/coverage_rules.py", "core.py", "core_scope.py"), None, "error", (), None, FULL, MESSAGE,
         False, False, None, None, "Unreadable files and unusable paths", "Unreadable files and unusable paths"),
    # A finding of a second opinion (the designer's answer 40): made by the program the rules name, or by Headrace
    # for an opinion that is required and was not given. Its level is the provider's (the level here: Headrace's own
    # finding); it counts as any finding; a baseline never takes one as known (a provider may reword); no rule of the
    # built-in engine makes it, so it carries source, its origin, and no rule_id (core_second_opinion)
    Kind("second_opinion", ("core_second_opinion.py",), None, "error", (), None, BY_SEVERITY, MESSAGE, False, True,
         "second opinion", ("second opinion",), "A second opinion", "A second opinion", engine=PROGRAM),
    # Every family: the finding every check result carries while the rules file cannot be loaded (the designer's
    # answer 1.3 B), last so that no SARIF ruleIndex of an earlier kind moves
    Kind("rules_file", ("core_rules_file.py",), None, "error", (), None, FULL, MESSAGE, False, False, None, None,
         "Rules file that cannot be loaded", "Rules file that cannot be loaded"),
)
_STYLES = ("files", "classes", "functions", "constants", "macros", "namespaces", "enum_cases", "variables")
_RULES: Dict[str, Tuple[Tuple[str, ...], Optional[str]]] = {
    "naming": ((*(f"naming.{style}" for style in _STYLES), "r.numbered_files"),
               "a numbered R file names r.numbered_files, not naming.files"),
    "dependency": (("layers[].forbidden_dependencies[]", "layers[].forbidden_packages[]", "forbidden_packages[]"),
                   "an import a layer entry and a top-level entry both forbid names the layer's entry (CONFIG.md); R's "
                   "undeclared packages and library() in package code name none (the manifest decides)"),
    "size": (tuple(f"size.{name}" for name in ("max_file_lines", "warn_file_lines", "max_function_lines",
                                               "warn_function_lines", "max_class_methods", "max_nesting")),
             "the limit or soft threshold the message is about: a container note names size.max_function_lines, a "
             "soft-threshold notice its warn_ key"),
    "duplication": (("duplication.enabled",), None),
    "duplicate_content": (("duplication.content.enabled",),
                          "duplication.content.enabled, also where it follows duplication.enabled"),
    "test_presence": (("test_presence.patterns", "test_presence.enabled"),
                      "test_presence.patterns when the project's patterns judge the file, else test_presence.enabled"),
    "pattern": (("forbidden_patterns.custom[]", "forbidden_patterns.dangerous_calls", "r.closure_writes"),
                "R's write to a closure variable names r.closure_writes, not forbidden_patterns.dangerous_calls"),
    "unused_import": (("unused_imports.enabled",), None),
    "script_structure": (("r.top_level", "r.targets_file", "r.entry_points", "r.require"), None),
    "implicit_global": (("r.implicit_globals",), None),
    "side_effect": (("r.side_effects", "r.read_only"),
                    "a write into a read_only directory names r.read_only, also from a file an r.side_effects entry "
                    "matches"),
    "artifact_placement": (("r.artifacts",), None),
    "dependency_cycle": (("dependency_cycles.enabled", "dependency_cycles.layers"),
                         "a cycle found at a commit, against a revision or at a write is the finding check makes: a "
                         "file cycle names dependency_cycles.enabled (never dependency_cycles.commits), a layer cycle "
                         "dependency_cycles.layers"),
}
KINDS = tuple(kind._replace(rule_ids=_RULES[kind.name][0], rule_choice=_RULES[kind.name][1]) if kind.name in _RULES
              else kind for kind in KINDS)
NAMES = tuple(kind.name for kind in KINDS)
BY_NAME: Dict[str, Kind] = {kind.name: kind for kind in KINDS}


class _Names:
    """KIND.<name>: the name of a kind of the table, for a module that treats one kind by a rule of its own (an
    AttributeError for a name the table does not hold)"""

    def __init__(self, kinds) -> None:
        self.__dict__.update({kind.name: kind.name for kind in kinds})


KIND = _Names(KINDS)


def names_where(**columns) -> Tuple[str, ...]:
    """The names of the kinds whose columns hold the given values, in the table's order"""
    return tuple(kind.name for kind in KINDS if all(getattr(kind, key) == value for key, value in columns.items()))


# Derived: the exemption names in the order of the checks, the notes each covers, the kinds a baseline never knows,
# the identity rule of each kind (MESSAGE for a type the table lacks), the recommendations, the extra fixes
EXEMPTIBLE = names_where(exemptible=True)
# The exemptible kinds the built-in engine makes: a file exempt from each of them is exempt from every check, as it
# was before a second opinion could be named (config_exemptions; a project that names none sees no change)
BUILT_IN_EXEMPTIBLE = tuple(name for name in EXEMPTIBLE if name != "second_opinion")
NOTE_PREFIXES: Dict[str, Tuple[str, ...]] = {name: BY_NAME[name].note_prefixes for name in EXEMPTIBLE}
NOT_ACCEPTED = names_where(baseline_accepts=False)
IDENTITY: Dict[str, str] = {kind.name: kind.identity for kind in KINDS}
OWN_RECOMMENDATION = names_where(recommendation=PER_FINDING)
RECOMMENDATIONS: Dict[str, str] = {kind.name: kind.recommendation for kind in KINDS
                                   if kind.recommendation not in (None, PER_FINDING)}
EXTRA_FIX: Dict[str, str] = {kind.name: kind.extra_fix for kind in KINDS if kind.extra_fix}
WRITE_TIME = names_where(write_time=True)  # the kinds no recheck of a written file makes, as a rule
ACROSS_FILES = names_where(across_files=True)  # the kinds whose findings exist by what other files hold
ZERO_AT_INFO_TYPES, FULL_TYPES, CAPPED_TYPES = (names_where(points=rule) for rule in (ZERO_AT_INFO, FULL, CAPPED))


def identity_of(name) -> str:
    """The baseline's identity rule of a kind; MESSAGE for a type the table does not hold (a baseline entry may name
    any type)"""
    return IDENTITY.get(name, MESSAGE)


def capped() -> Tuple[Tuple[str, str], ...]:
    """(name, cap key) of every kind whose points are capped, in the table's order"""
    return tuple((kind.name, kind.cap_key) for kind in KINDS if kind.points == CAPPED)


def cap_setting(config, default, key: str = "duplication.max_score"):
    """The value of a cap key (section.name) in a rules mapping, default when the mapping does not set it"""
    section, name = key.rsplit(".", 1)
    return (config.get(section) or {}).get(name, default)


def cap_settings(config) -> Dict[str, object]:
    """cap key -> its value in a rules mapping, the table of keys' default where the mapping does not set it, for
    every capped kind"""
    from .config_keys import row
    return {key: cap_setting(config, row(key).default, key) for _, key in capped()}


# The most a risk score can be: core_score.risk_score_of caps the sum of the points here, so a pass threshold above it
# is never reached by the score (core_score.passing_count; the loader's warning,
# config_enforcement_keys.threshold_beyond_the_score). Kept in this leaf rather than in core_score, which the loader
# cannot import without a cycle (config_enforcement_keys -> core_score -> baseline -> ... -> config_enforcement_keys);
# core_score, where the score is made, reads it from here
SCORE_CAP = 100
NO_CAP = SCORE_CAP  # the value at which a cap of a kind without capped_at_100 is no cap: the score's own cap


def cap_applies(name: str, value) -> bool:
    """Whether a cap value caps the points of the kind and is named in the weights sentence: always for a kind with
    capped_at_100 (duplication: 100 caps at 100, as on main), below NO_CAP for one without (size: 100 is no cap)"""
    kind = BY_NAME.get(name)
    if kind is None or kind.capped_at_100:
        return True
    try:
        return int(value) < NO_CAP
    except (TypeError, ValueError):
        return True


def weights_clause(caps: Dict[str, object]) -> str:
    """The kinds with a points rule of their own as the instructions' weights sentence names them, in the order of
    POINTS_RULES ("a duplicate body at info 0, duplicate names at most 20 together"); caps: cap key -> the cap's
    value as shown, a capped kind named when its cap applies (cap_applies)"""
    weighted = sorted((kind for kind in KINDS if kind.weight), key=lambda kind: POINTS_RULES.index(kind.points))
    return ", ".join(kind.weight.format(cap=caps.get(kind.cap_key)) for kind in weighted
                     if kind.cap_key is None or cap_applies(kind.name, caps.get(kind.cap_key)))


def instruction_switches() -> Tuple[Tuple[str, str, str], ...]:
    """(words, section, key) of every kind whose switch the instructions' switches line names, in the table's order"""
    return tuple((kind.instructions_switch, *kind.switch.rsplit(".", 1)) for kind in KINDS if kind.instructions_switch)


def _families(check: str) -> Tuple[str, ...]:
    """The families a check of the table of languages runs for (an r section check: the families of its OWN cells)"""
    from .language_checks import R_SECTION_CELLS, R_SECTION_CHECKS, families_running
    from .language_table import OWN, ROW
    if check in R_SECTION_CHECKS:
        return tuple(dict.fromkeys(ROW[language].family for (language, name), cell in R_SECTION_CELLS.items()
                                   if name == check and cell == OWN))
    return families_running(check)


def _languages_of(kind: Kind) -> Tuple[str, ...]:
    from .languages import FAMILY_NAMES
    if kind.runs_as and kind.languages is not None:
        raise ValueError(f"kind {kind.name} states both runs_as and languages: a row states one or the other")
    if kind.runs_as:
        from .language_checks import CHECK_NAMES, R_SECTION_CHECKS
        for check in kind.runs_as:
            if check not in CHECK_NAMES and check not in R_SECTION_CHECKS:
                raise ValueError(f"kind {kind.name} names the check {check!r} in runs_as, which the table of languages "
                                 "does not hold: its checks are CHECK_NAMES and R_SECTION_CHECKS of language_checks.py")
        found = {family for check in kind.runs_as for family in _families(check)}
        return tuple(family for family in FAMILY_NAMES if family in found)
    return kind.languages if kind.languages is not None else tuple(FAMILY_NAMES)


# The families each kind is made for: those of the checks of the table of languages that make it, or its languages
LANGUAGES: Dict[str, Tuple[str, ...]] = {kind.name: _languages_of(kind) for kind in KINDS}


def languages(name: str) -> Tuple[str, ...]:
    """The language families the kind is made for (LANGUAGES)"""
    return LANGUAGES[name]


def made_for(name: str, language: str) -> bool:
    """Whether the kind is made for a file of language (its family is one of the kind's)"""
    from .languages import language_family
    return language_family(language) in LANGUAGES[name]


def settings(name: str) -> Tuple[str, ...]:
    """The keys that change the kind: its switch, where it has one, and every key that sets its level"""
    kind = BY_NAME[name]
    return tuple(key for key in (kind.switch, *(key for key, _ in kind.level_keys)) if key is not None)
