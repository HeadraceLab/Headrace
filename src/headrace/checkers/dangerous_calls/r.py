"""The dangerous R calls of the forbidden-pattern checker (checkers/patterns.py), read from the recognizer's records
(r_symbols: the calls with their argument spans, the global and closure writes, the sources and loads) with the
argument texts on the masked source (masking_r.mask_r_path: comments and string contents blank, a document's prose
blank), and the mixin with _found_r (design section 6).

A call is judged by the name it is bound to (design K10, Line A1, row C09-21): a qualified name by one judge
(_r_unqualified), an argument through the parentheses around it (_r_unwrapped), a name rlang gives in a file that
attaches rlang as rlang's (_r_parser), and do.call() as the call of the function its first argument names
(_RCalls._r_do_call)."""

import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..base import Violation, is_test_path, ruled
from .common import _PHP_EVAL_SUGGESTION, _go_arguments, _go_bracket_spans

_R_SUGGESTIONS = {
    "<<-": "return the value, or keep the state in an environment the caller passes; a global written from a "
           "function makes the result depend on the order of the calls",
    "<<- to a closure variable": "return the new value, or keep the state in an environment you create and pass",
    "attach": "use pkg::name, with(), or data$column instead of attaching",
    "setwd": "build paths from the project root (here::here() or file.path()) instead of changing the working "
             "directory",
    "rm(list = ls())": "restart R for a clean session (rm() leaves the attached packages, the options and the "
                       "working directory as they were)",
    "eval": _PHP_EVAL_SUGGESTION,
    "command": "pass the program and its arguments as literals (system2(\"git\", c(\"status\"))), or quote each "
               "built value with shQuote()",
    "path": "give source() and load() a literal path, so the dependency can be followed (a directory of scripts: "
            "lapply(list.files(\"R\", full.names = TRUE), source))",
    "install": "declare the package in DESCRIPTION or renv.lock and install it outside the code (renv::restore())",
}
# The calls that run a command, and the parameters that hold it (by name, or by position from 0)
_R_COMMAND_CALLS = {"system": (("command", 0),), "system2": (("command", 0), ("args", 1)),
                    "shell": (("cmd", 0),), "processx::run": (("command", 0), ("args", 1))}
_R_EVAL_TEXT = ("parse", "str2lang", "str2expression", "rlang::parse_expr", "rlang::parse_exprs", "rlang::parse_quo",
                "rlang::parse_quos")
# The packages whose names a file that attaches them (library(), require()) calls bare, and the names read here
_R_ATTACHED_NAMES = {"rlang": ("parse_expr", "parse_exprs", "parse_quo", "parse_quos")}
_R_INSTALLERS = {"install.packages": "install.packages", "pak::pak": "pak::pak", "pak::pkg_install": "pak::pkg_install",
                 "BiocManager::install": "BiocManager::install"}
_R_INSTALLER_PREFIXES = ("remotes::install_", "devtools::install")
_R_NAMED = re.compile(r"\s*([A-Za-z.][\w.]*|`[^`]*`)\s*=(?!=)\s*", re.S)
_R_STRING = re.compile(r"\s*[rR]?([\"'])[^\"'\n]*\1\s*")
_R_VECTOR = re.compile(r"\s*(?:base::)?c\s*\(", re.S)
_R_EMPTY = re.compile(r"\s*(?:(?:base::)?character\s*\(\s*(?:0\s*)?\)|NULL)\s*")  # no blank run split in two
# The name a call is written with at the start of an argument, bare or qualified (judged by _r_unqualified)
_R_CALL_HEAD = re.compile(r"\s*((?:[A-Za-z.][\w.]*:::?)?[A-Za-z.][\w.]*)\s*\(", re.S)
# A function named by do.call's what: a name, bare or qualified
_R_FUNCTION_NAME = re.compile(r"(?:[A-Za-z.][\w.]*:::?)?[A-Za-z.][\w.]*")
# The list() of do.call's args, whose items are the arguments of the call
_R_LIST = re.compile(r"\s*(?:base::)?list\s*\(", re.S)


def _r_unqualified(name: str) -> str:
    """A called name without a base:: or utils:: qualifier (base::setwd is setwd): the one judge of a qualified name"""
    for prefix in ("base::", "utils::"):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


