"""
Swift package manifests - a bounded, literal read of one Package.swift: the package name, its products and its
targets with their kinds, paths, dependencies and source settings, read from the masked text without evaluating it

Moved unchanged out of swift_packages, which re-exports every name and builds the module model from what this reads.
It imports only source_masking and budgets (the bound on what its bindings expand to) from Headrace: no file
system.
"""
import bisect
import re
from typing import Dict, List, Optional, Set, Tuple

from .budgets import ExpansionBudget, ExpansionTooLarge
from .repository_files import FILE_KINDS
from .source_masking import mask_source, newline_offsets


# A manifest is read up to this many bytes (characters, for text given as a string); a longer one reads as empty: its
# read cap, held in line R-C's table of file kinds (one number, one home)
_MAX_MANIFEST_BYTES = FILE_KINDS["swift_manifest"].cap
# Brackets nested deeper than this end the read of a manifest (the targets complete so far are kept)
_MAX_NESTING = 256
# The target calls of a manifest and the product calls; .plugin( is a product when it has a targets: argument
TARGET_KINDS = ("target", "executableTarget", "testTarget", "macro", "plugin", "systemLibrary", "binaryTarget")
PRODUCT_KINDS = ("library", "executable", "plugin")
# The dependency calls an array item may be, with the prefix each is recorded with (product: has its own form)
_DEPENDENCY_CALLS = {"target": "target:", "byName": "byName:", "product": "product:"}
_OPENERS = {"(": ")", "[": "]", "{": "}"}
_CLOSERS = frozenset(_OPENERS.values())
# The tokens of a masked manifest: identifiers, the directives (an #if or #elseif line is skipped to its end, so its
# condition is no token), a string's opening quote and the punctuation the reader reads (an assignment = alone, never
# part of ==, !=, <= or >=); everything else is passed over
_MANIFEST_TOKEN = re.compile(r'[^\W\d]\w{0,255}|#(?:if|elseif|else|endif)\b|"|\+=|(?<![=!<>])=(?!=)|[()\[\]{},:.]')
# The tokens that end a value: an argument label right after one starts a new argument (the comma before it stood in
# another #if branch)
_VALUE_ENDS = frozenset({")", "]", "}", "str"})


# ---------- the manifest reader ----------

def _empty_manifest() -> Dict:
    return {"name": "", "products": {}, "targets": {}}


def _manifest_tokens(text: str, boundaries: Optional[Set[int]] = None) -> List[Tuple[str, Optional[str]]]:
    """(kind, value) of each token of a manifest: ("id", name), ("str", the text of a string literal, None for a
    string that is no literal: one with an interpolation hole or one left open), or (punctuation, None). One pass over
    the masked text: a string is skipped to its closing quote (found in the masked text, where the string's text is
    blank) and its text taken from the raw text at the same span; an #if or #elseif line to its end. boundaries, when
    given, receives the index of the token after each directive (the start of an #if branch or of what follows it)"""
    masked = mask_source(text, "swift")
    if len(masked) != len(text):
        return []
    newlines = newline_offsets(masked)
    tokens: List[Tuple[str, Optional[str]]] = []
    skip = 0
    for match in _MANIFEST_TOKEN.finditer(masked):
        start = match.start()
        if start < skip:
            continue
        word = match.group()
        if word == '"':
            if masked.startswith('"""', start):
                close = masked.find('"""', start + 3)
                skip = len(masked) if close < 0 else close + 3
                tokens.append(("str", None))
                continue
            close = masked.find('"', start + 1)
            # The end of the line (a single-line string never crosses it)
            at = bisect.bisect_right(newlines, start)
            end = newlines[at] if at < len(newlines) else len(masked)
            if close < 0 or close > end:
                skip = end
                tokens.append(("str", None))
                continue
            skip = close + 1
            inside = masked[start + 1:close]
            tokens.append(("str", text[start + 1:close] if not inside.strip() else None))
        elif word[0] == "#":
            if boundaries is not None:
                boundaries.add(len(tokens))
            if word in ("#if", "#elseif"):
                at = bisect.bisect_right(newlines, start)
                skip = newlines[at] if at < len(newlines) else len(masked)
        elif word[0].isalpha() or word[0] == "_":
            tokens.append(("id", word))
        else:
            tokens.append((word, None))
    return tokens


