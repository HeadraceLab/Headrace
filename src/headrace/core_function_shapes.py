"""
Function shapes - whether a JavaScript/TypeScript, Swift or C# file holds a shape of function the function length check
does not measure (language_checks.UNMEASURED_SHAPES; ruling Q10 (b), S0 facts B-9 and B-10; queue row SR-1)

No parser: JavaScript and TypeScript are read from the masked code the declaration rules read (mask_js) in one forward
pass, a class body's member being a method when its parameter list ( comes before any = or : and its { follows (a
method, getter, setter or constructor; a field holding an arrow function, a decorator's arguments, an index signature
and a field's type are none; approximate, as docs/GUIDE.md's "JS/TS recognition is approximate" says). The Swift and C#
readers approximate their grammars: tests/test_shape_pairs.py holds them to tree-sitter's reading over generated member
pairs, where they agree apart from the cause listed in tests/conformance/shape_pairs_known.json (a Swift operator
function whose parameter list starts on the next line, which the recognizer does not read either). Swift (core_shapes_swift) by one walk of
its recognizer (swift_walk), where a var in a type body, at file level or in a control statement's braces of top-level
code (not in a function or a closure) whose type is followed by braces (a line break between them continuing the head
as the recognizer's heads do, or inside the type: after some or any, before a closing > or a &) that do not start with
willSet or didSet, and in a protocol hold more than accessor specifiers, is a computed property, and a func named by an
operator with a body is an operator function; C# by one walk of its recognizer (csharp_walk) over the masked source
with the braces and semicolons inside parentheses blanked (no shape lies in an expression), where an operator and a
conversion operator are its function records or are named by their interface, and an accessor with a body or an
expression is a statement of the accessor list of a property, an indexer or an event (an expression-bodied property or
indexer, whose head ends in its name or its ], holds a get accessor).
"""
import re
from functools import lru_cache
from typing import Callable, Dict, FrozenSet

from .checkers.js_source import mask_js
from .csharp_syntax import _paren_pairs
from .core_shapes_python import CLASS_BODY, MODULE_LEVEL, python_shapes
from .csharp_walk import _Walk as _CsharpWalk, _directives_blanked
from .language_checks import AST, TREE_SITTER, UNMEASURED_SHAPES, engine
from .language_table import grammar_row
from .ts_kinds import MAY_HOLD, NOT_PARSED, TREE_LANGUAGES, UNREAD_TREE, remembered_kinds
from .source_masking import mask_source
from .core_shapes_swift import _ShapeWalk, swift_shapes  # noqa: F401  (_ShapeWalk re-exported: moved to core_shapes_swift)

# The marks the JS/TS reader stops at: the class keyword (not a property, not a member named class), brackets, the
# member separators, =, :, a decorator, and < > (which matter only between class and the body's {)
_JS_MARKS = re.compile(r"(?<![\w$.])class(?![\w$])(?=\s*[\w${<])|[{}()\[\];=:@<>\n]")
_DECORATOR_NAME = re.compile(r"[\w$.]+")


class _Member:
    """What the reader knows of the member of a class body it is in: an argument list ( at the member's level seen
    before any = or : (seen), an = (assigned), a : (annotated)"""
    __slots__ = ("seen", "assigned", "annotated")

    def __init__(self):
        self.seen = self.assigned = self.annotated = False


def _class_body_holds_a_method(member: _Member, char: str) -> bool:
    """One mark at the level of a class body's members: True when it is the { of a method's body (a member whose (
    came before any = and any :, a return type allowed between); the member's state updated otherwise"""
    if char == "(":
        member.seen = member.seen or not (member.assigned or member.annotated)
    elif char == "=":
        member.assigned = True
    elif char == ":":
        member.annotated = True
    elif char == "{":
        return member.seen and not member.assigned
    elif char == ";":
        member.seen = member.assigned = member.annotated = False
    elif char == "\n":
        member.assigned = False
        if member.annotated and not member.seen:  # an annotated field without ; ends at its line (an Allman method
            member.annotated = False             # keeps its mark: its ( came first)
    return False


