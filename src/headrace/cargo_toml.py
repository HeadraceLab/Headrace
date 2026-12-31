"""
Cargo.toml reader - the TOML subset Cargo manifests use, read without a TOML library

_TomlReader reads the tables, keys, strings, arrays and inline tables of a manifest (nesting bounded, a line it
cannot read skipped), and parse_manifest takes from it what the crate model needs: the package name and its crate
roots, the target tables, the workspace members and excludes, and the dependency names. Split out of rust_crates,
which re-exports every name; it imports only rust_symbols from the package.
"""
import re
from typing import Dict, List, Optional, Tuple

from .rust_symbols import normalize_crate_name

# Arrays and inline tables nested deeper than this are not read (the line is skipped)
_MAX_NESTING = 32
# The [package] keys that switch off the discovery of a kind of target when false
_DISCOVERY_KEYS = (("autolib", "lib"), ("autobins", "bin"), ("autotests", "test"), ("autoexamples", "example"),
                   ("autobenches", "bench"))
_DEPENDENCY_TABLES = ("dependencies", "dev-dependencies", "dev_dependencies", "build-dependencies",
                      "build_dependencies")


class _TomlError(Exception):
    pass


_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")
_BARE_VALUE = re.compile(r"[^\s,\]}#]+")
_INLINE_SPACE = re.compile(r"[ \t]*")
_SPACE = re.compile(r"(?:[ \t\r\n]|#[^\n]*)*")
# The escapes of a TOML basic string that stand for one character (TOML 1.0, Strings)
_TOML_ESCAPES = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
# A backslash that ends its line in a multi-line basic string (whitespace may stand between them), and the whitespace
# and line breaks it skips
_LINE_ENDING_BACKSLASH = re.compile(r"[ \t]*\r?\n")
_SPACE_AND_BREAKS = re.compile(r"[ \t\r\n]*")


