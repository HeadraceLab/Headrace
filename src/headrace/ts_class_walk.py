"""
The class walk - one record per declaration of a type that can hold an implementation, read from the tree-sitter tree
of a JavaScript, TypeScript, Java, Kotlin, C#, Swift, PHP or C++ file (the design of methods per class, W2; rules M1,
M2, T1, T2; the table is ts_languages.CLASS_RULES)

A record is {keyword, name, line, end_line, members, bodies, incomplete}: the declaration's keyword (table 4.2: class,
struct, enum, record, record struct, interface, object, companion object, extension, trait, union, actor, enum
constant; anonymous class or anonymous object for one without a name), its name, the line of its keyword and its last
line, the number of the functions declared directly in its body (table 4.1, each declaration of a function once, with
or without a body, through the body's wrappers: preprocessor regions, template declarations, enum body declarations; a
C++ prototype once per function declarator), how many of them have a body, and whether the declaration's node holds an
error node (the grammar could not read all of it, so members may be missing: a known silence, RD3). Every declaration
is a record of its own (M2): a nested, local or anonymous type, each partial part, each Swift extension, a companion
object; nothing is merged, and the walk reads one file. A TypeScript ambient class (declare, or any class of a .d.ts,
.d.mts or .d.cts file) gives none (T2). The walk is one pass of its own over the tree of the parse that measures the
file's functions (ts_visit's records cannot give the count: the design's F16).
"""
from collections import OrderedDict
from typing import Dict, List, Optional, Tuple

from .ts_kinds import remember_kinds, unmeasured_kinds
from .ts_languages import CLASS_RULES, ClassRules

# The tokens a record's line is read from: the keyword of the declaration
_KEYWORDS = frozenset({"class", "struct", "union", "interface", "enum", "record", "object", "trait", "extension",
                       "actor", "companion"})
# The node types of a function's body: a member with one of them (or a body field) has a body
_BODY_TYPES = frozenset({"statement_block", "block", "function_body", "compound_statement", "constructor_body",
                         "arrow_expression_clause", "computed_property", "try_statement"})
# The names a type's name node may wrap its last part in (a::b::C, C<int>, A.B)
_QUALIFIED = frozenset({"qualified_identifier", "template_type", "scoped_type_identifier", "scoped_identifier",
                        "generic_type", "user_type", "nullable_type"})
_IDENTIFIERS = frozenset({"identifier", "type_identifier", "simple_identifier", "name"})
# C++: the declarators a function declarator may be wrapped in
_CPP_WRAPPED = frozenset({"pointer_declarator", "reference_declarator", "attributed_declarator"})


def class_records(root, tree_language: str, source: bytes = b"", path: str = "") -> Optional[List[Dict]]:
    """The records of the declarations of the tree, in the order of the file; None for a language without a table"""
    rules = CLASS_RULES.get(tree_language)
    if rules is None:
        return None
    if rules.ambient and path:
        from .checkers.base import is_declaration_file
        if is_declaration_file(path):
            return []  # every class of a .d.ts file is ambient (T2)
    records: List[Dict] = []
    # each node with its parent, carried down: node.parent is no field of a node, tree-sitter looks for it from the
    # root (linear in the siblings before it, so quadratic over a file of many top-level nodes)
    pending = [(root, None, False)]
    while pending:
        node, parent, ambient = pending.pop()
        ambient = ambient or node.type in rules.ambient
        record = None if ambient else _record(node, parent, rules, tree_language, source)
        if record is not None:
            records.append(record)
        pending.extend((child, node, ambient) for child in reversed(node.named_children))  # a token declares nothing
    return records


def _record(node, parent, rules: ClassRules, language: str, source: bytes) -> Optional[Dict]:
    kind = node.type
    if kind in rules.declarations:
        body = node.child_by_field_name("body")
        if body is None or body.type not in rules.bodies:
            body = next((child for child in node.children if child.type in rules.bodies), None)
        if body is None:
            return None  # a forward declaration, a positional record without a body: no body of members
        keyword = rules.declarations[kind] or _keyword(node, language)
        name = _name(node, language, source)
        if kind == "class" and not name:
            keyword = "anonymous class"  # a JavaScript or TypeScript class expression without a name
        owner, broken = node, node.has_error
    elif parent is not None and (parent.type, kind) in rules.anonymous:
        body, owner, broken = node, parent, node.has_error
        keyword = rules.anonymous[(parent.type, kind)]
        name = _name(parent, language, source) if keyword == "enum constant" else ""
    else:
        return None
    members, bodies = _members(body, rules)
    return {"keyword": keyword, "name": name, "line": _line(owner, keyword), "end_line": owner.end_point[0] + 1,
            "members": members, "bodies": bodies, "incomplete": bool(broken)}


def _members(body, rules: ClassRules):
    """The functions declared directly in a body, and how many of them have a body"""
    count = bodied = 0
    items = list(reversed(body.children))
    while items:
        item = items.pop()
        if item.type in rules.wrappers:
            items.extend(reversed(item.children))
        elif item.type in rules.members:
            count += 1
            bodied += item.child_by_field_name("body") is not None or any(
                child.type in _BODY_TYPES for child in item.children)
        elif item.type in rules.prototypes:
            count += _cpp_prototypes(item)
    return count, bodied


