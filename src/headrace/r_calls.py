"""
The call records of the R recognizer (a mixin of r_reader._Reader): what a finished call gives - sources and the
directory loaders (M2), packages, saves and loads (M1), the S3 registrations (M15), the S4 definitions, the class
definitions and their member lists (H2, H3), assign() and the opaque lines - read from its arguments with a bounded
literal evaluator (a literal, file.path(), here::here() or paste0() of literals).
"""
from typing import List, Optional, Tuple

from .r_records import (_CLASS_KINDS, _LOADERS, _MEMBER_ARGS, _NAMES, _S4_KINDS, MAX_LITERAL_DEPTH,
                        MAX_LITERAL_TOKENS, RAssignment, RClass, RFunction, RLoad, RPackage, RSave, RSource)

_JOINING = {"file.path": "/", "base::file.path": "/", "here": "/", "here::here": "/", "paste0": "",
            "base::paste0": ""}
_TRUE = ("TRUE", "T")


class _CallRecords:
    """The records of the calls a _Reader finishes"""

    def _init_records(self) -> None:
        self.calls_raw: List[tuple] = []
        self.sources: List[RSource] = []
        self.saves: List[RSave] = []
        self.loads: List[RLoad] = []
        self.packages: List[RPackage] = []
        self.s3: List[Tuple[str, str, int]] = []
        self.s4: List[RFunction] = []
        self.classes: List[RClass] = []
        self.assign_calls: List[RAssignment] = []
        self.opaque: List[int] = []
        self.loader_marks: List[int] = []
        self.tar_marks: List[int] = []
        self.loader_brace = {}
        self.loaders = []  # The loaders of the open for-loop bodies, innermost last
        self.loader_heads = {}
        self.class_fields = {}
        self.class_kind = {}
        self.inherits = {}
        self.class_alias = {}

    # ---------- arguments and literals ----------

    @staticmethod
    def arg(args, position: Optional[int], *names: str) -> Optional[Tuple[int, int]]:
        """The (first token, end) of the argument named one of names, else of the position-th unnamed one"""
        for name, start, end in args:
            if name is not None and name in names:
                return start, end
        k = 0
        for name, start, end in args:
            if name is None:
                if k == position:
                    return start, end
                k += 1
        return None

    def sig(self, span, cap: int = MAX_LITERAL_TOKENS) -> Optional[List[int]]:
        """The significant tokens of a span, None when there are more than cap"""
        if span is None:
            return []
        start, end = span
        found: List[int] = []
        j = start if start < len(self.K) and self.K[start] != "nl" else self.next_sig[start] if start < len(self.K) \
            else -1
        while 0 <= j < end:
            found.append(j)
            if len(found) > cap:
                return None
            j = self.next_sig[j]
        return found

    def first_sig(self, span, cap: int) -> Optional[int]:
        """The first of sig(span, cap) (None when it gives none, or when the span holds more than cap significant
        tokens), counted without collecting them: the significant tokens before each token are numbered once, and a
        chain of next_sig runs to the end of the span or of its range, whichever comes first (finding 17-14: nested
        eval() collected its argument once per level)"""
        if span is None:
            return None
        start, end = span
        j = start if start < len(self.K) and self.K[start] != "nl" else self.next_sig[start] if start < len(self.K) \
            else -1
        if not 0 <= j < end:
            return None
        if getattr(self, "_sig_before", None) is None:
            self._sig_before, self._range_end = [0] * (len(self.K) + 1), [0] * len(self.K)
            for index, kind in enumerate(self.K):
                self._sig_before[index + 1] = self._sig_before[index] + (kind != "nl")
            for first, last in self.bounds:
                for index in range(first, last):
                    self._range_end[index] = last
        stop = min(end, self._range_end[j])
        return j if self._sig_before[stop] - self._sig_before[j] <= cap else None

    def single(self, span) -> Optional[int]:
        tokens = self.sig(span, 1)
        return tokens[0] if tokens and len(tokens) == 1 else None

    def value(self, span, depth: int = 0) -> Optional[str]:
        """The value of a literal, or of file.path(), here::here() or paste0() of literals; None otherwise"""
        tokens = self.sig(span)
        if not tokens:
            return None
        if len(tokens) == 1:
            return self.str_value(tokens[0]) if self.K[tokens[0]] == "str" else None
        callee, args = self.call_at(tokens)
        if callee not in _JOINING or args is None or depth >= MAX_LITERAL_DEPTH \
                or any(name is not None for name, _, _ in args):
            return None
        values = [self.value((start, end), depth + 1) for _, start, end in args if start < end]
        return None if any(item is None for item in values) else _JOINING[callee].join(values)

    def call_at(self, tokens: List[int]):
        """(name as written, arguments) when tokens are exactly one call, else (None, None)"""
        k = 0
        while k < len(tokens) and (self.K[tokens[k]] in _NAMES or self.is_op(tokens[k], "::", ":::")):
            k += 1
        if k == 0 or k >= len(tokens) or not self.is_op(tokens[k], "(") \
                or self.match.get(tokens[k]) != tokens[-1]:
            return None, None
        return "".join(self.name_text(j) if self.K[j] in _NAMES else self.T[j] for j in tokens[:k]), \
            self.args_of.get(tokens[k])

    def text(self, span) -> Optional[str]:
        tokens = self.sig(span, 10_000)
        if not tokens:
            return None
        return self.code[self.S[tokens[0]]:self.S[tokens[-1]] + len(self.T[tokens[-1]])]

    def is_true(self, span) -> bool:
        token = self.single(span)
        return token is not None and self.T[token] in _TRUE

    # ---------- the calls ----------

    def call_done(self, frame, i: int) -> None:
        end = self.S[i] if i < len(self.S) and self.T[i] == ")" else len(self.code)
        self.calls_raw.append((frame.call, frame.call_line, self.S[frame.open] + 1, end, frame.fn))
        handler = _HANDLERS.get(frame.last)
        if handler is not None:
            handler(self, frame, i)

    def list_files(self, tokens) -> Optional[Tuple[str, bool]]:
        """(directory, recursive) when tokens are a list.files() call of a literal directory"""
        callee, args = self.call_at(tokens) if tokens else (None, None)
        if callee not in ("list.files", "base::list.files") or args is None:
            return None
        directory = self.value(self.arg(args, 0, "path"))
        return None if directory is None else (directory, self.is_true(self.arg(args, None, "recursive")))

    def for_loader(self, frame, i: int) -> None:
        """for (f in list.files("R")) source(f), with or without braces"""
        tokens = self.sig((frame.open + 1, i))
        if not tokens or len(tokens) < 3 or self.K[tokens[0]] not in _NAMES or self.T[tokens[1]] != "in":
            return
        found = self.list_files(tokens[2:])
        if found is None:
            return
        head = self.prev_sig[frame.open]
        loader = [self.name_text(tokens[0]), found[0], found[1], self.L[head], False, head, self.cur_fn()]
        q = self.next_sig[i]
        if self.is_op(q, "{"):
            self.loader_brace[q] = loader
        elif q >= 0:
            self.loader_heads[q] = loader

    def covered_by_loader(self, frame, span) -> bool:
        """Whether a source(f) call is the body of a directory loader's for loop; the loader is recorded once"""
        token = self.single(span)
        if token is None or self.K[token] not in _NAMES:
            return False
        first = self.callee(self.prev_sig[frame.open])[1]
        loader = self.loader_heads.get(first)
        if loader is None and self.loaders:
            loader = self.loaders[-1]
        if loader is None or loader[0] != self.name_text(token):
            return False
        if not loader[4]:
            loader[4] = True
            self.sources.append(RSource(frame.last, loader[1], loader[3], self.runs_now(loader[6]), None, True,
                                        loader[2]))
            self.loader_marks.append(loader[5])
        return True

    def package_reference(self, i: int) -> None:
        p, q = self.prev_sig[i], self.next_sig[i]
        if p >= 0 and self.K[p] in _NAMES and q >= 0 and self.K[q] in _NAMES:
            self.packages.append(RPackage(self.name_text(p), self.L[i], self.T[i], self.name_text(q)))

    def object_names(self, span) -> List[str]:
        token = self.single(span)
        if token is None:
            return []
        if self.K[token] == "str":
            value = self.str_value(token)
            return [value] if value else []
        return [self.name_text(token)] if self.K[token] in _NAMES else []

    # ---------- classes ----------

    def class_frame(self, frame, first: int) -> None:
        """The class rules of a call: R6Class and setRefClass definitions, their member and field lists, and
        Generator$methods(...)"""
        last = frame.last
        parent = self.stack[-1] if self.stack else None
        if last in ("R6Class", "setRefClass"):
            frame.class_of = _CLASS_KINDS[last]
            start = self.level_start()
            equals = self.next_sig[start] if start is not None and start >= 0 else -1
            if start is not None and self.K[start] in _NAMES and self.is_op(equals, "<-", "=", "<<-") \
                    and self.next_sig[equals] == first:
                frame.class_name = self.name_text(start)
        elif parent is not None and parent.class_of in _MEMBER_ARGS and last in ("list", "c"):
            role = _MEMBER_ARGS[parent.class_of].get(parent.arg_name)
            if role is not None:
                frame.fields_of = parent.class_name or ""
                frame.member_of = frame.fields_of if role else None
        elif last == "methods" and "$" in frame.call:
            frame.member_of = frame.fields_of = frame.call.rsplit("$", 1)[0]

    def class_string(self, frame, i: int) -> None:
        """A string argument: an R6 or Reference class's name, or a field of a character vector of fields"""
        value = self.str_value(i)
        if value is None:
            return
        if frame.class_of is not None and frame.arg_name is None and frame.class_name is None:
            frame.class_name = value
        elif frame.class_of == "RefClass" and frame.arg_name == "fields":
            self.class_fields.setdefault(frame.class_name or "", set()).add(value)
        elif frame.fields_of is not None and frame.last == "c" and frame.arg_name is None:
            self.class_fields.setdefault(frame.fields_of, set()).add(value)


