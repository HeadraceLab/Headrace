"""The value readers of the dangerous C# calls (checkers/dangerous_calls/csharp.py): the program and arguments of a
process start and whether they run a shell, whether an expression is text built from values, and where the value
of an assignment ends. Split out of checkers/dangerous_calls/csharp.py unchanged; checkers/dangerous_calls/csharp
and checkers/patterns re-export every name."""

import re
from typing import Dict, List, Optional, Tuple


# The shells and their flags: the program (a string literal, compared in lower case) and the first word of the
# arguments' leading literal text; pwsh and powershell -Command are no shells here
_CSHARP_SHELLS = frozenset({"cmd", "cmd.exe", "sh", "bash", "/bin/sh", "/bin/bash"})
_CSHARP_SHELL_FLAGS = frozenset({"/c", "/C", "-c"})
# How far a CommandText value is read (characters of its statement): a longer value is judged on its start
_CSHARP_VALUE_LIMIT = 4096
_CSHARP_VALUE_STOP = re.compile(r"[()\[\]{};,]")
_CSHARP_PLUS = re.compile(r"[+(\[{]")
# The leading text of a string literal argument on the source: up to the closing quote, or the first hole
_CSHARP_LEADING_TEXT = re.compile(r'(?:@|\$+@?|@\$+)?"+([^"{]*)')
_CSHARP_PLAIN_STRING = re.compile(r'@?"([^"\\]*)"')
# A named argument (name: value, not the :: of an alias qualifier)
_CSHARP_NAMED_ARGUMENT = re.compile(r"@?([^\W\d]\w*)\s*:(?!:)\s*(.*)$", re.DOTALL)
# The parameters of Process.Start(fileName, arguments) and new ProcessStartInfo(fileName, arguments)
_CSHARP_SHELL_PARAMETERS = ("fileName", "arguments")


def _csharp_literal(text: str) -> bool:
    """Whether a masked operand (its contents blank) is a string literal alone: regular, verbatim, raw or interpolated
    (@, one or more $ with an optional @ after them, or @ and one or more $, then a run of quotes, text without a
    quote, a run of quotes; or quotes alone, at least two), or a char literal. One pass, where the regex
    (?:@|\\$+@?|@\\$+)?"+[^"]*"+|'[^']*' split a long run of quotes in every way (finding C09-23)"""
    if text.startswith("'"):
        return len(text) >= 2 and text.endswith("'") and "'" not in text[1:-1]
    first = text.find('"')
    if first < 0 or not _literal_prefix(text[:first]):
        return False
    rest = text[first:]
    body = rest.lstrip('"')
    if not body:
        return len(rest) >= 2
    inner = body.rstrip('"')
    return len(inner) < len(body) and '"' not in inner


def _literal_prefix(prefix: str) -> bool:
    """Whether the text before a string literal's first quote is none, @, $..., $...@ or @$..."""
    if prefix in ("", "@"):
        return True
    dollars = prefix[1:] if prefix.startswith("@") else prefix[:-1] if prefix.endswith("@") else prefix
    return bool(dollars) and dollars.count("$") == len(dollars)


def _csharp_leading_flag(argument: str) -> Optional[str]:
    """The first word of the leading literal text of an argument (a string literal, or a concatenation or an
    interpolated string that starts with one): "/c " + x gives /c; None for an argument that starts otherwise"""
    leading = _CSHARP_LEADING_TEXT.match(argument)
    if leading is None:
        return None
    words = leading.group(1).split()
    return words[0] if words else None


def _csharp_program_and_arguments(given: List[str]) -> Tuple[Optional[str], Optional[str]]:
    """The fileName and arguments of a call's argument texts: named ones (fileName:, arguments:) by name, in any
    order, the positional ones filling the parameters left in order"""
    bound: Dict[str, str] = {}
    positional = []
    for argument in given:
        named = _CSHARP_NAMED_ARGUMENT.match(argument)
        if named is not None:
            bound[named.group(1)] = named.group(2).strip()
        else:
            positional.append(argument)
    for parameter in _CSHARP_SHELL_PARAMETERS:
        if parameter not in bound and positional:
            bound[parameter] = positional.pop(0)
    return bound.get("fileName"), bound.get("arguments")


def _csharp_runs_a_shell(program: Optional[str], arguments: Optional[str]) -> bool:
    """Whether a program argument (source text) is a shell's string literal and the arguments' leading literal text
    starts with its flag (-c, /c, /C)"""
    if program is None or arguments is None:
        return False
    literal = _CSHARP_PLAIN_STRING.fullmatch(program)
    return (literal is not None and literal.group(1).lower() in _CSHARP_SHELLS
            and _csharp_leading_flag(arguments) in _CSHARP_SHELL_FLAGS)


def _csharp_holes(text: str) -> bool:
    """Whether an interpolated string literal (source text starting with $ or @$) has a hole: a { not doubled for
    $"...", a run of as many braces as dollars for a raw $$"..." string"""
    dollars = text[:len(text) - len(text.lstrip("@$"))].count("$")
    if dollars == 1:
        return "{" in text.replace("{{", "")
    return "{" * dollars in text


def _csharp_concatenated(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int,
                         end: int, appended: bool = False) -> bool:
    """Whether the C# expression between start and end is text built from values: a + concatenation at its own
    level with an operand that is no string or char literal, or an interpolated string with a hole as an operand
    (a literal alone, a concatenation of literals and an interpolated string without holes are constant). appended:
    the expression is appended to text already there (CommandText += x, the concatenation CommandText + x), so any
    operand that is no literal makes it text built from values, a lone one too. One pass: the brackets inside are
    jumped over (spans), and parentheses around the whole expression are taken off"""
    while True:
        while start < end and masked[start].isspace():
            start += 1
        while end > start and masked[end - 1].isspace():
            end -= 1
        if start < end and masked[start] == "(" and spans.get(start, (None,))[0] == end - 1:
            start, end = start + 1, end - 1
            continue
        break
    operands: List[Tuple[int, int]] = []
    first = position = start
    while position < end:
        found = _CSHARP_PLUS.search(masked, position, end)
        if found is None:
            break
        position = found.start()
        if masked[position] != "+":
            position = spans[position][0] + 1 if position in spans else position + 1
            continue
        if masked[position + 1:position + 2] in ("+", "="):
            position += 2
            continue
        operands.append((first, position))
        first = position = position + 1
    operands.append((first, end))
    constant = True
    for left, right in operands:
        text = masked[left:right].strip()
        if text.startswith(("$", "@$")) and _csharp_holes(code[left:right].strip()):
            return True
        if not _csharp_literal(text):
            constant = False
    return (len(operands) > 1 or appended) and not constant


def _csharp_value_end(masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int) -> int:
    """Where the value of an assignment that starts at start ends: at the ; , or closing bracket of its own level, the
    brackets inside jumped over, read for at most _CSHARP_VALUE_LIMIT characters"""
    limit = min(len(masked), start + _CSHARP_VALUE_LIMIT)
    position = start
    while position < limit:
        found = _CSHARP_VALUE_STOP.search(masked, position, limit)
        if found is None:
            return limit
        position = found.start()
        if position in spans and masked[position] in "([{":
            position = spans[position][0] + 1
            continue
        return position
    return limit
