"""The values of the rules file in a text of the MCP instructions, read as the instructions write them (the designer's
answer 1 of 2026-12-12): a value stands between single quotes, an inner ' written twice. A line is read from the left;
what is left of it once its values are taken out is the server's own text, and holds no quote: the server sends no
apostrophe of its own (the one exit of the instructions holds it, mcp_notes.one_line_each)."""
import re
from typing import List, Tuple

# A quoted value as the instructions write it: ' ... ' with every inner ' doubled
QUOTED = re.compile(r"'(?:[^']|'')*'")
# What stands for a value in the server's text of a line
VALUE = "<value>"


def read(line: str) -> Tuple[List[str], str]:
    """(the values a line of the instructions holds, as written, quotes included; the server's text of the line, each
    value given as VALUE)"""
    return QUOTED.findall(line), QUOTED.sub(VALUE, line)


def values(text: str) -> List[str]:
    """Every value of a text of the instructions, line by line"""
    return [value for line in text.split("\n") for value in read(line)[0]]


def server_text(text: str) -> str:
    """A text of the instructions without its values: the server's own words, line by line"""
    return "\n".join(read(line)[1] for line in text.split("\n"))
