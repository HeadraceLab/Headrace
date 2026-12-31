"""The family tables of the duplicate checker (a mixin of DuplicationChecker): the names each file of the scan declares,
by family, that the name checks compare, and the name rules and configuration they share."""
import posixpath
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Set, Tuple, Union

from .base import (JS_FAMILY, is_declaration_file, is_test_path, language_for_path, name_matches,  # noqa: F401
                   normalize_rel_path)
from ..language_checks import languages_running
from ..language_table import GENERATED_OUT_OF_DUPLICATES, family_row
from ..languages import JVM_LANGUAGES, language_family  # noqa: F401  (JS_FAMILY, JVM_LANGUAGES re-exported, as on main)
from .duplication_keys import _cpp_entry_records, _csharp_key, _php_key, _swift_entry_types

# The languages duplicate detection covers (the table's cell of duplicate names)
_NAME_LANGUAGES = languages_running("duplicate names")


class _NameTables(NamedTuple):
    """The tables _DuplicationTables._tables builds, which each family's _<family>_entry adds a file of the scan to:
    the function index, the type index, the packages, and the tables the family checks read (see _tables)"""
    index: Dict[str, Set[str]]
    types: Dict[str, Set[str]]
    packages: Dict[str, Union[str, Tuple[str, str]]]
    jvm_functions: Dict[str, List[Tuple[str, str]]]
    crate_local: Set[Tuple[str, str, str]]
    rust_scopes: Dict[Tuple[str, str, str], Set[Tuple[str, ...]]]
    visible: Set[Tuple[str, str, str]]
    csharp_public: Set[Tuple[str, str]]
    swift_types: Dict[Tuple[str, str], Tuple[FrozenSet[str], Tuple]]
    cpp_gates: Dict[Tuple[str, str], Tuple]


