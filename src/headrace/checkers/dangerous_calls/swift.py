"""The dangerous Swift calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source with
the modules each file imports (re-exports included): shells through Process and the C library, dynamic loading,
unarchivers, script evaluation, raw SQL, and the mixin with _swift_calls, _swift_reexports and _swift_processes.
Split out of checkers/patterns.py unchanged; checkers/patterns re-exports every name."""

import bisect
import re
from typing import Dict, Iterable, List, Optional, Tuple

from ..base import Violation, line_at, newline_offsets
from .common import _RUST_BRACES, _go_bracket_spans
from .swift_values import (  # noqa: F401  (re-exported: moved to swift_values)
    _swift_arguments, _swift_array, _swift_built, _swift_has_holes, _swift_labelled, _SWIFT_LITERAL, _swift_literal,
    _SWIFT_LITERAL_START, _SWIFT_NAMED_ARGUMENT, _swift_operands, _SWIFT_PLUS)


# The called name a Swift finding carries for ignore_names: the name (dotted, Glibc.system) at the finding's offset
_SWIFT_CALLED_NAME = re.compile(r"[A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*")


# Built-in Swift calls, found on the masked source (comments and the text of strings blanked, interpolation holes kept
# as code; source_masking.mask_source): the five kinds, their suggestions, and the modules whose import binds each form
_SWIFT_SHELL = "shell command"
_SWIFT_UNARCHIVER = "NSKeyedUnarchiver.unarchiveObject"
_SWIFT_DLOPEN = "dlopen"
_SWIFT_DYNAMIC = "dynamic code"
_SWIFT_SQL = "sqlite3 with built text"
_SWIFT_SUGGESTIONS = {
    _SWIFT_SHELL: "run the program directly through executableURL and arguments, without a shell, and validate every "
                  "argument",
    _SWIFT_UNARCHIVER: "use NSKeyedUnarchiver.unarchivedObject(ofClass:from:) with secure coding, or Codable",
    _SWIFT_DLOPEN: "load only libraries from a fixed, verified location, or link them at build time",
    _SWIFT_DYNAMIC: "remove the dynamic code; use a data format or a dispatch table",
    _SWIFT_SQL: "use a literal statement with sqlite3_bind parameters",
}
_SWIFT_FOUNDATION = frozenset({"Foundation", "AppKit", "UIKit", "Cocoa"})
_SWIFT_LIBC = frozenset({"Darwin", "Glibc", "Musl", "Android", "Bionic", "WASILibc", "Foundation"})
_SWIFT_SHELLS = frozenset({"/bin/sh", "/bin/bash", "/bin/zsh"})
_SWIFT_ENV = "/usr/bin/env"
_SWIFT_ENV_SHELLS = frozenset({"sh", "bash", "zsh"})
_SWIFT_SHELL_FLAG = "-c"
# The statements (non-empty ones) and the characters the forward scan from a Process() construction reads at most
_SWIFT_PROCESS_STATEMENTS = 64
_SWIFT_PROCESS_CHARACTERS = 4096
_SWIFT_NOT_AFTER = r"(?<![\w.])"
# A bare call of a C function (not after . or an identifier character), or one qualified by a binding module
# (Glibc.system(, C-5)
_SWIFT_BARE = re.compile(_SWIFT_NOT_AFTER + r"(?:(Darwin|Glibc|Musl|Android|Bionic|WASILibc|Foundation|SQLite3)\s*\.\s*)?"
                         r"(system|popen|dlopen|dlsym|sqlite3_exec|sqlite3_prepare(?:16)?(?:_v[23])?)\s*\(")
# The characters the look-back over an enum case list reads for one call at most (C-3)
_SWIFT_CASE_LOOK_BACK = 4096
_SWIFT_FOUNDATION_QUALIFIER = r"(?:Foundation\s*\.\s*)?"
_SWIFT_UNARCHIVER_CALL = re.compile(
    _SWIFT_NOT_AFTER + _SWIFT_FOUNDATION_QUALIFIER + r"NSKeyedUnarchiver\s*(?:\.\s*(?:unarchiveObject\s*\(\s*"
    r"(?:with|withFile)\s*:|unarchiveTopLevelObjectWithData\s*\()|\(\s*forReadingWith\s*:)")
