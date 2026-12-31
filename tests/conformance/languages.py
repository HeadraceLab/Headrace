"""The list of the languages (stage S0, brief b; after stage S5 test support only): the rows, the checks and their
cells are the program's table of languages (src/headrace/language_table.py and language_checks.py); this module keeps
what the tests need beside it: how a check's finding and note are told apart in a result, the smallest project each
root marker marks, and the places of the program that keep a table of their own keyed by language.

The places: an ast walk of src/headrace for every literal tuple, list, set or dict whose items (or first items of
pairs, or keys) are at least four distinct language or family names (PLACE_SCAN_THRESHOLD; the walk is
tests/test_conformance_languages.py's place_scan), each read for what it is meant to hold.
"""
from typing import Dict, NamedTuple, Optional, Tuple

from headrace import language_table as table
from headrace.language_checks import (  # noqa: F401  (the names the tests read through this module)
    CELLS, CHECK_NAMES, R_ONLY, R_SECTION_CELLS, R_SECTION_CHECKS, TREE_SITTER, engine)
from headrace.language_table import AST, OWN  # noqa: F401  (the names the tests read through this module)
from headrace.languages import EXTENSION_MAP, FAMILY_NAMES, LANGUAGE_NAMES, LANGUAGE_TITLES  # noqa: F401

# ---------- The checks a file of a language goes through: how a result shows each ----------


class Check(NamedTuple):
    """One check of a file: its name (language_checks.CHECK_NAMES), the exemption name it falls under
    (config_exemptions.EXEMPTIBLE_CHECKS), the words a skipped_checks note that names it holds, and how its finding is
    told apart (violation type and the start of the message, after a quoted name where the message has one)"""
    name: str
    exemption: str
    note_words: Tuple[str, ...]
    violation: str
    message: str = ""

    def found(self, violation) -> bool:
        message = violation.message
        return violation.type == self.violation and (not self.message or self.message in message)


CHECKS: Tuple[Check, ...] = (
    Check("layer dependencies", "dependency", ("layer dependencies",), "dependency", "layer on the"),
    Check("naming", "naming", ("naming",), "naming"),
    Check("duplicate names", "duplication", ("duplicate detection",), "duplication"),
    Check("duplicate bodies", "duplicate_content", ("duplicate bodies",), "duplicate_content"),
    Check("file length", "size", ("file length",), "size", "file exceeds"),
    Check("function length", "size", ("function length",), "size", "function '"),
    Check("nesting depth", "size", ("nesting depth",), "size", " of nesting ("),
    Check("methods per class", "size", ("methods per class", "class methods"), "size", " methods ("),
    Check("test-file check", "test_presence", ("test file check",), "test_presence"),
    Check("forbidden patterns", "pattern", ("forbidden patterns",), "pattern"),
    Check("unused imports", "unused_import", ("unused import",), "unused_import"),
)
# The documents say the r section's checks are R's where R_ONLY_STATED names (tests/test_conformance_language_docs.py)
R_ONLY_STATED = ("CONFIG.md section 14, R structure (`r`); the README's table of supported languages (the R row "
                 "alone names the R structure checks) and its paragraph on the `r` section")
# The findings a file can carry that no check of CHECKS makes: Python's parse error, and the R manifest findings the
# layer check gives ("package ... is used but not declared"), both of type dependency or parse_error
OTHER_FINDINGS = ("parse_error",)


# How a file of the language is read (the table's read_with)
reader = table.read_with


def expected(language: str, check: str, with_tree_sitter: bool) -> str:
    """What a result of a file that would earn the check's finding carries today, by the table's cell: "finding",
    "note" (a skipped_checks sentence that names the check: its engine's extra is missing, or the check is not made
    for the language, ruling Q10) or "nothing" (the check silently does not run), per environment"""
    used = engine(language, check)
    if used is None:
        return "note" if CELLS[(language, check)].not_made else "nothing"
    if used == TREE_SITTER and not with_tree_sitter:
        return "note"
    return "finding"


# ---------- The root markers: what the README's table writes, and the smallest project each marks ----------

def _with(source: str, **files: str) -> Dict[str, str]:
    return {**{name.replace("__", "/"): text for name, text in files.items()}, source: "x = 1\n"}


