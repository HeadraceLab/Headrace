"""
The frames of the R recognizer's statement pass (mixins of r_reader._Reader): the brackets (_Brackets: calls, heads,
arguments, the closing rules of ] and ]]) and the names (_Names: functions and their definitions, parameters,
argument names, binding targets, uses, <<- writes, local frames).
"""

from .r_records import (_NAMES, DATA_TABLE_ARGUMENTS, DATA_TABLE_SYMBOLS, KEYWORDS, LOOP_OPERATORS, MAX_FRAME_CHAIN,
                        QUOTE_CALLS)


# The annotations "_Frame" and "_Fn" name classes of r_reader, which imports this module: an import of them here
# would close an import cycle, so their lines carry noqa F821
class _Brackets:
    """The bracket methods of a _Reader"""

    def open(self, i: int) -> None:
        text, p = self.T[i], self.prev_sig[i]
        frame = self.Frame(text, i, self.cur_fn(), self.seg)
        frame.outer_global = self.is_global()
        if text == "(":
            if p >= 0 and ((self.K[p] == "id" and self.T[p] in ("if", "for", "while", "function"))
                           or self.is_op(p, "\\")):
                frame.head = "function" if self.T[p] in ("function", "\\") else self.T[p]
                frame.head_fn = self.fn_at.get(p)
            elif p >= 0 and self.K[p] in _NAMES and self.T[p] not in KEYWORDS:
                self.call_frame(frame, p)
        elif text == "{":
            frame.body_of = self.brace_body.pop(i, None)
            frame.saved_nest = self.nest
            if self.nesting:
                self.nest_level(frame, p)
            parent = self.stack[-1] if self.stack else None
            if frame.body_of is None and parent is not None and parent.args is not None:
                self.local_frame(frame)  # A braced argument of a call: test_that("...", {...}), observe({...})
            frame.forced = self.is_op(p, "{")
            frame.loader = self.loader_brace.pop(i, None)
            if frame.loader is not None:
                self.loaders.append(frame.loader)
        frame.base_seg = self.new_seg(self.seg, False, frame.forced)
        self.seg = frame.base_seg if text == "{" else self.new_seg(frame.base_seg, frame.quoted)
        if text != "{":
            self.nonbrace += 1
        if text == "[":
            self.brackets.append(frame)
            self.bracket_segs.append(frame.base_seg)
        self.counts[text] += 1
        self.stack.append(frame)

    def call_frame(self, frame: "_Frame", p: int) -> None:  # noqa: F821
        """A ( after a name: a call, with its name as written, its arguments, and what it is to the class and member
        rules and to the free-name rules"""
        frame.call, first = self.callee(p)
        frame.last = self.name_text(p)
        frame.call_line = self.L[first]
        frame.args, frame.arg_start = [], frame.open + 1
        frame.first_fn = len(self.fns)
        frame.quoted = frame.last in QUOTE_CALLS or frame.last in self.masking
        self.class_frame(frame, first)
        if frame.last in ("UseMethod", "standardGeneric") and self.cur_fn() is not None:
            self.fns[self.cur_fn()].generic = True
        if frame.last.startswith("tar_"):
            self.tar_marks.append(frame.open)
        if frame.call in ("local", "base::local"):
            self.local_frame(frame)

    def callee(self, p: int):
        """The name of the call whose last name token is p, as written (pkg::f, obj$f), and its first token"""
        parts, j = [self.name_text(p)], p
        while len(parts) < 32:
            q = self.prev_sig[j]
            r = self.prev_sig[q] if q >= 0 else -1
            if not (self.is_op(q, "::", ":::", "$", "@") and r >= 0 and self.K[r] in _NAMES):
                break
            parts += [self.T[q], self.name_text(r)]
            j = r
        return "".join(reversed(parts)), j

    def close(self, i: int) -> None:
        text = self.T[i]
        wanted = {")": ("(",), "}": ("{",), "]": ("[", "[[")}[text]
        if not any(self.counts[kind] for kind in wanted):
            return
        while self.stack:
            frame = self.stack[-1]
            self.finalize(frame, i)
            if frame.kind in wanted:
                break
        if frame.kind == "[[" and self.is_op(self.next_sig[i], "]"):
            self.skip = self.next_sig[i]
            self.open_of[self.skip] = frame.open

    def finalize(self, frame: "_Frame", i: int) -> None:  # noqa: F821
        self.stack.pop()
        self.counts[frame.kind] -= 1
        if frame.kind != "{":
            self.nonbrace -= 1
        if frame.kind == "[":
            self.brackets.pop()
        self.match[frame.open] = i
        self.open_of[i] = frame.open
        self.end_pending(len(self.stack) + 1)
        if frame.kind == "{":
            self.nest = frame.saved_nest
            if frame.stmt_start is not None:
                self.statements.append((frame.stmt_start, self.last, False, frame.fn is None and frame.outer_global))
            if frame.body_of is not None:
                self.end_fn(frame.body_of, i)
        if frame.local_fn is not None:
            self.end_fn(frame.local_fn, i)
        if frame.loader is not None:
            self.loaders.pop()
        self.seg = frame.saved_seg
        if frame.args is not None:
            frame.args.append(self.arg_record(frame, i))
            self.args_of[frame.open] = frame.args
            self.call_done(frame, i)
        if frame.head is not None:
            self.head_done(frame, i)

    def arg_record(self, frame: "_Frame", end: int) -> tuple:  # noqa: F821
        """(name, the first token of the value, the end) of the argument that ends at end"""
        start = frame.arg_first if frame.arg_first is not None else end
        if frame.arg_name is not None and frame.arg_first is not None:
            equals = self.next_sig[frame.arg_first]
            start = self.next_sig[equals] if 0 <= equals < end else end
            start = end if start < 0 or start > end else start
        return frame.arg_name, start, end

    def comma(self, i: int) -> None:
        top = self.stack[-1] if self.stack else None
        if top is None or top.kind == "{":
            return
        self.end_pending(len(self.stack))
        if top.args is not None:
            top.args.append(self.arg_record(top, i))
        top.arg_name = top.arg_first = None
        self.seg = self.new_seg(top.base_seg, top.quoted)

    def head_done(self, frame: "_Frame", i: int) -> None:  # noqa: F821
        self.head_ends.add(i)
        if frame.head in ("if", "for", "while"):
            self.level_heads.add(i)
        if frame.head == "function" and frame.head_fn is not None:
            q = self.next_sig[i]
            if self.is_op(q, "{"):
                self.brace_body[q] = frame.head_fn
            elif q >= 0:
                self.pending.append(frame.head_fn)
            else:
                self.end_fn(frame.head_fn, i)
        elif frame.head == "for":
            self.for_loader(frame, i)

    def nest_level(self, frame: "_Frame", p: int) -> None:  # noqa: F821
        """The nesting depth (braces only, ruling N4): the { of an if, for or while head, of else and repeat, and of
        an anonymous function's body open a level; the deepest level is kept on every function from the innermost
        out to the first named one (a local frame takes none), each counted from where it starts"""
        anonymous = frame.body_of is not None and self.fns[frame.body_of].name is None
        if not anonymous and p not in self.level_heads and not (
                p >= 0 and self.K[p] == "id" and self.T[p] in ("else", "repeat")):
            return
        self.nest += 1
        if anonymous:
            self.fns[frame.body_of].nest_base = self.nest  # its own body is its depth 0
        fid = self.cur_fn()
        for _ in range(MAX_FRAME_CHAIN):
            if fid is None:
                return
            fn = self.fns[fid]
            if not fn.local:
                fn.nest_max = max(fn.nest_max, self.nest - fn.nest_base)
                if fn.name is not None:
                    return
            fid = fn.parent

    def local_frame(self, frame: "_Frame") -> None:  # noqa: F821
        """The frame of a local() call, or of a braced argument of a call, a documented heuristic: the block is
        evaluated in an environment of its own, so its assignments bind there"""
        frame.local_fn = len(self.fns)
        nonbrace = self.nonbrace + (frame.kind != "{")
        self.fns.append(self.Fn(self.cur_fn(), self.L[frame.open], len(self.stack), nonbrace, local=True))
        self.fn_stack.append(frame.local_fn)



