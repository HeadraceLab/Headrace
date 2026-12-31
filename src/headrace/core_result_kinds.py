"""The kinds of the values of a check result (the design of the tools' result schemas, lacks 1 and 2): one closed table
from a kind, the type a row of core_result_fields or an own key states, to its JSON Schema fragment. The schema of a
tool's result (core_result_schema) is generated from the rows and this table alone; the table holds types, never the
name of a field.

A kind that is a list or an object ("list", "dict") has its items or properties in the rows below its row (x[].y,
x.y). A mapping keyed by data (MAPS) says what each of its values is; "map of limits" holds per key an object of the
limit rows of its parent (core_result_schema fills them in). A kind typed by scope is a mapping from the scope (a
file's result or a directory's) to the kind it has there.
"""
from typing import Any, Dict

FILE, DIRECTORY = "file", "directory"
MAP_OF_LIMITS = "map of limits"
KINDS: Dict[str, Any] = {
    "str": {"type": "string"},
    "int": {"type": "integer"},
    "bool": {"type": "boolean"},
    "float": {"type": "number"},
    "list": {"type": "array"},
    "dict": {"type": "object"},
    "list of str": {"type": "array", "items": {"type": "string"}},
    "int or None": {"type": ["integer", "null"]},
    "int or str": {"type": ["integer", "string"]},
    "map of int": {"type": "object", "additionalProperties": {"type": "integer"}},
    "map of str": {"type": "object", "additionalProperties": {"type": "string"}},
    MAP_OF_LIMITS: {"type": "object", "additionalProperties": {"type": "object"}},
    # a second opinion: whether it decides a file's verdict, how many of a directory's files it decides
    "bool for a file, int for a directory": {FILE: "bool", DIRECTORY: "int"},
    # the path a file was judged against; a directory maps each such file to its path
    "str for a file, map of str for a directory": {FILE: "str", DIRECTORY: "map of str"},
}
# The kinds of a mapping keyed by data
MAPS = frozenset({"map of int", "map of str", MAP_OF_LIMITS})
# The kinds of the rows a value of a map of limits holds: the limits and the source of each
LIMIT_VALUE_KINDS = frozenset({"int", "int or None", "map of str"})


def is_scoped(kind: str) -> bool:
    """Whether kind names one kind per scope"""
    return isinstance(KINDS[kind], dict) and set(KINDS[kind]) == {FILE, DIRECTORY}


def kind_in(kind: str, scope: str) -> str:
    """The kind a value of kind has in a result of scope (FILE or DIRECTORY)"""
    return KINDS[kind][scope] if is_scoped(kind) else kind


def fragment(kind: str, scope: str) -> Dict:
    """The JSON Schema fragment of kind in a result of scope, a copy"""
    import copy
    return copy.deepcopy(KINDS[kind_in(kind, scope)])
