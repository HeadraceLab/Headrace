"""
Language table - one row per language and one per language family (stage S5 of the structure plan: its spine)

The one table of the languages: per language its family, title, label, extensions, root markers, how it is read, its
test-file conventions, naming defaults and standard template; per family the facts by which the program selects some
of the families. The checks each language goes through are its other part, language_checks. Every other place that
names the languages reads this table, or a named subset of it defined below with its rule; a place that keeps a
table of its own keyed by language (code or content that is new by nature for a language: a parser, a lexicon, a
grammar's node rules) is held to the subset named beside it by tests/test_language_table.py. The registry
languages.py derives LANGUAGE_NAMES, EXTENSION_MAP and LANGUAGE_TITLES from the rows. It depends on language_suffixes
alone, so every layer of the package can read it.
"""
from typing import Dict, NamedTuple, Optional, Tuple

from .language_suffixes import (CPP_SOURCE_SUFFIXES, CPP_SUFFIXES, CSHARP_SUFFIXES, GO_SUFFIXES, JS_TS_SUFFIXES,
                                JVM_SUFFIXES, PHP_SUFFIXES, PYTHON_SUFFIXES, R_SOURCE_SUFFIXES, R_SUFFIXES, RUST_SUFFIXES,
                                SWIFT_MANIFEST, SWIFT_MANIFEST_VARIANTS, SWIFT_SUFFIXES)

# How a language's files are read: Python's ast, or Headrace's own reader (recognizers, lexicons and R's reader)
AST, OWN = "ast", "Headrace's own reader"
# The engines of the kinds of finding no check of language_checks makes (core_findings.Kind.engine): the reader of the
# file's language (a reference to the row's reader, not a copy), and the program the rules name (second_opinion)
READER, PROGRAM = "the reader of the file's language", "the project's own program"

# ---------- Test-file conventions (moved from checkers/coverage_rules and coverage_languages, which re-export them) ----------

# The test names of a Java or Kotlin source file <Stem>: <Stem>Test, <Stem>Tests, <Stem>IT, Test<Stem>, <Stem>Spec, with
# either extension (a Kotlin test may cover a Java source and the other way round)
JVM_TEST_NAMES = ("{stem}Test", "{stem}Tests", "{stem}IT", "Test{stem}", "{stem}Spec")
JVM_TEST_EXTENSIONS = ("java", "kt")
# The test file named after a PHP source file <Stem>.php: PHPUnit's <Stem>Test.php, in any test directory or next to
# the source
PHP_TEST_NAMES = ("{stem}Test.php",)
# The test files named after a C# source file <Stem>.cs: <Stem>Tests.cs and <Stem>Test.cs (xUnit, NUnit and MSTest
# projects mirror src/App/Services/OrderService.cs to tests/App.Tests/Services/OrderServiceTests.cs) and
# <Stem>Specs.cs (a test file by its stem, see csharp_symbols.is_csharp_test_path), in any test location or next to
# the source; for a stem that holds a . (the part of a partial class, JArray.Async.cs, or a code-behind file,
# Checkout.cshtml.cs) the names of the stem before its first . count too (JArrayTests.cs, CheckoutTests.cs)
CSHARP_TEST_NAMES = ("{stem}Tests.cs", "{stem}Test.cs", "{stem}Specs.cs")
# The test files named after a Swift source file <Stem>.swift: <Stem>Tests.swift (XCTest and swift-testing),
# <Stem>Test.swift (swift-nio), <Stem>Spec.swift and <Stem>Specs.swift (Quick), in a test location of the Swift path
# rule, in a test module that tests the file's module, or next to the source; for Type+Category.swift the names of
# Type count too (Request+Alamofire.swift is tested by RequestTests.swift), and for a dotted stem those of the stem
# before its first .
SWIFT_TEST_NAMES = ("{stem}Tests.swift", "{stem}Test.swift", "{stem}Spec.swift", "{stem}Specs.swift")
# The test files named after a C++ source or header <stem>.<ext>: each name with every C++ source extension
# (foo.h is tested by foo_test.cc or foo_test.cpp), next to the file, in a test location of the C++ path rule, or
# next to the file's pair (design 2.7)
CPP_TEST_NAMES = ("{stem}_test{ext}", "{stem}Test{ext}", "{stem}_tests{ext}", "{stem}Tests{ext}", "test_{stem}{ext}",
                  "{stem}_unittest{ext}", "{stem}-test{ext}", "unit-{stem}{ext}")
# R (design 7): the test files of a package's R/<stem>.R, relative to the package directory (testthat, tinytest,
# plain tests/), each with either suffix; the first is the one a finding suggests
R_TEST_NAMES = ("tests/testthat/test-{stem}.R", "tests/testthat/test_{stem}.R", "inst/tinytest/test_{stem}.R",
                "inst/tinytest/test-{stem}.R", "tests/{stem}.R", "tests/test-{stem}.R")
_JS_TEST_PATTERNS = ("{stem}.test.{ext}", "{stem}.spec.{ext}")
_JVM_TEST_PATTERNS = tuple(f"{name}.{ext}" for name in JVM_TEST_NAMES for ext in JVM_TEST_EXTENSIONS)

# ---------- Test directories and layer directories (moved from the family modules, which re-export them; stream
# lang-guard-family, cluster C9) ----------

# The generic test directories, in the order init proposes them (checkers.family_test_rules.TEST_DIR_NAMES is their
# set): testdata also holds Go test fixtures (the Go toolchain ignores it, so it may contain .go files that do not
# build), and for every language its files count as test files
GENERIC_TEST_DIRS = ("tests", "test", "__tests__", "spec", "testdata")
# The directory names below which a PHP file is a test file, at any depth (matched as written; php_symbols)
PHP_TEST_DIR_NAMES = frozenset({"tests", "test", "Tests", "Test", "spec", "__tests__"})
# The directory names below which a C# file is a test file, at any depth (matched as written), and the endings of a
# directory name (App.Tests, UnitTests, IntegrationTests, App.Specs) or a file stem (OrderServiceTests.cs) that make a
# C# file a test file (csharp_symbols)
CSHARP_TEST_DIR_NAMES = frozenset({"tests", "test", "Tests", "Test"})
CSHARP_TEST_SUFFIXES = ("Tests", "Test", "Specs")
# The directory names below which a Swift file is test code, at any depth, in the order init proposes them, and the
# endings of a directory name that make it so (matched case-sensitively, O-15; swift_symbols)
_SWIFT_TEST_DIRS = ("Tests", "Test", "UITests", "tests", "test")
SWIFT_TEST_DIR_NAMES = frozenset(_SWIFT_TEST_DIRS)
SWIFT_TEST_DIR_SUFFIXES = ("Tests", "Test", "Specs")
# The directory names below which a C++ file is test code (cpp_files.is_cpp_test_path)
CPP_TEST_DIRS = frozenset({"test", "tests", "testing", "unittest", "unittests", "gtest"})
# The test directories of an R package (testthat and plain tests/, tinytest)
_R_TEST_DIRS = ("tests", "inst/tinytest")
# The layer directory names a C++ project takes beside the generic ones (config_infer.LAYER_DIR_NAMES): gui and app
# join presentation, core and engine join services (the C++ design, D18; not in the other families, where app/ is the
# application root of Laravel and Rails and core/ holds every layer of a .NET Clean Architecture solution), as
# (layer, directory names) pairs: a value of a row, which hashes and cannot be changed through a reader
CPP_LAYER_DIRS = (("presentation", ("gui", "app")), ("services", ("core", "engine")))

