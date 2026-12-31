"""The package rules of the dependency checker (a mixin of DependencyChecker): the layer and forbidden package an import
names, and the violations of the forbidden package rules."""
import posixpath
import re
from typing import Iterable, List, Optional, Tuple

from ..language_table import PHP_IMPORT_KINDS, FamilyRow, language_family_row
from .base import Violation, ruled


# The kinds of a PHP import path that carry a prefix (function:A\\b, const:A\\B): the table's, which the PHP row's
# package_kind_prefix is built from
_PHP_KINDS = PHP_IMPORT_KINDS
# What a value outside the table takes: each column's default
_DEFAULTS = FamilyRow._field_defaults


class _DependencyPackages:
    """The package rule methods of DependencyChecker: package names, matching entries and their violations"""

    def _first_layer(self, targets: Iterable[str]) -> str:
        """The layer of the first of the files (in path order) that belongs to a layer; unknown when none does"""
        for target in sorted(set(targets)):
            layer = self._get_layer(target)
            if layer != "unknown":
                return layer
        return "unknown"

    def _layers(self, targets: Iterable[str]) -> List[str]:
        """The layers of the files (in path order) that belong to one, each once; ["unknown"] when none does (an R
        directory source is judged by every file it links: decisions Addendum 12 B3)"""
        found = []
        for target in sorted(set(targets)):
            layer = self._get_layer(target)
            if layer != "unknown" and layer not in found:
                found.append(layer)
        return found or ["unknown"]

    # ---------- Forbidden packages ----------

    def _package_violations(self, ctx, file_path, current_layer, layer_packages, imports, language,
                            own_package: str = "", aliases: Optional[List[List[str]]] = None) -> List[Violation]:
        """Violations of forbidden_packages: imports [(line, [import names, most specific first])] that resolve outside
        the project and match an entry of the layer's forbidden_packages or of the top-level one (the layer's entries
        are tried first; one violation per line and entry). own_package is the package a Java or Kotlin file
        declares; aliases the using aliases of a C# file's content ([path, alias])."""
        if not layer_packages and not self.forbidden_packages:
            return []
        violations, seen = [], set()
        # A family whose imports are compared through its own index (the family row's package_names_by_index) has its
        # _import_names_<family>; the others' names are compared as written
        family = language_family_row(language)
        own_index = family is not None and family.package_names_by_index
        for line, raw_names, *scope in imports:
            if own_index:
                pairs, names = getattr(self, f"_import_names_{family.name}")(ctx, file_path, raw_names, scope, language,
                                                                             aliases)
                if not names:
                    continue
            else:
                # (as written, as compared), most specific first; a Swift import is shown as compared (testable: and
                # exported: dropped, a declaration import's kind kept), and so is an R reference (its package name)
                pairs = [(name if language in ("swift", "r") else raw, name)
                         for raw, name in ((r, self._package_name(r, language)) for r in raw_names) if name]
                names = [name for _, name in pairs]
                if language == "swift" and scope:
                    external = scope[0]  # decided by the caller from the file's content (_check_swift)
                else:
                    external = bool(names) and self._is_external(ctx, file_path, names, language, own_package, aliases)
                if not names or not external:
                    continue
            self._add_violation(file_path, line, current_layer, layer_packages, names, pairs, language, seen, violations)
        return violations

    def _import_names_rust(self, ctx, file_path, raw_names, scope, language, aliases) -> Tuple[list, list]:
        """The (as written, as compared) pairs and the compared names of a Rust path, none when it names no external
        path (part of _package_violations): a Rust path is compared as the external path it names (through the uses
        that bind its first segment and the extern prelude of its crate: tokio::fs for tk::fs), shown as written"""
        external = ctx.resolution.rust_crates.external_path(raw_names[0], file_path,
                                                            scope[0] if scope else None)
        name = self._package_name(external, language) if external is not None else None
        pairs, names = ([(raw_names[0], name)], [name]) if name else ([], [])
        return pairs, names

    def _import_names_cpp(self, ctx, file_path, raw_names, scope, language, aliases) -> Tuple[list, list]:
        """The (as shown, as compared) pairs and the compared names of a C++ include, none when it is not external (part
        of _package_violations): a C++ include is compared by its first component or bare header name and shown as the
        caller gives it (the check: as written in the file; forbidden_package: as given, follow-up item 27), else as
        written (a recorded local:x or system:x as "x" or <x>); it is external when it resolves to no scanned file or to
        a vendored one (decided by the caller from the file's content, else by the index)"""
        name = self._cpp_package_name(raw_names[0])
        external = scope[0] if scope else self._is_external_cpp(ctx, file_path, raw_names)
        if not name or not external:
            return [], []
        return self._cpp_names(raw_names, scope, name)

    def _import_names_csharp(self, ctx, file_path, raw_names, scope, language, aliases) -> Tuple[list, list]:
        """The (as shown, as compared) pair and the compared name of a C# using, none when it is not external (part of
        _package_violations): a C# using is compared, and shown, in its resolved form (a using inside a namespace block
        tried from the enclosing namespaces outward, csharp_projects.CsharpProjectIndex.resolve_using)"""
        index = ctx.resolution.csharp_projects
        held = scope[0] if scope else ""
        resolved = index.resolve_using(raw_names[0], file_path, held, aliases)
        name = self._package_name(resolved, language)
        if not name or not index.is_external(raw_names[0], file_path, aliases, held):
            return [], []
        return [(resolved, name)], [name]

    @staticmethod
    def _cpp_names(raw_names, scope, name) -> Tuple[list, list]:
        """The (as shown, as compared) pairs and the compared names of an external C++ include (part of
        _package_violations)"""
        from ..cpp_projects import LOCAL, SYSTEM, include_text
        text = str(raw_names[0]).strip()
        prefix, separator, _ = text.partition(":")
        written = include_text(text) if (separator and prefix in (LOCAL, SYSTEM)) or text[:1] in ('"', "<") \
            else text
        pairs, names = [(scope[1] if len(scope) > 1 else written, name)], [name]
        return pairs, names

    def _add_violation(self, file_path, line, current_layer, layer_packages, names, pairs, language, seen: set,
                       violations: List[Violation]) -> None:
        """Append to violations the violation of the first entry the import matches, once per line and entry (part of
        _package_violations)"""
        for entries, layer in ((layer_packages, current_layer), (self.forbidden_packages, None)):
            entry = self._matching_entry(entries, names[0], language)
            if entry is None:
                continue
            if (line, entry) not in seen:
                seen.add((line, entry))
                shown = next(raw for raw, name in reversed(pairs) if self._matches(entry, name, language))
                violations.append(self._package_violation(file_path, line, layer, entry, shown, language))
            break

    def _package_violation(self, file_path, line, layer, entry, shown, language) -> Violation:
        if layer is None:
            message = f"no file may import the package '{entry}' (imported as '{shown}')"
            suggestion = f"remove the import of '{entry}' or replace it with a package the rules allow"
        else:
            message = f"layer '{layer}' must not import the package '{entry}' (imported as '{shown}')"
            targets = self._layers_for_package(layer, entry, language)
            if len(targets) == 1:
                suggestion = f"move the code that uses '{entry}' into the '{targets[0]}' layer"
            elif targets:
                from ..visible import shown_value  # class E: a value as written, one escape where printed
                suggestion = (f"move the code that uses '{entry}' out of the '{layer}' layer, into one of the layers "
                              f"that may use it: {', '.join(shown_value(t) for t in targets)}")
            else:
                suggestion = f"move the code that uses '{entry}' out of the '{layer}' layer, behind an interface"
        rule = ("forbidden_packages[]", entry) if layer is None else ("layers[].forbidden_packages[]", layer, entry)
        return ruled(Violation(type="dependency", severity="error", line=line, file=file_path, message=message,
                               suggestion=suggestion), *rule)

    def _layers_for_package(self, current_layer: str, entry: str, language: str) -> List[str]:
        """The layers, other than the current one, that may import the package, in configuration order; empty when
        none may (also when the top-level forbidden_packages forbids it)"""
        if self._matching_entry(self.forbidden_packages, entry, language) is not None:
            return []
        return [item["name"] for item in self.layers if item["name"] != current_layer
                and self._matching_entry(item.get("forbidden_packages") or [], entry, language) is None]

    def _cpp_package_name(self, include: str) -> Optional[str]:
        """The name a C++ include is compared by (_package_name), its path normalized first: the ./ and ../ segments
        are followed and leading .. components dropped, so "./sqlite3.h" is compared as sqlite3 and
        "../third_party/zlib/zlib.h" as third_party, as their plain forms are (behaviour-B round 1, finding 4)"""
        from ..cpp_projects import parse_include
        kind, path = parse_include(include)
        if all(part not in (".", "..") for part in path.split("/")):
            return self._package_name(include, "cpp")
        parts = posixpath.normpath(path).split("/")
        while parts and parts[0] in (".", ".."):
            parts.pop(0)
        return self._package_name(f"{kind}:{'/'.join(parts)}", "cpp") if parts else None

    @classmethod
    def _package_name(cls, name: str, language: str) -> Optional[str]:
        """The import name compared with forbidden_packages entries; None for a relative or absolute import (and, in
        JS/TS, for a URL or a #subpath import). A JS/TS node: builtin is compared without the prefix, a Rust path
        without a leading ::, a PHP name without a leading \\ (a function: or const: import keeps its kind, which
        _matches leaves out), a C# using without global: (static: kept, which _matches leaves out), a Swift import
        without testable: or exported: (a declaration import's kind kept, which _matches leaves out), an R reference
        by its package name (package:<pkg> and package:<pkg>::<member> both as pkg; a source: reference is none).
        The rule is the one the family row names (package_name_rule), _package_name_<rule>; a value outside the table
        takes the column's default, JS/TS's specifier rule."""
        family = language_family_row(language)
        rule = _DEFAULTS["package_name_rule"] if family is None else family.package_name_rule
        return getattr(cls, f"_package_name_{rule}")(name)

    @staticmethod
    def _package_name_r(name: str) -> Optional[str]:
        """An R reference by its package name (part of _package_name)"""
        kind, _, rest = name.partition(":")
        return (rest.split("::", 1)[0] or None) if kind == "package" else None

    @staticmethod
    def _package_name_rust(name: str) -> Optional[str]:
        """A Rust path without a leading :: (part of _package_name)"""
        return (name[2:] if name.startswith("::") else name) or None

    @staticmethod
    def _package_name_csharp(name: str) -> Optional[str]:
        """A C# using (part of _package_name): a global using is compared as the using it is (global: dropped);
        static: stays for the message and _matches compares its path"""
        name = name[len("global:"):] if name.startswith("global:") else name
        return name or None

    @staticmethod
    def _package_name_cpp(name: str) -> Optional[str]:
        """A C++ include (part of _package_name): the first / component of the include's path, or a bare header's name
        without extension"""
        from ..cpp_projects import parse_include
        path = parse_include(name)[1].strip("/")
        first = path.split("/", 1)[0]
        if "/" not in path:
            first = first.rsplit(".", 1)[0] if "." in first[1:] else first
        return first or None

    @staticmethod
    def _package_name_swift(name: str) -> Optional[str]:
        """A Swift import (part of _package_name): @testable and @_exported import the module itself (testable: and
        exported: dropped); a declaration import keeps its kind (struct:Foundation.Date) for the message, and _matches
        compares its path"""
        for prefix in ("testable:", "exported:"):
            if name.startswith(prefix):
                name = name[len(prefix):]
        return name or None

    @staticmethod
    def _package_name_php(name: str) -> Optional[str]:
        """A PHP name without a leading \\; a function: or const: import keeps its kind, which _matches leaves out (part
        of _package_name)"""
        if not name or name.startswith("."):
            return None
        kind, _, rest = name.partition(":")
        if rest and kind in _PHP_KINDS:
            return f"{kind}:{rest.lstrip(chr(92))}" if rest.lstrip(chr(92)) else None
        return name.lstrip("\\") or None

    @staticmethod
    def _package_name_as_written(name: str) -> Optional[str]:
        """An import name as written (a Python module path, a Go import path); none when relative (part of
        _package_name)"""
        if not name or name.startswith("."):
            return None
        return name

    @staticmethod
    def _package_name_js_specifier(name: str) -> Optional[str]:
        """A JS/TS specifier: a node: builtin without the prefix; none when relative or absolute, a URL or a #subpath
        import (part of _package_name: the rule of JS/TS, of Java and Kotlin, and of a value outside the table)"""
        if not name or name.startswith("."):
            return None
        if name.startswith("node:"):
            name = name[len("node:"):]
        if not name or name.startswith(("/", ".", "#")) or ":" in name:
            return None
        return name

    @staticmethod
    def _matches(entry: str, name: str, language: str) -> bool:
        """Whether an import name lies under an entry, on segment boundaries: "." for Python, Java and Kotlin (a
        wildcard import a.b.* lies under a.b), "::" for Rust, "\\" for PHP (a function: or const: import compared by
        its qualified name), "." for C# (a static: using compared by its path) and Swift (a declaration import compared
        by its path: Foundation matches struct:Foundation.Date, Darwin matches Darwin.C), exactly for C++ (QtCore does
        not match QtWidgets) and for R (stats does not match statsmodels), "/" for the other languages: the separator
        and the kind prefix left out are the family row's package_separator and package_kind_prefix"""
        family = language_family_row(language)
        prefix = _DEFAULTS["package_kind_prefix"] if family is None else family.package_kind_prefix
        dropped = re.match(prefix, name) if prefix is not None else None
        name = name[dropped.end():] if dropped else name
        separator = _DEFAULTS["package_separator"] if family is None else family.package_separator
        return name == entry or (separator is not None and name.startswith(entry + separator))

    def _matching_entry(self, entries: List[str], name: str, language: str) -> Optional[str]:
        """The most specific (longest) entry that matches the import name, on segment boundaries"""
        matching = [entry for entry in entries if self._matches(entry, name, language)]
        return max(matching, key=len) if matching else None
