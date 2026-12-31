"""
C# syntax helpers - the tables of the C# recognizer and the readers of one statement's text

The attribute, modifier and keyword tables, and the readers that csharp_walk applies to the masked text of one
statement: top-level splitting, bracket and parenthesis pairs, generic arity, attribute names, tuple return types,
the head of a function declaration, expression blocks, lambda bodies and expression bodies, and the record of a using
directive. Split out of csharp_symbols, which re-exports every name; it imports only csharp_records, the records the
recognizer returns (CsharpFunction, CsharpType, CsharpConstant, CsharpUsing, CsharpNamespace, CsharpSymbols), which
were split out of this module and which it re-exports.
"""
import re
from typing import Dict, Iterable, List, Optional, Tuple

from .csharp_records import (  # noqa: F401  (re-exported: moved to csharp_records)
    CsharpConstant, CsharpFunction, CsharpNamespace, CsharpSymbols, CsharpType, CsharpUsing)
from .bracket_pairs import round_bracket_pairs

# The attributes that mark a test method (xUnit, NUnit, MSTest, TUnit), by the last segment of the attribute name,
# with or without the Attribute suffix
TEST_ATTRIBUTES = frozenset({"Fact", "Theory", "Test", "TestCase", "TestCaseSource", "TestMethod", "DataTestMethod"})
# The attribute of a generated type (System.CodeDom.Compiler.GeneratedCodeAttribute), by its last name segment
_GENERATED_ATTRIBUTE = "GeneratedCode"
# The predefined type names an alias may target (using Text = string;): no namespace or type to resolve to
_PREDEFINED_TYPES = frozenset("bool byte sbyte char decimal double float int uint nint nuint long ulong short ushort "
                              "object string void dynamic".split())
_IDENTIFIER = r"[^\W\d]\w*"
_FUNCTION_MODIFIERS = frozenset("public protected private internal static abstract virtual override sealed new "
                                "extern partial async unsafe readonly required volatile".split())
_LOCAL_FUNCTION_MODIFIERS = frozenset({"static", "async", "unsafe", "extern"})
# Words that cannot precede the name of a function in a declaration head (the statements and expressions that
# look like one: return Foo(x), case Foo(x):, await Foo(x), else Foo(x), yield return Foo(x)); new is a modifier
# (public new void M()), and new Foo(x) { } is refused as a constructor form with new before it
_REJECT_WORDS = frozenset("return throw await yield goto case else in is as out typeof nameof default sizeof "
                          "checked unchecked stackalloc switch when with where from select let join into orderby "
                          "group by equals on ascending descending base this lock using fixed foreach for while if "
                          "do try catch finally operator event delegate const var".split())
# The words that are statements, not functions, when they stand alone before the parentheses (if (x) { })
_CONTROL_WORDS = frozenset("if else for foreach while do switch catch lock using fixed checked unchecked try "
                           "finally return throw await yield new case default sizeof typeof nameof stackalloc "
                           "when with".split())
_ATTRIBUTE_NAME = re.compile(r"\s*(" + _IDENTIFIER + r"(?:\s*\.\s*" + _IDENTIFIER + r")*)")
_USING = re.compile(r"(global\s+)?using\s+(?!\()(?!var\b)(static\s+)?(unsafe\s+)?(?:@?(" + _IDENTIFIER
                    + r")\s*=\s*)?(.+)$", re.DOTALL)
# A name a using may target: an alias qualifier (global:: or X::), dotted identifiers, optional type arguments
_USING_NAME = re.compile(r"^(?:@?(" + _IDENTIFIER + r")::)?(@?" + _IDENTIFIER + r"(?:\.@?" + _IDENTIFIER + r")*)(<.*>)?$",
                         re.DOTALL)
# An operator head: the symbol, or the target type of a conversion operator (a generic type with spaces inside its
# type arguments, two levels deep, or a tuple, whose spaces the name drops), and the ?, * and [] that may follow the
# type after whitespace (C# reads whitespace between a head's tokens as nothing; queue row SW-1). The suffix is one
# pattern with the suffix of a tuple return type (_TUPLE_SUFFIX): the same reading of what may follow a type
_TYPE_SUFFIX = r"(?:\s*(?:\?|\*|\[[\s,]*\]))*"
_OPERATOR = re.compile(r"(?<![\w@])(?:(implicit|explicit)\s+)?operator(?!\w)\s*(?:checked\s+)?"
                       r"(\S+|[^\s<>()]+\s*<[^()<>]*(?:<[^()<>]*>[^()<>]*)*>|\([^()]*\))"
                       r"(" + _TYPE_SUFFIX + r")$")
