"""
Naming rules per language - the naming styles and the checks of the regex-parsed languages

The naming styles a rule may name (snake_case, PascalCase, camelCase, UPPER_SNAKE_CASE, kebab-case and the others,
NamingStyle for a custom pattern) and the mixin of NamingChecker (checkers/naming) that checks the names of Go,
Rust, PHP, C#, Swift, C++ and Java/Kotlin files. Split out of checkers/naming, which re-exports every name; at
module level it imports only checkers/base from the package, and each check imports its language's recognizer when
it runs, as before.
"""
import posixpath
import re
from typing import Callable, List, Optional

from .base import Violation, is_test_path, ruled

# The naming finding names the style key it was judged by as its rule (rule_id naming.<key>, config_sources): an entry
# of overrides names itself on a finding whose key it sets (ruling D7 of answer 41), and rule_source names where the
# style is set (the designer's answer 2)
NAMING_RULE = "naming.{}"


def style_keyed(key: str, violation: Violation) -> Violation:
    """A naming finding (violation) judged by the style of key (a naming style key, such as functions)"""
    return ruled(violation, NAMING_RULE.format(key))


def _chars_ok(name: str, extra: str = "_") -> bool:
    return all(c.isalnum() or c in extra for c in name)


def _is_snake(name: str) -> bool:
    return name[:1].isalpha() and _chars_ok(name) and not any(c.isupper() for c in name)


def _is_pascal(name: str) -> bool:
    return name[:1].isalpha() and not name[0].islower() and _chars_ok(name, "")


def _is_camel(name: str) -> bool:
    return name[:1].isalpha() and not name[0].isupper() and _chars_ok(name, "")


def _is_upper_snake(name: str) -> bool:
    return name[:1].isalpha() and _chars_ok(name) and not any(c.islower() for c in name)


def _is_kebab(name: str) -> bool:
    return name[:1].isalpha() and _chars_ok(name, "-") and not any(c.isupper() for c in name)


def _is_mixed_caps(name: str) -> bool:
    """Go's MixedCaps: letters and digits only, starting with a letter of either case (exported and unexported)"""
    return name[:1].isalpha() and _chars_ok(name, "")


def _is_k_pascal(name: str) -> bool:
    """kPascalCase: k followed by a PascalCase name (kMaxSize, kHTTPPort), the constant style of the Google and
    Chromium C++ guides"""
    return len(name) > 1 and name[0] == "k" and _is_pascal(name[1:]) and name[1].isupper()


def _is_dot_case(name: str) -> bool:
    """dot.case: lower-case words joined by dots (read.csv, as.data.frame), the style of R's base functions"""
    return name[:1].isalpha() and _chars_ok(name, ".") and not any(c.isupper() for c in name)


STYLE_CHECKS = {
    "snake_case": _is_snake,
    "PascalCase": _is_pascal,
    "camelCase": _is_camel,
    "UPPER_SNAKE_CASE": _is_upper_snake,
    "kebab-case": _is_kebab,
    "MixedCaps": _is_mixed_caps,
    "kPascalCase": _is_k_pascal,
    "dot.case": _is_dot_case,
}
# A style value may join style names with |: a name is accepted when any of them accepts it
STYLE_SEPARATOR = "|"


def style_members(style) -> List[str]:
    """The style names of a style value (camelCase|snake_case gives both), whitespace around each removed"""
    if not isinstance(style, str):
        return []
    return [member.strip() for member in style.split(STYLE_SEPARATOR) if member.strip()]


def render_style(style) -> str:
    """A style value as messages show it: its known members (an unknown one constrains nothing and is left out)
    joined with ", " and a final " or " (camelCase or snake_case; kPascalCase, UPPER_SNAKE_CASE or PascalCase)"""
    members = [member for member in style_members(style) if member in STYLE_CHECKS]
    if not members:
        return str(style)
    if len(members) == 1:
        return members[0]
    return ", ".join(members[:-1]) + " or " + members[-1]


class NamingStyle:
    """A naming style (Unicode letters supported); an unknown style imposes no constraint. Strip leading underscores
    from the argument to match first."""

    def __init__(self, style: Optional[str], also: tuple = ()):
        self.style = style
        self._checks = [STYLE_CHECKS[s] for s in style_members(style) + list(also) if s in STYLE_CHECKS]

    def match(self, name: str) -> bool:
        return not self._checks or any(check(name) for check in self._checks)