_SLN_LINE = 'Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "App", "App\\App.KIND", "{1}"\r\nEndProject\r\n'
_SLN = "Microsoft Visual Studio Solution File, Format Version 12.00\r\n" + _SLN_LINE
_SLNX = '<Solution>\n  <Project Path="App/App.KIND" />\n</Solution>\n'
_CPP = "src/main.cpp"

MARKERS: Dict[str, Dict[str, Dict[str, str]]] = {
    "python": {name: {name: "", "app.py": "x = 1\n"} for name in ("setup.py", "pyproject.toml", "requirements.txt")},
    "javascript": {"package.json": {"package.json": "{}\n", "index.js": "let x = 1;\n"}},
    "typescript": {"package.json": {"package.json": "{}\n", "tsconfig.json": "{}\n", "index.ts": "let x = 1;\n"},
                   "tsconfig.json": {"tsconfig.json": "{}\n", "index.ts": "let x = 1;\n"}},
    "go": {name: {name: "module x\n", "main.go": "package main\n"} for name in ("go.mod", "go.work")},
    "java": {name: {name: "", "src/main/java/App.java": "class App {}\n"}
             for name in ("pom.xml", "build.gradle", "settings.gradle")},
    "kotlin": {**{name: {name: "", "src/main/kotlin/App.kt": "class App\n"}
                  for name in ("build.gradle.kts", "settings.gradle.kts")},
               "src/main/kotlin": {"src/main/kotlin/App.kt": "class App\n"}},
    "rust": {"Cargo.toml": {"Cargo.toml": '[package]\nname = "x"\n', "src/lib.rs": "fn x() {}\n"}},
    "php": {"composer.json": {"composer.json": "{}\n", "src/a.php": "<?php\n"}},
    "csharp": {"*.csproj": {"App.csproj": "<Project />\n", "Program.cs": "class P {}\n"},
               "*.sln": {"App.sln": _SLN.replace("KIND", "csproj"), "App/App.csproj": "<Project />\n",
                         "App/Program.cs": "class P {}\n"},
               "*.slnx": {"App.slnx": _SLNX.replace("KIND", "csproj"), "App/App.csproj": "<Project />\n",
                          "App/Program.cs": "class P {}\n"}},
    "swift": {"Package.swift": {"Package.swift": "// swift-tools-version:5.9\n", "Sources/App/main.swift": "let x = 1\n"},
              "*.xcodeproj": {"App.xcodeproj/project.pbxproj": "{}\n", "App/App.swift": "let x = 1\n"},
              "*.xcworkspace": {"App.xcworkspace/contents.xcworkspacedata": "<Workspace/>\n",
                                "App/App.swift": "let x = 1\n"}},
    "cpp": {**{name: {name: "", _CPP: "int x;\n"}
               for name in ("CMakeLists.txt", "meson.build", "vcpkg.json", "conanfile.txt", "conanfile.py",
                            "compile_commands.json", "Package.swift", "Makefile", "GNUmakefile", "BUILD",
                            "BUILD.bazel", "WORKSPACE", "MODULE.bazel")},
            "*.vcxproj": {"App.vcxproj": "<Project />\n", _CPP: "int x;\n"},
            "*.sln": {"App.sln": _SLN.replace("KIND", "vcxproj"), "App/App.vcxproj": "<Project />\n", _CPP: "int x;\n"},
            "*.slnx": {"App.slnx": _SLNX.replace("KIND", "vcxproj"), "App/App.vcxproj": "<Project />\n",
                       _CPP: "int x;\n"}},
    "r": {name: {name: "Package: x\n" if name == "DESCRIPTION" else "", "R/a.R": "x <- 1\n"}
          for name in ("DESCRIPTION", "renv.lock", "_targets.R", "App.Rproj")},
}
# The README writes the R project file as a glob
MARKERS["r"]["*.Rproj"] = MARKERS["r"].pop("App.Rproj")

