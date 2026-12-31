"""
Graph validate - whether one file is graph.json format 1 (the second-opinion design's section 5 with the designer's
answers P5, P6 and A4): the helper of a program that writes graph.json for Headrace to read

validate(path, shown) reads the one file named and nothing else, writes nothing, and checks in order: the file exists
and is a regular file; it is not above GRAPH_JSON_MAX_BYTES; it is JSON in UTF-8 (a byte-order mark accepted, as by the
readers; NaN and Infinity, which are no JSON, are refused); it is valid against the schema of format 1
(graph_json_schema.SCHEMA, the published docs/graph-json/graph-v1.schema.json); and the three rules of the format's
document that a schema cannot state. The result is the command's JSON output: the problems are the first MAX_SHOWN, and
problems_total counts them all. Nothing of a producer's graph is used by the checks.

A breach of the schema is said in the design's words (`links[14].relation: is 'calls', not one of contains, imports`):
breach_words rewords the validator's message, whose words stay as they are for the answers of a second opinion, with
the value the file holds. A value is shown as JSON writes it, a string in single quotes, cut at SHOWN_MAX_LENGTH
characters with "..." (graph_json_format's cut), its control and format characters escaped (visible); an object or an
array is named by its kind. A kind of breach the graph schema does not use keeps the validator's words.
"""
import ast
import itertools
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from .graph_json import HEADRACE_GENERATOR, MARK_KEY
from .graph_json_schema import SCHEMA
from .graph_json_format import SHOWN_MAX_LENGTH
from .json_schema_subset import errors
from .repository_files import FILE_KINDS, read_repository_file
from .repository_files import TOO_LARGE as REFUSED_TOO_LARGE
from .safe_io import error_reason, path_is_file
from .unsearchable import CANNOT_TELL, presence
from .visible import visible

# The largest file the command reads: one above it is refused with one problem, before it is read (A4)
GRAPH_JSON_MAX_BYTES = FILE_KINDS["graph_json_validate"].cap
MAX_SHOWN = 50
# The deepest a file may nest, arrays and objects counted together: the value of the MCP server's limit on a message
# (mcp_input.MAX_NESTING, ruling C1 of 2026-11-22), for the same reason: where the json module stops depends on the
# interpreter's version (3.10 and 3.11 stop below 1,000), and the answer must not. Measured on the text, without
# recursion, before the parser sees it
MAX_NESTING = 500
_STRING = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*\\?"?', re.DOTALL)  # a string, or one that never closes
_NOT_A_BRACKET = re.compile(r"[^\[\]{}]+")
_DEPTH_STEPS = {"[": 1, "{": 1, "]": -1, "}": -1}
TOP_LEVEL = "top level"  # the place of the top-level object (the readers' word: "graph.json top level")
# The kinds of outcome (the design's table), which the command line prints each in its own form
VALID, NOT_VALID, UNREADABLE, TOO_LARGE, TOO_DEEP = "valid", "not valid", "unreadable", "too large", "too deep"
_AT_THE_FILE = (TOO_LARGE, TOO_DEEP)  # the refusals of A4 and of the nesting limit: one problem at the file
# The summary keys that echo the file's graph object, each shown only when the schema allows its value
_ECHOED = ("format", "generator")
MARK_NOTE = "generator '{generator}': Headrace's readers count every link of this file and ignore its cycles marks"


def _result(shown: str, data: Any = None, problems: Optional[List[Dict]] = None) -> Dict[str, Any]:
    graph = data.get("graph") if isinstance(data, dict) else None
    graph = graph if isinstance(graph, dict) else {}
    counts = {key: len(data[key]) if isinstance(data, dict) and isinstance(data.get(key), list) else None
              for key in ("nodes", "links")}
    problems = problems or []
    refused = {problem["at"] for problem in problems}
    echoed = {key: None if f"graph.{key}" in refused else graph.get(key) for key in _ECHOED}
    return {"file": shown, "valid": not problems, **echoed, **counts, "problems": problems[:MAX_SHOWN],
            "problems_total": len(problems), "notes": []}


def _file_problem(shown: str, message: str, kind: str = UNREADABLE) -> Tuple[str, Dict[str, Any]]:
    """The outcome of a file that cannot be checked: one problem, without a place (outcome 3) or at the file (A4)"""
    return kind, _result(shown, problems=[{"at": shown if kind in _AT_THE_FILE else None, "message": message}])


