"""
C++ symbols - the regex recognizer of C++ types, functions, constants, macros, includes and namespaces

One linear walk over the tokens of the masked source (source_masking.mask_source(code, "cpp", comments, directives))
with a frame stack, keyed on the line of each declaration's name. The rules:

- Directives first. Each directive span is read from the source (comments removed, continuation lines joined) into
  a list in source order: include (the operand as written with its delimiter kind), define (the macro name;
  object-like when no ( follows the name directly), if/ifdef/ifndef/elif/elifdef/elifndef/else/endif with the
  condition, whitespace collapsed, in the normal form defined(X) for #ifdef X and !defined(X) for #ifndef X, as
  written for #if and #elif. #import, #include MACRO and __has_include(<x>) record no include. The walker meets each
  directive in its place: at #else, #elif, #elifdef and #elifndef the frame stack is restored to its state at the
  #if (a snapshot of a persistent linked stack, O(1)), and at #endif the state at the end of the first branch is
  kept. A directive inside a pending head, or inside its (...) or <...>, does not end the head; at an #else, #elif,
  #elifdef or #elifndef of an #if opened inside a pending head, the walker passes over that branch to the matching
  #endif (the first branch is the head's; the passed-over branches' directives are still read, so their includes
  are recorded), also when the head reached its body inside the first branch and that body is still open at the
  #else. When the statement the head began finished inside the first branch (a ;, a body opened and closed again,
  a macro line passed over as a statement of its own), the #if is an ordinary one: its later branches are read as
  new statements from the frames at the #if. A head read again processes no directive twice. #if 0 groups are
  blanked by the masking.
- The #if stack: each record's gates is a tuple of frames (if line, branch, condition), branch 0 for #if and 1, 2,
  ... per #elif or #else; an #elif gets the negation of each earlier condition and then its own (!(A) && B for
  #elif B after #if A, an own condition with || parenthesized) while its chain has at most MAX_ELIF_NEGATIONS (8)
  earlier conditions, and its own condition only beyond that; an #else gets !(condition) of a single-term #if
  (!defined(_WIN32) for #ifdef _WIN32), and !(A) && !(B) after an #elif chain; at most MAX_IF_DEPTH (64) frames, a record under deeper nesting carrying the
  outermost 64 and then GATES_TRUNCATED; records under one stack share one tuple; an unbalanced #endif is ignored.
  Likewise a qualified path keeps at most MAX_NESTING_DEPTH (64) namespace and class segments: a namespace or class
  nested deeper adds none (its own records still carry their name after the 64).
  An include guard (#ifndef X or #if !defined(X) immediately followed by #define X, only blank lines and comments
  between them; #pragma once is no gate) is no frame of the stack; its #else or #elif branches are.
- Heads are recognized only at a statement start: after ;, {, }, an access label (public:, protected:, private:,
  signals:, public slots:, Q_SIGNALS:, Q_SLOTS:), a directive when no head is pending, or the start of the file. A
  head is read token by token. Passed over as specifiers (each run bounded at 64): [[...]] (their names are the
  attributes); template <...> (nested <> counted, >> closing two; template <> marks a specialization); a leading
  requires clause; inline, static, virtual, explicit, constexpr, consteval, constinit, extern, mutable,
  thread_local, register, friend, export; decltype(...), alignas(...), __attribute__((...)), __declspec(...) and an
  all-caps identifier or a SAL annotation (_Success_) with a balanced argument list followed by another head token;
  and an all-caps identifier followed by an identifier other than final (an export or specifier macro: FMT_API,
  SPDLOG_INLINE, WINAPI). A head whose name such a macro makes, MACRO(x)(...) with MACRO of two or more characters,
  records a function named by the macro text (macro_name_text: ABSL_INTERNAL_C_SYMBOL(AbslFoo)) with macro_name
  True, which the naming check and the duplicate detection pass over and the length check measures. A parenthesized declarator name names the function: int (R::min)(), result_type(max)(). final
  and alignas(...) are never a name. An all-caps identifier with an argument list that starts a statement and is
  followed by ; or { (MOCK_METHOD(...);, an unknown macro with a body) records nothing; in a class, an all-caps
  identifier with or without an argument list followed by an access label (Q_OBJECT, Q_PROPERTY(...) before
  public:) ends there and leaves the label to the class; a bare all-caps identifier that starts a statement and is followed by a
  directive (ABSL_NAMESPACE_BEGIN before #ifdef) is a macro line of its own, so the first branch starts a new
  statement.
- A head is: a namespace (namespace a::b {, inline namespace, an anonymous namespace; an identifier with an argument
  list between the name and { is passed over: namespace std _GLIBCXX_VISIBILITY(default) {, __attribute__((...));
  namespace fs = std::x; is an alias, and namespace macros open no brace and are not read); extern "C" { (or "C++"),
  whose members carry linkage C, and extern "C" on one declaration; a type (class, struct, union, enum, enum class,
  enum struct, an optional export macro, the name, Outer::Inner or Box<int> for a specialization, optional final, an
  optional base list, then {; a forward declaration, an elaborated-type use and typedef struct Tag T; record no type;
  typedef struct T_ { ... } T_t; records the tag, or the typedef name without one; template <...> concept C = ...;
  records a concept); an alias (using Alias = T; records a typealias, typedef the last declarator's identifier, inside
  (*...) for a function-pointer typedef; using namespace x; and using X::y; are passed over); a function (the
  parameter list is the first ( at depth zero whose preceding token is a name candidate: an identifier, ~Name, an
  operator name from the fixed list, operator <type> for a conversion, or Q::N::name for an out-of-line member; the
  tail const, volatile, &, &&, noexcept, throw(...), override, final, -> T, requires ..., a constructor's initializer
  list; the body is the { that balances the signature; a function-try-block's catch blocks belong to it; = default, =
  delete, = 0 and ; end a declaration without a body; a head is a function only when each parameter starts with a
  type-like token, so Foo f(1, 2); records nothing); a test head (CPP_TEST_HEADS, or an all-caps name ending in _TEST,
  at a statement start whose balanced argument list is followed by {: a function of kind test named Suite.Name for a
  GoogleTest head with two identifier arguments, else by its first string-literal argument with the quotes stripped (a
  raw string's delimiters too, \" and \\ unescaped), else by its first argument, else by its head (TEST_CASE); its
  body, and every block inside it, is read for the section heads of CPP_SECTION_HEADS at statement starts, each
  recorded with kind section (its container the test), which is no function); a #define (a constant of kind macro); a
  constexpr or const variable at namespace scope or a static one in a class (kind constexpr or const, the first
  declarator's name, out_of_line for Cls::member_; a reference is none, nor a pointer to const unless the pointer
  itself is const: const char* const k), and each enumerator of an enum body (kind enumerator); a module unit (export
  module a.b; names the file's namespace when none is declared; import x; is passed over).
- Blocks: only namespace bodies, extern "C" bodies, class bodies, enum bodies and test bodies (with every block inside
  them, for sections) are read. Every other { met at declaration level is skipped to its balancing } with nothing
  recorded: function bodies (local classes and lambdas are never recorded), namespace-scope lambdas, braced
  initializers, requires expressions, statement expressions and the bodies of unknown macros.
- Suppressions: // NOLINT or /* NOLINT */ with no list, or with a parenthesized comma-separated list one of whose
  entries matches readability-identifier-naming by fnmatch (the name itself, readability-*, *), covers the
  declaration whose name is on its line; NOLINTNEXTLINE (same list rule) the declaration whose name is on the first
  non-blank code line after it; NOLINTBEGIN ... NOLINTEND (matched by equal lists, or both bare) every declaration
  between them, to the end of the file without an end. .clang-tidy is not read. The records' allowed carries the
  result.
- Symbol-level references are not recorded (include edges are file edges).

It imports only source_masking, so the checkers and the scanner can both use it.
"""