def _cpp_prototypes(node) -> int:
    """The functions a C++ member declaration declares without a body: each declarator that is a function declarator
    (through pointer, reference and attribute declarators; a function pointer's parenthesized declarator is a field) or
    a conversion operator"""
    count = 0
    for declarator in node.children_by_field_name("declarator"):
        while declarator is not None and declarator.type in _CPP_WRAPPED:
            declarator = declarator.child_by_field_name("declarator") or next(
                (child for child in declarator.named_children if child.type.endswith("declarator")), None)
        if declarator is None:
            continue
        if declarator.type == "operator_cast":
            count += 1
        elif declarator.type == "function_declarator":
            inner = declarator.child_by_field_name("declarator")
            count += inner is not None and inner.type != "parenthesized_declarator"
    return count


def _keyword(node, language: str) -> str:
    """The keyword of a declaration whose node type does not decide it: a Kotlin class (class, interface, enum), a
    Swift declaration (its declaration kind), a C# record (record, record struct)"""
    tokens = [child.type for child in node.children if not child.is_named]
    if language == "kotlin":
        if "interface" in tokens:
            return "interface"
        modifiers = next((child for child in node.children if child.type == "modifiers"), None)
        words = (modifiers.text or b"").split() if modifiers is not None else []
        return "enum" if b"enum" in words else "class"
    if language == "swift":
        kind = node.child_by_field_name("declaration_kind")
        return (kind.text or b"").decode("utf-8", "replace") if kind is not None else "class"
    return "record struct" if "struct" in tokens else "record"


def _name(node, language: str, source: bytes) -> str:
    """The declared name: the name field (its last part for a qualified or generic name; for a Swift extension the
    extended type, for a C# extension block the receiver's type), or the first identifier; a Kotlin companion object
    without a name is Companion; backticks dropped"""
    name = node.child_by_field_name("name")
    if node.type == "extension_declaration":  # C# 14: extension(string s)
        receiver = next((child for child in node.children if child.type == "receiver_parameter"), None)
        name = receiver.child_by_field_name("type") if receiver is not None else None
        if name is None and receiver is not None:
            name = next((child for child in receiver.named_children), None)
    if name is None:
        name = next((child for child in node.children if child.type in _IDENTIFIERS), None)
    while name is not None and name.type in _QUALIFIED and name.child_by_field_name("name") is not None:
        name = name.child_by_field_name("name")
    text = "" if name is None else source[name.start_byte:name.end_byte].decode("utf-8", "replace")
    text = text.split("<")[0].strip().strip("`")
    if not text and node.type == "companion_object":
        return "Companion"
    return text


def _line(owner, keyword: str) -> int:
    """The line of the declaration's keyword (as Python's ClassDef.lineno is the line of class): the first keyword
    token of the node; for an anonymous body the line its owner starts on"""
    if not keyword.startswith("anonymous"):
        for child in owner.children:
            if child.type in _KEYWORDS:
                return child.start_point[0] + 1
        kind = owner.child_by_field_name("declaration_kind")
        if kind is not None:
            return kind.start_point[0] + 1
    return owner.start_point[0] + 1


# ---------- the records of a parse, and the report of a file (W3, W4) ----------

def tree_facts(result, root, source: bytes) -> None:
    """What the walk of ts_visit does not give a parse result: the kinds of function it does not measure (ts_kinds)
    and the class records of this module (result.path decides an ambient .d.ts file)"""
    result.unmeasured_kinds = unmeasured_kinds(root, result.language, source)
    result.class_records = class_records(root, result.language, source, result.path)


# The memo of the class records of the last few parses. Its key holds every input of what it stores (the review of
# class-walk, H1): the grammar (the path's suffix), whether the path is a declaration file (rule T2: class_records
# gives such a file none) and the text; class_records reads nothing else of the path
_RECENT: "OrderedDict[Tuple[str, bool, str], Tuple[List[Dict], bool, Optional[List[str]]]]" = OrderedDict()
_RECENT_SIZE = 32


def _memo_key(tree_language: str, content: str, path: str) -> Tuple[str, bool, str]:
    """The key of the memo: the grammar, whether the path is a declaration file of a grammar with ambient classes, the
    text"""
    rules = CLASS_RULES.get(tree_language)
    declaration = False
    if rules is not None and rules.ambient and path:
        from .checkers.base import is_declaration_file
        declaration = is_declaration_file(path)
    return tree_language, declaration, content


def remember_parse(tree_language: str, content: str, result) -> None:
    """Keep what a parse of content gives the notes of the file (the last few parses): its kinds (ts_kinds) and its
    class records with whether its tree holds an error and, for JavaScript and TypeScript, its kinds (read with the
    records: the stream js-kinds), so a note of a parsed file costs no parse"""
    remember_kinds(tree_language, content, result.unmeasured_kinds)
    if tree_language not in CLASS_RULES or result.class_records is None:
        return
    key = _memo_key(tree_language, content, result.path)
    _RECENT[key] = (result.class_records, bool(result.has_error), result.unmeasured_kinds)
    _RECENT.move_to_end(key)
    while len(_RECENT) > _RECENT_SIZE:
        _RECENT.popitem(last=False)


def remembered_classes(tree_language: str, content: str, path: str
                       ) -> Optional[Tuple[List[Dict], bool, Optional[List[str]]]]:
    """The class records, the tree's error and the kinds of a parse of content under a path of the same key (_memo_key)
    that remember_parse kept, None when none was"""
    return _RECENT.get(_memo_key(tree_language, content, path))
