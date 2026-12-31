"""
Base MCP Tool - the base class for MCP tools

Also holds two conventions the server applies to every tool:
- validate_arguments: validates the arguments against the tool's inputSchema before the call
  (the MCP specification requires servers to validate input);
- is_error_result: decides whether a tool result signals failure (maps to isError in the
  tools/call result).
"""

from typing import Any, Dict, List, Optional
from ..guard import Headrace
from ..languages import languages_text
from ..visible import FIRST_NAMED, count_noun, counted_rest, cut_text, named_then_counted, noun_for
from .argument_rows import TOOL_BY_NAME
from .argument_kinds import ABOVE, ARGUMENT_SENTENCES, BELOW, EMPTY, MISSING, NOT_A_CHOICE, WRONG_TYPE


class MCPTool:
    """Base class for MCP tools."""

    def get_tool_name(self) -> str:
        """Return the tool name."""
        raise NotImplementedError

    def get_tool_schema(self) -> Dict:
        """Return the tool schema."""
        raise NotImplementedError

    def execute_tool(self, guard: Headrace, args: Dict) -> Any:
        """Run the tool."""
        raise NotImplementedError

    # Aliases kept for the older interface
    def get_name(self) -> str:
        return self.get_tool_name()
    
    def get_schema(self) -> Dict:
        """The tool's entry in tools/list: its schema and the annotations its row derives (G-22)"""
        row = TOOL_BY_NAME.get(self.get_tool_name())
        return {**self.get_tool_schema(), **({"annotations": row.annotations()} if row else {})}
    
    def execute(self, guard: Headrace, args: Dict) -> Any:
        return self.execute_tool(guard, args)


def tool_failure(error: BaseException, project=None) -> str:
    """The error text of a tool whose run raised: the sentence of the state the error comes from (a directory that
    cannot be searched, a current directory that cannot be found: unsearchable.stated), its paths relative to the
    project (IT-2: never to the server's current directory), else "<type>: <message>" """
    from ..unsearchable import stated
    return stated(error, project) or f"{type(error).__name__}: {error}"


def is_error_result(result: Any) -> bool:
    """Whether a tool result signals failure: it has an "error" key, or "success" is False and
    action is not "blocked".

    The enforcement layer blocking a write (action "blocked") is a normal check outcome, not a
    tool failure.
    """
    if not isinstance(result, dict):
        return False
    if "error" in result:
        return True
    return result.get("success") is False and result.get("action") != "blocked"


# -- Argument validation: a small subset of JSON Schema --------------------------
# Supports type (including type arrays), enum, minimum / maximum, items, minItems / maxItems,
# properties, required and additionalProperties. integer / number reject booleans.

_TYPE_NAMES = {
    "string": "a string",
    "integer": "an integer",
    "number": "a number",
    "boolean": "a boolean",
    "object": "an object",
    "array": "an array",
    "null": "null",
}


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _matches(value: Any, expected: str) -> bool:
    actual = _json_type(value)
    if expected == "integer":
        return actual == "integer" or (actual == "number" and value.is_integer())
    if expected == "number":
        return actual in ("integer", "number")
    return actual == expected