# A Process() construction assigned to a variable or a property of self: let p = Process(), var p: Process = ...,
# self.task = Process()
_SWIFT_PROCESS = re.compile(
    _SWIFT_NOT_AFTER + r"(?:self\s*\.\s*)?([^\W\d]\w*)\s*(?::\s*" + _SWIFT_FOUNDATION_QUALIFIER
    + r"Process\s*(?:[?!]\s*)?)?=\s*" + _SWIFT_FOUNDATION_QUALIFIER + r"Process\s*(?:\.\s*init\s*)?\(\s*\)")
_SWIFT_PROCESS_STATIC = re.compile(
    _SWIFT_NOT_AFTER + _SWIFT_FOUNDATION_QUALIFIER + r"Process\s*\.\s*(launchedProcess|run)\s*\(")
_SWIFT_STATEMENT_STOP = re.compile(r"[\n;{}()\[\]]")
# URL(fileURLWithPath: and URL(filePath: (macOS 13)
_SWIFT_URL = re.compile(r"\s*" + _SWIFT_FOUNDATION_QUALIFIER + r"URL\s*\(\s*(?:fileURLWith|file)Path\s*:")
_SWIFT_URL_LABEL = re.compile(r"(?:fileURLWith|file)Path")
_SWIFT_NSEXPRESSION = re.compile(_SWIFT_NOT_AFTER + _SWIFT_FOUNDATION_QUALIFIER + r"NSExpression\s*\(\s*format\s*:")
_SWIFT_APPLESCRIPT = re.compile(_SWIFT_NOT_AFTER + _SWIFT_FOUNDATION_QUALIFIER + r"NSAppleScript\s*\(\s*source\s*:")
_SWIFT_JS_CONTEXT = re.compile(
    _SWIFT_NOT_AFTER + r"(?:self\s*\.\s*)?([^\W\d]\w*)\s*(?::\s*JSContext\s*(?:[?!]\s*)?)?=\s*JSContext\s*\(")
_SWIFT_EVALUATE_SCRIPT = re.compile(
    r"(?:(?<![\w.])JSContext\s*\(\s*\)|(?<![\w])([^\W\d]\w*))\s*(?:[?!]\s*)?\.\s*evaluateScript\s*\(")
_SWIFT_EVALUATE_JAVASCRIPT = re.compile(r"\.\s*(?:evaluateJavaScript|callAsyncJavaScript)\s*\(")
_SWIFT_EXCLUDED_MACROS = re.compile(r"#(?:selector|keyPath)\s*\(")
_SWIFT_FUNC_BEFORE = re.compile(r"(?<![\w.])(?:func|macro)\s*$")


def _ends_open(masked: str, low: int, stop: int):
    """Whether masked[low:stop] ends in an assignment whose value starts on the next line (C-4): its last character
    that is no blank is an = that is no part of ==, !=, <= or >=; None when it is all blanks"""
    k = stop
    while k > low and masked[k - 1].isspace():
        k -= 1
    if k == low:
        return None
    return masked[k - 1] == "=" and not (k >= 2 and masked[k - 2] in "=!<>")


def _statement_open(masked: str, start: int, open_until, stop: int) -> bool:
    """Whether the statement that starts at start ends at the line break at stop in an open assignment; open_until is
    where the statement was last found open (the start of its next line), or None: only the text after it is read,
    since blank lines keep it open (finding C09-13: the statement was read again from its start at each line)"""
    verdict = _ends_open(masked, start if open_until is None else open_until, stop)
    return verdict is True or (verdict is None and open_until is not None)


def _swift_program(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], start: int, end: int,
                   url: bool) -> Optional[str]:
    """The program a launchPath (a string literal) or an executableURL (URL(fileURLWithPath: <string literal>) or
    URL(filePath: <string literal>), url) value names, else None"""
    if not url:
        return _swift_literal(code, masked, start, end)
    match = _SWIFT_URL.match(masked, start, end)
    if match is None:
        return None
    opening = masked.index("(", match.start())
    arguments = _swift_arguments(masked, spans, opening)
    if not arguments or not _SWIFT_URL_LABEL.fullmatch(arguments[0][0] or "") or spans[opening][0] + 1 > end:
        return None
    return _swift_literal(code, masked, arguments[0][1], arguments[0][2])


