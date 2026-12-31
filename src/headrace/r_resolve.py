"""
The resolution of the R recognizer (a mixin of r_reader._Reader), after the statement pass: the kind of each
top-level statement and the top-level assignments, the free names (the NSE rules of design 9b over the segments, the
frames of the functions and of the class definitions), the global and closure writes (H3), and the RSymbols.
"""
from bisect import bisect_left, bisect_right
from typing import Dict, FrozenSet, List, Optional

from .r_records import (_DOTS, _FRAMEWORK_NAMES, _LITERAL_WORDS, _NAMES, DATA_TABLE_CALLS, DEFINITION_CALLS,
                        MAX_FRAME_CHAIN,
                        MAX_FREE_NAMES, MAX_LITERAL_TOKENS, QUIET_CALLS, REGISTRATION_CALLS, RAssignment, RCall,
                        RFunction, RSymbols)

_VALUE_KINDS = {"function": "function", "literal": "literal_constant", "alias": "alias"}
_STATEMENT_CALLS = {"library": "library", "require": "library", "source": "source", "sys.source": "source",
                    "tar_source": "source"}


class _Resolution:
    """The resolution and the RSymbols of a _Reader"""

    def symbols(self, document: bool) -> RSymbols:
        self.run()
        self.loader_marks.sort()
        self.tar_marks.sort()
        self._class_names: Dict[str, FrozenSet[str]] = {}
        top_level, assignments = self.classify_statements()
        assignments += self.bound_assignments(assignments)
        assignments += self.assign_calls
        assignments.sort(key=lambda item: item.line)
        global_writes, closure_writes = self.resolve_writes()
        free_names, free_now = self.free_names()
        return RSymbols(
            functions=self.functions(), classes=tuple(sorted(self.classes, key=lambda item: item.line)),
            class_fields={name: tuple(sorted(fields)) for name, fields in self.class_fields.items()},
            assignments=tuple(assignments), calls=self.calls(), sources=tuple(sorted(self.sources, key=_line)),
            saves=tuple(sorted(self.saves, key=_line)), loads=tuple(sorted(self.loads, key=_line)),
            packages=tuple(sorted(self.packages, key=_line)), free_names=free_names, free_now=free_now,
            global_writes=global_writes, closure_writes=closure_writes, top_level=tuple(top_level),
            s3_registrations=tuple(sorted(self.s3, key=lambda item: item[2])),
            opaque_from=min(self.opaque) if self.opaque else None, document=document)

    def functions(self):
        named = [RFunction(fn.name, fn.line, max(fn.end_line, fn.line),
                           "generic" if fn.generic and fn.kind == "function" else fn.kind, fn.container,
                           fn.top_level, tuple(fn.params), fn.nest_max) for fn in self.fns if fn.name is not None]
        return tuple(sorted(named + self.s4, key=lambda item: item.line))

    def calls(self):
        nearest: List[Optional[int]] = []
        for fid, fn in enumerate(self.fns):
            nearest.append(fid if fn.name is not None else nearest[fn.parent] if fn.parent is not None else None)
        found = []
        for name, line, start, end, fid in self.calls_raw:
            holder = nearest[fid] if fid is not None else None
            enclosing = self.fns[holder].name if holder is not None else None
            found.append((start, RCall(name, line, (start, end), self.runs_now(fid), enclosing is not None, enclosing)))
        found.sort(key=lambda item: item[0])
        return tuple(call for _, call in found)

    # ---------- statements ----------

    def roxygen_lines(self) -> set:
        lines = set()
        if not self.comments:
            return lines
        newlines = [k for k, c in enumerate(self.masked) if c == "\n"]
        for start, _ in self.comments:
            if self.code.startswith("#'", start):
                lines.add(bisect_left(newlines, start) + 1)
        return lines

    def classify_statements(self):
        top_level, assignments = [], []
        self._roxygen = self.roxygen_lines()
        self._statement_at_end = {end: start for start, end, _, _ in self.statements}
        for start, end, top, global_ in sorted(self.statements):
            if end < start or not (top or global_):
                continue
            kind, assignment = self.classify(start, end)
            if top:
                top_level.append((self.L[start], kind))
            if assignment is not None and global_:
                assignments.append(assignment)
        return top_level, assignments

    def classify(self, s: int, e: int):
        """(the statement's kind, its assignment or None) for the statement of tokens s to e"""
        q = self.next_sig[s]
        target = value = None
        end = e
        if self.K[s] in ("id", "bt", "str") and 0 <= q <= e and self.is_op(q, "<-", "<<-", "="):
            target, value = s, self.next_sig[q]
        elif self.K[e] in _NAMES and e > s and self.is_op(self.prev_sig[e], "->", "->>"):
            target, value, end = e, s, self.prev_sig[self.prev_sig[e]]
        if target is None:
            return self.statement_kind(s, e), None
        kind_of_value = self.value_kind(value, end) if 0 <= value <= end else "value"
        if kind_of_value == "value" and target == s and 0 <= value <= end:
            local_fn = _local_function(self, value, end)
            if local_fn is not None:  # name <- local({ ...; function(...) ... }) defines a function (Addendum 10 (5))
                fn = self.fns[local_fn]
                fn.name, fn.line, fn.top_level = self.name_text(target), self.L[target], True
                kind_of_value = "function"
        if kind_of_value == "function" and target == e:  # function(x) x -> f assigns in the body
            fid = self.fn_at.get(value, self.fn_at.get(self.next_sig[value]))
            if fid is not None and self.fns[fid].name is None:
                return self.statement_kind(s, e), None
        assignment = RAssignment(self.name_text(target), self.L[target], kind_of_value)
        kind = _VALUE_KINDS.get(kind_of_value)
        if kind is None:
            last = self.call_last(value, end) if 0 <= value <= end else None
            kind = "definition_call" if last in DEFINITION_CALLS else \
                "registration" if last in REGISTRATION_CALLS else "assignment"
        return kind, assignment

    def bound_assignments(self, recorded) -> List[RAssignment]:
        """The global bindings no statement start names: a target inside a brace-less if, else or loop body, a
        top-level for variable (kind value) and the inner targets of a chain (a <- b <- 1); the value kind read up
        to the statement's end or an else of the same level, at most MAX_LITERAL_TOKENS tokens"""
        seen = {(item.name, item.line) for item in recorded}
        ends = sorted((start, end) for start, end, top, global_ in self.statements if top or global_)
        starts = [start for start, _ in ends]
        found = []
        for name, at, op in self.top_binds:
            if (name, self.L[at]) in seen:
                continue
            kind = "value"
            k = bisect_right(starts, at) - 1
            if op >= 0 and k >= 0:
                kind = _bound_value_kind(self, self.next_sig[op], ends[k][1])
            found.append(RAssignment(name, self.L[at], kind))
        return found

    def is_literal(self, i: int) -> bool:
        return self.K[i] in ("num", "str") or (self.K[i] == "id" and self.T[i] in _LITERAL_WORDS)

    def value_kind(self, v: int, e: int) -> str:
        K, T, nxt = self.K, self.T, self.next_sig
        if (K[v] == "id" and T[v] == "function") or self.is_op(v, "\\") \
                or (self.is_op(v, "(") and nxt[v] >= 0 and nxt[v] in self.fn_at):
            return "function"
        if (v == e and self.is_literal(v)) or (self.is_op(v, "-", "+") and nxt[v] == e and K[e] == "num"):
            return "literal"
        if K[v] == "id" and T[v] == "c" and self.is_op(nxt[v], "(") and self.match.get(nxt[v]) == e:
            inner = self.sig((nxt[v] + 1, e))
            if inner is not None and all(self.is_literal(j) or self.is_op(j, ",") for j in inner):
                return "literal"
        if v == e and K[v] in _NAMES:
            return "alias"
        if K[v] in _NAMES and self.is_op(nxt[v], "::", ":::") and nxt[nxt[v]] == e and K[e] in _NAMES:
            return "alias"
        return "value"

    def call_last(self, v: int, e: int) -> Optional[str]:
        """The last name of the call that spans v to e exactly, else None"""
        j, last = v, None
        for _ in range(32):
            if j < 0 or j > e or self.K[j] not in _NAMES:
                return None
            last, q = self.name_text(j), self.next_sig[j]
            if self.is_op(q, "::", ":::", "$", "@"):
                j = self.next_sig[q]
                continue
            return last if self.is_op(q, "(") and self.match.get(q) == e else None
        return None

    def marked(self, marks: List[int], s: int, e: int) -> bool:
        k = bisect_left(marks, s)
        return k < len(marks) and marks[k] <= e

    def statement_kind(self, s: int, e: int) -> str:
        roxygen = self.L[s] - 1 in self._roxygen
        if s == e and self.K[s] == "id" and self.T[s] == "NULL":
            return "roxygen_null" if roxygen else "other"
        if roxygen and self.K[s] in _NAMES and self.is_op(self.next_sig[s], "::", ":::") \
                and self.next_sig[self.next_sig[s]] == e:
            return "reexport"
        if self.marked(self.loader_marks, s, e):
            return "source"
        last = self.call_last(s, e)
        if last is not None:
            if last in DEFINITION_CALLS:
                return "definition_call"
            if last in REGISTRATION_CALLS:
                return "registration"
            if last in ("list", "tar_plan") and self.marked(self.tar_marks, s, e):
                return "target_list"
            if last == "methods" and self.K[s] in _NAMES and self.is_op(self.next_sig[s], "$") \
                    and self.name_text(s) in self.class_kind:
                return "definition_call"
            if last in QUIET_CALLS and e in self.open_of:
                inner = self.call_last(self.next_sig[self.open_of[e]], self.prev_sig[e])
                if inner in ("library", "require"):
                    return "library"
            return _STATEMENT_CALLS.get(last, "other")
        return "registration" if self.replacement_last(s, e) == "method" else "other"

    def replacement_last(self, s: int, e: int) -> Optional[str]:
        """The last name of f(...) in a top-level f(...) <- value"""
        j = s
        for _ in range(32):
            if j < 0 or j > e or self.K[j] not in _NAMES:
                return None
            q = self.next_sig[j]
            if self.is_op(q, "::", ":::"):
                j = self.next_sig[q]
                continue
            close = self.match.get(q) if self.is_op(q, "(") else None
            return self.name_text(j) if close is not None and self.is_op(self.next_sig[close], "<-") else None
        return None

    # ---------- names ----------

    def class_names(self, container: str) -> FrozenSet[str]:
        """The names a method of the class sees besides its own frame: the fields and members of the class and of
        the classes of the same file it inherits from, and the framework's names (self, private, super; .self...)"""
        found = self._class_names.get(container)
        if found is not None:
            return found
        names, seen, current = set(), set(), container
        for _ in range(16):
            if current is None or current in seen:
                break
            seen.add(current)
            names |= self.class_fields.get(current, set())
            names.update(_FRAMEWORK_NAMES.get(self.class_kind.get(current), ()))
            parent = self.inherits.get(current)
            current = self.class_alias.get(parent, parent)
        found = self._class_names[container] = frozenset(names)
        return found

    def frame_has(self, fid: int, name: str) -> bool:
        fn = self.fns[fid]
        return fn.kind == "method" and fn.container is not None and name in self.class_names(fn.container)

    def bound(self, name: str, fid: Optional[int]) -> bool:
        for _ in range(MAX_FRAME_CHAIN):
            if fid is None:
                return False
            if name in self.fns[fid].bindings or self.frame_has(fid, name):
                return True
            fid = self.fns[fid].parent
        return True

    def loop_scopes(self) -> Dict[str, tuple]:
        """Per foreach loop variable, the token ranges of the right operands that bind it, merged into disjoint
        ranges: (the first token after each operator, sorted; the last token of each)"""
        ranges: Dict[str, List[List[int]]] = {}
        for op, names in self.loop_ops:
            end = self.operand_end(op)
            for name in names:
                ranges.setdefault(name, []).append([op + 1, end])
        merged: Dict[str, tuple] = {}
        for name, spans in ranges.items():
            spans.sort()
            joined = [spans[0]]
            for start, end in spans[1:]:
                if start <= joined[-1][1]:
                    joined[-1][1] = max(joined[-1][1], end)
                else:
                    joined.append([start, end])
            merged[name] = ([start for start, _ in joined], [end for _, end in joined])
        return merged

    def uses_data_table(self) -> bool:
        """Whether the file uses data.table (data.table::, library(data.table) and the other package calls, setDT(),
        fread()): every [ of such a file is read as a data.table's (wave 4 ruling P2a)"""
        return any(package.name == "data.table" for package in self.packages) \
            or any(call[0] in DATA_TABLE_CALLS for call in self.calls_raw)

    def free_names(self):
        if self.uses_data_table():
            for seg in self.bracket_segs:
                self.seg_mark[seg] = True
        excluded: List[bool] = []
        for seg, parent in enumerate(self.seg_parent):
            excluded.append(False if self.seg_forced[seg] else
                            self.seg_mark[seg] or (parent >= 0 and excluded[parent]))
        loops = self.loop_scopes()
        free: Dict[str, int] = {}
        now: Dict[str, int] = {}
        for name, line, fid, seg, forced, call, index in self.uses:
            if name in now or (excluded[seg] and not forced) or (call and name in self.base) or _DOTS.fullmatch(name):
                continue
            if name in loops:
                starts, ends = loops[name]
                at = bisect_right(starts, index) - 1
                if at >= 0 and index <= ends[at]:
                    continue
            if name in free and not self.runs_now(fid):
                continue
            if not self.bound(name, fid):
                free.setdefault(name, line)
                if self.runs_now(fid):
                    now[name] = line
                if len(free) > MAX_FREE_NAMES:
                    return None, ()
        return tuple(free.items()), tuple(now.items())

    def resolve_writes(self):
        """<<- and ->> targets: a write to an enclosing function's binding is a closure write, one to a field of the
        class definition a method belongs to (or of its holders) is neither, every other one is a global write"""
        global_writes, closure_writes = [], []
        for name, line, fid, in_call in self.writes:
            verdict = "global"
            if fid is not None and self.frame_has(fid, name):
                verdict = "field"
            elif in_call and name in self.fns[fid].bindings:
                verdict = "closure"
            elif fid is not None:
                parent = self.fns[fid].parent
                for _ in range(MAX_FRAME_CHAIN):
                    if parent is None:
                        break
                    if name in self.fns[parent].bindings:
                        verdict = "closure"
                        break
                    if self.frame_has(parent, name):
                        verdict = "field"
                        break
                    parent = self.fns[parent].parent
                else:
                    verdict = "field"
            if verdict == "global":
                global_writes.append((name, line))
            elif verdict == "closure":
                closure_writes.append((name, line))
        return tuple(sorted(global_writes, key=lambda item: item[1])), \
            tuple(sorted(closure_writes, key=lambda item: item[1]))


