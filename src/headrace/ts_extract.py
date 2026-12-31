"""The extraction methods of the tree-sitter parser (a mixin of TreeSitterParser): the functions, classes, imports and
calls each language's nodes give, and the JS/TS functions declared through variables."""
from typing import Dict, List, Optional, Tuple
from . import budgets
from .ts_languages import (_JS_FUNCTION_VALUES, _SPAN, CALLEE, CHAINED, CUT, OLD_PART, OLD_SPAN, OWN_KEYS,
                           START_COLUMN)

# The row of budgets.TABLE that bounds the text a record copies from a node
RECORD_TEXT = "tree-sitter record text"


def source_text(source: bytes, start: int, end: int) -> str:
    """The text of the bytes [start, end) of the source tree-sitter read (encoded by this process from text it had
    decoded; a split character is replaced): the one place a record's text is decoded (TreeSitterParser._text and
    the records' texts ask it)"""
    return source[start:end].decode("utf-8", "replace")


def node_record_text(source: bytes, start: int, end: int) -> Tuple[str, bool]:
    """The text of the bytes [start, end) of source as a record copies it, cut at the row RECORD_TEXT, and whether it
    was cut: within the row, the whole text; over it, its first K characters. Only the bytes that can hold K + 1
    characters are decoded (a UTF-8 character is at most 4 bytes), so a record costs at most K however long its node
    is (a backstop: each record copies its own text, so the answer grows with the file; rows C11-2, N-69)"""
    limit = budgets.limit(RECORD_TEXT)
    stop = min(end, start + 4 * limit + 4)
    text = source_text(source, start, stop)
    if stop < end or len(text) > limit:
        return text[:limit], True
    return text, False


def own_text_record(fields: Dict, own_key: str, source: bytes, start: int, end: int, old: Tuple[int, int]) -> Dict:
    """The record of fields gaining its own text: fields[own_key] (CALLEE or SPEC) the bytes [start, end) of source
    (node_record_text: cut at the row, marked CUT), and the offsets of its old text, old, left under OLD_SPAN for
    TSFileResult.answer and fill_old_texts (the old key itself is given back by fill_old_texts, in this process)"""
    text, cut = node_record_text(source, start, end)
    fields[own_key] = text
    if cut:
        fields[CUT] = True
    fields[OLD_SPAN] = old
    return fields


def carries_old_texts(result) -> bool:
    """Whether a result holds records added first (or the places of their old texts), the ones fill_old_texts gives
    back: only then are the source's bytes needed again"""
    return bool(getattr(result, "old_spans", None)) or any(
        OLD_SPAN in record or OWN_KEYS[field] in record
        for field in ("imports", "calls") for record in getattr(result, field))


def fill_old_texts(result, source: bytes) -> None:
    """The old texts of the records added first (the designer's letter 1 (b) of 2026-12-23), given back in this process
    from the source of the file (the bytes the grammar read), never in the worker: a spec of a Go block gets the
    block's text, decoded once and shared by its specs (one string, whole as on main); a chained callee gets its old
    text within two bounds, and CHAINED. The records and their offsets are those the walk left (OLD_SPAN) or those the
    answer carried (result.old_spans, one pair of numbers for each such record, in the order of the records: the
    imports' specs, then the chained calls); the offsets are kept in result.old_spans.

    The two bounds hold only the texts this process rebuilds: a record that is not chained keeps main's value at any
    length, because such a value travels in the worker's answer, which the worker's answer limit bounds. The record's
    bound is the row RECORD_TEXT (characters of the old text); the file's is the worker's answer limit
    (ts_worker_io.answer_limit_bytes), over the bytes of the old texts kept whole, in the order of the records. A
    record past its own bound holds the own text and OLD_PART, adds nothing to the sum and does not by itself pass the
    file's bound; the record at which the sum would pass it, and every later one, hold the own text and OLD_PART (the
    rule is by order, not a fit). The length alone settles a record whose bytes are at most K (at most K characters)
    or more than 4K + 4 (more than K characters); only between them is the text decoded to count its characters"""
    from . import ts_worker_io
    walked = [(field, index, record.pop(OLD_SPAN)) for field in ("imports", "calls")
              for index, record in enumerate(getattr(result, field)) if OLD_SPAN in record]
    if walked:
        result.old_spans = [number for _, _, (start, end) in walked for number in (start, end)]
    spans = list(getattr(result, "old_spans", None) or [])
    places = [(field, index) for field in ("imports", "calls") for index, record in enumerate(getattr(result, field))
              if OWN_KEYS[field] in record]
    if len(spans) != 2 * len(places):  # never records without their old key: the answer is refused, as the worker's
        from .ts_worker_io import WORKER_FAILED, TreeSitterFailure  # failures are (the regex path)
        raise TreeSitterFailure(WORKER_FAILED, f"the places of the old texts in the tree-sitter worker's answer do not "
                                               f"pair with its records ({len(spans)} numbers for {len(places)} records)")
    if not places:
        return
    limit, budget = budgets.limit(RECORD_TEXT), ts_worker_io.answer_limit_bytes(len(source))
    shared: Dict[Tuple[int, int], str] = {}
    used, passed = 0, False
    for (field, index), start, end in zip(places, spans[0::2], spans[1::2]):
        record = getattr(result, field)[index]
        if field == "imports":  # a block's text, whole as on main and decoded once: one string for its specs
            if (start, end) not in shared:
                shared[(start, end)] = source_text(source, start, end).strip()
            result.imports[index] = {"module": record["module"], "statement": shared[(start, end)],
                                     **{key: value for key, value in record.items() if key != "module"}}
            continue
        size, text, over = end - start, None, passed
        if not over and size > 4 * limit + 4:
            over = True  # more than K characters: past the record's own bound, by its length alone
        elif not over and size > limit:
            text = source_text(source, start, end)
            over = len(text) > limit  # past the record's own bound
        if not over and used + size > budget:
            over = passed = True  # the file's bound: this record and every later one
        if not over:
            used += size
        value = record[CALLEE] if over else (text if text is not None else source_text(source, start, end))
        rebuilt = {"function": value, **record, CHAINED: True}
        if over:
            rebuilt[OLD_PART] = True
        result.calls[index] = rebuilt


