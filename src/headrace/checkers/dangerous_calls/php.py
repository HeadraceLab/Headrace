"""The dangerous PHP calls of the forbidden-pattern checker (checkers/patterns.py), found case-insensitively on the
masked source: calls of the global functions and the backtick operator, unless a namespace shadows the name, and the
mixin with _php_calls. Split out of checkers/patterns.py unchanged; checkers/patterns re-exports every name."""

import bisect
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..base import Violation, line_at, newline_offsets
from .common import _PHP_EVAL_SUGGESTION, _go_bracket_spans


# Built-in PHP calls, found case-insensitively on the masked source (source_masking.mask_source) as calls of the
# global functions (see _php_calls): name -> suggestion; the backtick operator has the shell suggestion
_PHP_SHELL_SUGGESTION = ("pass the program and its arguments without a shell, for example through proc_open with an "
                         "argument array, and validate every argument")
_PHP_SUGGESTIONS = {
    "eval": _PHP_EVAL_SUGGESTION,
    "exec": _PHP_SHELL_SUGGESTION, "shell_exec": _PHP_SHELL_SUGGESTION, "system": _PHP_SHELL_SUGGESTION,
    "passthru": _PHP_SHELL_SUGGESTION, "popen": _PHP_SHELL_SUGGESTION, "proc_open": _PHP_SHELL_SUGGESTION,
    "pcntl_exec": _PHP_SHELL_SUGGESTION,
    "unserialize": "pass ['allowed_classes' => false] or use json_decode",
    "create_function": "use a closure",
}
_PHP_BACKTICK = "backtick operator"
# A call of one of those names: unqualified, or fully qualified with a leading \ (a name with a namespace before it,
# App\exec or namespace\exec, is never the global function, and neither is a $variable call). PHP's names and
# keywords are matched in either case of their ASCII letters only (the a flag: a long s or a dotless or dotted i makes
# another name)
_PHP_CALL = re.compile(r"(?<![\w$\\])(\\?)((?ai:" + "|".join(sorted(_PHP_SUGGESTIONS, key=len, reverse=True))
                       + r"))\s*\(")
# What may come right before the name of a call that is no call of the global function: a method or static call, a
# declaration (function name( and function &name(), an instantiation (new System()
_PHP_NOT_A_CALL = re.compile(r"(?:->|::|(?<![\w$\\])(?:(?ai:function)\s*&?|(?ai:new)))$")
# What comes right before \System( in an instantiation (new \System() of a class of the global namespace
_PHP_NEW = re.compile(r"(?<![\w$\\])new$", re.IGNORECASE | re.ASCII)
# An unqualified call of any name (for the aliases of the global functions: use function exec as run;)
_PHP_NAMED_CALL = re.compile(r"(?<![\w$\\])()([A-Za-z_]\w*)\s*\(")
# The start of an argument array as the first argument of proc_open ([...] or array(...))
_PHP_ARRAY = re.compile(r"\s*(?:\[|array\s*\()", re.IGNORECASE | re.ASCII)
# A quoted key followed by => at the start of an array element (masked: the quotes kept, the text between blanked)
_PHP_QUOTED_KEY = re.compile(r"\s*(['\"])([^'\"]*)\1\s*=>")


def _php_lower(text: str) -> str:
    """php_syntax.php_lower (PHP's comparison of names), imported at the first call as the module's other import of
    the PHP reader is: at load time the module imports nothing but the modules below it (tests/test_split_a.py)"""
    from ...php_symbols import php_lower
    return php_lower(text)


def _php_option(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], opening: int, option: str) -> bool:
    """Whether the call whose opening parenthesis is at opening passes option as a quoted key of the options array
    in its second argument ([...] or array(...) written at its start, the key followed by =>, at the array's own
    level): the key's text is read from code where the masked source has blanked it, so a word in a comment, an
    index ($d['allowed_classes']) or a key of a nested array or call does not count. Each element of the array is
    looked at once."""
    closing, commas = spans[opening]
    if not commas:
        return False
    end = commas[1] if len(commas) > 1 else closing
    array = _PHP_ARRAY.match(masked, commas[0] + 1, end)
    if array is None or array.end() - 1 not in spans:
        return False
    bracket = array.end() - 1
    array_closing, elements = spans[bracket]
    if array_closing > end:
        return False
    for start, stop in zip([bracket] + elements, elements + [array_closing]):
        key = _PHP_QUOTED_KEY.match(masked, start + 1, stop)
        if key is not None and code[key.start(2):key.end(2)] == option:
            return True
    return False


