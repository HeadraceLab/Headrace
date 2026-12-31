"""The dangerous C++ calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source: shell
and process starts, dynamic loading, raw SQL, unbounded copies and formats built from values, unless the project or
the file defines the name itself, and the mixin with _cpp_calls, _cpp_kind and _cpp_own_definitions. Split out of
checkers/patterns.py unchanged; checkers/patterns re-exports every name."""

import bisect
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ...languages import CPP_SUFFIXES
from ..base import Violation, line_at, newline_offsets
from .common import _go_bracket_spans, _merged
from .cpp_values import (  # noqa: F401  (re-exported: moved to cpp_values)
    _CPP_AFTER_CAST, _CPP_ALL_CAPS, _cpp_arguments, _CPP_BUILDS, _cpp_built, _CPP_CAST_BRACKETS, _CPP_CAST_CALL,
    _CPP_CAST_TYPE, _cpp_closing_parenthesis, _cpp_conditional, _CPP_CONDITIONAL_TOKENS, _CPP_FORMAT_DEPTH,
    _CPP_FORMATTED, _cpp_formatted, _cpp_joined, _CPP_LEADING_NAME, _cpp_leading_name, _CPP_LEADING_POINTERS,
    _cpp_literal, _cpp_literal_format, _CPP_LITERAL_PART, _cpp_literals_in, _CPP_MACRO_CALL, _cpp_macro_literal,
    _CPP_NAMED_CAST, _cpp_named_cast_end, _CPP_PARENTHESES, _CPP_PLUS, _CPP_SCAN_CHARACTERS, _cpp_scan_start,
    _CPP_SCAN_STATEMENTS, _cpp_set_literals, _CPP_SETS, _cpp_statements_of, _CPP_STRING_TEXT, _cpp_trimmed,
    _CPP_WRAPPED, _CPP_WRAPPED_END, _CPP_WRAPPED_START, _CPP_WRAPPED_TAIL)


# C++ (design 2.11): the five kinds, each a call by its name when bare or qualified by std:: or ::
_CPP_SHELL = "shell command"
_CPP_DLOPEN = "dlopen"
_CPP_SQL = "sql with built text"
_CPP_UNBOUNDED = "unbounded write"
_CPP_FORMAT = "format string from values"
_CPP_SUGGESTIONS = {
    _CPP_SHELL: ("run the program directly with execv or CreateProcess and an argument array, without a shell, and "
                 "validate every argument"),
    _CPP_DLOPEN: "load only libraries from a fixed, verified location, or link them at build time",
    _CPP_SQL: "use a literal statement with bound parameters (sqlite3_bind, mysql_stmt_bind_param or PQexecParams)",
    _CPP_UNBOUNDED: ("use a bounded call (fgets, strncpy, snprintf with the buffer size, or std::string) and check the "
                     "length"),
    _CPP_FORMAT: "pass a literal format string and the value as an argument (printf(\"%s\", text))",
}
# Calls reported with any argument
_CPP_ANY_ARGUMENT = {
    **{name: _CPP_SHELL for name in ("system", "_wsystem", "popen", "_popen", "_wpopen", "ShellExecute",
                                     "ShellExecuteA", "ShellExecuteW", "ShellExecuteEx", "ShellExecuteExA",
                                     "ShellExecuteExW")},
    **{name: _CPP_DLOPEN for name in ("dlopen", "LoadLibrary", "LoadLibraryA", "LoadLibraryW", "LoadLibraryEx",
                                      "LoadLibraryExA", "LoadLibraryExW")},
    **{name: _CPP_UNBOUNDED for name in ("gets", "strcpy", "strcat", "sprintf", "vsprintf")},
}
# exec* calls: a shell program and -c among the arguments
_CPP_EXEC = frozenset({"execl", "execlp", "execle", "execv", "execvp", "execvpe"})
_CPP_SHELLS = frozenset({"/bin/sh", "/bin/bash", "/bin/zsh", "sh", "bash", "zsh"})
_CPP_ENV = "/usr/bin/env"
_CPP_ENV_SHELLS = frozenset({"sh", "bash", "zsh"})
# CreateProcess calls: the indexes of the application and the command-line arguments (the AsUser forms take the
# token first)
_CPP_CREATE_PROCESS = {"CreateProcess": (0, 1), "CreateProcessA": (0, 1), "CreateProcessW": (0, 1),
                       "CreateProcessAsUserA": (1, 2), "CreateProcessAsUserW": (1, 2)}
