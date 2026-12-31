"""The schema of the result of an MCP tool that checks, generated from the result table and nothing else (the design of
the tools' result schemas, part 2): the rows (core_result_fields: FIELDS, ENTRY_POINTS, OWN_KEYS), the layouts
(core_result_layouts: LAYOUTS, ANSWERS, PARTS, ADDED, MAY_BE_ABSENT) and the kinds (core_result_kinds). It names no
field, no key and no tool: a new row is in the schema without an edit here.

The rule: the schema of a tool is the union of the layouts of its entry-point rows (mcp.<tool>, mcp.<tool>.<form>)
that are no error layout (one that names the own key error) and no part of an answer. Each slot gives one property:
a field row its kind's fragment with the rows below it, an own key its kind's, a slot that builds a part the schema
of the part's layout, whose slots are read as the rows of the part. A key is required at the top level when every
such layout names it and it always has a value there; inside an object a row is required when its condition is ALWAYS
or the object's own, and it is not on_some. The root holds type, properties and required only; nowhere
additionalProperties false or enum (the lead's ruling L5).
"""
from typing import Dict, Iterable, List, Optional, Tuple

from headrace.core_result_fields import (ALWAYS, BOTH, BY_PATH, ENTRY_POINTS, FIELDS, OWN_KEYS, PARTIAL_RETURNS,
                                       Field)
from headrace.core_result_kinds import (FILE, LIMIT_VALUE_KINDS, MAP_OF_LIMITS, fragment, kind_in)
from headrace.core_result_layouts import ADDED, ANSWERS, MAY_BE_ABSENT, PARTS, spliced

MCP = "mcp."
ERROR_KEY = "error"


def entries_of(tool: str) -> Tuple[Tuple[str, str], ...]:
    """(scope, entry point) of every structured row of the result table that is the MCP tool's answer"""
    return tuple((entry.scope, entry.name) for entry in ENTRY_POINTS if entry.structured
                 and entry.name.startswith(MCP) and entry.name[len(MCP):].split(".")[0] == tool)


def tools_with_a_result() -> Tuple[str, ...]:
    """The MCP tools a structured row of the result table answers, in the table's order"""
    return tuple(dict.fromkeys(entry.name[len(MCP):].split(".")[0] for entry in ENTRY_POINTS
                               if entry.structured and entry.name.startswith(MCP)))


def _keys(layout: str) -> List[str]:
    return [name.partition("@")[0] for name in spliced(layout)]


def is_error_layout(layout: str) -> bool:
    """Whether the layout answers an error: it names the own key error"""
    return ERROR_KEY in _keys(layout)


def answer_slots(scope: str, entry: str) -> List[Tuple[str, ...]]:
    """The slots of each answer of an entry point that is no error: a layout of its answers that is no part and no
    error, with the slots of the layouts an answer adds after it (ADDED)"""
    layouts = [layout for layout in ANSWERS[(scope, entry)] if layout not in PARTS.values()]
    added = [layout for layout in layouts if layout in ADDED]
    return [spliced(layout) + tuple(slot for extra in added for slot in spliced(extra))
            for layout in layouts if layout not in added and not is_error_layout(layout)]