def js_class_method(code: str) -> bool:
    """Whether a JavaScript or TypeScript source holds a method of a class: one forward pass over the masked source
    with a stack of the brackets it is in, each { marked as a class body or not, so every mark is read once"""
    masked = mask_js(code)
    stack: list = []  # "class" (a class body), "{" (another brace), "(" (a parenthesis or bracket), "@" (a decorator's)
    member = _Member()
    # a class keyword whose body's { is to come, the < > depth after it, and the depth of the stack at the keyword: the
    # body is the first { at that depth, so a class expression inside ( or [ gets its body, and braces inside the
    # brackets of its head (a heritage call, a generic argument) do not
    pending, angles, skip_to, depth = False, 0, -1, 0
    for match in _JS_MARKS.finditer(masked):
        at, mark = match.start(), match.group()
        if at < skip_to:
            continue
        top = stack[-1] if stack else ""
        if mark == "class":
            pending, angles, depth = True, 0, len(stack)
        elif pending and mark in "<>" and len(stack) == depth:
            angles = max(angles + (1 if mark == "<" else -1), 0)
        elif mark == "@" and top == "class":
            name = _DECORATOR_NAME.match(masked, at + 1)
            if name and masked.startswith("(", name.end()):
                stack.append("@")  # the decorator's arguments arm nothing
                skip_to = name.end() + 1
        elif mark in "([":
            if top == "class" and mark == "(":
                _class_body_holds_a_method(member, mark)
            stack.append("(")
        elif mark in ")]":
            if stack and stack[-1] in "(@":
                stack.pop()
                pending = pending and len(stack) >= depth  # the bracket that held the keyword closed: no body
        elif mark == "{":
            if top == "class" and _class_body_holds_a_method(member, mark):
                return True
            body = pending and angles == 0 and len(stack) == depth
            stack.append("class" if body else "{")
            pending, member = pending and not body, _Member() if body else member
        elif mark == "}":
            if stack:  # the end of a member's braces keeps the member: a ( after them is no parameter list
                stack.pop()
                pending = pending and len(stack) >= depth
        elif mark == ";":
            pending = pending and len(stack) != depth
            if top == "class":
                _class_body_holds_a_method(member, mark)
        elif top == "class" and mark in "=:\n":
            _class_body_holds_a_method(member, mark)
    return False


# A C# accessor in an accessor list (its modifiers before it): get, set or init of a property or an indexer, add or
# remove of an event, followed by => (an expression) or by nothing (the { of its body ended the statement)
_CSHARP_ACCESSOR = re.compile(r"(?:(?:public|protected|private|internal|readonly)\s+)*"
                              r"(get|set|init|add|remove)\s*(=>|$)")
_EVENT = re.compile(r"(?<![\w@])event(?!\w)")
# The assignment = of a statement (not part of =>, ==, !=, <=, >=)
_ASSIGNMENT = re.compile(r"(?<![=!<>])=(?![=>])")
# The head of a property or an indexer before its =>: it ends in the name or in the ] of this[...] (a method's and an
# operator's end in the ) of their parameter list)
_PROPERTY_HEAD_END = re.compile(r"[\w\]]\s*$")
# An operator whose name is qualified by its interface (static V I<V>.operator +(...), explicit I<V>.operator int(...)),
# which the recognizer records as no function; implicit or explicit before it makes it a conversion operator
_QUALIFIED_OPERATOR = re.compile(r"\.\s*operator(?!\w)")
_CONVERSION = re.compile(r"(?<![\w@])(?:implicit|explicit)(?!\w)")