import functools
import re
from bisect import bisect_left, bisect_right
from typing import Dict, List, Optional, Tuple

from .source_masking import mask_source
from .cpp_records import (  # noqa: F401  (re-exported: moved to cpp_records)
    CppConstant, CppDirective, CppFunction, CppInclude, CppSymbols, CppType, Gates, _Token)
from .cpp_gates import (  # noqa: F401  (re-exported: moved to cpp_gates)
    _ATOM, _condition, _CONDITION_SPACE, cpp_gates_exclusive, _DEFINED, _facts, _GateFacts, GATES_TRUNCATED, _is_atom,
    _matches, _negation_of, _negations_exclusive, _normal, _PLATFORM_ATOMS, _platforms_exclusive, _SPACES, _split_top,
    _strip_outer, _WINDOWS_ATOMS)
from .cpp_declarators import (  # noqa: F401  (re-exported: moved to cpp_declarators)
    _angle_start, _code_lines, _declarator_is_constant, _ESCAPED, _glued, _join, _list_applies, _literal_text,
    _NAMING_CHECK, _NOLINT, _RAW_LITERAL, _suppressed_lines)
from .cpp_measure import (  # noqa: F401  (re-exported: moved to cpp_measure)
    _ALL_CAPS, blank_macro_words, _blank_spans, _closes_parameters, _decode, _encode, is_macro_call_name,
    later_head_name, _MACRO_CALL, _MACRO_LINE, macro_name_text, _MACRO_WORD, measured_functions, _NOT_PARAMETERS, _SAL,
    _TAIL_KEYWORD, _TAIL_RUN, _tail_runs, _WIN32_WORDS)