def _bracket_pairs(tokens: List[Tuple[str, Optional[str]]]) -> Tuple[List[int], int]:
    """(the index of the token closing each opening bracket, len(tokens) for one left open; the number of tokens
    read): one pass with one stack; a closing bracket that does not match the innermost open one is ignored, and
    brackets nested deeper than _MAX_NESTING end the read there"""
    pairs = [-1] * len(tokens)
    stack: List[int] = []
    count = len(tokens)
    for number, (kind, _) in enumerate(tokens):
        if kind in _OPENERS:
            if len(stack) >= _MAX_NESTING:
                count = number
                break
            stack.append(number)
        elif kind in _CLOSERS and stack and _OPENERS[tokens[stack[-1]][0]] == kind:
            pairs[stack.pop()] = number
    for number in stack:
        pairs[number] = count
    return pairs, count


class _Manifest:
    """One read of a manifest's tokens (see read_package_manifest)"""

    def __init__(self, tokens, pairs, count, boundaries=frozenset()):
        self.tokens, self.pairs, self.count = tokens, pairs, count
        # The tokens that start an #if branch or follow one (see _manifest_tokens)
        self.boundaries = boundaries
        # {name: opening bracket} of the top-level array bindings (see _bindings), which a dependencies: value names
        self.arrays: Dict[str, int] = {}
        # What the bound arrays give the targets, written out in each target, may not be more than the manifest could
        # hold (budgets.TABLE, "swift bound arrays"; repair line R-E, 15-2)
        self.budget = ExpansionBudget("swift bound arrays", held=FILE_KINDS["swift_manifest"].cap)  # its read cap

    def arguments(self, opening: int) -> Dict[str, Tuple[int, int]]:
        """{label: (first token, end) of its value} of the labelled arguments of the call or array whose bracket
        opens at opening (the first of a label wins; see every_argument); nested brackets are passed over whole"""
        return {label: spans[0] for label, spans in self.every_argument(opening).items()}

    def every_argument(self, opening: int) -> Dict[str, List[Tuple[int, int]]]:
        """{label: [(first token, end) of each value, in order]} of the labelled arguments of the call or array whose
        bracket opens at opening; an argument ends at a comma or where a label follows a value directly (the comma
        stood in another #if branch, whose directive is no token): after a closing bracket or a string, or after an
        identifier when a directive stands between them (leftover row 15, review L3: a bound value such as
        dependencies: deps)"""
        found: Dict[str, List[Tuple[int, int]]] = {}
        end = min(self.pairs[opening], self.count)
        start = number = opening + 1
        while number < end:
            kind = self.tokens[number][0]
            if kind in _OPENERS:
                number = self.pairs[number] + 1
                continue
            if kind == ",":
                self._argument(found, start, number)
                start = number + 1
            elif kind == "id" and number > start and number + 1 < end and self.tokens[number + 1][0] == ":" and \
                    (self.tokens[number - 1][0] in _VALUE_ENDS or number in self.boundaries):
                self._argument(found, start, number)
                start = number
            number += 1
        self._argument(found, start, end)
        return found

    def _argument(self, found, start, end) -> None:
        if end - start >= 3 and self.tokens[start][0] == "id" and self.tokens[start + 1][0] == ":":
            found.setdefault(self.tokens[start][1], []).append((start + 2, end))

    def items(self, opening: int) -> List[Tuple[int, int]]:
        """(first token, end) of each item of the array whose bracket opens at opening"""
        found = []
        end = min(self.pairs[opening], self.count)
        start = number = opening + 1
        while number < end:
            kind = self.tokens[number][0]
            if kind in _OPENERS:
                number = self.pairs[number] + 1
                continue
            if kind == ",":
                found.append((start, number))
                start = number + 1
            number += 1
        found.append((start, end))
        return [(first, last) for first, last in found if last > first]

    def string(self, span: Optional[Tuple[int, int]]) -> Optional[str]:
        """The text of a value that is exactly one string literal; None for any other value"""
        if span is None or span[1] - span[0] != 1 or self.tokens[span[0]][0] != "str":
            return None
        return self.tokens[span[0]][1]

    def array(self, span: Optional[Tuple[int, int]]) -> Optional[int]:
        """The opening bracket of a value that is exactly one array literal; None for any other value"""
        if span is None or self.tokens[span[0]][0] != "[" or self.pairs[span[0]] != span[1] - 1:
            return None
        return span[0]

    def strings(self, span: Optional[Tuple[int, int]]) -> Optional[List[str]]:
        """The string literals of an array value (its other items skipped); None for a value that is no array"""
        opening = self.array(span)
        if opening is None:
            return None
        return [text for text in (self.string(item) for item in self.items(opening)) if text is not None]

    def call(self, first: int, last: int) -> Optional[Tuple[str, int]]:
        """(name, opening parenthesis) of an item that is exactly one call .name(...)"""
        if last - first >= 4 and self.tokens[first][0] == "." and self.tokens[first + 1][0] == "id" and \
                self.tokens[first + 2][0] == "(" and self.pairs[first + 2] == last - 1:
            return self.tokens[first + 1][1], first + 2
        return None

    def all_strings(self, spans: List[Tuple[int, int]]) -> Optional[List[str]]:
        """The string literals of the array values of one label given more than once (in #if branches), each once;
        None when no value is an array"""
        found = [self.strings(span) for span in spans]
        if all(value is None for value in found):
            return None
        return list(dict.fromkeys(text for value in found if value is not None for text in value))

    def dependencies(self, span: Optional[Tuple[int, int]]) -> List[str]:
        """The dependencies of an array value as written: "Name", target:Name, byName:Name, product:<package>/Name;
        any other item (a let helper, a call of another kind) is skipped; a value that is one identifier naming a
        top-level array binding reads that array (leftover row 15; one level, as for targets:)"""
        opening = self.array(span)
        bound = False
        if opening is None and span is not None and span[1] - span[0] == 1 and self.tokens[span[0]][0] == "id":
            opening = self.arrays.get(self.tokens[span[0]][1])
            bound = opening is not None
        found: List[str] = []
        for first, last in self.items(opening) if opening is not None else ():
            text = self.string((first, last))
            if text is not None:
                found.append(text)
                continue
            called = self.call(first, last)
            if called is None or called[0] not in _DEPENDENCY_CALLS:
                continue
            arguments = self.arguments(called[1])
            name = self.string(arguments.get("name"))
            if not name:
                continue
            if called[0] == "product":
                found.append(f"product:{self.string(arguments.get('package')) or ''}/{name}")
            else:
                found.append(_DEPENDENCY_CALLS[called[0]] + name)
        if bound:
            self.budget.spend(sum(len(item) for item in found))
        return found


