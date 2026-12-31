"""
Source closure - where the structure of code read without a parser does not close (queue row AZL-31)

The languages Headrace reads with its own lexers and recognizers (every language but Python) have no parser to say
that code cannot be read: a bracket or a quote that does not close makes the readers lose what follows, and the
checks would find less in silence. unclosed_structure tells where that happens, from the lexing the readers
themselves use, so that the checks can say it in skipped_checks (core_unclosed): the first literal or block
comment the masking finds unclosed (source_masking.mask_source, masking_r.mask_r_path; for JS/TS a scan that
follows the holes of template literals, js_closure), or the first bracket that does not close on the masked text.
Code whose brackets and quoting close gives None; nothing here guesses at the structure.

Brackets are round, square and curly together: a closing bracket must close the innermost open one. Backticked
names (R, Kotlin, Swift) and R's %op% operators are names, not code. The languages whose conditional compilation is
textual (the language rows' textual_conditional_compilation), C++ and C#, read the branches of an #if by the C++
reader's frame rule (cpp_walk_directives: a later branch starts from the brackets open at the #if, and after the #endif
the brackets open after the first branch hold), so a header written once per branch (`#if A` / `class B : I {` / `#else`
/ `class B {` / `#endif`) closes; Swift's #if is syntactic (each branch is complete), and the other languages have no
conditional compilation in the text.
"""
import re
from typing import List, NamedTuple, Optional, Tuple

from .js_closure import js_structure
from .js_masking import _mask_js_comments, normalize_lone_cr
from .language_table import language_row, read_by_ast
from .languages import JS_TS_LANGUAGES
from .masking_r import mask_r_path
from .source_masking import mask_source

QUOTING = "quoting"
BRACKETS = "brackets"
# The shapes (core_unclosed's table says which checks each one affects in each language): brackets out of balance
# (any bracket, alone or with others: the kind where the count stops does not tell which readers lose), a one-line
# literal cut by its line break (the masking reads on after the line), a literal or block comment that runs to the end
LINE, OPEN = "line", "open"
SHAPES = (BRACKETS, LINE, OPEN)


class Unclosed(NamedTuple):
    """Where the structure does not close: the kind (QUOTING or BRACKETS) of the first place, the 1-based line, the
    shape (SHAPES), whether any code follows that line (comments and whitespace are no code: when none follows,
    nothing was lost to the reading), and quoting: whether a literal or block comment is left open in the file as far
    as it is read (outside JavaScript/TypeScript anywhere in it, so also after a closing bracket that closes nothing
    and is the first place; in JavaScript/TypeScript the reading stops at such a bracket). A custom pattern reads the
    masked lines, which the quoting decides: core_unclosed asks quoting for it, and names the forbidden patterns on
    that ground after such a bracket in Go, Java, Kotlin, Rust, R, C#, Swift and C++, whose bracket cells list the
    check, not in PHP, JavaScript and TypeScript, whose cells do not (ledger row C09-20, the look's k3r4b-1)"""
    kind: str
    line: int
    shape: str = ""
    followed: bool = True
    quoting: bool = False


_OPENERS = {")": "(", "]": "[", "}": "{"}
_BRACKET = re.compile(r"[()\[\]{}]")
_CPP_BRACKET = re.compile(r"[()\[\]{}]|^[ \t]*#[ \t]*(if|ifdef|ifndef|elif|elifdef|elifndef|else|endif)\b", re.M)
# The names that are no code on the masked text: backticked names (R's may span lines), and R's %op% operators
_OPAQUE = {"r": re.compile(r"`[^`]*`|%[^%\n]*%"), "kotlin": re.compile(r"`[^`\n]*`"),
           "swift": re.compile(r"`[^`\n]*`")}


def unclosed_structure(code: str, language: str, rel: str = "") -> Optional[Unclosed]:
    """The first place where the code of a file of language (not Python) does not close: a literal or block comment
    without its closer (a one-line literal cut by its line break included), or a bracket that closes nothing or is
    never closed; None when everything closes, and for Python (its parser says it). A closing bracket that closes
    nothing is a place of its own; an opening bracket left open is known only at the end, and an unclosed literal
    before the end hides the closers after it, so the literal comes first"""
    if read_by_ast(language):
        return None
    if language in JS_TS_LANGUAGES:
        code = masked = normalize_lone_cr(code)
        quoted, (bracket, stray, doubt), cut = js_structure(masked)
    else:
        found: List[int] = []
        to_end: List[int] = []
        masked = mask_r_path(code, rel, unclosed=found) if language == "r" else \
            mask_source(code, language, unclosed=found, to_end=to_end)
        quoted = found[0] if found else None
        # A one-line literal cut by its line break leaves code after it; R's literals span lines (a backticked name
        # stays as written though it runs to the end), so an unclosed one of R runs to the end, and so does one that
        # the masking ran to the end of the text, whatever the code of its holes leaves after its line
        cut = quoted is not None and language != "r" and quoted not in to_end and _code_after_line(masked, quoted)
        skipped = [match.span() for match in _OPAQUE[language].finditer(masked)] if language in _OPAQUE else []
        # The languages whose conditional compilation is textual (the language rows' column): #if branches by the frame
        # rule
        row = language_row(language)
        branched = row is not None and row.textual_conditional_compilation
        bracket, stray, doubt = _unclosed_bracket(masked, skipped, branched, code)
    if bracket is None or (quoted is not None and (not stray or quoted < bracket)):
        offset, kind, doubt = quoted, QUOTING, quoted
    else:
        offset, kind = bracket, BRACKETS
    if offset is None:
        return None
    shape = BRACKETS if kind == BRACKETS else LINE if cut else OPEN
    # The line is where the structure is in doubt from: the literal's, or the first bracket still open where the count
    # fails (a closer too many: the last group opened at the top level)
    return Unclosed(kind, masked.count("\n", 0, doubt) + 1, shape, _code_follows(code, doubt, language, rel),
                    quoted is not None)