# ---------- Naming defaults (moved from checkers/naming, NamingChecker.LANGUAGE_DEFAULTS reads them) ----------

# JS/TS do not constrain file names by default (component files often use PascalCase, utility files often kebab-case);
# they are checked only when files is configured
_JS_NAMING = {"files": None, "classes": "PascalCase", "functions": "camelCase", "constants": "UPPER_SNAKE_CASE"}
# Java and Kotlin (one family): file names and every type kind (class, interface, enum, record, annotation, object)
# are PascalCase, functions (methods included) camelCase, constants (Java static final fields and interface fields,
# Kotlin const val) UPPER_SNAKE_CASE
_JVM_NAMING = {"files": "PascalCase", "classes": "PascalCase", "functions": "camelCase", "constants": "UPPER_SNAKE_CASE"}


class LanguageRow(NamedTuple):
    """One language: its name (as --language, HEADRACE_LANGUAGE and the language key take it), family, title (as an
    output names it), label (as the skipped notes name it: JS and TS share one), the extensions of its own source
    files, its root markers (as docs/GUIDE.md's table of languages writes them, in the order detection tries them), how
    its files are read (AST or OWN), whether its comments and literals are masked by the shared lexicon of
    source_masking (lexicon), the tree-sitter grammars that measure its functions (tree-sitter's names; none for R,
    whose lengths come from Headrace's own reader, decision 6), its default test-file names (test_patterns), its naming
    defaults and the standard template of its family"""
    name: str
    family: str
    title: str
    label: str
    extensions: Tuple[str, ...]
    markers: Tuple[str, ...]
    reader: str
    lexicon: bool
    grammars: Tuple[str, ...]
    test_patterns: Tuple[str, ...]
    naming: Dict[str, Optional[str]]
    template: str
    # The keyword columns (stream lang-guard-family), each with its comment and the default most languages take, written
    # on the rows that differ from the default:
    # records_method_classes: the language's recognizer records the class of each method, so that a function size
    # finding's subject names it (core_baseline.method_owners, ruling R2 iii); JS/TS's recognizer
    # (scanner.parse_js_symbols) records no class
    records_method_classes: bool = True
    # may_hold_jsx: a file of the language may hold JSX, whose text the count of brackets and quotes cannot tell from
    # code (core_unclosed: the tree, where tree-sitter reads the file, or the file's extension and tags decide)
    may_hold_jsx: bool = False
    # jsx_in_any_extension: a file of the language may hold JSX whatever its extension (a .js file may), so where no
    # tree decides a tag in its text means JSX (core_unclosed); TypeScript holds JSX only in its .tsx files
    jsx_in_any_extension: bool = False
    # preprocessor_directive_lines: the language's text holds preprocessor directive lines (a line that begins with #,
    # with the lines a backslash continues it on: #include, #define, #pragma, #region, #if and the like), which are no
    # statements of its declarations, so the declaration-level walker blanks them before the walk
    # (c_family.walk_c_family): C++ and C#. Swift's False is what main's literal said: Swift's #if, #warning and
    # #sourceLocation lines are compiler control statements, and Swift's files do not reach that walker (Java's, C#'s
    # and C++'s do)
    preprocessor_directive_lines: bool = False
    # textual_conditional_compilation: the language's conditional compilation is textual, so one branch of an #if may
    # leave other brackets open than another, and the bracket count of code read without a parser reads the branches
    # by the C++ reader's frame rule (source_closure.unclosed_structure; cpp_walk_directives): C++ and C#. Swift's #if
    # is syntactic (each branch is complete), and the other languages have no conditional compilation in the text
    textual_conditional_compilation: bool = False
    # masker: the name of the masker of its own that blanks the language's comments and the text of its literals, for
    # the checks that read masked code (source_decoding.masked_code calls the function _masked_by_<masker> there, as
    # ForbiddenPatternChecker calls _found_<reader> for a cell's reader): "js" for JavaScript's and TypeScript's
    # (js_masking), "r" for R's (masking_r, a document in its R chunks), "python" for Python's (python_syntax, the one
    # lexer of its strings and their fields; its ast checks read the syntax tree). "" where the code is masked by the
    # shared lexicon of source_masking (lexicon)
    masker: str = ""
    # recognizer: the name of the language's recognizer of its own, the reader of its declarations, imports and names
    # (the module <recognizer>_symbols holds it, as the families of docs/MODULE_MAP.md show: cpp_symbols, swift_symbols,
    # ...; tests/test_heavy_neighbour.py reads a language's walkers from that module): "jvm" for Java's and Kotlin's.
    # "" where the code is read by Python's ast or by the reader of JavaScript and TypeScript, which builds no name a
    # weight bounds
    recognizer: str = ""
    # hole_notations: the notations of a string's holes whose code the masked source keeps, so that every check that
    # reads masked source (source_decoding.masked_code) reads that code as it reads the same code on its own line (the
    # designer's answer 5 of 2026-12-12), the text of the string around it masked; () where the language has no such
    # hole. The column states what the lexers do (js_masking, masking_jvm_php, masking_csharp, masking_swift,
    # python_syntax): no site of the product branches on it, the documents are printed from it
    # (core_language_matrix: docs/LANGUAGES.md), and tests/test_hole_notations_ask_the_table.py holds each masker to it
    # notation by notation, in both directions
    # (ledger row N-53). Python's is the field of an f-string or t-string, read as code by its ast checks and, since
    # line L1 of design K13 (ledger row N-54), by every reader of its masked text, which python_syntax gives
    hole_notations: Tuple[str, ...] = ()


_SOLUTIONS = ("*.sln", "*.slnx")
_CPP_MARKERS = ("CMakeLists.txt", "meson.build", "vcpkg.json", "conanfile.txt", "conanfile.py", "compile_commands.json",
                "Package.swift", "Makefile", "GNUmakefile", "BUILD", "BUILD.bazel", "WORKSPACE", "MODULE.bazel",
                "*.vcxproj") + _SOLUTIONS