# The < symbols of operator <, <= and << (and <<=), which open no type-argument list
_OPERATOR_LESS = re.compile(r"(?<![\w@])operator\s*(?:checked\s+)?(<<?=?)")
# A head that ends in the operator keyword: a conversion operator to a tuple, whose ( opens the target type
_OPERATOR_END = re.compile(r"(?<![\w@])operator$")
_COMMA_SPACE = re.compile(r",\s+")
# The explicit-interface qualifier of a member name (IFoo., global::N.I<T>.) has at most this many segments (see
# _qualifier_start)
_QUALIFIER_SEGMENTS = 64
_BRACKETS = re.compile(r"[\[\]]")
_PARENS = re.compile(r"[()]")
_ANGLES_AND_PAREN = re.compile(r"[<>(]")
# A tuple return type: the words before it, what may follow its ) (?, [], [,] or *), and the name and (, < or . (or
# the operator keyword) that must come after it for the ( to open a type rather than the parameters (:: for an
# interface qualified with global::)
_WORD = re.compile(r"(\w+)\s*")
_TUPLE_SUFFIX = re.compile(_TYPE_SUFFIX)
_TUPLE_FOLLOWER = re.compile(r"\s*(?:operator\b|@?" + _IDENTIFIER + r"\s*(?:[(<.]|::))")
# The statements whose block is a statement block even when their head holds an = (using (var x = ...) {,
# for (...) {, catch (...) when (a == b) {, case ...: {), and the words that open an expression (return new Foo {)
_STATEMENT_KEYWORDS = frozenset("if else for foreach while do switch try catch finally lock using fixed checked "
                                "unchecked unsafe case default await".split())
_EXPRESSION_KEYWORDS = frozenset({"return", "throw", "yield"})
# An assignment (=, +=, ??=) or a lambda arrow (=>), not ==, !=, <= or >=, and the brackets around it
_ASSIGNMENT_OR_BRACKET = re.compile(r"[()\[\]]|(?<![=!<>])=(?!=)")
_ARROW_OR_PAREN = re.compile(r"[()]|=>")
_ANONYMOUS_METHOD = re.compile(r"\bdelegate\s*(?:\([^()]*\))?$")
# ref and readonly may stand before a tuple return type (ref readonly (int, int) M())
_TUPLE_PREFIXES = frozenset({"ref", "readonly"})


def _bracket_pairs(masked: str) -> Dict[int, int]:
    """For each [ of the masked text that a ] closes, the index just past that ]: one pass with a stack, so the
    attributes of every statement are looked up in constant time (a [ that nothing closes is left out)"""
    closing: Dict[int, int] = {}
    opened: List[int] = []
    for found in _BRACKETS.finditer(masked):
        if found.group() == "[":
            opened.append(found.start())
        elif opened:
            closing[opened.pop()] = found.end()
    return closing


# For each ( of the masked text that a ) closes, the index just past that ): one pass with a stack, so the header of
# every for statement is looked up in constant time (a ( that nothing closes is left out). The one function of
# The pairs of the round brackets (bracket_pairs.round_bracket_pairs), under the name the C# readers know it by
_paren_pairs = round_bracket_pairs


def _matching_paren(text: str, start: int) -> int:
    """text[start] is a (: the index of the ) that closes it (the end of the text when none does)"""
    depth = 0
    for found in _PARENS.finditer(text, start):
        depth += 1 if found.group() == "(" else -1
        if depth == 0:
            return found.start()
    return len(text)


def _first_paren(text: str) -> int:
    """The index of the first ( outside angle brackets; -1 when there is none. The < of operator <, <= and << is
    no angle bracket"""
    depth = 0
    less = _OPERATOR_LESS.search(text) if "operator" in text else None
    for found in _ANGLES_AND_PAREN.finditer(text):
        ch = found.group()
        if less is not None and less.start(1) <= found.start() < less.end(1):
            continue
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth = max(0, depth - 1)
        elif depth == 0:
            return found.start()
    return -1


def _strip_trailing_generic(head: str) -> Tuple[str, int]:
    """(head without its trailing type-argument list, the number of type arguments): Name<T, U> gives Name and 2"""
    if not head.endswith(">"):
        return head, 0
    depth, arity = 0, 1
    for index in range(len(head) - 1, -1, -1):
        ch = head[index]
        if ch == ">":
            depth += 1
        elif ch == "<":
            depth -= 1
            if depth == 0:
                before = head[:index].rstrip()
                if before and (before[-1].isalnum() or before[-1] == "_"):
                    return before, arity
                return head, 0
        elif ch == "," and depth == 1:
            arity += 1
    return head, 0


