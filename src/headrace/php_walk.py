"""
PHP walk - the statement walker of the PHP recognizer (php_symbols)

The walk over the masked source, statement by statement, with a stack of the blocks it is in (see php_symbols for
what it records): the class _Walk, whose driver reads the punctuation and hands each keyword to its reader
(_READERS), with its patterns: declaration heads, define() constants, class guards, closures and anonymous
classes, includes, and the patterns the scanner used before php_symbols existed. Split out of php_symbols, which
re-exports every name; it imports only source_masking, php_syntax and php_guards (the function_exists guards, whose
patterns it re-exports), and budgets (the weight of the namespaces it records, the limit of a statement and the
record of its cut).
"""
import re
from typing import Dict, List, Optional, Tuple

from .budgets import NameWeight, Where, limit, over_budget_cut
from .source_masking import line_at, mask_source, newline_offsets
from .php_syntax import (PhpConstant, PhpFunction, PhpImport, PhpNamespace, PhpSymbols, PhpType, _Suppressions,
                         _attribute_names, _closing_brackets, _include_path, _is_test_attribute, _literal,
                         _matching_bracket, _skip_to, _split_top_level, _string_value, php_lower, use_imports)
from .php_guards import (  # noqa: F401  (re-exported: moved to php_guards)
    _ALTERNATIVE_COLON, _GUARD, _GUARD_CONJUNCT, _IF_CONDITION, _Guards)

# The optional & and the whitespace after it form one group: written as \s+&?\s*, when function is followed by a long
# run of whitespace that is not a function name, every way of splitting the whitespace between the two quantifiers
# would be tried (quadratic complexity). The same goes for the opening and closing parentheses in _PHP_INCLUDE
_PHP_FUNCTION = re.compile(r"(?<!\w)(?ai:function)\s+(?:&\s*)?([A-Za-z_]\w*)\s*\(")
_PHP_TYPE = re.compile(r"(?<![\w$:>\\-])(?ai:class|interface|trait)\s+(?!(?ai:extends|implements)\b)([A-Za-z_]\w*)"
                       r"|(?<![\w$:>\\-])(?ai:enum)\s+([A-Za-z_]\w*)(?=\s*(?::|\{|(?ai:implements)\b))")
_PHP_INCLUDE = re.compile(r"\b(?ai:(?:require|include)(?:_once)?)\b\s*(?:(\()\s*)?"
                          r"('[^'\n]*'|\"[^\"\n]*\")\s*(?(1)\)\s*)(?:;|$)", re.MULTILINE)
# An include of a path built from the file's directory: __DIR__ . '/x.php', dirname(__FILE__) . '/x.php',
# dirname(__DIR__, 2) . '/x.php' (the parentheses after the keyword optional, as in _PHP_INCLUDE)
_PHP_INCLUDE_DIR = re.compile(r"(?ai:(?:require|include)(?:_once)?)\s*(?:(\()\s*)?"
                              r"(?:((?ai:__DIR__))|(?ai:dirname)\s*\(\s*((?ai:__DIR__|__FILE__))"
                              r"\s*(?:,\s*(\d{1,2})\s*)?\))"
                              r"\s*\.\s*('[^'\n]*'|\"[^\"\n]*\")\s*(?(1)\)\s*)(?:;|$)", re.MULTILINE)
# The tokens the walk stops at: braces and semicolons, attributes, and the keywords that start an item (not after
# -> or ::, not next to a name character or a \). PHP reads keywords in any ASCII case: the walk searches the text
# with its ASCII letters lower-cased (php_syntax.php_lower, the same offsets), so the literal keywords keep the search
# fast
_WALK = re.compile(r"[{};]|#\[|(?<![\w$\\])(?<!->)(?<!::)"
                   r"(?:namespace|use|function|class|interface|trait|enum|const|case|define|require_once|require|"
                   r"include_once|include|new|if|endif)(?![\w\\])")
