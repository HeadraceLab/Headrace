"""Namespaces, aliases and types in the C++ declaration walk (cpp_walk.py): what a namespace, using, typedef, class,
struct, union or enum head records and which frame its body opens, the access labels of a class body, the declarators
after a class or enum body, and the enumerators of an enum body (_Types). Split out of cpp_walk.py; cpp_walk and
cpp_symbols re-export every name moved out of cpp_walk.py."""

from typing import List, Optional, Tuple

from .budgets import limit, over_budget_cut
from .cpp_records import _Token
from .cpp_declarators import _join
from .cpp_measure import _ALL_CAPS
from .cpp_walk_state import _child, _Frame, _Record
from .cpp_walk_scan import _MAX_RUN, _Scan


# The most segments a qualified path keeps (robustness 5): deeper namespaces and classes add none, so no path grows
# with the nesting depth: the number of the row "qualified segments" of the one table (budgets.TABLE), asked once here
MAX_NESTING_DEPTH = limit("qualified segments", "cpp")
# What a namespace or class past the limit leaves out, as the walk says it (the consequence of its cut)
# (at most: a class head whose qualifiers would cross the limit keeps the enclosing path, fewer segments)
_PAST_SEGMENTS = (f"a declaration there is recorded with at most the outermost {MAX_NESTING_DEPTH} namespace and class "
                  "segments and its own name")
_CLASS_KEYS = frozenset({"class", "struct", "union", "enum"})


