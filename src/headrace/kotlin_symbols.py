"""
Kotlin symbols - the Kotlin half of the JVM-family recognizer (jvm_symbols), and the records both halves return

The records of jvm_symbols (JvmFunction, JvmType, JvmImport, JvmConstant, JvmProperty, JvmSymbols), which the Java
and the Kotlin recognizers both build, and the Kotlin recognizer itself: its declaration patterns, the modifiers and
annotations of a declaration, the @Suppress ranges, receiver types, and the file facade name of a Kotlin file
(@file:JvmName). Split out of jvm_symbols, which re-exports every name; it imports only source_masking from the
package.
"""
import re
from typing import Dict, List, NamedTuple, Optional, Tuple

from .source_masking import IMPORT_HEAD, _blank, _word, line_at, mask_source, newline_offsets


class JvmFunction(NamedTuple):
    """A function: name; line of the name; whether it is a Kotlin package-level function (always False in Java);
    whether it is a Java constructor; the annotations written before it, as written (Test, org.junit.Test); whether
    its Kotlin name is written in backticks; the warnings a Kotlin @Suppress names (FunctionName), before it or
    before a class, interface or object that holds it; the Kotlin modifiers written before fun (private, suspend); and the receiver type of a Kotlin extension function
    (receiver_name: generics, nullability, qualifiers and whitespace dropped; empty for any other function)"""
    name: str
    line: int
    top_level: bool
    constructor: bool
    annotations: Tuple[str, ...]
    backticked: bool
    suppressed: Tuple[str, ...] = ()
    modifiers: Tuple[str, ...] = ()
    receiver: str = ""


class JvmType(NamedTuple):
    """A type declaration: name; line of the name; kind (Java: class, interface, enum, record or annotation; Kotlin:
    class, interface, object or typealias); whether it is a top-level type; the annotations written before it; the
    modifiers written before its keyword (Java: public, final; Kotlin: private, internal, data); and whether its
    Kotlin name is written in backticks (the backticks dropped from name)"""
    name: str
    line: int
    kind: str
    top_level: bool
    annotations: Tuple[str, ...]
    modifiers: Tuple[str, ...] = ()
    backticked: bool = False


class JvmImport(NamedTuple):
    """An import: the name as written (static and aliases dropped, wildcards kept as a.b.*) and its line"""
    name: str
    line: int


class JvmConstant(NamedTuple):
    """A constant (a Java static final field or interface field, a Kotlin const val) and the line of its name"""
    name: str
    line: int


class JvmProperty(NamedTuple):
    """A Kotlin property declaration (val or var, const val included; an extension property by its name, without the
    receiver type): name, line of the name, and whether it is a package-level (top-level) property. Class members,
    constructor properties (class A(val x: Int)) and local variables are not top-level."""
    name: str
    line: int
    top_level: bool


class JvmSymbols(NamedTuple):
    """Everything the recognizer finds in one file, each list in source order; package is empty when the file
    declares none; properties are Kotlin's (none for Java); file_suppressed holds the warnings a Kotlin
    @file:Suppress names for the whole file"""
    package: str
    imports: List[JvmImport]
    types: List[JvmType]
    functions: List[JvmFunction]
    constants: List[JvmConstant]
    properties: List[JvmProperty]
    file_suppressed: Tuple[str, ...] = ()


# An import at the start of a line or after a semicolon (Kotlin allows import a.B; import c.D, and package p; import
# c.D, on one line); it ends at the line end or at the next semicolon. Its path: segments of word characters or
# backticked names (a.`-Name`.b), an optional .* wildcard. Its head word is the lexicon's (masking_lexicon.IMPORT_HEAD,
# which source_masking re-exports), which the masker reads too
_KOTLIN_IMPORT = re.compile(r"(?:^|(?<=;))[ \t]*" + re.escape(IMPORT_HEAD["kotlin"])
                            + r"[ \t]+((?:`[^`\n]+`|\w+)(?:\.(?:`[^`\n]+`|\w+))*(?:\.\*)?)"
                            r"[^\n;]*", re.MULTILINE)
