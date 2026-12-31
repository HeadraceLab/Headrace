"""The dangerous Rust calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source: the
process Command types by each file's use declarations and scopes, a shell with its flag through argument chains, and
the mixin with _rust_calls and _rust_runs_with_a_flag. Split out of checkers/patterns.py unchanged; checkers/patterns
re-exports every name."""

import bisect
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..base import Violation, line_at, newline_offsets
from .common import _GO_SHELLS, _GO_SHELL_FLAGS, _GO_SHELL_SUGGESTION, _RUST_BRACES, _go_arguments, _go_bracket_spans


# Built-in Rust calls, found on the masked source (source_masking.mask_source) with the names each file's use
# declarations bind (see _rust_bindings): the crates whose process module has a Command type that runs a program
_RUST_PROCESS_MODULES = ("std::process", "tokio::process", "async_std::process", "smol::process")
_RUST_COMMAND_TYPES = tuple(f"{module}::Command" for module in _RUST_PROCESS_MODULES) + ("async_process::Command",)
_RUST_SUGGESTIONS = {"Command with a shell": _GO_SHELL_SUGGESTION, "libc::system": "use std::process::Command"}
# use declarations (and pub use), the tree up to its ; (a tree longer than this is not read): found by _rust_use_lists
_RUST_USE_HEAD = re.compile(r"(?<![\w:])use\s")
_RUST_USE_LONGEST = 4000
_BLANKS = re.compile(r"\s*")
_RUST_NOT_AFTER = r"(?<![\w:])"
# A Rust string literal: "..." without escapes, or a raw string r"..." / r#"..."#
_RUST_STRING = re.compile(r'"([^"\\\n]*)"|r(#*)"([^\n]*?)"\2')
# A method call in a chain: .name( (with turbofish type arguments)
_RUST_CHAIN_CALL = re.compile(r"\s*\.\s*(\w+)\s*(?:::\s*<[^<>()\n]{0,200}>\s*)?\(")
_RUST_CHAIN_LIMIT = 32
# The start of a list in the first argument of .args(...): [...], &[...], vec![...], &vec![...]
_RUST_LIST_START = re.compile(r"\s*(?:&\s*)?(?:vec\s*!\s*)?\[")  # blanks around the & read once each (N-10)
# let name = ... right before a Command::new, for the calls made later on that name
_RUST_LET = re.compile(r"\blet\s+(?:mut\s+)?(\w+)\s*(?::[^=;{}]{0,200})?=\s*$")
_RUST_ARG_CALL = re.compile(r"(?<![\w.:])(\w+)\s*\.\s*(args?)\s*\(")
_RUST_LET_NAME = re.compile(r"\blet\s+(?:mut\s+)?(\w+)\b")


class _RustScopes:
    """Where the value a let binds can be reached: up to the end of the brace block that holds the binding, and not
    past a later let of the same name whose innermost block holds the place (a shadowing binding in the binding's own
    block or in a block around the place; one inside a nested block that closed before the place shadows nothing
    there). Built in one pass over the masked source, the first time it is asked; each question then takes binary
    searches."""

    def __init__(self, masked: str):
        self._masked = masked
        self._braces: Optional[List[int]] = None

    def _build(self) -> None:
        self._braces, self._inner, closes = [], [], {}
        stack: List[int] = []
        for match in _RUST_BRACES.finditer(self._masked):
            if match.group() == "{":
                stack.append(match.start())
            elif stack:
                closes[stack.pop()] = match.start()
            self._braces.append(match.start())
            self._inner.append(stack[-1] if stack else -1)
        self._closes = closes
        self._lets: Dict[str, List[int]] = {}
        for match in _RUST_LET_NAME.finditer(self._masked):
            self._lets.setdefault(match.group(1), []).append(match.start())

    def _block(self, position: int) -> Tuple[int, int]:
        """(the offset of the { of the innermost block that holds position, -1 for the file; the offset of its })"""
        index = bisect.bisect_right(self._braces, position) - 1
        opening = self._inner[index] if index >= 0 else -1
        return opening, self._closes.get(opening, len(self._masked))

    def end_of(self, position: int) -> int:
        """The offset of the } that closes the block holding position (the end of the source for the file)"""
        if self._braces is None:
            self._build()
        return self._block(position)[1]

    def reaches(self, name: str, position: int, place: int) -> bool:
        """Whether the value bound to name just before position is the one name means at place (after position)"""
        if self._braces is None:
            self._build()
        if place >= self._block(position)[1]:
            return False
        rebinds = self._lets.get(name, [])
        for index in range(bisect.bisect_right(rebinds, position), bisect.bisect_left(rebinds, place)):
            opening, closing = self._block(rebinds[index])
            if opening < place < closing:
                return False
        return True


