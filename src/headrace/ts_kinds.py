"""
Tree-sitter kinds - the kinds of function that function length does not measure, read from the syntax tree of the
parse that measures a file (queue row KN-1; the lead's ruling of 2026-12-04: for Go, Java, Kotlin, Rust, PHP and C++ the
engine that measures says what it leaves out; Swift's and C#'s kinds the same way since the review's H2 and H3)

A kind is a node of a function body that no measured function holds: one walk over the tree that does not enter a
measured function (its lines are measured with it) and asks each node it reaches the predicate of its language. The
measured functions are those the walk of ts_visit records: the function node types of the language's rules, for Java
and C++ only at the declaration level (inside the container node types), anywhere for the others; a Rust macro's
token tree holds no record. A node with a syntax error under it, or under an error node, is not read: an error
recovery may give a node the grammar would not; a Swift or C# tree with an error anywhere names no kind, only
UNREAD_TREE, of which the file's note speaks (the grammar may read a function's body as statements of the file). The
forms of valid Swift the grammar reads wrongly without an error are the rows of SWIFT_MISREADINGS. Every kind is a key
of language_checks.UNMEASURED_SHAPES. JavaScript's and TypeScript's twelve are read by ts_kinds_js (a tree with an error
or a form of its JS_MISREADINGS names none, only UNREAD_TREE), from the parse the class walk's report asks for.

A file whose rules recognize no function is parsed for its kinds only when its text may hold one (MAY_HOLD: a
superset; tests/test_ts_kinds.py holds it over every sample and every kind of the kinds table, and a scan of every
file of the reference copies found 0 misses, review L2: the script is kept with the stream's report, outside the
repository); a parse that
measures a file leaves its kinds here (remember_kinds), so the note costs no second parse.
"""
import re
from collections import OrderedDict
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

from .language_table import grammar_row
from .ts_kinds_js import JS_MISREADINGS, js_kinds, may_hold as _js_may_hold
from .ts_languages import _TS_CONTAINER_TYPES, _TS_LANGUAGE_RULES

# Headrace's language -> tree-sitter's language and the extension of a file it parses
TREE_LANGUAGES = {"go": ("go", ".go"), "java": ("java", ".java"), "kotlin": ("kotlin", ".kt"), "rust": ("rust", ".rs"),
                  "php": ("php", ".php"), "cpp": ("cpp", ".cpp"), "swift": ("swift", ".swift"),
                  "csharp": ("c_sharp", ".cs")}
_HEADRACE = {tree: language for language, (tree, _) in TREE_LANGUAGES.items()}


def _go(node, ancestors: Tuple[str, ...]) -> Optional[str]:
    if node.type != "func_literal":
        return None
    if "composite_literal" in ancestors:
        return "function literal in a composite literal at package level"
    return "function literal at package level"


_JAVA_BODIES = frozenset({"class_body", "enum_body_declarations"})
_JAVA_FIELDS = frozenset({"field_declaration", "constant_declaration"})


def _java(node, ancestors: Tuple[str, ...]) -> Optional[str]:
    kind = node.type
    if kind == "static_initializer":
        return "static initializer"
    if kind == "block" and ancestors[-1:] and ancestors[-1] in _JAVA_BODIES:
        return "instance initializer"
    if not _JAVA_FIELDS & set(ancestors):
        return None
    if kind == "lambda_expression":
        return "lambda in a field initialiser"
    if kind == "method_declaration" and "object_creation_expression" in ancestors and node.child_by_field_name("body"):
        return "method of an anonymous class in a field initialiser"
    return None


def _kotlin(node, ancestors: Tuple[str, ...]) -> Optional[str]:
    kind = node.type
    if kind == "secondary_constructor" and any(child.type == "block" for child in node.children):
        return "secondary constructor"
    if kind == "anonymous_initializer":
        return "init block"
    if kind in ("getter", "setter") and any(child.type == "function_body" for child in node.children):
        return "property getter" if kind == "getter" else "property setter"
    if kind == "anonymous_function" and "property_declaration" in ancestors:
        return "anonymous function in a property"
    if kind == "lambda_literal" and ancestors[-1:] == ("property_declaration",):
        return "lambda at top level" if ancestors[-2:-1] == ("source_file",) else "lambda stored in a property"
    return None