# The header of a Kotlin file, where alone the language has imports (the grammar, kotlinFile and script:
# shebangLine? NL* fileAnnotation* packageHeader importList, then the first topLevelObject or statement; importList:
# importHeader*; importHeader: IMPORT identifier (DOT MULT | importAlias)? semi?; identifier: simpleIdentifier
# (NL* DOT simpleIdentifier)*; fileAnnotation: @file NL* : NL* ([ unescapedAnnotation+ ] | unescapedAnnotation)).
# Read on the masked text (comments blank, so a comment between imports is blank space). The header ends where a
# declaration begins (_KOTLIN_DECLARATION_HEAD: a modifier, a declaration keyword or an annotation of a declaration);
# a file annotation is read over with its brackets. Every other line is read on to its end or to a ;: the shebang
# line, the package header, an import header, an identifier or an alias continued on a later line, and also a line
# the reading cannot tell from them (a broken line, or a statement of a script, which the masked text cannot tell
# apart); a bracket of a file annotation that never closes reads on to the end of the text. So it never reads fewer
# imports than a line-start reading, and a line of a declaration's code is no import
_KOTLIN_HEADER_SPACE = re.compile(r"[\s;\ufeff]*")
_KOTLIN_HEADER_READ_ON = re.compile(r"[^\n;]+")
_KOTLIN_FILE_ANNOTATION = re.compile(r"@file\s*:\s*(?:`[^`\n]+`|\w+)?(?:\s*\.\s*(?:`[^`\n]+`|\w+))*")
# The brackets of a file annotation ([annotations], <type arguments>, (value arguments)): a pattern of each kind
_KOTLIN_HEADER_BRACKETS = {opening: re.compile("[" + re.escape(opening + closing) + "]")
                           for opening, closing in ("[]", "<>", "()")}


def kotlin_header_end(masked: str) -> int:
    """The offset where the header of a Kotlin file (masked text) ends: the start of its first declaration, or the
    end of the text (a line before it that begins no declaration is read on)"""
    position = 0
    while True:
        position = _KOTLIN_HEADER_SPACE.match(masked, position).end()
        if position == len(masked):
            return position
        annotation = _KOTLIN_FILE_ANNOTATION.match(masked, position)
        if not annotation and _KOTLIN_DECLARATION_HEAD.match(masked, position):
            return position
        position = (annotation or _KOTLIN_HEADER_READ_ON.match(masked, position)).end()
        while annotation and masked[position:position + 1].isspace():
            position += 1
        while annotation and masked[position:position + 1] in _KOTLIN_HEADER_BRACKETS:
            position = _closing_bracket(masked, position)
            while masked[position:position + 1].isspace():
                position += 1


def _closing_bracket(masked: str, start: int) -> int:
    """masked[start] opens [, < or (; the index just past the bracket of that kind that closes it, or the end of the
    text when none does (the header then reads on to the end)"""
    opening = masked[start]
    depth = 0
    for found in _KOTLIN_HEADER_BRACKETS[opening].finditer(masked, start):
        depth += 1 if found.group() == opening else -1
        if depth == 0:
            return found.end()
    return len(masked)


def kotlin_imports(masked: str) -> List["re.Match"]:
    """The imports of a Kotlin file (masked text), each a match of _KOTLIN_IMPORT (group 1 the name as written, the
    rest of the line its alias): the matches in the file's header alone (kotlin_header_end)"""
    end = kotlin_header_end(masked)
    return [m for m in _KOTLIN_IMPORT.finditer(masked) if m.start() < end]


# A backticked Kotlin name: masking keeps it as written, so before declarations are matched its contents are
# replaced by placeholders (fun `ignore non object Table`() declares no object), and names are read back from the
# source text at the same offsets
_KOTLIN_BACKTICKED = re.compile(r"`[^`\n]+`")
# A receiver type (String., Map<K, V>. etc.) does not start with a space: the preceding \s* has already consumed all the whitespace, and giving whitespace back to the receiver attempt
# can never succeed (any reachable . was already tried the first time by the original form); it would only make every split of a long run of spaces after fun try 200 characters of receiver
# Type parameters nest generics up to three levels (fun <T : Map<String, List<Int>>> T.deep()); a receiver is a
# type (String., Map<K, V>.), whose type arguments may hold a function type (Map<String, (Int) -> Unit>.call: a
# parenthesized group without nested parentheses and the arrow, each alternative starting with its own character, so
# matching stays linear), or a parenthesized function type ((() -> Unit).twice, ((Int) -> String)?.orEmpty)
_KOTLIN_RECEIVER_TYPE = r"(?:[\w<>?,* .]|\([^()\n]{0,200}\)|->){0,200}"
_KOTLIN_FUN = re.compile(_word("fun") + r"\b(?!\s+interface\b)\s*"
                         r"(?:<(?:[^<>]|<(?:[^<>]|<[^<>]{0,200}>){0,200}>){0,200}>\s*)?"
                         r"(?:(?P<function_receiver>\((?:[^()]|\((?:[^()]|\([^()]{0,200}\)){0,200}\)){0,200}\)\??)"
                         r"\s*\.\s*|(?P<receiver>(?! )" + _KOTLIN_RECEIVER_TYPE + r")\.)?(?P<name>[^\W\d]\w*|`[^`\n]+`)\s*\(")