def _name_at_end(head: str) -> Tuple[int, int]:
    """(start, end) of the identifier the head ends with (after its @ if any), or (-1, -1) when it ends with none;
    read from the right, so a long head costs the length of its name"""
    end = len(head)
    j = end
    while j > 0 and (head[j - 1].isalnum() or head[j - 1] == "_"):
        j -= 1
    if j == end or head[j].isdigit():
        return -1, -1
    return j, end


def _arity(text: str, start: int) -> int:
    """The number of type parameters of the <...> list that starts (after whitespace) at start in text, 0 without
    one: the top-level commas of the list, counted once"""
    index = start
    while index < len(text) and text[index] == " ":
        index += 1
    if index >= len(text) or text[index] != "<":
        return 0
    depth, arity = 0, 1
    for ch in text[index:]:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
            if depth == 0:
                return arity
        elif ch == "," and depth == 1:
            arity += 1
    return 0


def _attribute_name(text: str) -> str:
    """The name of an attribute as written (Fact, Xunit.FactAttribute), by its last segment, Attribute dropped"""
    found = _ATTRIBUTE_NAME.match(text)
    if found is None:
        return ""
    name = found.group(1).rsplit(".", 1)[-1].strip()
    return name[:-len("Attribute")] if name.endswith("Attribute") and len(name) > len("Attribute") else name


def has_attribute(attributes: Iterable[str], names) -> bool:
    """Whether one of attributes (as a record holds them, each as written inside [...]) is one of names, by the last
    segment of its name, with or without the Attribute suffix (DllImport,
    System.Runtime.InteropServices.DllImportAttribute)"""
    return any(_attribute_name(attribute) in names for attribute in attributes)


def _is_test_attribute(text: str) -> bool:
    return _attribute_name(text) in TEST_ATTRIBUTES


def _tuple_return_type(text: str, modifiers: frozenset) -> Optional[Tuple[int, int]]:
    """(start, end) of a tuple return type that the head text opens with after its modifiers (ref and readonly
    counted among them), any ?, [] or * after its ) included: only when the ) is followed by a name and then (, <
    or . (a method, a generic method, an explicit interface member) or by operator; None otherwise (a catch filter
    or a cast is no tuple type)"""
    index = 0
    while True:
        word = _WORD.match(text, index)
        if word is None or not (word.group(1) in modifiers or word.group(1) in _TUPLE_PREFIXES):
            break
        index = word.end()
    if not text.startswith("(", index):
        return None
    close = _matching_paren(text, index)
    if close >= len(text):
        return None
    end = _TUPLE_SUFFIX.match(text, close + 1).end()
    if _TUPLE_FOLLOWER.match(text, end) is None:
        return None
    return index, end


def _function_head(text: str, in_type: bool, enclosing: str) -> Optional[Tuple[str, int, str, Tuple[str, ...], int]]:
    """Whether a statement whose text (collapsed) ends in a block or an expression body declares a function:
    (name, offset of the name in text, kind, modifiers, the offset of the ( that opens the parameters), or None.
    in_type says whether the statement is a member of a type (methods, constructors, destructors and operators),
    otherwise only a local function with a return type counts. enclosing is the name of the type for the
    constructor form, which has no return type. A tuple return type after the modifiers ((int, string) Pair(),
    ref readonly (int, int) R()) is read as one word of the head, so the parameters are the ( after it."""
    tuple_type = _tuple_return_type(text, _FUNCTION_MODIFIERS if in_type else _LOCAL_FUNCTION_MODIFIERS)
    if tuple_type is not None:
        # The same length, so every offset into text stays right
        start, end = tuple_type
        text = text[:start] + "T" * (end - start) + text[end:]
    paren = _first_paren(text)
    if paren < 0:
        return None
    head = text[:paren].rstrip()
    if in_type and head.endswith("operator") and _OPERATOR_END.search(head):
        # A conversion operator to a tuple: the parameters are the ( after the target type
        paren = text.find("(", _matching_paren(text, paren) + 1)
        if paren < 0:
            return None
        head = text[:paren].rstrip()
    operator = _OPERATOR.search(head) if in_type else None
    if operator is not None:  # Before the = rule: operator == and the like hold one
        return _operator_head(head, operator, paren)
    if "=" in head:
        return None
    return _named_head(_strip_trailing_generic(head)[0], in_type, enclosing, paren)