_JS_LABEL = "JavaScript/TypeScript"

ROWS: Tuple[LanguageRow, ...] = (
    LanguageRow("python", "python", "Python", "Python", PYTHON_SUFFIXES, ("setup.py", "pyproject.toml", "requirements.txt"),
                AST, False, ("python",), ("test_{stem}.py", "{stem}_test.py"),
                {"files": "snake_case", "classes": "PascalCase", "functions": "snake_case",
                 "constants": "UPPER_SNAKE_CASE"}, "python_standard",
                masker="python",
                hole_notations=("{...}",),
                ),
    LanguageRow("javascript", "js", "JavaScript", _JS_LABEL, JS_TS_SUFFIXES, ("package.json",), OWN, False,
                ("javascript",), _JS_TEST_PATTERNS, _JS_NAMING, "javascript_standard",
                records_method_classes=False,
                may_hold_jsx=True,
                jsx_in_any_extension=True,
                masker="js",
                hole_notations=("${...}",),
                ),
    LanguageRow("typescript", "js", "TypeScript", _JS_LABEL, JS_TS_SUFFIXES, ("package.json", "tsconfig.json"), OWN, False,
                ("typescript", "tsx"), _JS_TEST_PATTERNS, _JS_NAMING, "javascript_standard",
                records_method_classes=False,
                may_hold_jsx=True,
                masker="js",
                hole_notations=("${...}",),
                ),
    # Go: exported and unexported names are both MixedCaps (classes are type names, functions include methods,
    # constants are package-level const names); file names such as foo_test.go and foo_linux.go are snake_case
    LanguageRow("go", "go", "Go", "Go", GO_SUFFIXES, ("go.mod", "go.work"), OWN, True, ("go",), ("{stem}_test.go",),
                {"files": "snake_case", "classes": "MixedCaps", "functions": "MixedCaps", "constants": "MixedCaps"},
                "go_standard",
                recognizer="go",
                ),
    LanguageRow("java", "jvm", "Java", "Java", JVM_SUFFIXES, ("pom.xml", "build.gradle", "settings.gradle"), OWN, True,
                ("java",), _JVM_TEST_PATTERNS, _JVM_NAMING, "jvm_standard",
                recognizer="jvm",
                ),
    LanguageRow("kotlin", "jvm", "Kotlin", "Kotlin", JVM_SUFFIXES,
                ("build.gradle.kts", "settings.gradle.kts", "src/main/kotlin"), OWN, True, ("kotlin",), _JVM_TEST_PATTERNS,
                _JVM_NAMING, "jvm_standard",
                recognizer="jvm",
                hole_notations=("${...}", "$name"),
                ),
    # Rust (the rustc lint conventions): file names snake_case, classes (struct, enum, union, trait, type alias)
    # PascalCase, functions (methods included) snake_case, constants (const and static items) UPPER_SNAKE_CASE
    LanguageRow("rust", "rust", "Rust", "Rust", RUST_SUFFIXES, ("Cargo.toml",), OWN, True, ("rust",),
                ("tests/{stem}.rs", "{stem}_test.rs", "{stem}_tests.rs"),
                {"files": "snake_case", "classes": "PascalCase", "functions": "snake_case",
                 "constants": "UPPER_SNAKE_CASE"}, "rust_standard",
                recognizer="rust",
                ),
    # PHP (PSR-1 and PSR-12): file names are not constrained by default (PSR-4 ties a class file's name to its class,
    # but procedural, configuration, route, migration and template files follow no rule); classes (class, interface,
    # trait, enum) PascalCase; functions camelCase, applied to methods only (PSR-1 says nothing about free functions);
    # constants (class constants, const and define) UPPER_SNAKE_CASE; enum cases, which are no constants, PascalCase
    # (PER-CS 2.0, section 9). The enum_cases key exists for PHP only
    LanguageRow("php", "php", "PHP", "PHP", PHP_SUFFIXES, ("composer.json",), OWN, True, ("php",), PHP_TEST_NAMES,
                {"files": None, "classes": "PascalCase", "functions": "camelCase", "constants": "UPPER_SNAKE_CASE",
                 "enum_cases": "PascalCase"}, "php_standard",
                recognizer="php",
                hole_notations=("{$...}", "${...}", "$name", "$a[0]", "$a->b", "$a?->b"),
                ),
    # C# (the .NET naming guidelines): file names are not constrained by default (one type per file named after it is
    # a convention only); classes (class, struct, record, record struct, enum, delegate) PascalCase, and an interface I
    # followed by PascalCase; functions (methods and local functions) PascalCase; constants (const fields) PascalCase,
    # as the guidelines say, not UPPER_SNAKE_CASE
    LanguageRow("csharp", "csharp", "C#", "C#", CSHARP_SUFFIXES, ("*.csproj",) + _SOLUTIONS, OWN, True, ("c_sharp",),
                CSHARP_TEST_NAMES,
                {"files": None, "classes": "PascalCase", "functions": "PascalCase", "constants": "PascalCase"},
                "csharp_standard",
                preprocessor_directive_lines=True,
                textual_conditional_compilation=True,
                recognizer="csharp",
                hole_notations=("{...}",),
                ),
    # Swift (the Swift API Design Guidelines): file names are not constrained (Type+Category.swift is a convention, not
    # a style); classes (class, struct, enum, actor, protocol, typealias) UpperCamelCase; functions (functions, methods
    # and local functions, by their base name) lowerCamelCase; constants (file-level and static lets, and enum cases)
    # lowerCamelCase, as everything else is
    LanguageRow("swift", "swift", "Swift", "Swift", SWIFT_SUFFIXES, ("Package.swift", "*.xcodeproj", "*.xcworkspace"),
                OWN, True, ("swift",), SWIFT_TEST_NAMES,
                {"files": None, "classes": "PascalCase", "functions": "camelCase", "constants": "camelCase"},
                "swift_standard",
                recognizer="swift",
                hole_notations=("\\(...)", "\\#(...)"),
                ),
    # C++: file names are not constrained (foo_bar.cc, FooBar.cpp and foo-bar.cc all occur); classes (every type kind,
    # aliases and concepts included) PascalCase; functions (free functions and methods) camelCase or snake_case (the
    # Google and the STL styles); constants (constexpr and const at namespace and class scope, and enumerators)
    # kPascalCase, UPPER_SNAKE_CASE or PascalCase; macros UPPER_SNAKE_CASE; namespaces snake_case. The macros and
    # namespaces keys exist for C++ only
    LanguageRow("cpp", "cpp", "C++", "C++", CPP_SUFFIXES, _CPP_MARKERS, OWN, True, ("cpp",),
                tuple(name.replace("{ext}", ext) for name in CPP_TEST_NAMES for ext in CPP_SOURCE_SUFFIXES),
                {"files": None, "classes": "PascalCase", "functions": "camelCase|snake_case",
                 "constants": "kPascalCase|UPPER_SNAKE_CASE|PascalCase", "macros": "UPPER_SNAKE_CASE",
                 "namespaces": "snake_case"}, "cpp_standard",
                preprocessor_directive_lines=True,
                textual_conditional_compilation=True,
                recognizer="cpp",
                ),
    # R (the tidyverse style guide): file names snake_case or kebab-case; classes (R6, Reference, S4 and S7)
    # PascalCase; functions and top-level variables snake_case; constants (top-level literals) unchecked. The
    # variables key exists for R only
    LanguageRow("r", "r", "R", "R", R_SUFFIXES, ("DESCRIPTION", "renv.lock", "_targets.R", "*.Rproj"), OWN, False, (),
                R_TEST_NAMES,
                {"files": "snake_case|kebab-case", "classes": "PascalCase", "functions": "snake_case",
                 "variables": "snake_case", "constants": None}, "r_standard",
                masker="r",
                recognizer="r",
                ),
)
ROW = {row.name: row for row in ROWS}
# The order of the keys of languages.EXTENSION_MAP (and of the dicts built from it, scanning.SUPPORTED_LANGUAGES and
# ProjectScanner.EXTENSION_MAP): the order those mappings have always had, kept because a mapping's order is visible
# to whoever iterates it. It holds every row's name once (tests/test_language_table.py)
EXTENSION_ORDER = ("python", "javascript", "typescript", "rust", "go", "java", "swift", "kotlin", "csharp", "cpp", "php",
                   "r")


