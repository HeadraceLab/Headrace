"""
Forbidden patterns - dangerous calls and the project's own patterns

The forbidden_patterns section of the rules file: dangerous_calls switches on a built-in list of dangerous calls
(Python through the syntax tree, JS/TS, Go, Java, Kotlin, Rust, PHP, C# and Swift through regexes on the source with
comments and string contents masked, R through the records of its recognizer), and custom holds the project's own patterns, regexes matched line by line on the
masked source (Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C# and Swift). Every finding is a violation of the type pattern
with its line number.
"""

import ast
import re
from typing import Dict, Iterable, List, Optional, Tuple

from .base import Violation, name_matches, ruled
from .base import blank_js_strings, line_at, newline_offsets, parse_python  # noqa: F401  (read in dangerous_calls)
from ..js_masking import _mask_js_comments  # noqa: F401  (read in dangerous_calls/js)
from ..language_checks import CELLS, languages_running
from ..log import write_log
from ..languages import CPP_SUFFIXES  # noqa: F401  (read in dangerous_calls/cpp)
from ..result_notes import Cut, cut
from ..python_syntax import mask_python  # noqa: F401 (the custom patterns' Python lines live with Python's one lexer)
from .regex_probe import admit_custom_patterns
from .regex_probe import (  # noqa: F401  (re-exported: moved to regex_probe)
    _atom_char, _chars, _children, MAX_CUSTOM_LINE_CHARS, MAX_CUSTOM_REGEX_CHARS, _op,
    _probe, PROBE_BUDGET_SECONDS, _PROBE_CANDIDATES, _PROBE_CATEGORIES, _PROBE_CLASSES, probe_custom_regexes,
    _PROBE_ESCAPES, probe_inputs, PROBE_LINE_CHARS, _PROBE_MAX_CHARACTERS, _PROBE_MAX_DEPTH, _PROBE_MAX_GROUPS,
    PROBE_PATTERN_SECONDS, _PROBE_PREFIX_CHARS, PROBE_RUNS, _PROBE_SCRIPT, PROBE_STARTUP_SECONDS, _PROBE_TAILS,
    PROBE_TOTAL_SECONDS, _probe_verdicts, _REGEX_META, _repeated_groups, _set_char, _set_contains, _shortest,
    _slow_reason, _sre_parser, _timed_out_reason, _untested_reason)
from .dangerous_calls.common import (  # noqa: F401  (re-exported: moved to dangerous_calls/common)
    _blank_spans, _go_arguments, _go_bracket_spans, _GO_BRACKETS, _GO_SHELL_FLAGS, _GO_SHELL_SUGGESTION, _GO_SHELLS,
    _merged, _PHP_EVAL_SUGGESTION, _RUST_BRACES)
from .dangerous_calls.python import (  # noqa: F401  (re-exported: moved to dangerous_calls/python)
    _Bindings, _BUILTINS, _calls_in_scope, _canonical, _COMPREHENSIONS, _DEFINITIONS, _dotted_name, _FUNCTION_SCOPES,
    GLOBAL, _Imports, _inner, _NAMED_BINDINGS, _nonlocal_target, _PYTHON_CALLS, _python_dangerous, _received_bindings,
    _scope_bindings, _scope_names, _SHELL_SUGGESTION, _YAML_SUGGESTION)
from .dangerous_calls.python import _PythonCalls
from .dangerous_calls.js import (  # noqa: F401  (re-exported: moved to dangerous_calls/js)
    _CHILD_PROCESS_CALLS, _CHILD_PROCESS_SUGGESTION, _CP_DESTRUCTURE, _CP_DIRECT, _CP_MODULE, _CP_NAMED_IMPORT,
    _CP_NAMESPACES, _CP_REQUIRE, _JS_CALLS, _js_defines_eval, _JS_DEFINITION_MODIFIERS, _JS_GLOBAL, _JS_IDENT,
    _js_member_start, _JS_NOT_AFTER, _JS_PARAMETERS_MAX)