class _TomlReader:
    """Reads the tables of a manifest in one pass: [(header, is an array table, {key path: value})], each value a
    string, a bool, a list of values, a dict {key path: value} (an inline table) or the raw text of any other value.
    A line that cannot be read is skipped from the point of the error to its end."""

    def __init__(self, text: str):
        self.text = text
        self.pos = 0

    def _skip_inline(self) -> None:
        self.pos = _INLINE_SPACE.match(self.text, self.pos).end()

    def _skip_space(self) -> None:
        self.pos = _SPACE.match(self.text, self.pos).end()

    def _skip_line(self) -> None:
        end = self.text.find("\n", self.pos)
        self.pos = len(self.text) if end < 0 else end + 1

    def _peek(self, count: int = 1) -> str:
        return self.text[self.pos:self.pos + count]

    def _key(self) -> Tuple[str, ...]:
        parts = []
        while True:
            self._skip_inline()
            char = self._peek()
            if char in ("\"", "'"):
                parts.append(self._string())
            else:
                found = _BARE_KEY.match(self.text, self.pos)
                if not found:
                    raise _TomlError()
                parts.append(found.group())
                self.pos = found.end()
            self._skip_inline()
            if self._peek() != ".":
                return tuple(parts)
            self.pos += 1

    def _string(self) -> str:
        """The value of the string at pos, as TOML 1.0 reads it (Strings): a basic string (one double quote) and a
        multi-line basic string (three) with their escapes decoded by _escape (and, in the multi-line one, a backslash
        at the end of a line skipping the line break and the whitespace after it), a literal string (one single
        quote, or three) as written; a newline right after the opening of a multi-line string is not part of it, and up to two quotes
        before its closing are. A string that does not close, or an escape TOML does not have, makes the line one
        the reader cannot read (_TomlError). The one decoder of a TOML string's value (design K13, line L7; ledger
        14-18)."""
        text, start = self.text, self.pos
        quote = text[start]
        multi = text.startswith(quote * 3, start)
        index = start + (3 if multi else 1)
        if multi and text.startswith("\n", index):
            index += 1
        elif multi and text.startswith("\r\n", index):
            index += 2
        out: List[str] = []
        while index < len(text):
            char = text[index]
            if char == "\n" and not multi:
                break
            if char == quote and (not multi or text.startswith(quote * 3, index)):
                extra = 0
                while multi and extra < 2 and text.startswith(quote, index + 3 + extra):
                    extra += 1  # the quotes before the closing three belong to the string
                out.append(quote * extra)
                self.pos = index + (3 + extra if multi else 1)
                return "".join(out)
            if char == "\\" and quote == '"':
                index = self._escape(index, multi, out)
                continue
            out.append(char)
            index += 1
        self.pos = index
        raise _TomlError()

    def _escape(self, index: int, multi: bool, out: List[str]) -> int:
        """Decode the escape at text[index] (a backslash in a basic string) into out; the index after it. TOML 1.0's
        escapes: \\b \\t \\n \\f \\r \\" \\\\, \\uXXXX and \\UXXXXXXXX (a Unicode scalar value), and in a multi-line
        basic string a backslash that ends its line (whitespace may follow it there); any other raises _TomlError"""
        text = self.text
        following = text[index + 1:index + 2]
        if following in _TOML_ESCAPES:
            out.append(_TOML_ESCAPES[following])
            return index + 2
        if following in ("u", "U"):
            digits = text[index + 2:index + (6 if following == "u" else 10)]
            if len(digits) == (4 if following == "u" else 8) and all(d in _HEX_DIGITS for d in digits):
                code = int(digits, 16)
                if code <= 0x10FFFF and not 0xD800 <= code <= 0xDFFF:
                    out.append(chr(code))
                    return index + 2 + len(digits)
            raise _TomlError()
        if multi:
            ending = _LINE_ENDING_BACKSLASH.match(text, index + 1)
            if ending is not None:
                return _SPACE_AND_BREAKS.match(text, ending.end()).end()
        raise _TomlError()

    def _value(self, depth: int):
        if depth > _MAX_NESTING:
            raise _TomlError()
        char = self._peek()
        if char in ("\"", "'"):
            return self._string()
        if char == "[":
            self.pos += 1
            items = []
            while True:
                self._skip_space()
                if self._peek() == "]":
                    self.pos += 1
                    return items
                items.append(self._value(depth + 1))
                self._skip_space()
                if self._peek() == ",":
                    self.pos += 1
                elif self._peek() != "]":
                    raise _TomlError()
        if char == "{":
            self.pos += 1
            table: Dict[Tuple[str, ...], object] = {}
            self._skip_inline()
            if self._peek() == "}":
                self.pos += 1
                return table
            while True:
                key = self._key()
                if self._peek() != "=":
                    raise _TomlError()
                self.pos += 1
                self._skip_inline()
                table[key] = self._value(depth + 1)
                self._skip_inline()
                if self._peek() == ",":
                    self.pos += 1
                elif self._peek() == "}":
                    self.pos += 1
                    return table
                else:
                    raise _TomlError()
        found = _BARE_VALUE.match(self.text, self.pos)
        if not found:
            raise _TomlError()
        self.pos = found.end()
        word = found.group()
        return {"true": True, "false": False}.get(word, word)

    def tables(self) -> List[Tuple[Tuple[str, ...], bool, Dict[Tuple[str, ...], object]]]:
        current: Dict[Tuple[str, ...], object] = {}
        found = [((), False, current)]
        text = self.text
        while True:
            self._skip_space()
            if self.pos >= len(text):
                return found
            try:
                if self._peek() == "[":
                    array = self._peek(2) == "[["
                    self.pos += 2 if array else 1
                    header = self._key()
                    closing = "]]" if array else "]"
                    if not text.startswith(closing, self.pos):
                        raise _TomlError()
                    self.pos += len(closing)
                    current = {}
                    found.append((header, array, current))
                else:
                    key = self._key()
                    if self._peek() != "=":
                        raise _TomlError()
                    self.pos += 1
                    self._skip_inline()
                    current[key] = self._value(0)
                self._skip_inline()
                if self._peek() not in ("", "\n", "\r", "#"):
                    raise _TomlError()
            except (_TomlError, IndexError):
                self._skip_line()