def _swift_runs_a_shell(program: Optional[str], arguments: Optional[List[Optional[str]]], first: bool = False) -> bool:
    """Whether a program and its argument list run a shell with -c: the program /bin/sh, /bin/bash or /bin/zsh, or
    /usr/bin/env with sh, bash or zsh as its first argument, and -c among the arguments (the first argument after the
    program when first)"""
    if program is None or not arguments:
        return False
    if program == _SWIFT_ENV:
        if arguments[0] not in _SWIFT_ENV_SHELLS:
            return False
        arguments = arguments[1:]
    elif program not in _SWIFT_SHELLS:
        return False
    if first:
        return bool(arguments) and arguments[0] == _SWIFT_SHELL_FLAG
    return _SWIFT_SHELL_FLAG in arguments


def _swift_in_case_list(masked: str, position: int, closers: Dict[int, int], known: Dict[int, bool]) -> bool:
    """Whether the name at position is an item of an enum case list (case system(size: Double), case a, system(Int),
    a list continued after a comma on the next lines; C-3): walking back over the earlier items (an associated
    value list jumped over through closers, {closing: opening}) to the keyword case. known memoizes the verdict per
    item start, so every item is walked over once in all; a walk longer than _SWIFT_CASE_LOOK_BACK characters is
    read as no case list"""
    visited: List[int] = []
    place = position
    verdict = False
    while True:
        if place in known:
            verdict = known[place]
            break
        visited.append(place)
        index = place
        while index > 0 and masked[index - 1].isspace():
            index -= 1
        if position - index > _SWIFT_CASE_LOOK_BACK:
            break
        if index > 0 and masked[index - 1] == ",":
            index -= 1
            while index > 0 and masked[index - 1].isspace():
                index -= 1
            if index > 0 and masked[index - 1] == ")":
                opening = closers.get(index - 1)
                if opening is None:
                    break
                index = opening
                while index > 0 and masked[index - 1].isspace():
                    index -= 1
            start = index
            while start > 0 and (masked[start - 1].isalnum() or masked[start - 1] in "_`"):
                start -= 1
            if start == index:
                break
            place = start
            continue
        start = index
        while start > 0 and (masked[start - 1].isalnum() or masked[start - 1] == "_"):
            start -= 1
        verdict = masked[start:index] == "case" and (start == 0 or not (masked[start - 1].isalnum()
                                                                         or masked[start - 1] in "_."))
        break
    for item in visited:
        known[item] = verdict
    return verdict


def _swift_excluded_spans(masked: str, spans: Dict[int, Tuple[int, List[int]]]) -> List[Tuple[int, int]]:
    """The (start, end) of each #selector(...) and #keyPath(...), in source order"""
    found = []
    for match in _SWIFT_EXCLUDED_MACROS.finditer(masked):
        opening = match.end() - 1
        if opening in spans:
            found.append((match.start(), spans[opening][0]))
    return found


def _swift_enclosing_ends(masked: str, spans: Dict[int, Tuple[int, List[int]]],
                          positions: List[int]) -> Dict[int, int]:
    """For each position (in source order), the offset of the } that closes the innermost { around it (the end of the
    file outside every block); one pass over the braces and the positions together"""
    ends: Dict[int, int] = {}
    braces = [m.start() for m in _RUST_BRACES.finditer(masked)]
    stack: List[int] = []
    index = 0
    for position in positions:
        while index < len(braces) and braces[index] < position:
            brace = braces[index]
            if masked[brace] == "{":
                stack.append(brace)
            elif stack:
                stack.pop()
            index += 1
        ends[position] = spans.get(stack[-1], (len(masked),))[0] if stack else len(masked)
    return ends


def _swift_bound_kinds(code: str, masked: str, reexported) -> Tuple[bool, bool, bool, bool, bool]:
    """Which kinds of call the file's imports bind (_swift_calls): (Foundation and the UI frameworks, the C libraries,
    JavaScriptCore, WebKit, SQLite3), the modules re-exported to the file counted with reexported"""
    from ...swift_symbols import swift_symbols
    imports = swift_symbols(code, masked).imports
    modules = {item.module for item in imports}
    if reexported is not None:
        modules |= set(reexported([item.path for item in imports]))
    foundation = bool(modules & _SWIFT_FOUNDATION)
    libc = bool(modules & _SWIFT_LIBC)
    javascript_core = "JavaScriptCore" in modules
    webkit = "WebKit" in modules
    sqlite = "SQLite3" in modules
    return foundation, libc, javascript_core, webkit, sqlite