# dlsym and GetProcAddress: reported only with a symbol argument (the second) that is not a string literal (R32)
_CPP_SYMBOL_LOOKUP = frozenset({"dlsym", "GetProcAddress"})
# SQL calls: the index of the statement argument, reported when it is built from values
_CPP_SQL_CALLS = {name: 1 for name in ("sqlite3_exec", "sqlite3_prepare", "sqlite3_prepare_v2", "sqlite3_prepare_v3",
                                       "sqlite3_prepare16", "sqlite3_prepare16_v2", "sqlite3_prepare16_v3",
                                       "mysql_query", "mysql_real_query", "PQexec")}
# scanf calls: the index of the format, reported when it is a literal holding %s without a field width
_CPP_SCANF = {"scanf": 0, "fscanf": 1, "sscanf": 1}
# printf calls: the index of the format, reported when it is not a string literal
_CPP_PRINTF = {"printf": 0, "wprintf": 0, "fprintf": 1, "dprintf": 1, "syslog": 1, "fwprintf": 1, "snprintf": 2,
               "swprintf": 2}
_CPP_NAMES = (set(_CPP_ANY_ARGUMENT) | _CPP_EXEC | set(_CPP_CREATE_PROCESS) | _CPP_SYMBOL_LOOKUP | set(_CPP_SQL_CALLS)
              | set(_CPP_SCANF) | set(_CPP_PRINTF))
_CPP_CALL = re.compile(r"(?<![\w$])(" + "|".join(sorted(_CPP_NAMES, key=len, reverse=True)) + r")\s*\(")
# What may stand before a call's name: the qualifier (std:: or ::, or another one that hides the call), a member
# access, or nothing of the kind
_CPP_BEFORE = re.compile(r"(?:(?<![\w$])(std)\s*::|(::)|(\.|->|[\w$>]\s*::))\s*$")
# The operators whose operand is no call
_CPP_UNEVALUATED = re.compile(r"(?<![\w$])(?:sizeof|decltype|noexcept)\s*\(")
# A scanf conversion that writes a string without a field width (%s, %ls, %1$s, and the scansets %[a-z], %[^\n],
# %l[^,]: follow-up item 23); %% is matched as a token of its own so that the s or [ after it is no conversion, and
# %*s and %*[...] (assignment suppressed) write nothing
_CPP_SCANF_STRING = re.compile(r"%%|%(?:\d+\$)?(?:hh|h|ll|l|L|j|z|t)?[s\[]")
# A shell option that runs its argument as a command: -c, alone or in a cluster (-ec, -xc)
_CPP_SHELL_COMMAND_FLAG = re.compile(r"-(?=[A-Za-z]*\Z)[^c]*c")  # letters only, one of them c (read linearly)
# A command line that runs the Windows shell: cmd.exe, or the /c switch as a word of its own (at the start or after
# whitespace, so tools/c/tool.exe and /config are no switch)
_CPP_SHELL_TEXT = re.compile(r"cmd\.exe|(?<!\S)/c\b", re.IGNORECASE)


def _cpp_runs_a_shell(literals: List[Optional[str]]) -> bool:
    """Whether exec arguments (the program, then the rest; None for one that is no literal) run a shell with -c"""
    if not literals or literals[0] is None:
        return False
    program, rest = literals[0], [item for item in literals[1:] if item is not None]
    shell = program in _CPP_SHELLS or program == _CPP_ENV and any(item in _CPP_ENV_SHELLS for item in rest)
    return shell and any(_CPP_SHELL_COMMAND_FLAG.match(item) for item in rest)


def cpp_own_definitions(entries: Iterable[Dict]) -> Set[str]:
    """The own-definition set of R31 (Addendum 3 item 7) from C++ scan entries: the names of the exported_functions
    items whose key holds no :: (global scope) or whose linkage is C. exported_functions holds the free functions and
    out-of-line methods with a body and linkage external or C of own files only (cpp_symbols.takes_part_in_duplicates:
    no vendored, generated or test file), so a namespaced function, a method, a declaration and a static or inline
    function count for nothing"""
    names: Set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for item in entry.get("exported_functions") or []:
            # The linkage clause is defence in depth: the scan writes an extern "C" key unqualified already
            # (cpp_symbols), so the first clause holds for it today (tdd finding 12, an equivalent mutant)
            if isinstance(item, (list, tuple)) and item and ("::" not in str(item[0]) or
                                                             (len(item) > 2 and item[2] == "C")):
                names.add(str(item[0]).rsplit("::", 1)[-1])
    return names


