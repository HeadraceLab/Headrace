"""
MCP answer - the keys the server adds to a tool's answer after the serialiser, and the one exit of a tool's answer

SESSION_KEYS (the design of the tools' result schemas, lack 6): each key the session adds (the note of a rules file
changed since the session read it, the notes of a file that cannot be loaded or that the session loads again, the root
of a nested checkout), with its kind (core_result_kinds) and the tools that can carry it, derived (carriers); the
modules that add a key take its name from here, and the schema of a tool that checks declares the keys it can carry,
optional (output_schema: the schema the MCP layer gives for a tool's result).

The one exit of a tool's answer (step 7, finding 5): tool_result makes the envelope of every answer of tools/call (the
tool's answer and the answer of a closed root), and listed the entries of tools/list, each less the fields of the
protocol the session is not given (PROTOCOL_FIELDS, read by both: the field's first version, and its switch,
HEADRACE_STRUCTURED_RESULTS for the result's schema and its data). A tool that checks declares outputSchema after
inputSchema, and its answer that is no error carries structuredContent, the parsed text, after content and isError
(step 8); dumps_json is the server's one JSON writer.
"""
import json
import math
from typing import Any, Dict, FrozenSet, List, Mapping, NamedTuple, Optional, Tuple

from .core_result_schema import tools_with_a_result
from .mcp_switches import STRUCTURED_RESULTS, switch
from .tools.argument_rows import ROWS, TOOLS

RULES_NOTE, NOTES, PROJECT_PATH = "rules_file_note", "notes", "project_path"
# The tools that check code against the rules, by the property of the result table (a structured row answers them;
# core_result_schema), and the two that show the enforcement layer's settings (status and configuration)
NOTED_TOOLS = frozenset(tools_with_a_result()) | {"enforcement_status", "enforcement_config"}
# The tools a nested checkout answers: those with an argument that names the checked file (mcp_roots.PATH_ARGUMENTS)
NESTED_TOOLS = frozenset(row.tool for row in ROWS if row.checked_file)


# Every tool: notes may reach any tool's answer (the data tools while a file cannot be loaded, mcp_notes, and any tool's
# next answer after the session loads a file again, mcp_retry)
EVERY_TOOL = frozenset(tool.name for tool in TOOLS)


class SessionKey(NamedTuple):
    key: str
    kind: str
    carried_by: FrozenSet[str]  # the tools whose answers can carry it, derived (read by carriers)


SESSION_KEYS: Tuple[SessionKey, ...] = (
    SessionKey(RULES_NOTE, "str", NOTED_TOOLS | NESTED_TOOLS),
    SessionKey(NOTES, "list of str", EVERY_TOOL),
    SessionKey(PROJECT_PATH, "str", NESTED_TOOLS),
)
_BY_KEY = {row.key: row for row in SESSION_KEYS}


def carriers(key: str) -> FrozenSet[str]:
    """The tools whose answers can carry the session key (its row's column)"""
    return _BY_KEY[key].carried_by


def declares_a_schema(tool: str) -> bool:
    """Whether the tool declares the schema of its result: a tool that checks"""
    from .tools.argument_resolver import checking_tools
    return tool in checking_tools()


def output_schema(tool: str) -> Optional[Dict]:
    """The schema of the result of a tool that checks (core_result_schema; tools.argument_resolver.checking_tools) with
    the session keys the tool can carry as optional properties, each its kind's fragment; None for any other tool"""
    from .core_result_kinds import FILE, fragment
    from .core_result_schema import result_schema
    if not declares_a_schema(tool):
        return None
    schema = result_schema(tool)
    schema["properties"].update({row.key: fragment(row.kind, FILE) for row in SESSION_KEYS if tool in carriers(row.key)})
    return schema


# ---------- The one exit of an answer ----------

# The fields of the protocol that a tools/list entry or an answer may carry, each with the first version that knows it
# (None: every version the server negotiates) and the switch that turns it off for the server process (None: none);
# one gate of two conditions (given): a session that negotiated an older version is given none of them, as the
# progress message is gated (mcp_progress), and a field whose switch is off goes to no session. A call without a
# session is read as the newest version
class ProtocolField(NamedTuple):
    first: Optional[str]
    switch: Optional[str] = None


PROTOCOL_FIELDS: Dict[str, ProtocolField] = {
    "annotations": ProtocolField(None),
    "outputSchema": ProtocolField("2025-06-18", STRUCTURED_RESULTS),
    "structuredContent": ProtocolField("2025-06-18", STRUCTURED_RESULTS),
}


def given(field: str, version: Optional[str]) -> bool:
    """Whether a session of version is given the field: its version knows it, and its switch is on"""
    row = PROTOCOL_FIELDS.get(field)
    if row is None:
        return True
    known = row.first is None or version is None or version >= row.first
    return known and (row.switch is None or switch(row.switch, True))


def _entry(name: str, tool: Any) -> Dict:
    """A tool's entry of the newest version: its schema, with the result's schema after inputSchema (a tool that
    checks)"""
    entry: Dict = {"name": name}
    for key, value in tool.get_schema().items():
        entry[key] = value
        if key == "inputSchema":
            schema = output_schema(name)
            if schema is not None:
                entry["outputSchema"] = schema
    return entry


def listed(tools_registry: Mapping[str, Any], version: Optional[str]) -> List[Dict]:
    """The entries of tools/list: each tool's name and schema, less the protocol fields the session is not given"""
    return [{key: value for key, value in _entry(name, tool).items() if given(key, version)}
            for name, tool in tools_registry.items()]


def _finite(value: Any) -> Any:
    """Replace NaN / Infinity with None: JSON has no such values."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {(str(k) if isinstance(k, float) and not math.isfinite(k) else k): _finite(v)
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    return value


def dumps_json(obj: Any, **kwargs) -> str:
    """Strict JSON serialization: NaN / Infinity in the result are written as null."""
    try:
        return json.dumps(obj, allow_nan=False, **kwargs)
    except ValueError:
        return json.dumps(_finite(obj), allow_nan=False, **kwargs)


def tool_result(tool_name: str, result: Any, is_error: bool, version: Optional[str] = None) -> Dict:
    """The result of a tools/call request: the answer as text (indented JSON, a value JSON has not as its str), and
    isError; an answer that cannot be serialised is a tool error that says so. An answer that is no error, of a tool
    that declares the result's schema, carries after them the same object as data, json.loads of the very text sent
    (P1), where the session is given structuredContent; an error answer never does (P3)"""
    from .log import write_log
    try:
        text = dumps_json(result, indent=2, ensure_ascii=False, default=str)
    except (TypeError, ValueError, RecursionError) as e:
        write_log(f"Tool {tool_name} result not serializable: {type(e).__name__}: {e}")
        text = dumps_json({"error": f"tool result cannot be serialized: {type(e).__name__}"}, ensure_ascii=False)
        is_error = True
    found: Dict = {"content": [{"type": "text", "text": text}], "isError": is_error}
    if not is_error and given("structuredContent", version) and declares_a_schema(tool_name):
        data = json.loads(text)
        if isinstance(data, dict):
            found["structuredContent"] = data
    return found