def read_by_ast(language: Optional[str]) -> bool:
    """Whether files of the language are read by Python's ast (the row's reader): the one place a choice between
    Python's parser and the other readers asks (queue row PD-2). A name outside the table is read by no ast: False,
    as the comparison with "python" each place made before answered it"""
    row = ROW.get(language) if isinstance(language, str) else None
    return row is not None and row.reader == AST


def language_row(language) -> Optional[LanguageRow]:
    """The row of a language: None for a value outside the table (None, a family name that is no language's, a title,
    a value of no hash), so that a site asks a column for every value it may receive as the comparison with a literal
    answered it"""
    return ROW.get(language) if isinstance(language, str) else None


def language_family_row(language) -> Optional["FamilyRow"]:
    """The family row of a language (the row of the family its language row names): None for a value that is no
    language of the table (a family name that names no language, jvm or js, a title, None, a value of no hash), which
    every comparison of a language with a literal answered as a language of no family"""
    row = language_row(language)
    return None if row is None else FAMILY_ROW.get(row.family)


def family_row_of_language_or_family(name) -> Optional["FamilyRow"]:
    """The family row of a language or of a family's name: a language's name answers as its family (the row of the
    family its language row names), any other name as the family of that name (js, jvm); None for a value that is
    neither (a title, None, a value of no hash). It answers as family_row(languages.language_family(name)), where a
    family's name given as the language answers as that family, as the comparisons language_family(x) == "<family>"
    read it; language_family_row answers None for js and jvm. The two answer two questions, "a language" and "a
    language or a family's name" (the designer, 2026-12-16), and a site's choice shows by the helper's name"""
    row = language_row(name)
    return family_row(name if row is None else row.family)


def read_with(language: str) -> str:
    """How a file of the language is read: Python's ast; Headrace's own reader; or Headrace's own reader and tree-sitter,
    where a grammar measures its functions"""
    row = ROW[language]
    return row.reader if row.reader == AST or not row.grammars else f"{OWN} and tree-sitter"