class _DuplicationTables:
    """The family tables of DuplicationChecker and the shared name rules and configuration"""

    @staticmethod
    def supports(language: Optional[str]) -> bool:
        """Whether duplicate detection covers files of this language: Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#,
        Swift, C++ and R"""
        return language in _NAME_LANGUAGES

    def _other_files(self, files: Set[str], current: str) -> Set[str]:
        """The files a name of the checked file is reported against: every other file that declares it; for Go, only
        the files of other directories (the files of one directory are one package, see the class docstring)"""
        if self.language != "go":
            return files - {current}
        directory = posixpath.dirname(current)
        return {path for path in files if path != current and posixpath.dirname(path) != directory}

    def _is_common_function(self, name: str) -> bool:
        return name in self.COMMON_FUNCTION_NAMES or name.startswith("test_")

    @classmethod
    def _content_config(cls, value, section_enabled) -> Dict:
        """duplication.content with its defaults (CONTENT_DEFAULTS): enabled follows duplication.enabled unless the
        block says otherwise; a value of the wrong type (the loader has already warned about it) keeps the default"""
        from ..config_keys import LEVELS  # imported here: the module imports only what its hub imports
        content = value if isinstance(value, dict) else {}
        result = {"enabled": bool(section_enabled), **cls.CONTENT_DEFAULTS}
        for key in ("enabled", "include_tests"):
            if isinstance(content.get(key), bool):
                result[key] = content[key]
        if content.get("severity") in LEVELS:
            result["severity"] = content["severity"]
        for key in ("min_lines", "min_tokens", "max_findings"):
            number = content.get(key)
            if isinstance(number, int) and not isinstance(number, bool) and number > 0:
                result[key] = number
        result["ignore"] = cls._ignore_patterns(content.get("ignore"))
        return result

    @classmethod
    def scan_thresholds(cls, section) -> Optional[Tuple[int, int]]:
        """The (min_lines, min_tokens) the scan hashes function bodies at for the duplication section of a rules
        file (with its defaults), or None when the body check is off (ProjectScanning.content_thresholds)"""
        section = section if isinstance(section, dict) else {}
        content = cls._content_config(section.get("content"), section.get("enabled", True))
        return (content["min_lines"], content["min_tokens"]) if content["enabled"] else None

    @staticmethod
    def _ignore_patterns(value) -> List[str]:
        """duplication.ignore: a string is one pattern; in a list only the strings are kept; any other value is none"""
        if isinstance(value, str):
            return [value]
        if isinstance(value, (list, tuple)):
            return [item for item in value if isinstance(item, str)]
        return []

    def _skip_name(self, name: str) -> bool:
        if self.language == "go":
            # Only exported names (an upper-case first letter) are visible outside their package
            if not name[:1].isupper() or any(name_matches(pattern, name) for pattern in self.ignore):
                return True
            return self.skip_common_names and name in self.GO_COMMON_FUNCTION_NAMES
        if name.startswith("_") or name.startswith("test_"):
            return True
        if any(name_matches(pattern, name) for pattern in self.ignore):
            return True
        return self.skip_common_names and name in self.COMMON_FUNCTION_NAMES

    @staticmethod
    def _python_top_level(tree) -> List[Tuple[str, int]]:
        """Module-level functions of the checked file [(name, line)]: the same walk as top_level_functions in the scan
        results (scanner.module_level_function_nodes, including definitions inside module-level
        if/try/with/for/while/match), so both sides count the same way"""
        from ..scanner import module_level_function_nodes
        return [(node.name, node.lineno) for node in module_level_function_nodes(tree)]

    def _index(self, project_map: Dict) -> Dict[str, Set[str]]:
        """Top-level function name -> set of files that define it (same language family; excluding test files and type
        declaration and stub files, and for Java and Kotlin generated files)"""
        return self._tables(project_map)[0]

    def _type_index(self, project_map: Dict) -> Dict[str, Set[str]]:
        """Java and Kotlin: top-level type name -> set of files that declare it (files[].top_level_types; excluding
        test files and generated files)"""
        return self._tables(project_map)[1]

    def _tables(self, project_map: Dict) -> Tuple[Dict[str, Set[str]], Dict[str, Set[str]],
                                                  Dict[str, Union[str, Tuple[str, str]]]]:
        """(function index, type index, packages) of the scan results, built once per project_map: for Java and
        Kotlin each file's package, for Rust each file's (crate, module); for PHP both indexes are keyed on the fully
        qualified name (_php_key), for C# the type index on the fully qualified name with the arity (_csharp_key),
        and the public ones are kept in _csharp_public"""
        files = project_map.get("files") or []
        source = files if files else project_map.get("functions") or {}
        cached = self._index_cache
        if cached is not None and cached[0] is source and cached[1] == len(source):
            self._jvm_functions = cached[3]
            self._rust_crate_local = cached[4]
            self._rust_scopes = cached[5]
            self._csharp_public = cached[6]
            self._swift_types = cached[7]
            self._cpp_gates = cached[8]
            return cached[2]
        family = language_family(self.language)
        index: Dict[str, Set[str]] = {}
        types: Dict[str, Set[str]] = {}
        packages: Dict[str, Union[str, Tuple[str, str]]] = {}
        jvm_functions: Dict[str, List[Tuple[str, str]]] = {}
        # Rust: (kind, name, path) of the items that stay within their crate (pub(crate), pub(super)); (kind, name,
        # path) -> the inline modules of the file each item of that name sits in
        crate_local: Set[Tuple[str, str, str]] = set()
        rust_scopes: Dict[Tuple[str, str, str], Set[Tuple[str, ...]]] = {}
        visible: Set[Tuple[str, str, str]] = set()
        # C#: (key, path) of each public exported type
        csharp_public: Set[Tuple[str, str]] = set()
        # Swift: (name, path) -> (access levels, #if stacks)
        swift_types: Dict[Tuple[str, str], Tuple[FrozenSet[str], Tuple]] = {}
        # C++: (key, path) -> #if stacks
        cpp_gates: Dict[Tuple[str, str], Tuple] = {}

        if files:
            self._file_tables(project_map, files, family, index, types, packages, jvm_functions, crate_local,
                              rust_scopes, visible, csharp_public, swift_types, cpp_gates)
        else:
            # Only the functions mapping is present (old format): each name knows only one file it belongs to
            for name, info in source.items():
                path = self._usable(info.get("file", ""), family) if isinstance(info, dict) else ""
                if path:
                    index.setdefault(name, set()).add(path)
        # A name of a file stays within its crate only when none of its items of that name is pub
        crate_local -= visible
        self._hold_tables(source, index, types, packages, jvm_functions, crate_local, rust_scopes, csharp_public,
                          swift_types, cpp_gates)
        return index, types, packages

    def _usable(self, path, family: str) -> str:
        """The normalized path when the file takes part in the tables of family, otherwise an empty string (part of
        _tables)"""
        path = normalize_rel_path(path)
        if not path or is_test_path(path) or is_declaration_file(path):
            return ""
        # Only files of the checked file's own family take part (the language a file's extension names, the same
        # rule the scan uses for files[].language); a file of another language or of no known language (for
        # example a .py file for a Go file, or a .rs file in a Go project) is never a source of duplicates. A Go
        # file's top_level_functions hold its package-level functions only, so methods take no part
        if language_family(language_for_path(path, self.language)) != family:
            return ""
        return path

    def _hold_tables(self, source, index, types, packages, jvm_functions, crate_local, rust_scopes, csharp_public,
                     swift_types, cpp_gates) -> None:
        """Keep the tables built from source in the cache and in the attributes the family checks read (part of
        _tables)"""
        # Hold a reference to source itself, so the identity comparison cannot hit a recycled object that reuses the id
        self._index_cache = (source, len(source), (index, types, packages), jvm_functions, crate_local, rust_scopes,
                             csharp_public, swift_types, cpp_gates)
        self._jvm_functions = jvm_functions
        self._rust_crate_local = crate_local
        self._rust_scopes = rust_scopes
        self._csharp_public = csharp_public
        self._swift_types = swift_types
        self._cpp_gates = cpp_gates

    def _file_tables(self, project_map: Dict, files, family: str, index, types, packages, jvm_functions,
                     crate_local, rust_scopes, visible, csharp_public, swift_types, cpp_gates) -> None:
        """Add the entries of files to the tables of _tables, by the family of the checked file (part of _tables): each
        file of a family whose files take part by the names their scan entries export (the family row's
        duplicate_names_exported: C++, Swift, C#, PHP, Rust, JVM) goes to the method named after the family the table
        gives (language_family), _<family>_entry, which keys those names its own way; any other file goes to
        _names_entry, its top-level function names (Python, JS/TS and Go, and a value outside the table)"""
        tables = _NameTables(index, types, packages, jvm_functions, crate_local, rust_scopes, visible, csharp_public,
                             swift_types, cpp_gates)
        row = family_row(family)
        exported = row is not None and row.duplicate_names_exported
        add = getattr(self, f"_{family}_entry") if exported else self._names_entry
        for entry in files:
            if not isinstance(entry, dict):
                continue
            path = self._usable(entry.get("path", ""), family)
            # GENERATED_OUT_OF_DUPLICATES: R, of that subset, never reaches these tables (_check_r compares its names)
            if not path or (family in GENERATED_OUT_OF_DUPLICATES and entry.get("generated")):
                continue
            add(project_map, entry, path, tables)

    @staticmethod
    def _names_entry(project_map: Dict, entry, path: str, tables: "_NameTables") -> None:
        """Add the function names of an entry (top_level_functions, or functions in an earlier format) to the function
        table (part of _tables)"""
        names = entry.get("top_level_functions")
        if names is None:
            names = entry.get("functions", [])
        for name in names or []:
            tables.index.setdefault(name, set()).add(path)

    def _cpp_entry(self, project_map: Dict, entry, path: str, tables: "_NameTables") -> None:
        """Add a C++ entry to the function and type tables (part of _tables)"""
        # What takes part (exported_types: [key, linkage]; exported_functions: [key, parameter count, linkage]), keyed
        # on the qualified key (a function's with /count); an entry without them and a name that duplication.ignore
        # matches (its last :: part, without a template count) take no part. Each key keeps the #if stacks of the
        # file's records (gated_types, gated_functions; () for each record without one)
        _cpp_entry_records(entry, path, tables.types, tables.index, tables.cpp_gates, self._cpp_ignored)

    def _swift_entry(self, project_map: Dict, entry, path: str, tables: "_NameTables") -> None:
        """Add a Swift entry to the type table (part of _tables)"""
        # What takes part (exported_types: [name, access]), keyed on the name; an entry without them, test code (a file
        # of a test module, by the module index), a private or fileprivate type and a name that duplication.ignore
        # matches take no part. Each name keeps the access levels of the file's declarations and their #if stacks
        # (gated_types; () for each declaration without one)
        if self._swift_index(project_map).is_test(path):
            return
        _swift_entry_types(entry, path, tables.types, tables.swift_types, self._swift_ignored)

    def _csharp_entry(self, project_map: Dict, entry, path: str, tables: "_NameTables") -> None:
        """Add a C# entry to the type table (part of _tables)"""
        # Test code (a file of a test project, by the project index) takes no part
        if self._csharp_index(project_map).is_test(path):
            return
        types, csharp_public = tables.types, tables.csharp_public
        # What takes part (exported_types: [CLR name, namespace, visibility]), keyed on the fully qualified name with
        # the arity; an entry without them and a name that duplication.ignore matches take no part. An item without its
        # visibility (the earlier [name, namespace]) counts as public
        for item in entry.get("exported_types") or []:
            if not isinstance(item, (list, tuple)) or len(item) not in (2, 3):
                continue
            name = str(item[0])
            if self._csharp_ignored(name.split("`", 1)[0]):
                continue
            key = _csharp_key(item[1], name)
            types.setdefault(key, set()).add(path)
            if len(item) == 2 or item[2] == "public":
                csharp_public.add((key, path))

    def _php_entry(self, project_map: Dict, entry, path: str, tables: "_NameTables") -> None:
        """Add a PHP entry to the function and type tables (part of _tables)"""
        # A file in the autoload-dev paths takes no part
        if self._php_test_file(project_map, path):
            return
        index, types = tables.index, tables.types
        # What takes part (exported_functions, exported_types: [name, namespace]), keyed on the fully qualified name;
        # an entry without them and a name that duplication.ignore matches take no part
        for field, table in (("exported_functions", index), ("exported_types", types)):
            for item in entry.get(field) or []:
                if isinstance(item, (list, tuple)) and len(item) == 2 and not self._php_ignored(item[0]):
                    table.setdefault(_php_key(item[1], item[0]), set()).add(path)

    @staticmethod
    def _rust_entry(project_map: Dict, entry, path: str, tables: "_NameTables") -> None:
        """Add a Rust entry to the function and type tables and record its crate and module (part of _tables)"""
        index, types, packages = tables.index, tables.types, tables.packages
        crate_local, visible, rust_scopes = tables.crate_local, tables.visible, tables.rust_scopes
        # What takes part (exported_functions, exported_types, each [name, its inline modules, its visibility class]);
        # an entry without them takes no part; the names other crates cannot name (class crate), and the inline modules
        # each name sits in
        for kind, table, key in (("function", index, "exported_functions"),
                                 ("class", types, "exported_types")):
            for item in entry.get(key) or []:
                item = item if isinstance(item, (list, tuple)) else [item]
                if not item:
                    continue
                name = str(item[0])
                table.setdefault(name, set()).add(path)
                if len(item) > 2 and item[2] != "pub":
                    crate_local.add((kind, name, path))
                else:
                    visible.add((kind, name, path))
                rust_scopes.setdefault((kind, name, path), set()).add(
                    tuple(str(item[1]).split("::")) if len(item) > 1 and item[1] else ())
        packages[path] = (str(entry.get("crate") or ""), str(entry.get("module") or ""))

    @staticmethod
    def _jvm_entry(project_map: Dict, entry, path: str, tables: "_NameTables") -> None:
        """Add a Java or Kotlin entry to the function and type tables and record its package (part of _tables)"""
        index, types, packages, jvm_functions = tables.index, tables.types, tables.packages, tables.jvm_functions
        # What takes part (exported_types, exported_functions); an entry of an earlier format, without them, through
        # its top-level names
        exported = entry.get("exported_functions")
        if exported is None:
            exported = [[name, ""] for name in entry.get("top_level_functions") or []]
        for item in exported:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                index.setdefault(str(item[0]), set()).add(path)
                jvm_functions.setdefault(str(item[0]), []).append((path, str(item[1] or "")))
        packages[path] = str(entry.get("package") or "")
        exported_types = entry.get("exported_types")
        for name in (entry.get("top_level_types") or [] if exported_types is None else exported_types):
            types.setdefault(name, set()).add(path)
