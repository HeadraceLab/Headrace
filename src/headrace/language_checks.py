"""
Language checks - per language and check: whether the check runs, with which engine, and what the result says where
it does not (part of the table of languages, language_table)

A cell of the table is a language and one of the ten checks of a file. It states the engine the check runs with for a
file of the language (Python's ast, Headrace's own reader, tree-sitter), or none; where it runs with tree-sitter, what a
result carries without the extra (a skipped_checks note that names the check); where it does not run, the fact and
the note the result carries (ruling Q10: "<checks>: not made for this language", core_language_notes). The four checks of the
r section are R's by nature. The program reads its subsets (languages_running, families_running); the documents'
tables are held to it by tests/test_conformance_language_docs.py.
"""
from typing import Dict, NamedTuple, Optional, Tuple

from .language_table import AST, FAMILY_ROWS, OWN, ROW, ROWS

TREE_SITTER = "tree-sitter"
# The lines of Python source with comments and the text of strings masked by Python's one lexer (python_syntax, the
# grammar of Python 3.14 on every interpreter, the code of the fields of f-strings and t-strings kept), which the custom
# patterns read (python_syntax.mask_python)
PYTHON_LEXER = "Headrace's lexer of Python"
# The checks of a file, in the order of docs/GUIDE.md's feature table
CHECK_NAMES = ("layer dependencies", "naming", "duplicate names", "duplicate bodies", "file length", "function length",
               "nesting depth", "methods per class", "test-file check", "forbidden patterns", "unused imports")
# What each check of a file reads (the review of engine-matrix, M1): the syntax of the file, which its family's reader
# gives (Python's ast, Headrace's own reader, tree-sitter's tree); its lines; or its name. Only a check that reads syntax
# runs with the reader: file length counts the lines of a file no reader reads, and the test-file check goes by name
SYNTAX, LINES, NAMES = "syntax", "lines", "names"
READS = {"layer dependencies": SYNTAX, "naming": SYNTAX, "duplicate names": SYNTAX, "duplicate bodies": SYNTAX,
         "file length": LINES, "function length": SYNTAX, "nesting depth": SYNTAX, "methods per class": SYNTAX,
         "test-file check": NAMES, "forbidden patterns": SYNTAX, "unused imports": SYNTAX}
# The engines of the checks that read no syntax: the file's lines, the file's name
LINE_COUNT, FILE_NAME = "the file's lines", "the file's name"
# What the test-file check reads of a file's code, by language, in the words its finding and the matrix give (the
# review of engine-matrix, second look, M3): the check (checkers/coverage.py) reads the code of these languages alone;
# for the others the file's name decides. A Go file's //go:build line makes the test file of its stem without the
# suffix count; a Rust file's own tests need no test file; the others' code decides whether the file needs a test
# What a reading serves: the built-in test-file names (Go's build line adds the name of its stem without the suffix, so
# under a plain test_presence.patterns list, which replaces the built-in lookup, it reads nothing), or whether the file
# needs a test at all (under every form)
BUILT_IN_NAMES, NEEDS_A_TEST = "the built-in names", "whether the file needs a test"


class CodeReading(NamedTuple):
    """A row of TEST_FILE_READS: the words (what the check reads, as the finding and the matrix say it) and what the
    reading serves (BUILT_IN_NAMES or NEEDS_A_TEST; the stream append, the lead's answer of 2026-12-03). str() and a
    format give the words, so a message formats the row itself; equality, a copy and a pickle hold both fields (queue
    row PD-1, the row type the review of append asked for)"""
    words: str
    serves: str

    def __str__(self) -> str:
        return self.words