class FamilyRow(NamedTuple):
    """One language family (languages.language_family): its languages, its standard template, and the facts some
    places select the families by. own_project: its files are scanned only in a project of the family, which has
    sub-projects, a scan entry module (scan_entries/), an outside-project note and detection candidates below the root
    (Python and JS/TS files are in every scan); disk_index: its imports resolve through an index of the project's
    files and build files (resolution.FAMILY_INDEXES); generated_out_of_duplicates: a generated file takes no part in
    duplicate names (CONFIG.md, the sections "Generated ... files": a generated Go file does; Python and JS/TS have no
    generated-file rule); char_literals: a single-quoted literal is a character, not a string (the body
    normalisation, content_hash); common_names: duplicate detection has lists of common names it skips
    (duplication.skip_common_names); subprojects: the family has sub-projects (subprojects: every family with a
    project of its own, and JS/TS, whose sub-projects are the packages of the workspaces a repository declares);
    manifest_index: its imports resolve through a model read from manifests alone, which the scan results carry
    (resolution.MANIFEST_INDEXES: the Go modules, the JS/TS workspaces); test_names_list: the test_presence.patterns that
    say the family's default test-file lookup exactly, empty where no pattern list can (Go's build-constraint
    variants, Java's source sets, C#'s dotted partial files, Swift's X+Y.swift: the lookup holds rules a list replaces;
    tests/test_init_names_family_facts.py holds the three lists); test_name_candidates: the other test-file names a
    project may use, in their order (the designer's H11; config_proposal_names proposes them where the list stands).
    The columns after these are written by keyword (_family), one per line, each with the default most families take
    and its own comment beside its field below, so that two branches adding columns touch different lines.
    Every value of a row is immutable, so a row hashes (tests/test_init_family_facts_ask_the_table.py)"""
    name: str
    languages: Tuple[str, ...]
    template: str
    own_project: bool
    disk_index: bool
    generated_out_of_duplicates: bool
    char_literals: bool
    common_names: bool
    subprojects: bool
    manifest_index: bool
    test_names_list: Tuple[str, ...] = ()
    test_name_candidates: Tuple[str, ...] = ()
    # The keyword columns (stream lang-guard-family), each with its comment:
    # test_dir_names: the names (and name forms, *Tests) of the test directories of the family's test-file rule that
    # make a test file wherever they lie, in the order init proposes them (config_proposal_globs; none where the rule
    # depends on where the directory lies: Java's source sets, Rust's tests outside src)
    test_dir_names: Tuple[str, ...] = ()
    # naming_inferred: a first init infers the family's naming from the project's own code, by the configuration's
    # infer_<family>_naming (config_infer, config_infer_families, config_fallback's note)
    naming_inferred: bool = False
    # test_presence_default: the built-in test_presence.enabled of the family's files (config_deviations,
    # config_lint_families; an R file is checked for a test file only when enabled: true is written)
    test_presence_default: bool = True
    # checks_constants: the family's reader checks the names of constants, so the key naming.constants reaches the
    # family (config_keys; R's constants are unchecked)
    checks_constants: bool = True
    # layer_dir_names: the layer directory names a project of the family takes beside the generic ones, as (layer,
    # names) pairs (config_infer.infer_layers)
    layer_dir_names: Tuple[Tuple[str, Tuple[str, ...]], ...] = ()
    # mirrored_header_root: the directory below which the headers of a project of the family mirror its layers, a layer
    # directory below <root>/<project>/ being proposed as <root>/**/<dir>/** (config_infer; None: no mirror)
    mirrored_header_root: Optional[str] = None
    # py_js_reach: a shared value of a key whose reach is primary+py/js reaches the family's files whatever the
    # project's primary family (config_keys.reaches, with the reach column of the key table). A column of its own,
    # not own_project: the reach of the shared rules and the families every scan reads are two concepts, equal today
    # (the designer, 2026-12-14)
    py_js_reach: bool = False
    # marker_suffixes: the extensions whose files are the family's own evidence: they confirm its marker and count for
    # detection (languages.family_marker_suffixes, detected_languages) and get its outside-project note in a project of
    # another family (languages.note_suffixes, core_skips); None: every extension of its languages. R's are its scripts:
    # an R Markdown or Quarto document is written for other languages too, and a directory of them marks no project
    # (design M8)
    marker_suffixes: Optional[Tuple[str, ...]] = None
    # source_named_manifests: the base names (fnmatch patterns, matched case-sensitively) of the family's build
    # manifests that end in one of its source extensions and are no source files (languages.is_family_manifest): a
    # checked file of a project of the family that gets the manifest note (core_directory_listing), and no source that
    # confirms the family below a candidate directory (detected_languages)
    source_named_manifests: Tuple[str, ...] = ()
    # duplicate_names_exported: the family's files take part in duplicate names by the names their scan entries export
    # (exported_types, exported_functions, recorded by the family's scan entry, scan_entries/), each family keying them
    # its own way (namespace, crate and module, package, access, #if stacks) in _DuplicationTables._<family>_entry;
    # False: by their top-level function names (_names_entry: Python, JS/TS and Go; R compares its names in its own
    # check)
    duplicate_names_exported: bool = False
    # exempt_file_stems: the file stems the family's languages or its tools fix (a crate root, a package's info file, a
    # package's README), which the file name rule does not check (checkers.naming, NamingChecker._check_file_name, and
    # checkers.naming_r, _NamingR._check_r_file_name)
    exempt_file_stems: Tuple[str, ...] = ()
    # package_separator: the separator on whose boundaries an import name of the family lies under a forbidden_packages
    # entry (checkers.dependency_packages, _matches: a.b.c under a.b); None: the name is compared exactly (C++'s QtCore
    # does not match QtWidgets, R's stats not statsmodels). "/", the default, is also the separator of a value outside
    # the table
    package_separator: Optional[str] = "/"
    # package_kind_prefix: the pattern (re.match) of the kind prefix an import name of the family may carry, which the
    # comparison with a forbidden_packages entry leaves out (_matches: a PHP function: or const: import with a name after
    # it, a C# static: using, a Swift declaration import's kind); None: no kind prefix
    package_kind_prefix: Optional[str] = None
    # package_name_rule: the name of the rule by which an import name of the family becomes the name compared with
    # forbidden_packages (checkers.dependency_packages, _package_name_<rule>): "js_specifier", the default, a JS/TS
    # specifier (node: dropped; relative, absolute, a URL or a #subpath none), which Java and Kotlin and a value outside
    # the table take as on main; "as_written" (none when relative), Python's and Go's; otherwise the family's own rule,
    # named after the family
    package_name_rule: str = "js_specifier"
    # package_names_by_index: an import of the family is compared, shown and judged external through the family's own
    # index (checkers.dependency_packages, _import_names_<family>: Rust's external path, C++'s include, C#'s resolved
    # using); False: by _package_name and _is_external over the names as written
    package_names_by_index: bool = False
    # imports_by_own_index: an import of the family is resolved by the family's own index (resolution.RESOLUTION_INDEXES):
    # its layer is that of the files the index gives (the dependency checker's _classify_<family>) and whether it is
    # external is the index's answer (_is_external_<family>); Python and JS/TS resolve through the resolver, the
    # candidate paths derived and the rule of the project's files
    imports_by_own_index: bool = True
    # imports_as_paths: an import names a path (JS/TS): its candidates are the path candidates (the dependency
    # checker's _candidates, which give them to an import of any family written with a /), and it is external when it
    # reaches none of them (_is_external)
    imports_as_paths: bool = False
    # import_links_several: an import links several files, each judged by its layer, through the family's index
    # (the dependency checker's layers_of_import and layer_edges; R: a directory source links every script below it)
    import_links_several: bool = False
    # test_code_by_content: the family has a rule by which a file is test code also by what it holds, not by its path
    # alone (C++: a test head or an include of a test framework): its readers
    # content_hash._test_code_by_content_<family> and checkers.duplication_content._test_facts_<family> (the duplicate
    # body check's checked file)
    test_code_by_content: bool = False
    # vendored_paths: a file of the family below a vendored directory at the top of the project, or an amalgamation, is
    # vendored code (source_walk.is_cpp_vendored_path): no part of the duplicate body check, no evidence of the family
    # for detection by files (checkers.duplication_content, detected_by_files)
    vendored_paths: bool = False
    # declared_test_locations: a project of the family declares test locations of its own (Composer autoload-dev paths,
    # C# test projects, Swift test modules), asked of the family's index by its reader
    # checkers.project_tests._in_<family>_test_location
    declared_test_locations: bool = False
    # generated_rule: the family has a rule that tells a generated file (checkers.base.is_generated, which calls the
    # family's _generated_<family>: a header comment, a file name, an annotation); False: the family has no rule of
    # this kind, and is_generated answers False for its files (Python and JS/TS; JS/TS's minified files are told
    # elsewhere, languages.is_minified_js). Not generated_out_of_duplicates: a generated Go file is told by Go's rule
    # and still takes part in duplicate names. The default is True so that a new family's row is held to a reader
    # (tests/test_language_table.py fails until _generated_<family> exists or the row says False)
    generated_rule: bool = True
    # root_only_suffixes: the extensions the family shares with languages outside the table (C and Objective-C), whose
    # files count as the family's only inside a root of the rule when the family is in the project's set but not its
    # primary (the .h rule: checkers.base.language_for_path; project_map.split_unchecked_headers lists the files it
    # leaves out). The roots are read by each such family's project_map._suffix_roots_<family> and travel as ONE
    # tuple for every family of the rule (cpp_roots, project_map.cpp_header_roots): today C++ is the one such family,
    # so they are C++'s roots exactly; a second family given the column needs the roots held per family first (queue
    # row h-rule-roots-pooled-across-families)
    root_only_suffixes: Tuple[str, ...] = ()
    # module_from_layout: the scan's build sets the module (and crate) of each file of the family from the file layout,
    # by the family's project_map._locate_<family>_files, so a held result of the family is copied before a build
    # (scan_cache._ScanCache._map_of)
    module_from_layout: bool = False
    # unread_may_import: which files a file of the family may have imported while the scan cannot read it (core_cycles, the
    # old side of a comparison): "named", those whose module name stands in its text (Python); "family", every file of
    # the family; "project", every scanned file (JS/TS: an import of an exact file name reaches a file of any family);
    # "" where it is not settled, since an unread file of the family also takes away imports that lead into it, so that
    # nothing is added for one (the five families of ledger row N-476), the default, which is main's answer. In R it takes
    # some away too, and which these can be is known (r_packages.RPackageIndex.may_have_led_into)
    unread_may_import: str = ""
    # conflict_is_unread: a file of the family that holds a whole merge conflict counts on the old side of a comparison, before
    # a write or at a commit, as one that the scan cannot read (scan_cache.old_side_infos, ledger row N-459), so
    # unread_may_import says what it may have imported. False, for the five families of ledger row N-476 alone, where that is
    # not settled: the scan's answer stays, the imports of both sides
    conflict_is_unread: bool = False