def _rust(node, ancestors: Tuple[str, ...]) -> Optional[str]:
    kind = node.type
    if kind == "closure_expression":
        if "static_item" in ancestors:
            return "closure in a static initialiser"
        if "const_item" in ancestors:
            return "closure in a const"
        return None
    if kind == "token_tree" and "macro_invocation" in ancestors and _token_tree_holds_a_function(node):
        return "function in a macro invocation"
    return None


def _token_tree_holds_a_function(node) -> bool:
    """Whether a token tree holds fn <name> followed, before the next ; or fn, by a braced token tree (a body)"""
    children = node.children
    for index, child in enumerate(children[:-1]):
        if child.type == "fn" and children[index + 1].type == "identifier":
            for later in children[index + 2:]:
                if later.type in (";", "fn"):
                    break
                if later.type == "token_tree" and later.children and later.children[0].type == "{":
                    return True
    return False


def _php(node, ancestors: Tuple[str, ...]) -> Optional[str]:
    kind = node.type
    if kind == "arrow_function":
        return "arrow function at file level"
    if kind in ("anonymous_function", "anonymous_function_creation_expression"):
        return "closure passed to a call at file level" if "arguments" in ancestors else "closure at file level"
    return None


# The statements of a function body: a lambda under one at the declaration level lies in code the grammar read outside
# the function that holds it (a test head such as TEST_CASE("x") { ... }, which the rules measure, read as a call and
# a block), never in a namespace's own code
_CPP_BODY_STATEMENTS = frozenset({"compound_statement", "if_statement", "for_statement", "for_range_loop",
                                  "while_statement", "do_statement", "switch_statement", "try_statement"})


def _cpp(node, ancestors: Tuple[str, ...]) -> Optional[str]:
    if node.type != "lambda_expression" or _CPP_BODY_STATEMENTS & set(ancestors):
        return None
    if "field_declaration" in ancestors and "field_declaration_list" in ancestors:
        return "lambda in a default member initialiser"
    return "lambda at namespace level"


# Swift (the review of kinds-named, H2): where no function, closure or computed property holds the node; a type's body
_SWIFT_HOLDERS = frozenset({"function_body", "lambda_literal", "computed_property"})
_SWIFT_TYPE_BODIES = frozenset({"class_body", "enum_class_body", "protocol_body"})
# A child of the file that is no statement: a declaration (its type ends in _declaration), a comment, a directive, a
# diagnostic (#error, #warning) or a freestanding macro (#Preview { }), which declares
_SWIFT_NO_STATEMENT = frozenset({"comment", "multiline_comment", "directive", "shebang_line", "diagnostic",
                                 "macro_invocation"})


def _swift_statement(kind: str) -> bool:
    return not kind.endswith("_declaration") and kind not in _SWIFT_NO_STATEMENT


def _a_directive(node) -> bool:
    """A node whose text starts with # (an #if whose condition the grammar could not read, read as a call)"""
    return (node.text or b"").lstrip().startswith(b"#")


def _a_defer(node) -> bool:
    """A call whose callee is the word defer (a defer block read as a call with a trailing closure); a call of a name
    that only starts with defer (deferred { }) is a call (review F4)"""
    return node.type == "call_expression" and re.match(rb"defer(?![A-Za-z0-9_])", node.text or b"") is not None


# An operator followed by a blank at the start of a statement: Swift reads it as infix, so the line continues the one
# before (a prefix operator is written without a blank after it)
_INFIX_START = re.compile(rb"[-+*/%<>=!&|^~?.]+[ \t\r\n]")


def _continues_the_line_before(node) -> bool:
    """A statement of the file that starts with an infix operator: the rest of the declaration on the line before"""
    return node.prev_named_sibling is not None and _INFIX_START.match(node.text or b"") is not None


class Misreading(NamedTuple):
    """A form of valid Swift that tree-sitter-swift (0.7.4) reads wrongly while it marks no error in the tree: what the
    grammar gives, what the reader does about it (applies: whether a node is the misread node), and its samples with
    the kinds the reader names and those the grammar's reading alone would name (tests/test_ts_kinds.py runs both;
    docs/GUIDE.md names every row)"""
    form: str
    grammar: str
    reader: str
    at: str  # STATEMENT: a child of the file; CALL: the call that holds a closure passed to it
    applies: Callable
    samples: Tuple[str, ...]
    named: Tuple[str, ...]
    grammar_names: Tuple[str, ...]