TEST_FILE_READS: Dict[str, CodeReading] = {
    "go": CodeReading("its //go:build line", BUILT_IN_NAMES),
    "rust": CodeReading("its #[test] functions and #[cfg(test)] modules", NEEDS_A_TEST),
    "php": CodeReading("whether it declares a class-like type or a function", NEEDS_A_TEST),
    "csharp": CodeReading("whether it declares a method with a body", NEEDS_A_TEST),
    "swift": CodeReading("whether it declares a func with a body or an @main type", NEEDS_A_TEST),
    "cpp": CodeReading("its test heads, test-framework includes and function bodies", NEEDS_A_TEST),
    "r": CodeReading("whether it defines a function", NEEDS_A_TEST),
}
# What a check that reads no syntax reads of the code, by language (the matrix's remark): check -> language -> words
CODE_READ_BY: Dict[str, Dict[str, CodeReading]] = {"test-file check": TEST_FILE_READS}
# The checks that measure functions: tree-sitter's for a language with a grammar, Python's ast, R's own reader (the
# nesting depth, size.max_nesting, is measured with the lengths and made only where a limit is in effect)
FUNCTION_CHECKS = ("function length", "duplicate bodies", "nesting depth")
# The languages whose grammars the class walk reads (ts_languages.CLASS_RULES, a module of the scan layer this one may
# not import; tests/test_class_methods_check.py holds the two equal): methods per class runs for them with tree-sitter,
# off by default (the designer's answer 13 of 2026-12-03, entry 4)
CLASS_WALK_LANGUAGES = ("javascript", "typescript", "java", "kotlin", "php", "csharp", "swift", "cpp")
# Their labels as a sentence names them ("JavaScript/TypeScript, Java, Kotlin, PHP, C#, Swift and C++"): the one list
# of the words the messages, the presets' descriptions and init's header give (the look's L3)
_CLASS_WALK_LABELS = tuple(dict.fromkeys(ROW[name].label for name in CLASS_WALK_LANGUAGES))
CLASS_WALK_WORDS = ", ".join(_CLASS_WALK_LABELS[:-1]) + " and " + _CLASS_WALK_LABELS[-1]
# What a cell says beside its engine: R's own reader counts the levels that braces open (ruling N4)
REMARKS = {("r", "nesting depth"): "braces only: a body without braces opens no level"}
# The two predicates of test code (the designer's answer 11e of 2026-12-07: "path (and the project's test locations)
# and path plus content"): the path rule of the language with the test locations the project declares (PHP's
# autoload-dev paths, a C# test project, a Swift test module: checkers.project_tests), and that with what the file
# contains, where a language gives a rule of content (C++: a test head or an include of a test framework,
# content_hash.is_test_code; Rust: a module compiled only for tests and its test functions)
BY_PATH, BY_CONTENT = "by its path", "by its path and its content"
# The languages whose duplicate detection and test-file check know test code by its content too, each with the
# predicate (data keyed by language: the rule of content is the language's, a C++ test head or framework include read
# by content_hash.is_test_code and cpp_files.is_cpp_test_file, a Rust #[cfg(test)] module or #[test] function read by
# the Rust index and symbols); every other language: BY_PATH
CONTENT_RULE = {"cpp": BY_CONTENT, "rust": BY_CONTENT}
# The rule of Rust's dependency cycles, neither of the two (the lead's ruling H1 of 2026-12-09, in the words of
# docs/CHANGELOG.md's entry "Rust test code in file cycles"): a use compiled only for tests, under a cfg that requires
# test, in a test function, in a file of a test target, or in a file a #[cfg(test)] mod declares
# (rust_cycles.edges_of_test_code); the path rule is not asked
COMPILED_FOR_TESTS = "the uses that only test code compiles"
# The test functions naming does not judge, by language (the designer's answer 12 (b) of 2026-12-08; checkers/
# naming_languages: the types and constants of test code are checked, and naming reads no test location a project
# declares); Python's and C++'s are the frameworks' hooks by their name (checkers/naming _HOOK_PREFIXES,
# _OVERRIDE_METHOD_NAMES, whose whole rule CONFIG.md section 3 writes, the cell naming it; C++'s cell names the methods
# of checkers.naming_languages.CPP_FRAMEWORK_NAMES in the place of {gtest_methods}, which the matrix fills: this table
# may not read the checks, .headrace/rules.yaml's layers); JavaScript, TypeScript, Rust and R judge every function of
# test code
_BY_THE_PATH_RULE = "every function of a file that is test code by the path rule"
_JVM_TEST_FUNCTIONS = ("the functions with a test annotation, and in Kotlin with a backticked name, of a file that is "
                       "test code by the path rule")
