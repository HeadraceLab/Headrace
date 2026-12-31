"""The declaration walker of the C++ recognizer (cpp_symbols.py): one walk over the tokens of the masked source
(_Walk.run), which records the types, functions, constants, includes, namespaces and test heads that cpp_symbols
returns. The walk is one state machine over one state object, read in layers, each a class built on the one before:

- cpp_walk_state: the tokens, the frames, and _State, the state every part reads and writes;
- cpp_walk_directives: the preprocessor directives and the #if gates (_Directives);
- cpp_walk_scan: passing over brackets, template arguments and statements, and argument lists (_Scan);
- cpp_walk_types: namespaces, aliases, types, and the bodies of classes and enums (_Types);
- cpp_walk_functions: functions and variables (_Functions);
- cpp_walk_heads: the head of a statement, from its specifiers to its keyword, and test bodies (_Heads);
- this module: the driver, which reads token by token and hands each statement to the part its frame names.

Split out of cpp_symbols.py; cpp_symbols re-exports every name, and so does this module for the names that moved on
to the modules above."""

from .cpp_walk_state import (  # noqa: F401  (re-exported: moved to cpp_walk_state)
    _child, _Frame, _PENDING, _Record, _State, _TOKEN, _tokens)
from .cpp_walk_directives import (  # noqa: F401  (re-exported: moved to cpp_walk_directives)
    _CONTINUATION, _DIRECTIVE, _Directives, _GUARD_CONDITION, _LINE_COMMENT, MAX_ELIF_NEGATIONS,
    MAX_IF_DEPTH, _negated, _read_directive)
from .cpp_walk_scan import (  # noqa: F401  (re-exported: moved to cpp_walk_scan)
    _argument_name, _count_arguments, _MAX_RUN, _parameters, _Scan, _TYPE_LIKE_STARTS)
from .cpp_walk_types import (  # noqa: F401  (re-exported: moved to cpp_walk_types)
    _CLASS_KEYS, MAX_NESTING_DEPTH, _Types)
from .cpp_walk_functions import (  # noqa: F401  (re-exported: moved to cpp_walk_functions)
    _Functions, _NOT_NAMES, _OPERATOR_TEXT, _OPERATORS, _SAL_NAME)
from .cpp_walk_heads import (  # noqa: F401  (re-exported: moved to cpp_walk_heads)
    CPP_SECTION_HEADS, CPP_TEST_HEADS, GOOGLETEST_HEADS, _Heads, _MODIFIERS, _SPECIFIER_CALLS, _TEST_SUFFIX)


class _Walk(_Heads):
    def run(self) -> None:
        tokens = self.tokens
        i = 0
        at_start = True
        while i < self.n:
            token = tokens[i]
            if token.kind == "dir":
                i = self.directive_at(i, token)
                at_start = True
                continue
            frame = self.frames
            kind = frame.kind
            text = token.text
            if kind == "block":
                if text == "{":
                    self.frames = _child(frame, "block")
                elif text == "}":
                    self.frames = frame.parent
                i += 1
                continue
            if text == "}":
                self.frames = frame.parent if frame.parent is not None else frame
                i += 1
                if kind in ("class", "enum"):
                    i = self.declarators(i, frame)
                at_start = True
                continue
            if kind == "enum":
                i = self.enumerator(i, frame)
                continue
            if kind == "test":
                i, at_start = self.test_statement(i, frame, at_start)
                continue
            if text == ";":
                i += 1
                continue
            if text == "{":  # A block at declaration level that no head opened
                self.frames = _child(frame, "block")
                i += 1
                continue
            i = self.statement(i)

    def statement(self, i: int) -> int:
        """A statement at declaration level from token i: its head is read (head), and each #if opened inside the
        head gets as its holder the body the head opened, if any (see opened_in_head); returns the index after what
        the head read, at least i + 1"""
        self.head_ifs = 0
        opened = self.head_opened = []
        before = self.frames
        i = max(self.head(i), i + 1)
        self.head_opened = None
        holder = self.frames if self.frames is not before else None  # the body the head opened, if any
        for gate in opened:
            if gate[9] is _PENDING:
                gate[9] = holder
        self.head_ifs = 0
        return i
