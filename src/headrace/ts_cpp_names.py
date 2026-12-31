"""How the tree walk of the tree-sitter parser names a C++ function (ts_visit; moved out of it with no change of
behaviour by stream size-headroom, queue row SZ-1): the name node of a function_definition and its name as cpp_symbols
names the function."""
from .ts_languages import _CPP_WRAPPERS


def _cpp_name_node(node):
    """The node that names a C++ function_definition and gives its line: the innermost declarator, following the
    declarator field through pointer, reference, attributed and parenthesized declarators to the function_declarator
    and from there (through a parenthesized declarator: int (R::min)()) to its identifier, field_identifier,
    destructor_name, operator_name or template_function, through a qualified_identifier (A::B::f) to the name of its
    last part; for result_type(max)(), which the grammar reads as a function_declarator inside another, the type
    name that is its single parameter (_cpp_call_like_name), and for MACRO(x)(...) (_cpp_macro_call) the inner
    function_declarator itself, named by its text (cpp_symbols.macro_name_text); a conversion operator's
    operator_cast stands in place of a function_declarator (A::operator bool() const), and for a conversion with a
    specifier before it, which the grammar reads as a type ending in operator (_cpp_specifier_conversion), the
    conversion's type; None for anything else"""
    conversion = _cpp_specifier_conversion(node)
    if conversion is not None:
        return conversion
    declarator = node.child_by_field_name("declarator")
    while declarator is not None and declarator.type in _CPP_WRAPPERS:
        inner = declarator.child_by_field_name("declarator")
        if inner is None:  # the inner part of a reference_declarator is not a field
            inner = next((child for child in declarator.named_children if child.type.endswith("declarator")), None)
        declarator = inner
    if declarator is not None and declarator.type == "function_declarator":
        declarator = declarator.child_by_field_name("declarator")
        if declarator is not None and declarator.type == "function_declarator":
            if _cpp_macro_call(declarator):
                return declarator  # MACRO(x)(...): named by the macro text, as cpp_symbols names it (N2)
            return _cpp_call_like_name(declarator)
        while declarator is not None and declarator.type == "parenthesized_declarator":  # int (R::min)()
            declarator = next(iter(declarator.named_children), None)
    while declarator is not None and declarator.type == "qualified_identifier":
        declarator = declarator.child_by_field_name("name")
    if declarator is not None and declarator.type == "template_function":
        declarator = declarator.child_by_field_name("name")
    if declarator is None or declarator.type not in ("identifier", "field_identifier", "destructor_name",
                                                     "operator_name", "operator_cast"):
        return None
    return declarator


def _cpp_specifier_conversion(node):
    """Item 22: inline A::operator bool() const { ... } (any specifier before an out-of-line conversion) reads in
    tree-sitter-cpp as a function_definition whose type is the qualified_identifier A::operator and whose
    function_declarator is named by the conversion's type: that name node (bool, absl::Status), else None"""
    if node.type != "function_definition":
        return None
    kind = node.child_by_field_name("type")
    if kind is None or kind.type != "qualified_identifier":
        return None
    last = kind
    while last is not None and last.type == "qualified_identifier":
        last = last.child_by_field_name("name")
    if last is None or last.text != b"operator":
        return None
    declarator = node.child_by_field_name("declarator")
    if declarator is None or declarator.type != "function_declarator":
        return None
    return declarator.child_by_field_name("declarator")


def _cpp_macro_call(declarator) -> bool:
    """Whether a function_declarator inside another is a function-like macro that makes the outer one's name
    (ABSL_INTERNAL_C_SYMBOL(x)(...)): its own declarator is an identifier that cpp_symbols reads as such a macro"""
    from .cpp_symbols import is_macro_call_name
    inner = declarator.child_by_field_name("declarator")
    return inner is not None and inner.type == "identifier" and \
        is_macro_call_name(inner.text.decode("utf-8", "replace"))


def _cpp_call_like_name(declarator):
    """result_type(max)() const: the grammar reads T(name) as a function declarator named T whose single parameter is
    the type name; that name is the function's (the recognizer names it so), None for any other shape"""
    parameters = declarator.child_by_field_name("parameters")
    named = list(parameters.named_children) if parameters is not None else []
    if len(named) != 1 or named[0].type != "parameter_declaration" or len(named[0].named_children) != 1:
        return None
    name = named[0].child_by_field_name("type")
    return name if name is not None and name.type == "type_identifier" else None


def _cpp_name(node, source: bytes) -> str:
    """The name of a C++ function's name node (_cpp_name_node) as cpp_symbols names the function: a destructor with
    its ~, an operator as operator plus the operator with whitespace removed (operator==, operator()), with a space
    after operator when the operator is a word (operator new[]), a conversion as operator plus its type text up to
    the parameter list with whitespace collapsed (operator const char *), as for a conversion after a specifier
    (_cpp_specifier_conversion: operator bool), any other name as written"""
    text = source[node.start_byte:node.end_byte].decode("utf-8", "replace")
    if node.type == "destructor_name":
        return "".join(text.split())
    if node.type == "operator_name":
        symbol = "".join(text[len("operator"):].split())
        return ("operator " if symbol[:1].isalpha() else "operator") + symbol
    if node.type == "function_declarator":  # a macro call (_cpp_macro_call)
        from .cpp_symbols import macro_name_text
        return macro_name_text(text)
    parent = node.parent
    if parent is not None and parent.type == "function_declarator" and parent.parent is not None \
            and _cpp_specifier_conversion(parent.parent) == node:
        return "operator " + " ".join(text.split())
    if node.type == "operator_cast":
        declarator = node.child_by_field_name("declarator")
        while declarator is not None and declarator.type != "abstract_function_declarator":
            declarator = declarator.child_by_field_name("declarator")
        end = declarator.start_byte if declarator is not None else node.end_byte
        kind = source[node.start_byte:end].decode("utf-8", "replace")
        return "operator " + " ".join(kind[len("operator"):].split())
    return text.strip()
