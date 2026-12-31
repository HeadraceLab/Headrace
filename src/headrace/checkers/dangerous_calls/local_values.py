"""The one reader of what a local name holds where a dangerous call reads it (design K10, section 2, fact 2, Shape B):
the declarations and assignments that give the name its values before a place, in the scope that holds both, within
one reach (the row "local values" of budgets.TABLE), for every family that asks it, each with its own Grammar.

What it answers (the lead's ruling (d) of 2026-12-22 on question 2 of the design, "holds"): a Held of one of three
kinds, which a family tells apart:
- VALUES: every declaration and assignment of the name in its scope before the place gives it a value the reader can
  read (a null of the grammar is excepted: it gives nothing); Held.values holds the span of each, and the family's
  own value judge decides whether EVERY one is the dangerous value (e = eval; e = print gives two spans, and the name
  does not hold eval);
- TYPE: the name is declared with a type and given no value (a parameter Runtime rt, p: Process): Held.declared is
  the type's text, and whether it can only be the dangerous type is the family's to judge;
- UNKNOWN: the reader cannot say, and Held.why says why: no declaration of the name is read (NOT_DECLARED), the reach
  ended before the scope did (CUT; its record is handed to the check in hand, below), the name is also changed in a
  way the reader does not follow (NOT_FOLLOWED: a compound assignment, an increment, an out argument, as the grammar
  lists them; the values read are still given), or it is declared with neither a type nor a value (NO_VALUE).
What an unknown name means for a kind of dangerous call is not decided here: it is a field of that kind's row in its
family's table (the lead's ruling, point 7).

How it reads (one walk for every syntax; what differs is the family's Grammar):
- the blocks are the brace pairs of the masked source (strings, comments and directive bodies are blanks there), built
  once per file in one pass; a block's header is the text of its statement before its { (or, for a block inside an
  argument list, the text of that argument): "function f($c)", "class A(val rt: Runtime)", "(a) =>";
- a declaration's scope is the block that holds it, or, when it stands in the parentheses of a block's header (a
  parameter, a for or catch variable) or the grammar marks it so (Declaration.in_header: Swift's if let), the block
  that header opens; a Declaration of FUNCTION scope (JS var, every PHP variable) takes the function body around that
  (a block whose header the grammar's function_heads finds), or the file;
- a declaration in a type body (a block whose header the grammar's member_heads finds) is a member: it reaches the
  whole body, and the grammar's member_prefix (this., self., $this->) names it there too;
- the declaration in effect at the place is the last one before it whose scope holds the place (a later declaration
  in that scope, or in a scope around the place, shadows; one in a block that closed before the place shadows
  nothing there). Its value, and every assignment after it and before the place that is not to a name a nearer
  declaration made, are the givings; a grammar whose assignments declare (assignment_declares: PHP) takes every
  assignment in the function body before the place, those of a function nested in it excepted;
- the reach: backward from the place (or forward from start, where a family reads forward from a construction, as
  Swift does), at most the statements and the characters of the row "local values". Where the reach ends before the
  scope that must be read does, the answer is UNKNOWN (CUT) and the cut is said once through budgets (say_cut: the
  log, and the collector of the check in hand, from which every result of the file names it in skips): no silence.
  The reach is the only bound; each question reads at most the reach, and the blocks are built once.
No family imports budgets or result_notes for this: only this module does.

What it does not read, by its making (each a limit a family states as its own): a block whose { stands on a line of
its own in a grammar whose line breaks end statements has an empty header, so the parameters before it are not read;
an object literal inside a header's parentheses (function f(a = {})) is taken for a block; "before the place" is the
text before it (an assignment later in a loop, or in a method below the place, is not read); a name bound only
below the place, in the same scope, is not read (the binding above it is answered); a closure whose parameters the
grammar has no form for leaves the outer binding answered within it; and a header that runs back over earlier
statements (JS without semicolons under a grammar whose line breaks end none) can take a call's argument there for a
parameter of the block.
"""

import bisect
import re
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Tuple

from ...budgets import limit, over_budget_cut, say_cut