from .dangerous_calls.js import _JsCalls
from .dangerous_calls.go_jvm import (  # noqa: F401  (re-exported: moved to dangerous_calls/go_jvm)
    _GO_EXEC_CALLS, _go_literal, _go_marks_safe, _go_package_names, _go_runs_a_shell, _GO_STRING,
    _GO_TEMPLATE_SUGGESTION, _GO_TEMPLATE_TYPES, _jvm_class_names, _jvm_class_pattern, _JVM_CLASSES, _JVM_EVAL,
    _jvm_imports, _JVM_LIST_CALL, _jvm_literal, _JVM_READ_OBJECT, _JVM_RECEIVER, _jvm_runs_a_shell, _JVM_SCRIPT_PACKAGE,
    _jvm_shell_command, _JVM_STRING, _JVM_SUGGESTIONS)
from .dangerous_calls.go_jvm import _GoJvmCalls
from .dangerous_calls.rust import (  # noqa: F401  (re-exported: moved to dangerous_calls/rust)
    _RUST_ARG_CALL, _rust_bindings, _RUST_CHAIN_CALL, _RUST_CHAIN_LIMIT, _RUST_COMMAND_TYPES, _RUST_LET, _RUST_LET_NAME,
    _RUST_LIST_START, _rust_literal, _RUST_NOT_AFTER, _rust_passes_a_shell_flag, _RUST_PROCESS_MODULES, _RUST_STRING,
    _RUST_SUGGESTIONS, _rust_use_bindings, _RustScopes)
from .dangerous_calls.rust import _RustCalls
from .dangerous_calls.php import (  # noqa: F401  (re-exported: moved to dangerous_calls/php)
    _PHP_ARRAY, _php_attribute_spans, _PHP_BACKTICK, _PHP_CALL, _PHP_NAMED_CALL, _PHP_NEW, _PHP_NOT_A_CALL, _php_option,
    _PHP_QUOTED_KEY, _php_shadowed, _PHP_SHELL_SUGGESTION, _PHP_SUGGESTIONS)
from .dangerous_calls.php import _PhpCalls
from .dangerous_calls.csharp import (  # noqa: F401  (re-exported: moved to dangerous_calls/csharp)
    _CSHARP_BEFORE_A_CALL, _CSHARP_CLASSES, _CSHARP_COMMAND_TEXT, _csharp_concatenated, _CSHARP_DECLARATION,
    _csharp_declared_types, _csharp_declares, _CSHARP_DESERIALIZE, _CSHARP_FORMATTER, _csharp_formatter_type,
    _CSHARP_FORMATTER_TYPES, _csharp_global_usings, _csharp_holes, _CSHARP_INITIALIZER_MEMBER, _csharp_leading_flag,
    _CSHARP_LEADING_TEXT, _CSHARP_NAMED_ARGUMENT, _CSHARP_NEW_TYPE, _CSHARP_NOT_A_TYPE,
    _CSHARP_NOT_AFTER, _CSHARP_PLAIN_STRING, _CSHARP_PLUS, _csharp_program_and_arguments, _csharp_receiver,
    _csharp_runs_a_shell, _CSHARP_SHELL, _CSHARP_SHELL_FLAGS, _CSHARP_SHELL_PARAMETERS, _CSHARP_SHELLS, _CSHARP_SQL,
    _CSHARP_SQL_NAMESPACES, _CSHARP_STATIC_CALLS, _CSHARP_SUGGESTIONS, _CSHARP_TYPE_ARGUMENTS,
    _CSHARP_TYPE_ARGUMENTS_PATTERN, _csharp_value_end, _CSHARP_VALUE_LIMIT, _CSHARP_VALUE_STOP, _CsharpNames)