# The C++ methods whose names GoogleTest fixes, in the order CONFIG.md section 3 names them (docs/LANGUAGES.md's naming
# cell for C++ is written from this list: core_language_matrix)
CPP_FRAMEWORK_NAMES = ("SetUp", "TearDown", "SetUpTestSuite", "TearDownTestSuite", "TestBody")


_NAMESPACE_WORD = re.compile(r"\bnamespace\b")
_WORD_OR_HEAD_END = re.compile(r"\w+|[{;]")


def _namespace_lines(code: str) -> dict:
    """{word: the line of the first namespace head that names it}: a head runs from the word namespace to the next { or
    ;, and a word of it is named by the first namespace keyword after the last { or ; before the word (the keyword the
    regex \\bnamespace\\b[^{;]*?\\bWORD\\b finds first). One pass over the file for all the names, where that regex
    searched the file from its start for each finding (finding C07-10)"""
    keywords, line, last = [], 1, 0  # (start, line) of each keyword, the lines counted up to last
    for found in _NAMESPACE_WORD.finditer(code):
        line, last = line + code.count("\n", last, found.start()), found.start()
        keywords.append((last, line))
    lines: dict = {}
    keyword, head = 0, None  # the next keyword to reach, and the line of the first keyword of the head being read
    for found in _WORD_OR_HEAD_END.finditer(code):
        start = found.start()
        while keyword < len(keywords) and keywords[keyword][0] + len("namespace") <= start:
            if head is None:
                head = keywords[keyword][1]
            keyword += 1
        word = found.group()
        if word in "{;":
            head = None
        elif head is not None and word not in lines:
            lines[word] = head
    return lines


def symbols_namespace_line(code: str, segment: str, lines: Optional[dict] = None) -> int:
    """The line of the first namespace head that names segment (1 when none is found); lines is _namespace_lines(code)
    when the caller has it"""
    if re.fullmatch(r"\w+", segment):
        return (_namespace_lines(code) if lines is None else lines).get(segment, 1)
    found = re.search(r"\bnamespace\b[^{;]*?\b" + re.escape(segment) + r"\b", code)
    return code.count("\n", 0, found.start()) + 1 if found else 1


# Function name prefixes that go test gives a meaning to in _test.go files (TestFoo_bar, ExampleT_M)
_GO_TEST_PREFIXES = ("Test", "Benchmark", "Example", "Fuzz")
# Python modules whose file names are not checked
# Swift names exempt from naming: __ (as in every language) and _$ (generated by macros)
_SWIFT_EXEMPT_PREFIXES = ("__", "_$")
# Java serialization fields whose names the platform fixes (static final, but not constants in the naming sense)
_JVM_FIXED_FIELD_NAMES = frozenset({"serialVersionUID", "serialPersistentFields"})
# The rustc lints behind the Rust naming rules
_RUST_FUNCTION_LINT = "non_snake_case"
_RUST_CLASS_LINT = "non_camel_case_types"
_RUST_CONSTANT_LINT = "non_upper_case_globals"
# The Kotlin warning names that turn the function naming rule off where @Suppress names them
_JVM_FUNCTION_NAME_SUPPRESSIONS = frozenset({"FunctionName", "FunctionNaming"})
# #[no_mangle], or #[unsafe(no_mangle)] as the 2024 edition writes it (whitespace allowed inside)
_RUST_NO_MANGLE = re.compile(r"no_mangle|unsafe\s*\(\s*no_mangle\s*\)")
# Ruling P1d: a method the language marks as an override takes its name from the base, as for C++: PHP's #[\Override]
# (an attribute as written, its arguments and leading backslash aside); Java's @Override, and the override modifier
# of Kotlin, C# and Swift, are read where each checker is
_PHP_OVERRIDE = re.compile(r"\\?Override\s*(?:\(.*)?")


def _cpp_types(symbols, skipped: Callable[[str, NamingStyle], bool], class_pattern: NamingStyle, classes: str,
               file_path: str, violations: List[Violation]) -> None:
    """The type names of a C++ file that do not follow the classes style (part of _NamingLanguages._check_cpp)"""
    for declared in symbols.types:
        if declared.allowed or skipped(declared.name, class_pattern):
            continue
        noun = "type" if declared.kind in ("typealias", "concept") else "class"
        violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"{noun} name '{declared.name}' does not follow the naming convention", line=declared.line, file=file_path, suggestion=f"use {classes} naming")))