# The detection's fallback, a recorded fact (the designer's answer of 2026-11-28, item 7 (i); the trial of the
# measurement): without any marker the detection answers python, so a shared naming.functions: snake_case (reach
# primary) does not reach the two .js files, which keep the built-in camelCase; with package.json the primary is
# javascript and it reaches them. The program stays; revisited with the design of scan.detect_by_files (answer 31)
FALLBACK = {"files": {"src/app.js": "function load_items() { return 1; }\n",
                      "src/util.js": "function run_app() { return 1; }\n"},
            "rules": "naming:\n  functions: snake_case\n", "primary": "python",
            "marker": {"package.json": "{}\n"}, "marked": "javascript",
            "flagged": {"src/app.js": ["load_items"], "src/util.js": ["run_app"]}}
# Its twin with scan.detect_by_files true (the designer's answer 31, the lead's ruling F5): the primary of a project no
# marker decides is taken from its files, javascript, and the shared naming.functions: snake_case reaches them
FALLBACK_BY_FILES = {**FALLBACK, "rules": FALLBACK["rules"] + "scan:\n  detect_by_files: true\n",
                     "primary": "javascript", "flagged": dict.fromkeys(FALLBACK["files"], [])}

# The vendored directories, a stated cell per language and no defect (the designer's answer of 2026-11-29 on
# third_party, option A: as today): a first directory named as source_walk.CPP_VENDORED_DIRS names (third_party,
# external and so on) is vendored for C++ only; in every other language it is ordinary source. If a default is ever
# wanted elsewhere, its form is C++'s (the directory scanned, with a note), never leaving the directory out of the
# scan; until then a project exempts such a directory itself (headrace init proposes the exemption, whose reason every
# result shows). tests/test_conformance_vendored_directory.py holds each cell to the program
VENDORED = ("vendored: the files are scanned, keep file length and their place in the graph, and skip naming, "
            "duplicates, the test-file check and the dangerous calls")
VENDORED_CPP_ONLY = ("ordinary source, checked as any other file: the rule is C++'s alone and no default changes, since "
                     "leaving such a directory out of the scan would drop its files from every result with no line "
                     "that says so, and no key could bring a project's own code in such a directory back (scope "
                     "cannot include what the scan skips)")
VENDORED_DIRECTORY_CELLS: Dict[str, str] = {row.name: VENDORED if row.name == "cpp" else VENDORED_CPP_ONLY
                                            for row in table.ROWS}


# ---------- The rows: the program's table ----------

ROWS = table.ROWS
BY_NAME = table.ROW


# ---------- The places that enumerate the languages by name ----------

# Two names make a list (the review of S5: lists of two or three names were written by hand below a threshold of four)
PLACE_SCAN_THRESHOLD = 2
# What a place is after stage S5. Every list of the languages that a subset of the table equals reads the table (an
# import of it); what the scan still finds is one of these:
TABLE = "the table itself: an order or a row's own value written once"
KEYED = "a table of its own keyed by language, whose content is new by nature for a language (code, texts, data)"
GRAMMAR_FACT = "a fact of each tree-sitter grammar's node shapes, kept by the tree-sitter reader"
RULE = "a per-language rule inside a check or a reader: which languages it applies to is part of the rule"
NOT_NAMES = "words that equal names of languages but mean something else (directories, extensions without the dot)"
LEFT = "a list in a module another stream owns (stage S5, wave of 2026-11-23): left for its owner"


class Place(NamedTuple):
    """A place (module and the name its literal is bound to, or the function it is in), its kind (KEYED, GRAMMAR_FACT,
    LEFT), the names it must hold by the table (a subset the table names; tree-sitter's own names for the grammars;
    None for a grammar fact, which holds grammars of the table), the names the code adds beside the literal, and the
    rule or reason"""
    module: str
    name: str
    kind: str
    holds: Optional[Tuple[str, ...]]
    names: Tuple[str, ...]
    note: str = ""


def _place(module, name, kind, holds, adds=(), note=""):
    return Place(module, name, kind, holds, adds, note)


_CFG = "config_keys.py, config_*.py (the lint of rules check: config_lint*.py) and cli_rules*.py are stream cfg's"