NAMING_TEST_FUNCTIONS = {
    "python": "the framework hooks by their name, wherever the file lies, as CONFIG.md, section 3 lists them, such as "
              "`setUp...`, `tearDown...` and the method `runTest`",
    "go": "the `Test`, `Benchmark`, `Example` and `Fuzz` functions of a file named `*_test.go`",
    "java": _JVM_TEST_FUNCTIONS, "kotlin": _JVM_TEST_FUNCTIONS,
    "php": "the methods that are tests by an attribute, a docblock or their name, `#[Test]`, `@test` or `test...`, "
           "wherever the file lies",
    "csharp": f"{_BY_THE_PATH_RULE}, and the methods with a test attribute such as `[Fact]` or `[Test]`",
    "swift": f"{_BY_THE_PATH_RULE}, the `@Test` functions, and the methods with no parameters whose names begin "
             "`test`, in a type that inherits from a name ending in `TestCase`",
    "cpp": "GoogleTest's methods {gtest_methods}, wherever the file lies, and " + _BY_THE_PATH_RULE
           + " or by its content: a test head or an include of a test framework",
}

# The key that switches on a check that is off by default (the cell says "available, off by default", entry 4; the
# lead's ruling L8 of 2026-12-04 gives the words to the other two such checks in the table): check -> key
DEFAULT_OFF = {"methods per class": "size.max_class_methods", "nesting depth": "size.max_nesting",
               "unused imports": "unused_imports.enabled"}
# The checks of the r section: R concepts, configured in the r section
R_SECTION_CHECKS = ("script_structure", "implicit_global", "side_effect", "artifact_placement")
R_ONLY = "R only, by its nature"
# The remark of a check that leaves test code out, with its predicate in the place of {}: the whole file, or the part
# the check leaves out (naming's test functions, the entry-point rule of script_structure, Rust's uses in cycles)
TEST_CODE_LEFT_OUT = "test code left out {}"
# (the r section's checks read from R_SECTION_CHECKS; the check of dependency cycles is a kind of its own, which the
# matrix joins with its row, TEST_EDGES, and its form, EDGES_LEFT_OUT, by core_findings' name: core_findings reads this
# module while it is imported)
_NAMING = "naming"
_SCRIPT_STRUCTURE, _IMPLICIT_GLOBAL = R_SECTION_CHECKS[:2]
LEFT_OUT_FORMS = {_NAMING: "test functions left out: {}",
                  _SCRIPT_STRUCTURE: "test code left out of the entry-point rule {}"}