# The keywords and modifiers a declaration name cannot be, so companion object followed by a declaration on the next
# line is an unnamed companion
_KOTLIN_KEYWORDS = ("fun|val|var|class|interface|object|typealias|constructor|init|companion|data|enum|sealed|"
                    "annotation|inner|value|open|abstract|final|override|private|protected|public|internal|inline|"
                    "suspend|operator|infix|tailrec|external|lateinit|const|expect|actual|when|if|else|return|is|in")
_KOTLIN_TYPE = re.compile(r"(?<![:\w])(?:(?P<companion>companion)\s+)?(?P<kind>class|interface|object)\b"
                          r"(?:\s*(?!(?:" + _KOTLIN_KEYWORDS + r")\b)(?P<name>[^\W\d]\w*|`[^`\n]+`))?")
_KOTLIN_CONST = re.compile(r"(?<![\w.])const\s+val\s+([^\W\d]\w*)")
# A type alias (typealias Name = ..., optionally with type parameters): a type of kind typealias, so an import of the
# alias names the file that declares it
_KOTLIN_TYPEALIAS = re.compile(r"typealias(?<![\w.$]typealias)\s+([^\W\d]\w*)")
# A property declaration: val or var, optional type parameters and receiver type (as in _KOTLIN_FUN), and the name.
# The keyword is written first and then checked with a fixed-width lookbehind (as in source_masking._word)
_KOTLIN_PROPERTY = re.compile(r"va[lr](?<![\w.$]va[lr])\b\s*(?:<(?:[^<>]|<[^<>]{0,200}>){0,200}>\s*)?"
                              r"(?:(?! )" + _KOTLIN_RECEIVER_TYPE + r"\.)?([^\W\d]\w*|`[^`\n]+`)")
_KOTLIN_PACKAGE = re.compile(r"(?<![\w.])package[ \t]+((?:`[^`\n]+`|[\w]+)(?:[ \t]*\.[ \t]*(?:`[^`\n]+`|\w+))*)")
# An annotation, with an optional use-site target (@file:JvmName, @get:Rule); a @ right after a name is a label
# reference (return@forEach, this@Outer), not an annotation
_KOTLIN_ANNOTATION = re.compile(r"(?<!\w)@(?:[^\W\d]\w*:)?([^\W\d][\w.]*)")
_KOTLIN_MODIFIERS = ("public|private|protected|internal|open|final|abstract|sealed|data|enum|annotation|inner|value|"
                     "inline|noinline|crossinline|suspend|tailrec|operator|infix|external|override|lateinit|const|"
                     "expect|actual|companion|vararg|reified")
# What begins a declaration, and so ends the header of a file (kotlin_header_end): a modifier, a declaration keyword,
# or an annotation (a file annotation is read before it is asked)
_KOTLIN_DECLARATION_HEAD = re.compile(r"(?:(?:" + _KOTLIN_MODIFIERS + r"|class|interface|fun|object|val|var|typealias)"
                                      r"(?!\w)|@)")
# After an annotation (and its arguments): whitespace and modifiers, then another annotation or the declaration it
# belongs to. One whitespace character or one whole modifier per repetition, so a failed match backtracks over each
# repetition once
_KOTLIN_AFTER_ANNOTATION = re.compile(r"(?:\s|(?:" + _KOTLIN_MODIFIERS + r")\b)*"
                                      r"(?:(?P<annotation>@)|(?P<keyword>fun|class|interface|object|val|var|"
                                      r"typealias|constructor)\b)")