def _rust_use_bindings(tree: str) -> List[Tuple[str, str]]:
    """(path, bound name) for each item of a Rust use tree, groups expanded in one pass: a::{b as c, d::{self, e}, *}
    -> (a::b, c), (a::d, d), (a::d::e, e), (a::*, *); a leading :: and r# are dropped"""
    tree = "".join(re.sub(r"\s+as\s+", "@", tree).split()).replace("r#", "")
    found: List[Tuple[str, str]] = []
    prefixes = [""]
    current: List[str] = []

    def join(prefix: str, item: str) -> str:
        return f"{prefix}::{item}" if prefix and item else prefix or item

    def emit() -> None:
        item = "".join(current)
        current.clear()
        if not item:
            return
        path, _, alias = item.partition("@")
        path = prefixes[-1] if path == "self" else join(prefixes[-1], path)
        path = path[2:] if path.startswith("::") else path
        if path:
            found.append((path, alias or path.rsplit("::", 1)[-1]))

    for char in tree:
        if char == "{":
            head = "".join(current)
            current.clear()
            prefixes.append(join(prefixes[-1], head[:-2] if head.endswith("::") else head))
        elif char == ",":
            emit()
        elif char == "}":
            emit()
            if len(prefixes) > 1:
                prefixes.pop()
        else:
            current.append(char)
    emit()
    return found


def _rust_bindings(masked: str) -> Tuple[Set[str], Set[str], Set[str]]:
    """The names a Rust file's use declarations bind (as found on its masked source): the names of a Command type of
    _RUST_COMMAND_TYPES (its alias, or Command for a group item or a glob of its module), the names of a process
    module of _RUST_PROCESS_MODULES, and the names of libc::system; a glob does not bind a name the file declares
    itself (a type Command, a fn system)"""
    commands: Set[str] = set()
    modules: Set[str] = set()
    systems: Set[str] = set()
    globs: Set[str] = set()
    for tree in _rust_use_lists(masked):
        for path, bound in _rust_use_bindings(tree):
            if path.endswith("::*"):
                globs.add(path[:-3])
            elif path in _RUST_COMMAND_TYPES:
                commands.add(bound)
            elif path in _RUST_PROCESS_MODULES:
                modules.add(bound)
            elif path == "libc::system":
                systems.add(bound)
    if globs:
        from ...rust_symbols import rust_symbols
        symbols = rust_symbols(masked, masked)
        if any(module in globs for module in _RUST_PROCESS_MODULES) or "async_process" in globs:
            if not any(declared.name == "Command" for declared in symbols.types):
                commands.add("Command")
        if "libc" in globs and not any(function.name == "system" for function in symbols.functions):
            systems.add("system")
    return commands, modules, systems


def _rust_use_lists(masked: str) -> Iterable[str]:
    """The tree of each use declaration of a masked Rust source, as the pattern use\\s+([^;]{1,_RUST_USE_LONGEST}); found
    it, in one pass (N-10: that pattern split the blanks after use between \\s+ and the tree, and read each split up to
    the cap). At a use and its blanks, the tree runs to the first ; after them: the blanks are all taken when the text
    after them is 1 to _RUST_USE_LONGEST characters long; when the ; follows the blanks at once, the tree is their last
    character if there are two or more; otherwise there is no declaration there"""
    position, semicolon = 0, -1
    while True:
        head = _RUST_USE_HEAD.search(masked, position)
        if head is None:
            return
        start = head.start() + 3  # the blanks after use
        if semicolon < start:
            semicolon = masked.find(";", start)
            if semicolon < 0:
                return
        blanks = _BLANKS.match(masked, start, semicolon).end()
        if 1 <= semicolon - blanks <= _RUST_USE_LONGEST:
            yield masked[blanks:semicolon]
            position = semicolon + 1
        elif semicolon == blanks and blanks - start >= 2:
            yield masked[semicolon - 1:semicolon]
            position = semicolon + 1
        else:
            position = head.start() + 1


def _rust_literal(argument: str) -> Optional[str]:
    """The text of an argument that is a single Rust string literal ("..." without escapes, or a raw string), or
    None"""
    match = _RUST_STRING.fullmatch(argument)
    if match is None:
        return None
    return match.group(1) if match.group(1) is not None else match.group(3)


def _rust_passes_a_shell_flag(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], method: str,
                              opening: int) -> bool:
    """Whether the .arg( / .args( call whose ( is at opening passes -c, /c or /C first: the argument of .arg, the
    first element of the list given to .args"""
    arguments = _go_arguments(code, spans, opening)
    if not arguments:
        return False
    if method == "arg":
        return _rust_literal(arguments[0]) in _GO_SHELL_FLAGS
    listed = _RUST_LIST_START.match(masked, opening + 1)
    if listed is None:
        return False
    elements = _go_arguments(code, spans, listed.end() - 1)
    return bool(elements) and _rust_literal(elements[0]) in _GO_SHELL_FLAGS


