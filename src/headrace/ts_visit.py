"""The tree walk of the tree-sitter parser (a mixin of TreeSitterParser): the visit of each node, the function records
with their lengths and nesting, the local error rule; the C++ names come from ts_cpp_names."""
import bisect
from typing import Dict, List, Optional, Tuple

from .ts_languages import (_brace_column, _brace_pairs, _BRACES, _CPP_TRY_BODY, _FIRST_LINE, _FUNCTION_BODIES, HAS_ERROR,
                           _JAVA_CONSTRUCTOR_BODY, borrowed_brace,
                           _JS_VARIABLE_DECLARATIONS, _NAMED_FUNCTION_NODES, _SCOPE, _SPAN,
                           _SWIFT_SUBSCRIPT_BODY, _TS_CONTAINER_TYPES as _CONTAINER_TYPES,
                           _TS_LANGUAGE_RULES, TSFileResult)
from .language_table import grammar_row, read_by_ast
from .ts_cpp_names import _cpp_name, _cpp_name_node
from .ts_extract import own_text_record
from .ts_languages import SPEC
from .ts_nesting import NESTING_TABLES, OUTSIDE, nesting_enter, share_depths


# The declaration-level containers (ts_languages), bound here by assignment so that _walk_tree's method call on
# the table keeps its bytecode (Python 3.12 compiles a method call on a name bound by an import in another form)
_TS_CONTAINER_TYPES = _CONTAINER_TYPES

# Container recovery (C++, Java): a node that holds an error (an ERROR node, or a node with one below it) passes the
# declaration level to its children whatever its ancestors hold, so a function_definition that itself holds no error
# is measured below an ERROR node or below a class the grammar's error recovery read as the type of a
# function_definition; only the functions that hold the error, or that it swallows, stay unread. A function body
# (compound_statement; Java's block) never does: what is defined inside it counts toward its
# holder, as without an error. Java's: an unterminated string wraps the class in an ERROR node (tail-5 item 7)
_TS_RECOVERY_STOPS = {
    "cpp": frozenset({"compound_statement"}),
    "java": frozenset({"block"}),
}

# The keyword a Swift deinit_declaration and subscript_declaration are named after (neither has a name field that
# holds its name: a subscript's name field is its return type)
_SWIFT_KEYWORD_NAMES = {"deinit_declaration": "deinit", "subscript_declaration": "subscript"}


def _count_nested_functions(functions: List[Dict]) -> None:
    """Python, JS/TS and Kotlin function records: replace the byte span kept while walking with nested_functions, the
    number of named functions defined inside the function at any depth (counted as function nodes, so a const holding
    a named function expression is one function), and own_lines, its length minus the lines its nested functions
    cover (each line counted once, a Kotlin function's annotations included; a leaf's own lines are its length).
    Records of other languages carry no span and are left as they are."""
    spanned = [(record, record.pop(_SPAN), record.pop(_FIRST_LINE, record["line"]), record.pop(_SCOPE, None))
               for record in functions if _SPAN in record]
    if not spanned:
        return
    from .checkers.size import nested_span_details
    # Kotlin: the functions of each object expression (and those outside every one) are counted among themselves,
    # so the members of an object expression are not nested in the function that holds it
    scopes: Dict[Optional[Tuple[int, int]], List] = {}
    for item in spanned:
        scopes.setdefault(item[3], []).append(item)
    for members in scopes.values():
        details = nested_span_details((span, (first, record.get("end_line", record["line"])))
                                      for record, span, first, _ in members)
        for record, span, _, _ in members:
            nested, covered = details[span]
            record["nested_functions"] = nested
            record["own_lines"] = max(int(record.get("length") or 0) - covered, 0)


_GENERATOR_SIGNATURE = ("function", "*", "identifier")
_SIGNATURE_TAILS = (("formal_parameters",), ("formal_parameters", "type_annotation"),
                    ("type_parameters", "formal_parameters"), ("type_parameters", "formal_parameters", "type_annotation"))