def _same_value(a: Any, b: Any) -> bool:
    """enum comparison: type and value must both match (True does not equal 1)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    return _json_type(a) == _json_type(b) and a == b


def _join(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


# The argument names an agent uses to choose a project directory; no tool has one (ruling A8.17)
PROJECT_DIRECTORY_NAMES = ("project_root", "project_path", "working_dir", "root", "cwd")
_NEVER_BY_ARGUMENT = ("the project is chosen by HEADRACE_PROJECT or by the client's workspace root, never by a tool "
                      "argument")


# The argument error names at most this many unknown arguments of one object, each cut to _UNKNOWN_CHARS characters,
# and counts the rest (ruling R8-9): the caller's keys are not repeated without a limit. The number and the cut are
# visible's (K6): the items of one array with a problem are named and counted alike
_UNKNOWN_NAMED = FIRST_NAMED
_UNKNOWN_CHARS = 80


def _unknown(path: str, key: str, schema: Dict, tool: Optional[str]) -> str:
    """The problem of an argument the tool does not have: at the top level of a named tool's arguments with what the
    tool takes, and for a project directory name why there is none"""
    named = cut_text(key, _UNKNOWN_CHARS)
    if path or tool is None:
        return f"unknown argument: {_join(path, named)}"
    names = list(schema.get("properties") or {})
    takes = f"{tool} takes: {', '.join(names)}" if names else f"{tool} takes no arguments"
    text = f"unknown argument: {named} ({takes})"
    return f"{text}; {_NEVER_BY_ARGUMENT}" if key in PROJECT_DIRECTORY_NAMES else text


def _check(value: Any, schema: Any, path: str, problems: List[str], tool: Optional[str] = None) -> None:
    """Validate value against schema, appending problems to problems; recursion depth depends only
    on how deeply the schema is nested."""
    if not isinstance(schema, dict):
        return
    name = path or "arguments"

    declared = schema.get("type")
    types: List[str] = declared if isinstance(declared, list) else [declared]
    known = [t for t in types if t in _TYPE_NAMES]
    if known and not any(_matches(value, t) for t in known):
        expected = " or ".join(_TYPE_NAMES[t] for t in known)
        actual = _TYPE_NAMES.get(_json_type(value), _json_type(value))
        problems.append(ARGUMENT_SENTENCES[WRONG_TYPE].format(name=name, expected=expected, actual=actual))
        return

    allowed = schema.get("enum")
    if isinstance(allowed, list) and not any(_same_value(value, item) for item in allowed):
        problems.append(ARGUMENT_SENTENCES[NOT_A_CHOICE].format(name=name, choices=", ".join(repr(item) for item in allowed)))

    if _json_type(value) in ("integer", "number"):
        minimum, maximum = schema.get("minimum"), schema.get("maximum")
        if isinstance(minimum, (int, float)) and not isinstance(minimum, bool) and value < minimum:
            problems.append(ARGUMENT_SENTENCES[BELOW].format(name=name, minimum=minimum))
        if isinstance(maximum, (int, float)) and not isinstance(maximum, bool) and value > maximum:
            problems.append(ARGUMENT_SENTENCES[ABOVE].format(name=name, maximum=maximum))

    if isinstance(value, list):
        min_items, max_items = schema.get("minItems"), schema.get("maxItems")
        if isinstance(min_items, int) and len(value) < min_items:
            problems.append(ARGUMENT_SENTENCES[EMPTY].format(name=name, count=count_noun(min_items, "item")))
        if isinstance(max_items, int) and len(value) > max_items:
            problems.append(f"argument {name} must have at most {count_noun(max_items, 'item')}")
        items = schema.get("items")
        if isinstance(items, dict):
            _check_items(value, items, name, problems)

    if isinstance(value, dict):
        _check_object(value, schema, path, problems, tool)


def _check_items(value: List, items: Dict, name: str, problems: List[str]) -> None:
    """The items of an array: every item is checked; the problems of the first FIRST_NAMED items with a problem are
    named, each item's together, and the others counted (named_then_counted, row C01-5 of K6): the error does not grow
    with the array"""
    wrong: List[str] = []
    for index, item in enumerate(value):
        found: List[str] = []
        _check(item, items, f"{name}[{index}]", found)
        if found:
            wrong.append("; ".join(found))
    if wrong:
        problems.append(named_then_counted(wrong, joiner="; ", noun="item with a problem",
                                           plural="items with a problem"))


def _check_object(value: Dict, schema: Dict, path: str, problems: List[str], tool: Optional[str]) -> None:
    """The required, declared and unknown arguments of an object"""
    properties = schema.get("properties")
    properties = properties if isinstance(properties, dict) else {}
    required = schema.get("required")
    for key in required if isinstance(required, list) else []:
        if key not in value:
            problems.append(ARGUMENT_SENTENCES[MISSING].format(name=_join(path, str(key))))
    unknown = 0
    for key, item in value.items():
        if key in properties:
            _check(item, properties[key], _join(path, str(key)), problems)
        elif schema.get("additionalProperties") is False:
            unknown += 1
            if unknown <= _UNKNOWN_NAMED:
                problems.append(_unknown(path, str(key), schema, tool))
    if unknown > _UNKNOWN_NAMED:
        problems.append(counted_rest(unknown - _UNKNOWN_NAMED, "unknown argument", "unknown arguments"))


def validate_arguments(input_schema: Any, args: Any, tool: Optional[str] = None) -> Optional[str]:
    """Validate call arguments against the tool's inputSchema; return None when they pass,
    otherwise every problem found (each one names its argument).

    A schema that is not an object is not checked (there is nothing to judge by). With tool (the tool's name), an
    unknown top-level argument names what the tool takes.
    """
    if not isinstance(input_schema, dict):
        return None
    problems: List[str] = []
    _check(args, input_schema, "", problems, tool)
    return "; ".join(problems) if problems else None


def languages_log_line(guard) -> str:
    """The server log's language line: "Language: python", or with several "Languages: typescript (primary), go"."""
    names = tuple(getattr(guard, "languages", None) or (guard.language,))
    return f"{noun_for(len(names), 'Language')}: " + (guard.language if len(names) < 2 else languages_text(names))
