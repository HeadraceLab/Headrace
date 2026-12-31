"""The language tables of the tree-sitter parser: the parse result records, the rules and node types of each grammar,
the keys a function record keeps while the tree is walked, and the language names of tree-sitter and Headrace."""
import hashlib
import re
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Tuple
from dataclasses import dataclass, field

from .language_table import grammar_row


@dataclass
class TSNode:
    """Tree-sitter node"""
    type: str
    name: str
    line: int
    column: int
    end_line: int
    end_column: int
    children: List['TSNode'] = field(default_factory=list)


# The keys of the records' texts added first (the designer's letter 1 (b) of 2026-12-23): a chained call gains its own
# text under CALLEE and a spec of a Go block under SPEC (OWN_KEYS, by the record's list); the old key keeps main's value
# within two bounds, past them it holds the own text and the record carries OLD_PART, apart from CUT, the mark of the
# own text; CHAINED marks a chained call. OLD_SPAN is where the walk leaves the offsets of an old text
CALLEE, SPEC, CHAINED, CUT, OLD_PART, OLD_SPAN = "callee", "spec", "chained", "cut", "old_part", "old span"
OWN_KEYS = {"imports": SPEC, "calls": CALLEE}
# What a record added first leaves off the worker's answer, by its list: what this process works out again
_OFF_THE_WIRE = {"imports": ("statement", OLD_SPAN), "calls": ("function", CHAINED, OLD_PART, OLD_SPAN)}


def _on_the_wire(name: str, record: Dict) -> Dict:
    """The record as the worker's answer carries it: a record added first without what this process works out
    again (its old value, CHAINED, OLD_PART, its offsets); every other record as it is"""
    if OWN_KEYS[name] not in record:
        return record
    return {key: value for key, value in record.items() if key not in _OFF_THE_WIRE[name]}


@dataclass
class TSFileResult:
    """Tree-sitter parse result for one file"""
    path: str
    language: str
    functions: List[Dict] = field(default_factory=list)
    classes: List[Dict] = field(default_factory=list)
    imports: List[Dict] = field(default_factory=list)
    exports: List[Dict] = field(default_factory=list)
    calls: List[Dict] = field(default_factory=list)
    # Whether the syntax tree holds an error node (the grammar could not read some of the file)
    has_error: bool = False
    # Rust: the [first, last] lines of each macro invocation and macro_rules! definition, whose body the grammar keeps
    # as a token tree, so the functions written inside them have no record
    token_tree_lines: List[List[int]] = field(default_factory=list)
    # JavaScript/TypeScript: [name, line] of each function declaration without a body (a TypeScript overload
    # signature, declare function, the declarations of a .d.ts file, Flow's declare function as the TSX grammar reads
    # it), which have no length to measure and get no record
    bodiless_functions: List[List] = field(default_factory=list)
    # JavaScript/TypeScript: the [first line, last line, first column, end column] of each error and missing node of
    # the tree (columns in bytes, as tree-sitter gives them); a function the rules list and the grammar does not record
    # counts as unread only on such a line (rework RJ5), and on a line with several declarations only when the node
    # touches its own stretch of the line (ruling J3)
    error_lines: List[List[int]] = field(default_factory=list)
    # Go, Java, Kotlin, Rust, PHP, C++: the kinds of function the walk does not measure that the file holds (ts_kinds),
    # sorted; None for another language, and for an answer that does not carry them
    unmeasured_kinds: Optional[List[str]] = None
    # JavaScript, TypeScript, Java, Kotlin, C#, Swift, PHP, C++: the class walk's records (ts_class_walk), in the order
    # of the file; None for another language, and for an answer that does not carry them
    class_records: Optional[List[Dict]] = None
    # The places of the old texts of the records added first (ts_extract.fill_old_texts), as the worker's answer
    # carries them: one pair of numbers (start and end byte of the source) for each such record, in the order of the
    # records (the imports' specs, then the chained calls); empty for a result with none
    old_spans: List[int] = field(default_factory=list)

    def answer(self) -> Dict:
        """The fields the worker process sends for this result (ts_worker), which from_answer reads back; read by
        name, so an object with the fields of a result is answered as one is"""
        get = lambda name, empty=None: getattr(self, name, empty)  # noqa: E731
        # The records added first travel with nothing a reader can work out (the look's k8l3b-1): a chained call as
        # its line and its own text, a spec of a Go block as its module, line and own text; the places of their old
        # texts as one list of numbers for the file (old_spans), from which this process gives the old values, CHAINED
        # and OLD_PART back (ts_extract.fill_old_texts); a file with no such record carries no old_spans (main's answer)
        walked = [record[OLD_SPAN] for name in ("imports", "calls") for record in getattr(self, name)
                  if OLD_SPAN in record]
        spans = [number for pair in walked for number in pair] if walked else list(get("old_spans") or [])
        sent = {name: [_on_the_wire(name, record) for record in getattr(self, name)] for name in ("imports", "calls")}
        return {"path": self.path, "language": self.language, "functions": self.functions, "classes": self.classes,
                "imports": sent["imports"], "exports": self.exports, "calls": sent["calls"],
                "has_error": bool(get("has_error")), **({"old_spans": spans} if spans else {}),
                "token_tree_lines": list(get("token_tree_lines") or []),
                "bodiless_functions": list(get("bodiless_functions") or []), "error_lines": list(get("error_lines") or []),
                "unmeasured_kinds": get("unmeasured_kinds"), "class_records": get("class_records")}

    @classmethod
    def from_answer(cls, file_path: str, data: Dict) -> "TSFileResult":
        """The result of the worker's answer for a file: a field the answer does not carry is empty, and
        unmeasured_kinds and class_records are None (the answer says nothing of them)"""
        return cls(path=file_path, language=str(data.get("language") or ""), functions=list(data.get("functions") or []),
                   classes=list(data.get("classes") or []), imports=list(data.get("imports") or []),
                   exports=list(data.get("exports") or []), calls=list(data.get("calls") or []),
                   has_error=bool(data.get("has_error")), token_tree_lines=list(data.get("token_tree_lines") or []),
                   bodiless_functions=list(data.get("bodiless_functions") or []),
                   error_lines=list(data.get("error_lines") or []), unmeasured_kinds=data.get("unmeasured_kinds"),
                   class_records=data.get("class_records"), old_spans=list(data.get("old_spans") or []))