def cpp_file_definitions(path: str, code: str, symbols) -> Set[str]:
    """The own-definition names of one C++ file from its content and its symbols (cpp_symbols of the code, which the
    caller walks: the file in hand's, or another file's through the one place, budgets.symbols_of_another_file), as
    its scan entry would give them, with the content rule of test code applied: a file with a test head or an include
    of a test framework defines none"""
    from ...cpp_symbols import includes_test_framework, is_generated_cpp, takes_part_in_duplicates
    if any(function.kind == "test" for function in symbols.functions) or includes_test_framework(
            f"{item.kind}:{item.path}" for item in symbols.includes):
        return set()
    generated = is_generated_cpp(code, path)
    return {function.name for function in symbols.functions
            if takes_part_in_duplicates(function, generated, path)
            and (function.linkage == "C" or "::" not in function.qualified)}


def cpp_local_definitions(symbols) -> Set[str]:
    """The names of the free functions the checked file itself defines with a body at global scope or with C
    linkage, whatever their linkage (static and inline included): a bare call in the same file resolves to them
    (behaviour-C finding 12); another file's static or inline definition silences nothing"""
    return {function.name for function in symbols.functions
            if function.kind == "function" and function.has_body and not function.container
            and (function.linkage == "C" or "::" not in function.qualified)}