from .dangerous_calls.csharp import _CsharpCalls
from .dangerous_calls.swift import (  # noqa: F401  (re-exported: moved to dangerous_calls/swift)
    _SWIFT_APPLESCRIPT, _swift_arguments, _swift_array, _SWIFT_BARE, _swift_built, _SWIFT_CALLED_NAME,
    _SWIFT_CASE_LOOK_BACK, _SWIFT_DLOPEN, _SWIFT_DYNAMIC, _swift_enclosing_ends, _SWIFT_ENV, _SWIFT_ENV_SHELLS,
    _SWIFT_EVALUATE_JAVASCRIPT, _SWIFT_EVALUATE_SCRIPT, _SWIFT_EXCLUDED_MACROS, _swift_excluded_spans,
    _SWIFT_FOUNDATION, _SWIFT_FOUNDATION_QUALIFIER, _SWIFT_FUNC_BEFORE, _swift_has_holes, _swift_in_case_list,
    _SWIFT_JS_CONTEXT, _swift_labelled, _SWIFT_LIBC, _SWIFT_LITERAL, _swift_literal, _SWIFT_LITERAL_START,
    _SWIFT_NAMED_ARGUMENT, _SWIFT_NOT_AFTER, _SWIFT_NSEXPRESSION, _swift_operands, _SWIFT_PLUS,
    _SWIFT_PROCESS, _SWIFT_PROCESS_CHARACTERS, _SWIFT_PROCESS_STATEMENTS, _SWIFT_PROCESS_STATIC, _swift_program,
    _swift_runs_a_shell, _SWIFT_SHELL, _SWIFT_SHELL_FLAG, _SWIFT_SHELLS, _SWIFT_SQL, _SWIFT_STATEMENT_STOP,
    _SWIFT_SUGGESTIONS, _SWIFT_UNARCHIVER, _SWIFT_UNARCHIVER_CALL, _SWIFT_URL, _SWIFT_URL_LABEL)
from .dangerous_calls.swift import _SwiftCalls
from .dangerous_calls.cpp import (  # noqa: F401  (re-exported: moved to dangerous_calls/cpp)
    _CPP_AFTER_CAST, _CPP_ALL_CAPS, _CPP_ANY_ARGUMENT, _cpp_arguments, _CPP_BEFORE, _CPP_BUILDS, _cpp_built, _CPP_CALL,
    _CPP_CAST_BRACKETS, _CPP_CAST_CALL, _CPP_CAST_TYPE, _cpp_closing_parenthesis, _cpp_conditional,
    _CPP_CONDITIONAL_TOKENS, _CPP_CREATE_PROCESS, _CPP_DLOPEN, _CPP_ENV, _CPP_ENV_SHELLS, _CPP_EXEC,
    cpp_file_definitions, _CPP_FORMAT, _CPP_FORMAT_DEPTH, _CPP_FORMATTED, _cpp_formatted, _cpp_joined,
    _CPP_LEADING_NAME, _cpp_leading_name, _CPP_LEADING_POINTERS, _cpp_literal, _cpp_literal_format, _CPP_LITERAL_PART,
    _cpp_literals_in, cpp_local_definitions, _CPP_MACRO_CALL, _cpp_macro_literal, _CPP_NAMED_CAST, _cpp_named_cast_end,
    _CPP_NAMES, cpp_own_definitions, _CPP_PARENTHESES, _CPP_PLUS, _CPP_PRINTF, _cpp_runs_a_shell, _CPP_SCAN_CHARACTERS,
    _cpp_scan_start, _CPP_SCAN_STATEMENTS, _CPP_SCANF, _CPP_SCANF_STRING, _cpp_set_literals, _CPP_SETS, _CPP_SHELL,
    _CPP_SHELL_COMMAND_FLAG, _CPP_SHELL_TEXT, _CPP_SHELLS, _CPP_SQL, _CPP_SQL_CALLS, _cpp_statements_of,
    _CPP_STRING_TEXT, _CPP_SUGGESTIONS, _CPP_SYMBOL_LOOKUP, _cpp_trimmed, _CPP_UNBOUNDED, _CPP_UNEVALUATED,
    _CPP_WRAPPED, _CPP_WRAPPED_END, _CPP_WRAPPED_START, _CPP_WRAPPED_TAIL)
from .dangerous_calls.cpp import _CppCalls
from .dangerous_calls.r import _RCalls

# The check of the table of languages (language_checks): the languages forbidden patterns apply to (the table's cells),
# which are the languages of a custom pattern without languages
CHECK = "forbidden patterns"
PATTERN_LANGUAGES = languages_running(CHECK)
DEFAULT_SEVERITY = "warning"
CUSTOM_SUGGESTION = "remove or replace it"
DANGEROUS_CALL = "dangerous call"
# The message of a dangerous-call finding around the name it reports (ForbiddenPatternChecker._violation)
_REPORTED_PREFIX = "forbidden pattern '"
_REPORTED_SUFFIX = f"': {DANGEROUS_CALL}"
# The last segment of a called name (os.system, std::system, Glibc.system give system)
_CALLED_LAST_SEGMENT = re.compile(r"(?:::|\.)\s*([A-Za-z_]\w*)\Z")


