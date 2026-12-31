"""
C# symbols - the regex recognizer for C# declarations, using directives and namespaces

One recognizer serves the scan (the files entries of scanner.ProjectScanner) and the single-file checks (naming, the
test-file check, duplicate detection, generated files), with or without tree-sitter, so both always see the same
names, as go_symbols, jvm_symbols, rust_symbols and php_symbols do. Everything is matched on the masked source
(source_masking.mask_source: line and block comments blanked, the contents of strings, verbatim strings, raw
strings, interpolated strings with their holes and character literals blanked, preprocessor directives blanked, a
lone CR read as a line break), so look-alike text in comments, strings and directives is never a symbol.

The source is walked once, statement by statement, with a stack of the blocks it is in, so each item knows what
holds it:

- namespaces: the block-scoped namespace A.B { } (nested blocks included) and the file-scoped namespace A.B;, each
  item recording the namespace it is declared in; a file may hold several block namespaces and at most one
  file-scoped one (the entry's namespace is the first declared);
- types: class, struct, record, record struct (record class is a record), interface, enum and delegate
  declarations, with the line of the name, the generic arity, the modifiers written before the kind keyword
  (partial, static, abstract, sealed, readonly, file, ref, unsafe, new and the visibility), the attributes, and for
  a nested type the kind and name of the type that holds it; the head may carry a type-parameter list, a
  primary-constructor parameter list, a base list and where constraints, and the body is { } or ; (record
  Person(string Name); class Empty;);
- functions: methods, constructors (the static constructor included), destructors recorded as ~Name, operators
  recorded as operator+, operator== and the like (a conversion operator as operator int), and local functions,
  each with the line of its name (of the ~ for a destructor, of the operator keyword for an operator), its kind
  (method, constructor, destructor, operator or local), the modifiers written before its return type, its
  attributes, whether it has a body (a { block or an expression body =>; an abstract, extern, interface or partial
  declaration ending in ; has none) and whether a test attribute marks it; a method's container is the kind of the
  type that holds it (class, struct, record, record struct, interface, or extension for the members of a C# 14
  extension(...) { } block, whose owner is the enclosing static class) and its owner that type's name; a local
  function's container is function and its owner the enclosing function, or, without one (a local function in a
  property accessor, or in the top-level statements of Program.cs), the enclosing type's kind and name, or nothing;
  an explicitly implemented interface member (void IFoo.Bar()) is recorded by its own name; a tuple return type
  after the modifiers ((int, string) Pair(), ref readonly (int, int) R()) is part of the head; operator <, <= and <<
  are operators, and a conversion to a generic type or a tuple is named without spaces (operator V<T1,T2>,
  operator (T1,T2)); primary constructors,
  properties, indexers, events, accessors, lambdas and anonymous methods are no functions, and a local function
  inside a lambda block belongs to the member the lambda is written in;
- constants: const fields of a type at every visibility (a const inside a function body is a local constant and
  is not recorded; static readonly fields and enum members are no constants);
- usings: the using directives at file and namespace level (never a using statement or declaration inside a
  body, nor using (...) / using var at the top level), each as the scan entry records it: using A.B; as A.B,
  using static A.B.C; as static:A.B.C, using X = A.B.C; as A.B.C with the alias X on the record (an alias of a name
  with type arguments as the name before the <; an alias of a tuple, array, pointer, nullable or predefined type
  binds a name but is not recorded in imports: its path is empty), and global using with the prefix global:
  (global:A.B, global:static:A.B.C); global:: is dropped, another extern alias qualifier (X::A) is kept;
- the attributes written on each item, each as written inside [...] (Fact, Obsolete("x"), GeneratedCode("t", "1"),
  SuppressMessage("Style", "IDE1006")), an attribute target (return:) dropped and assembly and module attributes
  belonging to no item; a method is a test when one of its attributes is Fact, Theory, Test, TestCase,
  TestCaseSource, TestMethod or DataTestMethod (TEST_ATTRIBUTES, by the last segment of the name, with or without
  the Attribute suffix);
- the naming suppressions, attached to each record as allowed: an item on a line between #pragma warning disable
  with no id or with a list holding IDE1006, CA1707 or CA1715 (NAMING_SUPPRESSION_IDS) and the #pragma warning
  restore that restores it (to the end of the file without one), or with [SuppressMessage("...", "<one of those
  ids>...")] on the item or on a type that holds it; a [GeneratedCode] attribute on a type covers the type and its
  members the same way.

A block opened inside a statement that is no declaration head (a property pattern, a with or switch expression, an
initializer, the block after the => of an expression body) is an expression block: the text after its } up to the ;
continues that statement and is never read as a head, so x is Foo { } f ? Make(f) : null records no Make.

Declarations repeated in #if/#else branches are recorded once per branch (the masking keeps the code of every
branch); a branch pair whose braces do not balance desyncs the walk to the end of the file, as tree-sitter's error
recovery would. Verbatim identifiers (@class) are recorded without the @.
"""
import re
from typing import Iterable, List, Tuple