def _family(name: str, own_project: bool, disk_index: bool, generated_out: bool, char_literals: bool,
            common_names: bool, subprojects: bool, manifest_index: bool,
            test_names: Tuple[Tuple[str, ...], Tuple[str, ...]] = ((), ()), **columns) -> FamilyRow:
    """A family row: the positional columns, then the keyword columns (FamilyRow's last ones, each with its default)
    that differ from their default for the family"""
    languages = tuple(row.name for row in ROWS if row.family == name)
    return FamilyRow(name, languages, ROW[languages[0]].template, own_project, disk_index, generated_out, char_literals,
                     common_names, subprojects, manifest_index, *test_names, **columns)


# The two test-name columns of the family rows (test_names_list, test_name_candidates). JS/TS's default lookup accepts
# every test extension for every source extension: [jt]s, [jt]sx and [cm][jt]s are js and ts, jsx and tsx, and the
# four of mjs, mts, cjs, cts
_PY_NAMES = (("test_{stem}.py", "{stem}_test.py"), ("test_{stem}_*.py", "test_*_{stem}.py", "{stem}_*_test.py"))
_JS_NAMES = (tuple(f"{{stem}}.{kind}.{ext}" for kind in ("test", "spec") for ext in ("[jt]s", "[jt]sx", "[cm][jt]s")),
             ("{stem}-test.{ext}", "{stem}.*.test.{ext}", "{stem}.*.spec.{ext}", "{stem}-spec.{ext}"))
_GO_NAMES = ((), ("{stem}_*_test.go",))
_PHP_NAMES = (PHP_TEST_NAMES, ("*{stem}Test.php",))
# The kinds of a PHP import that carry a prefix (function:A\\b, const:A\\B): the PHP name rule keeps the kind for the
# message (checkers.dependency_packages._PHP_KINDS is this tuple), and the PHP row's package_kind_prefix, built from it,
# leaves it out of the comparison
PHP_IMPORT_KINDS = ("function", "const")


# The families in the order of their first language (languages.FAMILY_NAMES)
FAMILY_ROWS: Tuple[FamilyRow, ...] = (
    #       name      own_project disk_index generated_out char_literals common_names subprojects manifest_index test names
    # then the keyword columns, one per line, each with a trailing comma; the row's closing parenthesis on its own line
    _family("python", False, False, False, False, True, False, False, _PY_NAMES,
            test_dir_names=GENERIC_TEST_DIRS,
            py_js_reach=True,
            package_separator=".",
            package_name_rule="as_written",
            imports_by_own_index=False,
            generated_rule=False,
            unread_may_import="named",
            conflict_is_unread=True,
            ),
    _family("js", False, False, False, False, True, True, True, _JS_NAMES,
            test_dir_names=GENERIC_TEST_DIRS,
            py_js_reach=True,
            imports_by_own_index=False,
            imports_as_paths=True,
            generated_rule=False,
            unread_may_import="project",
            conflict_is_unread=True,
            ),
    _family("go", True, False, False, True, True, True, True, _GO_NAMES,
            test_dir_names=GENERIC_TEST_DIRS,
            package_name_rule="as_written",
            unread_may_import="family",
            conflict_is_unread=True,
            ),
    _family("jvm", True, True, True, True, True, True, False,
            duplicate_names_exported=True,
            exempt_file_stems=("package-info", "module-info"),
            package_separator=".",
            # the rule the product applies to the names a JVM file's target is compared by: the JS/TS specifier rule.
            # check_dependency of a Java source with fs forbidden finds the target node:fs forbidden, and with #x
            # forbidden finds the target #x not forbidden; the dotted names a JVM file's scan produces get the same
            # answer under this rule and under as_written (the lead's ruling on step 3 of the closing branch of
            # lang-guard-family: test_package_name_facts_ask_the_table holds the two answers)
            package_name_rule="js_specifier",
            ),
    _family("rust", True, True, True, True, True, True, False,
            duplicate_names_exported=True,
            exempt_file_stems=("mod", "lib", "main", "build"),
            package_separator="::",
            package_name_rule="rust",
            package_names_by_index=True,
            module_from_layout=True,
            ),
    _family("php", True, True, True, False, False, True, False, _PHP_NAMES,
            test_dir_names=tuple(sorted(PHP_TEST_DIR_NAMES)),
            duplicate_names_exported=True,
            package_separator="\\",
            package_kind_prefix=rf"(?:{'|'.join(PHP_IMPORT_KINDS)}):(?!\Z)",
            package_name_rule="php",
            declared_test_locations=True,
            ),
    _family("csharp", True, True, True, True, False, True, False,
            test_dir_names=tuple(sorted(CSHARP_TEST_DIR_NAMES)) + tuple("*" + suffix for suffix in CSHARP_TEST_SUFFIXES),
            duplicate_names_exported=True,
            package_separator=".",
            package_kind_prefix="static:",
            package_name_rule="csharp",
            package_names_by_index=True,
            declared_test_locations=True,
            ),
    _family("swift", True, True, True, False, False, True, False,
            test_dir_names=_SWIFT_TEST_DIRS + tuple("*" + suffix for suffix in SWIFT_TEST_DIR_SUFFIXES),
            source_named_manifests=(SWIFT_MANIFEST, SWIFT_MANIFEST_VARIANTS),
            duplicate_names_exported=True,
            package_separator=".",
            package_kind_prefix="[^:]*:",
            package_name_rule="swift",
            declared_test_locations=True,
            ),
    _family("cpp", True, True, True, True, False, True, False,
            test_dir_names=tuple(sorted(CPP_TEST_DIRS)),
            naming_inferred=True,
            layer_dir_names=CPP_LAYER_DIRS,
            mirrored_header_root="include",
            duplicate_names_exported=True,
            package_separator=None,
            package_name_rule="cpp",
            package_names_by_index=True,
            test_code_by_content=True,
            vendored_paths=True,
            root_only_suffixes=(".h",),
            unread_may_import="family",
            conflict_is_unread=True,
            ),
    _family("r", True, True, True, False, False, True, False,
            test_dir_names=_R_TEST_DIRS,
            naming_inferred=True,
            test_presence_default=False,
            checks_constants=False,
            marker_suffixes=R_SOURCE_SUFFIXES,
            exempt_file_stems=("README", "NEWS", "CONTRIBUTING", "LICENSE", "index"),
            package_separator=None,
            package_name_rule="r",
            import_links_several=True,
            unread_may_import="family",
            conflict_is_unread=True,
            ),
)
FAMILY_ROW = {row.name: row for row in FAMILY_ROWS}