def _named(text: str, m, group=1) -> str:
    """The text of a group of m, a match in the body with its backticked names blanked, read from text (the masked
    source, which keeps them as written)"""
    return text[m.start(group):m.end(group)]


def _kotlin_types(body: str, named: str) -> List[Tuple[int, str, int, str, bool]]:
    """The types of a Kotlin file, type aliases included, in source order: (offset of the keyword, name, offset of
    the name, kind, whether the name is backticked); a companion object without a name is named Companion"""
    types = []
    for m in _KOTLIN_TYPE.finditer(body):
        name = (_named(named, m, "name").strip("`") if m.group("name")
                else ("Companion" if m.group("companion") else None))
        if name:
            types.append((m.start("kind"), name, m.start("name") if m.group("name") else m.start("kind"),
                          m.group("kind"), (m.group("name") or "").startswith("`")))
    types += [(m.start(), m.group(1), m.start(1), "typealias", False) for m in _KOTLIN_TYPEALIAS.finditer(body)]
    types.sort()
    return types


def _kotlin_symbols(masked: str, code: str = "") -> JvmSymbols:
    imported = kotlin_imports(masked)
    imports = [(m.start(), m.group(1).replace("`", "")) for m in imported]
    # An import line is no declaration (import a.b.`class` and the like)
    named = _blank_spans(masked, imported)
    body = _KOTLIN_BACKTICKED.sub(lambda m: "`" + "_" * (len(m.group()) - 2) + "`", named)
    newlines = newline_offsets(masked)
    annotations = _kotlin_annotations(body)
    suppressed = _kotlin_suppressions(body, code) if code and "Suppress" in body else {}
    functions = list(_KOTLIN_FUN.finditer(body))
    types = _kotlin_types(body, named)
    properties = list(_KOTLIN_PROPERTY.finditer(body))
    depths = _depths(body, sorted([m.start() for m in functions] + [keyword for keyword, *_ in types]
                                  + [m.start() for m in properties]))
    package = _KOTLIN_PACKAGE.search(named)
    openings = {close: open_ for open_, close in _closing_parens(body).items()} if "@" in body else {}
    # A @Suppress on a class, interface or object covers every function in its body, nested types included
    enclosing = _enclosing_suppressions(body, [(keyword, position, suppressed[keyword])
                                               for keyword, _, position, kind, _ in types
                                               if kind != "typealias" and keyword in suppressed],
                                        [m.start() for m in functions]) if suppressed else {}
    return JvmSymbols(
        "".join(package.group(1).replace("`", "").split()) if package else "",
        [JvmImport(name, line_at(newlines, position)) for position, name in imports],
        [JvmType(name, line_at(newlines, position), kind, depths[keyword][0] == 0, annotations.get(keyword, ()),
                 _kotlin_modifiers(body, keyword, openings), backticked)
         for keyword, name, position, kind, backticked in types],
        [JvmFunction(_named(named, m, "name").strip("`"), line_at(newlines, m.start("name")),
                     depths[m.start()][0] == 0, False, annotations.get(m.start(), ()),
                     m.group("name").startswith("`"), suppressed.get(m.start(), ()) + enclosing.get(m.start(), ()),
                     _kotlin_modifiers(body, m.start(), openings),
                     receiver_name(m.group("function_receiver") or m.group("receiver") or ""))
         for m in functions],
        [JvmConstant(m.group(1), line_at(newlines, m.start(1))) for m in _KOTLIN_CONST.finditer(body)],
        # A property is top-level outside every brace and parenthesis (a constructor property is inside the
        # parentheses of its class header)
        [JvmProperty(_named(named, m).strip("`"), line_at(newlines, m.start(1)), depths[m.start()] == (0, 0))
         for m in properties],
        suppressed.get(-1, ()),
    )


# What ends a Kotlin type header before its body: the body's brace, a brace or semicolon of the enclosing code, or
# the keyword of the next declaration (constructor and annotations belong to the header: class A @Inject
# constructor(x: Int))
_KOTLIN_HEADER_STOP = re.compile(r"[{};(]|(?<![\w.$])(?:fun|val|var|class|interface|object|typealias|init)\b")