# What may follow a signature that ends without its ; (TypeScript ends the statement there: a line break before the next
# token, the } of the block around it, or the end of the file)
_SIGNATURE_ENDS = (";", "empty_statement", "}")
# Where a signature stands as a statement: at the top or in a block (a namespace, `declare module`); in an
# expression_statement as the first node or after the word `export`, `async` or `declare` (where the grammar puts the
# error node of such a signature); in an export_statement after `default` (with `async` between). Elsewhere (an
# element, an argument, a JSX expression, a label's body, the value of `export =`, the operand of `new`) a bodiless
# generator is a function expression without a body
_SIGNATURE_BLOCKS = ("program", "statement_block")
_SIGNATURE_WORDS = (b"export", b"async", b"declare")


def _stands_as_statement(node) -> bool:
    """Whether the error node stands where a statement stands (see _SIGNATURE_BLOCKS and _SIGNATURE_WORDS)"""
    parent, before = node.parent, node.prev_sibling
    if parent is None or parent.type in _SIGNATURE_BLOCKS:
        return True
    if parent.type == "expression_statement":
        return before is None or (before.type == "identifier" and before.text in _SIGNATURE_WORDS)
    if parent.type == "export_statement":
        if before is not None and before.type == "identifier" and before.text == b"async":
            before = before.prev_sibling
        return before is not None and before.type == "default"
    return False


def _generator_signature_name(node):
    """The name node of a generator overload signature the grammar read as an error node standing as a statement
    (function, *, the name, the type parameters if any, the parameters, an optional return type, none holding an error,
    and nothing else), followed by its ; or, where TypeScript inserts the ;, by a line break, the } of the block or the
    end of the file; or None"""
    children = node.children
    kinds = tuple(child.type for child in children)
    if kinds[:3] != _GENERATOR_SIGNATURE or kinds[3:] not in _SIGNATURE_TAILS:
        return None
    if any(part.has_error for part in children):
        return None
    if not _stands_as_statement(node):
        return None
    after = getattr(node, "next_sibling", None)
    if after is None or after.type in _SIGNATURE_ENDS or after.start_point[0] > node.end_point[0]:
        return children[2]
    return None


# The error nodes the readers read as a form of valid code, each a function that gives the form's name node or None:
# the walk records such a node as the declaration it is, and a tree whose every error node is one of them is read as a
# tree without an error (holds_unread_error, the one place that decides it)
ERROR_FORMS = (_generator_signature_name,)


def error_form(node):
    """The name node of the form of ERROR_FORMS the error node is, or None"""
    return next((name for name in (form(node) for form in ERROR_FORMS) if name is not None), None)


def holds_unread_error(root) -> bool:
    """Whether the tree holds a missing node or an error node that is no form of ERROR_FORMS (a tree whose every error
    node is such a form is read as one without an error: its kinds are named, as main's reader measures it, RJ3)"""
    if not root.has_error:
        return False
    pending = [root]
    while pending:
        node = pending.pop()
        if node.is_missing or (node.type == "ERROR" and error_form(node) is None):
            return True
        if node.type != "ERROR":
            pending.extend(child for child in node.children if child.has_error or child.is_missing)
    return False