PLACES: Tuple[Place, ...] = (
    _place("language_table", "EXTENSION_ORDER", TABLE, LANGUAGE_NAMES, note="the key order of EXTENSION_MAP, as main"),
    _place("language_table", "ROWS", TABLE, ("typescript", "tsx"), note="TypeScript's two grammars, in its row"),
    _place("language_checks", "UNMEASURED_SHAPES", TABLE, ("javascript", "typescript"),
           note="the languages whose class methods function length does not measure, a cell of the table"),
    _place("language_checks", "CLASS_WALK_LANGUAGES", TABLE,
           ("javascript", "typescript", "java", "kotlin", "php", "csharp", "swift", "cpp"),
           note="the languages whose grammars the class walk reads (ts_languages.CLASS_RULES, held equal by "
                "tests/test_class_methods_check.py), a fact of the table"),
    _place("language_checks", "CONTENT_RULE", TABLE, ("cpp", "rust"),
           note="the languages whose test code is known by its content too (a C++ test head or framework include, a "
                "Rust #[cfg(test)] module or #[test] function): the matrix's predicate of test code (the designer's "
                "answer 11e of 2026-12-07; the lead's ruling of 2026-12-08)"),
    _place("language_checks", "NAMING_TEST_FUNCTIONS", TABLE, ("python", "go", "java", "kotlin", "php", "csharp", "swift",
                                                                 "cpp"),
           note="the test functions naming leaves out, by language, the matrix's row of naming (the designer's answer "
                "12 (b) of 2026-12-08; the lead's ruling of 2026-12-08: a row keyed by language in the table is data)"),
    _place("language_checks", "TEST_FILE_READS", TABLE, ("go", "rust", "php", "csharp", "swift", "cpp", "r"),
           note="the languages whose code the test-file check reads, with what it reads, a fact of the table"),
    _place("detection", "DETECTION_ORDER", KEYED, LANGUAGE_NAMES, adds=("typescript",),
           note="the predicate of each language's markers in the order they are tried; typescript is root_language's "
                "tsconfig.json branch"),
    _place("scanner", "parsers", KEYED, table.GRAMMAR_LANGUAGES,
           note="in ProjectScanner._parse_by_language: the regex parser of each language; an R file is read by R's "
                "own reader before the table is reached"),
    _place("tree_sitter_parser", "TS_LANGUAGE_PACKS", KEYED, table.GRAMMARS, note="the package of each grammar"),
    *(_place("ts_kinds", name, KEYED, ("go", "java", "kotlin", "rust", "php", "cpp", "swift", "csharp"), note=note)
      for name, note in (("TREE_LANGUAGES", "the grammar and extension of each language whose kinds the tree gives"),
                         ("_KINDS", "the predicate of each language's kinds over the tree (KN-1)"))),
    _place("ts_kinds", "MAY_HOLD", KEYED,
           ("go", "java", "kotlin", "rust", "php", "cpp", "swift", "csharp", "javascript", "typescript"),
           note="the superset test of a text that may hold a kind (KN-1; JavaScript's and TypeScript's since js-kinds)"),
    _place("content_keywords", "KEYWORDS", KEYED, FAMILY_NAMES, note="the keywords of each family"),
    _place("core_findings", "KINDS", KEYED, FAMILY_NAMES,
           note="the default level of the dependency_cycle finding, one cell per family (brief cycle)"),
    _place("content_keywords", "KEYWORD_NOT_TYPE", KEYED, None, note="the primitive type words a family keeps"),
    _place("core_skips", "FILE_OUTSIDE_PROJECT_NOTES", KEYED, table.OWN_PROJECT_FAMILIES,
           note="the outside-project note of each family (skip_notes)"),
    _place("detected_languages", "_CANDIDATES", KEYED, table.OWN_PROJECT_LANGUAGES,
           note="the candidate markers and predicate of each language below the root"),
    _place("source_masking", "_LEXICONS", KEYED, table.LEXICON_LANGUAGES, note="how each language writes literals"),
    _place("source_masking", "_TOKEN_HANDLERS", KEYED, table.LEXICON_LANGUAGES, note="what each token opens"),
    _place("core_unclosed", "AFFECTED", KEYED,
           tuple(name for name in LANGUAGE_NAMES if name != "python"),
           note="the checks each shape of code that does not close affects, per language (AZL-31's facts)"),
    _place("source_closure", "_OPAQUE", KEYED, None,
           note="the backticked names (and R's %op% operators) the bracket count of AZL-31 reads as names"),
    _place("resolution", "FAMILY_INDEXES", KEYED, table.DISK_INDEX_FAMILIES, note="how each family's index is built"),
    _place("resolution", "MANIFEST_INDEXES", KEYED, table.MANIFEST_INDEX_FAMILIES,
           note="the index of each family whose model the scan results carry, read from manifests alone"),
    _place("ts_languages", "_TS_LANGUAGE_RULES", KEYED, table.LEXICON_GRAMMARS,
           note="the declaration node types of each grammar (Python's and JS/TS's are in ts_visit)"),
    _place("ts_languages", "_JS_TS_LANGUAGES", KEYED, tuple(grammar for row in table.ROWS if row.family == "js" for grammar in row.grammars),
           note="the grammars of the js family, whose sources mask_js masks (the site the LEXICON stream's subset step "
                "and its closing branch left: the masker; which grammars' kinds ts_kinds_js reads is the grammar rows' "
                "kinds_by_js_reader); held here to the table's js family"),
    _place("masking_lexicon", "IMPORT_HEAD", KEYED, tuple(row.name for row in table.ROWS if row.family == "jvm"),
           note="the word that heads each JVM language's import shape (the Kotlin reader and masker read Kotlin's, "
                "jvm_symbols' declaration lines both; the third look at rf3, F3), held to the table's jvm family"),
    _place("masking_lexicon", "NAMES", KEYED, LANGUAGE_NAMES,
           note="the identifier grammar of each language (design K13, the frame L0), asked by Go's readers and by "
                "the string lexers of Kotlin and PHP (lines L9 and LH); the places that still decide a name by a "
                "literal of their own are listed by tests/test_names_ask_the_lexicon.py"),
    _place("c_family", "_CF_CLASS", KEYED, None, note="the C-family recognizer's class keywords per language"),
    _place("c_family", "_CF_NAMESPACE", KEYED, None, note="the C-family recognizer's namespace rule per language"),
    _place("c_family_syntax", "_CF_MODIFIERS", KEYED, None, note="the C-family modifiers per language"),
    _place("tools/explain_tools", "NO_INHERITANCE_FIXES", KEYED, None, note="the sharing advice texts per language"),
    _place("ts_languages", "CLASS_RULES", GRAMMAR_FACT, None,
           note="the class walk's declarations, bodies and members of each grammar (methods per class, W1)"),
    _place("ts_languages", "_FUNCTION_BODIES", GRAMMAR_FACT, None,
           note="the grammars whose function body is a named node that opens with {"),
    _place("ts_languages", "_TS_CONTAINER_TYPES", GRAMMAR_FACT, None, note="the container node types of each grammar"),
    _place("ts_visit", "_TS_RECOVERY_STOPS", GRAMMAR_FACT, None,
           note="the function body node types that end the container recovery below an error (C++, Java)"),
    _place("ts_visit", "_declared_function_record", GRAMMAR_FACT, None,
           note="the grammars whose names may be written in backticks"),
    _place("ts_extract", "RECEIVER_WRAPPERS", GRAMMAR_FACT, None,
           note="the node kinds of each grammar that only wrap their operand, between a member read and its receiver "
                "call (line K8 L3)"),
    _place("ts_nesting", "NESTING_TABLES", GRAMMAR_FACT, None,
           note="the node types of each grammar that open a level of the nesting depth (answer 24a)"),
    _place("checkers/dependency", "layer_edges", RULE, None, note="C# and Swift files link through usings/imports"),
    _place("checkers/dependency_packages", "pairs", RULE, None, note="Swift and R report the package name"),
    _place("content_hash", "_tokens_for", RULE, None, note="the languages where $ starts a name"),
    _place("checkers/family_test_rules", "jvm_main_source_set_end", NOT_NAMES, None,
           note="the source-set directories src/main/java and src/main/kotlin"),
    _place("checkers/coverage_rules", "JS_TEST_EXTENSIONS", NOT_NAMES, None, note="extensions without the dot"),
    _place("core_second_opinion_closed", "INTERPRETERS", NOT_NAMES, None,
           note="file names of programs that run what they are given, each with its code options (the lead's "
                "rulings M4 of 2026-11-30 and on the second look's L1)"),
    _place("config_keys", "_COMMON_NAMES", LEFT, table.COMMON_NAME_FAMILIES,
           note=_CFG + "; it can import language_table.COMMON_NAME_FAMILIES"),
    _place("config_keys", "_CONTAINERS", LEFT, None, note=_CFG + "; the families with nested named functions"),
    _place("config_keys", "FAMILY_SIZES", LEFT, None,
           note=_CFG + "; each family's built-in size limits (design A), from which the families of methods per class "
                       "off by default derive (_CLASS_OFF), held equal to the cells by tests/test_config_keys_checks.py "
                       "and to the design's table by tests/test_size_limits_by_family.py"),
    _place("config_lint_families", "families", LEFT, table.EVERY_SCAN_FAMILIES, note=_CFG + "; EVERY_SCAN_FAMILIES"),
    _place("config_lint_languages", "checked", LEFT, table.EVERY_SCAN_FAMILIES, note=_CFG + "; EVERY_SCAN_FAMILIES"),
    # init's proposal for test files (stream init-paths): the names of each family's test-file rule (its directories are
    # the family rows' test_dir_names in the table)
    _place("config_proposal_globs", "_RULE_NAMES", RULE, None, note="the test names a rule holds beside test_patterns"),
    # the row "#if depth" of the one table of budgets (line K16 Qt, N-89): the limit and the checks of the #if nesting
    # the C++ and Swift walks follow, each language's own
    _place("budgets", "TABLE", KEYED, ("cpp", "swift"), note="the limit and the checks of each walk's #if nesting"),
)

