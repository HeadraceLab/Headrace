"""The dangerous C# calls of the forbidden-pattern checker (checkers/patterns.py), found on the masked source with the
names each file's usings bind (global usings of its project included): process starts with a shell, dynamic code,
unsafe deserializers and formatters, raw SQL, and the mixin with _csharp_calls and _csharp_project_usings. Split out
of checkers/patterns.py unchanged; checkers/patterns re-exports every name."""

import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..base import Violation, line_at, newline_offsets
from .common import _PHP_EVAL_SUGGESTION, _blank_spans, _go_arguments, _go_bracket_spans
from .csharp_values import (  # noqa: F401  (re-exported: moved to csharp_values)
    _csharp_concatenated, _csharp_holes, _csharp_leading_flag, _CSHARP_LEADING_TEXT,
    _CSHARP_NAMED_ARGUMENT, _CSHARP_PLAIN_STRING, _CSHARP_PLUS, _csharp_program_and_arguments, _csharp_runs_a_shell,
    _CSHARP_SHELL_FLAGS, _CSHARP_SHELL_PARAMETERS, _CSHARP_SHELLS, _csharp_value_end, _CSHARP_VALUE_LIMIT,
    _CSHARP_VALUE_STOP)


# Built-in C# calls, found on the masked source (source_masking.mask_source) with the names each file's usings bind
# (see _CsharpNames): the classes by simple name -> the namespaces that declare them
_CSHARP_CLASSES = {
    "Process": ("System.Diagnostics",), "ProcessStartInfo": ("System.Diagnostics",),
    "BinaryFormatter": ("System.Runtime.Serialization.Formatters.Binary",),
    "Assembly": ("System.Reflection",),
    "CSharpScript": ("Microsoft.CodeAnalysis.CSharp.Scripting",),
    "SqlCommand": ("System.Data.SqlClient", "Microsoft.Data.SqlClient"),
}
_CSHARP_SHELL = "Process.Start with a shell"
_CSHARP_FORMATTER = "BinaryFormatter.Deserialize"
_CSHARP_SQL = "SqlCommand with concatenated text"
_CSHARP_SUGGESTIONS = {
    _CSHARP_SHELL: ("pass the program and its arguments without a shell, through ProcessStartInfo.ArgumentList, and "
                    "validate every argument"),
    _CSHARP_FORMATTER: "use System.Text.Json or another format without type information",
    "Assembly": "load only assemblies from a fixed, verified location",
    "CSharpScript": _PHP_EVAL_SUGGESTION,
    _CSHARP_SQL: "use parameters",
}
# The static methods reported on Assembly and CSharpScript
_CSHARP_STATIC_CALLS = {"Assembly": ("Load", "LoadFrom", "LoadFile", "UnsafeLoadFrom", "LoadWithPartialName"),
                        "CSharpScript": ("EvaluateAsync", "RunAsync", "Create")}
# The namespaces whose usings make a CommandText assignment a SQL command's (besides a SqlCommand construction)
_CSHARP_SQL_NAMESPACES = frozenset({"System.Data.SqlClient", "Microsoft.Data.SqlClient", "System.Data.Common"})
# Type arguments of a generic method call (one level of nesting: Create<Dictionary<string, int>>), bounded
_CSHARP_TYPE_ARGUMENTS = r"(?:<[^<>();{}]{0,200}(?:<[^<>();{}]{0,200}>[^<>();{}]{0,200}){0,8}>)?"
_CSHARP_TYPE_ARGUMENTS_PATTERN = r"(?:\s*" + _CSHARP_TYPE_ARGUMENTS[3:]
_CSHARP_NOT_AFTER = r"(?<![\w@.:])"
_CSHARP_DESERIALIZE = re.compile(r"\.\s*Deserialize\s*\(")
# A declaration of a name with its type (on the masked source): a local, a field, a parameter, a property, a pattern
# variable: Type name followed by = ; , ) { or =>; the type qualified (bounded) and with type arguments, ? and []
_CSHARP_DECLARATION = re.compile(
    r"(?<![\w@.:])(@?[^\W\d]\w*(?:\s*(?:\.|::)\s*@?[^\W\d]\w*){0,16})" + _CSHARP_TYPE_ARGUMENTS_PATTERN
    + r"(?:\s*\?)?(?:\s*\[[\s,]{0,32}\]){0,8}\s+@?([^\W\d]\w*)\s*(=>|=(?!=)|[;,){])")