from .cpp_files import (  # noqa: F401  (re-exported: moved to cpp_files)
    _COMMENT_LEAD, CPP_ENTRY_POINTS, CPP_TEST_DIRS, CPP_TEST_INCLUDE_NAMES, CPP_TEST_INCLUDE_PREFIXES, _CPP_TEST_STEM,
    CPP_TEST_STEMS, CPP_UNTESTED_DIRS, CppPairs, _DUPLICATE_TYPE_KINDS, _GENERATED_ANY_CASE, GENERATED_ANY_CASE_LINES,
    _GENERATED_ANYWHERE, _GENERATED_AT_START, _GENERATED_CAPITALS, GENERATED_HEADER_LINES, GENERATED_NAME_SUFFIXES,
    GENERATED_NAMES, _GENERATED_TOOL_LINE, _head, _HEADER_SUFFIXES, includes_test_framework, is_cpp_test_file,
    is_cpp_test_path, is_cpp_untested_path, is_generated_cpp, _LINE_BREAK, _MOC_LINE, _parts, _SOURCE_ROOTS,
    _SOURCE_SUFFIXES, _starts_with_generated_marker, _stem, takes_part_in_duplicates, _UIC_LINE, _vendored)
from .cpp_walk_state import (  # noqa: F401  (re-exported: moved to cpp_walk_state)
    _child, _Frame, _PENDING, _Record, _TOKEN, _tokens)
from .cpp_walk_directives import (  # noqa: F401  (re-exported: moved to cpp_walk_directives)
    _CONTINUATION, _DIRECTIVE, _GUARD_CONDITION, _LINE_COMMENT, MAX_ELIF_NEGATIONS, MAX_IF_DEPTH,
    _negated, _read_directive)
from .cpp_walk_scan import (  # noqa: F401  (re-exported: moved to cpp_walk_scan)
    _argument_name, _count_arguments, _MAX_RUN, _parameters, _TYPE_LIKE_STARTS)
from .cpp_walk_types import (  # noqa: F401  (re-exported: moved to cpp_walk_types)
    _CLASS_KEYS, MAX_NESTING_DEPTH)
from .cpp_walk_functions import (  # noqa: F401  (re-exported: moved to cpp_walk_functions)
    _NOT_NAMES, _OPERATOR_TEXT, _OPERATORS, _SAL_NAME)
from .cpp_walk_heads import (  # noqa: F401  (re-exported: moved to cpp_walk_heads)
    CPP_SECTION_HEADS, CPP_TEST_HEADS, GOOGLETEST_HEADS, _MODIFIERS, _SPECIFIER_CALLS, _TEST_SUFFIX)
from .cpp_walk import _Walk  # noqa: F401  (re-exported: moved to cpp_walk)


# ---------- the entry ----------

def cpp_symbols(code: str, masked: Optional[str] = None) -> CppSymbols:
    """The types, functions, constants, includes, namespaces, NOLINT comments and directives of a C++ source (see
    the module docstring); pass masked (mask_source(code, "cpp")) to reuse one masking (the comments and directive
    spans are then read by a second masking of the source). The result is memoized by the code (item 28: the last
    CPP_SYMBOLS_MEMO results), so the checks of one file share one walk: callers read it and never change it"""
    code = "" if code is None else str(code)
    return _memoized_symbols(code)


CPP_SYMBOLS_MEMO = 4  # the number of results cpp_symbols and the pre-parse walk each keep (item 28)


@functools.lru_cache(maxsize=CPP_SYMBOLS_MEMO)
def _memoized_symbols(code: str) -> CppSymbols:
    walk, comments = _walked(code)
    return _symbols(walk, comments)


@functools.lru_cache(maxsize=CPP_SYMBOLS_MEMO)
def _memoized_test_spans(text: str) -> Tuple[Tuple[str, int, int, int], ...]:
    """The test and section head spans of the walk of text (rewrite_test_heads), memoized like cpp_symbols"""
    walk, _ = _walked(text)
    return tuple(walk.test_spans)


def clear_cpp_symbols_cache() -> None:
    """Forget the memoized walks of cpp_symbols and rewrite_test_heads"""
    _memoized_symbols.cache_clear()
    _memoized_test_spans.cache_clear()


def _walked(code: str) -> Tuple[_Walk, List[Tuple[int, int]]]:
    comments: List[Tuple[int, int]] = []
    spans: List[Tuple[int, int]] = []
    masked = mask_source(code, "cpp", comments, spans)
    source = code.replace("\r\n", "\n ") if False else code
    line_breaks = [m.start() for m in re.finditer("\n", masked)]
    directives = [_read_directive(source[start:end], bisect_left(line_breaks, start) + 1) for start, end in spans]
    walk = _Walk(code, masked, spans, directives)
    walk._seen_namespaces = set()
    walk.run()
    return walk, comments