class _Types(_Scan):
    def namespace(self, j: int) -> int:
        tokens = self.tokens
        k = j + 1
        parts: List[str] = []
        while k < self.n:
            k = self.skip_dir(k)
            text = self.text(k)
            if text == "inline":
                k += 1
                continue
            if tokens[k].kind == "id" if k < self.n else False:
                if self.text(k + 1) == "(":  # FOO_VIS(default), __attribute__((...)), __declspec(...)
                    k = self.balanced(k + 1, "(", ")") + 1
                    continue
                parts.append(text)
                k += 1
                continue
            if text == "::":
                k += 1
                continue
            if text == "[" and self.text(k + 1) == "[":
                k = self.balanced(k, "[", "]") + 1
                continue
            break
        if self.text(k) != "{":
            return self.skip_statement(k)  # an alias, or a namespace macro
        frame = self.frames
        path, depth = frame.path, frame.depth
        for part in parts or ["(anonymous)"]:
            if depth < MAX_NESTING_DEPTH:
                path, depth = _join(path, part), depth + 1
            else:  # said where it is reached, once a file (the lead's ruling 2 of 2026-12-23 on line K16 Qt)
                self.cut_once(over_budget_cut("", "qualified segments", _PAST_SEGMENTS, "cpp",
                                              at=self.line(tokens[j].start), own=True))
        anonymous = frame.anonymous or not parts
        self.weight.add(path, "::")  # the path of this namespace, built for it (budgets.QualifiedWeight)
        if path not in self._seen_namespaces:
            self._seen_namespaces.add(path)
            self.namespaces.append(path)
        self.frames = _child(frame, "ns", path=path, anonymous=anonymous, cls="", cls_name="", access="",
                             depth=depth)
        return k + 1

    def using(self, j: int, template: Optional[int]) -> int:
        tokens = self.tokens
        if self.text(j + 1) == "namespace" or j + 2 >= self.n:
            return self.skip_statement(j)
        if tokens[j + 1].kind == "id" and self.text(j + 2) in ("=", "["):
            k = j + 2
            if self.text(k) == "[":
                k = self.balanced(k, "[", "]") + 1
            if self.text(k) == "=":
                self.type_record(tokens[j + 1], tokens[j + 1].text, "typealias", template, False, ())
        return self.skip_statement(j)

    def typedef(self, j: int) -> int:
        tokens = self.tokens
        k = j + 1
        k = self.skip_dir(k)
        if self.text(k) in _CLASS_KEYS:
            result = self.type_head(k, None, False, [], typedef=True)
            if result is not None:
                return result
            return self.skip_statement(k)  # typedef struct Tag T;: no body, no type
        # The name: inside (*...) for a function pointer, else the last identifier at depth zero
        name_token = None
        end = k
        while end < self.n:
            end = self.skip_dir(end)
            text = self.text(end)
            if text in (";", "}") or end >= self.n:
                break
            if text == "(":
                close = self.balanced(end, "(", ")")
                inner = [t for t in tokens[end + 1:close] if t.kind != "dir"]
                if any(t.text == "*" for t in inner) and name_token is not None and \
                        inner and inner[-1].kind == "id":
                    name_token = inner[-1]
                    end = self.balanced(close + 1, "(", ")") + 1 if self.text(close + 1) == "(" else close + 1
                    break
                end = close + 1
                continue
            if text == "[":
                end = self.balanced(end, "[", "]") + 1
                continue
            if text == "{":
                end = self.balanced(end, "{", "}") + 1
                continue
            if tokens[end].kind == "id" and text not in ("const", "volatile", "unsigned", "signed"):
                name_token = tokens[end]
            end += 1
        if name_token is not None:
            self.type_record(name_token, name_token.text, "typealias", None, False, ())
        return self.skip_statement(end)

    def type_record(self, token: _Token, name: str, kind: str, template, specialization, bases,
                    qualified_prefix: str = "") -> _Record:
        frame = self.frames
        prefix = frame.cls or frame.path
        return self.record("type", self.line(token.start), name=name,
                           qualified=_join(prefix, _join(qualified_prefix, name)), kind=kind,
                           access=frame.access if frame.kind == "class" else "",
                           linkage="internal" if frame.anonymous else "external", template=template,
                           specialization=specialization, bases=tuple(bases), container=frame.cls,
                           nested=bool(frame.cls))

    def type_head(self, j: int, template, explicit_specialization: bool, attributes, typedef: bool = False
                  ) -> Optional[int]:
        tokens = self.tokens
        key = tokens[j].text
        k = j + 1
        kind = key
        if key == "enum" and self.text(k) in ("class", "struct"):
            kind = "enum class"
            k += 1
        k = self.type_attributes(k)
        named = self.type_name(k, explicit_specialization)
        if named is None:
            return None
        name_token, qualifiers, specialization, k = named
        if self.text(k) == "final":
            k += 1
        k = self.skip_dir(k)
        following = self.text(k)
        bases: List[str] = []
        if following == ":":
            bases, k = self.base_list(k + 1)
            following = self.text(k)
            if kind.startswith("enum"):
                bases = []
        if following != "{":
            if following == ";" or following == "" or name_token is None and following != "{":
                return None if following not in (";",) else k + 1
            return None  # an elaborated-type use, or a function returning one
        frame = self.frames
        name = name_token.text if name_token is not None else ""
        if name_token is not None:
            self.type_record(name_token, name, kind, template, specialization, bases, "::".join(qualifiers))
        prefix = frame.cls or frame.path
        qualified = _join(prefix, _join("::".join(qualifiers), name)) if name else _join(prefix, "(anonymous)")
        if kind.startswith("enum"):
            self.frames = _child(frame, "enum", name=qualified if name else "", extra=None)
        else:
            depth = frame.depth + len(qualifiers) + 1
            if depth > MAX_NESTING_DEPTH:  # the path stays the enclosing one (robustness 5), and that is said
                qualified, depth = prefix, frame.depth
                self.cut_once(over_budget_cut("", "qualified segments", _PAST_SEGMENTS, "cpp",
                                              at=self.line(self.tokens[j].start), own=True))
            self.frames = _child(frame, "class", path=qualified, cls=qualified, cls_name=name,
                                 access="private" if key == "class" else "public",
                                 extra=("typedef", kind) if typedef and not name else None, depth=depth)
        return k + 1

    def type_attributes(self, k: int) -> int:
        """What stands between a class key and the name of the type, passed over from token k (a run bounded at 64):
        [[...]], alignas(...), __declspec(...), __attribute__((...)), and an all-caps macro, with or without an
        argument list, before another identifier (an export macro); returns the index after them"""
        tokens = self.tokens
        runs = 0
        while k < self.n and runs < _MAX_RUN:
            runs += 1
            k = self.skip_dir(k)
            text = self.text(k)
            if text == "[" and self.text(k + 1) == "[":
                k = self.balanced(k, "[", "]") + 1
                continue
            if text in ("alignas", "__declspec", "__attribute__") and self.text(k + 1) == "(":
                k = self.balanced(k + 1, "(", ")") + 1
                continue
            if k < self.n and tokens[k].kind == "id" and _ALL_CAPS.fullmatch(text) and k + 1 < self.n:
                after = self.text(k + 1)
                if after == "(":
                    close = self.balanced(k + 1, "(", ")")
                    if close + 1 < self.n and tokens[close + 1].kind == "id":
                        k = close + 1
                        continue
                elif tokens[k + 1].kind == "id" and after != "final":
                    k += 1
                    continue
            break
        return k

    def type_name(self, k: int, explicit_specialization: bool
                  ) -> Optional[Tuple[Optional[_Token], List[str], bool, int]]:
        """The name of a type from token k, qualified (Outer::Inner) or with template arguments (Box<int>, a
        specialization): the token of the name (None without one), its qualifiers, whether the type is a
        specialization, and the index after the name; None when a < of the name is never closed"""
        tokens = self.tokens
        name_token = None
        qualifiers: List[str] = []
        specialization = explicit_specialization
        while k < self.n and tokens[k].kind == "id" and tokens[k].text not in ("final",):
            name_token = tokens[k]
            k += 1
            if self.text(k) == "<":
                close = self.angle_end(k)
                if close >= self.n or self.text(close) != ">":
                    return None
                specialization = True
                k = close + 1
            if self.text(k) == "::":
                qualifiers.append(name_token.text)
                k += 1
                continue
            break
        return name_token, qualifiers, specialization, k

    def base_list(self, k: int) -> Tuple[List[str], int]:
        """The base list of a type from token k, after its colon: the bases as written, without access words, virtual,
        template arguments and pack expansions, and the index of the { or ; that ends the list"""
        tokens = self.tokens
        bases: List[str] = []
        current: List[str] = []
        while k < self.n:
            k = self.skip_dir(k)
            if k >= self.n:  # the file ends inside the base list
                break
            text = self.text(k)
            if text in ("{", ";"):
                break
            if text == "<":
                k = self.angle_end(k) + 1
                continue
            if text == "(":
                k = self.balanced(k, "(", ")") + 1
                continue
            if text == ",":
                if current:
                    bases.append("".join(current))
                current = []
            elif text not in ("public", "protected", "private", "virtual", "..."):
                if tokens[k].kind == "id" or text == "::":
                    current.append(text)
            k += 1
        if current:
            bases.append("".join(current))
        return bases, k

    def access_label(self, j: int, probe: bool = False) -> Optional[int]:
        tokens = self.tokens
        text = self.text(j)
        access = None
        label = ""
        k = j
        if text in ("public", "protected", "private"):
            access = text
            k += 1
            if self.text(k) in ("slots", "Q_SLOTS"):
                label = "slots"
                k += 1
        elif text in ("signals", "Q_SIGNALS"):
            access, label, k = "public", "signals", k + 1
        elif text in ("slots", "Q_SLOTS"):
            access, label, k = self.frames.access, "slots", k + 1
        if access is None or self.text(k) != ":" or k + 1 < self.n and tokens[k + 1].text == ":":
            return None
        if probe:
            return k + 1
        self.frames = self.frames._replace(access=access, label=label)
        return k + 1

    def declarators(self, i: int, frame: _Frame) -> int:
        """After a class or enum body: its declarators up to the ; (a typedef without a tag names the type by the
        last identifier there)"""
        pending = frame.extra if frame.kind == "class" else None
        last = None
        j = i
        while j < self.n:
            if self.tokens[j].kind == "dir":
                j = self.skip_dir(j)
                continue
            text = self.tokens[j].text
            if text == ";":
                j += 1
                break
            if text == "}" or text == "{" and last is None and j == i:
                break
            if text in ("{", "(", "["):
                j = self.balanced(j, text, {"{": "}", "(": ")", "[": "]"}[text]) + 1
                continue
            if text == "=":
                j = self.skip_statement(j)
                break
            if self.tokens[j].kind == "id" and last is None:
                last = j
            elif self.tokens[j].kind == "id":
                last = j if self.tokens[j - 1].text in ("*", "&", ",", "}") or last is None else last
            j += 1
        if isinstance(pending, tuple) and pending[0] == "typedef" and last is not None:
            token = self.tokens[last]
            self.record("type", self.line(token.start), name=token.text,
                        qualified=_join(frame.parent.path if frame.parent else "", token.text), kind=pending[1],
                        access=frame.parent.access if frame.parent else "", linkage="internal"
                        if frame.anonymous else "external", template=None, specialization=False, bases=(),
                        container=frame.parent.cls if frame.parent else "", nested=bool(frame.parent and
                                                                                         frame.parent.cls))
        return j

    def enumerator(self, i: int, frame: _Frame) -> int:
        token = self.tokens[i]
        if token.text == ",":
            return i + 1
        if token.kind == "id":
            self.record("constant", self.line(token.start), name=token.text, kind="enumerator",
                        container=frame.name, out_of_line=False)
        j = i + 1
        while j < self.n:
            if self.tokens[j].kind == "dir":
                return j  # read by the walk
            text = self.tokens[j].text
            if text in (",", "}"):
                return j + 1 if text == "," else j
            if text in ("(", "{", "["):
                j = self.balanced(j, text, {"{": "}", "(": ")", "[": "]"}[text]) + 1
                continue
            j += 1
        return j