# Declaration node types in each language's tree-sitter grammar (per the official grammars); the values under imports
# are the names of the methods that extract the dependency strings
_TS_LANGUAGE_RULES = {
    # Rust: only the function lengths are read from tree-sitter (the scan and the checks take every symbol from the
    # regex rules of rust_symbols), so no dependency is extracted; fn declarations count at every level (a trait or
    # extern declaration without a body too, so that it is not taken for a function the grammar could not read), and
    # the token trees of macros are not walked (see token_tree_lines)
    "rust": {
        "functions": {"function_item", "function_signature_item"},
        "classes": {"struct_item", "enum_item", "trait_item", "union_item"},
        "imports": {},
        "token_trees": {"macro_invocation", "macro_definition"},
    },
    "go": {
        "functions": {"function_declaration", "method_declaration"},
        "classes": {"type_spec"},
        "imports": {"import_declaration": "_go_import"},
    },
    "java": {
        "functions": {"method_declaration", "constructor_declaration", "compact_constructor_declaration",
                      "annotation_type_element_declaration"},
        "classes": {"class_declaration", "interface_declaration", "enum_declaration", "record_declaration",
                    "annotation_type_declaration"},
        "imports": {"import_declaration": "_java_import"},
    },
    # Kotlin: only the function lengths are read from tree-sitter (the scan and the checks take every symbol from the
    # regex rules of jvm_symbols), so no dependency is extracted; fun declarations count at every level
    "kotlin": {
        "functions": {"function_declaration"},
        "classes": {"class_declaration", "object_declaration"},
        "imports": {},
    },
    # C#: only the function lengths are read from tree-sitter (the scan and the checks take every symbol from the
    # regex rules of csharp_symbols), so no dependency is extracted. Methods, constructors and destructors count at the
    # declaration level, local functions at any depth (anywhere: inside method, constructor, destructor and accessor
    # bodies, lambdas, and the top-level statements of a file); a declaration without a body (abstract, interface,
    # extern, partial) gets no record (bodiless), as csharp_symbols leaves it out of the functions to measure.
    # Operators, accessors and lambdas are no functions here. The members of a C# 14 extension(...) block are methods:
    # tree-sitter-c-sharp from version 0.24.0 reads the block as an extension_declaration (a container, ts_visit), and
    # older versions as a constructor named extension whose members are local functions
    "c_sharp": {
        "functions": {"method_declaration", "constructor_declaration", "destructor_declaration",
                      "local_function_statement"},
        "anywhere": {"local_function_statement"},
        "classes": {"class_declaration", "struct_declaration", "interface_declaration", "enum_declaration",
                    "record_declaration", "record_struct_declaration"},
        "imports": {},
        "bodiless": True,
    },
    # C++: only the function lengths are read from tree-sitter (the scan and the checks take every symbol from the
    # regex rules of cpp_symbols, includes included), so no dependency is extracted. Only function_definition nodes
    # count (R1), at the declaration level (_TS_CONTAINER_TYPES): a prototype in a declaration or a field_declaration
    # is never measured, and a definition without a body (= default, = delete, = 0) gets no record (bodiless, see
    # _has_body), as cpp_symbols leaves it out of the functions to measure. Lambdas and local classes count toward the
    # function that holds them (every C++ function is a leaf)
    "cpp": {
        "functions": {"function_definition"},
        "classes": {"class_specifier", "struct_specifier", "union_specifier", "enum_specifier"},
        "imports": {},
        "bodiless": True,
    },
    # PHP: only the function lengths are read from tree-sitter (the scan and the checks take every symbol from the
    # regex rules of php_symbols), so no dependency is extracted; a method without a body (abstract, or of an
    # interface) gets no record (bodiless), as php_symbols leaves it out of the functions to measure
    "php": {
        "functions": {"function_definition", "method_declaration"},
        "classes": {"class_declaration", "interface_declaration", "trait_declaration", "enum_declaration"},
        "imports": {},
        "bodiless": True,
    },
    # Swift: only the function lengths are read from tree-sitter (the scan and the checks take every symbol from the
    # regex rules of swift_symbols), so no dependency is extracted. Swift has no container rule, so funcs, inits,
    # deinits and subscripts count at any depth: local functions inside function bodies, closures and accessors, and
    # the members of types declared inside them, each measured on its own (every Swift function is a leaf). A
    # declaration without a body (a protocol requirement, a protocol subscript, a @_silgen_name declaration) gets no
    # record (bodiless, see _has_body), as swift_symbols leaves it out of the functions to measure. Closures and
    # accessors are no functions here
    "swift": {
        "functions": {"function_declaration", "init_declaration", "deinit_declaration", "subscript_declaration"},
        "classes": {"class_declaration", "protocol_declaration"},
        "imports": {},
        "bodiless": True,
    },
}


