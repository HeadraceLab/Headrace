"""The preprocessor directives of the C++ declaration walk (cpp_walk.py): reading one directive from its span, and
the part of the walk that meets them (_Directives): the #if gates each record carries, the frames an #else goes back
to, the directives inside a pending head, and the branches the walk passes over. Split out of cpp_walk.py; cpp_walk
and cpp_symbols re-export every name moved out of cpp_walk.py."""

import re
from bisect import bisect_left
from typing import List

from .budgets import limit, over_budget_cut
from .cpp_records import CppDirective, CppInclude, _Token
from .cpp_gates import _condition, _split_top
from .cpp_walk_state import _PENDING, _State


# The #if stack keeps at most this many frames (a record under deeper nesting carries the outermost ones and then
# cpp_gates.GATES_TRUNCATED): the number of the row "#if depth" of the one table (budgets.TABLE), asked once here
MAX_IF_DEPTH = limit("#if depth", "cpp")
# What the #if past the limit leaves out, as the walk says it (the consequence of its cut): its stack ends in
# cpp_gates.GATES_TRUNCATED, exclusive with every other in the duplicate names (duplicate bodies read no stack) and, for
# an include, in the include cycles, which the second sentence adds. The checks of each are the row's: the walk asks
# for those of a cut that holds an include where it met one past the limit. The cut is said once a file, at the first
# #if past the limit, so the sentences speak of every #if past it: those inside the first, and those of a later block
_PAST_IF_DEPTH = ("it and every other #if past the limit are not followed: a declaration under any of them is never "
                  "compared by name for duplicates")
_PAST_IF_DEPTH_INCLUDE = (f"{_PAST_IF_DEPTH}, and an include cycle through an include under any of them may not be "
                          "found")
# The most earlier conditions an #elif gate negates (review round 1 H1): an #elif with more earlier conditions in its
# chain carries its own condition only, so the gate text of a long chain stays linear in the source
MAX_ELIF_NEGATIONS = 8
# The condition of an include guard's #ifndef X or #if !defined(X) in its normal form
_GUARD_CONDITION = re.compile(r"!defined\((\w+)\)")
_DIRECTIVE = re.compile(r"#\s*([A-Za-z_]\w*)?\s*(.*)", re.DOTALL)
_LINE_COMMENT = re.compile(r"//[^\n]*")
_CONTINUATION = re.compile(r"\\\r?\n")


# ---------- reading a directive ----------


def _without_block_comments(text: str) -> str:
    """text with each closed /* ... */ comment as one blank (lines included); an opener with no */ after it, and
    everything after it, stays. One pass: the regex /\\*.*?\\*/ tried each opener of an unclosed run to the end
    (finding 14-13)"""
    parts, done = [], 0
    while True:
        opener = text.find("/*", done)
        closer = text.find("*/", opener + 2) if opener >= 0 else -1
        if closer < 0:
            break
        parts += [text[done:opener], " "]
        done = closer + 2
    parts.append(text[done:])
    return "".join(parts)


def _negated(condition: str) -> str:
    """!(C), with !(defined(X)) written !defined(X) and !(!defined(X)) written defined(X)"""
    if re.fullmatch(r"defined\(\w+\)", condition):
        return "!" + condition
    if re.fullmatch(r"!defined\(\w+\)", condition):
        return condition[1:]
    return f"!({condition})"


def _read_directive(text: str, line: int) -> CppDirective:
    text = _CONTINUATION.sub("", text)  # translation phase 2 deletes a splice, inside a name too (ledger N-27)
    text = _without_block_comments(text)
    found = _DIRECTIVE.match(text)
    name = (found.group(1) or "") if found else ""
    rest = found.group(2) if found else ""
    if name == "include":
        operand = re.match(r'\s*("[^"\n]*"|<[^>\n]*>)', rest)
        if operand is None:
            return CppDirective("include", line, "", "")  # #include MACRO: no include
        written = operand.group(1)
        return CppDirective("include", line, written, "local" if written[0] == '"' else "system")
    rest = _LINE_COMMENT.sub(" ", rest)
    if name == "define":
        macro = re.match(r"\s*([^\W\d]\w*)(\()?", rest)
        if macro is None:
            return CppDirective("define", line, "", "")
        return CppDirective("define", line, macro.group(1), "function" if macro.group(2) else "object")
    if name in ("ifdef", "elifdef"):
        return CppDirective(name, line, f"defined({rest.strip().split(' ')[0] if rest.strip() else ''})", "")
    if name in ("ifndef", "elifndef"):
        return CppDirective(name, line, f"!defined({rest.strip().split(' ')[0] if rest.strip() else ''})", "")
    if name in ("if", "elif"):
        return CppDirective(name, line, _condition(rest), "")
    return CppDirective(name, line, "", "")


