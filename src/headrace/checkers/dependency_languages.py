"""The per-language checks of the dependency checker (a mixin of DependencyChecker): the imports of a Python, JS/TS,
Go, Java, Kotlin, Rust, PHP, C#, Swift, C++ or R file and the violations of the layer rules they give (and, for R,
the warnings of the file's manifests)."""
import ast
from typing import Dict, Iterable, List, Tuple

from .base import language_for_path, parse_python, Violation


def swift_import_text(path: str) -> str:
    """A Swift import as it is written, from the form the scan records (M, testable:M, exported:M, struct:M.T):
    import M, @testable import M, @_exported import M, import struct M.T"""
    kind, separator, rest = str(path).partition(":")
    if not separator:
        return f"import {path}"
    if kind == "testable":
        return f"@testable import {rest}"
    if kind == "exported":
        return f"@_exported import {rest}"
    return f"import {kind} {rest}"


class _DependencyLanguages:
    """The per-language checks of DependencyChecker: the imports of a file and their violations"""

    def _check_python(self, file_path: str, code: str, project_map: Dict, tree=None) -> List[Violation]:
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        if not forbidden and not layer_packages and not self.forbidden_packages:
            return []
        if tree is None:
            tree, error = parse_python(code, file_path)
            if error is not None:
                return [error]
        ctx = self._context(project_map, file_path, tree)
        judged = self._as_git_holds(ctx) if forbidden else ctx  # the layers alone; forbidden_packages reads every file
        found, above, packages = [], [], []
        for line, choices, display in self._python_imports(tree):
            if forbidden:
                layer = self._classify_choices(judged, file_path, choices, "python")
                found.append((line, layer, display))
                above += [(line, place.layer, display, self._tail(judged, file_path, choices[0], place))
                          for place in self._places_above(judged, file_path, choices) if place.layer in forbidden]
            packages.append((line, choices))
        # Main's own answers of the whole file first: of two findings of one line and layer the first is kept
        violations = self._violations(file_path, current_layer, forbidden, found + above)
        return violations + self._package_violations(ctx, file_path, current_layer, layer_packages, packages, "python")

    @staticmethod
    def _python_imports(tree) -> Iterable[Tuple[int, List[str], str]]:
        """(line, [preferred module, fallback modules...], the import shown in the message, rebuilt from the imported
        names, without aliases or parentheses). For from pkg import name, pkg.name (a submodule or subpackage) is tried
        first, then pkg."""
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    yield node.lineno, [alias.name], f"import {alias.name}"
            elif isinstance(node, ast.ImportFrom):
                dots = "." * (node.level or 0)
                prefix = dots + (node.module or "")
                names = [alias.name for alias in node.names if alias.name != "*"]
                if not names:
                    yield node.lineno, [prefix], f"from {prefix} import *"
                    continue
                for name in names:
                    primary = f"{prefix}.{name}" if node.module else dots + name
                    yield node.lineno, [primary, prefix], f"from {prefix} import {name}"

    # ---------- JavaScript / TypeScript ----------

    def _check_js(self, file_path: str, code: str, project_map: Dict) -> List[Violation]:
        from ..scanner import extract_js_imports
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        if not forbidden and not layer_packages and not self.forbidden_packages:
            return []
        ctx = self._context(project_map, file_path)
        found, packages = [], []
        for module, line in extract_js_imports(code):
            if forbidden:
                layer = self._classify(ctx, file_path, module, self.language)[0]
                found.append((line, layer, module))
            packages.append((line, [module]))
        violations = self._violations(file_path, current_layer, forbidden, found)
        return violations + self._package_violations(ctx, file_path, current_layer, layer_packages, packages,
                                                     self.language)

    # ---------- Go ----------

    def _check_go(self, file_path: str, code: str, project_map: Dict) -> List[Violation]:
        from ..go_symbols import go_imports
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        if not forbidden and not layer_packages and not self.forbidden_packages:
            return []
        ctx = self._context(project_map, file_path)
        found, packages = [], []
        for imp in go_imports(code):
            if forbidden:
                layer = self._classify(ctx, file_path, imp.path, "go")[0]
                found.append((imp.line, layer, imp.path))
            packages.append((imp.line, [imp.path]))
        violations = self._violations(file_path, current_layer, forbidden, found)
        return violations + self._package_violations(ctx, file_path, current_layer, layer_packages, packages, "go")

    # ---------- Java / Kotlin ----------

    def _check_jvm(self, file_path: str, code: str, project_map: Dict) -> List[Violation]:
        from ..jvm_symbols import jvm_symbols
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        if not forbidden and not layer_packages and not self.forbidden_packages:
            return []
        # The file's own language (a Kotlin file may be checked by the checker of a Java project) and its own package,
        # from its content (the file being written may be the first of its package)
        language = language_for_path(file_path, self.languages) or self.language
        symbols = jvm_symbols(code, language)
        ctx = self._context(project_map, file_path)
        found, packages = [], []
        for imp in symbols.imports:
            if forbidden:
                layer = self._classify(ctx, file_path, imp.name, language)[0]
                found.append((imp.line, layer, imp.name))
            packages.append((imp.line, [imp.name]))
        violations = self._violations(file_path, current_layer, forbidden, found)
        return violations + self._package_violations(ctx, file_path, current_layer, layer_packages, packages, language,
                                                     own_package=symbols.package)

    # ---------- Rust ----------

    def _check_rust(self, file_path: str, code: str, project_map: Dict) -> List[Violation]:
        from ..rust_symbols import rust_symbols
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        if not forbidden and not layer_packages and not self.forbidden_packages:
            return []
        # The use paths from the file's content (the file being written may differ from the scan); mod declarations
        # build the module tree and are no dependencies
        symbols = rust_symbols(code)
        ctx = self._context(project_map, file_path)
        found, packages = [], []
        for imp in symbols.imports:
            # The inline module the path is written in: a use binds its name in its own module only
            scope = "::".join(imp.scope)
            if forbidden:
                layer = self._classify_rust(ctx, file_path, imp.path, scope)[0]
                found.append((imp.line, layer, imp.written))
            packages.append((imp.line, [imp.path], scope))
        violations = self._violations(file_path, current_layer, forbidden, found)
        return violations + self._package_violations(ctx, file_path, current_layer, layer_packages, packages, "rust")

    # ---------- PHP ----------

    def _check_php(self, file_path: str, code: str, project_map: Dict) -> List[Violation]:
        from ..php_symbols import php_symbols
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        if not forbidden and not layer_packages and not self.forbidden_packages:
            return []
        # The use imports and includes from the file's content (the file being written may differ from the scan),
        # each shown as the scan records it (A\B\C, function:A\b, const:A\B, ./x.php)
        symbols = php_symbols(code)
        ctx = self._context(project_map, file_path)
        found, packages = [], []
        for imp in symbols.imports:
            if forbidden:
                layer = self._classify(ctx, file_path, imp.path, "php")[0]
                found.append((imp.line, layer, imp.path))
            packages.append((imp.line, [imp.path]))
        violations = self._violations(file_path, current_layer, forbidden, found)
        return violations + self._package_violations(ctx, file_path, current_layer, layer_packages, packages, "php")

    # ---------- C# ----------

    def _check_csharp(self, file_path: str, code: str, project_map: Dict) -> List[Violation]:
        from ..csharp_projects import file_namespaces, top_level_types, using_aliases, using_scopes
        from ..csharp_symbols import csharp_symbols, reference_lines, referenced_names
        from ..source_masking import mask_source
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        if not forbidden and not layer_packages and not self.forbidden_packages:
            return []
        # The usings, namespaces and referenced names from the file's content (the file being written may differ
        # from the scan), each using shown as the scan records it (A.B, static:A.B.C, global:A.B, an alias by its
        # target)
        masked = mask_source(code, "csharp")
        symbols = csharp_symbols(code, masked)
        usings = [using for using in symbols.usings if using.path]
        aliases = using_aliases(symbols)
        # The namespace each using is written in (none for a using holding global::)
        scopes = dict((number, namespace) for number, namespace in using_scopes(symbols, code, masked))
        ctx = self._context(project_map, file_path)
        index = ctx.resolution.csharp_projects
        found = []
        if forbidden:
            links = index.links(
                file_path, file_namespaces(symbols.namespace, top_level_types(symbols)),
                [using.path for using in usings], referenced_names(code, masked, symbols), aliases,
                [[number, namespace] for number, namespace in scopes.items()])
            for number, using in enumerate(usings):
                # A using inside a namespace block is shown in its resolved form (App.Models for using Models;)
                found.append((using.line, self._first_layer(target for link in links if link.source == using.path
                                                            for target in link.targets),
                              index.resolve_using(using.path, file_path, scopes.get(number, ""), aliases)))
            implicit = [(self._first_layer(link.targets), link) for link in links if not link.source]
            lines = reference_lines(masked, [link.name for layer, link in implicit if layer in forbidden])
            for layer, link in implicit:
                if layer in forbidden and link.name in lines:
                    shown = f"{link.namespace}.{link.name}" if link.namespace else link.name
                    found.append((lines[link.name], layer, shown))
        # Each using with the namespace block it is written in: the own rule and the entries apply to its resolved
        # form, and the content's aliases count, so a file being written is judged as its scan entry would be
        packages = [(using.line, [using.path], scopes.get(number, "")) for number, using in enumerate(usings)]
        violations = self._violations(file_path, current_layer, forbidden, found)
        return violations + self._package_violations(ctx, file_path, current_layer, layer_packages, packages, "csharp",
                                                     aliases=aliases)

    # ---------- Swift ----------

    def _check_swift(self, file_path: str, code: str, project_map: Dict) -> List[Violation]:
        from ..source_masking import mask_source
        from ..swift_symbols import declared_members, member_references, reference_lines, references, swift_symbols
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        if not forbidden and not layer_packages and not self.forbidden_packages:
            return []
        # The imports and referenced names from the file's content (the file being written may differ from the
        # scan), each import as the scan records it (M, testable:M, exported:M, struct:M.T)
        masked = mask_source(code, "swift")
        symbols = swift_symbols(code, masked)
        ctx = self._context(project_map, file_path)
        index = ctx.resolution.swift_packages
        declared = {declared.name for declared in symbols.types if declared.kind != "extension"}
        names, qualified = references(code, masked, declared, symbols=symbols)
        # The bare calls too, through which an import links to the free functions of its module, the names the file
        # declares left out (follow-up item 12)
        calls, functions, implicit = member_references(masked)
        links = index.links(file_path, [item.path for item in symbols.imports], names, qualified or [],
                            declared=declared, calls=calls or (), functions=functions or (), implicit=implicit or (),
                            own=[item[0].rpartition(".")[2] for item in declared_members(symbols) or ()])
        found = []
        if forbidden:
            for item in symbols.imports:
                targets = [target for link in links if link.source == item.path for target in link.targets]
                # An own import that links to no file (used through extensions, enum cases, macros, property wrappers)
                # is judged by the files of the module it names (RR-2)
                found.append((item.line, self._first_layer(targets or index.unlinked_import_files(item.path, file_path)),
                              swift_import_text(item.path)))
            implicit = [(self._first_layer(link.targets), link) for link in links if link.source is None]
            lines = reference_lines(masked, [link.name for layer, link in implicit if layer in forbidden], symbols)
            for layer, link in implicit:
                if layer in forbidden and link.name in lines:
                    module = index.module_name(link.module)
                    found.append((lines[link.name], layer, f"{module}.{link.name}" if module else link.name))
        # Each import with whether it is external for this content (a folder module is own only through what the
        # file references, B-3)
        packages = [(item.line, [item.path], index.is_external(item.path, file_path, links)) for item in symbols.imports]
        violations = self._violations(file_path, current_layer, forbidden, found)
        return violations + self._package_violations(ctx, file_path, current_layer, layer_packages, packages, "swift")

    # ---------- C++ ----------

    def _check_cpp(self, file_path: str, code: str, project_map: Dict) -> List[Violation]:
        from ..cpp_symbols import cpp_symbols
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        if not forbidden and not layer_packages and not self.forbidden_packages:
            return []
        # The includes from the file's content (the file being written may differ from the scan), each as the scan
        # records it (local:x, system:x) and shown as written
        includes = cpp_symbols(code).includes
        ctx = self._context(project_map, file_path)
        index = ctx.resolution.cpp_projects
        found = []
        if forbidden:
            for item in includes:
                found.append((item.line, self._first_layer(index.targets(item.path, file_path)), item.written))
        packages = [(item.line, [item.path], index.is_external(item.path, file_path), item.written)
                    for item in includes]
        violations = self._violations(file_path, current_layer, forbidden, found)
        return violations + self._package_violations(ctx, file_path, current_layer, layer_packages, packages, "cpp")


    # ---------- R ----------

    def _check_r(self, file_path: str, code: str, project_map: Dict) -> List[Violation]:
        from ..r_packages import with_manifests_above
        from ..r_symbols import r_symbols
        current_layer = self._get_layer(file_path)
        forbidden = self._get_forbidden_deps(current_layer, file_path) if current_layer != "unknown" else []
        layer_packages = self._get_forbidden_packages(current_layer) if current_layer != "unknown" else []
        # The source() and package references from the file's content (the file being written may differ from the
        # scan), each in the form the scan records; the manifest warnings run whatever the rules say
        symbols = r_symbols(code, file_path)
        ctx = self._context(project_map, file_path)
        # The manifests above a file the scan has not seen (the first file of a package) join the index
        index = with_manifests_above(ctx.resolution.r_packages, self.project_root, file_path)
        found, packages = [], []
        if forbidden or layer_packages or self.forbidden_packages:
            for line, imp in r_references(symbols):
                if forbidden:
                    found += [(line, layer, imp) for layer in self._layers(index.targets(imp, file_path))]
                packages.append((line, [imp]))
        violations = self._violations(file_path, current_layer, forbidden, found)
        violations += self._package_violations(ctx, file_path, current_layer, layer_packages, packages, "r")
        return violations + r_manifest_warnings(file_path, symbols, index)