def _r_arguments(masked: str, spans, args_span: Tuple[int, int]) -> Optional[List[Tuple[Optional[str], str]]]:
    """The arguments of a call as (name or None, masked value text), split at the call's own commas; None when the
    call does not close"""
    parts = _go_arguments(masked, spans, args_span[0] - 1)
    if parts is None:
        return None
    found = []
    for part in parts:
        named = _R_NAMED.match(part)
        found.append((named.group(1), part[named.end():]) if named else (None, part))
    return found


def _r_argument(arguments, name: str, position: int) -> Optional[str]:
    """The value of a parameter given by name, else the positional argument at position (named ones skipped)"""
    for given, value in arguments:
        if given == name:
            return value
    positional = [value for given, value in arguments if given is None]
    return positional[position] if position < len(positional) else None


def _r_items(masked: str, spans, opening: int) -> Optional[List[Tuple[Optional[str], str, int]]]:
    """The arguments of the call whose ( is at opening as (name or None, masked value text, the value's offset), split
    at the call's own commas; None when the call does not close"""
    if opening not in spans:
        return None
    closing, commas = spans[opening]
    bounds = [opening] + commas + [closing]
    found = []
    for left, right in zip(bounds, bounds[1:]):
        raw = masked[left + 1:right]
        part = raw.strip()
        if not part:
            continue
        start = left + 1 + len(raw) - len(raw.lstrip())
        named = _R_NAMED.match(part)
        found.append((named.group(1), part[named.end():], start + named.end()) if named else (None, part, start))
    return found


def _r_item(items, name: str, position: int) -> Optional[Tuple[str, int]]:
    """(value, offset) of a parameter given by name, else of the positional argument at position (named ones skipped)"""
    for given, value, offset in items:
        if given == name:
            return value, offset
    positional = [(value, offset) for given, value, offset in items if given is None]
    return positional[position] if position < len(positional) else None


def _r_parser(written: str, own: Set[str], attached) -> Optional[str]:
    """The function that parses text a call head names (_R_EVAL_TEXT), judged by _r_unqualified; a bare name of a
    package the file attaches (_R_ATTACHED_NAMES) that the project does not define itself is that package's; None
    otherwise"""
    name = _r_unqualified(written)
    if name in _R_EVAL_TEXT:
        return name
    if "::" not in written and written not in own:
        for package, names in _R_ATTACHED_NAMES.items():
            if written in names and package in attached:
                return f"{package}::{written}"
    return None


def _r_unwrapped(masked: str, spans, start: int, end: int) -> Tuple[int, int]:
    """The first and last offsets of the masked text from start to end (both included) without the parentheses around
    it ((parse(text = s)) is parse(text = s)), a ( taken off only with the ) that closes it (spans); each offset moves
    one way only, so the work is linear in the text"""
    while start < end and masked[start] == "(" and spans.get(start, (-1,))[0] == end:
        start, end = start + 1, end - 1
        while start <= end and masked[start].isspace():
            start += 1
        while end >= start and masked[end].isspace():
            end -= 1
    return start, end


def _r_literal(value: str, masked: str, spans, start: int) -> bool:
    """Whether an argument's masked text is a string literal, an empty vector, or c() of string literals"""
    if _R_STRING.fullmatch(value) or _R_EMPTY.fullmatch(value):
        return True
    vector = _R_VECTOR.match(value)
    if vector is None or not value.rstrip().endswith(")"):
        return False
    opening = masked.find("(", start + value.find("c"))
    inner = _go_arguments(masked, spans, opening)
    return inner is not None and all(_R_STRING.fullmatch(item) for item in inner)