def _line(record) -> int:
    return record.line


def _bound_value_kind(r, v: int, e: int) -> str:
    """The value kind of the expression from v to the first else of its level or e"""
    last, j = -1, v
    for _ in range(MAX_LITERAL_TOKENS):
        if j < 0 or j > e or (r.K[j] == "id" and r.T[j] == "else"):
            break
        last = j
        j = r.next_sig[r.match.get(j, j)] if r.is_op(j, "(", "[", "[[", "{") else r.next_sig[j]
    else:
        return "value"
    return r.value_kind(v, last) if v >= 0 and last >= v else "value"


def _local_function(r, v: int, e: int) -> Optional[int]:
    """The anonymous function a top-level local({ ... }) spanning v to e ends with: the last statement of its
    braces is a function expression; None otherwise"""
    if r.K[v] != "id" or r.T[v] != "local" or not r.is_op(r.next_sig[v], "("):
        return None
    opened = r.next_sig[v]
    brace = r.next_sig[opened]
    if r.match.get(opened) != e or not r.is_op(brace, "{") or r.match.get(brace) is None:
        return None
    start = r._statement_at_end.get(r.prev_sig[r.match[brace]])
    fid = r.fn_at.get(start) if start is not None else None
    if fid is None or r.fns[fid].name is not None or r.fns[fid].kind != "function":
        return None
    return fid