def _php_attribute_spans(masked: str) -> List[Tuple[int, int]]:
    """The attribute groups #[...] of a masked PHP source, as disjoint (start, end) offsets in source order (an
    attribute group that never closes is left out)"""
    spans = _go_bracket_spans(masked)
    merged: List[Tuple[int, int]] = []
    for found in re.finditer(r"#\[", masked):
        closing = spans.get(found.start() + 1)
        if closing is None:
            continue
        if merged and found.start() < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], closing[0] + 1))
        else:
            merged.append((found.start(), closing[0] + 1))
    return merged


def _php_shadowed(code: str, masked: str) -> Tuple[Dict[str, Set[str]], Dict[str, Dict[str, str]], List[int],
                                                  List[str]]:
    """How each namespace of the file binds the names of PHP's dangerous global functions, in lower case (namespace
    in lower case -> names): shadowed, the names bound to a function of its own, through a use function import of a
    function of another namespace (use function Acme\\exec, or an alias: use function Acme\\run as exec) or a
    function declared outside every class-like type in a namespace other than the global one (in the global
    namespace it would redeclare the global function); and aliases, the names a use function import of a global
    function binds to it (use function exec as run: run -> exec; use function exec; binds exec to the global exec
    itself and changes nothing). With the offset at which each namespace starts and its name, in source order, for
    the namespace of a call"""
    from ...php_symbols import php_symbols
    lowered = _php_lower(masked)
    if not any(name in lowered for name in _PHP_SUGGESTIONS):
        return {}, {}, [], []
    symbols = php_symbols(code, masked)
    shadowed: Dict[str, Set[str]] = {}
    aliases: Dict[str, Dict[str, str]] = {}
    for imported in symbols.imports:
        if imported.kind != "function":
            continue
        name = _php_lower(imported.name.lstrip("\\"))
        bound = _php_lower(imported.alias or name.rsplit("\\", 1)[-1])
        namespace = _php_lower(imported.namespace)
        if "\\" not in name and name in _PHP_SUGGESTIONS:  # The global function itself, under its name or an alias
            if bound != name:
                aliases.setdefault(namespace, {})[bound] = name
        elif bound in _PHP_SUGGESTIONS:
            shadowed.setdefault(namespace, set()).add(bound)
    for function in symbols.functions:
        if (function.container in ("", "function") and function.namespace
                and _php_lower(function.name) in _PHP_SUGGESTIONS):
            shadowed.setdefault(_php_lower(function.namespace), set()).add(_php_lower(function.name))
    if not shadowed and not aliases:
        return {}, {}, [], []
    line_starts = [0] + [offset + 1 for offset in newline_offsets(masked)]
    starts = [line_starts[namespace.line - 1] for namespace in symbols.namespaces if namespace.line <= len(line_starts)]
    names = [_php_lower(namespace.name) for namespace in symbols.namespaces][:len(starts)]
    return shadowed, aliases, starts, names


def _php_candidates(masked: str, aliases: Dict[str, Dict[str, str]]) -> Tuple[list, List[Tuple[int, int]], List[int]]:
    """The candidate calls of _php_calls on the masked source: the calls of the listed global functions and of the
    names the namespaces alias them to, and the attribute groups #[...] with their starts. An import of the global
    function itself (use function exec; or use function \\exec;) shadows nothing, and the alias of one (use function
    exec as run;) is the global function: run( is reported as exec."""
    matches = list(_PHP_CALL.finditer(masked))
    alias_names = {alias for bound in aliases.values() for alias in bound if alias not in _PHP_SUGGESTIONS}
    if alias_names:  # Each unqualified call is looked up by its name, so many aliases cost no more
        matches.extend(match for match in _PHP_NAMED_CALL.finditer(masked) if _php_lower(match.group(2)) in alias_names)
    attributes = _php_attribute_spans(masked) if "#[" in masked else []
    attribute_starts = [start for start, _ in attributes]
    return matches, attributes, attribute_starts


