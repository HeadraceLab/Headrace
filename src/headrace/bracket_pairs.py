"""
Bracket pairs - the pairs of one kind of bracket in a text, found in one pass

bracket_pairs(text, opening, closing) gives, for each opening bracket of the text that a closing one closes, the index
just after that closing bracket. It reads the text once, with a stack: a reader that asks where many brackets close
(the header of every C# for statement, every directive of an R NAMESPACE) looks them up in the table, and does not
count brackets to the end of the text for each of them.

What it promises: an opening bracket closes at the first closing one that no opening bracket after it has taken (the
innermost open one closes first); one that nothing closes has no entry, and the reader decides what an unclosed one
means; a closing bracket that closes nothing is passed over. The text is read as it is: a reader that must not count
the brackets inside strings and comments masks them first.

Imports nothing from the package (a leaf). The round brackets of the R package model (r_manifests, as _closings) and
of the C# syntax helpers (csharp_syntax, as _paren_pairs) are found here; the other bodies of the package that pair a
bracket in a text (C#'s square brackets, Kotlin's braces and round brackets, the duplication keys) are rows of the
defragmentation queue (the first look at line rd3, F7).
"""
import functools
import re
from typing import Dict, List


@functools.lru_cache(maxsize=None)
def _either(opening: str, closing: str) -> "re.Pattern":
    """The regex that finds an opening or a closing bracket (one character each)"""
    return re.compile("[" + re.escape(opening + closing) + "]")


def bracket_pairs(text: str, opening: str, closing: str) -> Dict[int, int]:
    """{the index of an opening bracket: the index just after the closing one that closes it}, for every opening
    bracket of text that is closed; opening and closing are one character each, such as ( and )"""
    pairs: Dict[int, int] = {}
    opened: List[int] = []
    for found in _either(opening, closing).finditer(text):
        if found.group() == opening:
            opened.append(found.start())
        elif opened:
            pairs[opened.pop()] = found.end()
    return pairs


def round_bracket_pairs(text: str) -> Dict[int, int]:
    """The pairs of the round brackets of text: bracket_pairs(text, "(", ")")"""
    return bracket_pairs(text, "(", ")")