class _TreeSitterVisit:
    """The tree walk of TreeSitterParser: node visits, function records, nesting and the local error rule"""

    def _walk_tree(self, root, result: TSFileResult, source: bytes, nesting: bool = False):
        """Pre-order walk of the AST (iterative, so deep syntax trees are not bound by the recursion depth).

        For Java, C# and C++, only functions and classes at the declaration level (inside containers such as
        namespaces, class bodies and templates) are collected, not those inside function bodies or field initializers
        (anonymous classes, local classes, local functions), consistent with the regex path, apart from the node types
        a language's rules read anywhere (C# local functions); other languages collect everything. Calls and require are not subject to this restriction.
        With nesting, each function record gains its nesting depth (ts_nesting); without, nothing of it is computed.
        """
        containers = _TS_CONTAINER_TYPES.get(result.language)
        # C++ container recovery: the node types an errored node passes the declaration level through, except these
        recovers = _TS_RECOVERY_STOPS.get(result.language)
        # Kotlin (the grammar rows' declared_functions_nest): the innermost object expression around each node (its
        # byte span; None outside every one), so that the members of an object expression are not nested functions of
        # the function that holds it; JS/TS (unread_counted_by_error_lines): the tree's error lines, for the unread
        # count (RJ5)
        grammar = grammar_row(result.language)
        objects = grammar is not None and grammar.declared_functions_nest
        errors = grammar is not None and grammar.unread_counted_by_error_lines
        # The nesting depth (ts_nesting): each node's state, (the record it counts toward, its depth there, the chain
        # byte), shared by the children of one node
        nesting, claimed = NESTING_TABLES.get(result.language) if nesting else None, {}
        pending = [(root, True, None, OUTSIDE)]
        while pending:
            node, declarative, scope, state = pending.pop()
            if errors and (getattr(node, "is_error", False) or getattr(node, "is_missing", False)):
                result.error_lines.append([node.start_point[0] + 1, node.end_point[0] + 1, node.start_point[1], node.end_point[1]])
            recorded = len(result.functions)
            descend = self._visit(node, result, source, declarative)
            if objects and len(result.functions) > recorded:
                for record in result.functions[recorded:]:
                    if _SPAN in record:
                        record[_SCOPE] = scope
            if not descend:
                continue
            if nesting is None:
                pass
            elif recorded < len(result.functions) or claimed or (
                    state[0] is not None and node.type in nesting.relevant):
                state = nesting_enter(nesting, node, result.language, result.functions[recorded:], claimed, state,
                                      declarative)
            elif state[2] != -1:
                state = (state[0], state[1], -1)  # a node of no table: its children stay where it is
            child_declarative = containers is None or (declarative and node.type in containers) or (
                recovers and node.has_error and node.type not in recovers)
            child_scope = (node.start_byte, node.end_byte) if objects and node.type == "object_literal" else scope
            pending.extend((child, child_declarative, child_scope, state) for child in reversed(node.children))
        if nesting is not None:
            share_depths(result.functions)
        _count_nested_functions(result.functions)

    def _visit(self, node, result: TSFileResult, source: bytes, declarative: bool = True) -> bool:
        """Handle one node; return whether to descend into its children"""
        language = result.language
        if language in _TS_LANGUAGE_RULES:
            return self._visit_declarations(node, result, source, declarative)
        # Python, JavaScript, TypeScript
        if node.type in _JS_VARIABLE_DECLARATIONS:
            # const / let / var holding an arrow function, function expression or generator: named after the variable
            for record, value in self._js_declared_functions(node, source, values=True):
                if self._nonlocal_error(value, result, source):
                    record[HAS_ERROR] = True
                result.functions.append(record)
        elif node.type == "function_signature" or (
                node.type == "function_declaration"
                and getattr(getattr(node, "parent", None), "type", None) == "ambient_declaration"):
            # A declaration without a body (D11.4): no length to measure, so no record
            name = node.child_by_field_name("name")
            if name is not None:
                result.bodiless_functions.append([self._text(source, name), node.start_point[0] + 1])
        elif node.type == "ERROR" and not read_by_ast(language):
            # RJ3: the grammar has no generator signature; it reads function* g(): X; as an error node of the
            # signature's parts followed by the ;
            name = error_form(node)
            if name is not None:
                result.bodiless_functions.append([self._text(source, name), name.start_point[0] + 1])
        elif node.type in _NAMED_FUNCTION_NODES:
            func_info = self._extract_function(node, source)
            if func_info:
                func_info[_SPAN] = (node.start_byte, node.end_byte)
                if not read_by_ast(language) and self._nonlocal_error(node, result, source):
                    func_info[HAS_ERROR] = True
                result.functions.append(func_info)
        elif node.type in ("class_definition", "class_declaration",
                           "interface_declaration", "struct_declaration"):
            class_info = self._extract_class(node, source)
            if class_info:
                result.classes.append(class_info)
        elif node.type in ("import_statement", "import_from_statement"):
            import_info = self._extract_import(node, source)
            if import_info:
                result.imports.append(import_info)
        else:
            self._visit_call(node, result, source)
        return True

    def _visit_call(self, node, result: TSFileResult, source: bytes) -> None:
        """Function calls; a CommonJS require('x') is also recorded as an import"""
        if node.type not in ("call", "call_expression"):
            return
        call_info = self._extract_call(node, source, result.language)
        if call_info:
            result.calls.append(call_info)
            if call_info.get("function") == "require":  # a chained callee has its own text alone here
                required = self._require_target(node, source)
                if required:
                    result.imports.append({"module": required, "statement": self._text(source, node),
                                           "line": node.start_point[0] + 1})

    def _visit_declarations(self, node, result: TSFileResult, source: bytes, declarative: bool) -> bool:
        """Rust, Go, Java, C++, C#, PHP: extract functions, types and dependencies by the actual node types of each language's grammar"""
        rules = _TS_LANGUAGE_RULES[result.language]
        kind = node.type
        if kind in rules.get("skip", ()):
            return False  # e.g. a C++ friend declaration: not a function or class defined in this file
        if kind in rules.get("token_trees", ()):
            result.token_tree_lines.append([node.start_point[0] + 1, node.end_point[0] + 1])
            return False
        if kind in rules["imports"]:
            # an extractor gives each path, or (the path, the node of its own text: a Go spec of a block, whose record
            # keeps main's statement, the block, as offsets, and gains the spec's text)
            for item in getattr(self, rules["imports"][kind])(node, source):
                module, own = item if isinstance(item, tuple) else (item, node)
                if not module:
                    continue
                if own is node:
                    result.imports.append({"module": module, "statement": self._text(source, node).strip(),
                                           "line": node.start_point[0] + 1})
                else:
                    result.imports.append(own_text_record({"module": module, "line": node.start_point[0] + 1}, SPEC,
                                                          source, own.start_byte, own.end_byte,
                                                          (node.start_byte, node.end_byte)))
            return False
        if declarative or kind in rules.get("anywhere", ()):
            if kind in rules["functions"]:
                # A Go, Java, Kotlin, Rust, PHP, C#, Swift or C++ function with an error node inside is not measured:
                # the grammar's error recovery can run the node far past the function's end, or cut it short (see
                # declared_function_details), unless the error is confined to one line and the node ends where the
                # function does (_error_is_local); the grammar rows' error_functions_unread
                grammar = grammar_row(result.language)
                unread = grammar is not None and grammar.error_functions_unread and node.has_error \
                    and not self._error_is_local(node, result, source)
                bodiless = rules.get("bodiless") and not self._has_body(node, result.language)
                name = "" if unread or bodiless else self._function_name(node, source, result.language)
                if name:
                    result.functions.append(self._declared_function_record(node, name, result.language))
            elif kind in rules["classes"] and self._defines_type(node, result.language):
                name = self._declared_name(node, source)
                if name:
                    result.classes.append({"name": name, "type": "class", "line": node.start_point[0] + 1,
                                           "end_line": node.end_point[0] + 1, "methods": []})
        self._visit_call(node, result, source)
        return True

    @staticmethod
    def _function_record(node, name: str) -> Dict:
        return {
            "name": name,
            "type": "function",
            "line": node.start_point[0] + 1,
            "end_line": node.end_point[0] + 1,
            "length": node.end_point[0] - node.start_point[0] + 1,
        }

    @staticmethod
    def _has_body(node, language: str) -> bool:
        """Whether a function node found by the declaration rules has a body: its body field, for a Swift subscript a
        computed_property child outside a protocol (a protocol subscript's braces hold only accessor specifiers), for
        a C++ function-try-block a try_statement child"""
        if language == "swift" and node.type == "subscript_declaration":
            parent = node.parent
            return (parent is None or parent.type != "protocol_body") and any(
                child.type == _SWIFT_SUBSCRIPT_BODY for child in node.children)
        if node.child_by_field_name("body") is not None:
            return True
        return language == "cpp" and any(child.type == _CPP_TRY_BODY for child in node.children)

    @staticmethod
    def _name_node(node, language: str):
        """The node that carries a function's name and its line: the name field, for a Swift deinit or subscript its
        keyword token, for a C++ function_definition the innermost name of its declarator (_cpp_name_node)"""
        if language == "cpp":
            return _cpp_name_node(node)
        keyword = _SWIFT_KEYWORD_NAMES.get(node.type) if language == "swift" else None
        if keyword is None:
            return node.child_by_field_name("name")
        return next((child for child in node.children if child.type == keyword), None)

    @classmethod
    def _function_name(cls, node, source: bytes, language: str) -> str:
        """The name of a function found by the declaration rules (_declared_name), for a Swift deinit or subscript its
        keyword, for C++ the text of its name node as cpp_symbols names it (_cpp_name)"""
        if language == "swift":
            name = cls._name_node(node, language)
            return "" if name is None else cls._text(source, name).strip()
        if language == "cpp":
            name = cls._name_node(node, language)
            return "" if name is None else _cpp_name(name, source)
        return cls._declared_name(node, source)

    @classmethod
    def _declared_function_record(cls, node, name: str, language: str) -> Dict:
        """The record of a function found by the declaration rules: from the node's first line, or for Java, Kotlin,
        Rust, PHP, C#, Swift and C++ (the grammar rows' record_from_name_line) from the line of its name (of the keyword
        of a Swift deinit or subscript), with the backticks of a Kotlin or Swift name, the r# of a Rust raw identifier
        and the @ of a C# verbatim identifier dropped, and a C# destructor named ~ plus its name, as the regex rules
        name them; a Kotlin record (declared_functions_nest) also keeps its span and first line, for its nesting (a
        Rust, PHP, C# or Swift function is a leaf)"""
        grammar = grammar_row(language)
        if grammar is None or not grammar.record_from_name_line:
            return cls._function_record(node, name)
        first = cls._name_node(node, language).start_point[0]
        if language in ("kotlin", "swift"):
            name = name.strip("`")
        elif language == "c_sharp":
            name = name.lstrip("@")
            if node.type == "destructor_declaration":
                name = "~" + name
        elif name.startswith("r#"):
            name = name[2:]
        record = {
            "name": name,
            "type": "function",
            "line": first + 1,
            "end_line": node.end_point[0] + 1,
            "length": node.end_point[0] - first + 1,
        }
        if grammar.declared_functions_nest:
            record[_SPAN] = (node.start_byte, node.end_byte)
            record[_FIRST_LINE] = cls._kotlin_first_line(node)
        return record

    @classmethod
    def _nonlocal_error(cls, node, result: TSFileResult, source: bytes) -> bool:
        """JS/TS (rework RJ1, RJ7): whether a function node holds an error or missing node that is not local by
        _error_is_local; a length the second (TSX) parse gives such a function is not used (HAS_ERROR)"""
        return bool(getattr(node, "has_error", False)) and not cls._error_is_local(node, result, source)

    @staticmethod
    def _error_is_local(node, result: TSFileResult, source: bytes) -> bool:
        """Whether the error and missing nodes inside a Go, Java, Kotlin, Rust, PHP, C#, Swift or C++ function node (or
        a JS/TS one, for the second parse of a JavaScript file; rework RJ7) all lie on one line and the node ends on the
        line of the } that closes its body's { (of a Swift subscript: its computed_property; of a Java constructor: its
        constructor_body) in the masked source (comments and strings blanked, see source_masking): a one-token error
        the grammar recovered from inside the function, which leaves its length right. A function without a body (a
        Rust declaration ending in ;) has no such brace. The brace pairs of the file are worked out once, on the first
        such function (kept on result)."""
        rows = set()
        pending = [node]
        while pending:
            current = pending.pop()
            if current.is_error or current.is_missing:
                rows.update((current.start_point[0], current.end_point[0]))
                if len(rows) > 1:
                    return False
                continue
            pending.extend(child for child in current.children if child.has_error or child.is_missing)
        if result.language == "java" and borrowed_brace(node):  # closed by an enclosing type's brace (tail-5)
            return False
        body_type = _FUNCTION_BODIES[result.language]
        if result.language == "swift" and node.type == "subscript_declaration":
            body_type = _SWIFT_SUBSCRIPT_BODY
        elif result.language == "java" and node.type == "constructor_declaration":
            body_type = _JAVA_CONSTRUCTOR_BODY
        holder = node
        if result.language == "cpp":
            body = node.child_by_field_name("body")
            if body is None or body.type == _CPP_TRY_BODY:
                # A function-try-block (the try_statement in the body field, or a child of its own after a
                # constructor's initializer list): the function ends with its last handler, so the brace that must
                # close on the node's last line is that of the last catch clause's compound_statement (or the try
                # body's without one)
                holder = body or next((child for child in node.children if child.type == _CPP_TRY_BODY), node)
                handlers = [child for child in holder.children if child.type == "catch_clause"]
                holder = handlers[-1] if handlers else holder
        body = next((child for child in holder.children if child.type == body_type), None)
        if body is None or source[body.start_byte:body.start_byte + 1] != b"{":
            return False
        braces = getattr(result, _BRACES, None)
        if braces is None:
            braces = _brace_pairs(source, result.language)
            setattr(result, _BRACES, braces)
        line_starts, closing = braces
        row, column = body.start_point
        before = source[body.start_byte - column:body.start_byte].decode("utf-8", "replace")
        offset = line_starts[row] + _brace_column(before, result.language)  # a column of the masked text
        end = closing.get(offset)
        return end is not None and bisect.bisect_right(line_starts, end) - 1 == node.end_point[0]

    @staticmethod
    def _kotlin_first_line(node) -> int:
        """The first line a Kotlin function covers, its annotations included: the node's first line, or, when the
        grammar reads the annotations before a local function as an expression statement of their own (it does after
        another statement), the first line of that statement when it ends on the line before the function or on its
        line"""
        first = node.start_point[0]
        before = node.prev_named_sibling
        if before is not None and before.type == "annotated_expression" and first - 1 <= before.end_point[0] <= first:
            return before.start_point[0] + 1
        return first + 1

    @staticmethod
    def _defines_type(node, language: str) -> bool:
        """Whether this is a type definition: a Go type_spec counts only for struct and interface; a C++ forward declaration (no class body) does not count"""
        if language == "go":
            type_node = node.child_by_field_name("type")
            return type_node is not None and type_node.type in ("struct_type", "interface_type")
        if language == "cpp":
            return node.child_by_field_name("body") is not None
        return True

    @classmethod
    def _declared_name(cls, node, source: bytes) -> str:
        """The declared name: the name field; for a qualified name (a::b::c) or a template name (Box<int>) take the last part, and strip ~ from destructors"""
        name = node.child_by_field_name("name")
        if name is None:
            return ""
        return cls._plain_name(name, source)

    @classmethod
    def _plain_name(cls, node, source: bytes) -> str:
        while node is not None:
            if node.type in ("qualified_identifier", "template_type", "template_function", "scoped_identifier"):
                node = node.child_by_field_name("name")
                continue
            if node.type == "destructor_name":
                return cls._text(source, node).lstrip("~").strip()
            if node.type in ("operator_name", "operator_cast"):
                return ""  # no type name (C++ functions are named by _cpp_name)
            return cls._text(source, node).strip()
        return ""
