"""Statement heads in the C++ declaration walk (cpp_walk.py): the head of a statement at declaration level, from its
access label or test head through its specifiers (_Prefix) to the keyword that says what it is, and the statements of
a test body with their section heads (_Heads). Split out of cpp_walk.py; cpp_walk and cpp_symbols re-export every
name moved out of cpp_walk.py."""

import re
from typing import List, Optional, Tuple

from .cpp_declarators import _join
from .cpp_measure import _ALL_CAPS, _MACRO_CALL
from .cpp_walk_state import _child, _Frame
from .cpp_walk_scan import _argument_name, _count_arguments, _MAX_RUN
from .cpp_walk_types import _CLASS_KEYS, _Types
from .cpp_walk_functions import _Functions


CPP_TEST_HEADS = frozenset({
    "TEST", "TEST_F", "TEST_P", "TYPED_TEST", "TYPED_TEST_P", "TEST_CASE", "TEST_CASE_METHOD", "TEMPLATE_TEST_CASE",
    "SCENARIO", "BOOST_AUTO_TEST_CASE", "BOOST_FIXTURE_TEST_CASE", "BENCHMARK", "DOCTEST_TEST_CASE",
    "TEST_CASE_TEMPLATE", "TEST_CASE_FIXTURE", "TEMPLATE_TEST_CASE_SIG", "TEMPLATE_LIST_TEST_CASE",
    "TEMPLATE_PRODUCT_TEST_CASE", "SCENARIO_METHOD"})
# The GoogleTest heads, named Suite.Name when their two arguments are identifiers (also any *_TEST head)
GOOGLETEST_HEADS = frozenset({"TEST", "TEST_F", "TEST_P", "TYPED_TEST", "TYPED_TEST_P"})
CPP_SECTION_HEADS = frozenset({"SECTION", "SUBCASE", "GIVEN", "WHEN", "THEN", "AND_GIVEN", "AND_WHEN", "AND_THEN"})
_TEST_SUFFIX = re.compile(r"[A-Z][A-Z0-9_]*_TEST")

_MODIFIERS = frozenset("inline static virtual explicit constexpr consteval constinit extern mutable thread_local "
                       "register __inline __forceinline friend export".split())
_SPECIFIER_CALLS = frozenset({"decltype", "alignas", "__attribute__", "__declspec", "__pragma", "_Pragma"})


class _Prefix:
    """What a head carries before its keyword or name: attributes (the names of its [[...]] and its macro words),
    specifiers (its modifier words), template (the parameter count of its template <...>, None without one),
    explicit_specialization (that was template <>), and c_linkage (extern "C" on this one declaration)"""
    __slots__ = ("attributes", "specifiers", "template", "explicit_specialization", "c_linkage")

    def __init__(self) -> None:
        self.attributes: List[str] = []
        self.specifiers: set = set()
        self.template: Optional[int] = None
        self.explicit_specialization = False
        self.c_linkage = False