class _PhpCalls:
    """The dangerous PHP calls of ForbiddenPatternChecker (split out of the class body unchanged)"""

    def _php_calls(self, code: str, masked: str, file_path: str) -> Iterable[Tuple[int, Tuple[int, int], Violation]]:
        """PHP: calls of the global functions eval, exec, shell_exec, system, passthru, popen, proc_open (unless its
        first argument is an argument array, which runs no shell), pcntl_exec, unserialize (unless the call passes an
        allowed_classes option) and create_function, matched without regard to case, and the backtick operator (each
        pair of backticks left in the masked source). A method or static call (->exec(, ::exec(), a declaration
        (function exec(), an instantiation (new System(, new \\System(), a name inside an attribute group (#[Exec('x')])
        and a namespace-qualified call (App\\exec() are no calls of the global function; an unqualified call is none
        either where the namespace it is in imports a function of that name (use function X\\exec, or an alias) or
        declares one (function exec() in a namespace other than the global one), while \\exec( always is
        (_php_shadowed); the alias of a global function is reported under its name (_php_candidates)."""
        newlines = newline_offsets(masked)
        shadowed, aliases, starts, names = _php_shadowed(code, masked)
        spans = None
        matches, attributes, attribute_starts = _php_candidates(masked, aliases)  # the candidates and attributes
        for match in matches:
            name = _php_lower(match.group(2))
            if attributes:  # A name inside an attribute group #[...] names a class
                index = bisect.bisect_right(attribute_starts, match.start()) - 1
                if index >= 0 and match.start() < attributes[index][1]:
                    continue
            # The whitespace before the name (blanked comments included) is walked back once: a run of it lies
            # before one name only, so the cost stays linear
            end = match.start()
            while end > 0 and masked[end - 1].isspace():
                end -= 1
            if (_PHP_NEW if match.group(1) else _PHP_NOT_A_CALL).search(masked, max(0, end - 16), end):
                continue
            if not match.group(1):
                if shadowed or aliases:
                    index = bisect.bisect_right(starts, match.start()) - 1
                    namespace = names[index] if index >= 0 else ""
                    if name in aliases.get(namespace, ()):
                        name = aliases[namespace][name]
                    elif name in shadowed.get(namespace, ()) or name not in _PHP_SUGGESTIONS:
                        continue
            if name in ("unserialize", "proc_open"):
                if spans is None:
                    spans = _go_bracket_spans(masked)
                opening = match.end() - 1
                if name == "proc_open" and _PHP_ARRAY.match(masked, opening + 1):
                    continue
                if name == "unserialize" and opening in spans and _php_option(code, masked, spans, opening,
                                                                            "allowed_classes"):
                    continue
            line = line_at(newlines, match.start())
            yield line, (0, match.start()), self._violation(name, line, file_path, _PHP_SUGGESTIONS[name])
        ticks = [m.start() for m in re.finditer("`", masked)]
        for position in ticks[0:len(ticks) - 1:2]:
            line = line_at(newlines, position)
            yield line, (0, position), self._violation(_PHP_BACKTICK, line, file_path, _PHP_SHELL_SUGGESTION)

    def _found_php(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                   tree=None) -> Tuple[List[tuple], List[str]]:
        """check for PHP: the dangerous calls (when they are switched on) and the masked lines the custom patterns
        read"""
        found: List[tuple] = []
        # The text outside <?php ... ?>, comments and the contents of strings, heredocs, nowdocs and backtick
        # strings become spaces (the backticks stay), a lone CR becomes a line break, offsets stay
        # (source_masking.mask_source)
        from ...source_masking import mask_source
        masked = mask_source(code, "php")
        if self.dangerous_calls:
            found.extend(self._php_calls(code, masked, file_path))
        lines = masked.split("\n") if customs else []
        return found, lines