# "Declaration-level" containers for Java, C# and C++: only declarations inside these nodes (with every enclosing level
# a container) count as functions and classes; anonymous classes, local classes and local functions inside function
# bodies or field initializers do not count (consistent with the regex path), except the C# local functions, which
# count at any depth (the anywhere node types of _TS_LANGUAGE_RULES)
_TS_CONTAINER_TYPES = {
    "java": frozenset({
        "program", "class_declaration", "class_body", "interface_declaration", "interface_body",
        "enum_declaration", "enum_body", "enum_body_declarations", "enum_constant", "record_declaration",
        "annotation_type_declaration", "annotation_type_body",
    }),
    "c_sharp": frozenset({
        "compilation_unit", "namespace_declaration", "file_scoped_namespace_declaration", "declaration_list",
        "class_declaration", "struct_declaration", "interface_declaration", "record_declaration",
        "record_struct_declaration", "extension_declaration", "extension_body",
        "preproc_if", "preproc_elif", "preproc_else", "preproc_region",
    }),
    "cpp": frozenset({
        "translation_unit", "namespace_definition", "declaration_list", "template_declaration",
        "linkage_specification", "class_specifier", "struct_specifier", "union_specifier",
        "field_declaration_list", "preproc_if", "preproc_ifdef", "preproc_else", "preproc_elif",
        "preproc_elifdef",
        # A friend function defined in a class body (friend bool operator==(...) { ... }), which the recognizer
        # records as a function with a body
        "friend_declaration",
        # Type definitions inside struct P { ... } p; and typedef struct Foo { ... } Foo_t;
        "declaration", "type_definition", "field_declaration",
    }),
}

