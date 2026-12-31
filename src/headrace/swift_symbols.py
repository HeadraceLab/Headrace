"""
Swift symbols - the regex recognizer for Swift declarations, enum cases, constants and imports

One recognizer serves the scan (the files entries of scanner.ProjectScanner) and the single-file checks (naming, the
test-file check, duplicate detection, generated files), with or without tree-sitter, so both always see the same
names, as go_symbols, jvm_symbols, rust_symbols, php_symbols and csharp_symbols do. Everything is read from the masked
source (source_masking.mask_source: line and block comments blanked, nested ones included, the text of strings,
raw strings and extended regex literals blanked, the interpolation holes kept as code, a lone CR read as a line
break), so look-alike text in comments and strings is never a symbol.

The masked source is read once as a sequence of tokens with a stack of the frames it is in (the file, type bodies,
function bodies, other blocks, parentheses and brackets), each record keyed on the line of its name:

- heads: a head is func, init, deinit, subscript, class, struct, enum, actor, protocol, extension or typealias,
  after optional attributes (@name with an optional argument list written directly after it, at most 64 of them)
  and modifiers (open, public, package, internal, fileprivate and private, each optionally with (set), static,
  class, final, override, mutating, nonmutating, nonisolated, nonisolated(unsafe), convenience, required, indirect,
  unowned, unowned(safe), unowned(unsafe), weak, lazy, dynamic, optional, prefix, postfix, infix, consuming,
  borrowing, distributed; at most 64), with line breaks allowed between them. class followed by func, var, let,
  subscript, init or a modifier is a modifier, otherwise a head. A head is recognized only at a statement start:
  after {, }, ;, a line break (outside parentheses and brackets), a #if, #elseif, #else or #endif line, the : of a
  case or default label, a statement label (outer:), or an in (the end of a closure's parameter clause). A closure
  parameter named after a contextual keyword ({ actor in) is no head. init, deinit and subscript are heads only
  directly in a type body (in a property's accessor block, init(newValue) { } is an init accessor). macro,
  associatedtype, precedencegroup and operator declarations are statements passed over (not recorded);
- the body of a function is the { that balances its signature: after the name and its generic parameters (nested
  <> counted), the parameter list (...) is skipped as a whole (function-typed parameters, closures as default
  values), then async, throws, throws(E), rethrows, -> T (a tuple, a function type, some View, any P, an optional)
  and a where clause; the first { outside parentheses and brackets after that is the body, the signature
  continuing over a line break when the next line starts with {, ->, where, throws, rethrows or async or the line
  ends in ->, a comma, a colon or &. A function with no { before the statement ends (a protocol requirement, a
  @_silgen_name declaration) has no body, and neither has a subscript whose braces hold only accessor specifiers
  (get, set, async, throws, mutating, nonmutating). The body of a type is the first { after its name, generic
  parameters, inheritance list and where clause; a typealias has none;
- every other { opens a block that keeps the frame and may hold nested functions: trailing closures, immediately
  called closures, closures with capture lists, result-builder bodies, if, guard ... else, switch, for ... in ...
  where, while, repeat, do, catch and defer blocks, if and switch expressions, computed properties and accessors,
  precedencegroup bodies and macro trailing closures (#Preview { }); a func inside one is a local function, whose
  container is the enclosing function (or, without one, the enclosing type, or nothing);
- types: class, struct, enum, actor, protocol, extension and typealias, with the access level (the one written, or
  internal; private(set) and the like set no access level), the modifiers and attributes, the inheritance list,
  the enclosing type path for a nested type (dotted: Outer.Inner), whether it is nested (in a type or a function),
  the #if stack, and for an extension the extended type as written without generic arguments (Foo.Bar kept
  dotted), which is also its name;
- functions: the full name with argument labels (parse(_:into:), init(from:), subscript(_:) for a subscript
  parameter without an external name, deinit, name() without parameters), the base name (the operator for an
  operator function), the kind (func, init, deinit, subscript, local or operator), the container (the type path,
  the extended type for an extension member, or the enclosing function for a local function) and its kind, whether
  it has a body, the attributes (by name: Test, main, objc, _cdecl, _silgen_name, MainActor, ...), the access level,
  the #if stack, and whether it is a test: an @Test function, or a method whose name begins with test, takes no
  parameters and lies in a type whose inheritance list holds a name ending in TestCase (XCTestCase, BaseTestCase);
- constants: a let at file level (kind let, the first name of the statement), a static let in a type or extension
  (kind static) and each enum case (kind case: inside an enum body, never inside a function, closure or switch, a
  statement of optional attributes, indirect and case declaring one name per comma-separated item, an item being a
  name with an optional associated-value list and raw value; it carries the enum's access and #if stack); var and
  instance lets are not recorded;
- imports: the import directives at file level (#if blocks allowed), each as the scan entry records it: M, M.Sub
  (a dotted path), struct:M.T for a declaration import (class, enum, protocol, typealias, func, var and let alike),
  testable:M for @testable import, exported:M for @_exported import; @_spi(...), @preconcurrency,
  @_implementationOnly and access-level modifiers (public import) are dropped; the module is the first segment of
  the path, and can_import says whether an enclosing #if condition holds canImport(...);
- the #if stack of every record: a tuple of frames (line of the #if, branch: 0 for #if, 1... for each #elseif and
  #else, the condition with whitespace collapsed); an #else gets !(<the #if condition>) when the #if condition is
  a single os(X), and after #elseif !(<each earlier condition>) joined by &&, whatever the conditions; else the
  condition else. An unbalanced #endif is ignored; an #if left open closes at the end of the file. The stack keeps
  at most 64 frames (MAX_IF_DEPTH): a record under deeper nesting carries the outermost 64 and then
  GATES_TRUNCATED, and the deeper directives are counted only, so each #endif still closes its own #if. Records
  under one stack share one tuple. Declarations repeated in #if branches are recorded once per branch; branches
  whose braces do not balance desync the walk to the end of the file;
- the naming suppressions, attached to each record as allowed: // swiftlint:disable <ids> covers the lines after
  it up to a // swiftlint:enable naming the same id (or all), or to the end of the file; :next the first line after
  the comment that holds code (blank and comment lines skipped), so only a declaration whose name is on that line;
  :this its own line, :previous nothing; the ids are whitespace-separated (a comma-joined list is one unknown id),
  and only identifier_name (functions, constants and enum cases), type_name
  (types) and all (both) exempt anything. // swift-format-ignore without a list, or with a comma-delimited list
  holding AlwaysUseLowerCamelCase, exempts the declaration of the next statement and everything declared inside
  it (nothing when that statement declares nothing this module records); // swift-format-ignore-file without a list
  or with such a list exempts the whole file.

Backticked names are recorded without the backticks; a backticked keyword is a name, never a keyword.
"""
import bisect
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

