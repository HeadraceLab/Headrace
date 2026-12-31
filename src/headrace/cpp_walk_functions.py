"""Functions and variables in the C++ declaration walk (cpp_walk.py): a declaration from its first token after the
specifiers to its name and parameter list, the function's qualifiers and tail, a constant variable, and the record
each makes (_Functions). Split out of cpp_walk.py; cpp_walk and cpp_symbols re-export every name moved out of
cpp_walk.py."""

import re
from typing import List, Optional, Tuple

from .cpp_declarators import _angle_start, _declarator_is_constant, _glued, _join
from .cpp_measure import _ALL_CAPS, _MACRO_CALL, macro_name_text
from .cpp_walk_state import _child
from .cpp_walk_scan import _parameters, _Scan


# Words before a ( that never name a function
_NOT_NAMES = frozenset("decltype alignas alignof sizeof noexcept throw requires static_assert __attribute__ "
                       "__declspec typeid if while for switch return new delete co_await co_return co_yield asm "
                       "__asm__ __asm explicit _Pragma __pragma catch case default do else goto try using typedef "
                       "namespace template typename class struct union enum operator".split())
_SAL_NAME = re.compile(r"_[A-Z][A-Za-z0-9_]*_")
_OPERATORS = sorted(["()", "[]", "<=>", "<<=", ">>=", "<<", ">>", "->*", "->", "new[]", "delete[]", "new", "delete",
                     "co_await", "+=", "-=", "*=", "/=", "%=", "^=", "&=", "|=", "==", "!=", "<=", ">=", "&&", "||",
                     "++", "--", ",", "+", "-", "*", "/", "%", "^", "&", "|", "~", "!", "=", "<", ">"],
                    key=len, reverse=True)
# (operator [] takes no blanks of its own before the [: the blanks after operator are read once)
_OPERATOR_TEXT = re.compile(r"\s*(" + "|".join(r"\[\s*\]" if op == "[]" else re.escape(op).replace(r"\[\]", r"\s*\[\s*\]")
                                              for op in _OPERATORS) + r'|""\s*[^\W\d]\w*)')