# JavaScript / TypeScript (and Python): nodes that carry their own name and count as functions. For JS/TS these are
# function declarations (including async), generator declarations (function*), and named function expressions used
# as values (module.exports = function name() {}); the node type of a function expression is function_expression in
# current grammars and function in older ones. Class methods (method_definition) are not measured, and an arrow
# function has no name of its own: both kinds of expression are recorded through the variable they are assigned to.
_NAMED_FUNCTION_NODES = frozenset({"function_definition", "function_declaration", "generator_function_declaration",
                                   "function_expression", "function", "generator_function"})
# const / let / var declarations, and the function values a declarator may hold
_JS_VARIABLE_DECLARATIONS = frozenset({"lexical_declaration", "variable_declaration"})
_JS_FUNCTION_VALUES = frozenset({"arrow_function", "function_expression", "function", "generator_function"})
# The key under which a Python, JS/TS or Kotlin function record keeps the byte span of its function node while the
# tree is walked; it is replaced by nested_functions before the result is returned
_SPAN = "_span"
# JavaScript/TypeScript function records: True when the function's node holds an error or missing node (absent
# otherwise) that is not local by TreeSitterParser._error_is_local; a length from the second, TSX parse of a
# JavaScript file is used only without it (rework RJ1, RJ7)
HAS_ERROR = "has_error"
# JavaScript/TypeScript function records: the column (in bytes) where the node whose first line is the record's line
# starts; a second-parse record stands for the same function as a first-parse record only when both start at the same
# line and column (rework RJ, ruling RJ-8)
START_COLUMN = "start_column"
# The key under which a Kotlin function record keeps the first line of its node (its first annotation) while the tree
# is walked: the lines a nested function covers in the function that holds it start there, as a nested Python
# function covers its decorators
_FIRST_LINE = "_first_line"
# The key under which a Kotlin function record keeps the span of the innermost object expression around it (None
# outside every one) while the tree is walked: a function counts the functions defined inside it up to the next
# object expression only
_SCOPE = "_scope"
# The tree-sitter name of a Headrace language where the two differ (see tree_sitter_language): the sets and tables of
# this module are keyed on the tree-sitter name, which TSFileResult.language carries
_TREE_SITTER_NAMES = {"csharp": "c_sharp"}
_HEADRACE_NAMES = {name: language for language, name in _TREE_SITTER_NAMES.items()}
# The grammars of JavaScript and TypeScript (the js family's: tests/conformance/languages.py holds it to the table),
# whose sources mask_js masks (_brace_pairs; which grammars' kinds ts_kinds_js reads is the grammar rows'
# kinds_by_js_reader, asked by ts_kinds.unmeasured_kinds). The facts of a grammar's reading that the walk and the
# unread count ask (which records a function gets, where it is measured from, which functions count as unread) are
# columns of the grammar rows of the table of languages (language_table.GrammarRow), keyed on the tree-sitter name
_JS_TS_LANGUAGES = frozenset({"javascript", "typescript", "tsx"})
# The node type of a function's body that opens with {, by language (see TreeSitterParser._error_is_local); a C#
# expression body (=>) is no block, so an error in one is never confined to one line. A Swift subscript's body is its
# computed_property child (_SWIFT_SUBSCRIPT_BODY), a Java constructor's its constructor_body (_JAVA_CONSTRUCTOR_BODY)
_FUNCTION_BODIES = {"go": "block", "java": "block",
                    "kotlin": "function_body", "rust": "block", "php": "compound_statement", "c_sharp": "block",
                    "swift": "function_body", "cpp": "compound_statement",
                    # JS/TS (rework RJ7): an arrow function with an expression body has none
                    "javascript": "statement_block", "typescript": "statement_block", "tsx": "statement_block"}
# A C++ function-try-block (A::A(int x) try : y(x) { } catch (...) { }) has no body field: its body is the
# compound_statement of this child
_CPP_TRY_BODY = "try_statement"
# The declarators a C++ function_definition's declarator field may wrap its function_declarator in
_CPP_WRAPPERS = frozenset({"pointer_declarator", "reference_declarator", "attributed_declarator",
                           "parenthesized_declarator"})
# The body of a Swift subscript_declaration (its accessors or its getter's statements in braces); a subscript under a
# protocol_body holds only accessor specifiers ({ get set }) and has no body
_SWIFT_SUBSCRIPT_BODY = "computed_property"
_JAVA_CONSTRUCTOR_BODY = "constructor_body"