class _RCalls:
    """The dangerous R calls of ForbiddenPatternChecker"""

    def _r_own_definitions(self, symbols, project_map: Optional[Dict]) -> Set[str]:
        """The functions the project defines itself at top level (the checked file's top-level functions, and the
        top_level_functions and function r_defines of the R files of the scan results that are no test files): a
        bare call of one of them is none. A value shadows no call (R's function lookup skips it). The scan results
        are read once per files list"""
        from ...r_packages import is_r_path
        names = {function.name for function in symbols.functions if function.top_level}
        files = project_map.get("files") or [] if isinstance(project_map, dict) else []
        if not files:
            return names
        cached = self._r_own
        if cached is None or cached[0] is not files or cached[1] != len(files):
            defined = set()
            for entry in files:
                path = str(entry.get("path", "")) if isinstance(entry, dict) else ""
                if is_r_path(path) and not is_test_path(path):
                    defined.update(str(name) for name in entry.get("top_level_functions") or ())
                    defined.update(str(item[0]) for item in entry.get("r_defines") or ()
                                   if isinstance(item, (list, tuple)) and len(item) >= 3 and item[2] == "function")
            cached = self._r_own = (files, len(files), frozenset(defined))
        return names | cached[2]

    def _r_call_name(self, call, masked: str, spans, own: Set[str], context=("", frozenset())
                     ) -> Optional[Tuple[str, str]]:
        """(reported name, suggestion key) of a dangerous call, or None; do.call() is the call of the function it names
        (_r_do_call). context: (the code, the packages the file attaches)"""
        written = call.name
        name = _r_unqualified(written)
        if "$" in name or "@" in name or (name == written and "::" not in name and name in own):
            return None
        if name == "do.call":
            return self._r_do_call(call, masked, spans, own, context)
        return self._r_judged(name, call, masked, spans, own, context[1])

    def _r_judged(self, name: str, call, masked: str, spans, own: Set[str], attached) -> Optional[Tuple[str, str]]:
        """The verdict of a call of name (as _r_unqualified gives it) whose arguments are those of call; call None when
        they cannot be read (do.call's args no list()), where the command of a command call is no literal"""
        if name in ("attach", "setwd"):
            return name, name
        if name in _R_INSTALLERS:
            return _R_INSTALLERS[name], "install"
        if name.startswith(_R_INSTALLER_PREFIXES):
            return name, "install"
        arguments = _r_arguments(masked, spans, call.args_span) if call is not None else None
        if arguments is None:
            return (name, "command") if call is None and name in _R_COMMAND_CALLS else None
        if name == "rm":
            listed = _r_argument(arguments, "list", 99)
            head = _R_CALL_HEAD.match(self._r_unwrapped_text(masked, spans, call, listed or ""))
            return ("rm(list = ls())", "rm(list = ls())") if head and _r_unqualified(head.group(1)) == "ls" else None
        if name == "eval":
            return self._r_eval(call, arguments, masked, spans, own, attached)
        if name in _R_COMMAND_CALLS:
            for parameter, position in _R_COMMAND_CALLS[name]:
                value = _r_argument(arguments, parameter, position)
                if value is not None and not _r_literal(value, masked, spans, self._r_offset(masked, call, value)):
                    return name, "command"
        return None

    def _r_eval(self, call, arguments, masked: str, spans, own: Set[str], attached) -> Optional[Tuple[str, str]]:
        """eval() of an expression that parses text (its expr through the parentheses around it): reported as
        eval(<the parser>())"""
        expr = self._r_unwrapped_text(masked, spans, call, _r_argument(arguments, "expr", 0) or "")
        head = _R_CALL_HEAD.match(expr)
        parser = _r_parser(head.group(1), own, attached) if head is not None else None
        if parser is None:
            return None
        if parser == "parse" and not self._r_parses_text(masked, spans, call, expr, head):
            return None
        return f"eval({parser}())", "eval"

    def _r_do_call(self, call, masked: str, spans, own: Set[str], context) -> Optional[Tuple[str, str]]:
        """do.call(what, args): the call of the function what names (a string or a name, bare or qualified), judged
        with the items of args when args is a list() (_r_judged), else with arguments the check cannot read; None when
        what names no function the check can name, or one the project defines itself (bare)"""
        code, attached = context
        items = _r_items(masked, spans, call.args_span[0] - 1)
        what = _r_item(items or [], "what", 0)
        listed = _r_item(items or [], "args", 1)
        if what is None or listed is None:
            return None
        text, start = what
        if _R_STRING.fullmatch(text):
            raw = code[start:start + len(text)].strip()
            written = (raw[1:] if raw[:1] in ("r", "R") else raw)[1:-1]
        else:
            written = text
        if not _R_FUNCTION_NAME.fullmatch(written):
            return None
        name = _r_unqualified(written)
        if name == written and "::" not in name and name in own:
            return None
        value, offset = listed
        opening = offset + _R_LIST.match(value).end() - 1 if _R_LIST.match(value) else None
        inner = None
        if opening in spans and spans[opening][0] == offset + len(value) - 1:
            inner = call._replace(name=written, args_span=(opening + 1, spans[opening][0]))
        return self._r_judged(name, inner, masked, spans, own, attached)

    def _r_parses_text(self, masked: str, spans, call, expr: str, head) -> bool:
        """Whether a parse() call parses text: a text argument, by name or by position (parse(file, n, text), the
        positional arguments filling the parameters not named); parse(file = "x.R") reads a file like source()"""
        opening = self._r_offset(masked, call, expr) + head.end() - 1
        inner = _r_arguments(masked, spans, (opening + 1, opening + 1))
        if inner is None:
            return True
        named = {given for given, _ in inner if given is not None}
        if "text" in named:
            return True
        open_parameters = [parameter for parameter in ("file", "n", "text") if parameter not in named]
        return open_parameters.index("text") < len([1 for given, _ in inner if given is None])

    def _r_unwrapped_text(self, masked: str, spans, call, value: str) -> str:
        """An argument's masked text without the parentheses around it (_r_unwrapped)"""
        start = self._r_offset(masked, call, value) if value else -1
        if start < 0:
            return value
        start, end = _r_unwrapped(masked, spans, start, start + len(value) - 1)
        return masked[start:end + 1]

    @staticmethod
    def _r_offset(masked: str, call, value: str) -> int:
        """The offset of an argument's text within the call's arguments"""
        return masked.find(value, call.args_span[0], call.args_span[1] + 1)

    def _r_calls(self, code: str, masked: str, file_path: str, project_map: Optional[Dict]
                 ) -> Iterable[Tuple[int, Tuple[int, int], Violation]]:
        """R: the rows of design section 6, from the records of r_symbols (a document's prose is no code)"""
        from ...r_symbols import r_symbols
        symbols = r_symbols(code, file_path or None)
        own = self._r_own_definitions(symbols, project_map)
        spans = _go_bracket_spans(masked)
        attached = {package.name for package in symbols.packages if package.form in ("library", "require")}
        for call in symbols.calls:
            found = self._r_call_name(call, masked, spans, own, (code, attached))
            if found is not None:
                yield call.line, (0, call.args_span[0]), self._violation(found[0], call.line, file_path,
                                                                         _R_SUGGESTIONS[found[1]])
        for source in symbols.sources:
            if source.path is None and source.kind in ("source", "sys.source") \
                    and (source.kind not in own or "::" in source.kind):
                yield source.line, (1, 0), self._violation(source.kind, source.line, file_path, _R_SUGGESTIONS["path"])
        for load in symbols.loads:
            if load.kind == "load" and load.path is None and "load" not in own:
                yield load.line, (1, 1), self._violation("load", load.line, file_path, _R_SUGGESTIONS["path"])
        for name, line in symbols.global_writes:
            yield line, (2, 0), self._violation("<<-", line, file_path, _R_SUGGESTIONS["<<-"])
        if self.r_closure_writes:
            for name, line in symbols.closure_writes:
                violation = self._violation("<<- to a closure variable", line, file_path,
                                            _R_SUGGESTIONS["<<- to a closure variable"])
                violation.severity = "info"
                ruled(violation, "r.closure_writes")
                yield line, (2, 1), violation

    def _found_r(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                 tree=None) -> Tuple[List[tuple], List[str]]:
        """check for R: the dangerous calls (when they are switched on) and the masked lines the custom patterns read
        (comments and string contents blank; a document's prose blank, its chunks read)"""
        from ...masking_r import mask_r_path
        masked = mask_r_path(code, file_path or None)
        found: List[tuple] = []
        if self.dangerous_calls:
            found.extend(self._r_calls(code, masked, file_path, project_map))
        lines = masked.split("\n") if customs else []
        return found, lines
