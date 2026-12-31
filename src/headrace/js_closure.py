"""
JS/TS closure - where the quoting or the brackets of JavaScript/TypeScript code do not close (queue row AZL-31; read
by source_closure)

Where a template literal ends is decided once, by js_masking._js_template_walk, which the masking reads too (T-M3d of
design-repair-rf-20261212.md): this scan takes its template from that walk and counts the brackets of the code of
its holes and the literals and comments there that do not close; a } that closes a hole while a bracket opened in
that hole is still open closes nothing, and so does a ) or ] in a hole when no bracket that hole opened is open
(ECMAScript reads the code of a hole as one Expression: its closer cannot close a bracket opened before the template;
ledger N-60, line LH of design K13). Regex literals are told from division as js_masking tells them
(_js_regex_end). Linear: each character is read once.
"""
import re
from typing import Dict, List, Optional, Tuple

from .js_masking import _JS_COMMENT_END, _js_regex_end, _js_template_walk

_TOKEN = re.compile(r"['\"`/(){}\[\]]")
_QUOTE_STOP = {"'": re.compile(r"['\\\n]"), '"': re.compile(r'["\\\n]')}
_OPENERS = {")": "(", "]": "[", "}": "{"}


class _Scan:
    """One scan of JS/TS code: the open brackets, the comments so far (for _js_regex_end), the first literal or comment
    that does not close, and the closer that closes nothing, when a template's hole holds one (fault)"""

    def __init__(self, code: str):
        self.code, self.n = code, len(code)
        self.stack: List[int] = []
        self.comments: List[Tuple[int, int]] = []
        self.memo: Dict[int, tuple] = {}
        self.unclosed: Optional[int] = None
        self.cut = False  # whether that literal is a one-line string cut by its line break
        self.top: Optional[int] = None  # the last bracket opened with none open
        self.fault: Optional[int] = None

    def note(self, offset: int, cut: bool = False) -> None:
        if self.unclosed is None:
            self.unclosed, self.cut = offset, cut

    def quoted(self, k: int) -> int:
        """A '...' or "..." string from k: the offset after it (a line break or the end of the text cuts it)"""
        code, stop, j = self.code, _QUOTE_STOP[self.code[k]], k + 1
        while True:
            found = stop.search(code, j)
            if found is None:
                self.note(k)
                return self.n
            j = found.start()
            if code[j] == "\\":
                j += 2
                continue
            if code[j] == "\n":
                self.note(k, cut=True)
                return j
            return j + 1

    def template(self, k: int) -> Optional[int]:
        """The template whose backtick is at k, as js_masking._js_template_walk walks it: the offset after its closing
        backtick (or the end of the text), or None when a closer in a hole closes nothing (its offset in fault)"""
        code, n, holes = self.code, self.n, []
        for event in _js_template_walk(code, k, self.comments, self.memo):
            kind = event[0]
            if kind == "text" and event[2] >= n:
                self.note(event[3])
            elif kind == "string" and event[2] >= n:
                self.note(event[1])
            elif kind == "string" and code[event[2]] == "\n":
                self.note(event[1], cut=True)
            elif kind == "comment" and not event[3]:
                self.note(event[1])
            elif kind == "hole":
                holes.append(len(self.stack))
            elif kind == "open":
                self.opened(event[1])
            elif kind == "close" and self.closer(event[1], holes[-1] if holes else 0) is None:
                self.fault = event[1]
                return None
            elif kind == "hole end" and holes.pop() != len(self.stack):
                self.fault = event[1]  # a bracket opened in the hole is still open: this } closes nothing
                return None
            elif kind == "end":
                if holes:
                    self.note(k)  # a hole left open leaves its template unclosed
                return event[1] + 1
        return n

    def opened(self, k: int) -> None:
        self.top = k if not self.stack else self.top
        self.stack.append(k)

    def slash(self, k: int) -> int:
        """A / in code: a comment, a regex literal or division; the offset to read on from"""
        code = self.code
        if code.startswith("//", k):  # it ends at any LineTerminator, U+2028 and U+2029 included (ECMAScript)
            found = _JS_COMMENT_END.search(code, k)
            end = self.n if found is None else found.start()
        elif code.startswith("/*", k):
            end = code.find("*/", k + 2)
            if end == -1:
                self.note(k)
            end = self.n if end == -1 else end + 2
        else:
            end = _js_regex_end(code, k, self.comments, self.memo)
            return k + 1 if end is None else end + 1
        self.comments.append((k, end))
        return end

    def closer(self, k: int, floor: int = 0) -> Optional[int]:
        """A closing bracket at k: the offset to read on from, or None when it closes nothing. floor is the number of
        brackets that were open when the hole the closer stands in opened (0 outside a hole): a closer in a hole closes
        only a bracket that hole opened, never one below its floor (ledger N-60)"""
        ch = self.code[k]
        if len(self.stack) > floor and self.code[self.stack[-1]] == _OPENERS[ch]:
            self.stack.pop()
            return k + 1
        return None


def js_structure(code: str) -> Tuple[Optional[int], Tuple[Optional[int], bool, Optional[int]], bool]:
    """(the offset of the first literal or comment that does not close, (the offset of the first bracket that does not
    close, whether that bracket is a closer that closes nothing, the offset the structure is in doubt from: the first
    bracket still open there, else the bracket itself), whether that literal is a one-line string cut by its line
    break) of JS/TS code; None where everything closes. A hole left open leaves its template unclosed"""
    scan = _Scan(code)
    i = 0
    while True:
        found = _TOKEN.search(code, i)
        if found is None:
            break
        k, ch = found.start(), found.group()
        if ch in "'\"":
            i = scan.quoted(k)
        elif ch == "/":
            i = scan.slash(k)
        elif ch in "([{":
            scan.opened(k)
            i = k + 1
        else:
            i = scan.template(k) if ch == "`" else scan.closer(k)
            if i is None:
                k = k if scan.fault is None else scan.fault
                doubt = scan.stack[0] if scan.stack else k if scan.top is None else scan.top
                return scan.unclosed, (k, True, doubt), scan.cut
    first = scan.stack[0] if scan.stack else None
    return scan.unclosed, (first, False, first), scan.cut
