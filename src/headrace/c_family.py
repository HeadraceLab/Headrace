"""
The declaration-level statement walker shared by Java, C# and C++

Statements are recognized one by one at the declaration level (namespaces, type bodies): a statement ending in ';'
is a prototype, an abstract method, a using directive or the like; a block starting with '{' is judged by how it
begins: a type (entered and recognized further), a namespace (entered), a function (recorded, body skipped), other
(initializers, properties and the like, skipped). Function bodies and initializer expressions are skipped as a whole,
so lambdas, anonymous and local classes never count.

It depends only on source_masking, on c_family_syntax (what one statement says, split out of it, which it
re-exports) and on the table of languages (language_table, of the foundation layer, which depends on no reader; its
language rows say whose text holds preprocessor directive lines), so the scanner and jvm_symbols (the Java and Kotlin
recognizer) can both use it without depending on each other.
"""

import re
from typing import List, NamedTuple, Optional, Tuple

from .language_table import language_row
from .source_masking import _blank, _matching, mask_source
from .c_family_syntax import (  # noqa: F401  (re-exported: moved to c_family_syntax)
    _CF_CONTROL, _CF_MODIFIERS, _CF_NAME, _CF_NAME_WINDOW, _CF_PRIMITIVES, _CF_REJECT_PREFIX,
    _CPP_LABEL, _CPP_PREFIXES, _CSHARP_ATTRIBUTE, _JAVA_ANNOTATION, _JAVA_ANNOTATION_NAME, _JAVA_CONTROL,
    _JAVA_IDENTIFIER, _JAVA_KIND, _JAVA_KINDS, _JAVA_NAME, _JAVA_PRIMITIVES, _JAVA_REJECT_PREFIX, _SPACES, _cf_clean,
    _cf_function_name, _cf_name_pattern, _first_paren, _java_annotations, _java_function_position, _java_type,
    _record_constructor, _reserved, _skip_spaces, _strip_balanced_prefix, _strip_trailing_generic)


_CF_CLASS = {
    "java": re.compile(r"^(?:(?:public|protected|private|static|final|abstract|sealed|non-sealed|strictfp)\s+)*"
                       r"(?:class|interface|enum|record|@interface)\s+((?:[^\W\d]|\$)[\w$]*)"),
    "csharp": re.compile(r"^(?:(?:public|protected|private|internal|static|sealed|abstract|partial|readonly|ref|"
                         r"unsafe|new|file)\s+)*(?:class|interface|struct|enum|record(?:\s+(?:struct|class))?)\s+"
                         r"([A-Za-z_]\w*)"),
    # The whitespace before the template arguments goes into the optional template parameter group, and the whitespace after the name into the name group: no optional token sits between two runs of whitespace
    # (otherwise, with very long whitespace, every split would be tried, quadratic complexity; declaration heads already have whitespace collapsed, this just avoids that form)
    "cpp": re.compile(r"^(?:typedef\s+|export\s+)?(?:class|struct|union|enum(?:\s+(?:class|struct))?)\b"
                      r"(?:\s+(?:alignas\s*\([^)]*\)|__declspec\s*\([^)]*\)|\[\[[^\]]*\]\]|[A-Z_][A-Z0-9_]*(?=\s+\w)))*"
                      r"\s*(?:([A-Za-z_]\w*(?:\s*::\s*[A-Za-z_]\w*)*)(?:\s*<[^{]*>)?\s*)?(?:final\b\s*)?(?::[^{]*)?$"),
}
_CF_NAMESPACE = {
    "csharp": re.compile(r"^namespace\b"),
    "cpp": re.compile(r"^(?:inline\s+)?namespace\b|^extern\s*\"[^\"]*\"$"),
}
_CF_RECORD = re.compile(r"(?:^|\s)record\s+(?:struct\s+|class\s+)?([A-Za-z_]\w*)\s*[<(]")
_CF_USING = re.compile(r"^(?:global\s+)?using\s+(?:static\s+)?(?:[A-Za-z_]\w*\s*=\s*)?(.+)$", re.DOTALL)
_CF_PREPROCESSOR = re.compile(r"^[ \t]*#(?:[^\n]*\\\n)*[^\n]*", re.MULTILINE)
# import [static] path [.*];: the path is limited to 500 characters and may contain whitespace (left over after comment masking). Matches exactly the same as the original form
# import\s+(?:static\s+)?([\w.\s]{1,500}?(?:\.\s*\*)?)\s*;, only with assertions removing attempts that cannot succeed:
# the path does not start with whitespace (the original form backs up to let the path start with a whitespace only when ; or . follows immediately); stopping the path in the middle of whitespace
# to look for ; only helps right next to the ;. With the original form, when import was followed by a long run of whitespace, every split among three quantifiers that can match whitespace was tried
_JAVA_IMPORT = re.compile(r"(?:^|(?<=[;{}]))[ \t]*import\s+(?:static\s+)?"
                          r"((?:(?=\s[;.])|(?!\s))[\w.\s]{1,500}?(?:\.\s*\*|(?<!\s)|(?=;)))\s*;", re.MULTILINE)