# Only source_masking and the C# modules split out of this one: checkers.base asks this module whether a file is
# generated and whether a path is a test path, so it imports nothing from the checkers
from .language_table import CSHARP_TEST_DIR_NAMES, CSHARP_TEST_SUFFIXES  # (re-exported: moved to language_table)
from .source_masking import _head
from .source_masking import _blank, line_at, mask_source, newline_offsets  # noqa: F401  (kept from before the split)
from .csharp_records import (  # noqa: F401  (re-exported: moved to csharp_records)
    CsharpConstant, CsharpFunction, CsharpNamespace, CsharpSymbols, CsharpType, CsharpUsing)
from .csharp_syntax import (  # noqa: F401  (re-exported: moved to csharp_syntax)
    TEST_ATTRIBUTES, _ANGLES_AND_PAREN, _ANONYMOUS_METHOD, _ARROW_OR_PAREN, _ASSIGNMENT_OR_BRACKET, _ATTRIBUTE_NAME,
    _BRACKETS, _COMMA_SPACE, _CONTROL_WORDS, _EXPRESSION_KEYWORDS, _FUNCTION_MODIFIERS,
    _GENERATED_ATTRIBUTE, _IDENTIFIER, _LOCAL_FUNCTION_MODIFIERS, _OPERATOR, _OPERATOR_END, _OPERATOR_LESS, _PARENS,
    _PREDEFINED_TYPES, _REJECT_WORDS, _STATEMENT_KEYWORDS, _TUPLE_FOLLOWER, _TUPLE_PREFIXES, _TUPLE_SUFFIX,
    _USING, _USING_NAME, _WORD, _arity, _arrow_after, _attribute_name, _bracket_pairs, _expression_body, _first_paren,
    _function_head, _is_test_attribute, _lambda_body, _matching_paren, _name_at_end, _opens_expression, _paren_pairs,
    _strip_trailing_generic, _tuple_return_type, _using_record, has_attribute)
from .csharp_suppressions import (  # noqa: F401  (re-exported: moved to csharp_suppressions)
    NAMING_SUPPRESSION_IDS, _NAMING_ID, _PRAGMA_WARNING, _SUPPRESS_ATTRIBUTE, _WARNING_ID, _Suppressions,
    _covers_naming)
from .csharp_walk import (  # noqa: F401  (re-exported: moved to csharp_walk)
    _ATTRIBUTE_OPEN, _ATTRIBUTE_TARGET, _ATTRIBUTE_TARGETS, _CONST, _CONSTANT_MODIFIERS, _CONSTANT_NAME,
    _DECLARATION_END, _DECLARATION_START, _DELEGATE, _EXTENSION, _FOR_HEAD, _Frame, _ITEM_FREE_TARGETS, _NAMESPACE,
    _Offsets, _TOKEN, _TYPE, _TYPE_MODIFIERS, _declarations_blanked, _enum_members, csharp_symbols,
    using_directive_texts)
from .csharp_references import (  # noqa: F401  (re-exported: moved to csharp_references)
    MAX_REFERENCED_NAMES, _REFERENCED_NAME, _aliases, _name_uses, reference_lines, referenced_names)


# ---------- the tables the checks share ----------

# The attributes of a method whose name is the native entry point's (P/Invoke): the naming rules leave it alone
NATIVE_ATTRIBUTES = frozenset({"DllImport", "LibraryImport"})


def csharp_constant_entry(constant: CsharpConstant) -> str:
    """How the constants field of a scan entry records a const field: Type.Name"""
    return f"{constant.owner}.{constant.name}" if constant.owner else constant.name


def parse_csharp_source(code: str) -> tuple:
    """C# (functions, classes, imports), names only, each in source order (see csharp_symbols): every function kind
    (methods, constructors, destructors as ~Name, operators as operator+, local functions), every type kind, and
    the using directives as the scan entry records them (static: and global: prefixes, an alias as its target
    name; an alias of a type that is no name is left out)"""
    symbols = csharp_symbols(code)
    return ([function.name for function in symbols.functions], [declared.name for declared in symbols.types],
            [using.path for using in symbols.usings if using.path])


def clr_name(declared: CsharpType) -> str:
    """The CLR name of a type: its name with the arity suffix of a generic type (Result`1 for Result<T>)"""
    return f"{declared.name}`{declared.arity}" if declared.arity else declared.name