class _Directives(_State):
    def directive(self, token: _Token, in_head: bool = False) -> None:
        item = self.directives[token.index]
        name = item.name
        if name == "include" and item.value:
            kind = item.detail
            self.includes.append(CppInclude(f"{kind}:{item.value[1:-1].strip()}", item.value, kind, item.line,
                                            self.current_gates()))
            if self.ignored_gates:
                self.include_past_the_limit()
            return
        if name == "define" and item.value:
            self.record("constant", item.line, name=item.value, kind="macro", container="", out_of_line=False)
            return
        if name not in ("if", "ifdef", "ifndef", "elif", "elifdef", "elifndef", "else", "endif"):
            return
        if not self.ignored_gates:  # past the limit every record carries one stack, whatever its own conditions
            self.gates_cache = None
        if name in ("if", "ifdef", "ifndef"):
            if len(self.gates) == MAX_IF_DEPTH:
                # the limit reached is said where it is reached, once a file (the lead's ruling 1 on k16qt-2); no include
                # is past it yet (include_past_the_limit)
                self.cut_once(over_budget_cut("", "#if depth", _PAST_IF_DEPTH, "cpp", at=item.line, own=True))
            if len(self.gates) >= MAX_IF_DEPTH:
                # Past the limit the condition is not kept; the frames are, so that a later branch and the #endif go
                # back to them as within it (the limit costs a declaration its conditions, never its scope)
                self.ignored_gates += 1
                condition, conditions, guard = "", [], False
            else:
                condition, conditions, guard = item.value, [item.value], self.include_guard(token.index)
            gate = [item.line, 0, condition, conditions, None if in_head else self.frames, None, in_head, guard,
                    self.frames, _PENDING]
            self.gates.append(gate)
            if in_head and self.head_opened is not None:
                self.head_opened.append(gate)
        elif name == "endif":
            if self.gates:
                frame = self.gates.pop()
                if self.ignored_gates:
                    self.ignored_gates -= 1
                    if not self.ignored_gates:
                        self.gates_cache = None
                if frame[5] is not None and not in_head and not frame[6]:
                    self.frames = frame[5]
        elif self.gates:
            self.later_branch(item, in_head)

    def include_past_the_limit(self) -> None:
        """An #include past the limit of #if nesting: the file's one cut of the row "#if depth" is made again, at the line
        it stands at, as one that holds an include (the lead's ruling on k16qtb-2)"""
        for index, kept in enumerate(self.cuts):
            if kept.rule == "#if depth" and kept.consequence != _PAST_IF_DEPTH_INCLUDE:
                self.cuts[index] = over_budget_cut("", "#if depth", _PAST_IF_DEPTH_INCLUDE, "cpp", at=kept.at, own=True,
                                                   holding="include")

    def later_branch(self, item: CppDirective, in_head: bool) -> None:
        """An #else, #elif, #elifdef or #elifndef of the innermost open #if: its gate takes the branch's condition
        (branch_condition; past the limit of #if nesting no condition is kept), and at statement level the frames go
        back to those at the #if, at any depth"""
        frame = self.gates[-1]
        if not self.ignored_gates:
            self.branch_condition(item, frame)
        if not in_head and frame[4] is not None and not frame[6]:
            if frame[5] is None:
                frame[5] = self.frames
            self.frames = frame[4]

    @staticmethod
    def branch_condition(item: CppDirective, frame: list) -> None:
        """The gate frame takes the condition of its next branch: the negation of each earlier condition and then its
        own (see the module docstring of cpp_symbols)"""
        name = item.name
        frame[1] += 1
        frame[7] = False  # a later branch of an include guard is an ordinary gate
        earlier = frame[3]
        if name == "else":
            frame[2] = _negated(earlier[0]) if len(earlier) == 1 else \
                " && ".join(_negated(condition) for condition in earlier)
        elif len(earlier) > MAX_ELIF_NEGATIONS:  # review round 1 H1: beyond the cap, the own condition only
            frame[2] = item.value
            earlier.append(item.value)
        else:  # item 18: !(earlier) && ... && (own condition), as an #else is written
            own = item.value
            if len(_split_top(own, "||")) > 1 or "?" in own:
                own = f"({own})"
            frame[2] = " && ".join([_negated(condition) for condition in earlier] + ([own] if own else []))
            earlier.append(item.value)

    def include_guard(self, index: int) -> bool:
        """Whether the #ifndef X or #if !defined(X) at index of the directive list is an include guard (Addendum 6
        item 7): the next directive is #define X, with nothing but blank lines and comments between them"""
        item = self.directives[index]
        guarded = _GUARD_CONDITION.fullmatch(item.value) if item.name in ("ifndef", "if") else None
        if guarded is None or index + 1 >= len(self.directives):
            return False
        following = self.directives[index + 1]
        return following.name == "define" and following.value == guarded.group(1) \
            and not self.masked[self.spans[index][1]:self.spans[index + 1][0]].strip()

    def skip_dir(self, j: int) -> int:
        """Directives inside a pending head (R6): processed for the gates, each once however often a head is read
        again; the later branches of an #if opened in the head are passed over to its #endif"""
        tokens = self.tokens
        while j < self.n and tokens[j].kind == "dir":
            if j in self.jumps:
                j = self.jumps[j]
                continue
            if j <= self.dir_mark:
                j += 1
                continue
            self.dir_mark = j
            name = self.directives[tokens[j].index].name
            if name in ("if", "ifdef", "ifndef"):
                self.head_ifs += 1
                self.directive(tokens[j], True)
                j += 1
            elif name in ("else", "elif", "elifdef", "elifndef") and self.head_ifs:
                self.head_ifs -= 1
                j = self.pass_over(j)
            elif name == "endif" and self.head_ifs:
                self.head_ifs -= 1
                self.directive(tokens[j], True)
                j += 1
            else:
                self.directive(tokens[j], True)
                j += 1
        return j

    def directive_at(self, i: int, token: _Token) -> int:
        """tokens[i] is a directive the walk meets between statements: processed once (a head that read it processed
        it already), and passed over to its #endif when it is a later branch of an #if opened in a head whose
        statement is unfinished (opened_in_head); returns the index the walk goes on at"""
        if i in self.jumps:
            return self.jumps[i]
        if i <= self.dir_mark:
            return i + 1
        self.dir_mark = i
        name = self.directives[token.index].name
        if name in ("else", "elif", "elifdef", "elifndef") and self.opened_in_head():
            return self.pass_over(i)  # the head reached its body inside the first branch
        self.directive(token)
        return i + 1

    def pass_over(self, j: int) -> int:
        """tokens[j] is an #else, #elif, #elifdef or #elifndef of an #if opened inside a head: the walk passes over
        the code of the rest of that #if to its matching #endif (the first branch is the head's), its directives
        still read (the includes of every branch are recorded, with their gates); returns the index after the
        #endif"""
        tokens = self.tokens
        depth = 0
        first = j
        self.directive(tokens[j], True)
        j += 1
        while j < self.n:
            if tokens[j].kind == "dir":
                inner = self.directives[tokens[j].index].name
                if inner in ("if", "ifdef", "ifndef"):
                    depth += 1
                elif inner == "endif":
                    if depth == 0:
                        break
                    depth -= 1
                self.directive(tokens[j], True)  # Addendum 8 item 5: every branch's includes are read
            j += 1
        self.passed_over.append((first, j))
        if j < self.n:
            self.directive(tokens[j], True)
            j += 1
        self.dir_mark = max(self.dir_mark, j - 1)
        self.jumps[first] = j
        return j

    def opened_in_head(self) -> bool:
        """Whether the later branches of the innermost open #if, met by the walk, are passed over: it was opened
        inside a head, and the statement that head began is unfinished (N1, Addendum 11): the body the head opened is
        still open (or the head was read outside the walk's own head reading). When the statement finished in the
        first branch (a ;, or a body opened and closed again, or a macro line passed over as a statement), the #if
        becomes an ordinary one: its later branches are read as new statements, from the frames at the #if"""
        if not self.gates or not self.gates[-1][6]:
            return False
        gate = self.gates[-1]
        holder = gate[9]
        if holder is _PENDING:
            return True
        frame = self.frames
        while holder is not None and frame is not None:
            if frame is holder:
                return True
            frame = frame.parent
        gate[6] = False
        gate[4] = gate[8]
        return False

    def live(self, start: int, end: int) -> List[_Token]:
        """The tokens between start and end that are no directive and lie in no passed-over branch"""
        tokens = self.tokens[start:end]
        ranges = self.passed_over
        if not ranges or ranges[-1][1] < start:
            return [token for token in tokens if token.kind != "dir"]
        excluded = set()
        for first, last in ranges[max(0, bisect_left(ranges, (start, -1)) - 1):]:
            if first > end:
                break
            excluded.update(range(max(first, start), min(last, end) + 1))
        return [token for index, token in enumerate(tokens, start) if token.kind != "dir" and index not in excluded]