# ---------- the records of the calls, by the call's last name ----------

def _on_source(r, frame, i: int) -> None:
    if frame.call not in ("source", "base::source", "sys.source", "base::sys.source"):
        return
    span = r.arg(frame.args, 0, "file")
    envir = r.arg(frame.args, 1, "envir") if frame.last == "sys.source" else r.arg(frame.args, 1, "local")
    if frame.last == "sys.source" and envir is not None:
        r.opaque.append(frame.call_line)
    if r.covered_by_loader(frame, span):
        return
    r.sources.append(RSource(frame.last, r.value(span), frame.call_line, r.runs_now(frame.fn),
                                r.text(envir), False, False))


def _on_tar_source(r, frame, i: int) -> None:
    span = r.arg(frame.args, 0, "files")
    path = r.value(span) if r.sig(span) else "R"
    directory = path is not None and not path.lower().endswith(".r")
    r.sources.append(RSource("tar_source", path, frame.call_line, r.runs_now(frame.fn), None, directory,
                                False))


def _on_loader(r, frame, i: int) -> None:
    """lapply(list.files("R"), source) and its sapply, vapply, Map, purrr::walk and purrr::map forms"""
    applied, found = None, None
    for _, start, end in frame.args:
        token = r.single((start, end))
        if token is not None and r.K[token] == "id" and r.T[token] in ("source", "sys.source"):
            applied = r.T[token]
        elif found is None:
            found = r.list_files(r.sig((start, end)))
    if applied is not None and found is not None:
        r.sources.append(RSource(applied, found[0], frame.call_line, r.runs_now(frame.fn), None, True,
                                    found[1]))
        r.loader_marks.append(frame.open)