# The nodes of a call and of a member read, in the grammars whose calls are recorded (Python; JavaScript, TypeScript)
_CALLS = ("call", "call_expression")
_MEMBERS = ("attribute", "member_expression")
# The forms a receiver may take between a member read and the call whose result it reads: a subscript, by its object
# (JS, TS subscript_expression) or its value (Python subscript), and, per grammar, every node kind that only wraps its
# operand (read from the node kinds of each grammar: tree-sitter-javascript 0.25.0, tree-sitter-typescript 0.23.2 for
# TypeScript and TSX, tree-sitter-python by its node kinds), whose operand is its first named child that is no comment
# and no type's arguments. An optional chain (a()?.b) is a member read of the call itself. docs/API.md names the list
_SUBSCRIPTS = {"subscript_expression": "object", "subscript": "value"}
_TS_WRAPPERS = ("parenthesized_expression", "await_expression", "non_null_expression", "as_expression",
                "satisfies_expression")
RECEIVER_WRAPPERS = {
    "python": ("parenthesized_expression", "await"),
    "javascript": ("parenthesized_expression", "await_expression"),
    "typescript": _TS_WRAPPERS + ("type_assertion", "instantiation_expression"),  # <T>x only in TypeScript
    "tsx": _TS_WRAPPERS + ("instantiation_expression",),
}
_NOT_THE_OPERAND = ("comment", "type_arguments")


def _operand(node):
    """The operand a wrapping node holds: its first named child that is no comment and no type's arguments"""
    return next((child for child in node.named_children if child.type not in _NOT_THE_OPERAND), None)


def _receiver_call(callee, language: str = ""):
    """The call whose result the callee is read from (a.b(1).c: the call a.b(1) for the callee .c; also through a
    subscript and the wrappers of RECEIVER_WRAPPERS[language]: a()[0].b, (a()).b, (await a()).b, a()!.b,
    (a() as T).b), following the receivers down; None when no call is below them"""
    wrappers = RECEIVER_WRAPPERS.get(language, ())
    node = callee.child_by_field_name("object") if callee.type in _MEMBERS else None
    while node is not None and node.type not in _CALLS:
        if node.type in _MEMBERS:
            node = node.child_by_field_name("object")
        elif node.type in _SUBSCRIPTS:
            node = node.child_by_field_name(_SUBSCRIPTS[node.type])
        elif node.type in wrappers:
            node = _operand(node)
        else:
            return None
    return node


