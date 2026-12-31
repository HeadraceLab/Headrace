"""
JVM symbols - the regex recognizer for Java and Kotlin declarations, packages and imports

One recognizer serves the scan (the files entries of scanner.ProjectScanner) and the single-file checks (naming,
generated files and the checks built on them), with or without tree-sitter, so both always see the same names, as
go_symbols does for Go. Everything is matched on the masked source (source_masking.mask_source: comments and the
contents of string, text block, raw string and character literals blanked, Kotlin templates included, offsets kept;
a lone CR is read as a line break), so look-alike text in comments and strings is never a symbol.

- Java: the declaration-level statement walker shared with C# and C++ (c_family.walk_c_family) finds the types
  (class, interface, enum, record, @interface; top-level and nested) and the methods and constructors of every type
  (a record's compact constructor included), and skips method bodies and initializers (lambdas, anonymous and local
  classes). Constants are the static final fields, and the fields of interfaces and annotation types, which are
  static final by definition. Imports are recorded as written, without static, wildcards kept (a.b.*).
- Kotlin: fun declarations at every level (member, local, extension, generic, expression-bodied; the receiver type
  is not part of the name, and a backticked name loses its backticks), class, interface and object declarations of
  every kind (enum class, data class, sealed class or interface, annotation class, fun interface), companion
  objects (named Companion unless named) and type aliases (kind typealias); constants are const val; properties
  are the val and var declarations. A function at brace depth 0 is a package-level
  (top-level) function. Imports are recorded as written, aliases dropped, wildcards kept.

Each function records the line of its name (the method or constructor name, or the name after fun, which is on the
line that holds fun in any usual layout), never the line of an annotation before it: the (name, line) key on which
tree-sitter's records are matched.
"""
import re
from typing import List, Optional, Tuple

# Only c_family, source_masking and kotlin_symbols (split out of this module): checkers.base asks this module whether a
# file is generated, so it imports nothing from the checkers
from .c_family import _java_annotations, walk_c_family
from .masking_translation import readers_text
from .source_masking import IMPORT_HEAD, _head, line_at, mask_source, newline_offsets
from .source_masking import _blank, _word  # noqa: F401  (kept from before the split)
from .kotlin_symbols import (  # noqa: F401  (re-exported: moved to kotlin_symbols)
    JvmConstant, JvmFunction, JvmImport, JvmProperty, JvmSymbols, JvmType, _GENERIC_ARGUMENTS,
    _KOTLIN_AFTER_ANNOTATION, _KOTLIN_ANNOTATION, _KOTLIN_BACKTICKED, _KOTLIN_CONST, _KOTLIN_FILE_JVM_NAME,
    _KOTLIN_FUN, _KOTLIN_HEADER_STOP, _KOTLIN_IMPORT, _KOTLIN_KEYWORDS, _KOTLIN_MODIFIERS, _KOTLIN_MODIFIER_WORDS,
    _KOTLIN_PACKAGE, _KOTLIN_PROPERTY, _KOTLIN_RECEIVER_TYPE, _KOTLIN_STRING_ARGUMENT, _KOTLIN_SUPPRESS, _KOTLIN_TYPE,
    _KOTLIN_TYPEALIAS, _annotation_start, _blank_spans, _closing_braces, _closing_parens, _depths,
    _enclosing_suppressions, _is_name_char, _kotlin_annotations, _kotlin_modifiers, _kotlin_suppressions,
    _kotlin_symbols, _run_keyword, kotlin_file_facade, kotlin_header_end, kotlin_imports, kotlin_jvm_name,
    receiver_name)


def simple_name(annotation: str) -> str:
    """The simple name of an annotation as written: Generated for javax.annotation.Generated"""
    return annotation.rsplit(".", 1)[-1]


def is_test_annotation(annotation: str) -> bool:
    """Whether an annotation (as written) marks a test method: Test (JUnit, TestNG), the JUnit 5 kinds ending in
    Test (ParameterizedTest, RepeatedTest) and the ones starting with it (TestFactory, TestTemplate)"""
    name = simple_name(annotation)
    return name.startswith("Test") or name.endswith("Test")


def jvm_symbols(code: str, language: str, masked: Optional[str] = None) -> JvmSymbols:
    """The symbols of a Java (language java) or Kotlin (language kotlin) file. Pass masked (mask_source(code,
    language)) to reuse one masking."""
    masked = mask_source(code, language) if masked is None else masked
    if language == "kotlin":
        return _kotlin_symbols(masked, code)
    return _java_symbols(code, masked)


