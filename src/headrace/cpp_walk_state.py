"""The state of the C++ declaration walk (cpp_walk.py): the tokens of the masked source, the frames (a persistent
linked stack), the records the walk makes, and _State, the one object every part of the walk reads and writes: the
position tables, the frame stack, the #if gates, and what was recorded so far. The parts of the walk are classes
built on it, one per grammar area: cpp_walk_directives, cpp_walk_scan, cpp_walk_types, cpp_walk_functions,
cpp_walk_heads, and the driver in cpp_walk. Split out of cpp_walk.py; cpp_walk and cpp_symbols re-export every name
moved out of cpp_walk.py."""

import re
from bisect import bisect_left
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from .cpp_records import CppDirective, CppInclude, Gates, _Token
from .cpp_gates import GATES_TRUNCATED
from .budgets import QualifiedWeight, Where


_TOKEN = re.compile(r"""
    (?P<str>(?:u8|[uUL])?R"[^\s()\\]{0,16}\(\s*\)[^\s()\\]{0,16}"|(?:u8|[uUL])?"[^"\n]*"?)
  | (?P<chr>(?:u8|[uUL])?'[^'\n]*'?)
  | (?P<id>[^\W\d]\w*)
  | (?P<num>\.?\d(?:[\w.']|(?<=[eEpP])[+-])*)
  | (?P<op>::|->\*|->|\.\.\.|\S)
""", re.VERBOSE)


# ---------- tokens ----------

def _tokens(masked: str, spans: Sequence[Tuple[int, int]]) -> List[_Token]:
    tokens: List[_Token] = []
    position = 0
    for index, (start, end) in enumerate(list(spans) + [(len(masked), len(masked))]):
        for found in _TOKEN.finditer(masked, position, start):
            tokens.append(_Token(found.lastgroup, found.group(), found.start(), -1))
        if index < len(spans):
            tokens.append(_Token("dir", "#", start, index))
        position = max(position, end)
    return tokens


# ---------- frames (a persistent linked stack) ----------

_PENDING = object()  # the holder of an #if opened in a head that the walk has not finished reading

class _Frame(NamedTuple):
    kind: str          # file, ns, extern, class, enum, block, test, decl (after a class body: its declarators)
    parent: Optional["_Frame"]
    path: str          # the qualified name prefix of what this frame holds
    cls: str           # the enclosing class's qualified name ("" outside a class)
    cls_name: str      # its unqualified name
    access: str        # the current access section in a class
    label: str         # signals or slots under such a label
    c_linkage: bool
    anonymous: bool
    name: str          # the test's name for a test frame, the enum's for an enum frame
    extra: object      # class kind for class frames; (typedef pending, record index) for decl frames
    depth: int = 0     # the number of segments of path (at most MAX_NESTING_DEPTH)


def _child(parent: _Frame, kind: str, **fields) -> _Frame:
    values = parent._asdict()
    values.update(kind=kind, parent=parent, label="")
    values.update(fields)
    return _Frame(**values)


class _Record:
    __slots__ = ("kind", "line", "fields", "start", "spans")

    def __init__(self, kind: str, line: int, fields: Dict, start: int = -1, spans=None):
        self.kind, self.line, self.fields, self.start, self.spans = kind, line, fields, start, spans


class _State:
    def __init__(self, code: str, masked: str, spans: Sequence[Tuple[int, int]], directives: List[CppDirective]):
        self.code, self.masked = code, masked
        self.spans = spans
        self.tokens = _tokens(masked, spans)
        self.n = len(self.tokens)
        self.directives = directives
        self.newlines = [m.start() for m in re.finditer("\n", masked)]
        # The qualified names the walk builds, one per record: each by the rule of a name, and for the file at most so
        # many characters a byte (budgets.QualifiedWeight: code too complex past it; the lead's ruling (B) of 2026-12-18)
        self.weight = QualifiedWeight(len(code.encode("utf-8", errors="replace")),
                                      Where("a namespace or class path", "the namespace and class paths"))
        self.frames = _Frame("file", None, "", "", "", "", "", False, False, "", None)
        # Every open #if, outermost first, each with the frames its later branches go back to; and how many of them, the
        # innermost ones, stand past the limit of #if nesting (cpp_walk_directives.MAX_IF_DEPTH), whose conditions no
        # record carries
        self.gates: List[list] = []
        self.ignored_gates = 0
        self.gates_cache: Optional[Gates] = ()
        self.head_ifs = 0
        self.head_opened: Optional[List[list]] = None  # the #ifs opened inside the head being read by run
        self.records: List[_Record] = []
        self.includes: List[CppInclude] = []
        self.namespaces: List[str] = []
        self.module = ""
        self.test_spans: List[Tuple[str, int, int, int]] = []  # (kind, head start, open paren, close paren)
        self.passed_over: List[Tuple[int, int]] = []  # token ranges of the later branches of #ifs opened in heads
        self.jumps: Dict[int, int] = {}  # the first token of each passed-over range -> the index after its #endif
        self.dir_mark = -1  # the last directive token processed (a head read again processes none twice)
        # the opening and the closing bracket -> {the index of an opening: the index of its closing, or n when it
        # never closes}: what _Scan.balanced has matched, so that no bracket is scanned for twice (finding 14-12)
        self.pairs: Dict[str, Dict[int, int]] = {}
        self._seen_namespaces: set = set()  # the namespaces recorded so far, each once
        # the records of where the walk reached a row of budgets.TABLE, each row once a file (the file left out)
        self.cuts: List = []

    def cut_once(self, record) -> None:
        """Keep the record of a cut (result_notes.Cut) unless one of its row is kept: a limit is said once a file, at
        the first place the walk reaches it"""
        if all(kept.rule != record.rule for kept in self.cuts):
            self.cuts.append(record)

    # --- helpers ---

    def line(self, offset: int) -> int:
        return bisect_left(self.newlines, offset) + 1

    def text(self, j: int) -> str:
        return self.tokens[j].text if j < self.n else ""

    def current_gates(self) -> Gates:
        if self.gates_cache is None:
            kept = self.gates[:len(self.gates) - self.ignored_gates] if self.ignored_gates else self.gates
            frames = tuple((frame[0], frame[1], frame[2]) for frame in kept if not frame[7])
            self.gates_cache = frames + ((GATES_TRUNCATED,) if self.ignored_gates else ())
        return self.gates_cache

    def record(self, record_kind: str, line: int, **fields) -> _Record:
        """A record of the walk. What the walk BUILT for it is weighed (budgets.QualifiedWeight, M1 of the second look
        at line R-E): its qualified name, unless that is the bare name itself (a name at file scope joins nothing);
        its container only out of line, where its qualifiers are joined to the scope for this record. Any other
        container is the frame's own name, shared by every record of the frame and never copied: not built"""
        qualified, container = fields.get("qualified"), fields.get("container")
        if qualified and isinstance(qualified, str) and qualified != fields.get("name"):
            self.weight.add(qualified, "::")
        if container and isinstance(container, str) and fields.get("out_of_line"):
            self.weight.add(container, "::")
        fields["gates"] = self.current_gates()
        record = _Record(record_kind, line, fields)
        self.records.append(record)
        return record