def _read_calls(tokens: List[Tuple[str, Optional[str]]], count: int, pairs: List[int], read: _Manifest,
                regions: List[Tuple[int, int, int]], region: int, found: Dict,
                declarations: List[Tuple[int, int, int, str]]) -> None:
    """The walk over the calls of a manifest (read_package_manifest, second phase): the name of the Package( call
    and the products go into found, the target calls that declare a target into declarations"""
    # The end of the target or product call the walk is inside (calls in it are no declarations)
    inside = -1
    for number in range(count):
        kind, value = tokens[number]
        if kind != "id" or number + 1 >= count or tokens[number + 1][0] != "(":
            continue
        opening = number + 1
        dotted = number > 0 and tokens[number - 1][0] == "."
        if value == "Package" and not dotted:
            # The Package( call may be left open: its name is read all the same
            if not found["name"]:
                found["name"] = read.string(read.arguments(opening).get("name")) or ""
            continue
        if pairs[opening] >= count or not dotted or number < inside or (value not in TARGET_KINDS and value not in PRODUCT_KINDS):
            continue
        arguments = read.every_argument(opening)
        product = value in PRODUCT_KINDS and (value != "plugin" or "targets" in arguments)
        while region < len(regions) and regions[region][1] <= number:
            region += 1
        if not product and not (region < len(regions) and regions[region][0] <= number):
            continue  # a target call outside targets: and the appending statements (a let helper's dependency)
        inside = pairs[opening]
        if product:
            name = read.string(arguments.get("name", [None])[0])
            if name:
                found["products"].setdefault(name, read.strings(arguments.get("targets", [None])[0]) or [])
        else:
            place = regions[region][2]
            declarations.append((place if place != regions[region][0] else number, number, opening, value))


def _read_targets(read: _Manifest, found: Dict, declarations: List[Tuple[int, int, int, str]]) -> None:
    """The targets of a manifest from their declarations, in the order they are read, the first of a name
    winning (read_package_manifest, third phase), into found"""
    declarations.sort()
    read_openings: Set[int] = set()  # review round 1 H3: a call named many times is read once (first wins anyway)
    for _, _, opening, value in declarations:
        if opening in read_openings:
            continue
        read_openings.add(opening)
        arguments = read.every_argument(opening)
        first = {label: spans[0] for label, spans in arguments.items()}
        name = read.string(first.get("name"))
        if not name or name in found["targets"]:
            continue
        found["targets"][name] = {
            "kind": value, "path": read.string(first.get("path")),
            "dependencies": list(dict.fromkeys(item for span in arguments.get("dependencies", ())
                                               for item in read.dependencies(span))),
            "exclude": read.all_strings(arguments.get("exclude", [])) or [],
            "sources": read.all_strings(arguments.get("sources", []))}