def _operator_head(head: str, operator, paren: int) -> Optional[Tuple[str, int, str, Tuple[str, ...], int]]:
    """The result of _function_head for a head in which operator matched (_OPERATOR): the operator, when the words
    before it are its modifiers and its return type"""
    # The return type may hold spaces after the commas of its type arguments (V<T1, T2> operator <<)
    before = _COMMA_SPACE.sub(",", head[:operator.start()]).split()
    if any(word in _REJECT_WORDS for word in before) or not all(word in _FUNCTION_MODIFIERS or word[-1:].isalnum()
                                                                 or word[-1:] in ">]*?" for word in before):
        return None
    symbol = "".join((operator.group(2) + operator.group(3)).split())
    name = ("operator " if operator.group(1) or symbol in ("true", "false") else "operator") + symbol
    modifiers = tuple(word for word in before if word in _FUNCTION_MODIFIERS)
    return name, head.index("operator", operator.start()), "operator", modifiers, paren


def _unqualified(before: str, in_type: bool) -> Optional[str]:
    """The text before a function name with the name's @ and its explicit-interface qualifier (IFoo., global::N.I<T>.)
    dropped; None when the name is qualified in a way no declaration is: a call of a member (x.Foo(1)), which is no
    local function, or a qualifier the rule cannot read"""
    if before.endswith("@"):
        before = before[:-1].rstrip()
    if not (bool(before) and before[-1] in ".:"):
        return before
    if not in_type:
        return None  # A call of a member (x.Foo(1)), not a local function
    unqualified = before[:_qualifier_start(before)].rstrip()
    return None if unqualified == before else unqualified


def _is_word(char: str) -> bool:
    """A character of \\w (re's word characters: alphanumeric or _)"""
    return char.isalnum() or char == "_"


def _angle_opening(text: str, close: int) -> int:
    """The < that opens the type-argument list whose > is at close, read leftwards: no parentheses, at most one level
    of < > inside; -1 when there is none"""
    depth, k = 1, close - 1
    while k >= 0:
        char = text[k]
        if char in "()":
            return -1
        if char == ">":
            if depth == 2:
                return -1
            depth = 2
        elif char == "<":
            if depth == 1:
                return k
            depth = 1
        k -= 1
    return -1


def _segment_start(text: str, end: int) -> Tuple[int, bool]:
    """(where the qualifier segment that ends at end starts, whether another segment may stand before it); (-1, False)
    when no segment ends there. A segment is @?Name, blanks, an optional <...>, blanks, . or ::, blanks (IFoo .,
    N.I<T>., global::); its name starts at the first character that is no digit in the run of word characters before
    it, and an @ right before the run belongs to it"""
    k = end
    while k > 0 and text[k - 1].isspace():
        k -= 1
    if k > 0 and text[k - 1] == ".":
        k -= 1
    elif k > 1 and text[k - 1] == ":" and text[k - 2] == ":":
        k -= 2
    else:
        return -1, False
    while k > 0 and text[k - 1].isspace():
        k -= 1
    if k > 0 and text[k - 1] == ">":
        k = _angle_opening(text, k - 1)
        if k < 0:
            return -1, False
        while k > 0 and text[k - 1].isspace():
            k -= 1
    run = k
    while run > 0 and _is_word(text[run - 1]):
        run -= 1
    start = run
    while start < k and text[start].isdecimal():
        start += 1
    if start >= k:
        return -1, False
    if start > run:
        return start, False  # a name after digits in the run: nothing before it joins the qualifier
    if run > 0 and text[run - 1] == "@":
        return run - 1, True
    return run, True


def _qualifier_start(text: str) -> int:
    """Where the explicit-interface qualifier that ends text starts (len(text) when it ends in none): the longest run
    of at most _QUALIFIER_SEGMENTS segments (see _segment_start) that reaches the end, read from the right, each
    character once. The same place the regex (?:@?Name\\s*(?:<...>)?\\s*(?:\\.|::)\\s*){1,64}$ found by trying every
    start from the left, which cost the length of a long name at each of its characters (finding 16-1)"""
    start, end = len(text), len(text)
    for _ in range(_QUALIFIER_SEGMENTS):
        found, more = _segment_start(text, end)
        if found < 0:
            break
        start = end = found
        if not more:
            break
    return start


