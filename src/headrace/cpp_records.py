"""The records of the C++ recognizer (cpp_symbols.py): the types, functions, constants, includes and directives it
returns, the gate type they carry, and the token its walk reads. Split out of cpp_symbols.py unchanged; cpp_symbols
re-exports every name."""

from typing import List, NamedTuple, Optional, Tuple


Gates = Tuple[Tuple[int, int, str], ...]


class CppType(NamedTuple):
    """A type: name (unqualified, without template arguments); qualified (the namespace path and enclosing types
    joined with ::, (anonymous) for an anonymous namespace segment); line of its name; kind (class, struct, union,
    enum, enum class, typealias, concept); access (the enclosing section's, "" at namespace scope); linkage (internal
    under an anonymous namespace, else external); template (the parameter count of the innermost template <...>,
    None for a non-template); specialization; bases (names as written without arguments); container (the enclosing
    type's qualified name or ""); nested (inside a type); gates; allowed"""
    name: str
    qualified: str
    line: int
    kind: str
    access: str
    linkage: str
    template: Optional[int]
    specialization: bool
    bases: Tuple[str, ...]
    container: str
    nested: bool
    gates: Gates
    allowed: bool


class CppFunction(NamedTuple):
    """A function: name (f, ~Widget, operator==, operator bool, Suite.Name); qualified; line (of the name; of the
    head for a test or section); kind (function, method, constructor, destructor, operator, conversion, test,
    section); container (the class's qualified name for a method, in-class or out-of-line; "" for a free function;
    the enclosing test for a section); out_of_line (the declarator is qualified); has_body; parameters (the count);
    linkage (C, internal, inline, external); access; template; specialization; override (override or final in the
    tail); attributes (the [[...]] names, the macro words before the head, and signals or slots for a method under
    such a label); macro (the test or section head's name or ""); gates; allowed; macro_name (True when a
    function-like macro makes the name, MACRO(x)(...): name is the macro text, macro_name_text)"""
    name: str
    qualified: str
    line: int
    kind: str
    container: str
    out_of_line: bool
    has_body: bool
    parameters: int
    linkage: str
    access: str
    template: Optional[int]
    specialization: bool
    override: bool
    attributes: Tuple[str, ...]
    macro: str
    gates: Gates
    allowed: bool
    macro_name: bool = False


class CppConstant(NamedTuple):
    """A constant: name; kind (macro, constexpr, const, enumerator); container (the enum's or class's qualified name,
    or ""); out_of_line (a definition with a qualified declarator); line; gates; allowed"""
    name: str
    kind: str
    container: str
    out_of_line: bool
    line: int
    gates: Gates
    allowed: bool


class CppInclude(NamedTuple):
    """An #include: path as the scan entry records it (local:app/widget.h, system:vector); written (the operand with
    its delimiters); kind (local or system); line; gates"""
    path: str
    written: str
    kind: str
    line: int
    gates: Gates


class CppDirective(NamedTuple):
    """A directive: name (include, define, if, ifdef, ifndef, elif, elifdef, elifndef, else, endif, or any other
    name); line; value (the include operand as written, the macro name, or the condition in its normal form);
    detail ("local" or "system" for an include, "object" or "function" for a define, "" otherwise)"""
    name: str
    line: int
    value: str
    detail: str


class CppSymbols(NamedTuple):
    """Everything the recognizer finds in one file, each list in source order; namespaces: the namespace paths
    opened (the module unit's name when no namespace is declared), each once; comments: (line, text) of the NOLINT
    comments; directives: the directive list; cuts: the records of where the walk reached a row of budgets.TABLE ("#if
    depth", "qualified segments"; line K16 Qt), each once, which the scan entry keeps (FileInfo.cuts)"""
    types: List[CppType]
    functions: List[CppFunction]
    constants: List[CppConstant]
    includes: List[CppInclude]
    namespaces: List[str]
    comments: List[Tuple[int, str]]
    directives: List[CppDirective]
    cuts: tuple = ()  # of result_notes.Cut: where the walk stopped short (budgets makes them), the file left out


class _Token(NamedTuple):
    kind: str   # id, num, str, chr, op, dir
    text: str
    start: int
    index: int  # the directive's index in the directive list for dir tokens, else -1