def read_package_manifest(text: str) -> Dict:
    """What a Package.swift says literally, without evaluating it: {"name": the name: of the Package( call ("" when none
    is a literal), "products": {product: [its targets]}, "targets": {target: {"kind", "path", "exclude", "sources",
    "dependencies"}}}, in the order written.

    The masked manifest (comments blanked, string text taken from the raw text at the masked string's span) is read once
    as tokens, with one pass pairing the brackets. Every target call .target(, .executableTarget(, .testTarget(,
    .macro(, .plugin(, .systemLibrary(, .binaryTarget( (also written Target.target( and the like) and every product call
    .library(, .executable(, .plugin( (a .plugin( call with a targets: argument is a product, else a target) is read
    where it declares a target (inside the targets: argument of Package(, or appended later with
    package.targets.append(contentsOf: [...]), .append(...) or package.targets += [...]; a target call anywhere else,
    such as a .target(name:) dependency in a let helper, is none; follow-up item 11: a bare identifier item there that
    names a top-level let or var bound to one target call is read as that call in its place, and a value that is one
    identifier naming a top-level array binding reads that array in its place, see _bindings), in any #if branch (every
    branch is read, and the first declaration of a name wins); a product call is read wherever it stands; neither inside
    another target or product call (a dependency .target(name:), a plugin usage). Inside each call: name: (a target or
    product whose name: is no string literal is not recorded), path: (None unless a string literal), exclude: and
    sources: (the string literals of an array, a label given in two #if branches without a comma between them read in
    both and merged; sources None when absent or no array), dependencies: (as written, merged likewise: "Name",
    target:Name, byName:Name, product:<package>/<name>, the package empty when not given; other items such as a let
    helper are skipped; a value that is one identifier naming a top-level array binding reads that array) and, for a
    product, targets:. A value followed by anything (a concatenation, a ternary) is no literal. The local dependencies
    (local_dependencies, only when there is one): [name or "", path] of each .package( call whose path: is a string
    literal. let helpers, loops, traits: and conditions are not evaluated. A call whose parentheses never close is not
    read (the targets complete before it are kept), and brackets nested deeper than _MAX_NESTING end the read. Text
    longer than _MAX_MANIFEST_BYTES reads as empty, and so does one whose bound arrays, written out in each target that
    names them, would give the targets more than _MAX_MANIFEST_BYTES characters of dependencies (over_budget True:
    budgets.TABLE, "swift bound arrays"). Linear in the length of the text; no recursion."""
    found = _empty_manifest()
    if not isinstance(text, str) or len(text) > _MAX_MANIFEST_BYTES:
        return found
    tokens = _manifest_tokens(text, boundaries := set())
    pairs, count = _bracket_pairs(tokens)
    read = _Manifest(tokens, pairs, count, boundaries)
    calls, arrays = _bindings(read)
    read.arrays = arrays
    regions = _target_regions(read, arrays)
    region = 0
    # (place, token, opening, kind) of each target declaration: place orders the declarations as they are read (a
    # call in an array that targets: names by its binding is read at the place of that name)
    declarations: List[Tuple[int, int, int, str]] = []
    for start, end, place in regions:
        for first, last in read.items(start):
            bound = calls.get(tokens[first][1]) if last - first == 1 and tokens[first][0] == "id" else None
            if bound is not None:
                declarations.append((place if place != start else first, first, bound[0], bound[1]))
    _read_calls(tokens, count, pairs, read, regions, region, found, declarations)
    try:
        _read_targets(read, found, declarations)
    except ExpansionTooLarge:
        return {**_empty_manifest(), "over_budget": True}
    local = _local_dependencies(read)
    if local:
        found["local_dependencies"] = local
    return found


def _local_dependencies(read: _Manifest) -> List[List[str]]:
    """[name ("" without one), path] of every .package( call with a path: string literal (.package(path:),
    .package(name:, path:)), each once, in the order written; a .package(url:) is none"""
    found: List[List[str]] = []
    seen: Set[Tuple[str, str]] = set()  # each once without a list search (repair line R-E)
    tokens = read.tokens
    for number in range(1, read.count - 1):
        if tokens[number] != ("id", "package") or tokens[number - 1][0] != "." or tokens[number + 1][0] != "(" \
                or read.pairs[number + 1] >= read.count:
            continue
        arguments = read.arguments(number + 1)
        path = read.string(arguments.get("path"))
        item = [read.string(arguments.get("name")) or "", path]
        if path and (item[0], path) not in seen:
            seen.add((item[0], path))
            found.append(item)
    return found


