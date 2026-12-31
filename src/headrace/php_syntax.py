"""
PHP syntax helpers - the records of the PHP recognizer and the readers of one statement's text

The records the recognizer returns (PhpFunction, PhpType, PhpConstant, PhpImport, PhpNamespace, PhpSymbols), the
reader of use statements (use_imports, groups expanded), and the readers that php_walk applies to the masked text:
token skipping, matching brackets, unbraced else branches, top-level splitting, attribute names, string literals,
include paths, and the naming and test suppressions of doc comments. Split out of php_symbols, which re-exports
every name; it imports only source_masking from the package.
"""
import bisect
import posixpath
import re
from typing import Dict, Iterable, List, NamedTuple, Optional, Tuple

from .source_masking import _split_top_level, line_at
from .source_masking import _matching_bracket, _skip_to  # noqa: F401  (re-exported: read by php_walk and php_symbols)

_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def php_lower(text: str) -> str:
    """text as PHP compares names and keywords: its ASCII letters lower-cased and every other character kept, at the
    same offsets (the one comparison of PHP names, queue row PHP-LOWER: str.lower() maps the Kelvin sign to k and
    every non-ASCII capital to its small letter, names that PHP keeps apart)"""
    return text.lower() if text.isascii() else text.translate(_ASCII_LOWER)


class PhpFunction(NamedTuple):
    """A named function: name; line of its name; container: where it is declared ("" for a free function at
    namespace level, if blocks included; class, interface, trait or enum for a method of that kind of type,
    anonymous for a method of an anonymous class, function for a named function inside another function or a
    closure) and owner (the name of the type, empty for an anonymous class; the name of the enclosing named
    function); namespace: the namespace it is declared in (empty for the global namespace); modifiers: abstract,
    final, static and the visibility, as written before function; attributes: the attributes written on it, each as
    written inside #[...]; guarded: a free function inside if (!function_exists('its name')), in the forms
    takes_part_in_duplicates names; test: a method marked
    as a test (#[Test], a @test docblock directly above it, or a name starting with test); allowed: a phpcs
    suppression covers it (see the module docstring)"""
    name: str
    line: int
    container: str
    owner: str
    namespace: str
    modifiers: Tuple[str, ...]
    attributes: Tuple[str, ...]
    guarded: bool
    test: bool
    allowed: bool

    @property
    def top_level(self) -> bool:
        """A free function (not a method, not inside another function)"""
        return self.container == ""

    @property
    def has_body(self) -> bool:
        """Whether the function has a body: every function but an interface method and an abstract method, which
        end in ; (the function length check measures only functions with a body)"""
        return self.container != "interface" and "abstract" not in self.modifiers


class PhpType(NamedTuple):
    """A class-like type: name; line of its name; kind (class, interface, trait or enum); modifiers (abstract,
    final, readonly); container ("" at namespace level, function inside a function body); owner (the enclosing
    function's name); namespace; attributes; allowed"""
    name: str
    line: int
    kind: str
    modifiers: Tuple[str, ...]
    container: str
    owner: str
    namespace: str
    attributes: Tuple[str, ...]
    allowed: bool


class PhpConstant(NamedTuple):
    """A constant, or an enum case: name (for define, the last segment of the literal name); line of its name; kind
    (const, define, or case for an enum case, which is no constant and has a naming key of its own); container ("" for a namespace-level const and define, class, interface, trait, enum or anonymous for a
    class constant) and owner (the type's name); namespace (for define, the namespace part of the literal name,
    since define ignores the file's namespace); modifiers (final and the visibility); allowed"""
    name: str
    line: int
    kind: str
    container: str
    owner: str
    namespace: str
    modifiers: Tuple[str, ...]
    allowed: bool


class PhpImport(NamedTuple):
    """An import: path as the scan entry records it (A\\B\\C for a class import, function:A\\b and const:A\\B for a use
    function and a use const import, ./x.php or ../x.php for an include); name (the qualified name without the kind
    prefix and the leading \\; the include path as recorded); kind (class, function, const or include); line of
    the statement; namespace: the namespace the statement is in; alias: the name of use A\\B as C (None without one)"""
    path: str
    name: str
    kind: str
    line: int
    namespace: str
    alias: Optional[str] = None


class PhpNamespace(NamedTuple):
    """A namespace declaration: name (empty for the global namespace { } block), line of namespace, braced (a
    namespace X { } block) or not (namespace X;)"""
    name: str
    line: int
    braced: bool


