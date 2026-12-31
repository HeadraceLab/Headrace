"""
The passes of the R recognizer (r_symbols): the token pass over the masked text, then one statement pass per range
with an explicit bracket stack (frames), a function stack and the segments the free-name rules read. Linear: every
token is visited once, every frame pushed and popped once, and the lookups up a frame chain are bounded
(r_symbols.MAX_FRAME_CHAIN). The brackets and the names are read by the _Brackets and _Names mixins (r_frames), the
records the calls give (sources, packages, saves...) by _CallRecords (r_calls), the statement kinds and the name
resolution by _Resolution (r_resolve).
"""
from typing import Dict, List, Optional

from .r_calls import _CallRecords
from .r_frames import _Brackets, _Names
from .r_resolve import _Resolution
from .r_records import _TOKEN, MAX_FRAME_CHAIN, _CONTINUE, KEYWORDS, LOOP_OPERATORS, _string_value


class _Frame:
    """An open bracket: its kind ( [ [[ {, its token, the function and segment around it, and what the pass knows
    of it (a call's name and arguments, a head's keyword, the class or member list it is, a brace's statement)"""
    __slots__ = ("kind", "open", "fn", "saved_seg", "base_seg", "call", "last", "call_line", "head", "head_fn",
                 "args", "arg_start", "arg_name", "arg_first", "member_of", "fields_of", "class_of", "class_name",
                 "quoted", "forced", "stmt_start", "body_of", "loader", "outer_global", "local_fn", "saved_nest",
                 "first_fn")

    def __init__(self, kind: str, index: int, fn: Optional[int], seg: int):
        self.kind, self.open, self.fn, self.saved_seg = kind, index, fn, seg
        self.base_seg = -1
        self.call = self.last = self.head = self.head_fn = self.args = self.arg_name = self.arg_first = None
        self.call_line = self.arg_start = 0
        self.member_of = self.fields_of = self.class_of = self.class_name = None
        self.quoted = self.forced = False
        self.stmt_start = self.body_of = self.loader = self.local_fn = None
        self.outer_global = False
        self.saved_nest, self.first_fn = 0, 0


class _Fn:
    """A function (named or anonymous) and its frame; a local frame is the environment of a local() call, a frame
    for the names but no function (its code runs where the call is)"""
    __slots__ = ("parent", "name", "line", "end_line", "kind", "container", "top_level", "params", "bindings",
                 "depth", "generic", "local", "nonbrace", "nest_base", "nest_max")

    def __init__(self, parent: Optional[int], line: int, depth: int, nonbrace: int = 0, local: bool = False):
        self.parent, self.line, self.end_line, self.depth = parent, line, line, depth
        self.nonbrace, self.local = nonbrace, local
        self.name = self.container = None
        self.kind, self.top_level, self.generic = "function", False, False
        self.params: List[str] = []
        self.bindings = set()
        # The nesting depth (r_frames.nest_level): the level count where the function starts (where its braced
        # body opens, for an anonymous one) and the deepest level reached in it
        self.nest_base = self.nest_max = 0