class _Heads(_Types, _Functions):
    def head(self, i: int) -> int:
        tokens = self.tokens
        frame = self.frames
        j = self.skip_dir(i)
        if j >= self.n:
            return j
        # Access labels
        if frame.kind == "class":
            label = self.access_label(j)
            if label is not None:
                return label
        start_token = tokens[j]
        # Test heads
        if start_token.kind == "id" and (start_token.text in CPP_TEST_HEADS or
                                         _TEST_SUFFIX.fullmatch(start_token.text)) and self.text(j + 1) == "(":
            close = self.balanced(j + 1, "(", ")")
            if close < self.n and self.text(close + 1) == "{":
                return self.test_head(j, close)
        prefix = _Prefix()
        runs = 0
        while j < self.n:
            j = self.skip_dir(j)
            if j >= self.n:
                return j
            runs += 1
            if runs > 4 * _MAX_RUN:
                return self.skip_statement(j)
            step = self.specifier(i, j, prefix)
            if step is None:
                break
            j, ended = step
            if ended:
                return j
        if j >= self.n:
            return j
        return self.by_keyword(j, i, prefix)

    def specifier(self, i: int, j: int, prefix: _Prefix) -> Optional[Tuple[int, bool]]:
        """One specifier of the head that began at token i, read at token j into prefix: [[...]], template <...>, a
        requires clause, extern "C", a modifier, decltype(...) and its like, or a macro word (macro_word). Returns
        None when tokens[j] is none of them (the keyword or the name of the head starts there), else the index after
        the specifier and False, or, when the statement ended there (an explicit instantiation, an unclosed template
        <, extern "C" {, a macro line), the index the walk goes on at and True"""
        tokens = self.tokens
        frame = self.frames
        token = tokens[j]
        text = token.text
        if text == "[" and self.text(j + 1) == "[":
            close = self.balanced(j, "[", "]")
            names = [t.text for t in tokens[j + 2:close] if t.kind == "id"][:1]
            prefix.attributes.extend(names)
            return close + 1, False
        if text == "template":
            if self.text(j + 1) != "<":
                return self.skip_statement(j), True  # an explicit instantiation
            close = self.angle_end(j + 1)
            if close >= self.n or self.text(close) != ">":
                return (close if close < self.n and self.text(close) != ";" else min(close + 1, self.n)), True
            prefix.template = _count_arguments(self, j + 1, close)
            prefix.explicit_specialization = prefix.template == 0
            return close + 1, False
        if text == "requires":
            return self.requires_clause(j + 1), False
        if text == "extern" and self.tokens[j + 1].kind == "str" if j + 1 < self.n else False:
            linkage = self.code[tokens[j + 1].start:tokens[j + 1].start + len(tokens[j + 1].text)].strip('"')
            if self.text(j + 2) == "{":
                self.frames = _child(frame, "extern", c_linkage=linkage == "C" or frame.c_linkage)
                return j + 3, True
            prefix.c_linkage = linkage == "C"
            return j + 2, False
        if text in _MODIFIERS:
            prefix.specifiers.add(text)
            j += 1
            if text == "explicit" and self.text(j) == "(":
                j = self.balanced(j, "(", ")") + 1
            return j, False
        if text in _SPECIFIER_CALLS and self.text(j + 1) == "(":
            return self.balanced(j + 1, "(", ")") + 1, False
        if token.kind == "id" and _ALL_CAPS.fullmatch(text) and text != frame.cls_name:
            return self.macro_word(i, j, prefix)
        return None

    def macro_word(self, i: int, j: int, prefix: _Prefix) -> Optional[Tuple[int, bool]]:
        """tokens[j] is an all-caps identifier among the specifiers of the head that began at token i (the result is
        a specifier's): with an argument list it makes the name of a function (MACRO(x)(...)), is a statement of its
        own (MOCK_METHOD(...);, an unknown macro with a body, Q_PROPERTY(...) before an access label), or is a
        specifier before another head token; without one it is a macro line before a directive, Q_OBJECT before an
        access label, or an export or specifier macro before an identifier other than final"""
        tokens = self.tokens
        frame = self.frames
        text = tokens[j].text
        after = self.text(j + 1)
        if after == "(":
            close = self.balanced(j + 1, "(", ")")
            follower = self.skip_dir(close + 1) if close < self.n else self.n
            following = self.text(follower)
            if frame.kind == "class" and self.access_label(follower, probe=True) is not None:
                return follower, True  # Q_PROPERTY(...) before an access label
            if following == "(" and _MACRO_CALL.fullmatch(text):  # MACRO(x)(...): the macro makes the name
                return self.macro_named_function(j, close, follower, prefix.specifiers, prefix.attributes,
                                                 prefix.template, prefix.c_linkage or frame.c_linkage), True
            if following in ("{", ";", "") or following == "}":
                if following == "{" and j == self.skip_dir(i):
                    self.frames = _child(frame, "block")  # an unknown macro with a body
                    return follower + 1, True
                if following in (";", "}", "") and not prefix.specifiers and prefix.template is None \
                        and len(prefix.attributes) == 0:
                    return follower + (1 if following == ";" else 0), True
            if following not in ("{", ";", "=", ""):
                prefix.attributes.append(text)
                return follower, False
        elif j + 1 < self.n and tokens[j + 1].kind == "dir" and j == self.skip_dir(i):
            return j + 1, True  # a bare macro line before a directive is a statement of its own (item 17)
        elif j + 1 < self.n and tokens[j + 1].kind == "id" and after != "final":
            if frame.kind == "class" and self.access_label(j + 1, probe=True) is not None:
                return j + 1, True  # Q_OBJECT before an access label
            prefix.attributes.append(text)
            return j + 1, False
        return None

    def by_keyword(self, j: int, start: int, prefix: _Prefix) -> int:
        """The head that began at token start, from token j after its specifiers, by its keyword: a namespace, a
        using, a typedef, a concept, a module unit, the catch of a function-try-block, a statement that is passed
        over (import, static_assert, friend, asm), a type (type_head), and without a keyword, or when the class key
        starts no type, a function or a variable (declaration)"""
        tokens = self.tokens
        frame = self.frames
        template = prefix.template
        text = tokens[j].text
        if text == "namespace":
            return self.namespace(j)
        if text == "using":
            return self.using(j, template)
        if text == "typedef":
            return self.typedef(j)
        if text == "concept" and template is not None:
            name = self.text(j + 1)
            if j + 1 < self.n and tokens[j + 1].kind == "id":
                self.type_record(tokens[j + 1], name, "concept", template, False, ())
            return self.skip_statement(j)
        if text == "module" and tokens[j + 1].kind == "id" if j + 1 < self.n else False:
            k = j + 1
            parts = []
            while k < self.n and (tokens[k].kind == "id" or tokens[k].text in (".", ":")):
                parts.append(tokens[k].text)
                k += 1
            if not self.module:
                self.module = "".join(parts)
            return self.skip_statement(k)
        if text == "catch" and self.text(j + 1) == "(":  # the handlers of a function-try-block
            close = self.balanced(j + 1, "(", ")")
            if self.text(close + 1) == "{":
                self.frames = _child(frame, "block")
                return close + 2
            return self.skip_statement(close + 1)
        if text in ("import", "static_assert", "module", "friend", "asm", "__asm__"):
            return self.skip_statement(j)
        if text in _CLASS_KEYS:
            result = self.type_head(j, template, prefix.explicit_specialization, prefix.attributes)
            if result is not None:
                return result
        return self.declaration(j, start, prefix.specifiers, prefix.attributes, template,
                                prefix.explicit_specialization, prefix.c_linkage or frame.c_linkage)

    def requires_clause(self, j: int) -> int:
        """A requires clause: primaries (a name with ::, template arguments, or a parenthesized expression) joined
        with && or ||"""
        count = 0
        while j < self.n and count < _MAX_RUN:
            count += 1
            j = self.skip_dir(j)
            text = self.text(j)
            if text == "(":
                j = self.balanced(j, "(", ")") + 1
            elif text == "!":
                j += 1
                continue
            else:
                if self.text(j) == "::":
                    j += 1
                while j < self.n and self.tokens[j].kind == "id":
                    j += 1
                    if self.text(j) == "<":
                        j = self.angle_end(j) + 1
                    if self.text(j) != "::":
                        break
                    j += 1
                if self.text(j) == "(":  # a call: requires std::is_integral_v<T>(...) or a requires expression
                    j = self.balanced(j, "(", ")") + 1
            if self.text(j) in ("&", "|") and self.text(j + 1) == self.text(j):
                j += 2
                continue
            break
        return j

    def test_head(self, j: int, close: int) -> int:
        token = self.tokens[j]
        macro = token.text
        name = _argument_name(self, j + 1, close, macro in GOOGLETEST_HEADS or bool(_TEST_SUFFIX.fullmatch(macro))) \
            or macro  # an unnamed TEST_CASE() is named by its head
        frame = self.frames
        self.record("function", self.line(token.start), name=name, qualified=_join(frame.path, name), kind="test",
                    container="", out_of_line=False, has_body=True, parameters=0,
                    linkage="internal" if frame.anonymous else "external", access="", template=None,
                    specialization=False, override=False, attributes=(), macro=macro)
        self.test_spans.append(("test", token.start, self.tokens[j + 1].start, self.tokens[close].start))
        self.frames = _child(frame, "test", name=name)
        return close + 2

    def test_statement(self, i: int, frame: _Frame, at_start: bool) -> Tuple[int, bool]:
        """A statement of a test body, or of any block inside it (behaviour-C 1: sections nest): a section head at a
        statement start is recorded and its body read the same way; every other statement is passed over token by
        token"""
        token = self.tokens[i]
        text = token.text
        if text == "{":
            self.frames = _child(frame, "test")
            return i + 1, True
        if text == ";":
            return i + 1, True
        if at_start and token.kind == "id" and text in CPP_SECTION_HEADS and self.text(i + 1) == "(":
            close = self.balanced(i + 1, "(", ")")
            if close < self.n and self.text(close + 1) == "{":
                name = _argument_name(self, i + 1, close, False)
                record = self.record("function", self.line(token.start), name=name,
                                     qualified=_join(frame.cls or frame.path, name) if False else name,
                                     kind="section", container=frame.name, out_of_line=False, has_body=True,
                                     parameters=0, linkage="", access="", template=None, specialization=False,
                                     override=False, attributes=(), macro=text)
                record.start = token.start
                self.test_spans.append(("section", token.start, self.tokens[i + 1].start,
                                        self.tokens[close].start))
                self.frames = _child(frame, "test")
                return close + 2, True
        return i + 1, text in ("}",)