def _no_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def _too_large(shown: str, size: Optional[int]) -> Tuple[str, Dict[str, Any]]:
    """The one problem of a file above the cap (A4): at the file, its size and the cap"""
    if size is None:  # grown past the limit since it was measured
        return _file_problem(shown, f"is above the limit of {GRAPH_JSON_MAX_BYTES} bytes", TOO_LARGE)
    return _file_problem(shown, f"is {size} bytes, above the limit of {GRAPH_JSON_MAX_BYTES} bytes", TOO_LARGE)


def nested_deeper(text: str, limit: int = MAX_NESTING) -> bool:
    """Whether the brackets of text nest deeper than limit outside its strings, in one pass without recursion (counted
    only when the text holds more opening brackets than limit)"""
    if text.count("[") + text.count("{") <= limit:
        return False
    brackets = _NOT_A_BRACKET.sub("", _STRING.sub("", text))
    return any(depth > limit for depth in itertools.accumulate(map(_DEPTH_STEPS.__getitem__, brackets)))


def _too_deep(shown: str) -> Tuple[str, Dict[str, Any]]:
    return _file_problem(shown, f"is nested more than {MAX_NESTING} levels", TOO_DEEP)


def _size(path: str) -> int:
    return os.stat(path).st_size


def _load(path: str, shown: str):
    """(the file's data, None), or (None, the outcome that refuses it)"""
    told = presence(path)  # whether it is there cannot be told: every reader of graph.json's sentence (IT-2, H5)
    if told.answer == CANNOT_TELL:
        return None, _file_problem(shown, f"graph.json cannot be read: {visible(shown)} ({visible(told.reason)})")
    try:
        if not path_is_file(path):
            return None, _file_problem(shown, f"graph.json does not exist: {visible(shown)}")
        size = _size(path)
        if size > GRAPH_JSON_MAX_BYTES:
            return None, _too_large(shown, size)
        read = read_repository_file(None, path, FILE_KINDS["graph_json_validate"]._replace(cap=GRAPH_JSON_MAX_BYTES))
        if read.refusal is not None and read.refusal.kind == REFUSED_TOO_LARGE:  # grown since it was measured
            return None, _too_large(shown, None)
        raw = read.raise_for_refusal()
        text = raw.decode("utf-8-sig")
        if nested_deeper(text):
            return None, _too_deep(shown)
        return json.loads(text, parse_constant=_no_constant), None
    except RecursionError:  # the reader's own limit, should one still be reached: the same answer
        return None, _too_deep(shown)
    except (OSError, ValueError) as error:
        reason = error_reason(error)
    return None, _file_problem(shown, f"graph.json cannot be parsed: {visible(shown)} ({visible(reason)})")


def place(pointer: str) -> str:
    """The validator's place (a JSON Pointer such as /links/14/relation) in the design's form, links[14].relation"""
    text = ""
    for part in pointer.strip("/").split("/") if pointer.strip("/") else []:
        text += f"[{part}]" if part.isdigit() else (f".{part}" if text else part)
    return text or TOP_LEVEL


_KINDS = {"object": "an object", "array": "an array", "string": "a string", "number": "a number",
          "integer": "an integer", "boolean": "a boolean", "null": "null"}
_CONTROL_PATTERN = "^[^\\u0000-\\u001f"  # the start of the generator's pattern: no control character


def shown(value: Any) -> str:
    """A value of the file as a breach names it"""
    if isinstance(value, (dict, list)):
        return _KINDS["object" if isinstance(value, dict) else "array"]
    text = value if isinstance(value, str) else json.dumps(value)
    text = text if len(text) <= SHOWN_MAX_LENGTH else text[:SHOWN_MAX_LENGTH] + "..."
    return f"'{visible(text)}'" if isinstance(value, str) else visible(text)


def _alternative(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value)


def _choices(text: str) -> str:
    """The alternatives of the validator's list (a Python list of JSON scalars) without brackets and quotes"""
    return ", ".join(_alternative(value) for value in ast.literal_eval(text))