# Only source_masking and the Swift modules split out of this one (which import only each other): checkers.base
# asks this module whether a file is generated and whether a path is a test path, so it imports nothing from the
# checkers
from .language_table import SWIFT_TEST_DIR_NAMES, SWIFT_TEST_DIR_SUFFIXES  # (re-exported: moved to language_table)
from .source_masking import _LINE_BREAK, _head, line_at, mask_source, newline_offsets
# The records and the tables the checks share, the walker's tokens and head reader, the declaration walker, and the
# readers of names and members live in their own modules; every name is re-exported from here
from .swift_records import (ACCESS_LEVELS, GATES_TRUNCATED, MAX_IF_DEPTH, MAX_REFERENCED_NAMES,  # noqa: F401
                            NATIVE_ATTRIBUTES, SWIFT_FORMAT_NAMING_RULE, SWIFTLINT_ALL, SWIFTLINT_IDENTIFIER,
                            SWIFTLINT_TYPE, TEST_ATTRIBUTE, TYPE_KINDS, _ACCESSOR_WORDS, _DECLARATION_IMPORT_KINDS,
                            _MAX_RUN, _MODIFIERS, _TAIL_WORDS, _TYPE_HEADS, Gates, GenericNames, SwiftConstant,
                            SwiftFunction, SwiftImport, SwiftSymbols, SwiftType)
from .swift_tokens import _CONDITION_SPACE, _DIRECTIVES, _TOKEN, _Token, _pairs, _tokens  # noqa: F401
from .swift_heads import _GENERIC_STOP_WORDS, _HeadReader  # noqa: F401
from .swift_walk import _BRACE_FRAMES, _Frame, _Record, _Walk, _access  # noqa: F401
from .swift_references import (_ACCESS_RANK, _IMPLICIT_AFTER, _IMPLICIT_AFTER_WORDS, _LOWER_KEYWORDS,  # noqa: F401
                               _MEMBER_ACCESS, _NAME, _OPERATOR_CHARACTERS, _SKIPPED_LINE, _after_func, _called,
                               _implicit_member, _merged, _uses, swift_constant_entry, declared_members, generic_scopes,
                               member_references, own_names)