class _CsharpShapeWalk(_CsharpWalk):
    """The C# walk, which also notes the shapes its statements declare: the operators and conversion operators among
    its function records, and the accessors with a body or an expression in the accessor list of a property, an
    indexer (property accessor) or an event (event accessor), an expression-bodied property or indexer holding a get
    accessor"""
    __slots__ = ("shapes", "lists")

    def __init__(self, code: str, masked: str, directives):
        super().__init__(code, masked, directives)
        self.shapes: set = set()
        self.lists: dict = {}  # id of an accessor list's frame -> (the frame, the shape of its accessors)

    def open_block(self, text: str) -> None:
        frame, count = self.stack[-1], len(self.functions) + len(self.types)
        self._accessor(frame, text, True)
        super().open_block(text)
        if frame.kind in ("type", "extension") and len(self.functions) + len(self.types) == count:
            top = self.stack[-1]
            if self._qualified_operator(text, True):
                pass
            elif top is not frame and not top.expression:  # the braces of a property, an indexer or an event
                self.lists[id(top)] = (top, "event accessor" if _EVENT.search(text) else "property accessor")
            elif top.expression:
                self._expression_bodied(text)

    def declaration(self, text: str) -> None:
        frame, count = self.stack[-1], len(self.functions) + len(self.types) + len(self.constants)
        self._accessor(frame, text, False)
        super().declaration(text)
        if frame.kind in ("type", "extension") and len(self.functions) + len(self.types) + len(self.constants) == count:
            self._expression_bodied(text)

    def close_block(self, k: int) -> None:
        if len(self.stack) > 1:
            self.lists.pop(id(self.stack[-1]), None)
        super().close_block(k)

    def record_function(self, text: str, block: bool) -> bool:
        before = len(self.functions)
        recorded = super().record_function(text, block)
        for function in self.functions[before:]:
            if function.kind == "operator" and function.has_body:
                conversion = function.name.startswith("operator ") and function.name not in ("operator true",
                                                                                            "operator false")
                self.shapes.add("conversion operator" if conversion else "operator")
        return recorded

    def _accessor(self, frame, text: str, block: bool) -> None:
        """A statement of an accessor list: an accessor with a body (a { ended it) or an expression"""
        listed = self.lists.get(id(frame))
        shape = listed[1] if listed is not None and listed[0] is frame else None
        found = _CSHARP_ACCESSOR.match(text) if shape else None
        if found is not None and (block or found.group(2)):
            self.shapes.add(shape)

    def _expression_bodied(self, text: str) -> None:
        """A member that declares no function: a property or an indexer when its => comes before any assignment and
        its head is a property's (an operator the recognizer does not record is an operator)"""
        if self._qualified_operator(text, False):
            return
        arrow = text.find("=>")
        assignment = _ASSIGNMENT.search(text)
        if arrow > 0 and (assignment is None or arrow < assignment.start()) and not _EVENT.search(text) \
                and _PROPERTY_HEAD_END.search(text, 0, arrow):
            self.shapes.add("property accessor")

    def _qualified_operator(self, text: str, block: bool) -> bool:
        """Whether a member is an operator named by its interface; its shape noted when it has a body (a block or an
        expression)"""
        found = _QUALIFIED_OPERATOR.search(text)
        if found is None:
            return False
        if block or "=>" in text[found.end():]:
            self.shapes.add("conversion operator" if _CONVERSION.search(text, 0, found.start()) else "operator")
        return True


def _parenthesised_blanked(masked: str) -> str:
    """The masked source with every {, } and ; inside parentheses blanked: no shape lies in an expression, and the
    braces of an argument (an object initialiser, a block lambda in a primary constructor's base call) would
    otherwise end the statement of the head they stand in (a ( that nothing closes is left as it is)"""
    closing = _paren_pairs(masked)
    if not closing:
        return masked
    chars, end = list(masked), -1
    for start in sorted(closing):
        if start > end:  # an outermost pair: the pairs inside it are blanked with it
            end = closing[start]
            for k in range(start, end):
                if chars[k] in "{};":
                    chars[k] = " "
    return "".join(chars)


@lru_cache(maxsize=8)
def csharp_shapes(code: str) -> FrozenSet[str]:
    """The unmeasured shapes a C# source holds (one walk for all four)"""
    directives: list = []
    masked = mask_source(code, "csharp", None, directives)
    masked = _directives_blanked(masked, directives) if directives else masked
    walk = _CsharpShapeWalk(code, _parenthesised_blanked(masked), directives)
    walk.run()
    return frozenset(walk.shapes)


# The reader of each shape of UNMEASURED_SHAPES: whether a source holds it
READERS: Dict[str, Callable[[str], bool]] = {"class method": js_class_method,
                                             "computed property": lambda code: "computed property" in swift_shapes(code),
                                             "operator function": lambda code: "operator function" in swift_shapes(code),
                                             **{shape: (lambda name: lambda code: name in csharp_shapes(code))(shape)
                                                for shape in ("property accessor", "event accessor", "operator",
                                                              "conversion operator")},
                                             **{shape: (lambda name: lambda code: name in python_shapes(code))(shape)
                                                for shape in (MODULE_LEVEL, CLASS_BODY)}}