# A keyword after -> or :: with whitespace between (up to _MEMBER_GAP characters), or one whose keyword form takes no
# ( before a (, is a name
_MEMBER_GAP = 64
_NAME_BEFORE_PARENTHESIS = frozenset({"class", "interface", "trait", "enum", "const", "endif"})
_OPEN_PARENTHESIS = re.compile(r"\s*\(")
_NEW_NAME = re.compile(r"\s+\\?[A-Za-z_][\w\\]*")  # The class name after new
_NAMESPACE = re.compile(r"(?ai:namespace)(?:\s+\\?([A-Za-z_][\w\\]*))?\s*([;{])")
_CLOSURE = re.compile(r"(?ai:function)\s*(?:&\s*)?\(")
_NEW_CLASS = re.compile(r"(?ai:new)\s+(?:(?ai:readonly)\s+)?(?ai:class)\b")
_DEFINE = re.compile(r"(?ai:define)\s*\(\s*(['\"])")
_DEFINED_NAME = re.compile(r"\\?[A-Za-z_][\w\\]*")
_AFTER_DEFINED_NAME = re.compile(r"\s*,")  # The literal is the whole first argument
# The name at the end of a declaration part, found from the start of its run of word characters (those before the
# first letter or _ passed over), so that a long run is not read again from each of its characters
_CONSTANT_NAME = re.compile(r"(?<!\w)(?:(?![A-Za-z_])\w)*([A-Za-z_]\w*)\s*$")
# The name of an enum case: case Name; or case Name = value; (a backed enum)
_CASE_NAME = re.compile(r"\s+([A-Za-z_]\w*)\s*(?:=|$)")
_AFTER_KEYWORD = re.compile(r"\s*:(?!:)")
_GUARD_FORMS = ("use", "const", "namespace", "if", "endif")
_FUNCTION_MODIFIERS = frozenset({"abstract", "final", "static", "public", "protected", "private"})
_TYPE_MODIFIERS = frozenset({"abstract", "final", "readonly"})
_CONSTANT_MODIFIERS = frozenset({"final", "public", "protected", "private"})
_TYPE_KINDS = ("class", "interface", "trait", "enum")
# A use statement longer than this, or one that never ends with a ;, records nothing (as the scanner's other
# statement readers do): the number of the row "php statements" of the one table (budgets.TABLE), asked once here, so
# that it has one home; a statement longer than it is a cut of the file's own content, recorded and said (use_item)
_STATEMENT_LIMIT = limit("php statements")
# What a statement longer than the limit leaves out, as the reader says it (the consequence of its cut)
_NOTHING_RECORDED = "it records no import"
_MARKER_HINT = re.compile(r"phpcs:|@codingStandardsIgnore|@test")


class _Frame:
    """One open block: kind (file, namespace, class for the body of a class-like type, function for a function or
    closure body, block for any other brace), level (namespace, class or function: what an item declared in it is),
    container and owner for its items, the namespace to restore when a namespace block closes, and the name of the
    function_exists guard this block adds (None for any other block). Each frame holds only its own guard; the walk
    counts the active guard names as frames are pushed and popped, so deep guards cost constant memory and time per
    block"""
    __slots__ = ("kind", "level", "container", "owner", "restore", "guard")

    def __init__(self, kind: str, level: str, container: str, owner: str, guard: Optional[str] = None,
                 restore: str = ""):
        self.kind, self.level, self.container, self.owner = kind, level, container, owner
        self.guard, self.restore = guard, restore


def _modifiers(masked: str, statement: int, k: int, allowed: frozenset) -> Tuple[str, ...]:
    """The words between the start of the statement and the keyword at k, when all of them are modifiers"""
    words = php_lower(masked[statement:k]).split()
    return tuple(words) if all(word in allowed for word in words) else ()