# ---------- referenced names ----------


# ---------- test paths and duplicate detection ----------

# The directory names below which a C# file is a test file, at any depth (matched as written), and the endings of a
# directory name (App.Tests, UnitTests, IntegrationTests, App.Specs) or a file stem (OrderServiceTests.cs) that make a
# C# file a test file (CSHARP_TEST_DIR_NAMES, CSHARP_TEST_SUFFIXES): the table of languages holds them, as init proposes
# them for the family (FamilyRow.test_dir_names), and this module re-exports them


def is_csharp_test_path(directories: Iterable[str], name: str) -> bool:
    """Whether a C# file is a test file by its path: it lies below a directory named tests, test, Tests or Test at
    any depth, or below a directory whose name ends in Tests, Test or Specs (the test projects App.Tests,
    App.UnitTests, IntegrationTests, App.Specs), or its own stem ends so (OrderServiceTests.cs); directories are the
    path's directory components, name its file name"""
    if any(part in CSHARP_TEST_DIR_NAMES or part.endswith(CSHARP_TEST_SUFFIXES) for part in directories):
        return True
    stem = name[:-3] if name.endswith(".cs") else name
    return stem.endswith(CSHARP_TEST_SUFFIXES)


def takes_part_in_duplicates(item, generated: bool = False, path: str = "") -> bool:
    """Whether an item takes part in duplicate detection (the one rule of files[].exported_types and the check): a
    type that no other type holds, that is not partial (every part of a partial type is one type) and not
    file-local (a file type is visible in its own file only, so two of one name never clash), of a file that is not
    generated and is no test file by the C# path rule (path, the file's project-relative path, see
    is_csharp_test_path; the files of a test project are left out through the project index, see
    csharp_projects.CsharpProjectIndex.is_test); never a function (C# has no free functions; extension methods are
    not compared) and never a constant"""
    if path:
        parts = path.replace("\\", "/").split("/")
        if is_csharp_test_path(parts[:-1], parts[-1]):
            return False
    return isinstance(item, CsharpType) and item.container == "" and "partial" not in item.modifiers \
        and "file" not in item.modifiers and not generated


def type_visibility(declared: CsharpType) -> str:
    """The visibility class of a top-level type for duplicate detection: public for a public type, internal for any
    other (internal, or no modifier, which is internal at namespace level); the third element of each
    files[].exported_types item"""
    return "public" if "public" in declared.modifiers else "internal"


# ---------- generated files ----------

# The marker of a generated file within the first GENERATED_HEADER_LINES lines: the <auto-generated> comment the
# .NET tools write (any case)
GENERATED_HEADER_LINES = 20
_GENERATED_MARKER = re.compile(r"<auto-generated", re.IGNORECASE)
# The file names of generated code: the source generators' *.g.cs and *.g.i.cs, the designer's *.Designer.cs and
# the SDK's *.AssemblyInfo.cs (matched without regard to case)
GENERATED_NAME_SUFFIXES = (".g.cs", ".g.i.cs", ".Designer.cs", ".AssemblyInfo.cs")
_GENERATED_NAME_SUFFIXES_LOWER = tuple(suffix.lower() for suffix in GENERATED_NAME_SUFFIXES)


def is_generated_csharp(code: str, path: str = "") -> bool:
    """Whether a C# file is generated: its name (path, the file's path) ends in .g.cs, .g.i.cs, .Designer.cs or
    .AssemblyInfo.cs (GENERATED_NAME_SUFFIXES, in any case), a comment within its first 20 lines holds
    <auto-generated (the header the .NET tools write), or a [GeneratedCode(...)] attribute (GeneratedCodeAttribute,
    qualified or not) is written on a type that no other type holds. Text in strings is no marker. Such a file is
    not written by hand, so naming, file length, function length and the test-file check do not apply to it
    (core.GENERATED_FILE_SKIPS), and it takes no part in duplicate detection."""
    if path and path.replace("\\", "/").rsplit("/", 1)[-1].lower().endswith(_GENERATED_NAME_SUFFIXES_LOWER):
        return True
    code = code or ""
    head = _head(code, GENERATED_HEADER_LINES)
    comments: List[Tuple[int, int]] = []
    mask_source(head, "csharp", comments)
    if any(_GENERATED_MARKER.search(head, start, end) for start, end in comments):
        return True
    if _GENERATED_ATTRIBUTE not in code:
        return False
    return any(declared.container == "" and any(_attribute_name(a) == _GENERATED_ATTRIBUTE for a in declared.attributes)
               for declared in csharp_symbols(code).types)