class _Names:
    """The name methods of a _Reader"""

    def bind(self, name: str, at: int = -1, op: int = -1, head: int = 0) -> None:
        """A binding of name in the current function's frame; outside any function, in code that runs in the global
        environment, the target token at and its assignment operator op (-1 for a for variable or a -> target) are
        kept for the top-level assignments (r_resolve.bound_assignments); head is 1 for a for variable, read inside
        its loop's parentheses"""
        fn = self.cur_fn()
        if fn is not None:
            self.fns[fn].bindings.add(name)
        elif at >= 0 and not self.fn_stack and self.nonbrace == head:
            self.top_binds.append((name, at, op))

    def write(self, name: str, line: int) -> None:
        """A <<- or ->> target; from an expression passed to a call inside a function (observe({ x <<- v })) the
        function's own binding counts too, a documented heuristic: such an expression is evaluated in a child
        environment"""
        fid = self.cur_fn()
        in_call = fid is not None and self.nonbrace > self.fns[fid].nonbrace
        self.writes.append((name, line, fid, in_call))


    def function(self, i: int) -> None:
        fid = len(self.fns)
        fn = self.Fn(self.cur_fn(), self.L[i], len(self.stack), self.nonbrace)
        fn.nest_base = self.nest
        self.definition(fn, i)
        fn.top_level = fn.name is not None and fn.kind == "function" and self.is_global()
        self.fns.append(fn)
        self.fn_stack.append(fid)
        self.fn_at[i] = fid

    def definition(self, fn: "_Fn", i: int) -> None:  # noqa: F821
        """Name a function by the assignment before it: name <- function, name <<- function, name = function at
        statement start, and name = function directly in a class definition's member list (a method)"""
        p = self.prev_sig[i]
        t = self.prev_sig[p] if self.is_op(p, "<-", "<<-", "=") else -1
        if t < 0 or self.K[t] not in ("id", "bt", "str") or self.is_op(self.prev_sig[t], "$", "@", "::", ":::"):
            return
        top = self.stack[-1] if self.stack else None
        if self.T[p] == "=":
            if top is not None and top.member_of is not None and top.arg_first == t:
                fn.kind, fn.container = "method", top.member_of
            elif t != self.level_start():
                return
        fn.name, fn.line = self.name_text(t), self.L[t]

    def name(self, i: int) -> None:
        """A name: a parameter, an argument name, a binding target or a use"""
        p, q = self.prev_sig[i], self.next_sig[i]
        if self.is_op(p, "$", "@", "::", ":::") or self.is_op(q, "::", ":::"):
            return
        text = self.name_text(i)
        top = self.stack[-1] if self.stack else None
        at_arg = top is not None and top.kind != "{" and (p == top.open or self.is_op(p, ","))
        if self.brackets:
            self.data_table_sign(text, top, at_arg, q)
        if at_arg and top.head == "function":
            if top.head_fn is not None:
                self.fns[top.head_fn].params.append(text)
                self.fns[top.head_fn].bindings.add(text)
            return
        if at_arg and top.head is None and self.is_op(q, "="):
            top.arg_name = text
            if top.fields_of is not None:
                self.class_fields.setdefault(top.fields_of, set()).add(text)
            return
        if top is not None and top.head == "for" and p == top.open:
            self.bind(text, i, head=1)
            return
        if self.target(i, text, p, q):
            return
        forced = self.is_op(p, "!") and self.is_op(self.prev_sig[p], "!")
        self.uses.append((text, self.L[i], self.cur_fn(), self.seg, forced, self.is_op(q, "("), i))

    def data_table_sign(self, text: str, top: "_Frame", at_arg: bool, q: int) -> None:  # noqa: F821
        """A name that makes the [ around it a data.table's (r_records.DATA_TABLE_SYMBOLS): .N or .SD anywhere inside
        it, the call .(), an argument name by =, keyby =, on = or .SDcols = at its own level, or `:=`(...) there"""
        if text in DATA_TABLE_SYMBOLS or (text == "." and self.is_op(q, "(")):
            self.seg_mark[self.brackets[-1].base_seg] = True
        elif top.kind == "[" and at_arg and ((text in DATA_TABLE_ARGUMENTS and self.is_op(q, "="))
                                             or (text == ":=" and self.is_op(q, "("))):
            self.seg_mark[top.base_seg] = True

    def walrus(self, i: int) -> None:
        """:= (read as : and =) directly inside a [ makes it a data.table's"""
        p = self.prev_sig[i]
        top = self.stack[-1] if self.stack else None
        if top is not None and top.kind == "[" and self.is_op(p, ":") and self.S[p] + 1 == self.S[i]:
            self.seg_mark[top.base_seg] = True

    def loop_operator(self, i: int) -> None:
        """%do%, %dopar%, %dorng% or %:% after a foreach() call (by its last name segment): its named arguments, those
        not starting with a dot (.combine, .packages), are the loop variables of the right operand (loop_scopes)"""
        p = self.prev_sig[i]
        opened = self.open_of.get(p) if self.is_op(p, ")") else None
        callee = self.prev_sig[opened] if opened is not None else -1
        if callee < 0 or self.K[callee] not in _NAMES or self.name_text(callee) != "foreach":
            return
        names = [name for name, _, _ in self.args_of.get(opened, ()) if name and not name.startswith(".")]
        if names:
            self.loop_ops.append((i, names))

    def operand_end(self, op: int) -> int:
        """The last token of the right operand of a loop operator: a bracketed expression, or a name or call (pkg::f,
        obj$f), followed through the next loop operator of a chain (foreach(...) %:% foreach(...) %dopar% {...})"""
        end = op
        for _ in range(64):
            q = self.next_sig[end]
            if q < 0:
                return end
            if self.is_op(q, "{", "("):
                end = self.match.get(q, q)
            elif self.K[q] in _NAMES:
                end = q
                while self.is_op(self.next_sig[end], "::", ":::", "$", "@") and self.next_sig[self.next_sig[end]] >= 0:
                    end = self.next_sig[self.next_sig[end]]
                if self.is_op(self.next_sig[end], "("):
                    end = self.match.get(self.next_sig[end], self.next_sig[end])
            else:
                return end
            following = self.next_sig[end]
            if following < 0 or not (self.K[following] == "op" and self.T[following] in LOOP_OPERATORS):
                return end
            end = following
        return end

    def target(self, i: int, text: str, p: int, q: int) -> bool:
        """Whether the name at i is an assignment target, recording its binding or global write"""
        if self.is_op(q, "<-") or (self.is_op(q, "=") and i == self.level_start()):
            self.bind(text, i, q)
        elif self.is_op(q, "<<-"):
            self.write(text, self.L[i])
        elif self.is_op(p, "->", "->>"):
            if self.T[p] == "->":
                self.bind(text, i)
            else:
                self.write(text, self.L[i])
            self.right_definition(p, text)
        else:
            return False
        return True

    def right_definition(self, arrow: int, text: str) -> None:
        """(function(x) x) -> f names the function; function(x) x -> f does not (the arrow is in the body)"""
        close = self.prev_sig[arrow]
        opened = self.open_of.get(close) if self.is_op(close, ")") else None
        fid = self.fn_at.get(self.next_sig[opened]) if opened is not None else None
        if fid is None or self.fns[fid].name is not None or opened != self.level_start():
            return
        fn = self.fns[fid]
        fn.name, fn.line, fn.top_level = text, self.L[opened], self.is_global()

    def string(self, i: int) -> None:
        q = self.next_sig[i]
        if self.is_op(q, "<-", "<<-"):
            value = self.str_value(i)
            if value is not None:
                self.bind(value, i, q) if self.T[q] == "<-" else self.write(value, self.L[i])
            return
        top = self.stack[-1] if self.stack else None
        if top is not None and top.kind == "(":
            self.class_string(top, i)

    def replacement_write(self, i: int) -> None:
        """x$a <<- v and x[[k]] <<- v write the root variable x"""
        j = self.prev_sig[i]
        if j < 0 or (self.K[j] in _NAMES and not self.is_op(self.prev_sig[j], "$", "@")):
            return
        for _ in range(16):
            if j >= 0 and self.K[j] in _NAMES:
                q = self.prev_sig[j]
                if not self.is_op(q, "$", "@"):
                    self.write(self.name_text(j), self.L[j])
                    return
                j = self.prev_sig[q]
            elif self.is_op(j, "]") and j in self.open_of:
                j = self.prev_sig[self.open_of[j]]
            else:
                return
