"""The format number of the graph.json Headrace exports (docs/GRAPH_JSON.md): the writer puts it in the graph object
beside generator and version, and the reader compares a file's number with its own.

Within one format number no attribute is removed or renamed and none changes its meaning; attributes may be added,
and a reader ignores the ones it does not know; any other change raises the number.
"""
import json
import math
from typing import Any, Optional

GRAPH_JSON_FORMAT = 1
FORMAT_KEY = "format"
SHOWN_MAX_LENGTH = 40


def readable_format(value: Any) -> bool:
    """Whether a file's format number is one this reader reads: a whole number from 1 up to GRAPH_JSON_FORMAT (1.0 is
    the whole number 1, as JSON has it; true and false are no numbers)"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if isinstance(value, float) and not (math.isfinite(value) and value.is_integer()):
        return False
    return 1 <= value <= GRAPH_JSON_FORMAT


def _shown(value: Any) -> str:
    """The format as the note names it: the JSON text of a number, a string, true, false or null (escaped to one line
    and cut at SHOWN_MAX_LENGTH characters), "an array" or "an object" for the others"""
    if isinstance(value, list):
        return "an array"
    if isinstance(value, dict):
        return "an object"
    text = json.dumps(value)
    return text if len(text) <= SHOWN_MAX_LENGTH else text[:SHOWN_MAX_LENGTH] + "..."


def format_note(graph: Any, generator: str) -> Optional[str]:
    """The note due for a file whose graph object names generator (Headrace's own) and carries a format this reader
    does not read; None for no format, a format it reads, and a file of another generator"""
    if not isinstance(graph, dict) or graph.get("generator") != generator or FORMAT_KEY not in graph:
        return None
    if readable_format(graph[FORMAT_KEY]):
        return None
    return (f"graph.json format {_shown(graph[FORMAT_KEY])} is not one this Headrace reads (the highest it reads is "
            f"{GRAPH_JSON_FORMAT}), so the file was read as a file of another tool: every link counts and its cycle "
            "marks are ignored")