# Two tables that no code reads (closure.py lists them), kept where they were defined
_FUNCTION_HEADS = frozenset({"func", "init", "deinit", "subscript"})
_WHITESPACE_RUN = re.compile(r"\s+")


# ---------- suppressions ----------

_SWIFTLINT = re.compile(r"//\s*swiftlint:(disable|enable)(?::(next|this|previous))?\b(.*)")
_SWIFT_FORMAT = re.compile(r"//\s*swift-format-ignore(-file)?(?:\s*:(.*))?\s*$")


def _comment_texts(code: str, masked: str) -> List[Tuple[int, int, str]]:
    """(line, offset, text) of the line comments holding swiftlint: or swift-format-ignore"""
    if "swiftlint:" not in code and "swift-format-ignore" not in code:
        return []
    comments: List[Tuple[int, int]] = []
    mask_source(code, "swift", comments)
    newlines = newline_offsets(masked)
    found = []
    for start, end in comments:
        text = code[start:end]
        if text.startswith("//") and ("swiftlint:" in text or "swift-format-ignore" in text):
            found.append((line_at(newlines, start), start, text.rstrip("\r")))
    return found


def _categories(ids: Iterable[str]) -> Set[str]:
    covered: Set[str] = set()
    for rule in ids:
        if rule == SWIFTLINT_ALL:
            covered |= {"identifier", "type"}
        elif rule == SWIFTLINT_IDENTIFIER:
            covered.add("identifier")
        elif rule == SWIFTLINT_TYPE:
            covered.add("type")
    return covered


def _swift_format_applies(rules: Optional[str]) -> bool:
    if rules is None or not rules.strip():
        return True
    return SWIFT_FORMAT_NAMING_RULE in [rule.strip() for rule in rules.split(",")]


def _covers(merged: Tuple[List[int], List[int]], line: int) -> bool:
    at = bisect.bisect_right(merged[0], line) - 1
    return at >= 0 and line <= merged[1][at]


def _code_lines(masked: str) -> List[int]:
    """The numbers of the lines of a masked source holding code (comments are blank there), in order"""
    return [number for number, text in enumerate(masked.split("\n"), 1) if text.strip()]


def _suppression_regions(comments: List[Tuple[int, int, str]], masked: str
                         ) -> Tuple[Dict[str, List[Tuple[int, int]]], Dict[str, Set[int]], bool, List[int]]:
    """The suppressions the comments of a file declare (_allowed, first phase): (the SwiftLint regions per category
    as (first line, last line), an unclosed disable running to the end of the file; the lines per category that a
    this or next suppression names; whether a swift-format-ignore-file applies; the offsets of the
    swift-format-ignore comments that apply)"""
    code_lines: Optional[List[int]] = None
    # SwiftLint regions per category, as (first line, last line)
    regions: Dict[str, List[Tuple[int, int]]] = {"identifier": [], "type": []}
    lines: Dict[str, Set[int]] = {"identifier": set(), "type": set()}
    opened: Dict[str, Optional[int]] = {"identifier": None, "type": None}
    whole_file = False
    format_targets: List[int] = []
    for line, offset, text in comments:
        lint = _SWIFTLINT.match(text)
        if lint is not None:
            action, scope, ids = lint.group(1), lint.group(2), lint.group(3).split()
            for category in _categories(ids):
                if scope == "this":
                    lines[category].add(line)
                elif scope == "next":
                    # The first line after the comment that holds code: a declaration whose name is there
                    if code_lines is None:
                        code_lines = _code_lines(masked)
                    at = bisect.bisect_right(code_lines, line)
                    if at < len(code_lines):
                        lines[category].add(code_lines[at])
                elif scope is None and action == "disable":
                    if opened[category] is None:
                        opened[category] = line
                elif scope is None and action == "enable" and opened[category] is not None:
                    regions[category].append((opened[category], line - 1))
                    opened[category] = None
            continue
        formatted = _SWIFT_FORMAT.match(text)
        if formatted is not None and _swift_format_applies(formatted.group(2)):
            if formatted.group(1):
                whole_file = True
            else:
                format_targets.append(offset)
    for category, start in opened.items():
        if start is not None:
            regions[category].append((start, 1 << 62))
    return regions, lines, whole_file, format_targets