BLOCK, FUNCTION = "block", "function"
VALUES, TYPE, UNKNOWN = "values", "type", "unknown"
NOT_DECLARED, CUT, NOT_FOLLOWED, NO_VALUE = "not declared", "cut", "not followed", "no value"
# A place inside the value of a declaration of its own name, where the grammar binds a name from its declarator (the
# value reads the new binding, not yet given a value)
IN_ITS_OWN_VALUE = "in its own value"
# What a check is left with where the reach of a local value ends before its scope does (the cut's consequence)
_NOT_KNOWN = "what the name holds there is not known, and a call on it is judged as one on a name of unknown value"
_NAME_END = r"(?![\w$])"
_VALUE_STOPS = re.compile(r"[()\[\]{};,\n]")
# The last character of a line that carries a statement on to the next (a value of Swift or Kotlin over two lines)
_CARRIES_ON = frozenset("+-*/%&|^=<>.,?:(")


class Declaration(NamedTuple):
    """A form of declaration of a grammar: pattern, a regular expression with {name} where the declared name stands,
    a group named type for the declared type (when the form has one) and an empty group named value just before the
    value (when it gives one); scope, BLOCK or FUNCTION; in_header, whether, met in a block's header outside its
    parentheses, it declares the name in that block (Swift's if let); parameter, whether the form is a declaration
    only in the parentheses of a block's header (a parameter: rt: Runtime is a labelled argument in a call);
    closure, whether the form is the parameter list of a closure, whose match ends before its body (an arrow, a
    closing |, Kotlin's -> and Swift's in): a body that opens with a brace, or that the match opens, is the block,
    another is the expression up to the end of its statement"""
    pattern: str
    scope: str = BLOCK
    in_header: bool = False
    parameter: bool = False
    closure: bool = False


class Grammar(NamedTuple):
    """How one family's syntax declares and assigns a local name, defined by that family's file:
    declarations, the forms of a declaration; assignments, the forms of an assignment (patterns with {name} and an
    empty group named value before the value); not_followed, the forms of a change the reader does not follow (a
    compound assignment, an increment, the name passed to be written: patterns with {name}); nulls, the values that
    give nothing (null, nil, None); line_ends, whether a line break ends a statement (Swift, Kotlin); function_heads,
    a pattern a function body's header holds (where FUNCTION scope ends); member_heads, a pattern a type body's header
    holds; member_prefix, how a member is named from within its type, before its name without a leading $ ("this\\s*\\.");
    assignment_declares, whether an assignment declares the name (PHP); bound_at_name, whether a declared name is
    bound from its declarator, so that its own value reads the new binding (C++, Java, C#, JS), and not after its
    value (Rust, Swift, Kotlin), where the value reads the binding before it"""
    declarations: Tuple[Declaration, ...]
    assignments: Tuple[str, ...]
    not_followed: Tuple[str, ...] = ()
    nulls: FrozenSet[str] = frozenset()
    line_ends: bool = False
    function_heads: str = ""
    member_heads: str = ""
    member_prefix: str = ""
    assignment_declares: bool = False
    bound_at_name: bool = False


class Held(NamedTuple):
    """What a name holds at a place: kind (VALUES, TYPE or UNKNOWN), the spans of the values given to it (offsets of
    the masked source, each from the start of a value to the end of its statement), the declared type's text, why an
    UNKNOWN is unknown, and the offset of the declaration in effect (-1 for none)"""
    kind: str
    values: Tuple[Tuple[int, int], ...] = ()
    declared: str = ""
    why: str = ""
    at: int = -1


class _Found(NamedTuple):
    start: int
    end: int
    scope: int  # the block index of its scope, -1 for the file
    declared: str
    value: Optional[Tuple[int, int]]
    member: bool
    until: int  # where its scope ends: the end of its block, or of the closure's or the loop's statement

    @property
    def effect(self) -> int:
        """Where the binding it makes starts to be read after its declaration: after its value, or its declaration"""
        return self.value[1] if self.value else self.end


class _Scope(NamedTuple):
    block: int  # the block of its scope, -1 for the file
    value_stop: int  # where its value ends at most
    until: int  # where its scope ends


class _Nesting:
    """Nested intervals of the masked source (brace blocks, or parenthesis groups): opens, closes, and the innermost
    interval open just after each event, so that the innermost one holding a position is a binary search"""

    def __init__(self):
        self.opens: List[int] = []
        self.closes: List[int] = []
        self.parents: List[int] = []
        self._events: List[int] = []
        self._inner: List[int] = []
        self._stack: List[int] = []

    def open(self, position: int, end: int) -> int:
        index = len(self.opens)
        self.opens.append(position)
        self.closes.append(end)
        self.parents.append(self._stack[-1] if self._stack else -1)
        self._stack.append(index)
        self._events.append(position)
        self._inner.append(index)
        return index

    def close(self, position: int) -> bool:
        if not self._stack:
            return False
        self.closes[self._stack.pop()] = position
        self._events.append(position)
        self._inner.append(self._stack[-1] if self._stack else -1)
        return True

    def innermost(self, position: int) -> int:
        """The innermost interval whose opening is before position and that is still open at it (-1 for none)"""
        index = bisect.bisect_left(self._events, position) - 1
        return self._inner[index] if index >= 0 else -1


