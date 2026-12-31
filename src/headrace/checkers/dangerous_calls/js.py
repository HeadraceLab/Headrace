"""The dangerous JS/TS calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source:
eval and its relatives, definitions named eval, the child_process calls through every way a module binds them, and
the mixin with _js_calls and _child_process_calls. Split out of checkers/patterns.py unchanged; checkers/patterns
re-exports every name."""

import re
from typing import Dict, Iterable, List, Optional, Tuple

from ...js_masking import _mask_js_comments
from ..base import Violation, blank_js_strings, line_at, newline_offsets


# Built-in JS/TS calls, found on the masked source (comments and string contents replaced with spaces)
_JS_NOT_AFTER = r"(?<![\w$.])"
_JS_GLOBAL = r"(?:(?:window|globalThis|self)\s*\.\s*)?"
_JS_IDENT = r"[A-Za-z_$][\w$]*"
_JS_CALLS = (
    ("eval", re.compile(_JS_NOT_AFTER + _JS_GLOBAL + r"eval\s*\("),
     "avoid evaluating strings as code; use JSON.parse for data"),
    ("new Function", re.compile(_JS_NOT_AFTER + r"new\s+Function\s*\("), "avoid building functions from strings"),
    ("{} with a string", re.compile(_JS_NOT_AFTER + _JS_GLOBAL + r"(setTimeout|setInterval)\s*\(\s*['\"`]"),
     "pass a function instead of a string"),
)
# The longest parameter list of a JS/TS definition named eval; a longer one is taken for a call
_JS_PARAMETERS_MAX = 4096
# Modifier keywords that may come right before a function or method named eval in its definition
_JS_DEFINITION_MODIFIERS = frozenset({"function", "async", "static", "get", "set", "public", "private", "protected",
                                      "readonly", "override", "abstract"})

_CHILD_PROCESS_SUGGESTION = "use execFile or spawn with a list of arguments"
_CHILD_PROCESS_CALLS = ("exec", "execSync")
_CP_MODULE = r"""(?P<quote>['"])(?:node:)?child_process(?P=quote)"""
_CP_REQUIRE = r"require\s*\(\s*" + _CP_MODULE + r"\s*\)"
# Bindings of the child_process module (namespaces) and of its exec / execSync (direct names), on the source with
# comments removed (the module name is a string); a match that starts inside a string is ignored
_CP_NAMESPACES = (
    re.compile(_JS_NOT_AFTER + r"(?:const|let|var)\s+(" + _JS_IDENT + r")\s*=\s*" + _CP_REQUIRE + r"(?!\s*\??\.)"),
    re.compile(_JS_NOT_AFTER + r"import\s+(" + _JS_IDENT + r")\s*=\s*" + _CP_REQUIRE),
    re.compile(_JS_NOT_AFTER + r"import\s+(?:\*\s*as\s+(" + _JS_IDENT + r")|(" + _JS_IDENT + r"))\s*"
               r"(?:,\s*(?:\{[^}]*\}|\*\s*as\s+(" + _JS_IDENT + r"))\s*)?from\s*" + _CP_MODULE),
)
_CP_DESTRUCTURE = re.compile(_JS_NOT_AFTER + r"(?:const|let|var)\s*\{([^}]*)\}\s*=\s*" + _CP_REQUIRE)
_CP_NAMED_IMPORT = re.compile(_JS_NOT_AFTER + r"import\s+(?:" + _JS_IDENT + r"\s*,\s*)?\{([^}]*)\}\s*from\s*"
                              + _CP_MODULE)
_CP_DIRECT = re.compile(_CP_REQUIRE + r"\s*\??\.\s*(?P<call>exec|execSync)\s*\(")


def _js_member_start(masked: str, pos: int) -> Optional[str]:
    """What lets pos of the masked JS/TS source start a statement or a class or object member: "modifier" when a
    modifier keyword comes right before it, "start" when only whitespace lies between it and the start of the source
    or a punctuator that ends a statement or member ({ } ; , *); None when neither does"""
    pos -= 1
    while pos >= 0 and masked[pos].isspace():
        pos -= 1
    if pos < 0 or masked[pos] in "{};,*":
        return "start"
    end = pos + 1
    while pos >= 0 and (masked[pos].isalnum() or masked[pos] in "_$"):
        pos -= 1
    if masked[pos + 1:end] in _JS_DEFINITION_MODIFIERS and (pos < 0 or masked[pos] != "."):
        return "modifier"
    return None