def r_references(symbols) -> List[Tuple[int, str]]:
    """(line, reference) of every source and package reference of an R file's symbols, in the forms the scan records
    (scan_entries.r.r_imports), every occurrence kept with its line, sorted by line"""
    from ..r_packages import package_import
    found = []
    for source in symbols.sources:
        text = "source:?" if source.path is None else "source:" + (source.path.rstrip("/") + "/" if source.directory
                                                                   else source.path)
        found.append((source.line, text))
    for package in symbols.packages:
        found.append((package.line, package_import(package)))
    return sorted(found, key=lambda item: item[0])


def r_manifest_warnings(file_path: str, symbols, index) -> List[Violation]:
    """The dependency warnings of an R file's manifests (design section 5), always on: each package the file uses
    (library, require, requireNamespace, loadNamespace, :: and :::) that its sub-project's manifest does not declare
    (RPackageIndex.undeclared: not declared, not implicit for the form of the reference, not the own package, not
    one of the packages the tidyverse installs when the file attaches it or the sub-project declares it), once per
    file at its first reference; a loose or build-ignored file is judged by nothing, and so is a document below its
    sub-project's man/ (RPackageIndex.is_manual_document, decisions Addendum 9). And, in a package's R/
    (RPackageIndex.is_package_code), each package library() or require() attaches, once per file, but the package's
    own name (a package cannot declare itself; decisions Addendum 8 (1))"""
    violations: List[Violation] = []
    undeclared: set = set()
    attached: set = set()
    package_code = index.is_package_code(file_path)
    own = index.own_package(file_path) if package_code else None
    attaches = {package.name for package in symbols.packages if package.form in ("library", "require")}
    manual = index.is_manual_document(file_path)
    for package in symbols.packages:
        name = package.name
        manifest = None if manual else index.undeclared(f"package:{name}", file_path, package.form, attaches)
        if manifest is not None and name not in undeclared:
            undeclared.add(name)
            suggestion = (f"add '{name}' to Imports in DESCRIPTION" if manifest.startswith("DESCRIPTION")
                          else f"add '{name}' to renv.lock (renv::snapshot())")
            violations.append(Violation(
                type="dependency", severity="warning", line=package.line, file=file_path,
                message=f"package '{name}' is used but not declared in {manifest}", suggestion=suggestion))
        if package_code and package.form in ("library", "require") and name not in attached and name != own:
            attached.add(name)
            violations.append(Violation(
                type="dependency", severity="warning", line=package.line, file=file_path,
                message=f"library() in package code attaches '{name}' for the user; declare it in Imports and use "
                        f"{name}::name or importFrom",
                suggestion=f"replace library({name}) with {name}::name calls or importFrom({name}, name) in NAMESPACE"))
    return violations