class LocalValues:
    """What the names of one file's masked source hold at a place, by its family's grammar; shown, the file's
    project-relative path, which the record of a cut names"""

    def __init__(self, masked: str, grammar: Grammar, shown: str):
        self._masked, self._grammar, self._shown = masked, grammar, shown
        self._statements = limit("local values", "statements")
        self._characters = limit("local values", "characters")
        self._end = re.compile(r"[;\n]" if grammar.line_ends else ";")
        self._blocks: Optional[_Nesting] = None
        self._compiled: Dict[str, tuple] = {}
        self._heads: Dict[Tuple[int, str], bool] = {}
        self._functions: Dict[int, int] = {}
        self._newlines: Optional[List[int]] = None

    # ---------- the blocks, built once ----------

    def _build(self) -> None:
        masked, line_ends = self._masked, self._grammar.line_ends
        blocks, groups = _Nesting(), _Nesting()
        self._header_starts: List[int] = []
        frames = [[0, []]]  # per open block (the file first): its statement's start, the argument starts of its groups
        for found in re.finditer(r"[{}()\[\],;\n]", masked):
            char, position = found.group(), found.start()
            frame = frames[-1]
            arguments = frame[1]
            if char in "([":
                arguments.append(position + 1)
                if char == "(":
                    groups.open(position, len(masked))
            elif char in ")]":
                if arguments:
                    arguments.pop()
                if char == ")":
                    groups.close(position)
            elif char == ",":
                if arguments:
                    arguments[-1] = position + 1
            elif char in ";\n":
                if not arguments and (char == ";" or line_ends):
                    frame[0] = position + 1
            elif char == "{":
                self._header_starts.append(arguments[-1] if arguments else frame[0])
                blocks.open(position, len(masked))
                frames.append([position + 1, []])
            else:  # }
                if blocks.close(position) and len(frames) > 1:
                    frames.pop()
                if not frames[-1][1]:
                    frames[-1][0] = position + 1
        self._blocks, self._groups = blocks, groups

    def scope_end(self, position: int) -> int:
        """The offset of the } that closes the block holding position (the end of the source for the file)"""
        if self._blocks is None:
            self._build()
        block = self._blocks.innermost(position)
        return self._blocks.closes[block] if block >= 0 else len(self._masked)

    def _holds(self, block: int, position: int) -> bool:
        return block < 0 or self._blocks.opens[block] < position < self._blocks.closes[block]

    def _head(self, block: int, kind: str) -> bool:
        """Whether the header of block holds the grammar's function_heads (kind "function") or member_heads"""
        key = (block, kind)
        if key not in self._heads:
            pattern = self._grammar.function_heads if kind == FUNCTION else self._grammar.member_heads
            self._heads[key] = bool(pattern) and re.search(
                pattern, self._masked[self._header_starts[block]:self._blocks.opens[block]]) is not None
        return self._heads[key]

    def _function_of(self, block: int) -> int:
        """The function body that is block or holds it (-1 for the file)"""
        seen = []
        while block >= 0 and block not in self._functions and not self._head(block, FUNCTION):
            seen.append(block)
            block = self._blocks.parents[block]
        found = self._functions.get(block, block)
        for each in seen:
            self._functions[each] = found
        return found

    def _top_level(self, group: int, header_start: int) -> bool:
        """Whether the parenthesis group is one of a block header's own, not a group inside another of that header
        (a call's argument list in an if condition)"""
        parent = self._groups.parents[group]
        return parent < 0 or self._groups.opens[parent] < header_start

    def _scope_of(self, start: int, end: int, form: Declaration) -> Optional[_Scope]:
        """The scope a declaration of form at start declares its name in; None where the form is a parameter and
        start is not in the parameter list of a function's header. A declaration in a header's own parentheses (a
        parameter list, a for or catch variable) is the block's; one in the parentheses of no block (a loop without
        braces) is the statement after them. The parentheses are those around the end of the match (end), which a
        form may start before (Kotlin's for ( rt in)"""
        blocks, groups = self._blocks, self._groups
        following = bisect.bisect_right(blocks.opens, start)  # the first block opened after start
        block, stop = blocks.innermost(start), start + self._characters
        group = groups.innermost(max(start, end - 1))
        header = following < len(blocks.opens) and self._header_starts[following] <= start
        in_parentheses = header and group >= 0 and self._header_starts[following] <= groups.opens[group] \
            and groups.closes[group] < blocks.opens[following] and self._top_level(group, self._header_starts[following])
        if form.parameter and not (in_parentheses and self._head(following, FUNCTION)):
            return None
        if header and (form.in_header or in_parentheses):
            block, stop = following, blocks.opens[following]
            until = blocks.closes[block]
        elif group >= 0 and not form.in_header and groups.closes[group] < len(self._masked):
            until = self._value_end(groups.closes[group] + 1)  # a loop without braces: its one statement
        else:
            until = blocks.closes[block] if block >= 0 else len(self._masked)
        if form.scope == FUNCTION:
            block = self._function_of(block)
            until = blocks.closes[block] if block >= 0 else len(self._masked)
        return _Scope(block, stop, until)

    def _closure_scope(self, start: int, end: int) -> _Scope:
        """The scope of a closure's parameter list matched from start to end: the block the match opens (Kotlin's
        { rt ->), the block that follows it (e => { ... }), or the expression after it up to its statement's end"""
        blocks, masked = self._blocks, self._masked
        after = end
        while after < len(masked) and masked[after] in " \t\r\n":
            after += 1
        for opening in (start, after):
            index = bisect.bisect_left(blocks.opens, opening)
            if index < len(blocks.opens) and blocks.opens[index] == opening:
                return _Scope(index, end, blocks.closes[index])
        return _Scope(blocks.innermost(start), end, self._value_end(end))

    # ---------- the reach ----------

    def _ends(self, start: int, stop: int) -> List[int]:
        """The ends of the statements (not blank) between start and stop"""
        found, previous = [], start
        for end in self._end.finditer(self._masked, start, stop):
            if re.search(r"\S", self._masked[previous:end.start()]):
                found.append(end.start())
            previous = end.start() + 1
        return found

    def _back(self, place: int) -> Tuple[int, str]:
        """Where the reach backward from place starts, and the kind of the row that ended it ("" for the file's
        start)"""
        floor = max(0, place - self._characters)
        ends = self._ends(floor, place)
        if len(ends) > self._statements:
            return ends[-self._statements - 1] + 1, "statements"
        if floor > 0:
            return (ends[0] + 1 if ends else place), "characters"
        return 0, ""

    def _forward(self, start: int, stop: int) -> Tuple[int, str]:
        """Where the reach forward from start ends, before stop, and the kind of the row that ended it ("")"""
        ceiling = min(stop, start + self._characters)
        ends = self._ends(start, ceiling)
        if len(ends) > self._statements:
            return ends[self._statements - 1] + 1, "statements"
        if ceiling < stop:
            return (ends[-1] + 1 if ends else start), "characters"
        return stop, ""

    def _cut(self, kind: str, at: int) -> Held:
        """The reach ended before the scope did: its record said once (the log and the check in hand)"""
        if self._newlines is None:
            self._newlines = [found.start() for found in re.finditer("\n", self._masked)]
        line = bisect.bisect_left(self._newlines, at) + 1
        # each kind written as a constant, which tests/test_expansion_budgets.py reads to see every kind of the row said
        if kind == "statements":
            record = over_budget_cut(self._shown, "local values", _NOT_KNOWN, kind="statements", at=line, own=True)
        else:
            record = over_budget_cut(self._shown, "local values", _NOT_KNOWN, kind="characters", at=line, own=True)
        say_cut(record)
        return Held(UNKNOWN, why=CUT)

    # ---------- the forms of a name ----------

    def _forms(self, name: str) -> tuple:
        """The grammar's forms compiled for name: (declarations, assignments, not followed), each assignment and
        change also as a member is named within its type"""
        if name not in self._compiled:
            grammar = self._grammar
            plain = r"\s*\.\s*".join(re.escape(part) for part in name.split(".")) + _NAME_END
            member = plain
            if grammar.member_prefix:
                bare = r"\s*\.\s*".join(re.escape(part) for part in name.lstrip("$").split(".")) + _NAME_END
                member = f"(?:{grammar.member_prefix}{bare}|{plain})"
            base = re.escape(name.split(".")[0]) + _NAME_END

            def made(patterns, text):
                return tuple(re.compile(pattern.replace("{name}", text)) for pattern in patterns)

            self._compiled[name] = (
                tuple((re.compile(form.pattern.replace("{name}", base)), form) for form in grammar.declarations),
                made(grammar.assignments, plain), made(grammar.assignments, member),
                made(grammar.not_followed, plain), made(grammar.not_followed, member))
        return self._compiled[name]

    def _value_end(self, start: int, stop: Optional[int] = None) -> int:
        """The end of the value that begins at start, at most stop: the ; or , of its statement at its own depth, a
        bracket that closes one it did not open, or (line_ends) a line break that no operator carries on"""
        masked, line_ends = self._masked, self._grammar.line_ends
        stop = min(len(masked), start + self._characters, len(masked) if stop is None else stop)
        depth = 0
        for found in _VALUE_STOPS.finditer(masked, start, stop):
            char, position = found.group(), found.start()
            if char in "([{":
                depth += 1
            elif char in ")]}":
                if not depth:
                    return position
                depth -= 1
            elif depth:
                continue
            elif char in ";,":
                return position
            elif line_ends and not self._carried_on(start, position, stop):
                return position
        return stop

    def _carried_on(self, start: int, position: int, stop: int) -> bool:
        """Whether the line break at position carries the statement on: the line ends in an operator, or the next
        line starts with a member access; a blank line carries on what the line break before it decided, so that
        each blank is read once"""
        masked = self._masked
        before = position - 1
        while before >= start and masked[before] in " \t\r":
            before -= 1
        if before >= start and masked[before] == "\n":
            return True
        after = position + 1
        while after < stop and masked[after] in " \t\r\n":
            after += 1
        if before < start or masked[before] in _CARRIES_ON:
            return True
        return after < stop and masked[after] in ".?"

    def _declarations(self, name: str, start: int, stop: int) -> List[_Found]:
        found = []
        for pattern, form in self._forms(name)[0]:
            for match in pattern.finditer(self._masked, start, stop):
                scope = self._closure_scope(match.start(), match.end()) if form.closure \
                    else self._scope_of(match.start(), match.end(), form)
                if scope is None:
                    continue
                declared = (match.group("type") or "").strip() if "type" in pattern.groupindex else ""
                value = None
                if "value" in pattern.groupindex and match.start("value") >= 0:
                    value = (match.start("value"), self._value_end(match.start("value"), scope.value_stop))
                member = not form.closure and scope.block >= 0 and scope.until == self._blocks.closes[scope.block] \
                    and self._head(scope.block, "member")
                found.append(_Found(match.start(), match.end(), scope.block, declared, value, member, scope.until))
        found.sort(key=lambda each: (each.start, -each.end))
        return [each for index, each in enumerate(found) if not index or found[index - 1].start != each.start]

    # ---------- the question ----------

    def values(self, name: str, place: int, start: Optional[int] = None) -> Held:
        """What name (a dotted name such as p.arguments is a target of its own, declared by its first part) holds at
        place (an offset of the masked source): counted backward from place, or, with start, forward from the first
        declaration of the name at or after start (where the family read a construction) up to place"""
        if self._blocks is None:
            self._build()
        if start is not None:
            return self._read_forward(name, place, start)
        floor, kind = self._back(place)
        found = self._declarations(name, floor, place)
        in_effect = [each for each in found if self._in_scope(each, place)]
        while in_effect and place < in_effect[-1].effect:  # the place is in the declaration's own value
            if self._grammar.bound_at_name:
                own = in_effect[-1]
                return Held(UNKNOWN, (), own.declared if "." not in name else "", IN_ITS_OWN_VALUE, own.start)
            in_effect.pop()  # its value reads the binding before it
        if in_effect:
            return self._held(name, in_effect[-1], in_effect[-1].start, place, found)
        if self._grammar.assignment_declares:
            # a bare name is the function's own (a member is named with member_prefix): its assignments are read,
            # and no member is searched for it
            function = self._function_of(self._blocks.innermost(place))
            first = self._header_starts[function] if function >= 0 else 0
            if first < floor:
                return self._cut(kind, place)
            return self._held(name, None, first, place, found)
        member = self._member_after(name, place, floor, kind)
        if member is not None:
            return member
        return self._cut(kind, place) if kind else Held(UNKNOWN, why=NOT_DECLARED)

    def _in_scope(self, declaration: _Found, place: int) -> bool:
        return self._holds(declaration.scope, place) and place < declaration.until

    def _member_after(self, name: str, place: int, floor: int, back: str) -> Optional[Held]:
        """A member declared after place in the type body around it (a field below the method that reads it), read
        within the reach; None where no type body holds place or none declares the name"""
        if not self._grammar.member_heads:
            return None
        body = self._blocks.innermost(place)
        while body >= 0 and not self._head(body, "member"):
            body = self._blocks.parents[body]
        if body < 0:
            return None
        ceiling, kind = self._forward(place, self._blocks.closes[body])
        member = [each for each in self._declarations(name, place, ceiling) if each.member and each.scope == body]
        if not member:
            return self._cut(kind, place) if kind else None
        if self._blocks.opens[body] < floor:
            return self._cut(back, place)
        return self._held(name, member[0], self._blocks.opens[body], place, self._declarations(name, floor, place))

    def _read_forward(self, name: str, place: int, start: int) -> Held:
        ceiling, _ = self._forward(start, place)
        declared = self._declarations(name, start, ceiling)
        if not declared:
            return Held(UNKNOWN, why=NOT_DECLARED)
        first = declared[0]
        stop = min(place, self._blocks.closes[first.scope] if first.scope >= 0 else len(self._masked))
        ceiling, kind = self._forward(first.start, stop)
        if kind:
            return self._cut(kind, first.start)
        return self._held(name, first, first.start, stop, self._declarations(name, first.start, stop))

    def _held(self, name: str, declaration: Optional[_Found], first: int, stop: int, found: List[_Found]) -> Held:
        """The givings of the binding of declaration (None: the function's, for a grammar whose assignments declare)
        between first and stop"""
        _, plain, as_member, changes, member_changes = self._forms(name)
        member = declaration is not None and declaration.member
        shadows = self._shadows(declaration, first, found)
        # Where assignments declare (PHP), a function nested in the binding's function has its own names
        function = None
        if self._grammar.assignment_declares:
            where = declaration.scope if declaration is not None else self._blocks.innermost(stop)
            function = self._function_of(where)
        # A dotted name (p.arguments) is a target of its own: its first part's declaration gives it no value or type
        own = declaration is not None and "." not in name
        values = [declaration.value] if own and declaration.value else []
        followed = True
        starts = [each.start for each in found]

        def theirs(position: int) -> bool:
            index = bisect.bisect_right(starts, position) - 1
            if index >= 0 and found[index].end > position:
                return False  # the name in a declaration, not an assignment
            index = bisect.bisect_right(shadows, (position, float("inf"))) - 1
            if index >= 0 and shadows[index][1] > position:
                return False
            return function is None or self._function_of(self._blocks.innermost(position)) == function

        for pattern in (as_member if member else plain):
            for match in pattern.finditer(self._masked, first, stop):
                if theirs(match.start()) and match.start("value") >= 0:
                    end = self._value_end(match.start("value"))
                    if end <= stop:  # an assignment whose value holds the place gives its value after it
                        values.append((match.start("value"), end))
        for pattern in (member_changes if member else changes):
            for match in pattern.finditer(self._masked, first, stop):
                if theirs(match.start()):
                    followed = False
        values = sorted(span for span in values if self._masked[span[0]:span[1]].strip() not in self._grammar.nulls)
        declared = declaration.declared if own else ""
        at = declaration.start if declaration is not None else -1
        if not followed:
            return Held(UNKNOWN, tuple(values), declared, NOT_FOLLOWED, at)
        if values:
            return Held(VALUES, tuple(values), declared, "", at)
        if declared:
            return Held(TYPE, (), declared, "", at)
        return Held(UNKNOWN, (), "", NO_VALUE, at)

    def _shadows(self, declaration: Optional[_Found], first: int, found: List[_Found]) -> List[Tuple[int, int]]:
        """The stretches where the name is another binding than declaration's: from each later declaration to the end
        of its scope, merged"""
        stretches = []
        for each in found:
            if each.start > first and each != declaration:
                stretches.append((each.start, each.until))
        merged: List[Tuple[int, int]] = []
        for start, end in sorted(stretches):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        return merged
