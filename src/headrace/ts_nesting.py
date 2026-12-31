"""The nesting depth of a function, measured by the tree-sitter walk (the measure behind size.max_nesting): one table
of node types per grammar and the chain rule. The depth of a function is the greatest number of levels open one
inside another at any place of its body (the body itself is depth 0). A level is a conditional (an else-if chain is
one level: an if that follows the else of another stays at its level), a loop, a switch / match / when / select, a
try, a block that holds a resource or a lock, and a closure with a block body that has no record of its own (a lambda
or anonymous function in braces, a method of an anonymous or local class): it counts toward the function that holds
it. A function with a record of its own is measured from 0 and adds nothing to the function that holds it.

The walk (ts_visit) carries for each node the record its depth counts toward and the depth there; nesting_enter gives
the two for a node's children, and the record keeps the greatest depth under NESTING_DEPTH."""
from typing import Dict, FrozenSet, NamedTuple, Optional, Tuple

from .ts_languages import _SPAN, _TS_CONTAINER_TYPES, _TS_LANGUAGE_RULES

# The key of a function record that holds its nesting depth
NESTING_DEPTH = "nesting_depth"
# The state the walk carries for a node: (the record its depth counts toward, its depth there, the start byte of the
# if among its children that continues an else-if chain); OUTSIDE under no function record
State = Tuple[Optional[dict], int, int]
OUTSIDE: State = (None, 0, -1)
# The token that comes before the if that continues an else-if chain (as a child of the if before it, or of the
# else clause it holds), and the comments that may stand between the two
_ELSE = "else"
_COMMENTS = frozenset({"comment", "line_comment", "block_comment", "multiline_comment"})


class NestingTable(NamedTuple):
    """The node types of one grammar: levels (each opens one level; those among ifs open none when they continue an
    else-if chain), the else clauses that may hold a chain's next if, the closures (a closure opens a level when its
    body is one of the block types; always when it is in always), and the named functions (a node of these types
    without a record of its own: a method of an anonymous or local class opens a level; any other, such as a function
    the grammar could not read, is measured nowhere and counts toward nothing); relevant is every type of the table,
    the nodes the walk asks nesting_enter about inside a function (any other passes its record and depth on)"""
    levels: FrozenSet[str]
    ifs: FrozenSet[str]
    elses: FrozenSet[str]
    closures: FrozenSet[str]
    always: FrozenSet[str]
    blocks: FrozenSet[str]
    named: FrozenSet[str]
    relevant: FrozenSet[str]


def _table(levels, ifs, closures=(), always=(), blocks=(), named=(), elses=("else_clause",)) -> NestingTable:
    levels, closures = frozenset(levels) | frozenset(ifs), frozenset(closures) | frozenset(always)
    return NestingTable(levels, frozenset(ifs), frozenset(elses), closures, frozenset(always), frozenset(blocks),
                        frozenset(named), levels | closures | frozenset(named) | frozenset(elses))


_C_LOOPS = ("for_statement", "while_statement", "do_statement")
_JS = _table(_C_LOOPS + ("for_in_statement", "switch_statement", "try_statement"), ("if_statement",),
             closures=("arrow_function",), blocks=("statement_block",),
             always=("function_expression", "generator_function", "method_definition"),
             named=("function_declaration", "generator_function_declaration"))

# Keyed on the tree-sitter name of the language (TSFileResult.language)
NESTING_TABLES: Dict[str, NestingTable] = {
    "javascript": _JS, "typescript": _JS, "tsx": _JS,
    "go": _table(("for_statement", "expression_switch_statement", "type_switch_statement", "select_statement"),
                 ("if_statement",), always=("func_literal",), named=_TS_LANGUAGE_RULES["go"]["functions"], elses=()),
    "java": _table(_C_LOOPS + ("enhanced_for_statement", "switch_expression", "try_statement",
                               "try_with_resources_statement", "synchronized_statement"), ("if_statement",),
                   closures=("lambda_expression",), blocks=("block",), named=_TS_LANGUAGE_RULES["java"]["functions"],
                   elses=()),
    "kotlin": _table(("for_statement", "while_statement", "do_while_statement", "when_expression", "try_expression"),
                     ("if_expression",), closures=("anonymous_function",), blocks=("block",),
                     always=("lambda_literal",), named=_TS_LANGUAGE_RULES["kotlin"]["functions"], elses=()),
    "rust": _table(("for_expression", "while_expression", "loop_expression", "match_expression"), ("if_expression",),
                   closures=("closure_expression",), blocks=("block",), named=_TS_LANGUAGE_RULES["rust"]["functions"]),
    "php": _table(_C_LOOPS + ("foreach_statement", "switch_statement", "match_expression", "try_statement"),
                  ("if_statement",), always=("anonymous_function",), named=_TS_LANGUAGE_RULES["php"]["functions"]),
    "c_sharp": _table(_C_LOOPS + ("foreach_statement", "switch_statement", "switch_expression", "try_statement",
                                  "using_statement", "lock_statement", "fixed_statement"), ("if_statement",),
                      closures=("lambda_expression",), blocks=("block",), always=("anonymous_method_expression",),
                      named=_TS_LANGUAGE_RULES["c_sharp"]["functions"], elses=()),
    "swift": _table(("for_statement", "while_statement", "repeat_while_statement", "switch_statement",
                     "do_statement"), ("if_statement", "guard_statement"), always=("lambda_literal",),
                    named=_TS_LANGUAGE_RULES["swift"]["functions"], elses=()),
    # A test section (SECTION) reads as an if_statement (tree_sitter_parser._cpp_pre_parse) and is a level
    "cpp": _table(_C_LOOPS + ("for_range_loop", "switch_statement", "try_statement"), ("if_statement",),
                  always=("lambda_expression",), named=_TS_LANGUAGE_RULES["cpp"]["functions"]),
}