# A file that uses more distinct names than this records none (see referenced_names)
MAX_REFERENCED_NAMES = 10000
# The package and import declarations, a line each (a Java import that spans lines is rare and harmless here), by
# language: the import word is the lexicon's (masking_lexicon.IMPORT_HEAD, which source_masking re-exports)
_DECLARATION_LINE = {language: re.compile(r"^[ \t]*(?:package|" + re.escape(head) + r")\b[^\n]*", re.MULTILINE)
                     for language, head in IMPORT_HEAD.items()}
# A backticked Kotlin name (its contents are the name) or a plain identifier
_REFERENCED_NAME = re.compile(r"`([^`\n]+)`|([^\W\d]\w*)")


def referenced_names(code: str, language: str, masked: Optional[str] = None) -> Optional[List[str]]:
    """The distinct simple names a Java or Kotlin file uses, sorted: every identifier of the masked source (comments
    and the contents of literals blanked, the code of a Kotlin string template kept: answer 5 of 2026-12-12) outside
    the package and import declarations, a backticked Kotlin name as its contents. Keywords are among them. None
    when the file uses more than MAX_REFERENCED_NAMES distinct names (a bounded scan: the caller then treats every
    name as used). Linear in the length of the source."""
    masked = mask_source(code, language) if masked is None else masked
    texts = [_DECLARATION_LINE[language].sub("", masked)]
    names = set()
    for text in texts:
        for match in _REFERENCED_NAME.finditer(text):
            names.add(match.group(1) if match.group(1) is not None else match.group(2))
            if len(names) > MAX_REFERENCED_NAMES:
                return None
    return sorted(names)


def jvm_functions(code: str, language: str, masked: Optional[str] = None) -> List[JvmFunction]:
    """The functions of a Java or Kotlin file in source order, each with the line of its name"""
    return jvm_symbols(code, language, masked).functions


# ---------- Java ----------

# The package declaration: package is a reserved word, so in masked code any occurrence of it is the declaration.
# The name may hold whitespace (dropped); it is limited to 500 characters and written in the form of
# c_family._JAVA_IMPORT, so a long run of whitespace after package is not split in every way
_JAVA_PACKAGE = re.compile(r"(?<![\w$.])package\s+((?:(?=\s[;.])|(?!\s))[\w.\s]{1,500}?(?:(?<!\s)|(?=;)))\s*;")
# A Java identifier, the operators that end a declarator name (=, but not ==) and the brackets of a declaration
_JAVA_DECLARATOR_TOKEN = re.compile(r"(?:[^\W\d]|\$)[\w$]*|==|[=,()\[\]{}<>]")
_JAVA_FIELD_WORDS = re.compile(r"(?:[^\W\d]|\$)[\w$-]*")


def _java_symbols(code: str, masked: str) -> JvmSymbols:
    walk = walk_c_family(code, "java", masked)
    newlines = newline_offsets(masked)

    def line(position: int) -> int:
        return line_at(newlines, max(position, 0))

    package = _JAVA_PACKAGE.search(masked)
    types = [JvmType(t.name, line(t.position), t.kind, t.depth == 0, t.annotations, t.modifiers) for t in walk.types]
    functions = [JvmFunction(f.name, line(f.position), False, f.kind == "constructor", f.annotations, False)
                 for f in walk.functions]
    constants = [JvmConstant(name, line(position)) for position, name in _java_constants(masked, walk.fields)]
    return JvmSymbols("".join(package.group(1).split()) if package else "",
                      [JvmImport(name, line(position)) for position, name in walk.imports], types, functions,
                      constants, [])


def _java_constants(masked: str, fields: List[Tuple[int, int, str]]) -> List[Tuple[int, str]]:
    """(offset, name) of each constant among the field statements of type bodies: a static final field, or any
    field of an interface or annotation type (static final by definition); a statement with parentheses before its
    first = is not a field declaration"""
    found: List[Tuple[int, str]] = []
    for start, end, owner_kind in fields:
        _, blanked = _java_annotations(masked[start:end])
        head = blanked.split("=", 1)[0]
        if "(" in head:
            continue
        words = set(_JAVA_FIELD_WORDS.findall(head))
        if owner_kind not in ("interface", "annotation") and not {"static", "final"} <= words:
            continue
        found.extend((start + offset, name) for offset, name in _declarator_names(blanked))
    return found