def _strings(value) -> List[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _empty_facts() -> Dict:
    """The facts of a manifest that declares nothing (part of parse_manifest)"""
    return {"name": "", "lib_name": "", "lib_path": "", "proc_macro": False, "targets": [], "build": "",
            "undiscovered": [], "workspace": False, "members": [], "exclude": [], "workspace_path_dependencies": {},
            "dependencies": [], "path_dependencies": {}, "inherited_dependencies": []}


def _package_facts(facts: Dict, items: Dict) -> None:
    """The facts of the [package] table: its name, build script and the kinds of target it does not discover (part
    of parse_manifest)"""
    facts["name"] = normalize_crate_name(_text(items.get(("name",))))
    build = items.get(("build",))
    facts["build"] = build if isinstance(build, str) else ""
    facts["undiscovered"] = sorted(kind for key, kind in _DISCOVERY_KEYS if items.get((key,)) is False)


def _lib_facts(facts: Dict, items: Dict) -> None:
    """The facts of the [lib] table: its name, path and whether it is a procedural macro crate (part of
    parse_manifest)"""
    facts["lib_name"] = normalize_crate_name(_text(items.get(("name",))))
    facts["lib_path"] = _text(items.get(("path",)))
    facts["proc_macro"] = items.get(("proc-macro",)) is True or items.get(("proc_macro",)) is True


def _dependency_facts(facts: Dict, dependencies: set, paths: Dict, inherited: set, workspace_paths: Dict) -> None:
    """The dependency facts, sorted, from the names and paths collected (part of parse_manifest)"""
    facts["dependencies"] = sorted(dependencies)
    facts["path_dependencies"] = dict(sorted(paths.items()))
    facts["inherited_dependencies"] = sorted(inherited)
    facts["workspace_path_dependencies"] = dict(sorted(workspace_paths.items()))


def _add_dependency(name: str, fields: Dict, into_paths: Dict, into_names: Optional[set], inherited: set) -> None:
    """Record one dependency: its name (- read as _) in into_names, its path in into_paths, and its name in inherited
    when it has workspace = true and into_names is given (part of parse_manifest)"""
    name = normalize_crate_name(name)
    if into_names is not None:
        into_names.add(name)
    path = fields.get(("path",))
    if isinstance(path, str) and path:
        into_paths[name] = path
    if fields.get(("workspace",)) is True and into_names is not None:
        inherited.add(name)


def _dependency_table(header: Tuple[str, ...]) -> Optional[Tuple[str, ...]]:
    """The rest of a header after a dependency table name ([dependencies] -> (), [dependencies.x] -> (x,)), or
    None when it names no dependency table"""
    if header[:1] == ("workspace",) and header[1:2] == ("dependencies",):
        return None
    if header and header[0] in _DEPENDENCY_TABLES:
        return header[1:]
    if len(header) >= 3 and header[0] == "target" and header[2] in _DEPENDENCY_TABLES:
        return header[3:]
    return None


def _keyed(items: Dict) -> Dict[str, Dict]:
    """{dependency name: its fields} from the keys of a dependency table (name = value, name.field = value)"""
    by_name: Dict[str, Dict] = {}
    for key, value in items.items():
        fields = by_name.setdefault(key[0], {})
        if len(key) > 1:
            fields[key[1:]] = value
        elif isinstance(value, dict):
            fields.update(value)
    return by_name


def parse_manifest(text: str) -> Dict:
    """The facts of a Cargo.toml the crate model uses, as a JSON-ready dict:
    name (the [package] name with - read as _; empty without one), lib_name ([lib] name, - read as _), lib_path
    ([lib] path) and proc_macro ([lib] proc-macro = true: the library is a procedural macro crate), targets ([kind, name, path] for each [[bin]], [[test]], [[example]] and [[bench]], in file order;
    an empty path when it has none), build ([package] build, when it names a file), undiscovered (the sorted kinds of
    target whose discovery [package] switches off: autolib, autobins, autotests, autoexamples, autobenches = false),
    workspace (whether it has a
    [workspace] table), members and exclude (its globs), workspace_path_dependencies ({name: path} of the
    [workspace.dependencies] with a path), dependencies (the sorted names, - read as _, of every dependency table:
    [dependencies], [dev-dependencies], [build-dependencies] and their [target.<cfg>.*] forms), path_dependencies
    ({name: path as written} of those with a path) and inherited_dependencies (the sorted names of those with
    workspace = true)."""
    facts = _empty_facts()
    dependencies, paths, inherited = set(), {}, set()
    workspace_paths = {}

    for header, array, items in _TomlReader(text.lstrip("\ufeff")).tables():
        if header == ("package",) and not array:
            _package_facts(facts, items)
        elif header == ("lib",) and not array:
            _lib_facts(facts, items)
        elif array and len(header) == 1 and header[0] in ("bin", "test", "example", "bench"):
            facts["targets"].append([header[0], _text(items.get(("name",))), _text(items.get(("path",)))])
        elif header == ("workspace",) and not array:
            facts["workspace"] = True
            facts["members"] = _strings(items.get(("members",)))
            facts["exclude"] = _strings(items.get(("exclude",)))
        elif header == ("workspace", "dependencies"):
            for name, fields in _keyed(items).items():
                _add_dependency(name, fields, workspace_paths, None, inherited)
        elif header[:2] == ("workspace", "dependencies") and len(header) == 3:
            _add_dependency(header[2], {key: value for key, value in items.items()}, workspace_paths, None,
                            inherited)
        else:
            rest = _dependency_table(header) if not array else None
            if rest is None:
                continue
            if not rest:
                for name, fields in _keyed(items).items():
                    _add_dependency(name, fields, paths, dependencies, inherited)
            elif len(rest) == 1:
                _add_dependency(rest[0], dict(items), paths, dependencies, inherited)
    _dependency_facts(facts, dependencies, paths, inherited, workspace_paths)
    return facts