def _closing_braces(masked: str) -> Dict[int, int]:
    """For each { that is closed: the offset of its } (one pass with a stack)"""
    closing: Dict[int, int] = {}
    opened: List[int] = []
    for m in re.finditer(r"[{}]", masked):
        if m.group() == "{":
            opened.append(m.start())
        elif opened:
            closing[opened.pop()] = m.start()
    return closing


def _enclosing_suppressions(masked: str, suppressed_types: List[Tuple[int, int, Tuple[str, ...]]],
                            functions: List[int]) -> Dict[int, Tuple[str, ...]]:
    """The warnings the @Suppress annotations of the enclosing types name, by the offset of each function keyword
    (functions, ascending) that lies in the body of such a type. suppressed_types holds (keyword offset, name
    offset, names) of each class, interface or object that carries a @Suppress; its body is the brace that ends
    its header (the parentheses of the header skipped), and a header that ends anywhere else has no body. One pass
    over the functions with a stack of the open bodies."""
    parens = _closing_parens(masked)
    braces = _closing_braces(masked)
    bodies: List[Tuple[int, int, Tuple[str, ...]]] = []
    for _, position, names in suppressed_types:
        stop = _KOTLIN_HEADER_STOP.search(masked, position + 1)
        while stop is not None and stop.group() == "(" and stop.start() in parens:
            stop = _KOTLIN_HEADER_STOP.search(masked, parens[stop.start()] + 1)
        if stop is not None and stop.start() in braces:
            bodies.append((stop.start(), braces[stop.start()], names))
    bodies.sort()
    found: Dict[int, Tuple[str, ...]] = {}
    open_bodies: List[Tuple[int, Tuple[str, ...]]] = []  # (end, the names of this body and those around it)
    index = 0
    for function in functions:
        while index < len(bodies) and bodies[index][0] < function:
            start, end, names = bodies[index]
            while open_bodies and open_bodies[-1][0] < start:
                open_bodies.pop()
            open_bodies.append((end, (open_bodies[-1][1] if open_bodies else ()) + names))
            index += 1
        while open_bodies and open_bodies[-1][0] < function:
            open_bodies.pop()
        if open_bodies:
            found[function] = open_bodies[-1][1]
    return found


_KOTLIN_MODIFIER_WORDS = frozenset(_KOTLIN_MODIFIERS.split("|"))
_GENERIC_ARGUMENTS = re.compile(r"<[^<>]*>")


def _kotlin_modifiers(masked: str, keyword: int, openings: Optional[Dict[int, int]] = None) -> Tuple[str, ...]:
    """The modifiers written right before the declaration keyword at offset keyword (private, internal, data), in
    source order: read backwards word by word while each word is a modifier or an annotation (Kotlin lets them mix:
    private @JvmName("x") fun), which is skipped. openings maps the offset of each ) to that of its ( (computed once
    per file; without it an annotation with arguments ends the walk). Each modifier and annotation belongs to one
    declaration, so the whole file is read a bounded number of times: linear."""
    found: List[str] = []
    end = keyword
    while True:
        start = end
        while start > 0 and masked[start - 1].isspace():
            start -= 1
        annotation = _annotation_start(masked, start, openings or {})
        if annotation >= 0:
            end = annotation
            continue
        word_end = start
        while start > 0 and (masked[start - 1].isalnum() or masked[start - 1] == "_"):
            start -= 1
        word = masked[start:word_end]
        if word_end == end or word not in _KOTLIN_MODIFIER_WORDS or (start > 0 and masked[start - 1] in ".@:"):
            break
        found.append(word)
        end = start
    return tuple(reversed(found))


def _is_name_char(char: str) -> bool:
    return char.isalnum() or char == "_"


def _annotation_start(masked: str, end: int, openings: Dict[int, int]) -> int:
    """The offset of the @ of the annotation that ends at offset end (@Name, @a.b.Name or @target:Name, optionally
    followed directly by its argument list), or -1 when none does; a @ right after a name is a label, not an
    annotation (as in _KOTLIN_ANNOTATION)"""
    position = end
    if position > 0 and masked[position - 1] == ")":
        position = openings.get(position - 1, -1)
        if position < 0:
            return -1
    name_end = position
    while position > 0 and (_is_name_char(masked[position - 1]) or masked[position - 1] == "."):
        position -= 1
    if position == name_end:
        return -1
    if position > 0 and masked[position - 1] == ":":  # A use-site target (@get:JvmName)
        target = position - 1
        while target > 0 and _is_name_char(masked[target - 1]):
            target -= 1
        if target < position - 1:
            position = target
    if position > 0 and masked[position - 1] == "@" and not (position > 1 and _is_name_char(masked[position - 2])):
        return position - 1
    return -1


