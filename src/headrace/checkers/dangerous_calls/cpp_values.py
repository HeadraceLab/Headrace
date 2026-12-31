"""The argument, literal and format readers of the dangerous C++ calls (checkers/dangerous_calls/cpp.py): the
arguments of a call, string literals and the formats they hold, the variable an argument reads through casts, the
bounded backward scans, and whether a text is built from values. Split out of checkers/patterns.py unchanged;
checkers/patterns re-exports every name."""

import re
from typing import Dict, List, Optional, Tuple


# The bounded scans (RB-5): backward over at most 64 statements and 4,096 characters, within the enclosing body
_CPP_SCAN_STATEMENTS = 64
_CPP_SCAN_CHARACTERS = 4096
# A literal of the masked source (prefix, quotes and a raw string's delimiters kept, the text blanked), or a macro
# name adjacent to one (PRIu64)
_CPP_LITERAL_PART = re.compile(r'\s*(?:(?:u8|[uUL])?R"[^"(\s]*\([^)]*\)[^"]*"|(?:u8|[uUL])?"[^"\n]*"|([A-Za-z_]\w*))')
_CPP_STRING_TEXT = re.compile(r'(?:u8|[uUL])?(?:R"([^"(\s]*)\((.*)\)\1"|"(.*)")\Z', re.DOTALL)
# The variable an argument reads (_cpp_leading_name): after &, *, and a cast (a C-style cast such as (char**),
# (char* const*) or (const char*), or const_cast<...>(, static_cast<...>(, reinterpret_cast<...>(; Addendum 8
# item 3; dynamic_cast<...>( and std::bit_cast<...>( too, with nested template arguments: follow-up item 23), then (
# and the name. A C-style cast is a parenthesized type (names, ::, template arguments, * and &, or a function-pointer
# or function-reference type such as void(*)(int)) followed by a name, &, * or (; each part is read with one
# character class, and brackets are matched by one scan over the argument, so the reading stays linear
# (the blanks after the &, * and ( are read only after one of them: a run of blanks is never split between two
# repetitions, N-10)
_CPP_LEADING_NAME = re.compile(r"\s*(?:[&*(]+\s*)?([A-Za-z_]\w*)")
_CPP_LEADING_POINTERS = re.compile(r"\s*[&*]*\s*")
_CPP_NAMED_CAST = re.compile(r"(?:(?:::\s*)?std\s*::\s*bit_cast|(?:const|static|reinterpret|dynamic)_cast)\s*<")
_CPP_CAST_BRACKETS = re.compile(r"[<>()]|[;{}]")
_CPP_CAST_CALL = re.compile(r"\s*(?=\()")
_CPP_CAST_TYPE = re.compile(r"\s*[A-Za-z_][\w:\s*&<>,]*(?:\([\w:\s]*[*&][\w:\s*&]*\)\s*\([\w:\s*&<>,.]*\)[\s*&]*)?\Z")
_CPP_AFTER_CAST = re.compile(r"\s*[\w&*(]")
_CPP_PARENTHESES = re.compile(r"[()]")
_CPP_PLUS = re.compile(r"(?<![+])\+(?![+=])")


def _cpp_arguments(spans: Dict[int, Tuple[int, List[int]]], opening: int) -> Optional[List[Tuple[int, int]]]:
    """The (start, end) offsets of each argument of the call whose ( is at opening; None when it never closes"""
    if opening not in spans:
        return None
    closing, commas = spans[opening]
    bounds = [opening] + commas + [closing]
    found = [(bounds[i] + 1, bounds[i + 1]) for i in range(len(bounds) - 1)]
    return [] if len(found) == 1 and found[0][0] == found[0][1] else found


def _cpp_literal(code: str, masked: str, start: int, end: int) -> Optional[str]:
    """The text of an argument that is a string literal: one or more adjacent literals, each with or without a u8, u,
    U or L prefix, raw strings included, and macro names adjacent to them (PRIu64), whose text is left out; None for
    anything else (a name alone, an expression, nothing)"""
    pos, texts, literal = start, [], False
    while pos < end:
        found = _CPP_LITERAL_PART.match(masked, pos, end)
        if found is None or found.end() == pos:
            break
        if found.group(1) is None:
            literal = True
            # The literal starts at the first character the masking kept (a comment before it is blank there)
            start_at = found.end() - len(masked[found.start():found.end()].lstrip())
            text = _CPP_STRING_TEXT.match(code[start_at:found.end()])
            if text is not None:
                texts.append(text.group(2) if text.group(2) is not None else text.group(3))
        pos = found.end()
    if not literal or masked[pos:end].strip():
        return None
    return "".join(texts)