def _on_library(r, frame, i: int) -> None:
    token = r.single(r.arg(frame.args, 0, "package"))
    if token is None:
        return
    if r.K[token] == "str":
        name = r.str_value(token)
    elif r.K[token] in _NAMES and not r.is_true(r.arg(frame.args, None, "character.only")):
        name = r.name_text(token)
    else:
        return
    if name:
        r.packages.append(RPackage(name, frame.call_line, frame.last, None))


def _on_namespace(r, frame, i: int) -> None:
    name = r.value(r.arg(frame.args, 0, "package"))
    if name:
        r.packages.append(RPackage(name, frame.call_line, frame.last, None))


def _on_save(r, frame, i: int) -> None:
    if frame.last == "save":
        names: List[str] = []
        for name, start, end in frame.args:
            if name is None:
                names += r.object_names((start, end))
            elif name == "list":
                names += [r.str_value(j) or "" for j in r.sig((start, end)) or () if r.K[j] == "str"]
        path = r.value(r.arg(frame.args, None, "file"))
    else:
        names = r.object_names(r.arg(frame.args, 0, "object", "x"))
        path = r.value(r.arg(frame.args, 1, "file", "path"))
    r.saves.append(RSave(frame.last, path, tuple(names), frame.call_line))


def _on_load(r, frame, i: int) -> None:
    path = r.value(r.arg(frame.args, 0, "file"))
    r.loads.append(RLoad(frame.last, path, frame.call_line))
    if frame.last == "load" and path is None:
        r.opaque.append(frame.call_line)