class PhpSymbols(NamedTuple):
    """Everything the recognizer finds in one file, each list in source order; namespace is the file's namespace (the
    first namespace declared, empty when there is none); imports hold the use imports and the includes together;
    file_allowed is True under phpcs:ignoreFile; cuts: the records of the use statements longer than the limit of a
    statement, which record nothing (budgets.TABLE, "php statements"; result_notes.Cut, the file left to its caller),
    which the scan entry keeps (FileInfo.cuts; line K16 Qt, C10-1)"""
    namespace: str
    namespaces: List[PhpNamespace]
    functions: List[PhpFunction]
    types: List[PhpType]
    constants: List[PhpConstant]
    imports: List[PhpImport]
    file_allowed: bool
    cuts: tuple = ()  # of result_notes.Cut (budgets makes them: php_walk), not imported here


_PHP_USE = re.compile(r"(?<!\w)(?ai:use)\s+(?!\()")


def _php_use_paths(statement: str) -> List[str]:
    """The paths of a use statement (the text after use, up to its ;) as the entries record them: see
    use_imports"""
    return [path for path, _, _, _ in use_imports(statement)]


_USE_TOKEN = re.compile(r"[\w\\]+|[{},]")
_KIND_WORDS = ("function", "const")


def use_imports(statement: str) -> List[Tuple[str, str, str, Optional[str]]]:
    """Expand the text of a use statement (after use, up to its ;) in one pass: (path, name, kind, alias) for each
    imported name, groups expanded (A\\{B, C as D} -> A\\B, A\\C with alias D), the leading \\ dropped, the kind
    (class, function or const; a group item may name its own kind) kept, and the path prefixed with function: or
    const: for those kinds"""
    tokens = _USE_TOKEN.findall(statement)
    found: List[Tuple[str, str, str, Optional[str]]] = []
    kind = "class"
    index = 0
    if len(tokens) > 1 and php_lower(tokens[0]) in _KIND_WORDS and tokens[1] not in ("{", "}", ","):
        kind = php_lower(tokens[0])
        index = 1
    prefix = ""
    in_group = False
    item_kind = kind
    name = ""
    alias: Optional[str] = None
    expect_alias = False

    def emit() -> None:
        nonlocal name, alias, item_kind
        item = name.strip("\\")
        if item:
            full = f"{prefix}\\{item}" if in_group and prefix else item
            found.append((full if item_kind == "class" else f"{item_kind}:{full}", full, item_kind, alias))
        name, alias, item_kind = "", None, kind

    for token in tokens[index:]:
        if token == "{":
            if in_group:
                return []  # Groups do not nest
            prefix, name, in_group = name.strip("\\"), "", True
        elif token == "}":
            emit()
            in_group, prefix = False, ""
        elif token == ",":
            emit()
        elif expect_alias:
            alias, expect_alias = token, False
        elif php_lower(token) == "as" and name:
            expect_alias = True
        elif in_group and not name and php_lower(token) in _KIND_WORDS:
            item_kind = php_lower(token)
        else:
            name = token
    emit()
    return found


# The attribute that marks a PHPUnit test (by its last name segment: Test, PHPUnit\Framework\Attributes\Test)
_TEST_ATTRIBUTE = "Test"
_ATTRIBUTE_NAME = re.compile(r"\s*\\?([\w\\]+)")
# The suppression markers in comments
_SUPPRESSION = re.compile(r"phpcs:(ignoreFile|ignore|disable|enable)\b|@codingStandardsIgnore(File|Line|Start|End)\b")
_TEST_DOC = re.compile(r"@test(?![\w-])")


def _closing_brackets(masked: str, pair: str = "()") -> Dict[int, int]:
    """{offset of an opening bracket of pair in the masked text: the index just past the bracket that closes it} for
    every one that is closed (an unclosed one is left out), in one pass over the text"""
    closing: Dict[int, int] = {}
    open_at: List[int] = []
    for found in re.finditer("[" + re.escape(pair) + "]", masked):
        if found.group() == pair[0]:
            open_at.append(found.start())
        elif open_at:
            closing[open_at.pop()] = found.end()
    return closing


def _closing_parentheses(masked: str) -> Dict[int, int]:
    """{offset of a ( in the masked text: the index just past the ) that closes it} for every ( that is closed, in one
    pass over the text"""
    return _closing_brackets(masked, "()")


def _after_unbraced_else(masked: str, k: int) -> bool:
    """Whether the word else stands just before offset k, with only whitespace between (else if), and is no braced
    else: an else right after a } belongs to a braced if, and the if after it opens a statement of its own (an
    alternative-syntax if (...): there is closed by its own endif), while else if inside an alternative-syntax chain
    opens no if of its own"""
    j = k
    while j > 0 and masked[j - 1].isspace():
        j -= 1
    if j == k or php_lower(masked[max(0, j - 4):j]) != "else":
        return False
    if not (j == 4 or not (masked[j - 5].isalnum() or masked[j - 5] in "_$\\")):
        return False
    j -= 4
    while j > 0 and masked[j - 1].isspace():
        j -= 1
    return j == 0 or masked[j - 1] != "}"