# Literal formats (decisions, Addendum 5 item 2): an all-caps identifier (a macro constant or a function-like macro's
# name: USAGE, TEXT, _T), the tokens the conditional split reads, and how deep conditionals and macro calls nest
# before a format counts as built from values (each level rescans its own text, so the bound keeps the check linear)
_CPP_ALL_CAPS = re.compile(r"_*[A-Z][A-Z0-9_]*\Z")
_CPP_CONDITIONAL_TOKENS = re.compile(r"[(\[{]|\?|::|:")
_CPP_FORMAT_DEPTH = 16


def _cpp_trimmed(masked: str, start: int, end: int) -> Tuple[int, int]:
    """start and end moved past the whitespace at both ends of masked[start:end]"""
    while start < end and masked[start].isspace():
        start += 1
    while end > start and masked[end - 1].isspace():
        end -= 1
    return start, end


def _cpp_conditional(masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int, end: int
                     ) -> Optional[Tuple[int, int]]:
    """The offsets of the ? and of its matching : of a conditional at the top level of masked[start:end] (brackets
    passed over, :: no colon, nested conditionals in the middle branch counted); None without one"""
    question, nested, pos = None, 0, start
    while pos < end:
        found = _CPP_CONDITIONAL_TOKENS.search(masked, pos, end)
        if found is None:
            return None
        token, pos = found.group(), found.end()
        if token in "([{":
            if found.start() not in spans or spans[found.start()][0] >= end:
                return None
            pos = spans[found.start()][0] + 1
        elif token == "?":
            if question is None:
                question = found.start()
            else:
                nested += 1
        elif token == ":" and question is not None:
            if not nested:
                return question, found.start()
            nested -= 1
    return None


def _cpp_literal_format(masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int, end: int,
                        depth: int = 0) -> bool:
    """Whether a format argument is literal (Addendum 5 item 2): one or more adjacent string literals (u8, u, U, L
    and raw strings included) with names (PRIu64) and function-like macro calls between them, a function-like macro
    call (an all-caps name) whose arguments are all literal by this rule, a conditional whose both branches are
    literal by this rule, any of these in parentheses, or an all-caps identifier alone (a macro constant). Read on the
    masked source, where the text of every literal is blank"""
    start, end = _cpp_trimmed(masked, start, end)
    while start < end and masked[start] == "(" and spans.get(start, (None,))[0] == end - 1:
        start, end = _cpp_trimmed(masked, start + 1, end - 1)
    if start >= end or depth > _CPP_FORMAT_DEPTH:
        return False
    split = _cpp_conditional(masked, spans, start, end)
    if split is not None:
        question, colon = split
        return _cpp_literal_format(masked, spans, question + 1, colon, depth + 1) \
            and _cpp_literal_format(masked, spans, colon + 1, end, depth + 1)
    pos, literals, names = start, 0, []
    while pos < end:
        found = _CPP_LITERAL_PART.match(masked, pos, end)
        if found is None or found.end() == pos:
            break
        pos, name = found.end(), found.group(1)
        if name is None:
            literals += 1
            continue
        opening, _ = _cpp_trimmed(masked, pos, end)
        if opening < end and masked[opening] == "(":
            arguments = _cpp_arguments(spans, opening)
            if not _CPP_ALL_CAPS.match(name) or arguments is None or spans[opening][0] >= end or not all(
                    _cpp_literal_format(masked, spans, first, last, depth + 1) for first, last in arguments):
                return False
            literals += 1
            pos = spans[opening][0] + 1
            continue
        names.append(name)
    if masked[pos:end].strip():
        return False
    return literals > 0 or len(names) == 1 and _CPP_ALL_CAPS.match(names[0]) is not None


_CPP_MACRO_CALL = re.compile(r"\s*([A-Za-z_]\w*)\s*\(")


def _cpp_macro_literal(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int, end: int
                       ) -> Optional[str]:
    """The text of an argument that is a function-like macro call (an all-caps name: TEXT, _T) around one literal
    argument, as the format rule reads it; None for anything else"""
    start, end = _cpp_trimmed(masked, start, end)
    found = _CPP_MACRO_CALL.match(masked, start, end)
    if found is None or not _CPP_ALL_CAPS.match(found.group(1)):
        return None
    opening = found.end() - 1
    arguments = _cpp_arguments(spans, opening)
    if not arguments or len(arguments) != 1 or spans[opening][0] != end - 1:
        return None
    return _cpp_literal(code, masked, *arguments[0])