def breach_words(message: str, value: Any) -> str:
    """The validator's message for value, in the graph command's words"""
    if message.startswith("not of type "):
        kinds = message[len("not of type "):].split(" or ")
        actual = "null" if value is None else shown(value) if isinstance(value, (dict, list)) else _KINDS[
            "boolean" if isinstance(value, bool) else "string" if isinstance(value, str) else "number"]
        return f"is {actual}, not {' or '.join(_KINDS.get(kind, kind) for kind in kinds)}"
    if message.startswith("not one of "):
        return f"is {shown(value)}, not one of {_choices(message[len('not one of '):])}"
    if message.startswith("shorter than ") or message.startswith("longer than "):
        bound = message.split()[2]
        if message.startswith("shorter"):
            return f"is {shown(value)}, {len(value)} characters, fewer than {bound}"
        return f"is {shown(value)}, {len(value)} characters, more than {bound}"
    if message.startswith("does not match ") and message[len("does not match "):].startswith(_CONTROL_PATTERN):
        return f"is {shown(value)}, which holds a control character"
    if message.startswith("not "):  # a const: the validator gives repr() of the constant
        return f"is {shown(value)}, not {shown(ast.literal_eval(message[len('not '):]))}"
    return message


def _schema_problems(data: Any) -> List[Dict[str, Any]]:
    found = []
    for error in errors(data, SCHEMA):
        pointer, message = error.split(": ", 1)
        found.append({"at": place(pointer), "message": breach_words(message, _at(data, pointer))})
    return found


def _at(data: Any, pointer: str) -> Any:
    """The value of data at the validator's place"""
    for part in pointer.strip("/").split("/") if pointer.strip("/") else []:
        data = data[int(part)] if isinstance(data, list) else data[part]
    return data


def _items(data: Any, key: str) -> List[Any]:
    value = data.get(key) if isinstance(data, dict) else None
    return value if isinstance(value, list) else []


def _id(item: Any, key: str = "id") -> Optional[str]:
    value = item.get(key) if isinstance(item, dict) else None
    return value if isinstance(value, str) else None


def rule_problems(data: Any) -> List[Dict[str, Any]]:
    """The three rules of the format's document that a schema cannot state (P6): node ids are unique, every link's
    source is the id of a file node, a contains link's target is the id of a function node; a value the schema
    already refuses for its type, and a link to a node whose kind the schema refuses, is left to the schema"""
    found: List[Dict[str, Any]] = []
    first: Dict[str, int] = {}
    kinds: Dict[str, set] = {"file": set(), "function": set(), "unknown": set()}
    for number, node in enumerate(_items(data, "nodes")):
        ident = _id(node)
        if ident is None:
            continue
        if ident in first:
            found.append({"at": f"nodes[{number}].id",
                          "message": f"'{visible(ident)}' is the id of nodes[{first[ident]}] too"})
        first.setdefault(ident, number)
        kinds[node["kind"] if node.get("kind") in ("file", "function") else "unknown"].add(ident)
    links = _items(data, "links") if isinstance(data, dict) and isinstance(data.get("nodes"), list) else []
    for number, link in enumerate(links):  # only against nodes the schema found an array
        source, target = (None if value in kinds["unknown"] else value
                          for value in (_id(link, "source"), _id(link, "target")))
        if source is not None and source not in kinds["file"]:
            found.append({"at": f"links[{number}].source",
                          "message": f"'{visible(source)}' is not the id of a file node"})
        contains = isinstance(link, dict) and link.get("relation") == "contains"
        if contains and target is not None and target not in kinds["function"]:
            found.append({"at": f"links[{number}].target",
                          "message": f"'{visible(target)}' is not the id of a function node"})
    return found


def _notes(data: Dict[str, Any]) -> List[str]:
    """The note of a valid file of another generator whose links carry cycles marks (the readers ignore them)"""
    generator = data["graph"]["generator"]
    marked = any(MARK_KEY in link for link in data["links"])
    return [MARK_NOTE.format(generator=generator)] if generator != HEADRACE_GENERATOR and marked else []


def validate(path: str, shown: Optional[str] = None) -> Tuple[str, Dict[str, Any]]:
    """The kind of outcome (VALID, NOT_VALID, UNREADABLE, TOO_LARGE) and the command's JSON output for the file at
    path (shown as the person gave it)"""
    shown = path if shown is None else shown
    data, refused = _load(path, shown)
    if refused is not None:
        return refused
    result = _result(shown, data, _schema_problems(data) + rule_problems(data))
    if result["valid"]:
        result["notes"] = _notes(data)
    return (VALID if result["valid"] else NOT_VALID), result