def _swift_foundation_hits(code: str, masked: str, hit, call_arguments) -> None:
    """The unarchivers and NSExpression(format:) or NSAppleScript(source:) with no string literal (_swift_calls);
    hit and call_arguments are _swift_calls's"""
    for match in _SWIFT_UNARCHIVER_CALL.finditer(masked):
        hit(match.start(), _SWIFT_UNARCHIVER)
    for pattern, label in ((_SWIFT_NSEXPRESSION, "format"), (_SWIFT_APPLESCRIPT, "source")):
        for match in pattern.finditer(masked):
            value = _swift_labelled(call_arguments(masked.index("(", match.start())), label)
            if value is not None and _swift_literal(code, masked, *value) is None:
                hit(match.start(), _SWIFT_DYNAMIC)


def _swift_script_hits(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], hit, call_arguments) -> None:
    """evaluateScript( with text built from values on a receiver constructed as JSContext (_swift_calls); hit and
    call_arguments are _swift_calls's"""
    contexts = {match.group(1) for match in _SWIFT_JS_CONTEXT.finditer(masked)}
    for match in _SWIFT_EVALUATE_SCRIPT.finditer(masked):
        if match.group(1) is not None and match.group(1) not in contexts:
            continue
        arguments = call_arguments(match.end() - 1)
        if arguments and _swift_built(code, masked, spans, arguments[0][1], arguments[0][2]):
            hit(match.start(), _SWIFT_DYNAMIC)


def _swift_webkit_hits(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], hit, call_arguments) -> None:
    """evaluateJavaScript( and callAsyncJavaScript( with text built from values (_swift_calls); hit and call_arguments
    are _swift_calls's"""
    for match in _SWIFT_EVALUATE_JAVASCRIPT.finditer(masked):
        arguments = call_arguments(match.end() - 1)
        if arguments and _swift_built(code, masked, spans, arguments[0][1], arguments[0][2]):
            hit(match.start(), _SWIFT_DYNAMIC)


def _swift_bare_hits(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], hit, call_arguments,
                     libc: bool, sqlite: bool) -> None:
    """The bare calls of the C libraries and SQLite3 (_swift_calls): not a declaration of that name and not an enum
    case of a case list; hit and call_arguments are _swift_calls's"""
    closers: Optional[Dict[int, int]] = None
    case_items: Dict[int, bool] = {}
    for match in _SWIFT_BARE.finditer(masked):
        qualifier, function = match.group(1), match.group(2)
        if qualifier is not None and (qualifier == "SQLite3") != function.startswith("sqlite3"):
            continue  # a qualifier that is not the function's module
        if _SWIFT_FUNC_BEFORE.search(masked, max(0, match.start() - 64), match.start()):
            continue  # the declaration of a function (or macro) of that name
        if qualifier is None:
            if closers is None:
                closers = {closing: opening for opening, (closing, _) in spans.items()}
            if _swift_in_case_list(masked, match.start(), closers, case_items):
                continue  # an enum case declaration (case system(size: Double))
        if function in ("system", "popen"):
            if libc:
                hit(match.start(), _SWIFT_SHELL)
        elif function in ("dlopen", "dlsym"):
            if libc:
                hit(match.start(), _SWIFT_DLOPEN)
        elif sqlite:
            arguments = call_arguments(match.end() - 1)
            if len(arguments) > 1 and _swift_built(code, masked, spans, arguments[1][1], arguments[1][2]):
                hit(match.start(), _SWIFT_SQL)


def _swift_spans(masked: str) -> Tuple[Dict[int, Tuple[int, List[int]]], List[int], List[Tuple[int, int]], List[int]]:
    """The bracket spans, line starts, excluded spans (#selector(...), #keyPath(...)) and their starts of the masked
    source (_swift_calls)"""
    spans = _go_bracket_spans(masked)
    newlines = newline_offsets(masked)
    excluded = _swift_excluded_spans(masked, spans)
    starts = [start for start, _ in excluded]
    return spans, newlines, excluded, starts


class _SwiftHits:
    """The hits of _swift_calls, by offset: hit(position, name) records the first name at a position outside the
    excluded spans (#selector, #keyPath; excluded sorted, starts their starts), call_arguments(opening) reads the
    arguments of the call whose parenthesis opens there (part of _swift_calls)"""
    __slots__ = ("masked", "spans", "excluded", "starts", "hits")

    def __init__(self, masked: str, spans: Dict[int, Tuple[int, List[int]]], excluded: List[Tuple[int, int]],
                 starts: List[int]):
        self.masked, self.spans, self.excluded, self.starts = masked, spans, excluded, starts
        self.hits: Dict[int, str] = {}

    def inside_excluded(self, position: int) -> bool:
        index = bisect.bisect_right(self.starts, position) - 1
        return index >= 0 and self.excluded[index][0] < position <= self.excluded[index][1]

    def hit(self, position: int, name: str) -> None:
        if not self.inside_excluded(position):
            self.hits.setdefault(position, name)

    def call_arguments(self, opening: int) -> List[Tuple[Optional[str], int, int]]:
        return _swift_arguments(self.masked, self.spans, opening) or []


