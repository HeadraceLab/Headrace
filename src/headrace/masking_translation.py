"""
Masking translation - what a language translates before it forms any token: Java's Unicode escapes

javac replaces every Unicode escape by the character it stands for before it finds line terminators, comments and
literals (the Java Language Specification, "Unicode Escapes"), so `// note \\u000a import a.B;` is a comment and
then an import, and `\\u0022` can end a string. The masking (source_masking.mask_source, through before_lexing)
lexes the translated text, and the readers that slice the source at the masked text's offsets slice the same
translated text (readers_text), so every offset agrees (repair line R-F, rulings 6 and 6 (A) of
design-repair-rf-20261212.md).

What a language translates before lexing is one row of _BEFORE_LEXING, read by mask_source (before_lexing) and by
the readers (readers_text): no reader names a language, and a language that gains such a rule needs a row, not a new
`if` (the lead's answer of 2026-12-12). A language without a row is lexed, and read, as written.

How the translated text keeps the source's offsets and lines: an escape is replaced by its character with no gap,
so a word written with escapes stays one word (`\\u0069mport` reads `import`); the characters it saves are put back
as spaces at the end of its physical line, before the line's own break, so every offset after that line is the
source's and only the columns of that one line move; an escape that is a line terminator (`\\u000a`, `\\u000d`) is one
for the lexer and is written as a space in what the readers get, so the count of physical lines never changes and a
finding keeps its physical line.

The translation runs exactly once: `\\u005c` gives a backslash, which does not begin another escape, as javac reads it
(`"\\u005cu0041"` is the text `\\u0041`, never `A`). Never translate a text that was translated already (mask_source
translates the source it is given; the readers pass it the source, not readers_text's text).

It imports nothing from Headrace.
"""
import re
from typing import List, Tuple

# A Unicode escape: a backslash, one or more u and four hexadecimal digits, where the backslash is not itself preceded
# by an odd number of backslashes (JLS, "Unicode Escapes"). The match starts only at the beginning of a run of backslashes (the
# lookbehind), so a long run is read once; the run's length decides whether its last backslash begins an escape
_JAVA_ESCAPE = re.compile(r"(?<!\\)(\\+)(u+)([0-9a-fA-F]{4})")
# A physical line break of the source (a lone CR is one; the CR of a CR LF ends the line before it)
_PHYSICAL_BREAK = re.compile(r"[\r\n]")


def translate_java(code: str) -> Tuple[str, List[int]]:
    """(the text javac lexes, of the length of code, with the characters saved by each escape put back as spaces at the
    end of its physical line; the offsets in it of the line terminators that escapes gave)"""
    if "\\" not in code:
        return code, []
    pieces: List[str] = []
    breaks: List[int] = []
    last, size, pad, line_end = 0, 0, 0, -1
    for found in _JAVA_ESCAPE.finditer(code):
        if len(found.group(1)) % 2 == 0:
            continue  # the last backslash is escaped: no escape
        start = found.end(1) - 1
        if start > line_end >= 0:  # the escape is on a later line: close the line of the last one
            pieces.extend((code[last:line_end], " " * pad))
            size, last, pad, line_end = size + line_end - last + pad, line_end, 0, -1
        if line_end < 0:
            physical = _PHYSICAL_BREAK.search(code, start)
            line_end = len(code) if physical is None else physical.start()
        character = chr(int(found.group(3), 16))
        pieces.extend((code[last:start], character))
        size += start - last
        if character in "\r\n":
            breaks.append(size)
        size += 1
        pad += found.end() - start - 1
        last = found.end()
    if line_end >= 0:
        pieces.extend((code[last:line_end], " " * pad))
        last = line_end
    pieces.append(code[last:])
    return "".join(pieces), breaks


def written_as_spaces(text: str, offsets: List[int]) -> str:
    """text with the character at each of offsets (the line terminators escapes gave) written as a space"""
    if not offsets:
        return text
    characters = list(text)
    for offset in offsets:
        characters[offset] = " "
    return "".join(characters)


# What each language translates before it forms any token (one row per language that has such a rule; the keys are
# languages of source_masking._LEXICONS): the translator gives (the translated text, of the length of the code, and
# the offsets in it of the line terminators the translation made)
_BEFORE_LEXING = {"java": translate_java}


def before_lexing(code: str, language: str) -> Tuple[str, List[int]]:
    """(the text language lexes, the offsets of the line terminators its translation made): code and no offsets for a
    language that translates nothing"""
    translate = _BEFORE_LEXING.get(language)
    return (code, []) if translate is None else translate(code)


def readers_text(code: str, language: str) -> str:
    """The text the readers of language slice at the offsets of mask_source(code, language): code as the language
    translates it before lexing, the line terminators the translation made written as spaces (see the module
    docstring); code itself for a language that translates nothing. Pass the source, never a text this function gave
    (the translation runs exactly once)"""
    return written_as_spaces(*before_lexing(code, language))