def _attribute_names(text: str, masked: str) -> List[str]:
    """The attributes of one #[...] group (text: the source inside the brackets, masked: the same span masked), each
    as written, stripped"""
    return [text[offset:offset + len(part)].strip() for offset, part in _split_top_level(masked) if part.strip()]


def _is_test_attribute(text: str) -> bool:
    found = _ATTRIBUTE_NAME.match(text)
    return bool(found) and found.group(1).rsplit("\\", 1)[-1] == _TEST_ATTRIBUTE


def _literal(text: str) -> str:
    """The value of a PHP string literal's content for a name: an escaped backslash read as one"""
    return text.replace("\\\\", "\\")


_SINGLE_QUOTED_ESCAPE = re.compile(r"\\([\\'])")
# An absolute Windows path: a drive letter and a separator (c:\ or c:/), or a UNC share (two backslashes)
_WINDOWS_ABSOLUTE = re.compile(r"[A-Za-z]:[\\/]|\\\\")


def _string_value(content: str, quote: str) -> str:
    """The value of a string literal's content for a path: a single-quoted literal reads \\\\ and \\' as one
    character each, as PHP does, a double-quoted one an escaped backslash as one"""
    return _SINGLE_QUOTED_ESCAPE.sub(r"\1", content) if quote == "'" else _literal(content)


def _include_path(literal: str, levels: int, from_directory: bool) -> Optional[str]:
    """The path an include names, relative to the including file (./x.php, ../x.php), or None when it names no
    relative path: literal is the string's value, levels the directories above the file's own directory the path
    starts from, from_directory whether the literal is appended to a directory (__DIR__ . '/x.php'). A \\ separator
    is read as /, and an absolute path (/x, C:\\x, \\\\server\\share) names none"""
    if "://" in literal or not literal or _WINDOWS_ABSOLUTE.match(literal):
        return None
    literal = literal.replace("\\", "/")
    if from_directory:
        if not literal.startswith("/"):
            return None  # __DIR__ . 'x.php' names a file beside the directory, not inside it
        literal = literal[1:]
    elif literal.startswith("/"):
        return None
    joined = posixpath.normpath("/".join([".."] * levels + [literal]))
    if joined in (".", "..") or joined.startswith("/"):
        return None
    return joined if joined.startswith("../") else "./" + joined


class _Suppressions:
    """The phpcs suppressions of a file, read from its comments: the lines with an ignore marker (as PHP_CodeSniffer
    reads them, a marker in a comment on a line of its own covers that line and the next, a marker in a comment
    after code covers its own line only), the disabled ranges of lines, and whether the whole file is ignored"""

    def __init__(self, code: str, comments: Iterable[Tuple[int, int]], newlines: list):
        self.lines = set()  # The lines an ignore marker covers
        own_line: Dict[int, bool] = {}  # Comment start -> whether only whitespace comes before it on its line
        self.starts: List[int] = []
        self.ends: List[int] = []
        self.file = False
        self.test_lines = set()
        disabled_from: Optional[int] = None
        for start, end in comments:
            for found in _SUPPRESSION.finditer(code, start, end):
                marker = found.group(1) or found.group(2)
                line = line_at(newlines, found.start())
                if marker in ("ignoreFile", "File"):
                    self.file = True
                elif marker in ("ignore", "Line"):
                    if start not in own_line:
                        first = line_at(newlines, start)
                        line_start = newlines[first - 2] + 1 if first > 1 else 0
                        j = start  # Walked back over the whitespace before the comment only: linear overall
                        while j > line_start and code[j - 1].isspace():
                            j -= 1
                        own_line[start] = j == line_start
                    self.lines.add(line)
                    if own_line[start]:
                        self.lines.add(line + 1)
                elif marker in ("disable", "Start"):
                    if disabled_from is None:
                        disabled_from = line
                elif disabled_from is not None:
                    self.starts.append(disabled_from)
                    self.ends.append(line)
                    disabled_from = None
            if _TEST_DOC.search(code, start, end):
                self.test_lines.add(line_at(newlines, max(start, end - 1)))
        if disabled_from is not None:
            self.starts.append(disabled_from)
            self.ends.append(len(newlines) + 1)

    def allows(self, line: int) -> bool:
        """Whether a suppression covers an item whose name is on line"""
        if self.file or line in self.lines:
            return True
        index = bisect.bisect_right(self.starts, line) - 1
        return index >= 0 and self.ends[index] >= line