def _any_path(language: str) -> str:
    """A path of the language's grammar, for a file whose path the caller does not give (tree_sitter_parser's map)"""
    from .tree_sitter_parser import LANGUAGE_MAP
    return "class" + next(suffix for suffix, grammar in LANGUAGE_MAP.items() if grammar == language)
_CLASS_KEYWORD = re.compile(r"(?<![\w$.])class(?![\w$])")


def _class_report(code: str, language: str, path: str):
    """The class walk's report the notes of a JS/TS file ask for (its class records and its kinds of function, one
    parse), None where the tree is not asked: a text that can hold neither a class nor a kind (ts_kinds.MAY_HOLD, a
    superset of the keyword class), and a language whose cell of function length is not tree-sitter's, which is read by
    the own reader (the language table decides, not the language's name)"""
    if not MAY_HOLD[language](code) or engine(language, "function length") != TREE_SITTER:
        return None
    from .ts_class_report import class_method_report
    return class_method_report(path or _any_path(language), code)


def class_method_held(code: str, language: str, path: str = "") -> bool:
    """Whether a JavaScript or TypeScript file holds a method of a class, by the reader of the language's function
    length (one reader for a language's size checks: the designer's rule of 2026-12-03, entry 4, and his answer 1 of
    2026-12-04): where the language table's cell of function length is tree-sitter's and tree-sitter reads the file, the
    class walk's records (ts_class_walk; a class of the file with a member that has a body, which function length does
    not measure), exact; elsewhere (without the extra, a file over the size limit, a failed parse) Headrace's own reader
    js_class_method, approximate, which the file's analysis mode says (read_by_the_own_reader). A text without the
    keyword class holds no class, and is read by neither"""
    if not _CLASS_KEYWORD.search(code):
        return False
    report = _class_report(code, language, path)
    if report is not None and report.records is not None:  # a tree with an error names no class method: kinds_unread
        return not _untrusted(report) and any(record["bodies"] for record in report.records)
    return js_class_method(code)


def _untrusted(report) -> bool:
    """A JS/TS tree whose kinds are not named: its kinds say so (UNREAD_TREE: an error no reader reads as a form,
    which ts_kinds_js asks of ts_visit.holds_unread_error, or a form of ts_kinds_js.JS_MISREADINGS); an answer that
    carries no kinds, by the tree's error"""
    return UNREAD_TREE in report.kinds if report.kinds is not None else report.has_error


def read_by_the_own_reader(code: str, language: str, path: str = "") -> bool:
    """Whether the class-method note of a file was read by the own reader (condition 2 of the designer's answer 1 of
    2026-12-04: the file's result says so, its analysis mode own; the review of class-walk, M1): a JS/TS text with the
    keyword class whose tree the report could not give, for any reason (the extra not installed, too large, a failed or
    timed-out parse); the same report class_method_held asked for (its records are kept; a failure the worker keeps is
    answered again without a parse)"""
    if "class method" not in UNMEASURED_SHAPES.get(language, {}) or not _CLASS_KEYWORD.search(code):
        return False
    report = _class_report(code, language, path)
    return report is None or report.records is None


def js_tree_unread(code: str, language: str, path: str = "") -> bool:
    """Whether tree-sitter reads a JavaScript or TypeScript file (the reader of its class-method note, class_method_held,
    and of its kinds, js_tree_kinds) and its tree holds an error (after the TSX parse of a JavaScript file) or a form the
    grammars read wrongly without one, so that its kinds of function are not named: the error recovery can lose a
    class, or read one that is not there. A text that can hold neither a class nor a kind (MAY_HOLD, a superset on the
    text) is not asked"""
    report = _class_report(code, language, path)
    return report is not None and report.records is not None and _untrusted(report)


def js_tree_kinds(code: str, language: str, path: str) -> FrozenSet[str]:
    """The kinds of function a JavaScript or TypeScript file holds by tree-sitter's reading (ts_kinds_js, the stream
    js-kinds), from the parse the class walk's report asks for (the parse that measures the file): empty where the tree
    is not asked or not read (the extra's note, or the own reader's, speaks for it) and where the reader cannot trust it
    (js_tree_unread says so); an answer that carries no kinds says so in a warning"""
    report = _class_report(code, language, path)
    if report is None or report.records is None or _untrusted(report):
        return frozenset()
    if report.kinds is None:
        from .ts_worker_io import _warn_once
        _warn_once("kinds", "the tree-sitter worker's answer names no kinds of function: their notes are left out")
        return frozenset()
    return frozenset(report.kinds)