STATEMENT, CALL = "statement", "call"
SWIFT_MISREADINGS: Tuple[Misreading, ...] = (
    Misreading("an `#if` whose condition the grammar cannot read, such as `_runtime(_ObjC)`",
               "a call at file level", "a node whose text starts with # is no statement", STATEMENT, _a_directive,
               ("#if _runtime(_ObjC)\nimport Foundation\n#endif\nlet x = 1\n",), (), ("top-level code",)),
    Misreading("a `defer` block", "a call with a trailing closure",
               "the block of a call whose callee is the word defer is no closure", CALL, _a_defer,
               ("defer {\n    print(1)\n}\nprint(2)\n",), ("top-level code",),
               ("closure passed to a call at file level", "top-level code")),
    Misreading("a range operator (`..<`, `...`) at the start of a line that continues a declaration",
               "a statement of its own", "a statement of the file that starts with an infix operator is no statement",
               STATEMENT, _continues_the_line_before,
               ("let window = lower\n    ..< upper\n", "var window = lower\n    ... upper\n"), (),
               ("top-level code",)),
)


def _misread(node, at: str) -> bool:
    return any(row.at == at and row.applies(node) for row in SWIFT_MISREADINGS)


def _swift(node, ancestors: Tuple[str, ...]) -> Optional[str]:
    kind = node.type
    if len(ancestors) == 1 and _swift_statement(kind):
        return None if _misread(node, STATEMENT) else "top-level code"
    if kind in ("willset_clause", "didset_clause") and not _SWIFT_HOLDERS & set(ancestors):
        return "property observer"
    if kind != "lambda_literal" or _SWIFT_HOLDERS & set(ancestors):
        return None
    if len(ancestors) > 1 and _swift_statement(ancestors[1]) and "call_suffix" in ancestors:
        holder = node.parent.parent if node.parent is not None else None
        return None if holder is not None and _misread(holder, CALL) else "closure passed to a call at file level"
    called = ancestors[-1:] == ("call_expression",) and node.parent is not None and node.parent.children[0] == node
    holder = ancestors[:-1] if called else ancestors
    if holder[-1:] != ("property_declaration",) or len(holder) < 2:
        return None
    if holder[-2] == "source_file":
        return "closure at file level"
    if holder[-2] in _SWIFT_TYPE_BODIES:
        return "closure called to initialise a property" if called else "closure stored in a property"
    return None


# C# (the review of kinds-named, H3): where no method, accessor, operator, local function or expression body holds the
# node; a field-like event's initialiser is a field's (review L1)
_CS_HOLDERS = frozenset({"method_declaration", "constructor_declaration", "destructor_declaration", "operator_declaration",
                         "conversion_operator_declaration", "accessor_declaration", "local_function_statement",
                         "arrow_expression_clause"})
_CS_FIELDS = frozenset({"field_declaration", "event_field_declaration"})


def _csharp(node, ancestors: Tuple[str, ...]) -> Optional[str]:
    kind = node.type
    if kind == "global_statement":
        return None if any(child.type == "local_function_statement" for child in node.named_children) \
            else "top-level statements"
    if kind not in ("lambda_expression", "anonymous_method_expression") or _CS_HOLDERS & set(ancestors):
        return None
    if _CS_FIELDS & set(ancestors):
        return "lambda in a field initialiser" if kind == "lambda_expression" else \
            "anonymous method in a field initialiser"
    if kind != "lambda_expression":
        return None
    if "property_declaration" in ancestors:
        return "lambda in a property initialiser"
    if "global_statement" in ancestors:
        return "lambda in top-level statements"
    return None


_KINDS: Dict[str, Callable] = {"go": _go, "java": _java, "kotlin": _kotlin, "rust": _rust, "php": _php, "cpp": _cpp,
                               "swift": _swift, "csharp": _csharp}
UNREAD_TREE = "a tree with an error"
# The node types of a measured function no kind lies in, beyond the rules' functions: none
_NOT_ENTERED = {"rust": frozenset({"macro_definition"})}


def _in_a_macro(source: bytes, node, tree_language: str) -> bool:
    """Whether a C++ node starts on a line continued by a backslash: the body of a #define the grammar could not read
    as one, which is no code of the namespace"""
    if tree_language != "cpp" or not source:
        return False
    end = source.find(b"\n", node.start_byte)
    return source[node.start_byte:len(source) if end < 0 else end].rstrip(b" \t\r").endswith(b"\\")