def _cpp_functions(symbols, test_file: bool, skipped: Callable[[str, NamingStyle], bool], function_pattern: NamingStyle,
                   functions: str, entry_points, file_path: str, violations: List[Violation]) -> None:
    """The function and method names of a C++ file that do not follow the functions style, the exempt ones left
    out (part of _NamingLanguages._check_cpp)"""
    for function in symbols.functions:
        if function.kind not in ("function", "method") or test_file or function.allowed or function.out_of_line \
                or function.macro_name:
            continue
        if function.name in entry_points or function.linkage == "C" or function.override:
            continue
        if function.kind == "method" and (function.name in CPP_FRAMEWORK_NAMES
                                          or {"signals", "slots"} & set(function.attributes)):
            continue
        if skipped(function.name, function_pattern):
            continue
        violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{function.name}' does not follow the naming convention", line=function.line, file=file_path, suggestion=f"use {functions} naming for functions and methods")))


def _cpp_constants(symbols, skipped: Callable[[str, NamingStyle], bool], macro_pattern: Optional[NamingStyle],
                   constant_pattern: NamingStyle, constants: str, macros: str, file_path: str,
                   violations: List[Violation]) -> None:
    """The macro and constant names of a C++ file that do not follow their styles (part of
    _NamingLanguages._check_cpp)"""
    for constant in symbols.constants:
        if constant.allowed or constant.out_of_line:
            continue
        if constant.kind == "macro":
            if macro_pattern is None or skipped(constant.name, macro_pattern):
                continue
            violations.append(style_keyed("macros", Violation(type="naming", severity="warning", message=f"macro name '{constant.name}' does not follow the naming convention", line=constant.line, file=file_path, suggestion=f"use {macros} naming for macros")))
            continue
        if skipped(constant.name, constant_pattern):
            continue
        violations.append(style_keyed("constants", Violation(type="naming", severity="info", message=f"constant name '{constant.name}' does not follow the naming convention", line=constant.line, file=file_path, suggestion=f"use {constants} naming for constants (constexpr and const at namespace and class scope) and enumerators")))


def _cpp_namespaces(code: str, symbols, skipped: Callable[[str, NamingStyle], bool],
                    namespace_pattern: Optional[NamingStyle], namespaces: str, file_path: str,
                    violations: List[Violation]) -> None:
    """The segments of the namespace paths a C++ file opens that do not follow the namespaces style, each once
    (part of _NamingLanguages._check_cpp)"""
    if namespace_pattern is not None:
        seen, lines = set(), _namespace_lines(code)
        for path in symbols.namespaces:
            for segment in path.split("::"):
                if segment in seen or segment == "(anonymous)" or "." in segment:
                    continue
                seen.add(segment)
                if skipped(segment, namespace_pattern):
                    continue
                violations.append(style_keyed("namespaces", Violation(type="naming", severity="info", message=f"namespace name '{segment}' does not follow the naming convention", line=symbols_namespace_line(code, segment, lines), file=file_path, suggestion=f"use {namespaces} naming for namespaces")))


