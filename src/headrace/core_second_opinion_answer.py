"""
Core second opinion answer - the request Headrace gives the program of a second opinion and the answer it takes (the
design of 2026-11-28, sections 2.1 and 2.2)

The request, on the program's standard input, is one JSON object in UTF-8 (request): the format, the file's
project-relative path with forward slashes, and the text as the checks read it. The text is always sent, for a file on
disk too: content about to be written and a file on disk are asked about in one way, and a file's name can never be
read as an option of the program. Nothing of the rules is sent.

The answer is exit code 0 and, on standard output, one JSON object in UTF-8 that is valid against SCHEMA, which is
published as schemas/second_opinion.answer.schema.v1.json (answer_schema_text) and printed in CONFIG.md. The schema is
strict: a key it does not name refuses the whole answer, so a later key raises the format. A provider sets four
fields of a finding (severity, message, line, suggestion); the rest is Headrace's. An answer wrong in one place is
refused whole (read gives the first breach), or a half-read provider would look as if it had answered; nothing is
guessed.
"""
import json
from typing import Any, Dict, List, Optional, Tuple

from .json_schema_subset import errors
from .visible import count_noun

FORMAT = 1
MAX_FINDINGS, MAX_TEXT = 50, 500
COPY_NAME = f"second_opinion.answer.schema.v{FORMAT}.json"
SCHEMA: Dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": COPY_NAME,
    "title": "The answer of a second opinion to Headrace (format 1)",
    "type": "object", "required": ["format", "findings"], "additionalProperties": False,
    "properties": {
        "format": {"const": FORMAT},
        "findings": {"type": "array", "maxItems": MAX_FINDINGS, "items": {
            "type": "object", "required": ["severity", "message"], "additionalProperties": False,
            "properties": {"severity": {"enum": ["error", "warning", "info"]},
                           "message": {"type": "string", "minLength": 1, "maxLength": MAX_TEXT},
                           "line": {"type": "integer", "minimum": 0},
                           "suggestion": {"type": "string", "maxLength": MAX_TEXT}}}}},
}
# The deepest nesting of brackets an answer of the schema has is three; a text nested deeper than this is no answer,
# and is refused before the JSON reader meets it
MAX_DEPTH = 32

NOTHING, NO_JSON = "nothing", "no JSON"  # what the program printed when it printed no JSON object (the reason's words)


def answer_schema_text() -> str:
    """The schema as its published copy holds it: JSON indented by two, with a trailing newline"""
    return json.dumps(SCHEMA, indent=2) + "\n"


def request(rel: str, text: str) -> bytes:
    """The request for the file rel with the text the checks read, as the bytes of the program's standard input (a
    character that is no Unicode scalar value, which UTF-8 cannot carry, is sent as U+FFFD)"""
    body = json.dumps({"format": FORMAT, "file": rel, "content": text}, ensure_ascii=False)
    return body.encode("utf-8", "replace")


def _too_deep(text: str) -> bool:
    """Whether the brackets of text nest deeper than MAX_DEPTH outside its strings (counted only when the text holds
    more opening brackets than that)"""
    if text.count("[") + text.count("{") <= MAX_DEPTH:
        return False
    depth, in_string, escaped = 0, False, False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_DEPTH:
                return True
        elif char in "]}":
            depth -= 1
    return False


def _place(pointer: str) -> str:
    """A place of the validator ("/findings/2/severity") as a person reads it ("findings[2].severity"; "" for the
    answer itself)"""
    parts = [part for part in pointer.split("/") if part]
    return "".join(f"[{part}]" if part.isdigit() else ("." if index else "") + part for index, part in enumerate(parts))


def _value_at(answer: Any, pointer: str) -> Any:
    for part in (part for part in pointer.split("/") if part):
        answer = answer[int(part)] if isinstance(answer, list) else answer[part]
    return answer


def _breach(answer: Any, error: str) -> str:
    """The first breach as the reason gives it: "<place> is <value>" for a value that is none of the allowed ones
    ("findings[2].severity is 'critical'", "format is 2"), else "<place>: <what>" ("findings[0]: property file is not
    allowed"), the answer itself named "the answer\""""
    pointer, _, what = error.partition(": ")
    place = _place(pointer) or "the answer"
    if what.startswith(("not one of ", "not ")) and not what.startswith("not of type"):
        try:
            return f"{place} is {_value_at(answer, pointer)!r}"
        except (KeyError, IndexError, ValueError, TypeError):
            pass
    return f"{place}: {what}"


def _line_breach(findings: List[Dict], text: str) -> Optional[str]:
    """The first finding whose line lies beyond the end of the text sent (a mismatch; 0 or no line: the whole file)"""
    lines = len(text.splitlines()) or 1
    for index, finding in enumerate(findings):
        if finding.get("line", 0) > lines:
            return (f"findings[{index}].line is {finding['line']}, beyond the end of the text sent "
                    f"({count_noun(lines, 'line')})")
    return None


class _Repeated(ValueError):
    """An object of the answer names a key twice (the lead's ruling on the security review, 2026-11-30: refused whole,
    since a reader that keeps one of the two would guess)"""

    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


def _pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    found: Dict[str, Any] = {}
    for key, value in pairs:
        if key in found:
            raise _Repeated(key)
        found[key] = value
    return found


def read(output: bytes, text: str) -> Tuple[Optional[Tuple[Dict, ...]], Optional[str], str]:
    """The answer the program printed, for the text it was asked about: (the findings, None, "") for a valid answer;
    (None, "no_json", NOTHING or NO_JSON) for output that is no JSON object (nothing, no UTF-8, no JSON, no object,
    nested too deeply); (None, "no_match", the first breach) for JSON that does not match the schema"""
    if not output.strip():
        return None, "no_json", NOTHING
    try:
        printed = output.decode("utf-8")
        if _too_deep(printed):
            return None, "no_json", NO_JSON
        answer = json.loads(printed, object_pairs_hook=_pairs)
    except _Repeated as repeated:
        return None, "no_match", f"an object names the key {repeated.key!r} twice"
    except (ValueError, RecursionError):
        return None, "no_json", NO_JSON
    if not isinstance(answer, dict):
        return None, "no_json", NO_JSON
    found = errors(answer, SCHEMA)
    if found:
        return None, "no_match", _breach(answer, found[0])
    late = _line_breach(answer["findings"], text)
    if late is not None:
        return None, "no_match", late
    return tuple(dict(finding, line=int(finding.get("line", 0))) for finding in answer["findings"]), None, ""