# The class a var declaration constructs (var f = new Name(...))
_CSHARP_NEW_TYPE = re.compile(r"\s*new\s+(@?[^\W\d]\w*(?:\s*(?:\.|::)\s*@?[^\W\d]\w*){0,16})")
# Words that may stand where a declaration's type stands but declare nothing (return x;, else x = 1;, case X:)
_CSHARP_NOT_A_TYPE = frozenset({
    "return", "new", "await", "throw", "else", "case", "in", "out", "ref", "is", "as", "yield", "goto", "using",
    "namespace", "class", "struct", "interface", "enum", "record", "delegate", "event", "not", "and", "or", "when",
    "select", "where", "from", "let", "orderby", "group", "by", "into", "join", "on", "equals", "default", "static",
    "const", "readonly", "public", "private", "protected", "internal", "sealed", "abstract", "virtual", "override",
    "extern", "unsafe", "volatile", "async", "partial", "params", "this", "base", "checked", "unchecked", "lock",
    "fixed", "stackalloc", "sizeof", "typeof", "nameof", "implicit", "explicit", "operator", "with", "do", "if",
    "while", "for", "foreach", "switch", "try", "catch", "finally", "break", "continue"})
# The types a .Deserialize( receiver may be declared with and still be a BinaryFormatter
_CSHARP_FORMATTER_TYPES = frozenset({"BinaryFormatter", "IFormatter"})
# CommandText = on a receiver, or as a member of an object initializer ({ or , before it), or CommandText +=; not ==
# or =>
_CSHARP_COMMAND_TEXT = re.compile(r"(?:\.|[{,])\s*CommandText\s*(\+?)=(?![=>])")
_CSHARP_INITIALIZER_MEMBER = re.compile(r"\s*(FileName|Arguments)\s*=(?![=>])\s*(.*)$", re.DOTALL)
# Words that may come right before a call (so the name after them is no declaration)
_CSHARP_BEFORE_A_CALL = frozenset({"return", "await", "throw", "in", "is", "as", "case", "yield", "else", "new",
                                   "when", "and", "or", "not", "out", "ref", "with", "select", "where", "from"})


class _CsharpNames:
    """The names under which a C# file can use each class of _CSHARP_CLASSES (the JVM model): the qualified name
    (with global:: or not) anywhere; an alias of the class (using X = A.B.C;); an alias of its namespace followed by
    . or :: and the class name; the simple name where a using of its namespace (global or not) or a namespace the
    file is declared in (or one below it) binds it, unless the file declares a type of that name or an alias of that
    name names something else. using static of a class binds its methods bare (static_classes). The global usings of
    the file's project (project_usings: the namespaces and the classes of using static) count as the file's own."""

    def __init__(self, code: str, masked: str, project_usings: Tuple[Iterable[str], Iterable[str]] = ((), ())):
        from ...csharp_symbols import csharp_symbols
        symbols = csharp_symbols(code, masked)
        self.namespaces: Set[str] = set(project_usings[0])
        type_aliases: Dict[str, str] = {}
        namespace_aliases: Dict[str, str] = {}
        self.static_classes: Set[str] = set(project_usings[1])
        for using in symbols.usings:
            name = using.name[8:] if using.name.startswith("global::") else using.name
            if using.kind == "namespace":
                self.namespaces.add(name)
            elif using.kind == "static":
                self.static_classes.add(name)
            elif using.kind == "alias" and using.alias:
                type_aliases[using.alias] = name
                namespace_aliases[using.alias] = name
        declared_types = {declared.name for declared in symbols.types}
        enclosing = {namespace.name for namespace in symbols.namespaces}
        enclosing.update(item.namespace for item in symbols.types)
        enclosing.update(item.namespace for item in symbols.functions)
        self.patterns: Dict[str, str] = {}
        for simple, homes in _CSHARP_CLASSES.items():
            alternatives = []
            for home in homes:
                qualified = f"{home}.{simple}"
                alternatives.append(r"(?:global\s*::\s*)?" + r"\s*\.\s*".join(map(re.escape, qualified.split("."))))
                alternatives += [re.escape(alias) for alias, target in type_aliases.items() if target == qualified]
                alternatives += [re.escape(alias) + r"\s*(?:\.|::)\s*" + re.escape(simple)
                                 for alias, target in namespace_aliases.items() if target == home]
            bound = any(home in self.namespaces or any(namespace == home or namespace.startswith(home + ".")
                                                       for namespace in enclosing) for home in homes)
            hidden = simple in declared_types or (simple in type_aliases and type_aliases[simple] not in
                                                  {f"{home}.{simple}" for home in homes})
            if bound and not hidden:
                alternatives.append(re.escape(simple))
            self.patterns[simple] = _CSHARP_NOT_AFTER + "(?:" + "|".join(alternatives) + r")(?![\w@])"

    def static_bound(self, simple: str) -> bool:
        """Whether a using static of the class binds its methods bare"""
        return any(f"{home}.{simple}" in self.static_classes for home in _CSHARP_CLASSES[simple])