_CPP_INCLUDE = re.compile(r"^[ \t]*#[ \t]*include[ \t]*(\"[^\"\n]*\"|<[^>\n]*>)", re.MULTILINE)


class Declaration(NamedTuple):
    """A type or function the walker found: its name; the offset of the name in the source (Java; -1 for C# and
    C++); the number of containers around it (types, and namespaces in C# and C++); the innermost enclosing type and
    its kind (None at the top level or directly in a namespace); its kind (a Java type: class, interface, enum,
    record or annotation; a Java function: method or constructor; "type" or "function" for C# and C++); for
    Java, the annotations written before it, as written (Override, javax.annotation.Generated); and, for a Java type,
    the modifiers written before its kind keyword (public, final)"""
    name: str
    position: int
    depth: int
    owner: Optional[str]
    owner_kind: Optional[str]
    kind: str
    annotations: Tuple[str, ...]
    modifiers: Tuple[str, ...] = ()


class Walk(NamedTuple):
    """What walk_c_family found: the masked source, the imports [(offset, name)] in source order, the types and the
    functions (Declaration) in source order, and, for Java, the other statements of type bodies (fields,
    initializers) as (start, end, kind of the enclosing type)"""
    masked: str
    imports: List[Tuple[int, str]]
    types: List[Declaration]
    functions: List[Declaration]
    fields: List[Tuple[int, int, str]]


# An enum constant with a body (ADD { ... }, SUB("-") { ... }), from a cleaned statement of an enum body: the comma
# after the previous constant, the name, and the arguments
_JAVA_ENUM_CONSTANT = re.compile(r"^,?\s*(" + _JAVA_IDENTIFIER + r")\s*(?:\(.*\))?$", re.DOTALL)
_CF_TOKEN = re.compile(r"[;{}]")


class _Walk:
    """One walk over the declaration-level statements of a masked source (see walk_c_family): position, where the
    search for the next ;, { or } starts; segment_start, where the current statement starts; the containers entered
    (stack: the type names, None for a namespace; kinds: their kinds, None for a namespace); for Java, the depths
    (len(stack)) of the enum bodies whose constants are behind (their first ; is passed); and what was found. The
    driver (run) keeps the Java parenthesis count in locals: it is read at every token"""
    __slots__ = ("masked", "language", "java", "n", "class_re", "namespace_re", "imports", "types", "functions",
                 "fields", "stack", "kinds", "position", "segment_start", "enum_members")

    def __init__(self, masked: str, language: str, imports: List[Tuple[int, str]]):
        self.masked, self.language, self.java, self.n = masked, language, language == "java", len(masked)
        self.class_re, self.namespace_re = _CF_CLASS[language], _CF_NAMESPACE.get(language)
        self.imports = imports
        self.types: List[Declaration] = []
        self.functions: List[Declaration] = []
        self.fields: List[Tuple[int, int, str]] = []
        self.stack: List[Optional[str]] = []
        self.kinds: List[Optional[str]] = []
        self.position = self.segment_start = 0
        self.enum_members = set()

    def run(self) -> None:
        """The driver: find each ;, { and } and hand it to close, statement, enter_container or skip_block. Java: count
        the parentheses of the current statement (parens, up to counted; reset with each statement); a { inside them
        (an annotation's array argument, a lambda or an anonymous class in an argument) is part of the statement"""
        masked, language, java, n, search = self.masked, self.language, self.java, self.n, _CF_TOKEN.search
        parens = counted = 0
        while self.position < n:
            found = search(masked, self.position)
            if found is None:
                break
            k = found.start()
            ch = masked[k]
            if java:
                if counted < self.segment_start:
                    parens, counted = 0, self.segment_start
                chunk = masked[counted:k]
                parens = max(0, parens + chunk.count("(") - chunk.count(")"))
                counted = k
                if ch == "{" and parens:
                    self.position = counted = _matching(masked, k, "{", "}") + 1  # Part of the statement
                    continue
            text = _cf_clean(masked[self.segment_start:k], language)
            if ch == "}":
                self.close(k)
            elif ch == ";":
                self.statement(k, text)
            elif not self.enter_container(k, text):
                self.skip_block(k, text)

    def declaration(self, name: str, start: int, end: int, function: bool) -> Declaration:
        enclosing = self.stack[-1] if self.stack else None
        owner_kind = self.kinds[-1] if self.kinds else None
        if not self.java:
            return Declaration(name, -1, len(self.stack), enclosing, owner_kind, "function" if function else "type", ())
        annotations, blanked = _java_annotations(self.masked[start:end])
        modifiers: Tuple[str, ...] = ()
        if function:
            kind = "constructor" if name == enclosing else "method"
            offset = _java_function_position(blanked, name)
            # A method's own annotations are written before its parameter list: those on its parameters
            # (@TestParameter boolean flag) are not its own
            paren = _first_paren(blanked)
            if paren >= 0 and annotations:
                annotations = _java_annotations(self.masked[start:start + paren])[0]
        else:
            kind, offset, modifiers = _java_type(blanked, name)
        return Declaration(name, start + offset if offset >= 0 else -1, len(self.stack), enclosing, owner_kind, kind,
                           annotations, modifiers)

    def enter(self, name: Optional[str], kind: Optional[str], k: int) -> None:
        """Enter the container whose { is at k: the next statement starts in its body"""
        self.stack.append(name)
        self.kinds.append(kind)
        self.position = self.segment_start = k + 1

    def close(self, k: int) -> None:
        if self.stack:
            self.enum_members.discard(len(self.stack))
            self.stack.pop()
            self.kinds.pop()
        self.position = self.segment_start = k + 1

    def statement(self, k: int, text: str) -> None:
        """A statement that ends in ; at k: a using directive or a record (C#), a prototype or an abstract method, a
        field (Java)"""
        stack, kinds, language = self.stack, self.kinds, self.language
        owner_kind = kinds[-1] if kinds else None
        if owner_kind == "enum" and self.java:
            self.enum_members.add(len(stack))  # The constants of an enum come before the first ; of its body
        start = self.segment_start
        self.position = self.segment_start = k + 1
        if not text:
            return
        if language == "csharp":
            using = _CF_USING.match(text)
            if using:
                target = "".join(using.group(1).split())
                self.imports.append((k, target[len("global::"):] if target.startswith("global::") else target))
                return
            record = _CF_RECORD.search(text)
            if record and self.class_re.match(text):
                self.types.append(self.declaration(record.group(1), start, k, False))
                return
        name = _cf_function_name(text, language, stack[-1] if stack else None)
        if name:
            self.functions.append(self.declaration(name, start, k, True))
        elif owner_kind is not None and self.java:
            self.fields.append((start, k, owner_kind))  # A field of the Java type it is in

    def enter_container(self, k: int, text: str) -> bool:
        """Whether the { at k opens a container, which is entered: a type (recorded), the body of a Java enum
        constant, or a namespace"""
        kind_class = self.class_re.match(text) if text else None
        if kind_class is not None:
            name = kind_class.group(1)
            kind = None
            if name:
                name = name.split("::")[-1].strip()
                entry = self.declaration(name, self.segment_start, k, False)
                self.types.append(entry)
                kind = entry.kind
            self.enter(name, kind or "type", k)
            return True
        if self.java and text and self.kinds and self.kinds[-1] == "enum" and len(self.stack) not in self.enum_members:
            constant = _JAVA_ENUM_CONSTANT.match(text)
            if constant is not None:
                # The body of an enum constant is a class body: its methods are recorded as those of any type
                self.enter(constant.group(1), "enum_constant", k)
                return True
        if self.namespace_re is not None and self.namespace_re.search(text):
            self.enter(None, None, k)
            return True
        return False

    def skip_block(self, k: int, text: str) -> None:
        """Any other { at k: a function (recorded) or an initializer, a property and the like; its block is skipped"""
        enclosing = self.stack[-1] if self.stack else None
        name = _cf_function_name(text, self.language, enclosing) if text else None
        if name is None and self.java and text and self.kinds and self.kinds[-1] == "record":
            name = _record_constructor(text, enclosing)
        if name:
            self.functions.append(self.declaration(name, self.segment_start, k, True))
        elif self.java and text and self.kinds and self.kinds[-1] is not None:
            self.fields.append((self.segment_start, k, self.kinds[-1]))  # A field of the Java type it is in
        self.position = self.segment_start = _matching(self.masked, k, "{", "}") + 1