def _cpp_leading_name(masked: str, start: int, end: int) -> Optional[str]:
    """The variable an argument reads: its first name, after &, *, a cast and ( (query.c_str(), &line[0],
    (char**)argv and const_cast<char**>(argv) give query, line, argv and argv); None when it starts otherwise"""
    pos = _CPP_LEADING_POINTERS.match(masked, start, end).end()
    named = _cpp_named_cast_end(masked, pos, end)
    if named is not None:
        pos = named
    elif pos < end and masked[pos] == "(":
        close = _cpp_closing_parenthesis(masked, pos, end)
        if close is not None and _CPP_CAST_TYPE.match(masked, pos + 1, close) \
                and _CPP_AFTER_CAST.match(masked, close + 1, end):
            pos = close + 1
    found = _CPP_LEADING_NAME.match(masked, pos, end)
    return found.group(1) if found is not None else None


def _cpp_named_cast_end(masked: str, pos: int, end: int) -> Optional[int]:
    """Where the ( of a named cast at pos opens (static_cast<std::vector<char>::pointer>(x): the template argument's
    < and > matched outside parentheses, >> closing two), or None when no named cast followed by ( starts there"""
    head = _CPP_NAMED_CAST.match(masked, pos, end)
    if head is None:
        return None
    angles, parentheses = 1, 0
    for found in _CPP_CAST_BRACKETS.finditer(masked, head.end(), end):
        char = found.group()
        if char in ";{}" or char == ")" and not parentheses:
            return None
        if char in "()":
            parentheses += 1 if char == "(" else -1
        elif not parentheses:
            angles += 1 if char == "<" else -1
            if not angles:
                call = _CPP_CAST_CALL.match(masked, found.end(), end)
                return call.end() if call is not None else None
    return None


def _cpp_closing_parenthesis(masked: str, opening: int, end: int) -> Optional[int]:
    """The ) that closes the ( at opening, before end; None when it does not close there"""
    depth = 0
    for found in _CPP_PARENTHESES.finditer(masked, opening, end):
        depth += 1 if found.group() == "(" else -1
        if not depth:
            return found.start()
    return None


def _cpp_scan_start(masked: str, position: int) -> int:
    """Where the bounded backward scan from position starts: the enclosing body's {, at most _CPP_SCAN_STATEMENTS
    statements and _CPP_SCAN_CHARACTERS characters back"""
    floor = max(0, position - _CPP_SCAN_CHARACTERS)
    depth = 0
    braces = [found.start() for found in re.finditer(r"[{}]", masked[floor:position])]
    for offset in reversed(braces):
        if masked[floor + offset] == "}":
            depth += 1
        elif depth:
            depth -= 1
        else:
            floor = floor + offset + 1
            break
    ends = [found.start() for found in re.finditer(";", masked[floor:position])]
    if len(ends) > _CPP_SCAN_STATEMENTS:
        floor += ends[-_CPP_SCAN_STATEMENTS - 1] + 1
    return floor


def _cpp_statements_of(masked: str, start: int, end: int, name: str, pattern: str):
    """The (start, end) of each statement (up to a ;) between start and end whose masked text matches pattern
    (formatted with the escaped name)"""
    regex = re.compile(pattern.format(name=re.escape(name)))
    statement = start
    for found in re.finditer(";", masked[start:end] + ";"):
        stop = start + found.start()
        if regex.search(masked, statement, stop):
            yield statement, stop
        statement = stop + 1


# A statement that sets a variable: its declaration with an initializer, or an assignment (char* argv[] = {...};
# std::string line = "...";)
_CPP_SETS = r"(?<![\w$.>])(?:{name})\s*(?:\[[^\]]*\]\s*)*(?:=(?!=)|\{{|\()"
# A statement that builds a variable from values: <<, +=, .append( on it, or snprintf(, sprintf( and strcat( into it
_CPP_BUILDS = (r"(?<![\w$.>])(?:{name})\s*(?:<<|\+=|\.\s*append\s*\()"
               r"|(?<![\w$.>])(?:snprintf|sprintf|strcat)\s*\(\s*&?\s*(?:{name})\b")


def _cpp_literals_in(code: str, masked: str, start: int, end: int) -> List[str]:
    """The texts of the string literals between start and end"""
    found = []
    for match in re.finditer(r'(?:u8|[uUL])?R?"', masked[start:end]):
        literal = _CPP_LITERAL_PART.match(masked, start + match.start(), end)
        if literal is not None and literal.group(1) is None and literal.start() == start + match.start():
            text = _CPP_STRING_TEXT.match(code[literal.start():literal.end()].strip())
            if text is not None:
                found.append(text.group(2) if text.group(2) is not None else text.group(3))
    return found