def _csharp_global_usings(project_map: Dict) -> Tuple[object, Dict[Optional[str], Tuple[Set[str], Set[str]]]]:
    """The global usings of each C# project of the scan results: project directory (CsharpProjectIndex.project_of;
    None for every file without a project model) -> (namespaces, classes of using static), from the global: entries
    of the C# files' imports (global:A.B, global:static:A.B.C; an alias records its target only and binds nothing
    here) and the projects' global_usings in csharp_projects (A.B, static:A.B.C). Returns the index as well"""
    from ... import csharp_projects
    index = csharp_projects.CsharpProjectIndex(project_map.get("csharp_projects"))
    usings: Dict[Optional[str], Tuple[Set[str], Set[str]]] = {}

    def add(project: Optional[str], value: str) -> None:
        namespaces, statics = usings.setdefault(project, (set(), set()))
        if value.startswith("static:"):
            statics.add(value[7:])
        elif value:
            namespaces.add(value)

    for entry in project_map.get("files") or []:
        if not isinstance(entry, dict) or not str(entry.get("path", "")).endswith(".cs"):
            continue
        imports = entry.get("imports")
        if imports is None:
            imports = (project_map.get("imports") or {}).get(entry.get("path"))
        globals_ = [item[7:] for item in imports or () if isinstance(item, str) and item.startswith("global:")]
        if globals_:
            project = index.project_of(str(entry["path"]))
            for value in globals_:
                add(project, value)
    for directory, project in index.projects.items():
        for value in project.get("global_usings") or ():
            if isinstance(value, str):
                add(directory, value)
    return index, usings


def _csharp_declared_types(masked: str) -> Dict[str, Set[str]]:
    """{name: the types the file declares it with} from every declaration of a local, field, parameter, property or
    pattern variable (one pass); var with new Name(...) gives Name, var with any other initializer the type "var"
    (unknown)"""
    declared: Dict[str, Set[str]] = {}
    for match in _CSHARP_DECLARATION.finditer(masked):
        text = re.sub(r"\s+", "", match.group(1))
        if text.rpartition(".")[2].rpartition(":")[2].lstrip("@") in _CSHARP_NOT_A_TYPE:
            continue
        if text == "var":
            built = _CSHARP_NEW_TYPE.match(masked, match.end()) if match.group(3) == "=" else None
            text = re.sub(r"\s+", "", built.group(1)) if built is not None else "var"
        declared.setdefault(match.group(2), set()).add(text)
    return declared


def _csharp_receiver(masked: str, dot: int) -> Optional[str]:
    """The name right before the . at dot (this._f.Deserialize gives _f); None for any other receiver (a call, an
    index, a cast)"""
    end = dot
    while end > 0 and masked[end - 1].isspace():
        end -= 1
    start = end
    while start > 0 and (masked[start - 1].isalnum() or masked[start - 1] == "_"):
        start -= 1
    name = masked[start:end]
    return name if name and not name[0].isdigit() else None