class _Reader(_Brackets, _Names, _CallRecords, _Resolution):
    """One reading of a file's masked text; symbols() gives its RSymbols"""

    Frame, Fn = _Frame, _Fn
    # Whether the pass measures the nesting depth (r_symbols sets it when asked)
    nesting = False

    def __init__(self, code: str, masked: str, ranges, comments, masking, base):
        self.code, self.masked, self.masking, self.base, self.comments = code, masked, masking, base, comments
        self._tokenize(masked, ranges)
        self.fns: List[_Fn] = []
        self.fn_at: Dict[int, int] = {}
        self.brace_body: Dict[int, int] = {}
        self.head_ends = set()
        # the ) of each if, for and while head, whose { opens a nesting level
        self.level_heads = set()
        self.match: Dict[int, int] = {}
        self.open_of: Dict[int, int] = {}
        self.args_of: Dict[int, list] = {}
        self.seg_parent: List[int] = []
        self.seg_mark: List[bool] = []
        self.seg_forced: List[bool] = []
        self.uses: List[tuple] = []
        # the open [ frames, innermost last, and the base segment of every [ (data.table, r_frames.data_table_sign)
        self.brackets: List[_Frame] = []
        self.bracket_segs: List[int] = []
        # (the %do%, %dopar%, %dorng% or %:% token after a foreach() call, the names its named arguments bind)
        self.loop_ops: List[tuple] = []
        self.writes: List[tuple] = []
        # (name, target token, assignment operator or -1) of each binding outside any function (_Names.bind)
        self.top_binds: List[tuple] = []
        self.statements: List[tuple] = []
        self._init_records()

    def _tokenize(self, masked: str, ranges) -> None:
        """The tokens of every range: kinds K, texts T, offsets S and lines L, the bounds of each range, and the
        previous and next significant (non-newline) token of every token within its range"""
        K, T, S, L = self.K, self.T, self.S, self.L = [], [], [], []
        self.bounds = []
        line, pos = 1, 0
        for start, end in ranges:
            line += masked.count("\n", pos, start)
            first = len(K)
            for match in _TOKEN.finditer(masked, start, end):
                kind = match.lastgroup
                if kind == "end":  # the blanks at the range's end: no token
                    break
                text = match.group(kind)
                K.append(kind)
                T.append(text)
                S.append(match.start(kind))
                L.append(line)
                if kind == "nl":
                    line += 1
                elif kind in ("str", "bt"):
                    line += text.count("\n")
            line += masked.count("\n", max(S[-1] + len(T[-1]), start) if len(K) > first else start, end)
            pos = end
            self.bounds.append((first, len(K)))
        n = len(K)
        self.prev_sig, self.next_sig = [-1] * n, [-1] * n
        for first, last in self.bounds:
            seen = -1
            for i in range(first, last):
                self.prev_sig[i] = seen
                if K[i] != "nl":
                    seen = i
            seen = -1
            for i in range(last - 1, first - 1, -1):
                self.next_sig[i] = seen
                if K[i] != "nl":
                    seen = i

    # ---------- helpers ----------

    def name_text(self, i: int) -> str:
        text = self.T[i]
        if self.K[i] == "bt":
            return text[1:-1] if len(text) > 1 and text.endswith("`") else text[1:]
        if self.K[i] == "str":
            return self.str_value(i) or ""
        return text

    def str_value(self, i: int) -> Optional[str]:
        return _string_value(self.code[self.S[i]:self.S[i] + len(self.T[i])])

    def is_op(self, i: int, *texts: str) -> bool:
        return i >= 0 and self.K[i] == "op" and self.T[i] in texts

    def cur_fn(self) -> Optional[int]:
        return self.fn_stack[-1] if self.fn_stack else None

    def level_start(self) -> Optional[int]:
        if not self.stack:
            return self.top_start
        return self.stack[-1].stmt_start if self.stack[-1].kind == "{" else None

    def new_seg(self, parent: int, marked: bool = False, forced: bool = False) -> int:
        self.seg_parent.append(parent)
        self.seg_mark.append(marked)
        self.seg_forced.append(forced)
        return len(self.seg_parent) - 1

    def runs_now(self, fid: Optional[int]) -> bool:
        """Whether code in the frame fid runs when the file runs: no function around it but local() frames"""
        for _ in range(MAX_FRAME_CHAIN):
            if fid is None:
                return True
            if not self.fns[fid].local:
                return False
            fid = self.fns[fid].parent
        return False

    def is_global(self) -> bool:
        """Whether code here runs in the global environment: no function, and only braces around it"""
        return not self.fn_stack and self.nonbrace == 0

    # ---------- the statement pass ----------

    def run(self) -> None:
        for first, last in self.bounds:
            self.stack: List[_Frame] = []
            self.counts = {"(": 0, "[": 0, "[[": 0, "{": 0}
            self.nonbrace = 0
            self.nest = 0
            self.fn_stack: List[int] = []
            self.pending: List[int] = []
            self.top_start = None
            self.last = -1
            self.skip = -1
            self.seg = self.new_seg(-1)
            for i in range(first, last):
                if i == self.skip:
                    self.last = i
                elif self.K[i] == "nl":
                    self.newline(i)
                else:
                    self.token(i)
            self.finish_range()

    def token(self, i: int) -> None:
        kind, text = self.K[i], self.T[i]
        closer = kind == "op" and text in (")", "]", "}")
        if not closer:
            self.begin(i)
        if kind == "op":
            if text in ("(", "[", "[[", "{"):
                self.open(i)
            elif closer:
                self.close(i)
            elif text == ",":
                self.comma(i)
            elif text == ";":
                self.terminate()
            elif text == "<<-":
                self.replacement_write(i)
            elif text == "=":
                self.walrus(i)
            elif text == "~":
                self.seg_mark[self.seg] = True
            elif text in ("::", ":::"):
                self.package_reference(i)
            elif text in LOOP_OPERATORS:
                self.loop_operator(i)
            elif text == "\\" and self.is_op(self.next_sig[i], "("):
                self.function(i)
        elif kind == "id":
            if text == "function":
                self.function(i)
            elif text not in KEYWORDS:
                self.name(i)
        elif kind == "bt":
            self.name(i)
        elif kind == "str":
            self.string(i)
        self.last = i

    def begin(self, i: int) -> None:
        """A significant token: it may start a statement of its level, or an argument of its call"""
        top = self.stack[-1] if self.stack else None
        if top is None:
            if self.top_start is None:
                self.top_start = i
                self.seg = self.new_seg(-1)
        elif top.kind == "{":
            if top.stmt_start is None:
                top.stmt_start = i
                self.seg = self.new_seg(top.base_seg)
        elif top.arg_first is None and self.T[i] != ",":
            top.arg_first = i

    def newline(self, i: int) -> None:
        if self.stack and self.stack[-1].kind != "{":
            return
        p = self.last
        if self.level_start() is None or p < 0:
            return
        if (self.K[p] == "op" and (self.T[p] in _CONTINUE or self.T[p][0] == "%")) or p in self.head_ends \
                or (self.K[p] == "id" and self.T[p] in ("else", "repeat")):
            return
        q = self.next_sig[i]
        if self.stack and q >= 0 and self.K[q] == "id" and self.T[q] == "else":
            return
        self.terminate()

    def terminate(self) -> None:
        if self.stack and self.stack[-1].kind != "{":
            return
        start = self.level_start()
        if start is None:
            return
        self.end_pending(len(self.stack))
        self.statements.append((start, self.last, not self.stack, self.is_global()))
        if self.stack:
            self.stack[-1].stmt_start = None
        else:
            self.top_start = None

    def end_pending(self, depth: int) -> None:
        """End the one-expression bodies opened at depth or deeper, at the last significant token"""
        while self.pending and self.fns[self.pending[-1]].depth >= depth:
            self.end_fn(self.pending.pop(), self.last)

    def end_fn(self, fid: int, index: int) -> None:
        self.fns[fid].end_line = self.L[max(index, 0)] if self.L else self.fns[fid].line
        while self.fn_stack:
            if self.fn_stack.pop() == fid:
                break

    def finish_range(self) -> None:
        while self.stack:
            self.finalize(self.stack[-1], max(self.last, self.stack[-1].open))
        self.terminate()
        while self.pending:
            self.end_fn(self.pending.pop(), self.last)
        while self.fn_stack:
            self.end_fn(self.fn_stack[-1], self.last)