class _TreeSitterExtract:
    """The extraction methods of TreeSitterParser: functions, classes, imports and calls of each language"""

    @classmethod
    def _go_import(cls, node, source: bytes) -> List[Tuple[str, object]]:
        """(the path, with quotes or backticks removed, and the node of its own text) of each import_spec under an
        import_declaration: the declaration where it holds one spec (import "fmt": main's record alone), the spec where
        it holds several (its record gains the spec's own text; the block's text, in each of its specs' records, made
        the answer grow with the square of the block, row C11-2)"""
        found = []
        pending = [node]
        while pending:
            current = pending.pop()
            if current.type == "import_spec":
                path = current.child_by_field_name("path")
                if path is not None:
                    found.append((cls._text(source, path).strip().strip('"`'), current))
                continue
            pending.extend(reversed(current.named_children))
        return [(found[0][0], node)] if len(found) == 1 else found

    @classmethod
    def _java_import(cls, node, source: bytes) -> List[str]:
        """import [static] a.b.C; / import a.b.*; -> a.b.C / a.b.*"""
        parts = [c for c in node.named_children if c.type in ("scoped_identifier", "identifier")]
        if not parts:
            return []
        module = "".join(cls._text(source, parts[0]).split())
        if any(c.type == "asterisk" for c in node.children):
            module += ".*"
        return [module]

    def _extract_function(self, node, source: bytes) -> Optional[Dict]:
        """Extract function information (Python, JavaScript, TypeScript): a node that carries its own name
        (_NAMED_FUNCTION_NODES), measured from its first line to its last line, both included"""
        name = ""
        for child in node.children:
            if child.type in ("identifier", "name", "field_identifier"):
                name = self._text(source, child)
                break
        
        if not name:
            return None
        
        record = self._function_record(node, name)
        record[START_COLUMN] = node.start_point[1]  # rework RJ, ruling RJ-8
        return record

    @classmethod
    def _js_declared_functions(cls, node, source: bytes, values: bool = False) -> List:
        """JS/TS const / let / var declarations: every declarator whose name is a plain identifier (not a destructuring
        pattern) and whose value is an arrow function, function expression or generator is a function named after the
        variable. It is measured from the line of const / let / var (the line the regex rules record for it) to the
        last line of the function value, both included, as a Python function is measured from its def line. With values,
        each record comes with its function value node, (record, node), for the visitor's error rule (rework RJ7)"""
        found = []
        for declarator in node.named_children:
            if declarator.type != "variable_declarator":
                continue
            name = declarator.child_by_field_name("name")
            value = declarator.child_by_field_name("value")
            if name is None or name.type != "identifier" or value is None or value.type not in _JS_FUNCTION_VALUES:
                continue
            found.append({
                "name": cls._text(source, name),
                "type": "function",
                "line": node.start_point[0] + 1,
                "end_line": value.end_point[0] + 1,
                "length": value.end_point[0] - node.start_point[0] + 1,
                _SPAN: (value.start_byte, value.end_byte),
                START_COLUMN: node.start_point[1],
            })
            if values:
                found[-1] = (found[-1], value)
        return found
    
    def _extract_class(self, node, source: bytes) -> Optional[Dict]:
        """Extract class information (Python, JavaScript, TypeScript)"""
        name = ""
        for child in node.children:
            if child.type in ("identifier", "name", "type_identifier"):
                name = self._text(source, child)
                break
        
        if not name:
            return None
        
        # Extract methods
        methods = []
        for child in node.children:
            if child.type in ("block", "class_body"):
                for method_node in child.children:
                    if method_node.type in ("method_definition", "method_declaration",
                                           "function_definition"):
                        method_info = self._extract_function(method_node, source)
                        if method_info:
                            methods.append(method_info["name"])
        
        return {
            "name": name,
            "type": "class",
            "line": node.start_point[0] + 1,
            "end_line": node.end_point[0] + 1,
            "methods": methods,
        }
    
    def _extract_import(self, node, source: bytes) -> Optional[Dict]:
        """Extract import information (Python, JavaScript, TypeScript). A TypeScript type-only import
        (import type ... from 'm', with the type keyword after import) is not a dependency, as in the regex path;
        import { type T, U } from 'm' (an inline type modifier) still is"""
        if node.type == "import_statement" and any(child.type == "type" for child in node.children):
            return None
        # Get the full import statement
        import_text = self._text(source, node)
        
        # Extract the module name
        module = ""
        for child in node.children:
            if child.type in ("dotted_name", "module_name", "string"):
                module = self._text(source, child).strip("'\"")
                break
        
        if not module:
            # Try to extract it from the full statement
            if "from" in import_text and "import" in import_text:
                parts = import_text.split("import")
                if len(parts) > 1:
                    module = parts[0].replace("from", "").strip()
            elif "import" in import_text:
                module = import_text.replace("import", "").strip()
        
        return {
            "module": module,
            "statement": import_text.strip(),
            "line": node.start_point[0] + 1,
        }
    
    @classmethod
    def _require_target(cls, node, source: bytes) -> Optional[str]:
        """The string argument of require('x')"""
        for child in node.children:
            if child.type == "arguments":
                for arg in child.children:
                    if arg.type in ("string", "template_string"):
                        return cls._text(source, arg).strip("'\"`")
        return None

    def _extract_call(self, node, source: bytes, language: str = "") -> Optional[Dict]:
        """Extract function call information"""
        # The node of the called function (its text is the record's, cut at the row)
        callee = None

        if node.type == "call":
            # Python style
            for child in node.children:
                if child.type in ("identifier", "attribute"):
                    callee = child
                    break
        elif node.type == "call_expression":
            # JS/TS style
            for child in node.children:
                if child.type in ("identifier", "member_expression"):
                    callee = child
                    break
        
        if callee is None:
            return None
        # A callee read from what a call returned gains its own text after that call and keeps main's text as offsets
        # (the look's k8l3-1: the chain before it, in each record, made the answer grow with the square of the chain);
        # fill_old_texts gives the old text and CHAINED back in this process; every other callee is main's, whole
        receiver = _receiver_call(callee, language)
        if receiver is None:
            return {"function": self._text(source, callee), "line": node.start_point[0] + 1}
        return own_text_record({"line": node.start_point[0] + 1}, CALLEE, source, receiver.end_byte, callee.end_byte,
                               (callee.start_byte, callee.end_byte))