def _csharp_formatter_type(text: str, names) -> bool:
    """Whether a declared type may hold a BinaryFormatter: BinaryFormatter (by any name the file can use for it),
    IFormatter, or unknown (var)"""
    simple = text.rpartition(".")[2].rpartition(":")[2].lstrip("@")
    return simple in _CSHARP_FORMATTER_TYPES or text == "var" or \
        re.fullmatch(names.patterns["BinaryFormatter"], text) is not None


def _csharp_declares(masked: str, position: int) -> bool:
    """Whether the name at position is declared there (a method declaration: a type, or a word other than a keyword
    that may come before a call, right before it; > ] ? * of a generic, array, nullable or pointer type), not
    called. The whitespace before the name is walked back once: a run of it lies before one name only"""
    end = position
    while end > 0 and masked[end - 1].isspace():
        end -= 1
    if end == 0:
        return False
    before = masked[end - 1]
    if before in ">]?*":
        return True
    if not (before.isalnum() or before == "_"):
        return False
    start = end
    while start > 0 and (masked[start - 1].isalnum() or masked[start - 1] == "_"):
        start -= 1
    return masked[start:end] not in _CSHARP_BEFORE_A_CALL


def _csharp_shell_hits(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]],
                       hits: Dict[int, Tuple[str, str]], calls, constructions, arguments) -> None:
    """Process.Start with a shell (_csharp_calls): each Process.Start call and ProcessStartInfo construction whose
    program and arguments run a shell, added to hits; calls, constructions and arguments are _csharp_calls's"""
    for start, _, opening in calls("Process", ("Start",)):
        if _csharp_runs_a_shell(*_csharp_program_and_arguments(arguments(opening))):
            hits.setdefault(start, (_CSHARP_SHELL, _CSHARP_SHELL))
    for start, bracket in constructions("ProcessStartInfo"):
        program, shell_arguments = _csharp_program_and_arguments(arguments(bracket) if masked[bracket] == "("
                                                                 else [])
        initializer = bracket
        if masked[bracket] == "(" and bracket in spans:
            after = spans[bracket][0] + 1
            while after < len(masked) and masked[after].isspace():
                after += 1
            initializer = after if masked[after:after + 1] == "{" else -1
        if initializer in spans and masked[initializer] == "{":
            for member in _go_arguments(code, spans, initializer) or []:
                assigned = _CSHARP_INITIALIZER_MEMBER.match(member)
                if assigned is None:
                    continue
                if assigned.group(1) == "FileName":
                    program = assigned.group(2).strip()
                else:
                    shell_arguments = assigned.group(2).strip()
        if _csharp_runs_a_shell(program, shell_arguments):
            hits.setdefault(start, (_CSHARP_SHELL, _CSHARP_SHELL))


def _csharp_formatter_hits(masked: str, names: "_CsharpNames", hits: Dict[int, Tuple[str, str]], constructions) -> None:
    """BinaryFormatter (_csharp_calls): each construction, and each .Deserialize( in a file that constructs one unless
    the file declares its receiver with other types only, added to hits; constructions is _csharp_calls's"""
    formatters = constructions("BinaryFormatter")
    for start, _ in formatters:
        hits.setdefault(start, (_CSHARP_FORMATTER, _CSHARP_FORMATTER))
    if formatters:
        reads = list(_CSHARP_DESERIALIZE.finditer(masked))
        declared = _csharp_declared_types(masked) if reads else {}
        for match in reads:
            types = declared.get(_csharp_receiver(masked, match.start()))
            if types and not any(_csharp_formatter_type(text, names) for text in types):
                # A receiver the file declares with another type only (JsonSerializer serializer = ...)
                continue
            hits.setdefault(match.start(), (_CSHARP_FORMATTER, _CSHARP_FORMATTER))


