"""Declarator helpers of the C++ recognizer (cpp_symbols.py) that read the token list without the walk: qualified
names, constant declarators, glued tokens, template brackets and string literals, and the NOLINT suppressions of the
naming check. Split out of cpp_symbols.py unchanged; cpp_symbols re-exports every name."""

import re
from bisect import bisect_right
from typing import Dict, List, Optional, Sequence, Tuple

from .cpp_records import _Token
from .globs import name_glob_match


_NOLINT = re.compile(r"\bNOLINT(NEXTLINE|BEGIN|END)?\b(?:\(([^)\n]*)\))?")
_NAMING_CHECK = "readability-identifier-naming"


def _join(prefix: str, name: str) -> str:
    if not prefix:
        return name
    if not name:
        return prefix
    return f"{prefix}::{name}"


def _declarator_is_constant(tokens: Sequence[_Token], first: int, name_index: int, constant_kind: str) -> bool:
    """Whether the declarator before tokens[name_index] declares the variable itself constant (behaviour-A 8): never
    a reference (& or && outside brackets); for const, no * after the last const outside brackets (const char*
    p is a pointer to const, const char* const p a constant pointer)"""
    depth = 0
    last_const = -1
    pointer_after = False
    for index in range(first, name_index):
        text = tokens[index].text
        if text in ("<", "(", "["):
            depth += 1
        elif text in (">", ")", "]"):
            depth = max(0, depth - 1)
        elif depth:
            continue
        elif text == "&":
            return False
        elif text == "const":
            last_const, pointer_after = index, False
        elif text == "*":
            pointer_after = True
    return constant_kind == "constexpr" or last_const >= 0 and not pointer_after


def _glued(tokens: Sequence[_Token], before: int, at: int) -> bool:
    """Whether tokens[at] follows tokens[before] with no whitespace between them (behaviour-C 13: in void ::ns::g()
    the :: after whitespace is a leading global qualifier, not a qualifier of void)"""
    return tokens[before].start + len(tokens[before].text) == tokens[at].start


def _angle_start(tokens: Sequence[_Token], close: int, floor: int) -> Optional[int]:
    """tokens[close] is >: the index of the < it closes, looking no further back than floor"""
    depth = 0
    k = close
    while k >= floor:
        text = tokens[k].text
        if text == ">":
            depth += 1
        elif text == "<":
            depth -= 1
            if depth == 0:
                return k
        elif text in (";", "{", "}"):
            return None
        k -= 1
    return None


_RAW_LITERAL = re.compile(r'(?:u8|[uUL])?R"([^\s()\\]{0,16})\((.*)\)\1"', re.DOTALL)
_ESCAPED = re.compile(r'\\(["\\])')


def _literal_text(code: str, token: _Token) -> str:
    """The text of a string literal: a raw string's between its delimiters, an ordinary one's with \" and \\
    unescaped (behaviour-A 10)"""
    raw = code[token.start:token.start + len(token.text)]
    found = _RAW_LITERAL.fullmatch(raw)
    if found is not None:
        return found.group(2)
    quote = raw.find('"')
    text = raw[quote + 1:-1] if raw.endswith('"') and quote < len(raw) - 1 else raw[quote + 1:]
    return _ESCAPED.sub(r"\1", text)


# ---------- suppressions ----------

def _list_applies(entries: Optional[str]) -> bool:
    if entries is None:
        return True
    return any(name_glob_match(entry.strip(), _NAMING_CHECK) for entry in entries.split(",") if entry.strip())


def _code_lines(masked: str) -> List[int]:
    lines = []
    for number, line in enumerate(masked.split("\n"), 1):
        if line.strip():
            lines.append(number)
    return lines


def _suppressed_lines(code: str, masked: str, comments: Sequence[Tuple[int, int]], line_of
                      ) -> Tuple[set, List[Tuple[int, int]], List[Tuple[int, str]]]:
    lines: set = set()
    regions: List[Tuple[int, int]] = []
    texts: List[Tuple[int, str]] = []
    # the open BEGINs by their list without blanks: [(order, entries, line)], the last opened last, so that an END
    # finds its BEGIN in one look-up, not by scanning every open one (finding 14-16)
    opened: Dict[str, List[Tuple[int, Optional[str], int]]] = {}
    order = 0
    code_lines: Optional[List[int]] = None
    for start, end in comments:
        text = code[start:end]
        if "NOLINT" not in text:
            continue
        line = line_of(start)
        texts.append((line, text))
        for found in _NOLINT.finditer(text):
            form, entries = found.group(1), found.group(2)
            if form == "BEGIN":
                opened.setdefault((entries or "").replace(" ", ""), []).append((order, entries, line))
                order += 1
                continue
            if form == "END":
                same = opened.get((entries or "").replace(" ", ""))
                if same:
                    _, begin_entries, begin_line = same.pop()
                    if _list_applies(begin_entries):
                        regions.append((begin_line, line))
                continue
            if not _list_applies(entries):
                continue
            if form == "NEXTLINE":
                if code_lines is None:
                    code_lines = _code_lines(masked)
                at = bisect_right(code_lines, line_of(end) if end > start else line)
                if at < len(code_lines):
                    lines.add(code_lines[at])
            else:
                lines.add(line)
    for _, entries, line in sorted(begin for same in opened.values() for begin in same):
        if _list_applies(entries):
            regions.append((line, 1 << 62))
    return lines, regions, texts