def _after_dot(text: str, position: int) -> bool:
    """Whether the last character before position, whitespace aside, is a dot"""
    position -= 1
    while position >= 0 and text[position].isspace():
        position -= 1
    return position >= 0 and text[position] == "."


def _declarator_names(statement: str) -> List[Tuple[int, str]]:
    """(offset, name) of the variables a field statement declares: int A = 1, B; declares A and B. A name is the
    last identifier before =, a comma or the end, outside brackets; before the first = of a declarator the angle
    brackets of a generic type count as brackets too (Map<String, Integer> M), after it they do not (they may be
    comparisons), except the explicit type arguments of a call (ImmutableMap.<String, Message>builder()), which open
    with .< and count as brackets with every angle bracket inside them. One pass over the statement."""
    names: List[Tuple[int, str]] = []
    depth = angles = explicit = 0
    initializer = False
    candidate: Optional[Tuple[int, str]] = None
    for token in _JAVA_DECLARATOR_TOKEN.finditer(statement):
        text = token.group()
        if text in "([{":
            depth += 1
        elif text in ")]}":
            depth = max(0, depth - 1)
        elif text == "<" and initializer and (explicit or _after_dot(statement, token.start())):
            explicit += 1
        elif text == ">" and explicit:
            explicit -= 1
        elif text == "<":
            angles += 0 if initializer else 1
        elif text == ">":
            angles = max(0, angles - (0 if initializer else 1))
        elif explicit:
            continue
        elif depth or angles or text == "==":
            continue
        elif text == "=":
            if not initializer and candidate:
                names.append(candidate)
            initializer, candidate = True, None
        elif text == ",":
            if not initializer and candidate:
                names.append(candidate)
            initializer, candidate = False, None
        elif not initializer:
            candidate = (token.start(), text)
    if not initializer and candidate:
        names.append(candidate)
    return names


# ---------- Kotlin ----------


def takes_part_in_duplicates(declared, language: str) -> bool:
    """Whether a top-level JvmType or JvmFunction takes part in duplicate detection: what other packages can see.
    A Kotlin declaration marked private (file-private) or internal (module-private) does not, nor does a Java type
    that is not public (package-private); a type alias re-exports a type and is no type of its own, and a type
    marked @Deprecated is usually the forwarding class a type left behind when it moved."""
    if not declared.top_level:
        return False
    if isinstance(declared, JvmType):
        if declared.kind == "typealias" or any(simple_name(a) == "Deprecated" for a in declared.annotations):
            return False
        if language == "java":
            return "public" in declared.modifiers
    return not {"private", "internal"} & set(declared.modifiers)


# ---------- generated files ----------

# The marker comments of generated files within the first GENERATED_HEADER_LINES lines: DO NOT EDIT in any case
# (protobuf: "Generated by the protocol buffer compiler. DO NOT EDIT!"), and Generated by followed by the name of the
# tool
GENERATED_HEADER_LINES = 20
_DO_NOT_EDIT = re.compile(r"do\s+not\s+edit", re.IGNORECASE)
_GENERATED_BY = re.compile(r"\bGenerated by\s+\S")


def is_generated_jvm(code: str, language: str) -> bool:
    """Whether a Java or Kotlin file is generated: a comment within its first 20 lines holds DO NOT EDIT (any case)
    or Generated by followed by the tool's name, or a top-level type carries an annotation named Generated
    (@Generated, @javax.annotation.Generated, @javax.annotation.processing.Generated). Text in string literals is no
    marker. Such a file is not written by hand, so naming, file length, function length and the test-file check do
    not apply to it (core.GENERATED_FILE_SKIPS)."""
    code = code or ""
    head = _head(code, GENERATED_HEADER_LINES)
    comments: List[Tuple[int, int]] = []
    mask_source(head, language, comments)
    # The comment offsets are those of the text the masking lexed (for Java, with its Unicode escapes translated)
    read = readers_text(head, language)
    for start, end in comments:
        text = read[start:end]
        if _DO_NOT_EDIT.search(text) or _GENERATED_BY.search(text):
            return True
    if "Generated" not in code:
        return False
    return any(declared.top_level and any(simple_name(a) == "Generated" for a in declared.annotations)
               for declared in jvm_symbols(code, language).types)