def _code_follows(code: str, offset: int, language: str, rel: str) -> bool:
    """Whether code follows the line of offset: the rest of the text, read afresh from the next line (a PHP rest in
    PHP mode), holds more than comments and whitespace"""
    end = code.find("\n", offset)
    if end == -1:
        return False
    rest = code[end + 1:]
    if language in JS_TS_LANGUAGES:
        text = _mask_js_comments(rest)[0]
    elif language == "r":
        text = mask_r_path(rest, rel)
    elif language == "php":
        text = mask_source("<?php\n" + rest, language)[6:]
    else:
        text = mask_source(rest, language)
    return bool(text.strip())


def _code_after_line(text: str, offset: int) -> bool:
    """Whether anything but whitespace follows the line of offset in text"""
    end = text.find("\n", offset)
    return end != -1 and not text[end:].isspace()


def _unclosed_bracket(masked: str, skipped: List[Tuple[int, int]], branched: bool, code: str = ""
                      ) -> Tuple[Optional[int], bool, Optional[int]]:
    """(the offset of the first closing bracket that closes nothing (or not the innermost open one), True, the offset
    of the first bracket still open there, or of the last bracket opened at the top level (a closer too many may sit
    anywhere in that group), or its own: where the structure is in doubt from), else (the offset of the first opening
    bracket left open, False, the same), else (None, False, None); the brackets inside the skipped spans do not count.
    With branched (C++, C#; code is the text before masking, whose directive conditions the C# masking blanks), the
    #if branches go by the frame rule, a C# #if false group is passed over as C++'s #if 0 group is masked, and a
    conditional block whose branches do not all leave the same brackets open makes the count uncertain: from there on
    no bracket is reported (_Branches)"""
    stack: List[int] = []
    top: Optional[int] = None  # the last bracket opened with none open
    branches = _Branches(code) if branched else None
    spans, s = sorted(skipped), 0
    for match in (_CPP_BRACKET if branched else _BRACKET).finditer(masked):
        k = match.start()
        while s < len(spans) and spans[s][1] <= k:
            s += 1
        if s < len(spans) and spans[s][0] <= k:
            continue
        if branches is not None and match.group(1):
            stack = branches.directive(match.group(1), k, stack)
            continue
        if branches is not None and branches.skipping:
            continue
        ch = match.group()
        if ch in "([{":
            top = k if not stack else top
            stack.append(k)
        elif stack and masked[stack[-1]] == _OPENERS[ch]:
            stack.pop()
        elif branches is not None and branches.uncertain:
            return None, False, None
        else:
            return k, True, (stack[0] if stack else k if top is None else top)
    if not stack or (branches is not None and branches.uncertain):
        return None, False, None
    return stack[0], False, stack[0]


# A C# #if whose condition is false: the compiler skips its group without reading it
_IF_FALSE = re.compile(r"[ \t]*#[ \t]*if[ \t]+false\b")


class _Branches:
    """The conditional blocks open in a C++ or C# file, each [the brackets open at its #if, those open after its first
    branch (the C++ reader's frames), whether its current branch is an #if false group passed over, whether it is the
    #else after such a group (the one branch read, compared with nothing)], and whether the
    count has become uncertain: a block one of whose branches leaves other brackets open than its first branch, or
    whose only branch leaves other brackets open than were open at its #if"""

    def __init__(self, code: str):
        self.code = code
        self.blocks: List[list] = []
        self.uncertain = False

    @property
    def skipping(self) -> bool:
        return any(block[2] for block in self.blocks)

    def directive(self, name: str, k: int, stack: List[int]) -> List[int]:
        """The open brackets after the directive name at offset k (the offset of its line in the text)"""
        if name.startswith("if"):
            line_end = self.code.find("\n", k)
            false = bool(_IF_FALSE.match(self.code, k, len(self.code) if line_end == -1 else line_end))
            self.blocks.append([list(stack), None, false and name == "if", False])
            return stack
        if not self.blocks:
            return stack
        block = self.blocks[-1]
        if block[2]:  # the end of an #if false group: the brackets are those at its #if, as if it were not there
            if name == "endif":
                self.blocks.pop()
            else:  # the branch after it is read as a first branch (#else: the only one, compared with nothing)
                self.blocks[-1] = [block[0], None, False, name == "else"]
            return list(block[0])
        if block[3]:  # the #endif of the #else after an #if false group
            self.blocks.pop()
            return stack
        reference = block[0] if block[1] is None else block[1]
        if name != "endif" and block[1] is None:
            block[1] = stack
        elif len(stack) != len(reference):
            self.uncertain = True
        if name == "endif":
            self.blocks.pop()
            return stack if block[1] is None else block[1]
        return list(block[0])