def _is_name(masked: str, k: int, end: int, token: str) -> bool:
    """Whether the keyword token at k..end is a name: a member after -> or :: (whitespace between), or a call of
    a name whose keyword form takes no ("""
    return ((masked[k - 1:k].isspace() and masked[max(0, k - _MEMBER_GAP):k].rstrip().endswith(("->", "::")))
            or (token in _NAME_BEFORE_PARENTHESIS and _OPEN_PARENTHESIS.match(masked, end) is not None))


def _included_path(code: str, masked: str, k: int) -> Optional[str]:
    """The path of the require or include at k when it is a literal, or a literal joined to the file's directory
    (__DIR__ . '/x.php', dirname(__FILE__) . '/x.php', dirname(__DIR__, 2) . '/x.php'); None for any other form"""
    literal_form = _PHP_INCLUDE.match(masked, k)
    if literal_form is not None:
        quoted = literal_form.group(2)
        literal = code[literal_form.start(2) + 1:literal_form.end(2) - 1]
        if not (quoted.startswith('"') and "$" in literal):
            return _include_path(_string_value(literal, quoted[0]), 0, False)
        return None
    directory_form = _PHP_INCLUDE_DIR.match(masked, k)
    if directory_form is None:
        return None
    quoted = directory_form.group(5)
    literal = code[directory_form.start(5) + 1:directory_form.end(5) - 1]
    levels = int(directory_form.group(4) or 1)
    if directory_form.group(2):  # __DIR__
        above = 0
    elif php_lower(directory_form.group(3)) == "__dir__":  # dirname(__DIR__, n)
        above = levels
    else:  # dirname(__FILE__, n)
        above = levels - 1
    if not (quoted.startswith('"') and "$" in literal) and above >= 0:
        return _include_path(_string_value(literal, quoted[0]), above, True)
    return None