class _SwiftCalls:
    """The dangerous Swift calls of ForbiddenPatternChecker (split out of the class body unchanged)"""

    def _swift_reexports(self, project_map: Optional[Dict], file_path: str):
        """For a Swift file of scan results that carry the module model: a function of the file's imports (as the scan
        records them) giving the module names its own module and the own modules it imports re-export
        (SwiftModuleIndex.reexported_names, the index built once per model); None without a model"""
        model = project_map.get("swift_packages") if isinstance(project_map, dict) else None
        if not isinstance(model, dict) or not file_path:
            return None
        files = project_map.get("files") or []
        cached = self._swift_index
        if cached is None or cached[0] is not model or cached[1] is not files or cached[2] != len(files):
            from ...swift_packages import SwiftModuleIndex
            cached = self._swift_index = (model, files, len(files),
                                          SwiftModuleIndex(model, files, project_map.get("imports")))
        index = cached[3]
        path = file_path.replace("\\", "/")
        return lambda imports: index.reexported_names(path, imports)

    def _swift_calls(self, code: str, masked: str, file_path: str, reexported=None
                     ) -> Iterable[Tuple[int, Tuple[int, int], Violation, str]]:
        """Swift: the five kinds of the class docstring of tests/test_swift_patterns.py, each in a file whose imports
        bind it (the module of each import directive, swift_symbols): a Process constructed into a variable (or a
        property of self) whose launchPath or executableURL names a shell and whose arguments hold -c, read on that
        variable in the statements after the construction up to the end of the enclosing body, at most
        _SWIFT_PROCESS_STATEMENTS of them, Process.launchedProcess(launchPath:arguments:) with a shell and -c,
        Process.run(URL(fileURLWithPath: <shell>), arguments: ["-c", ...]) (Foundation, AppKit, UIKit, Cocoa), and bare
        system( and popen( (the C libraries and Foundation): shell command; NSKeyedUnarchiver.unarchiveObject( with: and
        withFile:, unarchiveTopLevelObjectWithData( and NSKeyedUnarchiver(forReadingWith: (Foundation and the UI
        frameworks); bare dlopen( and dlsym( (the C libraries and Foundation); NSExpression(format: and
        NSAppleScript(source: with no string literal (Foundation and the UI frameworks), evaluateScript( on a receiver
        constructed as JSContext in the file or on JSContext() (JavaScriptCore) and evaluateJavaScript( and
        callAsyncJavaScript( (WebKit) with text built from values (_swift_built): dynamic code; bare sqlite3_exec(,
        sqlite3_prepare(, _v2(, _v3( and the 16 forms with text built from values as their second argument (SQLite3). A
        bare call is not after . or an identifier character (a call qualified by a binding module, Glibc.system(, counts
        as bare), not the name of a func or macro declaration and not an enum case of an enum case list (case
        system(size: Double), case a,\n system(Int); _swift_in_case_list); nothing inside #selector(...) or
        #keyPath(...) counts. The binding modules are the file's imports plus, with reexported (a function of those
        imports giving module names), the modules its own module and the own modules it imports re-export (@_exported
        import, RR-9). The Process forward scan reads the value of an assignment on the next line after =,
        URL(filePath:) beside URL(fileURLWithPath:), Process.init(), optional chaining (task?.arguments) and at most
        _SWIFT_PROCESS_CHARACTERS characters. Structure is read on the masked source (comments are blank there, so a
        comment between arguments hides nothing), literal texts on code at the same offsets"""
        foundation, libc, javascript_core, webkit, sqlite = _swift_bound_kinds(code, masked, reexported)
        if not (foundation or libc or javascript_core or webkit or sqlite):
            return
        spans, newlines, excluded, starts = _swift_spans(masked)
        found = _SwiftHits(masked, spans, excluded, starts)
        hit, call_arguments = found.hit, found.call_arguments
        if foundation:
            self._swift_processes(code, masked, spans, hit)
            _swift_foundation_hits(code, masked, hit, call_arguments)
        if javascript_core:
            _swift_script_hits(code, masked, spans, hit, call_arguments)
        if webkit:
            _swift_webkit_hits(code, masked, spans, hit, call_arguments)
        _swift_bare_hits(code, masked, spans, hit, call_arguments, libc, sqlite)
        for pos, name in found.hits.items():
            line = line_at(newlines, pos)
            # The name called at the finding (system, Glibc.system, Process.run); a Process held in a variable
            # (task.launchPath = ...) is found at the variable, and carries Process
            called = _SWIFT_CALLED_NAME.match(masked, pos)
            called_name = re.sub(r"\s+", "", called.group()) \
                if called is not None and masked[called.end():called.end() + 64].lstrip().startswith("(") else "Process"
            yield line, (0, pos), self._violation(name, line, file_path, _SWIFT_SUGGESTIONS[name]), called_name

    @staticmethod
    def _swift_processes(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], hit) -> None:
        """The shell-command forms of Process (see _swift_calls): hit(offset, name) for each"""
        def array(value: Optional[Tuple[int, int]]) -> Optional[List[Optional[str]]]:
            return None if value is None else _swift_array(code, masked, spans, *value)

        for match in _SWIFT_PROCESS_STATIC.finditer(masked):
            arguments = _swift_arguments(masked, spans, match.end() - 1) or []
            if match.group(1) == "launchedProcess":
                path = _swift_labelled(arguments, "launchPath")
                program = None if path is None else _swift_literal(code, masked, *path)
                if _swift_runs_a_shell(program, array(_swift_labelled(arguments, "arguments"))):
                    hit(match.start(), _SWIFT_SHELL)
            elif arguments and arguments[0][0] is None:
                program = _swift_program(code, masked, spans, arguments[0][1], arguments[0][2], url=True)
                if _swift_runs_a_shell(program, array(_swift_labelled(arguments, "arguments")), first=True):
                    hit(match.start(), _SWIFT_SHELL)
        constructions = list(_SWIFT_PROCESS.finditer(masked))
        if not constructions:
            return
        ends = _swift_enclosing_ends(masked, spans, [match.start() for match in constructions])
        for match in constructions:
            name = re.escape(match.group(1))
            member = re.compile(r"\s*(?:self\s*\.\s*)?" + name +
                                r"\s*(?:[?!]\s*)?\.\s*(launchPath|executableURL|arguments)\s*=(?!=)")
            program, arguments = None, None
            position, statements = match.end(), 0
            end = min(ends[match.start()], position + _SWIFT_PROCESS_CHARACTERS)
            statement_start, open_until = position, None
            while position < end and statements < _SWIFT_PROCESS_STATEMENTS:
                stop = _SWIFT_STATEMENT_STOP.search(masked, position, end)
                stop_at = stop.start() if stop is not None else end
                if stop is not None and masked[stop_at] in "([" and stop_at in spans:
                    position = spans[stop_at][0] + 1  # brackets are part of the statement
                    continue
                if stop is not None and masked[stop_at] == "\n" and \
                        _statement_open(masked, statement_start, open_until, stop_at):
                    position = open_until = stop_at + 1  # the value is on the next line
                    continue
                assigned = member.match(masked, statement_start, stop_at)
                if assigned is not None:
                    value = (assigned.end(), stop_at)
                    if assigned.group(1) == "arguments":
                        arguments = _swift_array(code, masked, spans, *value)
                    else:
                        program = _swift_program(code, masked, spans, *value, url=assigned.group(1) == "executableURL")
                if masked[statement_start:stop_at].strip():
                    statements += 1
                position = statement_start = stop_at + 1
                open_until = None
            if _swift_runs_a_shell(program, arguments):
                hit(match.start(), _SWIFT_SHELL)

    def _found_swift(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                     tree=None) -> Tuple[List[tuple], List[str]]:
        """check for Swift: the dangerous calls (when they are switched on) and the masked lines the custom patterns
        read"""
        found: List[tuple] = []
        # Comments (nested ones included) and the text of strings, raw strings and extended regex literals
        # become spaces, interpolation holes stay code, a lone CR becomes a line break, offsets stay
        # (source_masking.mask_source)
        from ...source_masking import mask_source
        masked = mask_source(code, "swift")
        if self.dangerous_calls:
            found.extend(self._swift_calls(code, masked, file_path,
                                           self._swift_reexports(project_map, file_path)))
        lines = masked.split("\n") if customs else []
        return found, lines