def _csharp_sql_hits(code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], names: "_CsharpNames",
                     hits: Dict[int, Tuple[str, str]], constructions) -> None:
    """SQL text built from values (_csharp_calls): SqlCommand constructions and CommandText assignments whose text is
    built from values, added to hits; constructions is _csharp_calls's"""
    commands = constructions("SqlCommand")
    for start, bracket in commands:
        if masked[bracket] == "(" and bracket in spans:
            closing, commas = spans[bracket]
            if _csharp_concatenated(code, masked, spans, bracket + 1, commas[0] if commas else closing):
                hits.setdefault(start, (_CSHARP_SQL, _CSHARP_SQL))
    if commands or names.namespaces & _CSHARP_SQL_NAMESPACES:
        for match in _CSHARP_COMMAND_TEXT.finditer(masked):
            if _csharp_concatenated(code, masked, spans, match.end(), _csharp_value_end(masked, spans, match.end()),
                                    appended=bool(match.group(1))):
                hits.setdefault(match.start(), (_CSHARP_SQL, _CSHARP_SQL))


class _CsharpUses:
    """Where a C# file uses the classes of _CSHARP_CLASSES: their constructions and static calls on the masked source
    under the names the file binds (_CsharpNames), and the arguments of a call read from code (part of
    _csharp_calls)"""
    __slots__ = ("code", "masked", "spans", "names")

    def __init__(self, code: str, masked: str, spans: Dict[int, Tuple[int, List[int]]], names: "_CsharpNames"):
        self.code, self.masked, self.spans, self.names = code, masked, spans, names

    def constructions(self, simple: str) -> List[Tuple[int, int]]:
        """(start, end) of each construction of the class: new Name followed by ( or {, or Name variable = new
        followed by ( or { (a property with its accessor list, Name P { get; } = new(), too); end is the offset of
        that bracket"""
        pattern = self.names.patterns[simple]
        found = [(m.start(), m.end() - 1) for m in re.finditer(r"(?<![\w@])new\s+" + pattern + r"\s*[({]", self.masked)]
        found += [(m.start(), m.end() - 1) for m in re.finditer(
            pattern + r"\s+@?[^\W\d]\w*\s*(?:\{[^{}]{0,200}\}\s*)?=\s*new\s*[({]", self.masked)]
        return sorted(found)

    def calls(self, simple: str, methods: Iterable[str]):
        """Each static call of the class's methods: (start, method, offset of its opening parenthesis), qualified
        or, under a using static of the class, bare"""
        alternatives = "|".join(methods)
        # (the blanks before the type arguments are read only with them: a run of blanks is not split in two)
        pattern = (self.names.patterns[simple] + r"\s*\.\s*(" + alternatives + r")" + _CSHARP_TYPE_ARGUMENTS_PATTERN
                   + r"\s*\(")
        for match in re.finditer(pattern, self.masked):
            yield match.start(), match.group(1), match.end() - 1
        if self.names.static_bound(simple):
            bare = _CSHARP_NOT_AFTER + r"(" + alternatives + r")" + _CSHARP_TYPE_ARGUMENTS_PATTERN + r"\s*\("
            for match in re.finditer(bare, self.masked):
                if not _csharp_declares(self.masked, match.start()):
                    yield match.start(), match.group(1), match.end() - 1

    def arguments(self, opening: int) -> List[str]:
        return _go_arguments(self.code, self.spans, opening) or []