EDGES_LEFT_OUT = "{} left out"
# What a result carries for a tree-sitter check without the extra
NOTE_WITHOUT_TREE_SITTER = "a skipped_checks note that names the check (install the tree-sitter extra)"
# The checks that read Python's tree alone (methods per class: and the trees of the class walk's languages,
# CLASS_WALK_LANGUAGES): for another language they are not made, and the result says so in one note (NOT_MADE, ruling
# Q10 (a))
PYTHON_TREE_ONLY = {
    "methods per class": "a {title} class with more methods than max_class_methods gets no finding: no reader of "
                         "{title} counts the methods of a class",
    "unused imports": "with unused_imports.enabled, an unused import of a {title} file gets no finding: the check "
                      "reads Python's tree only",
}
# What the result of a file carries for the checks not made for its language (ruling Q10 (a))
NOT_MADE = "a skipped_checks note that names the check: not made for this language"
# The shapes of function the function length check does not measure, by language, with the words a skipped_checks
# note names them in (ruling Q10 (b); core_language_notes.shapes_note, for a file that holds one)
UNMEASURED_SHAPES: Dict[str, Dict[str, str]] = {
    # Python: a lambda outside every def (queue row KN-1; read by Python's ast)
    "python": {"lambda at module level": "lambdas at module level", "lambda in a class body": "lambdas in class bodies"},
    # Go, Java, Kotlin, Rust, PHP and C++: read from the tree of the parse that measures the file (ts_kinds; KN-1)
    "go": {"function literal at package level": "function literals at package level",
           "function literal in a composite literal at package level":
               "function literals in composite literals at package level"},
    "java": {"static initializer": "static initializers", "instance initializer": "instance initializers",
             "lambda in a field initialiser": "lambdas in field initialisers",
             "method of an anonymous class in a field initialiser": "methods of anonymous classes in field initialisers"},
    "kotlin": {"secondary constructor": "secondary constructors", "init block": "init blocks",
               "property getter": "property getters", "property setter": "property setters",
               "lambda stored in a property": "lambdas stored in properties", "lambda at top level": "lambdas at top level",
               "anonymous function in a property": "anonymous functions in properties"},
    "rust": {"closure in a static initialiser": "closures in static initialisers", "closure in a const": "closures in consts",
             "function in a macro invocation": "functions in macro invocations"},
    "php": {"closure at file level": "closures at file level",
            "closure passed to a call at file level": "closures passed to calls at file level",
            "arrow function at file level": "arrow functions at file level"},
    "cpp": {"lambda at namespace level": "lambdas at namespace level",
            "lambda in a default member initialiser": "lambdas in default member initialisers"},
    # JavaScript and TypeScript: the methods of classes (the class walk's records with the extra, the own reader without),
    # and the twelve kinds read from the tree of the parse that measures the file (ts_kinds_js; the stream js-kinds)
    **{language: {"class method": "methods of classes", "object literal method": "object literal methods",
                  "arrow function in a class field": "arrow functions in class fields",
                  "function expression in a class field": "function expressions in class fields",
                  "class static block": "class static blocks", "callback at module level": "callbacks at module level",
                  "anonymous function assigned to a member": "anonymous functions assigned to members",
                  "arrow function assigned to module.exports": "arrow functions assigned to module.exports",
                  "anonymous function assigned to module.exports": "anonymous functions assigned to module.exports",
                  "export default arrow": "export default arrows",
                  "export default anonymous function": "export default anonymous functions",
                  "function in an object property": "functions in object properties",
                  "immediately invoked function": "immediately invoked functions"}
       for language in ("javascript", "typescript")},
    "swift": {"computed property": "computed properties", "operator function": "operator functions",
              # queue row KN-1, read from the tree of the parse that measures the file (ts_kinds)
              "property observer": "property observers", "closure stored in a property": "closures stored in properties",
              "closure called to initialise a property": "closures called to initialise properties",
              "closure at file level": "closures at file level",
              "closure passed to a call at file level": "closures passed to calls at file level",
              "top-level code": "statements of top-level code"},
    # C#: the get, set and init accessors of a property or an indexer, with a body or an expression (an
    # expression-bodied property or indexer holds one; second look N5), the add and remove accessors of an event,
    # operators and conversion operators with a body (queue row SR-1)
    "csharp": {"property accessor": "property accessors", "event accessor": "event accessors", "operator": "operators",
               "conversion operator": "conversion operators",
               # queue row KN-1, read from the tree of the parse that measures the file (ts_kinds)
               "lambda in a field initialiser": "lambdas in field initialisers",
               "lambda in a property initialiser": "lambdas in property initialisers",
               "anonymous method in a field initialiser": "anonymous methods in field initialisers",
               "lambda in top-level statements": "lambdas in top-level statements",
               "top-level statements": "top-level statements"},
}
_TREE_SITTER_LEAVES_OUT = {language: tuple(shapes) for language, shapes in UNMEASURED_SHAPES.items()}
# The shapes each check of the functions does not measure, one table per check: check -> language -> shapes (keys of
# UNMEASURED_SHAPES, whose words the notes and the matrix give). The three read the functions of tree-sitter's tree,
# which leaves these shapes out (ts_languages); function length and nesting depth say so in a note of a file that holds
# one (core_language_notes), duplicate bodies does not find two of them with one body
UNMEASURED_BY_CHECK: Dict[str, Dict[str, Tuple[str, ...]]] = {
    "function length": _TREE_SITTER_LEAVES_OUT, "nesting depth": _TREE_SITTER_LEAVES_OUT,
    "duplicate bodies": _TREE_SITTER_LEAVES_OUT}