def unmeasured_kinds(root, tree_language: str, source: bytes = b"") -> Optional[List[str]]:
    """The kinds the tree holds outside every measured function, sorted; None for a language without kinds here;
    [UNREAD_TREE] for a Swift, C#, JavaScript or TypeScript tree with an error (or a JS/TS form the grammars misread,
    ts_kinds_js.JS_MISREADINGS) (source: the parsed bytes, which a C++ node's line is read
    from)"""
    grammar = grammar_row(tree_language)  # None for a grammar without a row: no such fact, as main's literals answered
    if grammar is not None and grammar.kinds_by_js_reader:  # the grammars whose kinds the JS/TS reader reads
        # ts_kinds_js: None for a tree with an error or a row of JS_MISREADINGS
        kinds = js_kinds(root, JS_MISREADINGS)
        return [UNREAD_TREE] if kinds is None else kinds
    found_by = _KINDS.get(_HEADRACE.get(tree_language, ""))
    if found_by is None:
        return None
    # Swift and C#, whose kinds include statements of the file (the grammar rows' errored_tree_names_no_kind): a tree
    # with an error anywhere names none (the grammar can read a function's body that it could not read as one as
    # statements of the file: swift-composable-architecture), only UNREAD_TREE, of which the file's note says that its
    # kinds are not named (the lead's ruling 2 of round 3)
    if grammar is not None and grammar.errored_tree_names_no_kind and root.has_error:
        return [UNREAD_TREE]  # the grammar may have read a function's body as statements of the file
    functions = _TS_LANGUAGE_RULES[tree_language]["functions"]
    anywhere = _TS_LANGUAGE_RULES[tree_language].get("anywhere", frozenset())
    containers = _TS_CONTAINER_TYPES.get(tree_language)
    skipped = _NOT_ENTERED.get(tree_language, frozenset())
    found = set()
    pending = [(root, (), True)]
    while pending:
        node, ancestors, declarative = pending.pop()
        if node.type == "ERROR" or node.type in skipped:
            continue
        if node.type in functions and (declarative or containers is None or node.type in anywhere):
            continue  # a measured function: what it holds counts toward it
        kind = None if node.has_error else found_by(node, ancestors)
        if kind is not None and not _in_a_macro(source, node, tree_language):
            found.add(kind)
        inner = containers is None or (declarative and node.type in containers)
        ancestors = ancestors + (node.type,)
        pending.extend((child, ancestors, inner) for child in node.children if child.is_named)
    return sorted(found)


# ---------- the files the parse is asked for, and the parses already made ----------

# Headrace's language -> a test on the file's text without which none of its kinds can occur (a superset: it may let a
# file through that holds none, never stop one that holds one)
MAY_HOLD: Dict[str, Callable[[str], bool]] = {
    "go": re.compile(r"\bfunc\b").search,
    "java": re.compile(r"->|\{[\s\S]*\{").search,
    "kotlin": re.compile(r"\b(?:init|constructor|get|set|fun)\b|\{").search,
    "rust": re.compile(r"\||\bfn\b").search,
    "php": re.compile(r"\b(?:function|fn)\b", re.IGNORECASE).search,
    "cpp": re.compile(r"\]").search,
    # Swift's top-level code and C#'s top-level statements can be any statement: every file may hold one
    "swift": lambda text: True,
    "csharp": lambda text: True,
    # JavaScript and TypeScript (js-kinds): an arrow, function or class, or a ) followed by a { (an object's method)
    "javascript": _js_may_hold,
    "typescript": _js_may_hold,
}
_RECENT: "OrderedDict[Tuple[str, str], Optional[Tuple[str, ...]]]" = OrderedDict()
_RECENT_SIZE = 32


def remember_kinds(tree_language: str, content: str, kinds: Optional[List[str]]) -> None:
    """Keep the kinds of a parse of content (the last few parses), so the note of a measured file costs no parse"""
    if tree_language not in _HEADRACE:
        return
    _RECENT[(tree_language, content)] = None if kinds is None else tuple(kinds)
    _RECENT.move_to_end((tree_language, content))
    while len(_RECENT) > _RECENT_SIZE:
        _RECENT.popitem(last=False)


def remembered_kinds(tree_language: str, content: str):
    """The kinds a parse of content left (remember_kinds): a tuple, None for an answer without them, or NOT_PARSED"""
    return _RECENT.get((tree_language, content), NOT_PARSED)


NOT_PARSED = object()
