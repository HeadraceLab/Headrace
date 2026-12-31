"""The dangerous Go, Java and Kotlin calls of the forbidden-pattern checker (checkers/patterns.py), found on the
masked source: exec.Command with a shell, the html/template conversions, the JVM process, deserialization and script
calls by each file's imports, and the mixin with _go_calls and _jvm_calls. Split out of checkers/patterns.py
unchanged; checkers/patterns re-exports every name."""

import bisect
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ...masking_translation import readers_text
from ..base import Violation, line_at, newline_offsets
from .common import _GO_SHELLS, _GO_SHELL_FLAGS, _GO_SHELL_SUGGESTION, _go_arguments, _go_bracket_spans


# Built-in Go calls, found on the masked source (comments and string contents replaced with spaces), with the
# package name each file's imports give (an alias, or the last segment of the import path)
# exec.Command(name, arg...) and exec.CommandContext(ctx, name, arg...): the position of the program argument
_GO_EXEC_CALLS = {"Command": 0, "CommandContext": 1}
# The html/template types whose conversion marks a value as safe, so the template does not escape it
_GO_TEMPLATE_TYPES = ("HTML", "JS", "URL", "HTMLAttr", "CSS", "Srcset")
_GO_TEMPLATE_SUGGESTION = "let html/template escape the value, or sanitize it first"
_GO_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|`[^`]*`')
# Built-in Java and Kotlin calls, found on the masked source (source_masking.mask_source) with the class names each
# file can use (see _jvm_class_names): the classes by simple name -> their package
_JVM_CLASSES = {"Runtime": "java.lang", "ProcessBuilder": "java.lang", "ObjectInputStream": "java.io",
                "XMLDecoder": "java.beans"}
_JVM_SUGGESTIONS = {
    "Runtime.exec": "use ProcessBuilder with a list of arguments",
    "ProcessBuilder with a shell": _GO_SHELL_SUGGESTION,
    "ObjectInputStream.readObject": ("use a data format such as JSON for data that may come from outside, or an "
                                     "ObjectInputFilter that allows only the expected classes"),
    "XMLDecoder.readObject": "use a data format such as JSON for data that may come from outside",
    "ScriptEngine.eval": "avoid evaluating strings as code",
}
# A single string literal (its text is compared with the shell names, so escapes and Kotlin templates never match)
_JVM_STRING = re.compile(r'"[^"\n]*"')
# The list-building calls whose arguments are a ProcessBuilder's command, when one is its first argument
_JVM_LIST_CALL = re.compile(r"\s*(?:(?:java\s*\.\s*util\s*\.\s*)?(?:List\s*\.\s*of|Arrays\s*\.\s*asList)"
                            r"|(?<![\w$.])(?:listOf|mutableListOf|arrayListOf))\s*\(")
# A call on a receiver, also through Kotlin's safe call (?.) and not-null assertion (!!.)
_JVM_RECEIVER = r"\s*(?:!!\s*)?\??\.\s*"
_JVM_READ_OBJECT = re.compile(r"\.\s*readObject\s*\(\s*\)")
_JVM_EVAL = re.compile(r"\.\s*eval\s*\(")
_JVM_SCRIPT_PACKAGE = re.compile(r"(?<![\w$.])javax\s*\.\s*script\s*\.")


def _go_package_names(code: str, masked: str) -> List[Tuple[str, str]]:
    """(name, import path) for the imports of os/exec and html/template in a Go file: the alias, or the last segment
    of the path; "" for a dot import, whose names are used bare; a blank import (_) binds no name"""
    from ...go_symbols import go_imports
    found = []
    for entry in go_imports(code, masked):
        if entry.path not in ("os/exec", "html/template") or entry.alias == "_":
            continue
        name = "" if entry.alias == "." else entry.alias or entry.path.rsplit("/", 1)[-1]
        found.append((name, entry.path))
    return found


def _go_literal(argument: str) -> Optional[str]:
    """The value of an argument that is a single Go string literal (interpreted or raw, without escapes), or None"""
    if _GO_STRING.fullmatch(argument) and "\\" not in argument:
        return argument[1:-1]
    return None


def _go_runs_a_shell(call: str, arguments: List[str]) -> bool:
    """exec.Command(shell, flag, ...) / exec.CommandContext(ctx, shell, flag, ...) with a shell and its -c flag"""
    index = _GO_EXEC_CALLS[call]
    if len(arguments) < index + 2:
        return False
    return (_go_literal(arguments[index]) in _GO_SHELLS
            and _go_literal(arguments[index + 1]) in _GO_SHELL_FLAGS)


def _go_marks_safe(call: str, arguments: List[str]) -> bool:
    """template.HTML(x) and the like, unless x is a single string literal (a constant the author wrote)"""
    return len(arguments) == 1 and _GO_STRING.fullmatch(arguments[0]) is None


def _jvm_imports(code: str, masked: str, language: str) -> List[Tuple[str, Optional[str]]]:
    """(name as written, Kotlin alias or None) of each import of a Java or Kotlin file (jvm_symbols: static dropped,
    wildcards kept as a.b.*); a Kotlin file's are those of its header (kotlin_symbols.kotlin_imports)"""
    from ...jvm_symbols import jvm_symbols
    from ...kotlin_symbols import kotlin_imports
    if language != "kotlin":
        return [(imported.name, None) for imported in jvm_symbols(code, language, masked).imports]
    found = []
    for match in kotlin_imports(masked):
        alias = re.match(r"\s+as\s+`?([A-Za-z_]\w*)", masked[match.end(1):match.end()])
        found.append((match.group(1).replace("`", ""), alias.group(1) if alias else None))
    return found