# The parts of a check whose engines differ for a language read with Python's ast: (check -> (part, engine), ...).
# Forbidden patterns: the dangerous calls read the syntax tree, the custom patterns the masked lines
# (checkers/dangerous_calls/python._found_python); for the other languages both parts read Headrace's own reader
AST_PARTS: Dict[str, Tuple[Tuple[str, str], ...]] = {
    "forbidden patterns": (("dangerous calls", AST), ("custom patterns", PYTHON_LEXER))}

# The checks docs/GUIDE.md's table of supported languages does not name in its Checks column though they run: check ->
# the fact (none since the table names duplicate bodies)
README_UNNAMED_CHECKS: dict = {}


class Cell(NamedTuple):
    """A language and a check: the engine (AST, OWN, TREE_SITTER; None where the check does not run), what the result
    carries without the engine's extra ("" where nothing is missing), the fact where the check does not run, what
    the result carries there (NOT_MADE), a remark on how the engine makes it (REMARKS), and the parts of the check
    with the engine of each where they differ (AST_PARTS; the engine is then the one the check is said to run with),
    and the family whose reader reads the file for the check ("" where it reads no syntax or does not run): a checker
    that chooses a reader by the language asks this field (ForbiddenPatternChecker, its _found_<reader>), and
    tests/test_patterns_dispatch_readers.py holds that the reader of that family and of the cell's engine runs; and
    the key that switches the check on where it runs off by default ("" where it runs whenever it applies: DEFAULT_OFF)"""
    engine: Optional[str]
    without_extra: str = ""
    fact: str = ""
    not_made: str = ""
    remark: str = ""
    parts: Tuple[Tuple[str, str], ...] = ()
    reader: str = ""
    default_off: str = ""


def _cell(language: str, check: str) -> Cell:
    cell = _engine_cell(language, check)
    # Off by default where it runs: Python's methods per class is the one cell of these checks that runs whenever it
    # applies (its built-in limit, rule 1 of entry 4: "Python's default (20) is unchanged"; the value is the table's
    # since design A, config_keys.FAMILY_SIZES)
    if cell.engine is not None and check in DEFAULT_OFF and (language, check) != ("python", "methods per class"):
        return cell._replace(default_off=DEFAULT_OFF[check])
    return cell


def _engine_cell(language: str, check: str) -> Cell:
    row = ROW[language]
    if READS[check] != SYNTAX:
        return Cell(LINE_COUNT if READS[check] == LINES else FILE_NAME)
    if row.reader == AST:
        return Cell(AST, parts=AST_PARTS.get(check, ()), reader=row.family)
    if check == "methods per class" and language in CLASS_WALK_LANGUAGES:
        return Cell(TREE_SITTER, NOTE_WITHOUT_TREE_SITTER, reader=row.family)
    if check in PYTHON_TREE_ONLY:
        return Cell(None, fact=PYTHON_TREE_ONLY[check].format(title=row.title), not_made=NOT_MADE)
    if check in FUNCTION_CHECKS and row.grammars:
        return Cell(TREE_SITTER, NOTE_WITHOUT_TREE_SITTER, reader=row.family)
    return Cell(OWN, remark=REMARKS.get((language, check), ""), reader=row.family)


CELLS: Dict[Tuple[str, str], Cell] = {(row.name, check): _cell(row.name, check) for row in ROWS for check in CHECK_NAMES}
# The cells of the r section: Headrace's own reader for R, R_ONLY for every other language
R_SECTION_CELLS: Dict[Tuple[str, str], str] = {(row.name, check): OWN if row.name == "r" else R_ONLY
                                               for row in ROWS for check in R_SECTION_CHECKS}