def _bindings(read: _Manifest) -> Tuple[Dict[str, Tuple[int, str]], Dict[str, int]]:
    """The top-level let and var bindings a targets: region may name (follow-up item 11): ({name: (opening
    parenthesis, kind) of a binding to exactly one target call, .kind(...) or Qualifier.kind(...) with kind one of
    TARGET_KINDS (a .plugin( with a targets: argument is a product, no target)}, {name: opening bracket of a binding
    to an array literal}); an optional type annotation is passed over; the first binding of a name wins (every #if
    branch is read), and a reassignment without let or var is not read. One pass over the tokens outside every
    bracket; a binding inside a function or closure is passed over with its braces"""
    tokens, pairs, count = read.tokens, read.pairs, read.count
    calls: Dict[str, Tuple[int, str]] = {}
    arrays: Dict[str, int] = {}
    number = 0
    while number < count:
        kind, value = tokens[number]
        if kind in _OPENERS:
            number = pairs[number] + 1
            continue
        number += 1
        if kind != "id" or value not in ("let", "var") or number >= count or tokens[number][0] != "id":
            continue
        name = tokens[number][1]
        at = number + 1
        if at < count and tokens[at][0] == ":":
            # The type annotation: identifiers, dots and brackets up to the =
            at += 1
            while at < count and tokens[at][0] in ("id", ".", "[", "("):
                at = pairs[at] + 1 if tokens[at][0] in _OPENERS else at + 1
        if at >= count or tokens[at][0] != "=":
            number = at
            continue
        at += 1
        number = at
        if name in calls or name in arrays or at >= count:
            continue
        if tokens[at][0] == "[":
            if pairs[at] < count:
                arrays[name] = at
            continue
        if tokens[at][0] == ".":
            at += 1
        while at + 1 < count and tokens[at][0] == "id" and tokens[at + 1][0] == ".":
            at += 2
        if 0 < at and at + 1 < count and tokens[at - 1][0] == "." and tokens[at][0] == "id" and \
                tokens[at][1] in TARGET_KINDS and tokens[at + 1][0] == "(" and pairs[at + 1] < count and \
                not (tokens[at][1] == "plugin" and "targets" in read.every_argument(at + 1)):
            calls[name] = (at + 1, tokens[at][1])
    return calls, arrays


def _target_regions(read: _Manifest, arrays: Optional[Dict[str, int]] = None) -> List[Tuple[int, int, int]]:
    """The token spans that declare targets, sorted, as (start, end, place): the targets: argument of the Package(
    call, the array of each targets.append(contentsOf: [...]), the parentheses of each targets.append( of one target
    and the array of each targets += [...] (B-4); a value that is one identifier naming a top-level array binding
    (arrays, see _bindings) stands for that array (follow-up item 11). place is the token where the region is read:
    its start, or the identifier that names a bound array (an array named twice is read once, at its first name)"""
    tokens, pairs, count = read.tokens, read.pairs, read.count
    arrays = arrays or {}
    regions: Dict[int, Tuple[int, int, int]] = {}

    def add(start: int, end: int, place: int) -> None:
        if end - start == 1 and tokens[start][0] == "id":
            bound = arrays.get(tokens[start][1])
            if bound is None:
                return
            start, end = bound, min(pairs[bound], count)
        regions.setdefault(start, (start, end, place))

    for number in range(count):
        kind, value = tokens[number]
        if kind != "id" or number + 1 >= count:
            continue
        if value == "Package" and tokens[number + 1][0] == "(" and not (number > 0 and tokens[number - 1][0] == "."):
            for start, end in read.every_argument(number + 1).get("targets", ()):
                add(start, end, start)
        elif value == "targets" and number > 0 and tokens[number - 1][0] == ".":
            if number + 3 < count and tokens[number + 1][0] == "." and tokens[number + 2] == ("id", "append") and \
                    tokens[number + 3][0] == "(":
                contents = read.arguments(number + 3).get("contentsOf")
                if contents is not None:
                    add(contents[0], contents[1], contents[0])
                else:
                    add(number + 3, min(pairs[number + 3], count), number + 3)
            elif number + 2 < count and tokens[number + 1][0] == "+=":
                if tokens[number + 2][0] == "[":
                    add(number + 2, min(pairs[number + 2], count), number + 2)
                elif number + 3 <= count:
                    add(number + 2, number + 3, number + 2)
    return sorted(regions.values())