# The places that write extensions by hand outside language_suffixes (the review of S5, finding 4): lists of at least
# EXTENSION_SCAN_THRESHOLD extensions of the table; a list a suffix constant equals reads the constant
EXTENSION_SCAN_THRESHOLD = 2
EXTENSION_PLACES: Tuple[Place, ...] = (
    _place("tree_sitter_parser", "LANGUAGE_MAP", KEYED, None, note="the grammar of each extension"),
    _place("core_unclosed", "_JSX_SUFFIXES", RULE, None,
           note="the files written in JSX, whose text the counter of AZL-31 cannot tell from code without tree-sitter"),
    _place("checkers/coverage_rules", "PYTHON_SOURCES", RULE, None, note="the Python files that need a test (no .pyi)"),
    _place("checkers/coverage_rules", "JS_SOURCES", RULE, None, note="the JS/TS files that need a test, in its order"),
    _place("checkers/dependency_classify", "JS_RESOLVE_EXTENSIONS", RULE, None,
           note="the order a relative JS/TS import is tried in"),
    _place("resolution", "JS_EXTENSIONS", RULE, None, note="the order a JS/TS import is resolved in, with \"\" first"),
    _place("resolution", "TS_SOURCE_FOR", RULE, None, note="the TypeScript source of each JS extension written"),
    _place("cpp_files", "_SOURCE_SUFFIXES", RULE, None,
           note="equal to CPP_SOURCE_SUFFIXES + CPP_MODULE_SUFFIXES; the C++ recognizer family imports only "
                "source_masking (docs/CONTRIBUTING.md), so it cannot read the constants"),
    _place("cpp_files", "_HEADER_SUFFIXES", RULE, None, note="equal to CPP_HEADER_SUFFIXES; the same import rule"),
    _place("cpp_files", "takes_part_in_duplicates", RULE, None, note="equal to CPP_PART_SUFFIXES; the same import rule"),
    _place("jvm_detection", "found", RULE, None,
           note="equal to JVM_SUFFIXES; a module split out of utils imports only what utils imports (test_split_e)"),
    _place("jvm_detection", "_gradle_layout", RULE, None, note="equal to JVM_SUFFIXES; the same import rule"),
    _place("source_walk_r", "DOCUMENT_SUFFIXES", RULE, None,
           note="the R documents a walk skips, with .Rmarkdown; source_walk_r imports nothing from Headrace"),
)


def expected_names(place: Place) -> Optional[set]:
    """The names the place must hold by the table, None where its rule is its own (a grammar fact, a rule, keyed
    content without a subset)"""
    return None if place.holds is None else set(place.holds)


def held_names(place: Place, literal: set) -> set:
    """The names a place holds: its literal's and those the code adds"""
    return set(literal) | set(place.names)