def _jvm_class_names(imports: List[Tuple[str, Optional[str]]], declared: Iterable[str] = ()) -> Dict[str, Set[str]]:
    """The names under which each class of _JVM_CLASSES is used bare in a file with these imports: an explicit import
    binds its simple name (or its Kotlin alias), a wildcard import of the class's package binds the simple name, and
    the java.lang classes have their simple name without an import; an explicit import of another class of the same
    simple name hides it, and so does a type of that name the file declares (declared: the names of its types,
    top-level and nested). The qualified name works in any file and is matched separately."""
    declared = set(declared)
    explicit: Dict[str, str] = {}
    wildcards: Set[str] = set()
    for name, alias in imports:
        if name.endswith(".*"):
            wildcards.add(name[:-2])
        else:
            explicit[alias or name.rsplit(".", 1)[-1]] = name
    names: Dict[str, Set[str]] = {}
    for simple, package in _JVM_CLASSES.items():
        qualified = f"{package}.{simple}"
        bound = {bare for bare, imported in explicit.items() if imported == qualified}
        if simple not in explicit and simple not in declared and (package == "java.lang" or package in wildcards):
            bound.add(simple)
        names[simple] = bound
    return names


def _jvm_class_pattern(simple: str, bound: Set[str]) -> str:
    """A regex for a use of the class: one of its bound names, or its qualified name (java.lang.Runtime)"""
    qualified = r"\s*\.\s*".join(re.escape(part) for part in f"{_JVM_CLASSES[simple]}.{simple}".split("."))
    return r"(?<![\w$.])(?:" + "|".join([qualified] + [re.escape(name) for name in sorted(bound)]) + r")(?![\w$])"


def _jvm_literal(argument: str) -> Optional[str]:
    """The text of an argument that is a single string literal, or None"""
    return argument[1:-1] if _JVM_STRING.fullmatch(argument) else None


def _jvm_runs_a_shell(arguments: List[str]) -> bool:
    """The first two arguments are a shell and its -c, /c or /C flag"""
    return (len(arguments) >= 2 and _jvm_literal(arguments[0]) in _GO_SHELLS
            and _jvm_literal(arguments[1]) in _GO_SHELL_FLAGS)


def _jvm_shell_command(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], opening: int) -> bool:
    """Whether the ProcessBuilder call whose ( is at opening runs a shell: its own first two arguments, or those of a
    list-building call that is its first argument"""
    arguments = _go_arguments(code, spans, opening)
    if arguments is None:
        return False
    if _jvm_runs_a_shell(arguments):
        return True
    closing, commas = spans[opening]
    listed = _JVM_LIST_CALL.match(masked, opening + 1, commas[0] if commas else closing)
    if listed is None:
        return False
    inner = _go_arguments(code, spans, listed.end() - 1)
    return inner is not None and _jvm_runs_a_shell(inner)