def _format_spans(walk: _Walk, records: List[_Record], format_targets: List[int]) -> List[Tuple[int, int]]:
    """The line spans that the swift-format-ignore comments at format_targets cover (_allowed, second phase)"""
    # swift-format-ignore: the declaration of the next statement start, with everything declared inside it
    starts = walk.starts
    offsets = [offset for offset, _ in starts]
    spans: List[Tuple[int, int]] = []
    for offset in format_targets:
        at = bisect.bisect_right(offsets, offset)
        if at < len(starts):
            # The statement declares the first record created between its start and the next statement start
            index = starts[at][1]
            following = starts[at + 1][1] if at + 1 < len(starts) else len(records)
            if index < following:
                spans.append((records[index].line, records[index].end))
    return spans


def _allowed(walk: _Walk, comments: List[Tuple[int, int, str]], masked: str = "") -> List[bool]:
    """Whether a naming suppression covers each record of the walk (see the module docstring); the regions and
    spans are merged once and each record looks its line up, so the cost is (records + comments) times a log"""
    records = walk.records
    allowed = [False] * len(records)
    if not comments:
        return allowed
    regions, lines, whole_file, format_targets = _suppression_regions(comments, masked)
    if whole_file:
        return [True] * len(records)
    spans = _format_spans(walk, records, format_targets)
    merged_regions = {category: _merged(found) for category, found in regions.items()}
    merged_spans = _merged(spans)
    for position, record in enumerate(records):
        category = record.category
        if record.line in lines[category] or _covers(merged_regions[category], record.line) \
                or _covers(merged_spans, record.line):
            allowed[position] = True
    return allowed


# ---------- the recognizer ----------

def swift_symbols(code: str, masked: Optional[str] = None) -> SwiftSymbols:
    """The types, functions, constants and enum cases, and imports of a Swift source (see the module docstring); pass
    masked (mask_source(code, "swift")) to reuse one masking"""
    code = "" if code is None else str(code)
    masked = mask_source(code, "swift") if masked is None else masked
    walk = _Walk(_tokens(masked))
    walk.run()
    comments = _comment_texts(code, masked)
    allowed = _allowed(walk, comments, masked)
    types: List[SwiftType] = []
    functions: List[SwiftFunction] = []
    constants: List[SwiftConstant] = []
    for record, covered in zip(walk.records, allowed):
        fields = record.fields
        if record.kind == "type":
            types.append(SwiftType(fields["name"], record.line, fields["kind"], fields["access"], fields["modifiers"],
                                   fields["attributes"], fields["inherits"], fields["container"], fields["nested"],
                                   fields["gates"], fields["extended"], covered))
        elif record.kind == "func":
            functions.append(SwiftFunction(fields["name"], fields["base"], record.line, fields["kind"],
                                           fields["container"], fields["container_kind"], fields["has_body"],
                                           fields["attributes"], fields["modifiers"], fields["access"],
                                           fields["gates"], fields["test"], covered))
        else:
            constants.append(SwiftConstant(fields["name"], fields["kind"], fields["container"], record.line,
                                           fields["access"], fields["gates"], covered))
    return SwiftSymbols(types, functions, constants, walk.imports, [(line, text) for line, _, text in comments],
                        GenericNames(walk.generic_names, ((first, last, names)
                                                          for first, last, names in walk.generic_scopes)),
                        tuple(walk.cuts))


def parse_swift_source(code: str) -> tuple:
    """Swift (functions, classes, imports), names only, each in source order (see swift_symbols): the base names of
    every function kind, every type kind but extension, and the imports as the scan entry records them"""
    symbols = swift_symbols(code)
    return ([function.base for function in symbols.functions],
            [declared.name for declared in symbols.types if declared.kind != "extension"],
            [item.path for item in symbols.imports])