class ClassRules(NamedTuple):
    """The class walk's table of one grammar (ts_class_walk; the design of methods per class, W1, tables 4.1 and 4.2):
    declarations (node type -> the keyword of its record; "" where the node says it, ts_class_walk._keyword), the
    node types of a body, the members counted once each (with or without a body), the nodes of a body whose children
    are the body's (preprocessor regions, template declarations, enum body declarations), the bodies of anonymous
    declarations ((the parent's type, the body's type) -> keyword), the C++ declarations counted once per function
    declarator (a prototype), and the node types whose declarations are ambient (TypeScript's declare)"""
    declarations: Dict[str, str]
    bodies: FrozenSet[str]
    members: FrozenSet[str]
    wrappers: FrozenSet[str] = frozenset()
    anonymous: Dict[Tuple[str, str], str] = {}
    prototypes: FrozenSet[str] = frozenset()
    ambient: FrozenSet[str] = frozenset()


_JS_CLASSES = ClassRules({"class_declaration": "class", "class": "class"}, frozenset({"class_body"}),
                         frozenset({"method_definition"}))
_TS_CLASSES = ClassRules({**_JS_CLASSES.declarations, "abstract_class_declaration": "class"}, _JS_CLASSES.bodies,
                         frozenset({"method_definition", "method_signature", "abstract_method_signature"}),
                         ambient=frozenset({"ambient_declaration"}))
_CPP_REGIONS = frozenset({"preproc_if", "preproc_ifdef", "preproc_else", "preproc_elif", "preproc_elifdef"})
# Not counted (T2), so absent: a TypeScript interface, an ambient class (and every class of a .d.ts file, ts_class_walk),
# a Swift protocol, a PHP interface, a Java annotation type, an enum of C# or C++, a C# delegate, a C++ forward
# declaration (no body)
CLASS_RULES: Dict[str, ClassRules] = {
    "javascript": _JS_CLASSES, "typescript": _TS_CLASSES, "tsx": _TS_CLASSES,
    "java": ClassRules({"class_declaration": "class", "interface_declaration": "interface", "enum_declaration": "enum",
                        "record_declaration": "record"}, frozenset({"class_body", "interface_body", "enum_body"}),
                       frozenset({"method_declaration", "constructor_declaration", "compact_constructor_declaration"}),
                       frozenset({"enum_body_declarations"}),
                       {("object_creation_expression", "class_body"): "anonymous class",
                        ("enum_constant", "class_body"): "enum constant"}),
    "kotlin": ClassRules({"class_declaration": "", "object_declaration": "object", "companion_object": "companion object"},
                         frozenset({"class_body", "enum_class_body"}),
                         frozenset({"function_declaration", "secondary_constructor"}), frozenset(),
                         {("object_literal", "class_body"): "anonymous object", ("enum_entry", "class_body"): "enum constant"}),
    "c_sharp": ClassRules({"class_declaration": "class", "struct_declaration": "struct", "interface_declaration": "interface",
                           "record_declaration": "", "record_struct_declaration": "record struct",
                           "extension_declaration": "extension"}, frozenset({"declaration_list", "extension_body"}),
                          frozenset({"method_declaration", "constructor_declaration", "destructor_declaration",
                                     "operator_declaration", "conversion_operator_declaration"}),
                          frozenset({"preproc_if", "preproc_elif", "preproc_else", "preproc_region"})),
    "swift": ClassRules({"class_declaration": ""}, frozenset({"class_body", "enum_class_body"}),
                        frozenset({"function_declaration", "init_declaration", "deinit_declaration",
                                   "subscript_declaration"})),
    "php": ClassRules({"class_declaration": "class", "trait_declaration": "trait", "enum_declaration": "enum",
                       "anonymous_class": "anonymous class"}, frozenset({"declaration_list", "enum_declaration_list"}),
                      frozenset({"method_declaration"})),
    "cpp": ClassRules({"class_specifier": "class", "struct_specifier": "struct", "union_specifier": "union"},
                      frozenset({"field_declaration_list"}), frozenset({"function_definition"}),
                      _CPP_REGIONS | {"template_declaration"}, prototypes=frozenset({"field_declaration", "declaration"})),
}


def borrowed_brace(node) -> bool:
    """Whether a node that encloses a Java function node holds a MISSING } of its own: tree-sitter-java then closed the
    function's body with an enclosing type's last brace, so the function runs past its end however local its error
    looks (a method that misses its closing brace; tail-5 item 7, the review of tail-4)"""
    holder = node.parent
    while holder is not None:
        if any(child.is_missing and child.type == "}" for child in holder.children):
            return True
        holder = holder.parent
    return False