# A string literal wrapped in a string type's constructor (std::string("x"), std::string{"x"}, std::string_view("x"),
# std::wstring(L"x")): a literal operand of + (behaviour round 2, L3)
_CPP_WRAPPED = r'(?:std\s*::\s*)?(?:w|u8|u16|u32)?string(?:_view)?\s*(?:\(\s*{lit}\s*\)|\{{\s*{lit}\s*\}})'.format(
    lit=r'(?:u8|[uUL])?R?"[^"\n]*"')
# A wrapped literal on the right of + counts only when its operand ends after it: spaces, then the next + (not ++ or
# +=), a closing bracket or a comma of an enclosing group, or the end (round 3, L1: std::string("x").append(name) is
# a value)
_CPP_WRAPPED_START = re.compile(_CPP_WRAPPED + r"\s*(?:\+(?![+=])|[)\]},]|\Z)")
_CPP_WRAPPED_END = re.compile(r"(?<![\w:])" + _CPP_WRAPPED + r"$")
_CPP_WRAPPED_TAIL = 256  # the end of a left operand is read within this many characters


def _cpp_joined(masked: str, start: int, end: int) -> bool:
    """Whether masked[start:end] holds + with an operand that is not a string literal (a literal wrapped in a string
    type's constructor, std::string("x"), counts as one)"""
    for plus in _CPP_PLUS.finditer(masked, start, end):
        left = masked[start:plus.start()].rstrip()
        right = masked[plus.end():end].lstrip(" \t\n(")
        literal_left = left.endswith('"') or _CPP_WRAPPED_END.search(left[-_CPP_WRAPPED_TAIL:]) is not None
        literal_right = re.match(r'(?:u8|[uUL])?R?"', right) or _CPP_WRAPPED_START.match(masked, end - len(right), end)
        if not literal_left or not literal_right:
            return True
    return False


# Formatted text (follow-up item 23): a call of the bounded list std::format, fmt::format, absl::StrFormat,
# absl::StrCat and absl::Substitute (also after ::), not after a member access or another qualifier
_CPP_FORMATTED = re.compile(r"(?<![\w$.>:])(?:::\s*)?(?:(?:std|fmt)\s*::\s*format"
                            r"|absl\s*::\s*(?:StrFormat|StrCat|Substitute))\s*\(")


def _cpp_formatted(masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int, end: int) -> bool:
    """Whether masked[start:end] holds a formatted-text call (_CPP_FORMATTED) with an argument that is not literal by
    the literal-format rule (_cpp_literal_format: std::format("SELECT {}", name) is built, std::format("SELECT 1"),
    FMT_STRING("...") and an all-caps constant are literal)"""
    for found in _CPP_FORMATTED.finditer(masked, start, end):
        arguments = _cpp_arguments(spans, found.end() - 1)
        if arguments and not all(_cpp_literal_format(masked, spans, first, last) for first, last in arguments):
            return True
    return False


def _cpp_built(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int, end: int,
               call: int) -> bool:
    """Whether an argument is built from values: it holds + with an operand that is not a string literal or a
    formatted-text call with a value (_cpp_formatted), or it reads a variable that the same body, before the call
    and within the bounded backward scan, builds (_CPP_BUILDS) or sets from an initializer or an assignment whose
    right side holds such a +, such a call or << (Addendum 9, R3: std::string q = "SELECT " + name;)"""
    if _cpp_joined(masked, start, end) or _cpp_formatted(masked, spans, start, end):
        return True
    name = _cpp_leading_name(masked, start, end)
    if name is None:
        return False
    floor = _cpp_scan_start(masked, call)
    if next(_cpp_statements_of(masked, floor, call, name, _CPP_BUILDS), None) is not None:
        return True
    sets = re.compile(_CPP_SETS.format(name=re.escape(name)))
    for first, last in _cpp_statements_of(masked, floor, call, name, _CPP_SETS):
        for found in sets.finditer(masked, first, last):
            if _cpp_joined(masked, found.end(), last) or "<<" in masked[found.end():last] \
                    or _cpp_formatted(masked, spans, found.end(), last):
                return True
    return False


def _cpp_set_literals(code: str, masked: str, name: str, call: int) -> List[str]:
    """The string literals of the statements of the same body that set the variable name before the call, within
    the bounded backward scan"""
    floor = _cpp_scan_start(masked, call)
    found: List[str] = []
    for start, end in _cpp_statements_of(masked, floor, call, name, _CPP_SETS):
        found += _cpp_literals_in(code, masked, start, end)
    return found