def _named_head(head: str, in_type: bool, enclosing: str, paren: int
                ) -> Optional[Tuple[str, int, str, Tuple[str, ...], int]]:
    """The result of _function_head for a head (its trailing type arguments dropped) that ends in the name: a
    destructor, a constructor, a method, or a local function"""
    start, end = _name_at_end(head)
    if start < 0:
        return None
    name = head[start:end]
    before = _unqualified(head[:start].rstrip(), in_type)
    if before is None:
        return None
    destructor = before.endswith("~")
    if destructor:
        before = before[:-1].rstrip()
    words = before.split()
    if any(word in _REJECT_WORDS for word in words) or name in _CONTROL_WORDS:
        return None
    allowed = _FUNCTION_MODIFIERS if in_type else _LOCAL_FUNCTION_MODIFIERS
    modifiers: List[str] = []
    while words and words[0] in allowed:
        modifiers.append(words.pop(0))
    if destructor:
        if words or not in_type:
            return None
        return "~" + name, head.rfind("~", 0, start), "destructor", tuple(modifiers), paren
    if not words:
        # No return type: the constructor form, only for a member named after its type (and never with new before
        # it: new Foo(1) { } is an object creation)
        if in_type and name == enclosing and "new" not in modifiers:
            return name, start, "constructor", tuple(modifiers), paren
        return None
    rest = words[-1]
    if not (rest[-1].isalnum() or rest[-1] in "_>]*?") or any(word in _CONTROL_WORDS for word in words):
        return None
    return name, start, "method" if in_type else "local", tuple(modifiers), paren


def _opens_expression(text: str) -> bool:
    """Whether the { after text (a statement's collapsed text that is no declaration head) opens an expression
    block: the statement opens with return, throw or yield, or holds an assignment or a lambda arrow outside
    brackets (a field or property initializer, an expression-bodied property, var x = new Foo {), and it is no
    control statement (if, using, for, catch ...); a property, an accessor or a statement block is none. A text
    whose ) outnumber its ( is the tail of a control header that a ; split (the iterator n = n.Next) of a for), so
    the loop body is a statement block"""
    first = _WORD.match(text)
    if first is not None and first.group(1) in _STATEMENT_KEYWORDS:
        return False
    if text.count(")") > text.count("("):
        return False
    if first is not None and first.group(1) in _EXPRESSION_KEYWORDS:
        return True
    depth = 0
    for found in _ASSIGNMENT_OR_BRACKET.finditer(text):
        ch = found.group()
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif depth == 0:
            return True
    return False


def _lambda_body(text: str) -> bool:
    """Whether the { after text opens the body of a lambda (=> {) or an anonymous method (delegate (...) {), which
    holds statements rather than an expression"""
    return text.endswith("=>") or ("delegate" in text and _ANONYMOUS_METHOD.search(text) is not None)


def _arrow_after(text: str, paren: int) -> bool:
    """Whether a => stands outside parentheses after the parameter list that opens at paren: the { that ends the
    statement lies in an expression body (a lambda or a property pattern), not in the function's block (a lambda
    in a constructor initializer, : base(x => x), is inside parentheses)"""
    depth = 0
    for found in _ARROW_OR_PAREN.finditer(text, _matching_paren(text, paren) + 1):
        ch = found.group()
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif depth == 0:
            return True
    return False


def _expression_body(text: str, paren: int) -> bool:
    """Whether the statement has an expression body: a => after the parameter list that opens at paren"""
    close = _matching_paren(text, paren)
    return text.find("=>", close) >= 0


def _using_record(text: str, line: int, namespace: str) -> Optional[CsharpUsing]:
    """The record of a using directive whose statement text (without the ;) is text, or None when it is none"""
    found = _USING.match(text)
    if found is None:
        return None
    is_global, static, alias, target = bool(found.group(1)), bool(found.group(2)), found.group(4), found.group(5)
    target = "".join(target.split())
    if target.startswith("global::"):
        target = target[len("global::"):]
    name = target
    path = ""
    kind = "alias" if alias else ("static" if static else "namespace")
    named = _USING_NAME.match(target)
    if named is not None and not (alias and named.group(2) in _PREDEFINED_TYPES):
        # Verbatim identifiers are recorded without their @ (using @namespace.Foo; as namespace.Foo)
        name = (named.group(1) + "::" if named.group(1) and named.group(1) != "global" else "") \
            + named.group(2).replace("@", "")
        path = ("static:" if static else "") + name
        if is_global:
            path = "global:" + path
    elif not alias:
        return None  # using <something that is no name>: not a directive
    return CsharpUsing(path, name, kind, line, namespace, alias, is_global)