# The attribute under which a Kotlin, Rust, PHP, C# or Swift parse result keeps the brace pairs of its masked source
# while the tree is walked (see TreeSitterParser._error_is_local)
_BRACES = "_braces"


def tree_sitter_language(language: str) -> str:
    """The tree-sitter name of a Headrace language, the name this module's rules are keyed on: c_sharp for csharp, the
    same name for every other language. The one place the two names are mapped"""
    return _TREE_SITTER_NAMES.get(language, language)


def counts_unread_functions(language: str) -> bool:
    """Whether the files of a Headrace language (csharp, not c_sharp) say how many of their functions tree-sitter could
    not read (UNREADABLE): the grammar row's unread_functions_counted (Go, Java, Kotlin, Rust, PHP, C#, Swift, C++,
    JavaScript and TypeScript); False for a name outside the grammars"""
    grammar = grammar_row(tree_sitter_language(language)) if language not in _HEADRACE_NAMES else None
    return grammar is not None and grammar.unread_functions_counted


def _brace_pairs(source: bytes, language: str) -> Tuple[List[int], Dict[int, int]]:
    """The character offset at which each line of a Kotlin, Rust, PHP, C# or Swift source starts, and for each { of its masked
    source that is closed, the offset of its } (one pass with a stack); language is the tree-sitter name, and the
    source is masked by the rules of its Headrace language (a JS/TS source by mask_js, rework RJ7)"""
    from .source_masking import mask_source
    if language in _JS_TS_LANGUAGES:
        from .checkers.js_source import mask_js
        masked = mask_js(source.decode("utf-8", "replace"))
    else:
        masked = mask_source(source.decode("utf-8", "replace"), _HEADRACE_NAMES.get(language, language))
    line_starts = [0] + [m.end() for m in re.finditer("\n", masked)]
    closing: Dict[int, int] = {}
    opened: List[int] = []
    for m in re.finditer("[{}]", masked):
        if m.group() == "{":
            opened.append(m.start())
        elif opened:
            closing[opened.pop()] = m.start()
    return line_starts, closing


def _brace_column(before: str, language: str) -> int:
    """The column, in the text the masking lexed, of a { that stands after before on its line (before is the text of
    the line up to the brace, as written): the length of before as the readers read it (masking_translation.readers_text;
    for Java its Unicode escapes are one character each), without the spaces that translation puts at the end of the
    line. Tree-sitter reads the source as written, _brace_pairs the masked text, so a column of the one is looked up
    in the other through this (the look at repair/rf2, HIGH-2); for a language that translates nothing it is
    len(before)"""
    from .masking_translation import readers_text
    return len(readers_text(before + "{", _HEADRACE_NAMES.get(language, language)).rstrip(" ")) - 1


# The distributions of the tree-sitter extra (pyproject.toml): tree-sitter and its grammar packages
TREE_SITTER_PACKAGES = ("tree-sitter", "tree-sitter-javascript", "tree-sitter-typescript", "tree-sitter-rust",
                        "tree-sitter-go", "tree-sitter-java", "tree-sitter-kotlin", "tree-sitter-cpp",
                        "tree-sitter-c-sharp", "tree-sitter-php", "tree-sitter-swift")
_versions_token: Optional[str] = None


def package_version(name: str) -> str:
    """The installed version of a distribution from its metadata (nothing is imported): "absent" when it is not
    installed, "unknown" when the lookup returns no version or raises (a damaged installation); never raises"""
    try:
        from importlib import metadata  # here, not at the top: its import costs about 17 ms, paid only with tree-sitter
    except Exception:
        return "unknown"
    try:
        version = metadata.version(name)
    except metadata.PackageNotFoundError:
        return "absent"
    except Exception:
        return "unknown"
    return version if isinstance(version, str) and version else "unknown"


def grammar_versions_token() -> str:
    """A short token of the installed versions of TREE_SITTER_PACKAGES, looked up once per process: the scan caches
    carry it, so an upgraded, downgraded, added or removed grammar retires the entries it parsed"""
    global _versions_token
    if _versions_token is None:
        versions = ",".join(f"{name}={package_version(name)}" for name in TREE_SITTER_PACKAGES)
        _versions_token = hashlib.sha256(versions.encode("utf-8")).hexdigest()[:12]
    return _versions_token