def _reads(shape: str, code: str, language: str, path: str) -> bool:
    """A shape of READERS read for a file: the class method by class_method_held, every other shape by its reader"""
    if shape == "class method":
        return class_method_held(code, language, path)
    return READERS[shape](code)


# The shapes the readers above read are the keys of READERS (main's shapes and Python's kinds); every other row of
# UNMEASURED_SHAPES is a kind read from the tree of the parse that measures the file (ts_kinds; the review of kinds-named,
# H2 and H3, for Swift's and C#'s)


def shapes_in(code: str, language: str, tree=None, path: str = "") -> FrozenSet[str]:
    """The shapes of UNMEASURED_SHAPES a file of the language holds (empty for a language without such shapes); tree:
    a Python file's syntax tree where the caller has it, read in place of the code; path: the file's path where the
    caller has it (a JS/TS file's grammar, .tsx or .d.ts, follows it)"""
    if tree is not None and engine(language, "function length") == AST:  # the table's reader: Python's ast
        return python_shapes(code, tree)
    walked = frozenset(shape for shape in UNMEASURED_SHAPES.get(language, {})
                       if shape in READERS and _reads(shape, code, language, path))
    if language in TREE_LANGUAGES:  # the kinds of queue row KN-1: the tree of the parse that measures the file
        return walked | frozenset(shape for shape in UNMEASURED_SHAPES[language] if shape in tree_kinds(code, language))
    if "class method" in UNMEASURED_SHAPES.get(language, {}):  # JS/TS, whose twelve kinds (js-kinds) are read from
        # the parse the class walk's report asks for, as its class method is
        return walked | frozenset(shape for shape in UNMEASURED_SHAPES[language]
                                  if shape in js_tree_kinds(code, language, path))
    return walked


def kinds_unread(code: str, language: str, path: str = "") -> bool:
    """Whether the file is one of Swift or C# whose tree holds an error, so that no kind of it is named (ts_kinds.
    UNREAD_TREE; the lead's ruling 2 of round 3): from the parse shapes_in already asked for, no parse of its own; a
    JavaScript or TypeScript one the same (js_tree_unread; the same rule, carried by the designer's rule 3)"""
    if "class method" in UNMEASURED_SHAPES.get(language, {}):  # the shape the class walk's records read
        return js_tree_unread(code, language, path)
    grammar = grammar_row(TREE_LANGUAGES.get(language, ("",))[0])  # the grammar of the language's tree: None outside
    return grammar is not None and grammar.errored_tree_names_no_kind and UNREAD_TREE in tree_kinds(code, language)


def tree_kinds(code: str, language: str) -> FrozenSet[str]:
    """The kinds a Go, Java, Kotlin, Rust, PHP, C++, Swift or C# file holds by tree-sitter's reading (ts_kinds), with
    ts_kinds.UNREAD_TREE for a Swift or C# tree with an error: from the parse
    that measured it, or from a parse of its own when its text may hold one (MAY_HOLD); empty where tree-sitter cannot
    read it (its note speaks for it), and for an answer that does not carry them, which a warning says"""
    from . import tree_sitter_parser
    tree_language, extension = TREE_LANGUAGES[language]
    kinds = remembered_kinds(tree_language, code)
    if kinds is NOT_PARSED:
        if not MAY_HOLD[language](code):
            return frozenset()
        path = "kinds" + extension
        if tree_sitter_parser.function_lengths_unavailable(path, code) is not None:
            return frozenset()
        try:  # parse_file leaves the kinds in ts_kinds (remember_kinds)
            if tree_sitter_parser.get_tree_sitter_parser().parse_file(path, code) is None:
                return frozenset()
        except tree_sitter_parser.TreeSitterFailure:
            return frozenset()
        kinds = remembered_kinds(tree_language, code)
    if kinds is None or kinds is NOT_PARSED:
        from .ts_worker_io import _warn_once
        _warn_once("kinds", "the tree-sitter worker's answer names no kinds of function: their notes are left out")
        return frozenset()
    return frozenset(kinds)
