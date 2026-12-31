"""A small JSON Schema (draft 2020-12) validator for exactly the keywords the schemas Headrace publishes for data it
exchanges use: the schema of graph.json (docs/graph-json/graph-v1.schema.json, ruling F6 of brief r0-graph) and the
schema of the answer of a second opinion (core_second_opinion_answer, the designer's answer 40), which Headrace holds
every answer to. The schema of graph.json uses pattern too (its generator string, the designer's answer P5). Headrace has no JSON Schema library among its dependencies and gets none. It moved here from the test
suite when the program first needed it; it imports nothing of Headrace, so every layer may use it.

errors(instance, schema) first checks the schema itself, raising SchemaError for a keyword outside KEYWORDS, a
malformed value of one, or a $ref that is not a local reference to one of its $defs, and then gives the list of what
the instance breaks, each as "<place in the instance>: <what>" (an empty list for a valid instance). Equality and
types follow JSON: 1 and 1.0 are equal, true is no number, and 1.0 is an integer. A pattern is searched for, as
ECMA-262 has it, and an unescaped $ at its end is the end of the string (Python's $ also matches before a final line
break).
"""
import math
import re
from typing import Any, Dict, List

DRAFT = "https://json-schema.org/draft/2020-12/schema"
KEYWORDS = frozenset({"$schema", "$id", "title", "description", "type", "properties", "required",
                      "additionalProperties", "items", "enum", "const", "minimum", "$defs", "$ref",
                      "maxItems", "minLength", "maxLength",  # the three the answer of a second opinion adds
                      "pattern"})  # the generator string of graph.json
# The keywords whose value is a count: an integer that is not negative
_COUNTS = ("maxItems", "minLength", "maxLength")
TYPES = ("object", "array", "string", "number", "integer", "boolean", "null")
REF_PREFIX = "#/$defs/"


class SchemaError(ValueError):
    """The schema uses a keyword outside KEYWORDS or a malformed value of one"""


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_type(value: Any, name: str) -> bool:
    if name == "integer":
        return _number(value) and (isinstance(value, int) or (math.isfinite(value) and value.is_integer()))
    return {"object": isinstance(value, dict), "array": isinstance(value, list), "string": isinstance(value, str),
            "number": _number(value), "boolean": isinstance(value, bool), "null": value is None}[name]


def json_equal(a: Any, b: Any) -> bool:
    """Equality as JSON has it: numbers by value, true and false apart from numbers, arrays and objects member-wise"""
    if _number(a) and _number(b):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(json_equal(a[key], b[key]) for key in a)
    return type(a) is type(b) and a == b


def _schemas(node: Dict) -> List[Any]:
    """The subschemas of one schema node"""
    found = list(node.get("properties", {}).values()) + list(node.get("$defs", {}).values())
    found += [node[key] for key in ("items", "additionalProperties") if isinstance(node.get(key), dict)]
    return found


def _pattern(text: str) -> "re.Pattern[str]":
    """The compiled pattern, a final unescaped $ read as the end of the string (ECMA-262)"""
    body = text[:-1]
    if text.endswith("$") and (len(body) - len(body.rstrip("\\"))) % 2 == 0:
        text = body + r"\Z"
    return re.compile(text)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SchemaError(message)


def _check_annotations(node: Dict) -> None:
    _require(node.get("$schema", DRAFT) == DRAFT, f"$schema must be {DRAFT}")
    ident = node.get("$id", "name")
    _require(isinstance(ident, str) and "://" not in ident and not ident.startswith(("/", "#")),
             "$id must be a relative name")
    _require(all(isinstance(node.get(key, ""), str) for key in ("title", "description")),
             "title and description must be strings")