def family_row(family) -> Optional[FamilyRow]:
    """The row of a family: None for a value outside the table (None, a name that is no family, a value of no hash), so
    that a site asks a column for every value it may receive as the comparison with a literal answered it"""
    return FAMILY_ROW.get(family) if isinstance(family, str) else None


# ---------- Named subsets, each with its rule ----------

# The families whose files a scan collects only in a project of the family (every family but Python and JS/TS): they
# have a scan entry (scan_entries/, ProjectScanner._extract_language_symbols), an outside-project note
# (core_skips.FILE_OUTSIDE_PROJECT_NOTES) and detection candidates (detected_languages)
OWN_PROJECT_FAMILIES = tuple(row.name for row in FAMILY_ROWS if row.own_project)
OWN_PROJECT_LANGUAGES = tuple(row.name for row in ROWS if FAMILY_ROW[row.family].own_project)
# The families whose files every scan collects (Python and JS/TS): the others of OWN_PROJECT_FAMILIES
EVERY_SCAN_FAMILIES = tuple(row.name for row in FAMILY_ROWS if not row.own_project)
# The families whose imports resolve through an index of files and build files (resolution.FAMILY_INDEXES)
DISK_INDEX_FAMILIES = tuple(row.name for row in FAMILY_ROWS if row.disk_index)
# The families with sub-projects, in the order a summary lists them (subprojects.subproject_roots): those with a
# project of their own, and JS/TS for the packages of its workspaces
SUBPROJECT_FAMILIES = tuple(row.name for row in FAMILY_ROWS if row.subprojects)
# The families whose model the scan results carry, read from manifests alone (resolution.MANIFEST_INDEXES); with the
# disk-index families they are the families of resolution.RESOLUTION_INDEXES
MANIFEST_INDEX_FAMILIES = tuple(row.name for row in FAMILY_ROWS if row.manifest_index)
# The families whose generated files take no part in duplicate names
GENERATED_OUT_OF_DUPLICATES = tuple(row.name for row in FAMILY_ROWS if row.generated_out_of_duplicates)
# The families in which a single-quoted literal is a character
CHAR_LITERAL_FAMILIES = frozenset(row.name for row in FAMILY_ROWS if row.char_literals)
# The families with lists of common names (config_keys gives duplication.skip_common_names to these)
COMMON_NAME_FAMILIES = tuple(row.name for row in FAMILY_ROWS if row.common_names)
# The languages whose comments and literals the shared lexicon of source_masking masks (source_masking._LEXICONS and
# _TOKEN_HANDLERS); Python, JS/TS and R have maskers of their own
LEXICON_LANGUAGES = tuple(row.name for row in ROWS if row.lexicon)
# The languages with a tree-sitter grammar, and the grammars (tree-sitter's names, tree_sitter_parser.TS_LANGUAGE_PACKS):
# every language but R. The scanner's regex parsers (ProjectScanner._parse_by_language) cover the same languages: an R
# file is read by R's own reader before that table is reached
GRAMMAR_LANGUAGES = tuple(row.name for row in ROWS if row.grammars)
GRAMMARS = tuple(grammar for row in ROWS for grammar in row.grammars)
# The grammars whose declaration rules ts_languages._TS_LANGUAGE_RULES holds: those of the languages read through the
# shared lexicon, whose symbols Headrace's own recognizers read (the rules of Python and JS/TS are in ts_visit)
LEXICON_GRAMMARS = tuple(grammar for row in ROWS if row.lexicon for grammar in row.grammars)


# ---------- The grammars (stream lang-guard-family, cluster C7) ----------