def _on_opaque(r, frame, i: int) -> None:
    r.opaque.append(frame.call_line)


def _on_eval(r, frame, i: int) -> None:
    found = r.first_sig(r.arg(frame.args, 0, "expr"), 10_000)  # what sig(..., 10_000) gave first, not collected
    callee = r.callee(found)[0] if found is not None and r.K[found] in _NAMES else None
    first = found if found is not None else -1
    if callee is not None and r.is_op(r.next_sig[first], "::"):
        callee = r.T[first] + "::" + r.name_text(r.next_sig[r.next_sig[first]])
    if callee in ("parse", "base::parse"):
        r.opaque.append(frame.call_line)


def _on_s3(r, frame, i: int) -> None:
    generic = r.value(r.arg(frame.args, 0, "generic"))
    klass = r.value(r.arg(frame.args, 1, "class"))
    if generic and klass:
        r.s3.append((generic.rsplit("::", 1)[-1], klass, frame.call_line))


def _on_s4(r, frame, i: int) -> None:
    name = r.value(r.arg(frame.args, 0, "f", "name", "Class"))
    if not name:
        return
    container = None
    if frame.last == "setMethod":
        span = r.arg(frame.args, 1, "signature")
        container = r.value(span)
        callee, args = r.call_at(r.sig(span) or [])
        if container is None and callee in ("signature", "c") and args:
            container = r.value(r.arg(args, 0))
    # its depth: that of the anonymous function written in the call (0 for a function named elsewhere)
    depth = max((fn.nest_max for fn in r.fns[frame.first_fn:] if fn.parent == frame.fn and fn.name is None
                 and not fn.local), default=0)
    r.s4.append(RFunction(name, frame.call_line, r.L[min(i, len(r.L) - 1)], _S4_KINDS[frame.last],
                             container, frame.fn is None and r.nonbrace == 0, (), depth))


def _on_class(r, frame, i: int) -> None:
    kind = _CLASS_KINDS[frame.last]
    literal = r.value(r.arg(frame.args, 0, "Class", "classname", "name"))
    name = frame.class_name if kind == "R6" else literal or frame.class_name
    if not name:
        return
    r.classes.append(RClass(name, frame.call_line, kind))
    if frame.class_of is None:
        return
    container = frame.class_name or name
    r.class_kind[container] = kind
    r.class_fields.setdefault(container, set())
    if literal:
        r.class_alias[literal] = container
    parent = r.single(r.arg(frame.args, None, "inherit", "contains"))
    if parent is not None:
        r.inherits[container] = r.name_text(parent)


def _on_assign(r, frame, i: int) -> None:
    name = r.value(r.arg(frame.args, 0, "x"))
    if not name:
        return
    if frame.fn is None and r.nonbrace == 0:  # the value kind of its value argument (a literal is a constant)
        tokens = r.sig(r.arg(frame.args, 1, "value"))
        kind = r.value_kind(tokens[0], tokens[-1]) if tokens else "value"
        r.assign_calls.append(RAssignment(name, frame.call_line, kind))
    elif frame.fn is not None and r.arg(frame.args, None, "envir", "pos") is None:
        r.fns[frame.fn].bindings.add(name)


_HANDLERS = {"source": _on_source, "sys.source": _on_source, "tar_source": _on_tar_source,
             "library": _on_library, "require": _on_library, "requireNamespace": _on_namespace,
             "loadNamespace": _on_namespace, "save": _on_save, "saveRDS": _on_save, "write_rds": _on_save,
             "load": _on_load, "readRDS": _on_load, "attach": _on_opaque, "list2env": _on_opaque,
             "eval": _on_eval, "registerS3method": _on_s3, ".S3method": _on_s3, "s3_register": _on_s3,
             "assign": _on_assign}
_HANDLERS.update({name: _on_loader for name in _LOADERS})
_HANDLERS.update({name: _on_s4 for name in _S4_KINDS})
_HANDLERS.update({name: _on_class for name in _CLASS_KINDS})