class _Walk:
    """One walk over the masked source of a PHP file, token by token (see php_symbols for what it records): pos,
    where the search for the next token starts; statement, where the current statement starts (after the last ;, {,
    } or attribute); the attributes written before it and where the first of them starts (-1 without one); the
    stack of the open blocks; the namespace in effect; the function_exists guards; and the records found. A reader
    of a token records what the token declares and says where the walk goes on"""
    __slots__ = ("code", "masked", "n", "newlines", "suppressions", "namespaces", "functions", "types", "constants",
                 "imports", "stack", "guards", "square", "namespace", "pos", "statement", "attributes",
                 "attributes_start", "weight", "cuts")

    def __init__(self, code: str, masked: str, comments: List[Tuple[int, int]]):
        self.code, self.masked, self.n = code, masked, len(masked)
        self.newlines = newline_offsets(masked)
        self.suppressions = _Suppressions(code, comments, self.newlines)
        self.namespaces: List[PhpNamespace] = []
        self.functions: List[PhpFunction] = []
        self.types: List[PhpType] = []
        self.constants: List[PhpConstant] = []
        self.imports: List[PhpImport] = []
        self.stack: List[_Frame] = [_Frame("file", "namespace", "", "")]
        self.guards = _Guards()
        # The closing square brackets, found once when the first #[ needs them
        self.square: Optional[Dict[int, int]] = None
        self.namespace = ""
        self.pos = self.statement = 0
        self.attributes: List[str] = []
        self.attributes_start = -1
        # The weight of the namespaces the file declares (budgets.NameWeight: a name too heavy to walk is code too
        # complex; repair line R-E, 16-4)
        self.weight = NameWeight(Where("a namespace declaration", "the namespace declarations"))
        # the records of the use statements longer than the limit of a statement (budgets.TABLE), the file left out
        self.cuts: list = []

    def run(self) -> None:
        """Token by token: a ; ends a statement, a { that no header opened and a } open and close a block, an if or
        endif opens or closes a guard, and the reader of any other keyword records what it declares; each says where
        the walk goes on"""
        masked, n, stack, guards = self.masked, self.n, self.stack, self.guards
        lowered = php_lower(masked)
        while self.pos < n:
            found = _WALK.search(lowered, self.pos)
            if found is None:
                break
            k, token = found.start(), found.group()
            if token[0].isalpha() and _is_name(masked, k, found.end(), token):
                self.pos = found.end()
            elif token == ";":
                self.boundary(k + 1)
            elif token == "{":
                frame = stack[-1]
                stack.append(_Frame("block", frame.level, frame.container, frame.owner,
                                    guards.hold_brace() if guards.brace[0] == k else None))
                self.boundary(k + 1)
            elif token == "}":
                if len(stack) > 1:
                    closed = stack.pop()
                    if closed.guard is not None or guards.alternative:
                        guards.block_closed(closed.guard, len(stack))
                    if closed.kind == "namespace":
                        self.namespace = closed.restore
                self.boundary(k + 1)
            elif token in _GUARD_FORMS and _AFTER_KEYWORD.match(masked, found.end()):
                self.pos = found.end()  # A named argument (use: ...)
            elif token == "if":
                guards.read_if(self.code, masked, k, self.namespace, len(stack))
                self.pos = found.end()
            elif token == "endif":
                guards.endif(len(stack))
                self.pos = found.end()
            else:
                _READERS[token](self, k, found)

    # --- statements and blocks ---

    def boundary(self, at: int) -> None:
        """A statement ends: the next one starts at at, without attributes"""
        self.pos = self.statement = at
        self.attributes, self.attributes_start = [], -1

    def push_after_header(self, k: int, frame: _Frame) -> None:
        """The header of a function or type ends at k: push its body's frame at a {, or end the statement at a ;"""
        end, ch = _skip_to(self.masked, k, "{;", False)
        if ch == "{":
            self.stack.append(frame)
            self.boundary(end + 1)
        elif ch == ";":
            self.boundary(end + 1)
        else:
            self.boundary(end)

    def attribute(self, k: int, found) -> None:
        if self.square is None:
            self.square = _closing_brackets(self.masked, "[]")
        end = self.square.get(k + 1)
        if end is None:  # Never closed: no attribute, and the walk goes on after the #[
            self.pos = k + 2
            return
        if self.attributes_start < 0:
            self.attributes_start = k
        inside = slice(k + 2, max(k + 2, end - 1))
        self.attributes.extend(_attribute_names(self.code[inside], self.masked[inside]))
        self.pos = self.statement = end

    def after_test_docblock(self, k: int) -> bool:
        """Whether the item whose keyword is at k starts (at its first attribute, or at the first word of its
        statement) on a line that a @test docblock marks, or on the line after one"""
        start = self.attributes_start
        if start < 0:
            head = self.masked[self.statement:k]
            start = self.statement + len(head) - len(head.lstrip())
        line = line_at(self.newlines, start)
        return line - 1 in self.suppressions.test_lines or line in self.suppressions.test_lines

    # --- the readers of the keywords ---

    def namespace_item(self, k: int, found) -> None:
        declared = _NAMESPACE.match(self.masked, k)
        if declared is None or len(self.stack) > 1:
            self.pos = found.end()
            return
        name = (declared.group(1) or "").rstrip("\\")
        self.weight.add(name, "\\")
        braced = declared.group(2) == "{"
        self.namespaces.append(PhpNamespace(name, line_at(self.newlines, k), braced))
        if braced:
            self.stack.append(_Frame("namespace", "namespace", "", "", None, self.namespace))
        self.namespace = name
        self.boundary(declared.end())

    def use_item(self, k: int, found) -> None:
        frame, masked, start = self.stack[-1], self.masked, found.end()
        if frame.kind in ("file", "namespace"):
            end, ch = _skip_to(masked, start, ";", True)
            if ch == ";" and not masked[start:end].lstrip().startswith("("):
                if end - start <= _STATEMENT_LIMIT:
                    for path, name, kind, alias in use_imports(masked[start:end]):
                        self.imports.append(PhpImport(path, name, kind, line_at(self.newlines, k), self.namespace,
                                                      alias))
                else:  # it records nothing, and the record of the cut is kept (C10-1: a cut that says nothing is a
                    # silence), as a Rust statement's is
                    self.cuts.append(over_budget_cut("", "php statements", _NOTHING_RECORDED,
                                                     at=line_at(self.newlines, k), own=True))
            self.boundary(end + 1 if ch == ";" else end)
        elif frame.kind == "class":  # A trait use, with its conflict resolution block
            end, ch = _skip_to(masked, start, ";{", False)
            self.boundary(_matching_bracket(masked, end) if ch == "{" else (end + 1 if ch == ";" else end))
        else:
            self.pos = start

    def function_item(self, k: int, found) -> None:
        frame = self.stack[-1]
        named = _PHP_FUNCTION.match(self.masked, k)
        if named is not None:
            name = named.group(1)
            self.named_function(k, name, line_at(self.newlines, named.start(1)), frame)
            self.push_after_header(named.end() - 1, _Frame("function", "function", "function", name))
            return
        closure = _CLOSURE.match(self.masked, k)
        if closure is not None:
            owner = frame.owner if frame.level == "function" else ""
            self.push_after_header(closure.end() - 1, _Frame("function", "function", "function", owner))
            return
        self.pos = found.end()

    def named_function(self, k: int, name: str, name_line: int, frame: _Frame) -> None:
        """Record the function name whose keyword is at k, declared in frame"""
        if frame.level == "class":
            container, owner = frame.container, frame.owner
        elif frame.level == "function":
            container, owner = "function", frame.owner
        else:
            container, owner = "", ""
        own = (php_lower(name), php_lower(f"{self.namespace}\\{name}"))
        guarded = container == "" and self.guards.covers(own, k)
        test = container in _TYPE_KINDS + ("anonymous",) and (
            name.startswith("test") or any(_is_test_attribute(a) for a in self.attributes)
            or self.after_test_docblock(k))
        self.functions.append(PhpFunction(name, name_line, container, owner, self.namespace,
                                          _modifiers(self.masked, self.statement, k, _FUNCTION_MODIFIERS),
                                          tuple(self.attributes), guarded, test, self.suppressions.allows(name_line)))

    def type_item(self, k: int, found) -> None:
        declared = _PHP_TYPE.match(self.masked, k)
        if declared is None:
            self.pos = found.end()
            return
        frame, kind = self.stack[-1], php_lower(found.group())
        name = declared.group(1) or declared.group(2)
        name_line = line_at(self.newlines, declared.start(1) if declared.group(1) else declared.start(2))
        container, owner = ("function", frame.owner) if frame.level == "function" else ("", "")
        self.types.append(PhpType(name, name_line, kind, _modifiers(self.masked, self.statement, k, _TYPE_MODIFIERS),
                                  container, owner, self.namespace, tuple(self.attributes),
                                  self.suppressions.allows(name_line)))
        self.push_after_header(declared.end(), _Frame("class", "class", kind, name))

    def new_item(self, k: int, found) -> None:
        anonymous = _NEW_CLASS.match(self.masked, k)
        if anonymous is None:  # new Name(...): the name is a class, whatever keyword it spells
            name = _NEW_NAME.match(self.masked, found.end())
            self.pos = found.end() if name is None else name.end()
            return
        end, ch = _skip_to(self.masked, anonymous.end(), "{;", False)
        if ch == "{":
            self.stack.append(_Frame("class", "class", "anonymous", ""))
            self.boundary(end + 1)
        else:
            self.pos = end

    def const_item(self, k: int, found) -> None:
        frame, start = self.stack[-1], found.end()
        if frame.kind not in ("file", "namespace", "class"):
            self.pos = start
            return
        end, ch = _skip_to(self.masked, start, ";", True)
        if ch == ";":
            in_class = frame.kind == "class"
            kept = _modifiers(self.masked, self.statement, k, _CONSTANT_MODIFIERS) if in_class else ()
            container, owner = (frame.container, frame.owner) if in_class else ("", "")
            for offset, part in _split_top_level(self.masked[start:end]):
                assignment = part.find("=")
                named = _CONSTANT_NAME.search(part, 0, assignment) if assignment > 0 else None
                if named is None:
                    continue
                name_line = line_at(self.newlines, start + offset + named.start(1))
                self.constants.append(PhpConstant(named.group(1), name_line, "const", container, owner,
                                                  self.namespace, kept, self.suppressions.allows(name_line)))
        self.boundary(end + 1 if ch == ";" else end)

    def case_item(self, k: int, found) -> None:
        frame, start = self.stack[-1], found.end()
        if frame.kind != "class" or frame.container != "enum":
            self.pos = start  # A switch label
            return
        end, ch = _skip_to(self.masked, start, ";", True)
        named = _CASE_NAME.match(self.masked[start:end]) if ch == ";" else None
        if named is not None:
            name_line = line_at(self.newlines, start + named.start(1))
            self.constants.append(PhpConstant(named.group(1), name_line, "case", "enum", frame.owner, self.namespace,
                                              (), self.suppressions.allows(name_line)))
        self.boundary(end + 1 if ch == ";" else end)

    def define_item(self, k: int, found) -> None:
        masked = self.masked
        call = _DEFINE.match(masked, k)
        if call is None or self.stack[-1].level != "namespace":
            self.pos = found.end()
            return
        # The name ends at the closing quote on the same line: the line break is searched for up to the quote
        # only, so many defines on one long line are read once
        close = masked.find(call.group(1), call.end())
        if close == -1 or masked.find("\n", call.end(), close) != -1:
            self.pos = call.end()
            return
        literal = self.code[call.end():close]
        if ((call.group(1) == "'" or "$" not in literal) and _DEFINED_NAME.fullmatch(literal)
                and _AFTER_DEFINED_NAME.match(masked, close + 1)):
            qualified = _literal(literal).strip("\\")
            defined_namespace, _, name = qualified.rpartition("\\")
            name_line = line_at(self.newlines, call.end())
            self.constants.append(PhpConstant(name, name_line, "define", "", "", defined_namespace, (),
                                              self.suppressions.allows(name_line)))
        self.pos = close + 1

    def include_item(self, k: int, found) -> None:
        path = _included_path(self.code, self.masked, k)
        if path is not None:
            self.imports.append(PhpImport(path, path, "include", line_at(self.newlines, k), self.namespace))
        self.pos = found.end()