class GrammarRow(NamedTuple):
    """One tree-sitter grammar, by tree-sitter's name (GRAMMARS; tree_sitter_parser.LANGUAGE_MAP gives the grammar of a
    file by its extension: a .tsx file is TypeScript's but the tsx grammar's, a C# file the c_sharp grammar's): the
    facts of a grammar's reading that the places which parse with it ask, data served by the table (the designer,
    2026-12-14: a grammar is not a language, and one language row holds several grammars). Every column is a keyword
    column, each with its comment, whose default is what a row nobody has decided gets: False, the answer the
    comparisons with literals these columns replaced gave a grammar outside them (the lead's ruling on the look's M1 of
    the LEXICON stream's subset sites); True is written on each row that has the fact, one keyword per line"""
    name: str
    # tsx_second_parse: a file the grammar reads may hold Flow (its type annotations and signatures) that the grammar
    # cannot read, so where its tree holds an error the TSX grammar reads the file again (D11.3: tree_sitter_parser,
    # ts_report, ts_class_report; core_unclosed.tree_reads_cleanly through read_again_by_tsx)
    tsx_second_parse: bool = False
    # bodiless_by_text: a declaration the grammar's tree measures may be one without a body by its text (declare
    # function, a Flow declare: ts_report._drop_declared, ruling P1b), removed from the measured functions; and a
    # declared function the tree gives no record is one without a body by the same text rule before it is counted
    # unread (RJ6: tree_sitter_parser._with_unread, ts_report._declared_without_body)
    bodiless_by_text: bool = False
    # directive_second_parse: a class the grammar's first tree leaves with an error or incomplete is read again from the
    # copy of the file with its preprocessor directive lines blanked (ts_directives; ts_class_report), and so is a
    # declared function the first parse left unread (ts_directives.directive_details, for function length)
    directive_second_parse: bool = False
    # errored_tree_names_no_kind: a tree of the grammar with an error anywhere names no kind of function that function
    # length does not measure, only ts_kinds.UNREAD_TREE: the grammar may read a function's body it could not read as
    # one as statements of the file (ts_kinds.unmeasured_kinds, core_function_shapes.kinds_unread; the lead's ruling 2
    # of round 3). The javascript, typescript and tsx rows say False, as main's literal of those sites said: their
    # kinds are read by ts_kinds_js, which gives UNREAD_TREE for such a tree by a rule of its own before this column is
    # asked, so their False is the literal's cell and no judgement of the concept
    errored_tree_names_no_kind: bool = False
    # unread_functions_counted: the files of the grammar say how many of their declared functions have no tree-sitter
    # record (UNREADABLE: tree_sitter_parser._with_unread; ts_languages.counts_unread_functions answers for a Headrace
    # name): every grammar but Python's, whose functions ast reads. The grammars whose functions with an error node
    # inside get no record (error_functions_unread), and JavaScript, TypeScript and TSX, whose functions with an error
    # node inside keep their record (a Flow signature the JavaScript grammar cannot read, or a let on a line of its
    # own, leaves the function without one; ruling D11.2 of 2026-11-12)
    unread_functions_counted: bool = False
    # error_functions_unread: a function of the grammar with an error node inside gets no record: Go, Java, Kotlin,
    # Rust, PHP, C#, Swift and C++ (the designer's rule 3: a function the error recovery runs past its end, or cuts
    # short, is measured in none of them; ts_visit._visit_declarations, which the grammars of
    # ts_languages._TS_LANGUAGE_RULES reach). That its file then says how many functions tree-sitter could not read
    # (UNREADABLE) is unread_functions_counted's fact, which each of these grammars has
    error_functions_unread: bool = False
    # record_from_name_line: a function record of the grammar is keyed on the line of its name, the line the regex
    # rules of jvm_symbols, rust_symbols, php_symbols, csharp_symbols and swift_symbols record (method_declaration and
    # function_declaration nodes start at the first annotation, a Rust function_item at its first modifier, such as a
    # pub on the line before fn, a PHP method_declaration at its first #[...] attribute or modifier, a C# method at its
    # first [...] attribute, a Swift declaration at its first @attribute; a Swift deinit and subscript are keyed on
    # their keyword), and measured from that line to the end of the node, so the annotations before a function are not
    # part of it, as decorators are not for Python (ts_visit._declared_function_record): Java, Kotlin, Rust, PHP, C#,
    # Swift and C++
    record_from_name_line: bool = False
    # declared_functions_nest: the function records of the grammar's declaration rules carry their spans: a function
    # holding named local functions is a container (the Python and JS/TS path), and the members of an object
    # expression are no nested functions of the function that holds it (ts_visit._declared_function_record and
    # _walk_tree): Kotlin; a Java method is always a leaf (lambdas and anonymous classes count toward it)
    declared_functions_nest: bool = False
    # unread_counted_by_error_lines: of the declared functions of the grammar's file with no record, only those whose
    # line lies in or touches an error or missing node of the tree count as unread (rework RJ5: ts_report._unread_count),
    # so the walk records the tree's error lines (ts_visit._walk_tree): JavaScript, TypeScript and TSX
    unread_counted_by_error_lines: bool = False
    # kinds_by_js_reader: the kinds of function that function length does not measure in a tree of the grammar are read
    # by the reader of kinds of JavaScript and TypeScript (ts_kinds_js.js_kinds, with its JS_MISREADINGS: a tree with an
    # error or a form the grammars misread names none, only ts_kinds.UNREAD_TREE), not by a predicate of ts_kinds._KINDS
    # (ts_kinds.unmeasured_kinds): JavaScript, TypeScript and TSX
    kinds_by_js_reader: bool = False


GRAMMAR_ROWS: Tuple[GrammarRow, ...] = (
    GrammarRow("python"),
    GrammarRow("javascript",
               tsx_second_parse=True,
               bodiless_by_text=True,
               unread_functions_counted=True,
               unread_counted_by_error_lines=True,
               kinds_by_js_reader=True,
               ),
    GrammarRow("typescript",
               bodiless_by_text=True,
               unread_functions_counted=True,
               unread_counted_by_error_lines=True,
               kinds_by_js_reader=True,
               ),
    GrammarRow("tsx",
               bodiless_by_text=True,
               unread_functions_counted=True,
               unread_counted_by_error_lines=True,
               kinds_by_js_reader=True,
               ),
    GrammarRow("go",
               unread_functions_counted=True,
               error_functions_unread=True,
               ),
    GrammarRow("java",
               unread_functions_counted=True,
               error_functions_unread=True,
               record_from_name_line=True,
               ),
    GrammarRow("kotlin",
               unread_functions_counted=True,
               error_functions_unread=True,
               record_from_name_line=True,
               declared_functions_nest=True,
               ),
    GrammarRow("rust",
               unread_functions_counted=True,
               error_functions_unread=True,
               record_from_name_line=True,
               ),
    GrammarRow("php",
               unread_functions_counted=True,
               error_functions_unread=True,
               record_from_name_line=True,
               ),
    GrammarRow("c_sharp",
               directive_second_parse=True,
               errored_tree_names_no_kind=True,
               unread_functions_counted=True,
               error_functions_unread=True,
               record_from_name_line=True,
               ),
    GrammarRow("swift",
               errored_tree_names_no_kind=True,
               unread_functions_counted=True,
               error_functions_unread=True,
               record_from_name_line=True,
               ),
    GrammarRow("cpp",
               unread_functions_counted=True,
               error_functions_unread=True,
               record_from_name_line=True,
               ),
)
GRAMMAR_ROW = {row.name: row for row in GRAMMAR_ROWS}


def grammar_row(grammar) -> Optional[GrammarRow]:
    """The row of a grammar (tree-sitter's name): None for a value outside the grammars (None, a language's name that
    is no grammar's, csharp, a value of no hash), so that a site asks a column for every value it may receive as the
    comparison with a literal answered it"""
    return GRAMMAR_ROW.get(grammar) if isinstance(grammar, str) else None


def read_again_by_tsx(language) -> bool:
    """Whether a file of the language is read again by the TSX grammar where its own grammar's tree holds an error (the
    Flow that grammar cannot read): one of the row's grammars, any of them, has tsx_second_parse (JavaScript's); False
    for a value outside the table"""
    row = language_row(language)
    return row is not None and any(GRAMMAR_ROW[grammar].tsx_second_parse for grammar in row.grammars)
# Where a standard template written as a non-primary family's rules differs from its family's naming defaults: none,
# since such rules take the registry's body in full (S0 B-19; rule_ui.registry_template_body)
TEMPLATE_GAPS: Dict[str, str] = {}
# The standard template of each family, and the family of each standard template
FAMILY_TEMPLATES = {row.name: row.template for row in FAMILY_ROWS}
TEMPLATE_FAMILIES = {row.template: row.name for row in FAMILY_ROWS}