def references(code: str, masked: Optional[str] = None, declared: Optional[Iterable[str]] = None,
               symbols: Optional[SwiftSymbols] = None) -> Tuple[Optional[List[str]], Optional[List[List[str]]]]:
    """(referenced_names, qualified_references) of a Swift file in one pass (see each); both None when the file uses
    more than MAX_REFERENCED_NAMES names, or pairs. symbols: swift_symbols(code, masked), read when not given"""
    masked = mask_source(code, "swift") if masked is None else masked
    symbols = swift_symbols(code, masked) if symbols is None else symbols
    own = own_names(symbols, declared)
    scopes = generic_scopes(symbols)
    names: Set[str] = set()
    pairs: Set[Tuple[str, str]] = set()
    for name, offset, qualifier in _uses(masked):
        if not name[:1].isupper():
            continue
        if qualifier is None:
            if name not in own and name not in ("Self", "Type") \
                    and not (name in scopes and _covers(scopes[name], offset)):
                names.add(name)
                if len(names) > MAX_REFERENCED_NAMES:
                    return None, None
        elif qualifier and qualifier not in ("self", "super", "Self"):
            pairs.add((qualifier, name))
            if len(pairs) > MAX_REFERENCED_NAMES:
                return None, None
    return sorted(names), [list(pair) for pair in sorted(pairs)]


def referenced_names(code: str, masked: Optional[str] = None, declared: Optional[Iterable[str]] = None
                     ) -> Optional[List[str]]:
    """The distinct names a Swift file uses that may be type names, sorted: every identifier of the masked source
    (comments and string text blanked, interpolation holes kept) outside import directives and #if lines that starts
    with an upper-case letter and is preceded by neither ., @ nor # (an implicit member .shared, an attribute, a
    macro), backticks removed, minus Self and Type and the names the file declares (own_names: the types, declared or
    read with swift_symbols, an extension's extended type staying referenced; the constants and enum cases), and a
    generic parameter name within the declaration that introduces it (its signature and body; the <...> of an
    extension head are arguments and stay referenced). A key path \\User.name keeps User. None when the file uses
    more than MAX_REFERENCED_NAMES such names or qualified pairs (the caller then links it to nothing). Linear in the
    length of the source (a log factor per use of a generic parameter name)."""
    return references(code, masked, declared)[0]


def qualified_references(code: str, masked: Optional[str] = None, declared: Optional[Iterable[str]] = None
                         ) -> Optional[List[List[str]]]:
    """The distinct [qualifier, name] pairs of Q.N in a Swift file with an upper-case N (User.Kind gives ["User",
    "Kind"], Foundation.Date ["Foundation", "Date"]), sorted; the qualifier is the name before the . (self, super
    and Self are left out, and so are implicit members and optional chains). Whether a pair links anything (Q a
    module name or a type of the module) is decided by the module index at build time. None when referenced_names is
    None for the file (above MAX_REFERENCED_NAMES names or pairs)"""
    return references(code, masked, declared)[1]


def reference_lines(masked: str, names: Iterable[str], symbols: Optional[SwiftSymbols] = None) -> Dict[str, int]:
    """The line of the first use of each of names in a masked Swift source (mask_source(code, "swift")), as
    referenced_names reads them (outside import directives and #if lines, not after ., @ or #, and not within a
    declaration that introduces the name as a generic parameter: symbols, swift_symbols of the source, read from the
    masked source when not given); a name never used is left out. One pass over the source"""
    wanted = set(names)
    found: Dict[str, int] = {}
    if not wanted:
        return found
    symbols = swift_symbols(masked, masked) if symbols is None else symbols
    scopes = generic_scopes(symbols)
    newlines = newline_offsets(masked)
    for name, offset, qualifier in _uses(masked):
        if qualifier is None and name in wanted and name not in found \
                and not (name in scopes and _covers(scopes[name], offset)):
            found[name] = line_at(newlines, offset)
            if len(found) == len(wanted):
                break
    return found


# ---------- test paths and duplicate detection ----------

# The directory names below which a Swift file is test code, at any depth, and the endings of a directory name or a
# file stem that make it so (matched case-sensitively, O-15); the table of languages holds the directory names and
# endings (SWIFT_TEST_DIR_NAMES, SWIFT_TEST_DIR_SUFFIXES), as init proposes them for the family
# (FamilyRow.test_dir_names), and this module re-exports them
SWIFT_TEST_STEM_SUFFIXES = ("Tests", "Test", "Spec", "Specs")


def is_swift_test_path(path: str) -> bool:
    """Whether a Swift file is test code by its path (case-sensitive): a directory component named Tests, Test,
    UITests, tests or test, or a directory component ending in Tests, Test or Specs (AppTests, AppUITests,
    IntegrationTests), or a file stem ending in Tests, Test, Spec or Specs (FooTests.swift, FooSpec.swift); path is
    the project-relative path"""
    parts = [part for part in str(path).replace("\\", "/").split("/") if part not in ("", ".")]
    if not parts:
        return False
    if any(part in SWIFT_TEST_DIR_NAMES or part.endswith(SWIFT_TEST_DIR_SUFFIXES) for part in parts[:-1]):
        return True
    name = parts[-1]
    stem = name[:-6] if name.endswith(".swift") else name.rsplit(".", 1)[0]
    return stem.endswith(SWIFT_TEST_STEM_SUFFIXES)