# The reader of each token the walk stops at (_WALK) that may declare something; the braces, the semicolons, if and
# endif are read by run
_READERS = {"#[": _Walk.attribute, "namespace": _Walk.namespace_item, "use": _Walk.use_item,
            "function": _Walk.function_item, "new": _Walk.new_item, "const": _Walk.const_item,
            "case": _Walk.case_item, "define": _Walk.define_item}
_READERS.update(dict.fromkeys(_TYPE_KINDS, _Walk.type_item))
_READERS.update(dict.fromkeys(("require", "require_once", "include", "include_once"), _Walk.include_item))


def php_symbols(code: str, masked: Optional[str] = None) -> PhpSymbols:
    """The symbols of a PHP file. Pass masked (mask_source(code, "php")) to reuse one masking; the offsets of the
    masked text are the offsets of code (a lone CR is one character either way). The comments, which hold the phpcs
    suppressions and @test docblocks, are read with a masking of their own when masked is passed and the code holds
    such a marker."""
    comments: List[Tuple[int, int]] = []
    if masked is None:
        masked = mask_source(code, "php", comments)
    elif _MARKER_HINT.search(code):
        mask_source(code, "php", comments)
    walk = _Walk(code, masked, comments)
    walk.run()
    first = walk.namespaces[0].name if walk.namespaces else ""
    return PhpSymbols(first, walk.namespaces, walk.functions, walk.types, walk.constants, walk.imports,
                      walk.suppressions.file, tuple(walk.cuts))