# The node types each language's rules record anywhere (a C# local function): never a method of a local class
_ANYWHERE = {language: frozenset(rules.get("anywhere", ())) for language, rules in _TS_LANGUAGE_RULES.items()}


def nesting_asked(nesting: bool) -> Dict[str, bool]:
    """The keyword arguments that ask a parse for the nesting depth: none when it is not asked, so a stand-in parser
    or worker of the older signature (path, content) is called as before"""
    return {"nesting": True} if nesting else {}


def _chain_start(table: NestingTable, node) -> int:
    """The start byte of the if among node's children that continues an else-if chain (the first child after an else
    token, comments aside, when it is an if), for an if node or an else clause; -1 otherwise"""
    if node.type not in table.ifs and node.type not in table.elses:
        return -1
    after_else = False
    for child in node.children:
        kind = child.type
        if after_else and kind not in _COMMENTS:
            return child.start_byte if kind in table.ifs else -1
        after_else = after_else or kind == _ELSE
    return -1


def _opens_level(table: NestingTable, node, language: str, declarative: bool, chain: int) -> Optional[bool]:
    """Whether a node with no record of its own opens a level in the function it counts toward; None when nothing
    in it counts toward that function (a named function without a record that is no method of a local class)"""
    kind = node.type
    if kind in table.levels:
        return not (kind in table.ifs and node.start_byte == chain)
    if kind in table.closures:
        if kind in table.always:
            return True
        body = node.child_by_field_name("body")
        if body is None:
            body = next((child for child in node.children if child.type == "function_body"), None)
        if body is not None and body.type == "function_body":  # a Kotlin anonymous function: = expression or block
            body = next(iter(body.named_children), None)
        return body is not None and body.type in table.blocks
    if kind in table.named:
        local = not declarative and language in _TS_CONTAINER_TYPES and kind not in _ANYWHERE.get(language, ())
        return True if local else None
    return False


def nesting_enter(table: Optional[NestingTable], node, language: str, new_records, claimed: Dict, state: State,
                  declarative: bool) -> State:
    """The state (the record, the depth, the start byte of a chain's next if) that node's children carry, for a node
    whose state from its parent is state: (owner, depth, chain), owner None under no function record. new_records are
    the records the visit of node added: one whose span is node's own (or that keeps no span) makes node a function
    measured from 0; one with another span (a JS/TS variable holding a function value) is kept in claimed until its
    value node is walked"""
    owner, depth, chain = state
    if table is None:
        return OUTSIDE
    if new_records:
        mine = None
        span = (node.start_byte, node.end_byte)
        for record in new_records:
            record[NESTING_DEPTH] = 0
            kept = record.get(_SPAN)
            if kept is None or kept == span:
                mine = record
            else:
                claimed[kept] = record
        if mine is not None:
            claimed.pop(span, None)
            return mine, 0, _chain_start(table, node)
    if claimed:
        record = claimed.pop((node.start_byte, node.end_byte), None)
        if record is not None:
            return record, 0, _chain_start(table, node)
    if owner is None:
        return OUTSIDE
    level = _opens_level(table, node, language, declarative, chain)
    if level is None:
        return OUTSIDE
    if level:
        depth += 1
        if depth > owner[NESTING_DEPTH]:
            owner[NESTING_DEPTH] = depth
    return owner, depth, _chain_start(table, node)


def share_depths(functions) -> None:
    """Records with one span are one definition (a const holding a named function expression): each gets the
    greatest depth among them. Called before the spans are dropped (ts_visit._count_nested_functions)"""
    deepest: Dict[Tuple[int, int], int] = {}
    for record in functions:
        if _SPAN in record and NESTING_DEPTH in record:
            span = record[_SPAN]
            deepest[span] = max(deepest.get(span, 0), record[NESTING_DEPTH])
    for record in functions:
        if _SPAN in record and NESTING_DEPTH in record:
            record[NESTING_DEPTH] = deepest[record[_SPAN]]