_DUPLICATE_KINDS = frozenset({"class", "struct", "enum", "actor", "protocol", "typealias"})


def takes_part_in_duplicates(record, generated: bool = False, path: str = "") -> bool:
    """Whether a record takes part in duplicate detection (the one rule of files[].exported_types and the check): a
    type of kind class, struct, enum, actor, protocol or typealias that no type or function holds, of a file that is
    not generated and is no test code by the Swift path rule (path, the file's project-relative path; the files of a
    test module are left out through the module index); never an extension, a function (free functions, methods and
    extension members are not compared) or a constant"""
    if path and is_swift_test_path(path):
        return False
    return isinstance(record, SwiftType) and record.kind in _DUPLICATE_KINDS and not record.nested and not generated


# ---------- generated files ----------

GENERATED_HEADER_LINES = 20
# The markers matched without regard to case within the first GENERATED_ANY_CASE_LINES lines of a comment, the same
# markers written in capitals (and @generated as written) within the first 20 lines, and the markers matched as
# written at the start of a comment's text (after //, ///, /* or a block comment's leading *), Addendum 3 and A-4
GENERATED_ANY_CASE_LINES = 5
_GENERATED_ANY_CASE = re.compile(r"DO NOT EDIT|@generated|auto-generated|autogenerated|automatically generated",
                                 re.IGNORECASE)
_GENERATED_CAPITALS = re.compile(r"DO NOT EDIT|@generated|AUTO-GENERATED|AUTOGENERATED|AUTOMATICALLY GENERATED")
_GENERATED_AT_START = re.compile(r"(?:Generated by|Generated using SwiftGen)")
_COMMENT_LEAD = re.compile(r"[ \t]*(?://+|/\*+|\*+(?!/))?[ \t]*")
# The file names of generated code (matched without regard to case): Sourcery and R.swift, the +Generated category
# convention, swift-protobuf and grpc-swift
GENERATED_NAME_SUFFIXES = (".generated.swift", "+generated.swift", ".pb.swift", ".grpc.swift")


def _starts_with_generated_marker(text: str) -> bool:
    """Whether a comment's text starts with Generated by or Generated using SwiftGen: a // or /// comment after its
    slashes, a block comment after its /* on its first line or after the leading * (or whitespace) of a later line"""
    block = text.startswith("/*")
    for number, line in enumerate(_LINE_BREAK.split(text)):
        if number and not block:
            break
        lead = _COMMENT_LEAD.match(line).end() if number == 0 or block else 0
        if _GENERATED_AT_START.match(line, lead):
            return True
    return False


def is_generated_swift(code: str, path: str = "") -> bool:
    """Whether a Swift file is generated: its name (path) ends in .generated.swift, +Generated.swift, .pb.swift or
    .grpc.swift (GENERATED_NAME_SUFFIXES, in any case), or a comment (line or block) within its first 20 lines holds
    DO NOT EDIT, @generated, auto-generated, autogenerated or automatically generated (in any case within the first 5
    lines, written in capitals within the 20; @generated as written), or starts its text (after //, ///, /* or the
    leading * of a block comment's line) with Generated by or Generated using SwiftGen (as written). Text in strings
    is no marker. Such a file is not written by hand, so naming, file length, function length and the test-file check
    do not apply to it, and it takes no part in duplicate detection."""
    if path and str(path).replace("\\", "/").rsplit("/", 1)[-1].lower().endswith(GENERATED_NAME_SUFFIXES):
        return True
    head = _head(code or "", GENERATED_HEADER_LINES)
    if "/" not in head:
        return False
    first_lines = len(_head(head, GENERATED_ANY_CASE_LINES))
    comments: List[Tuple[int, int]] = []
    mask_source(head, "swift", comments)
    for start, end in comments:
        text = head[start:end]
        if start < first_lines and _GENERATED_ANY_CASE.search(head, start, min(end, first_lines)):
            return True
        if _GENERATED_CAPITALS.search(text) or _starts_with_generated_marker(text):
            return True
    return False