def engine(language: str, check: str) -> Optional[str]:
    """The engine a check runs with for a file of the language, None where it does not run"""
    return CELLS[(language, check)].engine


def languages_running(check: str) -> Tuple[str, ...]:
    """The languages a check runs for, in the order of the rows"""
    return tuple(row.name for row in ROWS if CELLS[(row.name, check)].engine is not None)


# Which predicate each check that leaves test code out uses, by language (the matrix's remark: "the table names, for
# each check, which predicate it uses and why"): duplicate bodies, duplicate names and the test-file check read the
# content where the language gives a rule of it (CONTENT_RULE), because test code duplicates on purpose (duplicate
# bodies alone compare test code, with duplication.content.include_tests); methods per class reads the path alone,
# for the languages of the class walk (Python's reads its test files: entry 4, the lead's ruling NS13 B;
# core_class_methods). tests/test_test_code_predicates.py holds every cell to what the checks do with a file of test
# content
TEST_CODE: Dict[str, Dict[str, str]] = {
    **{check: {language: CONTENT_RULE.get(language, BY_PATH) for language in languages_running(check)}
       for check in ("duplicate bodies", "duplicate names", "test-file check")},
    "methods per class": {language: BY_PATH for language in CLASS_WALK_LANGUAGES},
    # The rows of the designer's answer 12 (b) of 2026-12-08: naming leaves the test functions of NAMING_TEST_FUNCTIONS
    # out; the r section's implicit globals (the checked file and the definers) and its entry-point rule leave a test
    # file out by the path rule (checkers/r_structure, r_globals)
    _NAMING: NAMING_TEST_FUNCTIONS,
    **{check: {language: BY_PATH for (language, name), engine in R_SECTION_CELLS.items()
               if name == check and engine == OWN} for check in (_IMPLICIT_GLOBAL, _SCRIPT_STRUCTURE)},
}
# The row of Rust's test-only cycle edges (the check of dependency cycles: language -> rule): the uses that only test
# code compiles (COMPILED_FOR_TESTS)
TEST_EDGES = {"rust": COMPILED_FOR_TESTS}


def families_with_engine(check: str, engines: Tuple[str, ...]) -> Tuple[str, ...]:
    """The families whose languages run a check with one of the engines, in the order of the families"""
    return tuple(family.name for family in FAMILY_ROWS
                 if any(CELLS[(name, check)].engine in engines for name in family.languages))


def families_running(check: str) -> Tuple[str, ...]:
    """The families a check runs for (for one of their languages), in the order of the families"""
    running = set(languages_running(check))
    return tuple(family.name for family in FAMILY_ROWS if running & set(family.languages))


def default_off_families(check: str) -> Tuple[str, ...]:
    """The families a check runs for off by default (a cell with default_off), in the order of the families"""
    return tuple(family.name for family in FAMILY_ROWS
                 if any(CELLS[(name, check)].default_off for name in family.languages))


def checks_not_made(language: str) -> Tuple[str, ...]:
    """The checks not made for a file of the language, in the order of CHECK_NAMES (none for a name the table does not
    hold: the notes "<check> (not checked for <language>)" speak for such a file)"""
    return tuple(check for check in CHECK_NAMES if (language, check) in CELLS and CELLS[(language, check)].engine is None)


# The check of dependency cycles, made for every family (core_findings' row dependency_cycle), which the table of
# checks a file reads does not hold
DEPENDENCY_CYCLES = "dependency cycles"


def checks_made(language: str) -> Tuple[str, ...]:
    """Every check made for a file of the language: the table's checks that run for it (in the order of CHECK_NAMES),
    the dependency cycles, and for R the checks of the r section; what a file no check ran on names as not run (the
    cap on a source file: core_skips.over_cap_result)"""
    made = tuple(check for check in CHECK_NAMES if (language, check) in CELLS and CELLS[(language, check)].engine)
    r_section = tuple(check for check in R_SECTION_CHECKS if R_SECTION_CELLS.get((language, check)) == OWN)
    return made + (DEPENDENCY_CYCLES,) + r_section
