"""A small validator of the subset of JSON Schema (draft 2020-12) that headrace.config_schema emits, for the tests that
hold the schema to the loaders (no schema validator is a dependency of Headrace or of its tests). KEYWORDS is the
subset: tests/test_config_schema.py holds every schema the generator writes to it, so a keyword the generator starts
to use fails there until this validator learns it."""
import math
import re

# The keywords the generator may write: those this validator checks, and the annotations it reads past
ANNOTATIONS = frozenset(("$schema", "$defs", "title", "description", "default", "format", "deprecated"))
ASSERTIONS = frozenset(("$ref", "type", "enum", "properties", "additionalProperties", "required", "items", "minItems",
                        "maxItems",
                        "minimum", "maximum", "minLength", "maxLength", "pattern", "anyOf", "propertyNames",
                        "contains", "patternProperties"))
KEYWORDS = ANNOTATIONS | ASSERTIONS
# The names of the JSON types
TYPES = ("object", "array", "string", "boolean", "integer", "number", "null")


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def type_of(value, name: str) -> bool:
    """Whether value is of the JSON type name (an integer is a number with no fractional part, draft 2020-12)"""
    return {
        "object": lambda: isinstance(value, dict),
        "array": lambda: isinstance(value, list),
        "string": lambda: isinstance(value, str),
        "boolean": lambda: isinstance(value, bool),
        "integer": lambda: (_is_number(value) and (isinstance(value, int) or (math.isfinite(value)
                                                                               and value.is_integer()))),
        "number": lambda: _is_number(value),
        "null": lambda: value is None,
    }[name]()


def same(left, right) -> bool:
    """JSON equality: true and 1 differ, 1 and 1.0 do not"""
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(same(left[key], right[key]) for key in left)
    return type(left) is type(right) and left == right or (_is_number(left) and _is_number(right) and left == right)


def errors(schema, value, root=None, where: str = "$") -> list:
    """The places where value does not validate against schema (root: the document that $ref points into); [] when it
    validates"""
    root = schema if root is None else root
    if schema is True or schema == {}:
        return []
    if schema is False:
        return [f"{where}: no value is allowed here"]
    unknown = set(schema) - KEYWORDS
    assert not unknown, f"keywords outside the subset: {sorted(unknown)}"
    found = []
    for keyword in schema:
        if keyword in ASSERTIONS:
            found += _CHECKS[keyword](schema, value, root, where)
    return found


def _ref(schema, value, root, where):
    target = root
    for part in schema["$ref"].removeprefix("#/").split("/"):
        target = target[part]
    return errors(target, value, root, where)


def _type(schema, value, root, where):
    names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
    return [] if any(type_of(value, name) for name in names) else [f"{where}: not of the type {names}"]


def _enum(schema, value, root, where):
    return [] if any(same(value, item) for item in schema["enum"]) else [f"{where}: {value!r} is none of the values"]


def _properties(schema, value, root, where):
    if not isinstance(value, dict):
        return []
    return [error for name, sub in schema["properties"].items() if name in value
            for error in errors(sub, value[name], root, f"{where}.{name}")]


def _matched(schema, name) -> bool:
    """Whether a property name matches a pattern of patternProperties (searched, as ECMA-262 does)"""
    return any(re.search(pattern, name) for pattern in schema.get("patternProperties", {}))


def _additional(schema, value, root, where):
    if not isinstance(value, dict):
        return []
    known = schema.get("properties", {})
    return [error for name in value if name not in known and not (isinstance(name, str) and _matched(schema, name))
            for error in errors(schema["additionalProperties"], value[name], root, f"{where}.{name}")]


def _pattern_properties(schema, value, root, where):
    if not isinstance(value, dict):
        return []
    return [error for pattern, sub in schema["patternProperties"].items() for name in value
            if isinstance(name, str) and re.search(pattern, name)
            for error in errors(sub, value[name], root, f"{where}.{name}")]


def _required(schema, value, root, where):
    if not isinstance(value, dict):
        return []
    return [f"{where}: {name} is required" for name in schema["required"] if name not in value]


def _items(schema, value, root, where):
    if not isinstance(value, list):
        return []
    return [error for index, item in enumerate(value) for error in errors(schema["items"], item, root,
                                                                         f"{where}[{index}]")]


def _min_items(schema, value, root, where):
    return [f"{where}: fewer items than {schema['minItems']}"] if isinstance(value, list) and len(
        value) < schema["minItems"] else []


def _max_items(schema, value, root, where):
    return [f"{where}: more items than {schema['maxItems']}"] if isinstance(value, list) and len(
        value) > schema["maxItems"] else []


def _minimum(schema, value, root, where):
    return [f"{where}: below {schema['minimum']}"] if _is_number(value) and not value >= schema["minimum"] else []


def _maximum(schema, value, root, where):
    return [f"{where}: above {schema['maximum']}"] if _is_number(value) and not value <= schema["maximum"] else []


def _min_length(schema, value, root, where):
    return [f"{where}: shorter than {schema['minLength']}"] if isinstance(value, str) and len(
        value) < schema["minLength"] else []


def _max_length(schema, value, root, where):
    return [f"{where}: longer than {schema['maxLength']}"] if isinstance(value, str) and len(
        value) > schema["maxLength"] else []


def _pattern(schema, value, root, where):
    return [f"{where}: does not match {schema['pattern']}"] if isinstance(value, str) and not re.search(
        schema["pattern"], value) else []


def _any_of(schema, value, root, where):
    if any(not errors(sub, value, root, where) for sub in schema["anyOf"]):
        return []
    return [f"{where}: matches none of the alternatives"]


def _property_names(schema, value, root, where):
    if not isinstance(value, dict):
        return []
    return [error for name in value for error in errors(schema["propertyNames"], name, root, f"{where} key {name!r}")]


def _contains(schema, value, root, where):
    if not isinstance(value, list) or any(not errors(schema["contains"], item, root, where) for item in value):
        return []
    return [f"{where}: no item matches"]


_CHECKS = {"$ref": _ref, "type": _type, "enum": _enum, "properties": _properties, "additionalProperties": _additional,
           "required": _required, "items": _items, "minItems": _min_items, "maxItems": _max_items, "minimum": _minimum, "maximum": _maximum,
           "minLength": _min_length, "maxLength": _max_length, "pattern": _pattern, "anyOf": _any_of,
           "propertyNames": _property_names, "contains": _contains, "patternProperties": _pattern_properties}
assert set(_CHECKS) == ASSERTIONS


def keywords_used(schema) -> set:
    """Every keyword a schema document uses, at any depth (the names under properties and $defs are names, not
    keywords)"""
    found = set()
    if isinstance(schema, dict):
        for keyword, sub in schema.items():
            found.add(keyword)
            if keyword in ("properties", "$defs", "patternProperties"):
                for inner in sub.values():
                    found |= keywords_used(inner)
            elif keyword in ("anyOf",):
                for inner in sub:
                    found |= keywords_used(inner)
            elif keyword in ("items", "additionalProperties", "propertyNames", "contains"):
                found |= keywords_used(sub)
    return found