def _covered(records, regions: List[Tuple[int, int]], starts: List[int]) -> set:
    """The lines of the records that a region of regions[:bisect_right(starts, line)] holds (first <= line <= last),
    found in one sweep over the records by line (finding 14-16: each record was tested against every region before
    it). The prefix a record's line selects grows with the line, so the regions enter once each: a region whose first
    line is still ahead waits in a heap, and the largest last line of those entered decides"""
    import heapq
    covered, waiting, entered, reach = set(), [], 0, -1
    for line in sorted({record.line for record in records}):
        for first, last in regions[entered:bisect_right(starts, line)]:
            heapq.heappush(waiting, (first, last))
        entered = max(entered, bisect_right(starts, line))
        while waiting and waiting[0][0] <= line:
            reach = max(reach, heapq.heappop(waiting)[1])
        if reach >= line:
            covered.add(line)
    return covered


def _symbols(walk: _Walk, comments: List[Tuple[int, int]]) -> CppSymbols:
    lines, regions, texts = _suppressed_lines(walk.code, walk.masked, comments, walk.line)
    starts = [start for start, _ in regions]
    covered = _covered(walk.records, regions, starts)
    types: List[CppType] = []
    functions: List[CppFunction] = []
    constants: List[CppConstant] = []
    for record in walk.records:
        allowed = record.line in lines or record.line in covered
        fields = record.fields
        if record.kind == "type":
            types.append(CppType(fields["name"], fields["qualified"], record.line, fields["kind"], fields["access"],
                                 fields["linkage"], fields["template"], fields["specialization"], fields["bases"],
                                 fields["container"], fields["nested"], fields["gates"], allowed))
        elif record.kind == "function":
            functions.append(CppFunction(fields["name"], fields["qualified"], record.line, fields["kind"],
                                         fields["container"], fields["out_of_line"], fields["has_body"],
                                         fields["parameters"], fields["linkage"], fields["access"],
                                         fields["template"], fields["specialization"], fields["override"],
                                         fields["attributes"], fields["macro"], fields["gates"], allowed,
                                         fields.get("macro_name", False)))
        else:
            constants.append(CppConstant(fields["name"], fields["kind"], fields["container"], fields["out_of_line"],
                                         record.line, fields["gates"], allowed))
    namespaces = list(walk.namespaces)
    if not namespaces and walk.module:
        namespaces = [walk.module]
    return CppSymbols(types, functions, constants, walk.includes, namespaces, texts, walk.directives, tuple(walk.cuts))


def cpp_constant_entry(constant: CppConstant) -> str:
    """How the constants field of a scan entry records a constant: Enum.Name for an enumerator (the enum's
    unqualified name), Class.Name for a class constant, the name for a macro or a namespace-scope constant"""
    if constant.kind in ("enumerator", "const", "constexpr") and constant.container:
        return f"{constant.container.rsplit('::', 1)[-1]}.{constant.name}"
    return constant.name


# ---------- the pre-parse rewrite of test heads (design 2.10; the other rewrite is in cpp_measure) ----------

_IDENTIFIER_AT = re.compile(r"\w*")


def rewrite_test_heads(source: bytes) -> bytes:
    """The source with each test head of the recognizer (a listed head at a statement start of the masked text whose
    balanced argument list is followed by {) keeping its identifier and parentheses and its arguments turned into
    spaces (line breaks kept), and each section head inside a test body turned into if(1 + spaces + ), so a grammar
    reads the test as one function whatever its arguments, the second and later heads on one line renamed by
    later_head_name (_T01) so each is measured on its own; each replaced character becomes as many spaces as its
    UTF-8 bytes, so every byte offset holds. Nothing in a comment, a string or a directive is touched (heads inside
    #if 0 or a #define are not read)"""
    text = _decode(source)
    test_spans = _memoized_test_spans(text)
    if not test_spans:
        return source
    out: List[str] = []
    last = 0
    line, counted = 1, 0
    heads_on_line: Dict[int, int] = {}
    for kind, head_start, opening, close in sorted(test_spans, key=lambda item: item[1]):
        if kind == "test":
            line += text.count("\n", counted, head_start)
            counted = head_start
            index = heads_on_line.get(line, 0)
            heads_on_line[line] = index + 1
            name = _IDENTIFIER_AT.match(text, head_start).group()
            renamed = later_head_name(name, index)
            if renamed != name:  # item 19: a later head on the line
                out.append(text[last:head_start])
                out.append(renamed)
                last = head_start + len(name)
            out.append(text[last:opening + 1])
            out.append(_blank_spans(text[opening + 1:close], [(0, close - opening - 1)]))
            last = close
        else:
            region = text[head_start:close]
            blanked = _blank_spans(region, [(0, len(region))])
            out.append(text[last:head_start])
            out.append("if(1" + blanked[4:])
            last = close
    out.append(text[last:])
    return _encode("".join(out))