def receiver_name(receiver: str) -> str:
    """The receiver of a Kotlin extension function as duplicate detection compares it: its type arguments,
    nullability, package qualifiers and whitespace dropped (List<String>? and kotlin.collections.List<Int> are both
    List); a function type keeps its parameter and result types (() -> Unit is ()->Unit). Empty for none."""
    text = "".join(receiver.split())
    if not text:
        return ""
    if text.startswith("("):
        text = text.rstrip("?")
        return text[1:-1] if text.endswith(")") else text
    previous, text = None, text.replace("->", "")  # The arrow of a function type in the type arguments is no >
    while previous != text:  # Innermost type arguments first
        previous, text = text, _GENERIC_ARGUMENTS.sub("", text)
    return text.replace("?", "").rsplit(".", 1)[-1]


def _blank_spans(text: str, matches: List) -> str:
    """text with the text of these matches replaced by whitespace (newlines kept)"""
    out, last = [], 0
    for m in matches:
        out.append(text[last:m.start()])
        out.append(_blank(m.group()))
        last = m.end()
    out.append(text[last:])
    return "".join(out)


def _depths(masked: str, positions: List[int]) -> Dict[int, Tuple[int, int]]:
    """(brace depth, parenthesis depth) at each of the (ascending) positions: the braces and the parentheses opened
    before it and not yet closed. One pass over the brackets."""
    brackets = [(m.start(), m.group()) for m in re.finditer(r"[{}()]", masked)]
    depths: Dict[int, Tuple[int, int]] = {}
    braces = parens = index = 0
    for position in positions:
        while index < len(brackets) and brackets[index][0] < position:
            bracket = brackets[index][1]
            if bracket == "{":
                braces += 1
            elif bracket == "}":
                braces = max(0, braces - 1)
            elif bracket == "(":
                parens += 1
            else:
                parens = max(0, parens - 1)
            index += 1
        depths[position] = (braces, parens)
    return depths


def _closing_parens(masked: str) -> Dict[int, int]:
    """For each ( that is closed: the offset of its ) (one pass with a stack)"""
    closing: Dict[int, int] = {}
    opened: List[int] = []
    for m in re.finditer(r"[()]", masked):
        if m.group() == "(":
            opened.append(m.start())
        elif opened:
            closing[opened.pop()] = m.start()
    return closing


def _kotlin_annotations(masked: str) -> Dict[int, Tuple[str, ...]]:
    """The annotations written before each declaration, by the offset of its keyword (fun, class, interface,
    object, val, var, typealias, constructor): a run of annotations (each with its argument list) separated only by
    whitespace and modifiers, ending at that keyword; a run that ends anywhere else belongs to no declaration here.
    Each part of the text is read a bounded number of times: linear."""
    closing = _closing_parens(masked)
    found: Dict[int, Tuple[str, ...]] = {}
    run: List[str] = []
    resume = 0
    n = len(masked)
    for m in _KOTLIN_ANNOTATION.finditer(masked):
        if m.start() < resume:
            continue  # Inside the arguments of an earlier annotation
        run.append(m.group(1).rstrip("."))
        end = m.end()
        if masked.startswith("(", end):  # The argument list follows the name directly
            end = closing.get(end, n - 1) + 1
        resume = end
        following = _KOTLIN_AFTER_ANNOTATION.match(masked, end)
        if following is None:
            run = []
        elif following.group("keyword"):
            found[following.start("keyword")] = tuple(run)
            run = []
    return found


# @Suppress (or @kotlin.Suppress, or @file:Suppress for the whole file) and its argument list
_KOTLIN_SUPPRESS = re.compile(r"(?<!\w)@(?P<file>file\s*:\s*)?(?:kotlin\s*\.\s*)?Suppress\s*\(")
# A string argument (the masked source keeps the quotes; the text is read from the source)
_KOTLIN_STRING_ARGUMENT = re.compile(r'"([^"\n]*)"')