def _js_defines_eval(masked: str, match) -> bool:
    """Whether an eval( match on the masked JS/TS source is the head of a definition named eval (a function
    declaration, a method of a class or an object literal) rather than a call: it is a plain eval that follows the
    start of a statement or member, or a modifier, and its parameter list (balanced parentheses, at most
    _JS_PARAMETERS_MAX characters) is followed by a body (or, in TypeScript, by a return type). A body that starts on
    a later line counts only after a modifier: without one, eval(code) followed by a block on the next line is a
    call in code written without semicolons."""
    if not masked.startswith("eval", match.start()):
        return False
    before = _js_member_start(masked, match.start())
    if before is None:
        return False
    depth = 0
    for pos in range(match.end() - 1, min(len(masked), match.end() + _JS_PARAMETERS_MAX)):
        char = masked[pos]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                after = masked[pos + 1:pos + 65]
                rest = after.lstrip()
                if rest.startswith("{") and before != "modifier":
                    gap = after[:len(after) - len(rest)]
                    return "\n" not in gap and "\r" not in gap
                return rest.startswith(("{", ":"))
    return False


class _JsCalls:
    """The dangerous JS/TS calls of ForbiddenPatternChecker (split out of the class body unchanged)"""

    def _js_calls(self, masked_nc: str, masked: str, file_path: str) -> Iterable[Tuple[int, Tuple[int, int], Violation]]:
        newlines = newline_offsets(masked)
        hits: Dict[int, Tuple[str, str]] = {}
        for name, pattern, suggestion in _JS_CALLS:
            for match in pattern.finditer(masked):
                if name == "eval" and _js_defines_eval(masked, match):
                    continue
                hits.setdefault(match.start(), (name.format(*match.groups()), suggestion))
        for pos, call in self._child_process_calls(masked_nc, masked):
            hits.setdefault(pos, (f"child_process.{call}", _CHILD_PROCESS_SUGGESTION))
        for pos, (name, suggestion) in hits.items():
            line = line_at(newlines, pos)
            yield line, (0, pos), self._violation(name, line, file_path, suggestion)

    @staticmethod
    def _child_process_calls(masked_nc: str, masked: str) -> Iterable[Tuple[int, str]]:
        """(offset, exec or execSync) of each call of child_process's exec / execSync: through a namespace (require,
        import * as, a default import), through a name bound by destructuring or a named import (aliases included),
        or directly on require('child_process')"""
        def in_code(match) -> bool:
            # String contents are blank in masked, so a binding written inside a string is not one
            return masked[match.start()] == masked_nc[match.start()]

        namespaces, direct = set(), {}
        for pattern in _CP_NAMESPACES:
            for match in filter(in_code, pattern.finditer(masked_nc)):
                namespaces.update(name for name in match.groups() if name and re.fullmatch(_JS_IDENT, name))
        for pattern, separator in ((_CP_DESTRUCTURE, r"\s*:\s*"), (_CP_NAMED_IMPORT, r"\s+as\s+")):
            for match in filter(in_code, pattern.finditer(masked_nc)):
                for entry in match.group(1).split(","):
                    parts = re.split(separator, entry.strip(), maxsplit=1)
                    key, alias = parts[0].strip(), parts[-1].strip()
                    if key in _CHILD_PROCESS_CALLS and re.fullmatch(_JS_IDENT, alias):
                        direct[alias] = key
        for match in filter(in_code, _CP_DIRECT.finditer(masked_nc)):
            yield match.start(), match.group("call")
        for name in namespaces:
            pattern = re.compile(_JS_NOT_AFTER + re.escape(name) + r"\s*\??\.\s*(exec|execSync)\s*\(")
            for match in pattern.finditer(masked):
                yield match.start(), match.group(1)
        for name, call in direct.items():
            for match in re.finditer(_JS_NOT_AFTER + re.escape(name) + r"\s*\(", masked):
                yield match.start(), call

    def _found_js(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                  tree=None) -> Tuple[List[tuple], List[str]]:
        """check for JS/TS: the dangerous calls (when they are switched on) and the masked lines the custom patterns
        read"""
        found: List[tuple] = []
        masked_nc, strings = _mask_js_comments(code)
        masked = blank_js_strings(masked_nc, strings)
        if self.dangerous_calls:
            found.extend(self._js_calls(masked_nc, masked, file_path))
        lines = masked.split("\n") if customs else []
        return found, lines
