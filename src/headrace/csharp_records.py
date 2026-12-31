"""
C# records - the records the C# recognizer (csharp_symbols) returns

CsharpFunction, CsharpType, CsharpConstant, CsharpUsing, CsharpNamespace and CsharpSymbols, each list of a file in
source order. Split out of csharp_syntax, which re-exports every name; it imports nothing from the package.
"""
from typing import List, NamedTuple, Optional, Tuple


class CsharpFunction(NamedTuple):
    """A function: name (~Name for a destructor, operator+ and the like for an operator); line of its name; kind
    (method, constructor, destructor, operator or local); container (the kind of the type that holds a member:
    class, struct, record, record struct, interface, extension; function for a local function inside a function;
    the enclosing type's kind for a local function without an enclosing function, or "" at the top level of a
    file) and owner (the type's name, or the enclosing function's name); namespace: the namespace it is declared in
    (empty for the global namespace); modifiers: the words written before the return type (the visibility, static,
    async, extern, partial, abstract, virtual, override, sealed, new, unsafe, readonly, required); attributes: the
    attributes written on it, each as written inside [...]; has_body: a { block or an expression body =>; test: a
    method a test attribute marks (TEST_ATTRIBUTES); allowed: a naming suppression or a [GeneratedCode] attribute
    on it or a type that holds it covers it (see the module docstring)"""
    name: str
    line: int
    kind: str
    container: str
    owner: str
    namespace: str
    modifiers: Tuple[str, ...]
    attributes: Tuple[str, ...]
    has_body: bool
    test: bool
    allowed: bool


class CsharpType(NamedTuple):
    """A type: name; line of its name; kind (class, struct, record, record struct, interface, enum or delegate);
    arity (the number of type parameters); modifiers (the words before the kind keyword); container ("" at namespace
    level, the kind of the type that holds a nested type) and owner (that type's name); namespace; attributes;
    allowed (as for CsharpFunction); members (an enum's member names in source order, both branches of an #if;
    empty for every other kind); holders (for a nested enum, the names of every type that holds it, outermost first,
    joined with .; empty for every other type)"""
    name: str
    line: int
    kind: str
    arity: int
    modifiers: Tuple[str, ...]
    container: str
    owner: str
    namespace: str
    attributes: Tuple[str, ...]
    allowed: bool
    members: Tuple[str, ...] = ()
    holders: str = ""


class CsharpConstant(NamedTuple):
    """A const field: name; line of its name; container (the kind of the type that declares it) and owner (its
    name); namespace; modifiers (the visibility, new); allowed"""
    name: str
    line: int
    container: str
    owner: str
    namespace: str
    modifiers: Tuple[str, ...]
    allowed: bool


class CsharpUsing(NamedTuple):
    """A using directive: path as the scan entry records it (A.B for using A.B;, static:A.B.C for using static,
    the target name for an alias, each with the prefix global: for a global using; empty for an alias whose target
    is no name, which the entry does not record); name (the target as written, global:: dropped, whitespace removed
    and the type arguments of an alias target dropped); kind (namespace, static or alias); line of the directive;
    namespace: the namespace the directive is in; alias: the name of using X = ...; (None otherwise); global_:
    whether it is a global using"""
    path: str
    name: str
    kind: str
    line: int
    namespace: str
    alias: Optional[str] = None
    global_: bool = False


class CsharpNamespace(NamedTuple):
    """A namespace declaration: name, line of namespace, braced (a namespace X { } block) or not (the file-scoped
    namespace X;)"""
    name: str
    line: int
    braced: bool


class CsharpSymbols(NamedTuple):
    """Everything the recognizer finds in one file, each list in source order; namespace is the file's namespace
    (the first namespace declared, empty when there is none)"""
    namespace: str
    namespaces: List[CsharpNamespace]
    functions: List[CsharpFunction]
    types: List[CsharpType]
    constants: List[CsharpConstant]
    usings: List[CsharpUsing]