class _GoJvmCalls:
    """The dangerous Go, Java and Kotlin calls of ForbiddenPatternChecker (split out of the class body unchanged)"""

    def _go_calls(self, code: str, masked: str, file_path: str) -> Iterable[Tuple[int, Tuple[int, int], Violation]]:
        """Go: exec.Command / exec.CommandContext of os/exec whose program is a shell followed by -c, /C or /c, and
        the html/template conversions that mark a value as safe (template.HTML and the like) of anything but a single
        string literal. The package names come from the file's own imports: an alias, or the last segment of the
        import path (a dot import makes the names bare, a blank import binds none), so text/template's types of the
        same names are not reported."""
        packages = _go_package_names(code, masked)
        if not packages:
            return
        newlines = newline_offsets(masked)
        spans = _go_bracket_spans(masked)
        for package, path in packages:
            if path == "os/exec":
                calls, check = tuple(_GO_EXEC_CALLS), _go_runs_a_shell
            else:
                calls, check = _GO_TEMPLATE_TYPES, _go_marks_safe
            prefix = r"(?<![\w.])" + (re.escape(package) + r"\s*\.\s*" if package else "")
            pattern = re.compile(prefix + r"(" + "|".join(calls) + r")\s*\(")
            for match in pattern.finditer(masked):
                arguments = _go_arguments(code, spans, match.end() - 1)
                if arguments is None or not check(match.group(1), arguments):
                    continue
                line = line_at(newlines, match.start())
                if path == "os/exec":
                    name, suggestion = f"exec.{match.group(1)} with a shell", _GO_SHELL_SUGGESTION
                else:
                    name, suggestion = f"template.{match.group(1)}", _GO_TEMPLATE_SUGGESTION
                yield line, (0, match.start()), self._violation(name, line, file_path, suggestion)

    def _jvm_calls(self, code: str, masked: str, language: str,
                   file_path: str) -> Iterable[Tuple[int, Tuple[int, int], Violation]]:
        """Java and Kotlin: Runtime.getRuntime().exec(...); a ProcessBuilder whose command (its first two arguments,
        or those of a list built in its first argument) is a shell and its -c, /c or /C flag; readObject() in a file
        that constructs an ObjectInputStream or an XMLDecoder, named by the construction that comes last before it
        (the first one for a read before every construction); and .eval( in a file that uses javax.script (an import
        from it, or a qualified name). The class names are the ones the file can use (_jvm_class_names), so another
        class of the same name, imported or declared in the file, is not reported."""
        from ...jvm_symbols import jvm_symbols
        imports = _jvm_imports(code, masked, language)
        declared = {declared.name for declared in jvm_symbols(code, language, masked).types}
        names = _jvm_class_names(imports, declared)
        newlines = newline_offsets(masked)
        hits: Dict[int, str] = {}
        runtime = re.compile(_jvm_class_pattern("Runtime", names["Runtime"]) + _JVM_RECEIVER
                             + r"getRuntime\s*\(\s*\)" + _JVM_RECEIVER + r"exec\s*\(")
        for match in runtime.finditer(masked):
            hits.setdefault(match.start(), "Runtime.exec")
        spans = _go_bracket_spans(masked)
        # The arguments are sliced at the masked text's offsets, so from the text the masking lexed: the source as
        # the language translates it before lexing (masking_translation; Java's Unicode escapes, repair line R-F)
        sliced = readers_text(code, language)
        builder = re.compile(_jvm_class_pattern("ProcessBuilder", names["ProcessBuilder"]) + r"\s*\(")
        for match in builder.finditer(masked):
            if _jvm_shell_command(sliced, masked, spans, match.end() - 1):
                hits.setdefault(match.start(), "ProcessBuilder with a shell")
        constructions = sorted(
            (match.start(), f"{simple}.readObject") for simple in ("ObjectInputStream", "XMLDecoder")
            for match in re.finditer(_jvm_class_pattern(simple, names[simple]) + r"\s*\(", masked))
        if constructions:
            starts = [position for position, _ in constructions]
            for match in _JVM_READ_OBJECT.finditer(masked):
                before = bisect.bisect_right(starts, match.start()) - 1
                hits.setdefault(match.start(), constructions[max(before, 0)][1])
        if (any(name.startswith("javax.script.") for name, _ in imports)
                or _JVM_SCRIPT_PACKAGE.search(masked) is not None):
            for match in _JVM_EVAL.finditer(masked):
                hits.setdefault(match.start(), "ScriptEngine.eval")
        for pos, name in hits.items():
            line = line_at(newlines, pos)
            yield line, (0, pos), self._violation(name, line, file_path, _JVM_SUGGESTIONS[name])

    def _found_go(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                  tree=None) -> Tuple[List[tuple], List[str]]:
        """check for Go: the dangerous calls (when they are switched on) and the masked lines the custom patterns
        read"""
        found: List[tuple] = []
        # Comments and the contents of interpreted, raw and rune literals become spaces, line breaks and columns
        # stay (source_masking.mask_source)
        from ...source_masking import mask_source
        masked = mask_source(code, "go")
        if self.dangerous_calls:
            found.extend(self._go_calls(code, masked, file_path))
        lines = masked.split("\n") if customs else []
        return found, lines

    def _found_jvm(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                   tree=None) -> Tuple[List[tuple], List[str]]:
        """check for Java and Kotlin: the dangerous calls (when they are switched on) and the masked lines the custom
        patterns read"""
        found: List[tuple] = []
        # Comments and the contents of string, text block, raw string, template and character literals become
        # spaces, a lone CR becomes a line break, offsets stay (source_masking.mask_source)
        from ...source_masking import mask_source
        masked = mask_source(code, language)
        if self.dangerous_calls:
            found.extend(self._jvm_calls(code, masked, language, file_path))
        lines = masked.split("\n") if customs else []
        return found, lines