class ForbiddenPatternChecker(_PythonCalls, _JsCalls, _GoJvmCalls, _RustCalls, _PhpCalls, _CsharpCalls, _SwiftCalls,
                              _CppCalls, _RCalls):
    """Forbidden pattern checker for the normalized forbidden_patterns section (see ConfigManager): dangerous_calls
    (default False) switches on the built-in dangerous calls, ignore_names (exact names or globs, follow-up item 24)
    leaves out the dangerous-call findings whose reported name matches one, custom lists the project's own patterns
    ({id, regex, languages, message, severity}), and severity (default warning) is the level of every finding, which
    a custom pattern can set for itself."""

    def __init__(self, config: Optional[Dict], r: Optional[Dict] = None):
        config = config or {}
        # The r section of the rules (design 6): r.closure_writes turns on the info finding of a closure write
        self.r_closure_writes = isinstance(r, dict) and r.get("closure_writes") is True
        self.dangerous_calls = config.get("dangerous_calls", False) is True
        ignore_names = config.get("ignore_names")
        self.ignore_names = tuple(item for item in ignore_names if isinstance(item, str) and item.strip()) \
            if isinstance(ignore_names, list) else ()
        self._ignored_names: Dict[Tuple[str, ...], bool] = {}  # the names of a finding -> whether one is ignored
        # C#: (the files list of the scan results, its length, its model, (index, global usings by project))
        self._csharp_globals = None
        # Swift: (the module model of the scan results, their files list, its length, the SwiftModuleIndex)
        self._swift_index = None
        # R: (the files list of the scan results, its length, the functions its R files define), _r_own_definitions
        self._r_own = None
        # C++: (the files list of the scan results, its length, the own-definition set built from it)
        self._cpp_definitions = None
        # C++: a function giving the own-definition set read from every C++ file on disk, which the checker of a
        # project with a scope sets (the scan results then hold only the files within the scope); None otherwise
        self.cpp_disk_definitions = None
        self.severity = config.get("severity", DEFAULT_SEVERITY)
        self.custom = []
        # The one admission of a custom pattern (regex_probe.admit_custom_patterns, the loader's too): a pattern it does
        # not use is written to the log in the loader's words; one with no regex is named there as well
        say = lambda message: write_log(message, "warning")  # noqa: E731
        candidates = []
        for index, item in enumerate(config.get("custom") or [], 1):
            if not isinstance(item, dict) or item.get("enabled") is False:  # switched off (custom[].enabled)
                continue
            if not isinstance(item.get("regex"), str) or not item["regex"]:
                say(f"forbidden_patterns.custom item {index} has no regex (a non-empty string), skipped")
                continue
            candidates.append((item.get("id"), item["regex"], item))
        for name, regex, item in admit_custom_patterns(candidates, say):
            languages = item.get("languages") or PATTERN_LANGUAGES
            self.custom.append((name, regex, tuple(languages), item.get("message"), item.get("severity", self.severity)))

    @property
    def active(self) -> bool:
        """Whether there is anything to look for"""
        return self.dangerous_calls or bool(self.custom)

    def customs_of(self, language: str) -> list:
        """The custom patterns that apply to a file of language (custom[].languages; every pattern language when it
        names none)"""
        return [item for item in self.custom if language in item[2]]

    def reads_by_structure(self, language: str, quoting: bool) -> bool:
        """Whether the check, for a file of language, reads code by a structure that does not close after a line, so
        that it may find less after it (core_unclosed's note; ledger row C09-20): the built-in dangerous calls read a
        call by its brackets and its quoting; a custom pattern reads the masked lines one by one, which the quoting
        decides and a bracket does not. So, brackets that do not close: the dangerous calls on; quoting that does not
        close (quoting): those, or a custom pattern of the language. Never for a language the check does not support"""
        if not self.supports(language):
            return False
        return self.dangerous_calls or (quoting and bool(self.customs_of(language)))

    @staticmethod
    def supports(language: Optional[str]) -> bool:
        return language in PATTERN_LANGUAGES

    def check(self, code: str, language: str, tree: Optional[ast.AST] = None, file_path: str = "",
              project_map: Optional[Dict] = None) -> List[Violation]:
        """The violations in code (in the given language) ordered by line. For Python, tree is the already-parsed
        syntax tree (parsed here when not given; code that does not parse yields no finding). For C#, project_map (the
        scan results) gives the global usings of the file's project (see _csharp_project_usings)."""
        if not self.active or not self.supports(language):  # a language the table holds no cell of the check for
            return []
        customs = self.customs_of(language)
        # The family whose reader reads the file is the table's (language_checks, the cell's reader): each gives found,
        # (line, offsets, violation) with the called name after them for C++ and Swift (see _ignored), and the lines
        # the custom patterns read
        reader = CELLS[(language, CHECK)].reader
        found, lines = getattr(self, f"_found_{reader}")(code, language, file_path, project_map, customs, tree)
        if self.ignore_names:
            found = [entry for entry in found if not self._ignored(entry)]
        found.extend(self._custom(lines, customs, file_path))
        found.sort(key=lambda entry: (entry[0], entry[1]))
        return [entry[2] for entry in found]

    def _ignored(self, entry: Tuple) -> bool:
        """Whether an item of ignore_names (exact or a glob, fnmatch syntax, case sensitive) matches a dangerous-call
        finding, in every language by the called name as the finding shows it or by its last segment after :: or .
        (system matches os.system and std::system, Command matches exec.Command). The called name is the one C++ and
        Swift findings carry after the violation (std::system, ::popen, Glibc.system; their messages name the kind),
        and otherwise the name the message quotes without a leading "new " and a trailing " with ..." description
        (exec.Command for 'exec.Command with a shell', Function for 'new Function'), the quoted name itself matching
        as well. Each finding's names are matched once per checker"""
        if len(entry) > 3:
            names: Tuple[str, ...] = (entry[3],)
        else:
            reported = entry[2].message[len(_REPORTED_PREFIX):-len(_REPORTED_SUFFIX)]
            called = reported.split(" with ", 1)[0]
            called = called[len("new "):] if called.startswith("new ") else called
            names = (reported, called) if called != reported else (reported,)
        last = _CALLED_LAST_SEGMENT.search(names[-1])
        if last is not None:
            names += (last.group(1),)
        ignored = self._ignored_names.get(names)
        if ignored is None:
            ignored = self._ignored_names[names] = any(name_matches(pattern, name) for pattern in self.ignore_names
                                                       for name in names)
        return ignored

    def _say_step_not_run(self, rule: str, call: str, line: int, file_path: str, words: str) -> None:
        """Name in the result of the check in hand a call at line that a family passes without judging it: the record
        of a step of the check that did not run (result_notes.Cut, cause step_not_run), under the family's rule and in
        its words, unless ignore_names leaves out the call by its name. The one place a family's note of this kind is
        handed to the collector of the check in hand: no module of dangerous_calls imports result_notes (design K10,
        section 2; tests/test_local_values.py holds it; the lead's ruling of 2026-12-24)"""
        if self.ignore_names and self._ignored((line, (0, 0), self._violation(call, line, file_path, ""))):
            return
        cut(Cut(cause="step_not_run", rule=rule, checks=("pattern",), file=file_path, at=line, words=words))

    def _violation(self, name: str, line: int, file_path: str, suggestion: str) -> Violation:
        return ruled(Violation(type="pattern", severity=self.severity, line=line, file=file_path,
                               message=f"{_REPORTED_PREFIX}{name}{_REPORTED_SUFFIX}", suggestion=suggestion),
                     "forbidden_patterns.dangerous_calls")

    def _custom(self, lines: List[str], customs, file_path: str) -> Iterable[Tuple[int, Tuple[int, int], Violation]]:
        for number, line in enumerate(lines, 1):
            for index, (name, regex, _languages, message, severity) in enumerate(customs):
                if regex.search(line.rstrip("\r\n")[:MAX_CUSTOM_LINE_CHARS]):
                    text = f"forbidden pattern '{name}'" + (f": {message}" if message else "")
                    yield number, (1, index), ruled(Violation(
                        type="pattern", severity=severity, line=number, file=file_path, message=text,
                        suggestion=CUSTOM_SUGGESTION), "forbidden_patterns.custom[]", name)