class _CsharpCalls:
    """The dangerous C# calls of ForbiddenPatternChecker (split out of the class body unchanged)"""

    def _csharp_project_usings(self, project_map: Optional[Dict], file_path: str) -> Tuple[Set[str], Set[str]]:
        """The global usings of the C# file's project in the scan results (_csharp_global_usings, gathered once per
        scan result): (namespaces, classes of using static); none without scan results"""
        if not isinstance(project_map, dict):
            return set(), set()
        files = project_map.get("files") or []
        model = project_map.get("csharp_projects")
        cached = self._csharp_globals
        if cached is None or cached[0] is not files or cached[1] != len(files) or cached[2] is not model:
            cached = self._csharp_globals = (files, len(files), model, _csharp_global_usings(project_map))
        index, usings = cached[3]
        return usings.get(index.project_of(file_path.replace("\\", "/")), (set(), set()))

    def _csharp_calls(self, code: str, masked: str, file_path: str,
                      project_usings: Tuple[Set[str], Set[str]] = (set(), set())
                      ) -> Iterable[Tuple[int, Tuple[int, int], Violation]]:
        """C#: Process.Start(<shell>, <arguments>) and a ProcessStartInfo construction whose program (its first
        argument or the named fileName:, or FileName in its object initializer) is a shell's string literal and whose
        arguments (its second argument or the named arguments:, or Arguments in the initializer) start with the
        shell's flag (Process.Start with a shell); every construction of a BinaryFormatter, and .Deserialize( in a
        file that constructs one (the ObjectInputStream.readObject rule; both named BinaryFormatter.Deserialize),
        unless the file declares its receiver with types other than BinaryFormatter and IFormatter only
        (JsonSerializer serializer = ...; a receiver the file does not declare, or that is no name, stays reported);
        Assembly.Load, LoadFrom, LoadFile, UnsafeLoadFrom and LoadWithPartialName; CSharpScript.EvaluateAsync,
        RunAsync and Create; a SqlCommand constructed with text built from values, CommandText = <text built from
        values> and CommandText += <anything but constant text> (the concatenation CommandText + <value>) in a file
        whose usings bind System.Data.SqlClient, Microsoft.Data.SqlClient or System.Data.Common or that constructs a
        SqlCommand (_csharp_concatenated). The class names are the ones the file can use (_CsharpNames); a using
        static binds the methods bare, where a declaration of a method of that name is no call. The literal texts are
        read from code with its comments blanked (check does that), so a comment between arguments hides nothing.
        Every rule needs a call or a construction, which nameof(...) cannot hold, so nothing inside it counts. A
        construction is new with the class name, or new( after a variable or a property declared with it
        (ProcessStartInfo p = new() { ... }, BinaryFormatter F { get; } = new();). The global usings of the file's
        project (project_usings) count as the file's own."""
        names = _CsharpNames(code, masked, project_usings)
        spans = _go_bracket_spans(masked)
        newlines = newline_offsets(masked)
        hits: Dict[int, Tuple[str, str]] = {}

        uses = _CsharpUses(code, masked, spans, names)
        # Process.Start with a shell (_csharp_shell_hits)
        _csharp_shell_hits(code, masked, spans, hits, uses.calls, uses.constructions, uses.arguments)
        # BinaryFormatter (_csharp_formatter_hits)
        _csharp_formatter_hits(masked, names, hits, uses.constructions)
        # Assembly loads and scripts
        for simple, methods in _CSHARP_STATIC_CALLS.items():
            for start, method, _ in uses.calls(simple, methods):
                hits.setdefault(start, (f"{simple}.{method}", simple))
        # SQL text built from values (_csharp_sql_hits)
        _csharp_sql_hits(code, masked, spans, names, hits, uses.constructions)
        for pos, (name, suggestion) in hits.items():
            line = line_at(newlines, pos)
            yield line, (0, pos), self._violation(name, line, file_path, _CSHARP_SUGGESTIONS[suggestion])

    def _found_csharp(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                      tree=None) -> Tuple[List[tuple], List[str]]:
        """check for C#: the dangerous calls (when they are switched on) and the masked lines the custom patterns
        read"""
        found: List[tuple] = []
        # Comments, the contents of regular, verbatim, raw and interpolated strings (their holes included) and of
        # char literals become spaces, preprocessor directives are blanked after their name, a lone CR becomes a
        # line break, offsets stay (source_masking.mask_source)
        from ...js_masking import normalize_lone_cr
        from ...source_masking import mask_source
        comments: List[Tuple[int, int]] = []
        masked = mask_source(code, "csharp", comments)
        if self.dangerous_calls:
            found.extend(self._csharp_calls(_blank_spans(normalize_lone_cr(code), comments), masked, file_path,
                                            self._csharp_project_usings(project_map, file_path)))
        lines = masked.split("\n") if customs else []
        return found, lines