def walk_c_family(code: str, language: str, masked: Optional[str] = None) -> Walk:
    """Java, C#, C++: process declaration-level statements one by one. Those ending in ';' are prototypes, abstract
    methods, using and the like; blocks starting with '{' are judged by how they begin: a type (entered and recognized
    further), a namespace (entered), a function (recorded, body skipped), other (initializers, properties etc.,
    skipped). In Java a '{' inside the parentheses of a statement (an annotation's array argument, a lambda or an
    anonymous class in an argument) is part of the statement, not a body, and a record's compact constructor is a
    constructor. Pass masked (mask_source(code, language)) to reuse one masking. Linear overall."""
    masked = mask_source(code, language) if masked is None else masked
    imports: List[Tuple[int, str]] = []
    if language == "java":
        imports = [(m.start(1), "".join(m.group(1).split())) for m in _JAVA_IMPORT.finditer(masked)]
    elif language == "cpp":
        imports = [(m.start(1), code[m.start(1) + 1:m.end(1) - 1].strip()) for m in _CPP_INCLUDE.finditer(masked)]
    row = language_row(language)
    if row is not None and row.preprocessor_directive_lines:  # C++'s and C#'s directive lines are no statements
        masked = _CF_PREPROCESSOR.sub(lambda m: _blank(m.group()), masked)
    walk = _Walk(masked, language, imports)
    walk.run()
    return Walk(masked, sorted(imports, key=lambda item: item[0]), walk.types, walk.functions, walk.fields)


def _parse_c_family(code: str, language: str) -> tuple:
    """Java, C#, C++: (functions, classes, imports) of walk_c_family, names only, each in source order"""
    walk = walk_c_family(code, language)
    return [f.name for f in walk.functions], [t.name for t in walk.types], [name for _, name in walk.imports]