class _RustCalls:
    """The dangerous Rust calls of ForbiddenPatternChecker (split out of the class body unchanged)"""

    def _rust_calls(self, code: str, masked: str, file_path: str) -> Iterable[Tuple[int, Tuple[int, int], Violation]]:
        """Rust: a Command whose program is a shell and whose first argument is -c, /c or /C (in the chain of calls on
        Command::new(...), or for let name = Command::new(...); the first .arg / .args call on that name), and
        libc::system. The names come from the file's use declarations (_rust_bindings), or are written out in full
        (std::process::Command, libc::system), so clap's Command or a type of the crate's own is not reported."""
        commands, modules, systems = _rust_bindings(masked)
        references = [r"(?:::\s*)?" + r"\s*::\s*".join(map(re.escape, path.split("::")))
                      for path in _RUST_COMMAND_TYPES]
        references += [re.escape(name) + r"\s*::\s*Command" for name in sorted(modules)]
        references += [re.escape(name) for name in sorted(commands)]
        newlines = newline_offsets(masked)
        spans = _go_bracket_spans(masked)
        hits: Dict[int, str] = {}
        arg_calls: Dict[str, List[Tuple[int, str, int]]] = {}
        for match in _RUST_ARG_CALL.finditer(masked):
            arg_calls.setdefault(match.group(1), []).append((match.start(), match.group(2), match.end() - 1))
        scopes = _RustScopes(masked)
        new = re.compile(_RUST_NOT_AFTER + r"(?:" + "|".join(references) + r")\s*::\s*new\s*\(")
        for match in new.finditer(masked):
            opening = match.end() - 1
            arguments = _go_arguments(code, spans, opening)
            if not arguments or _rust_literal(arguments[0]) not in _GO_SHELLS:
                continue
            if self._rust_runs_with_a_flag(code, masked, spans, arg_calls, scopes, match.start(), opening):
                hits.setdefault(match.start(), "Command with a shell")
        system = (r"(?:::\s*)?libc\s*::\s*system" + "".join("|" + re.escape(name) for name in sorted(systems)))
        for match in re.finditer(_RUST_NOT_AFTER + r"(?:" + system + r")\s*\(", masked):
            hits.setdefault(match.start(), "libc::system")
        for pos, name in hits.items():
            line = line_at(newlines, pos)
            yield line, (0, pos), self._violation(name, line, file_path, _RUST_SUGGESTIONS[name])

    @staticmethod
    def _rust_runs_with_a_flag(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]],
                               arg_calls: Dict[str, List[Tuple[int, str, int]]], scopes: "_RustScopes", start: int,
                               opening: int) -> bool:
        """Whether the first .arg / .args call on the Command::new whose ( is at opening passes a shell flag: in the
        call chain that follows it (other calls, such as .env or .current_dir, skipped), or, when the expression ends
        the statement let name = ...;, in the first such call on name after it (arg_calls: name -> its .arg / .args
        calls in source order) within the brace block of the binding and before a later let of the same name
        (scopes)"""
        position = spans[opening][0] + 1
        for _ in range(_RUST_CHAIN_LIMIT):
            call = _RUST_CHAIN_CALL.match(masked, position)
            if call is None or call.end() - 1 not in spans:
                break
            if call.group(1) in ("arg", "args"):
                return _rust_passes_a_shell_flag(code, masked, spans, call.group(1), call.end() - 1)
            position = spans[call.end() - 1][0] + 1
        if not masked[position:position + 200].lstrip().startswith(";"):
            return False
        bound = _RUST_LET.search(masked, max(0, start - 300), start)
        if bound is None:
            return False
        calls = arg_calls.get(bound.group(1), [])
        # The first .arg or .args call on the value the binding holds (a call on a shadowing binding is that one's)
        for call_start, method, call_opening in calls[bisect.bisect_left(calls, (position,)):]:
            if scopes.reaches(bound.group(1), position, call_start):
                return _rust_passes_a_shell_flag(code, masked, spans, method, call_opening)
            if call_start >= scopes.end_of(position):
                break
        return False

    def _found_rust(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                    tree=None) -> Tuple[List[tuple], List[str]]:
        """check for Rust: the dangerous calls (when they are switched on) and the masked lines the custom patterns
        read"""
        found: List[tuple] = []
        # Line, block (nested) and doc comments and the contents of string, raw-string, byte-string and char
        # literals become spaces, a lone CR becomes a line break, offsets stay (source_masking.mask_source)
        from ...js_masking import normalize_lone_cr
        from ...source_masking import mask_source
        masked = mask_source(code, "rust")
        if self.dangerous_calls:
            found.extend(self._rust_calls(normalize_lone_cr(code), masked, file_path))
        lines = masked.split("\n") if customs else []
        return found, lines