def _kotlin_suppressions(masked: str, code: str) -> Dict[int, Tuple[str, ...]]:
    """The warning names each Kotlin @Suppress("...") names, by the offset of the keyword of the declaration it
    belongs to (as _kotlin_annotations finds it), and under -1 those of @file:Suppress. Only whole string arguments
    count, read from the source at the offsets the masked source keeps (so a name in a comment or in another string
    is none); an argument made of several strings ("Function" + "Name") names its parts."""
    closing = _closing_parens(masked)
    found: Dict[int, List[str]] = {}  # Lists, made tuples at the end: one tuple grown by + is quadratic (AZL-55)
    keywords: Dict[int, Optional[int]] = {}
    for m in _KOTLIN_SUPPRESS.finditer(masked):
        end = closing.get(m.end() - 1)
        if end is None:
            continue
        names = [code[s.start(1):s.end(1)] for s in _KOTLIN_STRING_ARGUMENT.finditer(masked, m.end(), end)]
        if m.group("file"):
            found.setdefault(-1, []).extend(names)
            continue
        keyword = _run_keyword(masked, end + 1, closing, keywords)
        if keyword is not None:
            found.setdefault(keyword, []).extend(names)
    return {offset: tuple(names) for offset, names in found.items()}


def _run_keyword(masked: str, position: int, closing: Dict[int, int], keywords: Dict[int, Optional[int]]
                 ) -> Optional[int]:
    """The offset of the declaration keyword that the run of annotations going on at position (after an
    annotation and its arguments) ends at; None when the run ends anywhere else. keywords remembers the answer for
    each annotation the run passes, so every annotation of a file is walked over once: linear."""
    visited: List[int] = []
    keyword: Optional[int] = None
    while True:
        following = _KOTLIN_AFTER_ANNOTATION.match(masked, position)
        if following is None:
            break
        if following.group("keyword"):
            keyword = following.start("keyword")
            break
        start = following.start("annotation")
        if start in keywords:
            keyword = keywords[start]
            break
        visited.append(start)
        annotation = _KOTLIN_ANNOTATION.match(masked, start)
        if annotation is None:
            break
        position = annotation.end()
        if masked.startswith("(", position):
            position = closing.get(position, len(masked) - 1) + 1
    for start in visited:
        keywords[start] = keyword
    return keyword


# @file:JvmName("Name") (whitespace may surround the colon, the annotation may be written kotlin.jvm.JvmName and its
# argument as name = "..."); matched on the masked source, so the quotes are kept and the name is read from the
# source at the offsets of the blanked string contents
_KOTLIN_FILE_JVM_NAME = re.compile(r'@file\s*:\s*(?:kotlin\s*\.\s*jvm\s*\.\s*)?JvmName\s*\(\s*'
                                   r'(?:name\s*=\s*)?"([^"\n]{1,500})"\s*\)')


def kotlin_jvm_name(code: str, masked: Optional[str] = None) -> str:
    """The class name @file:JvmName("...") gives the top-level functions and properties of a Kotlin file; empty when
    the file carries no such annotation. Pass masked (mask_source(code, "kotlin")) to reuse one masking."""
    masked = mask_source(code, "kotlin") if masked is None else masked
    found = _KOTLIN_FILE_JVM_NAME.search(masked)
    return code[found.start(1):found.end(1)] if found else ""


def kotlin_file_facade(path: str, jvm_name: str = "") -> str:
    """The class Kotlin compiles the top-level functions and properties of a file (its POSIX path or name) into (the
    file facade, through which Java code imports them): the name @file:JvmName gives (jvm_name), otherwise the file
    name without its .kt extension, with each character that is not a letter or digit replaced by _ and the first
    one upper-cased, followed by Kt (Strings.kt: StringsKt; string-utils.kt: String_utilsKt)"""
    if jvm_name:
        return jvm_name
    stem = path.rsplit("/", 1)[-1]
    stem = stem[:-3] if stem.lower().endswith(".kt") else stem
    stem = "".join(char if char.isalnum() else "_" for char in stem) or "_"
    return stem[0].upper() + stem[1:] + "Kt"