def _check_node(node: Any, root: Dict) -> None:
    _require(isinstance(node, dict), f"a schema must be an object: {node!r}")
    unknown = sorted(set(node) - KEYWORDS)
    _require(not unknown, f"keywords outside the subset: {unknown}")
    _check_annotations(node)
    kinds = node.get("type", "object")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    _require(bool(kinds) and all(kind in TYPES for kind in kinds), f"unknown type: {node.get('type')!r}")
    for key in ("properties", "$defs"):
        _require(isinstance(node.get(key, {}), dict), f"{key} must be an object")
    required = node.get("required", [])
    _require(isinstance(required, list) and all(isinstance(name, str) for name in required),
             "required must be an array of strings")
    _require(isinstance(node.get("additionalProperties", True), (bool, dict)), "additionalProperties: bool or schema")
    _require(isinstance(node.get("enum", [None]), list) and node.get("enum", [None]) != [], "enum: non-empty array")
    _require(_number(node.get("minimum", 0)), "minimum must be a number")
    for key in _COUNTS:
        _require(isinstance(node.get(key, 0), int) and not isinstance(node.get(key, 0), bool) and node.get(key, 0) >= 0,
                 f"{key} must be an integer that is not negative")
    if "pattern" in node:
        _require(isinstance(node["pattern"], str), "pattern must be a string")
        try:
            _pattern(node["pattern"])
        except re.error:
            raise SchemaError(f"not a regular expression: {node['pattern']!r}") from None
    if "$ref" in node:
        ref = node["$ref"]
        _require(isinstance(ref, str) and ref.startswith(REF_PREFIX)
                 and ref[len(REF_PREFIX):] in root.get("$defs", {}), f"not a local reference to a $defs entry: {ref!r}")
    for child in _schemas(node):
        _check_node(child, root)


def _object_errors(instance: Dict, node: Dict, root: Dict, where: str) -> List[str]:
    found = [f"{where or '/'}: required property {name} is missing" for name in node.get("required", [])
             if name not in instance]
    properties, extra = node.get("properties", {}), node.get("additionalProperties", True)
    for key, value in instance.items():
        if key in properties:
            found += _errors(value, properties[key], root, f"{where}/{key}")
        elif extra is False:
            found.append(f"{where or '/'}: property {key} is not allowed")
        elif isinstance(extra, dict):
            found += _errors(value, extra, root, f"{where}/{key}")
    return found


def _errors(instance: Any, node: Dict, root: Dict, where: str) -> List[str]:
    place = where or "/"
    found = []
    if "$ref" in node:
        found += _errors(instance, root["$defs"][node["$ref"][len(REF_PREFIX):]], root, where)
    if "type" in node:
        kinds = node["type"] if isinstance(node["type"], list) else [node["type"]]
        if not any(_is_type(instance, kind) for kind in kinds):
            return found + [f"{place}: not of type {' or '.join(kinds)}"]
    if "enum" in node and not any(json_equal(instance, value) for value in node["enum"]):
        found.append(f"{place}: not one of {node['enum']}")
    if "const" in node and not json_equal(instance, node["const"]):
        found.append(f"{place}: not {node['const']!r}")
    if "minimum" in node and _number(instance) and instance < node["minimum"]:
        found.append(f"{place}: less than {node['minimum']}")
    if isinstance(instance, str):  # the length of a string: its characters
        if len(instance) < node.get("minLength", 0):
            found.append(f"{place}: shorter than {node['minLength']} characters")
        if "maxLength" in node and len(instance) > node["maxLength"]:
            found.append(f"{place}: longer than {node['maxLength']} characters")
        if "pattern" in node and not _pattern(node["pattern"]).search(instance):
            found.append(f"{place}: does not match {node['pattern']}")
    if isinstance(instance, dict):
        found += _object_errors(instance, node, root, where)
    if isinstance(instance, list) and len(instance) > node.get("maxItems", len(instance)):
        found.append(f"{place}: more than {node['maxItems']} items")
    if isinstance(instance, list) and "items" in node:
        for number, item in enumerate(instance):
            found += _errors(item, node["items"], root, f"{where}/{number}")
    return found


def errors(instance: Any, schema: Dict) -> List[str]:
    """What instance breaks of schema (an empty list for a valid instance); SchemaError for a schema outside the subset"""
    _check_node(schema, schema)
    return _errors(instance, schema, schema, "")