class _Reader:
    """What a schema is read in: the scope, and the rows a partial entry point returns (None: every row)"""

    def __init__(self, scope: str, kept: Optional[Iterable[str]]):
        self.scope, self.kept = scope, None if kept is None else set(kept)

    def rows_below(self, base: str) -> List[Field]:
        """The rows directly below base (base.x) in the scope"""
        return [field for field in FIELDS if field.scope in (self.scope, BOTH) and field.path.startswith(f"{base}.")
                and "." not in field.path[len(base) + 1:] and (self.kept is None or field.path in self.kept)]

    def row(self, path: str) -> Dict:
        """The schema of a field row: its kind's fragment with the rows below it"""
        field = BY_PATH[path]
        node = fragment(field.type, self.scope)
        kind = kind_in(field.type, self.scope)
        if kind == "list" and self.rows_below(f"{path}[]"):
            node["items"] = self.rows(f"{path}[]", field.when)
        elif kind == "dict" and self.rows_below(path):
            node.update(self.rows(path, field.when))
        elif kind == MAP_OF_LIMITS:
            node["additionalProperties"] = _limits(path)
        return node

    def rows(self, base: str, when: str) -> Dict:
        """An object of the rows below base, those present whenever it is required"""
        below = self.rows_below(base)
        found = {"type": "object", "properties": {field.path.rsplit(".", 1)[1]: self.row(field.path) for field in below}}
        # on_some says a key is one of only some of a list's items: it makes a row optional directly in an item
        required = [field.path.rsplit(".", 1)[1] for field in below
                    if field.when in (ALWAYS, when) and not (field.on_some and base.endswith("[]"))]
        return {**found, **({"required": required} if required else {})}

    def slot(self, name: str, prefix: str) -> Tuple[Dict, bool]:
        """(the schema of a slot read under prefix, whether it always has a value)"""
        key, _, how = name.partition("@")
        path = f"{prefix}{key}" if f"{prefix}{key}" in BY_PATH else key
        own = how == "own" or path not in BY_PATH
        always = name not in MAY_BE_ABSENT and (own or (BY_PATH[path].when == ALWAYS and not BY_PATH[path].on_some))
        if name in PARTS:
            inner = f"{path}[]." if not own and kind_in(BY_PATH[path].type, self.scope) == "list" else f"{key}."
            part = self.part(PARTS[name], inner)
            return ({"type": "array", "items": part} if inner.endswith("[].") else part), always
        if not own:
            return self.row(path), always
        held = OWN_KEYS.get(f"{prefix}{key}") or OWN_KEYS[key]
        node = fragment(held.kind, self.scope)
        if held.holds in BY_PATH:
            node["items"] = self.rows(f"{held.holds}[]", BY_PATH[held.holds].when)
        return node, always

    def part(self, layout: str, prefix: str) -> Dict:
        return self.object([spliced(layout)], prefix)

    def object(self, answers: List[Tuple[str, ...]], prefix: str = "") -> Dict:
        """The union of answers (each a tuple of slots): a property per key in the order of first appearance,
        required when every answer has it always"""
        properties: Dict[str, Dict] = {}
        always: Dict[str, List[bool]] = {}
        for slots in answers:
            seen = {}
            for name in slots:
                key = name.partition("@")[0]
                node, has = self.slot(name, prefix)
                properties.setdefault(key, node)
                seen[key] = seen.get(key, False) or has
            for key in properties:
                always.setdefault(key, []).append(seen.get(key, False))
        required = [key for key in properties if len(always[key]) == len(answers) and all(always[key])]
        return {"type": "object", "properties": properties, **({"required": required} if required else {})}


def _limits(path: str) -> Dict:
    """The value of a map of limits: an object of the rows of the parent a file's result has whose kind is a limit
    (LIMIT_VALUE_KINDS), none required, since an entry holds only the limits with an effect for its key"""
    parent = path.rsplit(".", 1)[0]
    reader = _Reader(FILE, None)
    rows = [field for field in reader.rows_below(parent) if kind_in(field.type, FILE) in LIMIT_VALUE_KINDS]
    return {"type": "object", "properties": {field.path.rsplit(".", 1)[1]: reader.row(field.path) for field in rows}}


def result_schema(tool: str) -> Optional[Dict]:
    """The schema of the result of the MCP tool (an answer that is no error), None for a tool no row of the result
    table answers"""
    entries = entries_of(tool)
    if not entries:
        return None
    scopes = {scope for scope, _ in entries}
    if len(scopes) != 1:
        raise ValueError(f"the rows of {tool} are of more than one scope: {sorted(scopes)}")
    kept = [PARTIAL_RETURNS[entry] for _, entry in entries if entry in PARTIAL_RETURNS]
    reader = _Reader(scopes.pop(), [path for paths in kept for path in paths] if kept else None)
    return reader.object([slots for scope, entry in entries for slots in answer_slots(scope, entry)])