class _CppCalls:
    """The dangerous C++ calls of ForbiddenPatternChecker (split out of the class body unchanged)"""

    def _cpp_own_definitions(self, project_map: Optional[Dict]) -> Set[str]:
        """The own-definition set of the project (R31): read from every C++ file on disk when the checker's project
        has a scope (cpp_disk_definitions), else from the C++ entries of the scan results (cpp_own_definitions, built
        once per files list); empty without either"""
        if self.cpp_disk_definitions is not None:
            return self.cpp_disk_definitions()
        files = project_map.get("files") or [] if isinstance(project_map, dict) else []
        cached = self._cpp_definitions
        if cached is None or cached[0] is not files or cached[1] != len(files):
            entries = (entry for entry in files if isinstance(entry, dict)
                       and str(entry.get("path", "")).lower().endswith(CPP_SUFFIXES))
            cached = self._cpp_definitions = (files, len(files), cpp_own_definitions(entries))
        return cached[2]

    def _cpp_calls(self, code: str, masked: str, file_path: str, project_map: Optional[Dict]
                   ) -> Iterable[Tuple[int, Tuple[int, int], Violation, str]]:
        """C++: the five kinds of tests/test_cpp_patterns.py (design 2.11). A call counts when its name is bare (not
        after ., ->, a qualifier other than std:: or ::, or an identifier character) or qualified by std:: or ::; a
        bare call at the name of a function the recognizer records on that line (a declaration or a definition: int
        system(const char*);), a call inside the operand of sizeof(, decltype( or noexcept(, and a bare call of a name
        the project defines itself at global scope or with C linkage (the own-definition set, R31) count for
        nothing. Structure is read on the masked source (comments are blank there, so a comment between arguments
        hides nothing), literal texts on code at the same offsets; one call gives one finding"""
        matches = list(_CPP_CALL.finditer(masked))
        if not matches:
            return
        spans = _go_bracket_spans(masked)
        unevaluated = _merged([(found.end() - 1, spans[found.end() - 1][0]) for found in _CPP_UNEVALUATED.finditer(masked)
                               if found.end() - 1 in spans])
        starts = [start for start, _ in unevaluated]
        newlines = newline_offsets(masked)
        declared: Optional[Set[Tuple[str, int]]] = None
        own: Optional[Set[str]] = None
        for match in matches:
            name, position = match.group(1), match.start()
            index = bisect.bisect_right(starts, position) - 1
            if index >= 0 and unevaluated[index][0] < position < unevaluated[index][1]:
                continue
            before = _CPP_BEFORE.search(masked, max(0, position - 64), position)
            if before is not None and before.group(3) is not None:
                continue  # a member call (obj.system(, p->system() or another qualifier (fmt::printf()
            qualified = before is not None
            line = line_at(newlines, position)
            if not qualified:
                if declared is None:
                    from ...cpp_symbols import cpp_symbols
                    symbols = cpp_symbols(code)
                    declared = {(function.name, function.line) for function in symbols.functions}
                    own = self._cpp_own_definitions(project_map) | cpp_file_definitions(file_path, code, symbols) \
                        | cpp_local_definitions(symbols)
                if (name, line) in declared or name in own:
                    continue
            kind = self._cpp_kind(code, masked, spans, name, match.end() - 1, position)
            if kind is not None:
                called = ("std::" if before is not None and before.group(1) else
                          "::" if before is not None and before.group(2) else "") + name
                yield line, (0, position), self._violation(kind, line, file_path, _CPP_SUGGESTIONS[kind]), called

    @staticmethod
    def _cpp_kind(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], name: str, opening: int,
                  position: int) -> Optional[str]:
        """The kind a call of name (its ( at opening) belongs to, or None when its arguments make it safe"""
        if name in _CPP_ANY_ARGUMENT:
            return _CPP_ANY_ARGUMENT[name]
        arguments = _cpp_arguments(spans, opening)
        if arguments is None:
            return None

        def literal(number: int) -> Optional[str]:
            return _cpp_literal(code, masked, *arguments[number]) if number < len(arguments) else None

        if name in _CPP_EXEC:
            literals = [literal(number) for number in range(len(arguments))]
            if name in ("execv", "execvp", "execvpe") and len(arguments) > 1:
                array = _cpp_leading_name(masked, *arguments[1])
                literals = literals[:1] + (_cpp_set_literals(code, masked, array, position) if array else [])
            return _CPP_SHELL if _cpp_runs_a_shell(literals) else None
        if name in _CPP_CREATE_PROCESS:
            for number in _CPP_CREATE_PROCESS[name]:
                if number >= len(arguments):
                    continue
                text = literal(number)
                if text is None:
                    text = _cpp_macro_literal(code, masked, spans, *arguments[number])
                if text is None:
                    variable = _cpp_leading_name(masked, *arguments[number])
                    texts = _cpp_set_literals(code, masked, variable, position) if variable else []
                else:
                    texts = [text]
                if any(_CPP_SHELL_TEXT.search(item) for item in texts):
                    return _CPP_SHELL
            return None
        if name in _CPP_SYMBOL_LOOKUP:
            return _CPP_DLOPEN if len(arguments) > 1 and literal(1) is None else None
        if name in _CPP_SQL_CALLS:
            number = _CPP_SQL_CALLS[name]
            built = number < len(arguments) and _cpp_built(code, masked, spans, *arguments[number], position)
            return _CPP_SQL if built else None
        if name in _CPP_SCANF:
            text = literal(_CPP_SCANF[name])
            return _CPP_UNBOUNDED if text is not None and any(
                found.group() != "%%" for found in _CPP_SCANF_STRING.finditer(text)) else None
        number = _CPP_PRINTF[name]
        if number < len(arguments) and masked[arguments[number][0]:arguments[number][1]].strip() \
                and not _cpp_literal_format(masked, spans, *arguments[number]):
            return _CPP_FORMAT
        return None

    def _found_cpp(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                   tree=None) -> Tuple[List[tuple], List[str]]:
        """check for C++: the dangerous calls (when they are switched on) and the masked lines the custom patterns
        read"""
        found: List[tuple] = []
        # Comments, the text of strings and characters (prefixes, quotes and raw delimiters kept), the bodies of
        # directives and #if 0 groups become spaces, a lone CR becomes a line break, offsets stay
        # (source_masking.mask_source)
        from ...js_masking import normalize_lone_cr
        from ...source_masking import mask_source
        from ...source_walk import is_cpp_vendored_path
        masked = mask_source(code, "cpp")
        # A vendored file takes no part in the dangerous calls (D3, Addendum 5 item 4); custom patterns apply
        if self.dangerous_calls and not (file_path and is_cpp_vendored_path(file_path)):
            found.extend(self._cpp_calls(normalize_lone_cr(code), masked, file_path, project_map))
        lines = masked.split("\n") if customs else []
        return found, lines