class _Functions(_Scan):
    def declaration(self, j: int, start: int, specifiers, attributes, template, explicit_specialization,
                    c_linkage) -> int:
        """A function or a variable from token j (after the specifiers)"""
        tokens = self.tokens
        angle = 0
        k = j
        first = j
        while k < self.n:
            k = self.skip_dir(k)
            if k >= self.n:
                return k
            token = tokens[k]
            text = token.text
            if text == "operator":
                return self.operator_function(k, first, specifiers, attributes, template, explicit_specialization,
                                              c_linkage)
            if text == "(" and angle == 0:
                name_index, specialization = self.name_before(k, first, explicit_specialization)
                if name_index >= first and tokens[name_index].kind == "id" \
                        and tokens[name_index].text not in _NOT_NAMES:
                    close = self.balanced(k, "(", ")")
                    end = self.function_named(k, close, name_index, first, specialization, specifiers, attributes,
                                              template, c_linkage)
                    if end is not None:
                        return end
                    attributes = list(attributes) + [tokens[name_index].text]  # a macro specifier with arguments
                    k = close + 1
                    first = k
                    continue
                k = self.balanced(k, "(", ")") + 1
                continue
            if text == "[":
                k = self.balanced(k, "[", "]") + 1
                continue
            if text == "<":
                angle += 1
            elif text == ">":
                angle = max(0, angle - 1)
            elif text in ("=", "{", ";", ",") and angle == 0 or text in ("{", ";"):
                return self.variable(first, k, specifiers)
            elif text == "}":
                return k
            elif text == ":" and angle == 0:
                return self.skip_statement(k)
            k += 1
        return k

    def operator_function(self, k: int, first: int, specifiers, attributes, template, explicit_specialization,
                          c_linkage) -> int:
        """tokens[k] is operator in a declaration whose declarator starts at token first: an operator function named
        by its symbol from the fixed list (operator==, operator new[], operator"" _km), or a conversion operator
        named by its type up to the ( (operator bool)"""
        tokens = self.tokens
        token = tokens[k]
        operator = _OPERATOR_TEXT.match(self.masked, token.start + len("operator"))
        if operator is not None:
            symbol = re.sub(r"\s+", "", operator.group(1))
            op_text = ("operator " if symbol[0].isalpha() else "operator") + symbol
            end = operator.end()
            kind = "operator"
        else:  # A conversion operator: the type up to (
            paren = self.masked.find("(", token.start)
            if paren == -1:
                return self.skip_statement(k)
            op_text = "operator " + " ".join(self.masked[token.start + 8:paren].split())
            end = paren
            kind = "conversion"
        m = k + 1
        while m < self.n and tokens[m].start < end:
            m += 1
        if self.text(m) == "<":  # operator<< <T>
            pass
        if self.text(m) != "(":
            return self.skip_statement(m)
        return self.function(k, m, op_text, kind, first, specifiers, attributes, template,
                             explicit_specialization, c_linkage)

    def name_before(self, k: int, first: int, explicit_specialization: bool) -> Tuple[int, bool]:
        """The name candidate of the ( at token k in a declaration whose declarator starts at token first: the index
        of the token before the (, or of the identifier before its template arguments (f<int>(...)), and whether the
        function is a specialization"""
        tokens = self.tokens
        name_index = k - 1
        specialization = explicit_specialization
        if name_index >= first and tokens[name_index].text == ">":
            opening = _angle_start(tokens, name_index, first)
            if opening is not None and opening - 1 >= first and tokens[opening - 1].kind == "id":
                name_index = opening - 1
                specialization = True
        return name_index, specialization

    def function_named(self, k: int, close: int, name_index: int, first: int, specialization, specifiers,
                       attributes, template, c_linkage) -> Optional[int]:
        """tokens[name_index] is the name candidate of the ( at token k, whose ) is tokens[close]: the function it
        names is read (a macro-made name MACRO(x)(...), a parenthesized declarator, a destructor or a plain name) and
        the index the walk goes on at returned; None when the candidate is a macro specifier with an argument list
        (an all-caps or SAL name before another identifier), which names no function"""
        tokens = self.tokens
        frame = self.frames
        name = tokens[name_index].text
        follower = self.text(close + 1) if close < self.n else ""
        if follower == "(" and name != frame.cls_name and _MACRO_CALL.fullmatch(name):
            return self.macro_named_function(name_index, close, close + 1, specifiers, attributes,
                                             template, c_linkage)  # MACRO(x)(...)
        declarator = self.parenthesized_declarator(k, close)
        if declarator is not None:  # int (R::min)(), result_type(max)() const
            inner = declarator
            kind = "destructor" if tokens[inner - 1].text == "~" else "function"
            return self.function(inner, close + 1, ("~" if kind == "destructor" else "")
                                 + tokens[inner].text, kind, k + 1, specifiers, attributes, template,
                                 specialization, c_linkage)
        macro_specifier = (_ALL_CAPS.fullmatch(name) or _SAL_NAME.fullmatch(name)) \
            and name != frame.cls_name and close < self.n \
            and (tokens[close + 1].kind == "id" if close + 1 < self.n else False) \
            and follower not in ("const", "volatile", "noexcept", "override", "final", "throw",
                                 "requires", "try")
        if macro_specifier:
            return None
        kind = "function"
        if name_index - 1 >= first and tokens[name_index - 1].text == "~":
            name = "~" + name
            kind = "destructor"
        return self.function(name_index, k, name, kind, first, specifiers, attributes, template,
                             specialization, c_linkage)

    def parenthesized_declarator(self, opening: int, close: int) -> Optional[int]:
        """When tokens[opening:close + 1] is a parenthesized declarator name ((min), (R::min), (~R)) followed by a
        parameter list: the index of the name, else None"""
        if self.text(close + 1) != "(" or close - opening < 2 or close >= self.n:
            return None
        tokens = self.tokens
        k = opening + 1
        if tokens[k].text == "::":
            k += 1
        while k < close:
            if tokens[k].text == "~" and k + 1 == close - 1:
                k += 1
            if tokens[k].kind != "id" or tokens[k].text in _NOT_NAMES:
                return None
            if k + 1 == close:
                return k
            if tokens[k + 1].text != "::":
                return None
            k += 2
        return None

    def macro_named_function(self, macro: int, close: int, k: int, specifiers, attributes, template,
                             c_linkage) -> int:
        """A head whose name a macro makes (ABSL_INTERNAL_C_SYMBOL(x)(...); tokens[macro] is the macro, tokens[close]
        the ) of its argument list, tokens[k] the ( of the parameter list): a function named by the macro text
        (macro_name_text) with macro_name True; its parameter lists and tail are passed over to the body (read as a
        skipped block) or to the ; (N2, Addendum 11)"""
        name = macro_name_text(self.code[self.tokens[macro].start:self.tokens[close].start + 1])
        parameters = _parameters(self, k, self.balanced(k, "(", ")"))[0] if k < self.n else 0
        has_body = False
        end = self.n
        while k < self.n:
            if self.tokens[k].kind == "dir":
                k = self.skip_dir(k)
                continue
            text = self.tokens[k].text
            if text in ("(", "["):
                k = self.balanced(k, text, ")" if text == "(" else "]") + 1
                continue
            if text == "{":
                has_body = True
                end = k + 1
                break
            if text in (";", "}"):
                end = k + (text == ";")
                break
            if text == "=":
                end = self.skip_statement(k)
                break
            k += 1
        self.function_record(macro, name, "function", [], has_body, parameters, specifiers, attributes, template,
                             False, False, c_linkage, end)
        self.records[-1].fields["macro_name"] = True
        if has_body:
            self.frames = _child(self.frames, "block")
        return end

    def variable(self, first: int, k: int, specifiers) -> int:
        """A variable declaration whose first declarator ends at token k: a constexpr or const one at namespace scope,
        or a static one in a class, is a constant"""
        tokens = self.tokens
        frame = self.frames
        constant_kind = "constexpr" if "constexpr" in specifiers else \
            "const" if tokens[first].text == "const" or "const" in [t.text for t in tokens[first:k]
                                                                     if t.kind == "id"][:1] else ""
        if not constant_kind and "constinit" not in specifiers:
            constant_kind = "const" if any(t.text == "const" for t in tokens[first:k][:3]) else ""
        in_scope = frame.kind in ("file", "ns", "extern") or frame.kind == "class" and "static" in specifiers
        if constant_kind and in_scope and "extern" not in specifiers:
            name_index = k - 1
            while name_index >= first and tokens[name_index].kind != "id":
                if tokens[name_index].text == "]":
                    opening = name_index
                    depth = 0
                    while opening >= first:
                        if tokens[opening].text == "]":
                            depth += 1
                        elif tokens[opening].text == "[":
                            depth -= 1
                            if depth == 0:
                                break
                        opening -= 1
                    name_index = opening - 1
                    continue
                name_index -= 1
            if name_index >= first and tokens[name_index].text not in ("const", "constexpr") \
                    and _declarator_is_constant(tokens, first, name_index, constant_kind):
                qualifiers = []
                q = name_index - 1
                while q - 1 >= first and tokens[q].text == "::" and tokens[q - 1].kind == "id" \
                        and _glued(tokens, q - 1, q):
                    qualifiers.append(tokens[q - 1].text)
                    q -= 2
                qualifiers.reverse()
                container = frame.cls if not qualifiers else _join(frame.cls or frame.path, "::".join(qualifiers))
                self.record("constant", self.line(tokens[name_index].start), name=tokens[name_index].text,
                            kind=constant_kind, container=container, out_of_line=bool(qualifiers))
        if self.text(k) == "{" and frame.kind != "class" or self.text(k) == "{":
            k = self.balanced(k, "{", "}") + 1
        return self.skip_statement(k)

    def function(self, name_index: int, paren: int, name: str, kind: str, first: int, specifiers, attributes,
                 template, specialization, c_linkage) -> int:
        tokens = self.tokens
        close = self.balanced(paren, "(", ")")
        if close >= self.n:
            return self.n
        parameters, type_like = _parameters(self, paren, close)
        if not type_like:
            return self.skip_statement(close + 1)
        # The qualifiers of an out-of-line member
        qualifiers: List[str] = []
        q = name_index - (2 if name.startswith("~") and kind == "destructor" else 1)
        while q - 1 >= first and tokens[q].text == "::":
            prior = q - 1
            if tokens[prior].text == ">":
                opening = _angle_start(tokens, prior, first)
                if opening is None:
                    break
                prior = opening - 1
            if prior < first or tokens[prior].kind != "id" or not _glued(tokens, q - 1, q):
                break  # (a :: after whitespace starts the name: void ::ns::g())
            qualifiers.append(tokens[prior].text)
            q = prior - 1
        qualifiers.reverse()
        k, stop, override = self.function_tail(close + 1)
        if stop in (",", ")"):
            return self.skip_statement(k)
        if stop == "=":
            k = self.skip_statement(k)
            return self.function_record(name_index, name, kind, qualifiers, False, parameters, specifiers,
                                        attributes, template, specialization, override, c_linkage, k)
        has_body = stop == "{"
        record_end = k + 1 if k < self.n and self.text(k) in ("{", ";") else k
        self.function_record(name_index, name, kind, qualifiers, has_body, parameters, specifiers, attributes,
                             template, specialization, override, c_linkage, record_end)
        if has_body:
            self.frames = _child(self.frames, "block")
        return record_end

    def function_tail(self, k: int) -> Tuple[int, str, bool]:
        """The tail of a function head from token k, after its parameter list: const, volatile, &, &&, noexcept(...),
        throw(...), override, final, try, -> T, requires ..., and a constructor's initializer list. Returns the index
        of the token that ends the tail, its text ({ for a body; ;, } or "" at the end of the input for a declaration;
        = for = default, = delete and = 0; , or ) when the head is no function), and whether override or final stands
        in the tail"""
        override = False
        while k < self.n:
            k = self.skip_dir(k)
            text = self.text(k)
            if text in ("{", ";", "}", "", "=", ",", ")"):
                return k, text, override
            if text in ("override", "final"):
                override = True
            elif text == "->" or text == "requires":
                k += 1
                angle = 0
                while k < self.n:
                    k = self.skip_dir(k)
                    inner = self.text(k)
                    if inner in ("(", "["):
                        k = self.balanced(k, inner, ")" if inner == "(" else "]") + 1
                        continue
                    if inner == "<" and text == "->":
                        angle += 1
                    elif inner == ">" and angle:
                        angle -= 1
                    elif angle == 0 and inner in ("{", ";", "=") or inner == "requires" or inner == "":
                        break
                    k += 1
                continue
            elif text == ":":
                k = self.initializers(k + 1)
                continue
            elif text in ("(", "["):
                k = self.balanced(k, text, ")" if text == "(" else "]") + 1
                continue
            k += 1
        return k, "", override

    def initializers(self, k: int) -> int:
        """A constructor's initializer list from token k: items name(...) or name{...}, separated by commas; returns
        the index of the body's {"""
        while k < self.n:
            k = self.skip_dir(k)
            text = self.text(k)
            if text in (";", "}", ""):
                return k
            if text == "<":
                k = self.angle_end(k) + 1
                continue
            if text in ("(", "{"):
                previous = self.tokens[k - 1]
                if text == "{" and not (previous.kind == "id" or previous.text in (">", "...")):
                    return k
                k = self.balanced(k, text, ")" if text == "(" else "}") + 1
                continue
            k += 1
        return k

    def function_record(self, name_index, name, kind, qualifiers, has_body, parameters, specifiers, attributes,
                        template, specialization, override, c_linkage, end) -> int:
        frame = self.frames
        token = self.tokens[name_index]
        in_class = frame.kind == "class" and not qualifiers
        out_of_line = bool(qualifiers)
        container = frame.cls if in_class else _join(frame.cls or frame.path, "::".join(qualifiers)) \
            if qualifiers else ""
        if kind in ("function", "destructor") and not name.startswith("~"):
            owner = qualifiers[-1] if qualifiers else frame.cls_name if in_class else ""
            if owner and name == owner:
                kind = "constructor"
            elif in_class or out_of_line:
                kind = "method"
        if c_linkage:
            linkage = "C"
        elif "static" in specifiers and not in_class and frame.kind != "class" or frame.anonymous:
            linkage = "internal"
        elif specifiers & {"inline", "constexpr", "consteval", "__inline", "__forceinline"} \
                or in_class and has_body or template is not None:
            linkage = "inline"
        else:
            linkage = "external"
        labels = (frame.label,) if in_class and frame.label else ()
        qualified = _join(container or frame.path, name)
        self.record("function", self.line(token.start), name=name, qualified=qualified, kind=kind,
                    container=container, out_of_line=out_of_line, has_body=has_body, parameters=parameters,
                    linkage=linkage, access=frame.access if in_class else "", template=template,
                    specialization=specialization, override=override,
                    attributes=tuple(attributes) + labels, macro="")
        return end