class _NamingLanguages:
    """The language checks of NamingChecker (checkers/naming): Go, Rust, PHP, C#, Swift, C++ and Java/Kotlin"""

    def _check_go(self, code: str, file_path: str = "", project_map=None) -> List[Violation]:
        from ..go_symbols import go_constants, go_functions, go_types
        from ..source_masking import mask_source
        masked = mask_source(code, "go")
        violations = []
        self._check_file_name(file_path, violations)
        test_file = posixpath.basename(file_path).endswith("_test.go")
        functions = render_style(self.config.get("functions"))
        for function in go_functions(code, masked):
            name = function.name
            if test_file and name.startswith(_GO_TEST_PREFIXES):
                continue
            if self._ignored(name) or self._style_ok(self.function_pattern, name):
                continue
            violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{name}' does not follow the naming convention", line=function.line, file=file_path, suggestion=f"use {functions} naming")))
        classes = render_style(self.config.get("classes"))
        for declared in go_types(code, masked):
            if self._ignored(declared.name) or self._style_ok(self.class_pattern, declared.name):
                continue
            violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"type name '{declared.name}' does not follow the naming convention", line=declared.line, file=file_path, suggestion=f"use {classes} naming")))
        constants = render_style(self.config.get("constants"))
        for name, line in go_constants(code, masked):
            if self._ignored(name) or self._style_ok(self.constant_pattern, name):
                continue
            violations.append(style_keyed("constants", Violation(type="naming", severity="info", message=f"constant name '{name}' does not follow the naming convention", line=line, file=file_path, suggestion=f"use {constants} naming for package-level constants")))
        return sorted(violations, key=lambda v: v.line)

    def _check_rust(self, code: str, file_path: str = "", project_map=None) -> List[Violation]:
        from ..rust_symbols import allows, module_allowed_lints, rust_symbols
        symbols = rust_symbols(code)
        # The lints of the crate root, of the mod declarations that lead to the file and of its ancestor module files
        crate_lints = module_allowed_lints(self.project_root, file_path) if file_path else ()
        file_lints = symbols.file_allowed + crate_lints
        violations = []
        # A file-level (crate-level, or module-level) #![allow(non_snake_case)] covers the module name, which is the
        # file name
        self._check_file_name(file_path, violations, exempt=allows(file_lints, _RUST_FUNCTION_LINT))

        def skipped(record, lint: str) -> bool:
            # As rustc: the members of a trait impl carry the names the trait fixes, and the items of extern blocks
            # the names of foreign code; #[allow]/#[expect] of the lint (or its group) on the item, an enclosing item
            # or block, the file or the crate turns the rule off
            return record.container in ("trait_impl", "extern") or allows(record.allowed + crate_lints, lint) \
                or self._ignored(record.name)

        functions = render_style(self.config.get("functions"))
        for function in symbols.functions:
            # A #[no_mangle] (or #[unsafe(no_mangle)]) function with a foreign ABI is exported under its own name
            # (rustc does not lint it)
            if "extern" in function.modifiers and any(_RUST_NO_MANGLE.fullmatch(a) for a in function.attributes):
                continue
            if skipped(function, _RUST_FUNCTION_LINT) or self._style_ok(self.function_pattern, function.name):
                continue
            violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{function.name}' does not follow the naming convention", line=function.line, file=file_path, suggestion=f"use {functions} naming")))
        classes = render_style(self.config.get("classes"))
        for declared in symbols.types:
            if skipped(declared, _RUST_CLASS_LINT) or self._style_ok(self.class_pattern, declared.name):
                continue
            violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"class name '{declared.name}' does not follow the naming convention", line=declared.line, file=file_path, suggestion=f"use {classes} naming")))
        constants = render_style(self.config.get("constants"))
        for constant in symbols.constants:
            if skipped(constant, _RUST_CONSTANT_LINT) or self._style_ok(self.constant_pattern, constant.name):
                continue
            violations.append(style_keyed("constants", Violation(type="naming", severity="info", message=f"constant name '{constant.name}' does not follow the naming convention", line=constant.line, file=file_path, suggestion=f"use {constants} naming for constants (const and static items)")))
        return sorted(violations, key=lambda v: v.line)

    def _check_php(self, code: str, file_path: str = "", project_map=None) -> List[Violation]:
        """PHP names, from the file's content only (php_symbols): the class-like types, the methods (free functions
        and named functions inside functions are not checked; magic methods, whose names start with __, and test
        methods and methods marked #[\\Override] are exempt), the constants and the enum cases (with the enum_cases style); an item a phpcs suppression covers (PhpFunction.allowed and the like)
        is not checked, and under phpcs:ignoreFile neither is the file name"""
        from ..php_symbols import php_symbols
        symbols = php_symbols(code)
        violations = []
        self._check_file_name(file_path, violations, exempt=symbols.file_allowed)
        functions = render_style(self.config.get("functions"))
        for function in symbols.functions:
            if function.container in ("", "function") or function.name.startswith("__") or function.test:
                continue
            if any(_PHP_OVERRIDE.fullmatch(attribute) for attribute in function.attributes):
                continue
            if function.allowed or self._ignored(function.name) or self._style_ok(self.function_pattern, function.name):
                continue
            violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{function.name}' does not follow the naming convention", line=function.line, file=file_path, suggestion=f"use {functions} naming for methods")))
        classes = render_style(self.config.get("classes"))
        for declared in symbols.types:
            if declared.allowed or self._ignored(declared.name) or self._style_ok(self.class_pattern, declared.name):
                continue
            violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"class name '{declared.name}' does not follow the naming convention", line=declared.line, file=file_path, suggestion=f"use {classes} naming")))
        constants = render_style(self.config.get("constants"))
        enum_cases = render_style(self.config.get("enum_cases"))
        for constant in symbols.constants:
            if constant.allowed or self._ignored(constant.name):
                continue
            if constant.kind == "case":
                if self.enum_case_pattern is None or self._style_ok(self.enum_case_pattern, constant.name):
                    continue
                violations.append(style_keyed("enum_cases", Violation(type="naming", severity="info", message=f"enum case name '{constant.name}' does not follow the naming convention", line=constant.line, file=file_path, suggestion=f"use {enum_cases} naming for enum cases")))
                continue
            if self._style_ok(self.constant_pattern, constant.name):
                continue
            violations.append(style_keyed("constants", Violation(type="naming", severity="info", message=f"constant name '{constant.name}' does not follow the naming convention", line=constant.line, file=file_path, suggestion=f"use {constants} naming for constants (class constants, const and define)")))
        return sorted(violations, key=lambda v: v.line)

    def _csharp_class_ok(self, declared) -> bool:
        """An interface name is I followed by a name of the class style while that style is PascalCase (the .NET
        guideline); every other type name, and an interface name under another class style, follows the class
        style"""
        name = declared.name
        if declared.kind == "interface" and self.config.get("classes") == "PascalCase":
            return len(name) > 1 and name[0] == "I" and name[1].isupper() and self.class_pattern.match(name[1:])
        return self._style_ok(self.class_pattern, name)

    def _check_csharp(self, code: str, file_path: str = "", project_map=None) -> List[Violation]:
        """C# names, from the file's content only (csharp_symbols): every type kind, the methods and local functions
        (constructors, destructors and operators bear no checkable name) and the const fields. Exempt: test methods
        (CsharpFunction.test), every function of a test file by the C# path rule (is_test_path; naming never reads
        the project index), [DllImport], [LibraryImport] and extern methods (the native name), override methods, names starting with
        __, and the items a #pragma warning or [SuppressMessage] naming suppression or a [GeneratedCode] attribute
        covers (the records' allowed)"""
        from ..csharp_symbols import NATIVE_ATTRIBUTES, csharp_symbols, has_attribute
        symbols = csharp_symbols(code)
        violations = []
        self._check_file_name(file_path, violations)
        classes = render_style(self.config.get("classes"))
        for declared in symbols.types:
            if declared.allowed or declared.name.startswith("__") or self._ignored(declared.name) \
                    or self._csharp_class_ok(declared):
                continue
            interface = declared.kind == "interface" and classes == "PascalCase"
            violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"class name '{declared.name}' does not follow the naming convention", line=declared.line, file=file_path, suggestion="use I followed by PascalCase naming for interfaces" if interface else f"use {classes} naming")))
        test_file = bool(file_path) and is_test_path(file_path)
        functions = render_style(self.config.get("functions"))
        for function in symbols.functions:
            if function.kind not in ("method", "local") or function.test or test_file or function.allowed:
                continue
            if "extern" in function.modifiers or "override" in function.modifiers \
                    or has_attribute(function.attributes, NATIVE_ATTRIBUTES):
                continue
            if function.name.startswith("__") or self._ignored(function.name) \
                    or self._style_ok(self.function_pattern, function.name):
                continue
            violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{function.name}' does not follow the naming convention", line=function.line, file=file_path, suggestion=f"use {functions} naming for methods and local functions")))
        constants = render_style(self.config.get("constants"))
        for constant in symbols.constants:
            if constant.allowed or constant.name.startswith("__") or self._ignored(constant.name) \
                    or self._style_ok(self.constant_pattern, constant.name):
                continue
            violations.append(style_keyed("constants", Violation(type="naming", severity="info", message=f"constant name '{constant.name}' does not follow the naming convention", line=constant.line, file=file_path, suggestion=f"use {constants} naming for constants (const fields)")))
        return sorted(violations, key=lambda v: v.line)

    def _check_swift(self, code: str, file_path: str = "", project_map=None) -> List[Violation]:
        """Swift names, from the file's content only (swift_symbols): every type kind but extension (an extension's
        name is the extended type's), the functions of kinds func and local by their base name (init, deinit,
        subscript and operator functions bear no checkable name), and the constants (file-level and static lets, enum
        cases, each reported as "constant name '<case>'"). Exempt: @_cdecl and @_silgen_name functions (the native
        name), override functions, @Test functions and XCTest methods (SwiftFunction.test), every function of a test file by the Swift
        path rule (is_test_path; naming never reads the module index, so a test-support module in main code is
        checked), a _Previews type that inherits PreviewProvider (the Xcode template), names starting with __ or _$
        (generated by macros: Observation's _$observationRegistrar), and the items a SwiftLint or swift-format naming
        suppression covers (the records' allowed); the types and constants of test code are checked. Leading underscores are stripped and backticks removed before the style
        check; variables, parameters, generic parameters and associated types are not checked"""
        from ..swift_symbols import NATIVE_ATTRIBUTES, swift_symbols
        symbols = swift_symbols(code)
        violations = []
        self._check_file_name(file_path, violations)
        classes = render_style(self.config.get("classes"))
        for declared in symbols.types:
            if declared.kind == "extension" or declared.allowed or declared.name.startswith(_SWIFT_EXEMPT_PREFIXES):
                continue
            if declared.name.endswith("_Previews") and any(name.rsplit(".", 1)[-1] == "PreviewProvider"
                                                           for name in declared.inherits):
                continue
            if self._ignored(declared.name) or self._style_ok(self.class_pattern, declared.name):
                continue
            violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"class name '{declared.name}' does not follow the naming convention", line=declared.line, file=file_path, suggestion=f"use {classes} naming")))
        test_file = bool(file_path) and is_test_path(file_path)
        functions = render_style(self.config.get("functions"))
        for function in symbols.functions:
            if function.kind not in ("func", "local") or function.test or test_file or function.allowed:
                continue
            if NATIVE_ATTRIBUTES.intersection(function.attributes) or "override" in function.modifiers:
                continue
            if function.base.startswith(_SWIFT_EXEMPT_PREFIXES) or self._ignored(function.base) \
                    or self._style_ok(self.function_pattern, function.base):
                continue
            violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{function.base}' does not follow the naming convention", line=function.line, file=file_path, suggestion=f"use {functions} naming for functions and methods")))
        constants = render_style(self.config.get("constants"))
        for constant in symbols.constants:
            if constant.allowed or constant.name.startswith(_SWIFT_EXEMPT_PREFIXES) or self._ignored(constant.name) \
                    or self._style_ok(self.constant_pattern, constant.name):
                continue
            violations.append(style_keyed("constants", Violation(type="naming", severity="info", message=f"constant name '{constant.name}' does not follow the naming convention", line=constant.line, file=file_path, suggestion=f"use {constants} naming for constants (global and static let) and enum cases")))
        return sorted(violations, key=lambda v: v.line)

    def _check_cpp(self, code: str, file_path: str = "", project_map=None) -> List[Violation]:
        """C++ names, from the file's content only (cpp_symbols): every type by its name ("type name" for an alias
        or a concept), the functions of kinds function and method, the constants (constexpr and const at namespace
        and class scope, and enumerators), the macros (#define) and each segment of each namespace path the file
        opens (once per file). Exempt: constructors, destructors, operators, conversions, tests and functions whose
        name a macro makes (MACRO(x)(...), recorded under the macro text) (no checkable name; sections are no
        functions); the entry points main, wmain, WinMain, wWinMain and DllMain; functions with C linkage; methods
        marked override or final (the base dictates the name; virtual alone does not exempt); the GoogleTest methods
        SetUp, TearDown, SetUpTestSuite, TearDownTestSuite and TestBody; methods under a signals or slots label;
        every function of a test file (by the path rule or its content); out-of-line definitions (Cls::method,
        Cls::member_: the in-class declaration carries the name); anonymous namespaces; reserved names (__x, _X);
        the items a NOLINT suppression covers (the records' allowed); vendored files; naming.ignore. Types,
        constants, macros and namespaces of test code are checked. Leading underscores are stripped before the style
        check"""
        from ..cpp_symbols import CPP_ENTRY_POINTS, cpp_symbols, includes_test_framework, is_cpp_test_path
        from ..source_walk import is_cpp_vendored_path
        if file_path and is_cpp_vendored_path(file_path):
            return []
        symbols = cpp_symbols(code)
        violations: List[Violation] = []
        self._check_file_name(file_path, violations)

        def reserved(name: str) -> bool:
            return name.startswith("__") or len(name) > 1 and name[0] == "_" and name[1].isupper()

        def skipped(name: str, style: NamingStyle) -> bool:
            return reserved(name) or self._ignored(name) or self._style_ok(style, name)

        classes = render_style(self.config.get("classes"))
        _cpp_types(symbols, skipped, self.class_pattern, classes, file_path, violations)
        test_file = bool(file_path) and is_cpp_test_path(file_path) or any(
            function.kind == "test" for function in symbols.functions) or includes_test_framework(
            item.path for item in symbols.includes)
        functions = render_style(self.config.get("functions"))
        _cpp_functions(symbols, test_file, skipped, self.function_pattern, functions, CPP_ENTRY_POINTS, file_path,
                       violations)
        constants = render_style(self.config.get("constants"))
        macros = render_style(self.config.get("macros"))
        _cpp_constants(symbols, skipped, self.macro_pattern, self.constant_pattern, constants, macros, file_path,
                       violations)
        namespaces = render_style(self.config.get("namespaces"))
        _cpp_namespaces(code, symbols, skipped, self.namespace_pattern, namespaces, file_path, violations)
        return sorted(violations, key=lambda v: v.line)

    def _check_jvm(self, code: str, file_path: str = "", project_map=None) -> List[Violation]:
        from ..jvm_symbols import is_test_annotation, jvm_symbols, simple_name
        symbols = jvm_symbols(code, self.language)
        violations = []
        self._check_file_name(file_path, violations)
        test_file = bool(file_path) and is_test_path(file_path)
        functions = render_style(self.config.get("functions"))
        for function in symbols.functions:
            annotations = {simple_name(annotation) for annotation in function.annotations}
            # Constructors carry the class name; Compose UI functions are PascalCase by convention; in a test file,
            # test methods and backticked Kotlin test names may use any style (adds_two_numbers, `adds two numbers`)
            if function.constructor or "Composable" in annotations:
                continue
            if "Override" in annotations or "override" in function.modifiers:  # Java and Kotlin (ruling P1d)
                continue
            if test_file and (function.backticked or any(is_test_annotation(a) for a in annotations)):
                continue
            # Kotlin: @Suppress("FunctionName") (the IDE's inspection) or @Suppress("FunctionNaming") (detekt's rule)
            # on the function or on a class, interface or object that holds it, or @file:Suppress with either for the
            # whole file
            if _JVM_FUNCTION_NAME_SUPPRESSIONS.intersection(function.suppressed + symbols.file_suppressed):
                continue
            if self._ignored(function.name) or self._style_ok(self.function_pattern, function.name):
                continue
            violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{function.name}' does not follow the naming convention", line=function.line, file=file_path, suggestion=f"use {functions} naming")))
        classes = render_style(self.config.get("classes"))
        for declared in symbols.types:
            # A backticked Kotlin type name is chosen to step outside identifier rules (-JsonUtf8Writer, hidden
            # from Java; a test table named as a phrase), so no style applies to it
            if declared.backticked or self._ignored(declared.name) or self._style_ok(self.class_pattern, declared.name):
                continue
            violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"class name '{declared.name}' does not follow the naming convention", line=declared.line, file=file_path, suggestion=f"use {classes} naming")))
        constants = render_style(self.config.get("constants"))
        for constant in symbols.constants:
            if constant.name in _JVM_FIXED_FIELD_NAMES or self._ignored(constant.name) \
                    or self._style_ok(self.constant_pattern, constant.name):
                continue
            violations.append(style_keyed("constants", Violation(type="naming", severity="info", message=f"constant name '{constant.name}' does not follow the naming convention", line=constant.line, file=file_path, suggestion=f"use {constants} naming for constants (static final fields and const val)")))
        return sorted(violations, key=lambda v: v.line)
