import ast
import os
import posixpath
import re
from typing import Dict, List, Optional
from .base import (
    JS_CLASS_DECL,
    JS_CONST_DECL,
    JS_FAMILY,
    Violation,
    js_declarations,
    is_test_path,  # noqa: F401  (kept from before the split)
    js_function_names,
    name_matches,
    normalize_rel_path,
    parse_python,
    windows_file_name,
)
from ..language_table import FAMILY_ROW, OWN, ROWS as LANGUAGE_ROWS, language_row, read_by_ast
from ..project_paths import join_written
from ..repository_files import FILE_KINDS, as_text_mode, read_repository_file
from .naming_languages import (  # noqa: F401  (re-exported: moved to naming_languages)
    CPP_FRAMEWORK_NAMES, NamingStyle, STYLE_CHECKS, STYLE_SEPARATOR, _GO_TEST_PREFIXES, _JVM_FIXED_FIELD_NAMES,
    _JVM_FUNCTION_NAME_SUPPRESSIONS, _RUST_CLASS_LINT, _RUST_CONSTANT_LINT, _RUST_FUNCTION_LINT, _RUST_NO_MANGLE,
    _SWIFT_EXEMPT_PREFIXES, _chars_ok, _is_camel,
    _is_k_pascal, _is_kebab, _is_mixed_caps, _is_pascal, _is_snake, _is_upper_snake, render_style, style_members,
    symbols_namespace_line)
from .naming_languages import _NamingLanguages, style_keyed
from .naming_r import _NamingR
from .naming_overrides import override_methods, override_patterns


# Method names fixed by frameworks (ast/docutils visitors, http.server, unittest/Django test hooks)
_HOOK_PREFIXES = ("visit_", "depart_", "setUp", "tearDown")
_HOOK_NAMES = frozenset({"asyncSetUp", "asyncTearDown", "setUpTestData"})
_HTTP_HANDLER = re.compile(r"do_[A-Z][A-Z0-9_]*")
# Method names the standard library fixes in camelCase for subclasses to override (logging, unittest, xml.sax): not
# checked for a method (a function defined directly in a class body), checked for any other function
_OVERRIDE_METHOD_NAMES = frozenset({
    "handleError", "createLock", "formatTime", "formatException", "formatStack", "formatMessage", "usesTime",
    "shouldRollover", "doRollover",
    "runTest", "shortDescription", "countTestCases", "defaultTestResult",
    "startDocument", "endDocument", "startElement", "endElement", "startElementNS", "endElementNS",
    "ignorableWhitespace", "processingInstruction", "skippedEntity", "setDocumentLocator", "startPrefixMapping",
    "endPrefixMapping", "fatalError",
})
_EXEMPT_FILE_STEMS = frozenset({"__init__", "__main__", "conftest", "setup"})
# The stems a family's languages fix are the family row's exempt_file_stems (the table of languages)
# The directories whose .rs files directly below them are crate roots of cargo targets, which take their target
# names (hyphens allowed) from the file names
_RUST_TARGET_DIRS = ("tests", "examples", "benches")
# The target paths of the Cargo.toml manifests already read: absolute path -> (mtime_ns, size, package-relative paths)
_RUST_MANIFEST_TARGETS: Dict[str, tuple] = {}
_RUST_MANIFEST_TARGETS_LIMIT = 1024


def _is_dunder(name: str) -> bool:
    return len(name) > 4 and name.startswith("__") and name.endswith("__")


def _is_final(annotation) -> bool:
    target = annotation.value if isinstance(annotation, ast.Subscript) else annotation
    return (isinstance(target, ast.Name) and target.id == "Final") or \
        (isinstance(target, ast.Attribute) and target.attr == "Final")


def _is_literal(node) -> bool:
    """Numbers, strings, bytes, booleans, and tuples and frozensets made of literals (None does not count as a
    constant)"""
    if isinstance(node, ast.Constant):
        return node.value is not None and node.value is not Ellipsis
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return isinstance(node.operand, ast.Constant) and isinstance(node.operand.value, (int, float, complex)) \
            and not isinstance(node.operand.value, bool)
    if isinstance(node, ast.Tuple):
        return all(_is_literal(e) for e in node.elts)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "frozenset" \
            and not node.keywords and len(node.args) <= 1:
        if not node.args:
            return True
        arg = node.args[0]
        return isinstance(arg, (ast.Set, ast.List, ast.Tuple)) and all(_is_literal(e) for e in arg.elts)
    return False


def _assigned_names(target) -> List[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        return [n for elt in target.elts for n in _assigned_names(elt)]
    if isinstance(target, ast.Starred):
        return _assigned_names(target.value)
    return []


class NamingChecker(_NamingLanguages, _NamingR):
    """Naming convention checker"""
    
    # The naming defaults of each language (the table of languages, row.naming; a dict of its own per language)
    LANGUAGE_DEFAULTS = {row.name: dict(row.naming) for row in LANGUAGE_ROWS}
    
    SKIP_NAMING = {"setUp", "tearDown", "setUpClass", "tearDownClass", "setUpModule", "tearDownModule", "setup_method", "teardown_method", "setup_class", "teardown_class", "setup_function", "teardown_function"}
    
    @classmethod
    def has_rules(cls, language: str) -> bool:
        """Whether names are checked for this language (Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++ and
        R)"""
        return language in cls.LANGUAGE_DEFAULTS
    
    @classmethod
    def default_naming(cls, language: str) -> Dict:
        """The language's default naming rules (entries whose value is None are not checked and are left out of the
        result); empty for a language without naming rules"""
        defaults = cls.LANGUAGE_DEFAULTS.get(language, {})
        return {k: v for k, v in defaults.items() if v}
    
    def __init__(self, config: Dict, language: str = "python", project_root=None):
        self.language = language
        # The project root, from which a Rust file's crate root is read for its crate-level #![allow(...)]
        self.project_root = project_root
        # R: (the files list of the scan results, its length, its naming_r._RProjectFacts), see _r_s3_facts
        self._r_facts = None
        defaults = self.LANGUAGE_DEFAULTS.get(language, {})
        self.config = {**defaults, **(config or {})}
        ignore = self.config.get("ignore") or []
        self.ignore = [ignore] if isinstance(ignore, str) else [str(p) for p in ignore]
        # Python only: the base classes whose subclasses' methods take their names from the base (override_bases)
        self.override_bases = override_patterns(self.config.get("override_bases"))
        self.file_pattern = self._compile_pattern(self.config.get("files"))
        self.class_pattern = self._compile_pattern(self.config.get("classes", "PascalCase"))
        function_style = self.config.get("functions", "snake_case")
        # JS/TS: a camelCase function rule also accepts PascalCase (React components)
        also = ("PascalCase",) if language in JS_FAMILY and function_style == "camelCase" else ()
        self.function_pattern = NamingStyle(function_style, also)
        self.constant_pattern = self._compile_pattern(self.config.get("constants", "UPPER_SNAKE_CASE"))
        # C++ only: the macros and namespaces keys (None for the other languages)
        self.macro_pattern = self._compile_pattern(self.config["macros"]) if self.config.get("macros") else None
        self.namespace_pattern = self._compile_pattern(self.config["namespaces"]) \
            if self.config.get("namespaces") else None
        # PHP only: the enum_cases key (None for the other languages, and when set to null)
        self.enum_case_pattern = self._compile_pattern(self.config["enum_cases"]) \
            if self.config.get("enum_cases") else None
        # R only: the variables key (None for the other languages, and when set to null)
        self.variable_pattern = self._compile_pattern(self.config["variables"]) \
            if self.config.get("variables") else None
    
    def _compile_pattern(self, style: Optional[str]) -> NamingStyle:
        return NamingStyle(style)
    
    def _ignored(self, name: str) -> bool:
        """Whether the name matches any pattern in naming.ignore (fnmatch syntax; see checkers.base.name_matches: the
        result is the same as fnmatch from 3.10 on, in time proportional to the pattern length times the name length)"""
        return any(name_matches(pattern, name) for pattern in self.ignore)
    
    def _style_ok(self, style: NamingStyle, name: str, strip: str = "_") -> bool:
        """Compare the style after stripping leading underscores (private); a name that is only underscores is not
        checked"""
        core = name.lstrip(strip)
        return not core or style.match(core)
    
    def check(self, code: str, file_path: str = "", tree=None, project_map=None) -> List[Violation]:
        """The naming violations of a file; project_map (the scan results) gives an R file its package's S3
        methods and declared packages (read from the manifests on disk without it)"""
        file_path = normalize_rel_path(file_path)
        if read_by_ast(self.language):
            return self._check_python(code, file_path, tree)
        row = language_row(self.language)
        if row is not None and row.reader == OWN:  # a language (not a family name) read by Headrace's own reader: the
            # check of its family (_check_js here, naming_languages and naming_r: _check_<family>), which takes the
            # scan results (R's naming reads them)
            return getattr(self, f"_check_{row.family}")(code, file_path, project_map)
        return []
    
    # ---------- File names ----------
    
    def _check_file_name(self, file_path: str, violations: list, exempt: bool = False):
        """The file name rule; exempt (a Rust file under a file- or crate-level #![allow(non_snake_case)]) skips it"""
        if not file_path or not self.config.get("files") or exempt:
            return
        name = posixpath.basename(file_path)
        canonical = windows_file_name(file_path)  # take the stem after removing '::$DATA' and trailing dots and spaces
        stem = posixpath.splitext(canonical)[0] if self.language == "python" else canonical.split(".")[0]
        if stem in _EXEMPT_FILE_STEMS or self._ignored(stem) or self._ignored(name):
            return
        row = language_row(self.language)  # the stems the language's family fixes (a value outside the table: none)
        if row is not None and stem in FAMILY_ROW[row.family].exempt_file_stems:
            return
        # Leading underscores (private modules) and digits (such as the migration file 0001_initial.py) are left out of
        # the style comparison
        if not self._style_ok(self.file_pattern, stem, strip="_0123456789"):
            # The crate root of a cargo target is named as its target (looked up only for a name that fails)
            if self.language == "rust" and self._rust_target_file(file_path):
                return
            violations.append(style_keyed("files", Violation(type="naming", severity="info", file=file_path,
                                        message=f"file name '{name}' does not follow the naming convention",
                                        suggestion=f"use {render_style(self.config.get('files'))} naming")))
    
    def _rust_target_file(self, file_path: str) -> bool:
        """Whether a .rs file is the crate root of a cargo target other than the library (src/bin/x.rs, tests/x.rs,
        examples/x.rs, benches/x.rs, or a path a [[bin]], [[example]], [[test]] or [[bench]] table of its
        Cargo.toml names), relative to its package: the directory of its nearest Cargo.toml under the project root
        (the path itself without a root or a manifest). Cargo names the target after the file, hyphens allowed, so
        the file name rule does not apply; x/main.rs below these directories is exempt by its stem already."""
        from ..rust_crates import parse_manifest
        rel, targets = file_path, ()
        if self.project_root is not None:
            base = os.fspath(self.project_root)
            directory = posixpath.dirname(file_path)
            while True:
                manifest = os.path.join(base, directory, "Cargo.toml") if directory else \
                    os.path.join(base, "Cargo.toml")
                if os.path.isfile(manifest):
                    rel = file_path[len(directory) + 1:] if directory else file_path
                    targets = self._manifest_targets(manifest, parse_manifest, base)
                    break
                if not directory:
                    break
                directory = posixpath.dirname(directory)
        parts = rel.split("/")
        if (len(parts) == 3 and parts[:2] == ["src", "bin"]) or (len(parts) == 2 and parts[0] in _RUST_TARGET_DIRS):
            return True
        return rel in targets

    @staticmethod
    def _manifest_targets(manifest: str, parse_manifest, root=None) -> tuple:
        """The paths, relative to the package, that the target tables of the Cargo.toml at manifest (in the project at
        root, which the warning of a refusal names it from) name (project_paths.join_written with the package as the
        root: an absolute one names none), read again only when its size or modification time changes"""
        try:
            status = os.stat(manifest)
            cached = _RUST_MANIFEST_TARGETS.get(manifest)
            if cached is not None and cached[:2] == (status.st_mtime_ns, status.st_size):
                return cached[2]
            data = read_repository_file(root, manifest, FILE_KINDS["cargo_manifest"]).data
            if data is None:  # refused by the one reader, which says why
                return ()
            facts = parse_manifest(as_text_mode(data, "utf-8", "replace"))
        except (OSError, ValueError):
            return ()
        places = (join_written("", path.replace("\\", "/")) for _, _, path in facts.get("targets", []) if path)
        paths = tuple(place for place in places if place is not None)
        if len(_RUST_MANIFEST_TARGETS) >= _RUST_MANIFEST_TARGETS_LIMIT:
            _RUST_MANIFEST_TARGETS.clear()
        _RUST_MANIFEST_TARGETS[manifest] = (status.st_mtime_ns, status.st_size, paths)
        return paths

    # ---------- Python ----------
    
    def _check_python(self, code: str, file_path: str = "", tree=None) -> List[Violation]:
        if tree is None:
            tree, error = parse_python(code, file_path)
            if error is not None:
                return [error]
        violations = []
        self._check_file_name(file_path, violations)
        methods = set()  # the functions defined directly in a class body (ast.walk visits a class before its body)
        overrides = override_methods(tree, self.override_bases)  # those of a class with a listed base: not checked
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if id(node) in overrides:
                    continue
                self._check_func_name(node, file_path, violations, method=id(node) in methods)
            elif isinstance(node, ast.ClassDef):
                methods.update(id(item) for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)))
                self._check_class_name(node, file_path, violations)
        self._check_module_constants(tree, file_path, violations)
        return sorted(violations, key=lambda v: v.line)
    
    def _is_framework_hook(self, name: str) -> bool:
        return name in self.SKIP_NAMING or name in _HOOK_NAMES or name.startswith(_HOOK_PREFIXES) \
            or bool(_HTTP_HANDLER.fullmatch(name))
    
    def _check_func_name(self, node, file_path: str, violations: list, method: bool = False):
        name = node.name
        if _is_dunder(name) or self._is_framework_hook(name) or self._ignored(name) \
                or (method and name in _OVERRIDE_METHOD_NAMES):
            return
        if not self._style_ok(self.function_pattern, name):
            violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{name}' does not follow the naming convention", line=node.lineno, file=file_path, suggestion=f"use {render_style(self.config.get('functions', 'snake_case'))} naming")))
    
    def _check_class_name(self, node, file_path: str, violations: list):
        name = node.name
        if self._ignored(name):
            return
        if not self._style_ok(self.class_pattern, name):
            violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"class name '{name}' does not follow the naming convention", line=node.lineno, file=file_path, suggestion=f"use {render_style(self.config.get('classes', 'PascalCase'))} naming")))
    
    def _check_constant_name(self, node, file_path: str, violations: list):
        """For compatibility with the old interface: check one module-level assignment statement"""
        for target in getattr(node, "targets", [getattr(node, "target", None)]):
            if isinstance(target, ast.Name):
                self._report_constant(target.id, node.lineno, file_path, violations)
    
    def _report_constant(self, name: str, line: int, file_path: str, violations: list):
        if _is_dunder(name) or self._ignored(name) or self._style_ok(self.constant_pattern, name):
            return
        violations.append(style_keyed("constants", Violation(type="naming", severity="info", message=f"constant name '{name}' does not follow the naming convention", line=line, file=file_path, suggestion=f"use {render_style(self.config.get('constants', 'UPPER_SNAKE_CASE'))} naming for module-level constants (module variables that are reassigned are not subject to this rule)")))
    
    def _check_module_constants(self, tree, file_path: str, violations: list):
        """Module-level constants: module-level names assigned exactly once, not declared global, whose value is a
        literal (or that are annotated with typing.Final)."""
        if not isinstance(tree, ast.Module):
            return
        counts: Dict[str, int] = {}
        declared_global = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                declared_global.update(node.names)
        # Count every module-level assignment (without entering functions and classes), to exclude reassigned variables
        stack = list(tree.body)
        while stack:
            stmt = stack.pop()
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            targets = []
            if isinstance(stmt, ast.Assign):
                targets = stmt.targets
            elif isinstance(stmt, (ast.AnnAssign, ast.AugAssign)):
                targets = [stmt.target]
            elif isinstance(stmt, (ast.For, ast.AsyncFor)):
                targets = [stmt.target]
            for target in targets:
                for name in _assigned_names(target):
                    counts[name] = counts.get(name, 0) + (2 if isinstance(stmt, ast.AugAssign) else 1)
            # Enter each branch of compound statements; the case branches of match are in cases (match_case itself is
            # not an assignment and is entered through its body)
            for field in ("body", "orelse", "finalbody", "handlers", "cases"):
                stack.extend(getattr(stmt, field, []) or [])
        for stmt in tree.body:
            candidates = []
            if isinstance(stmt, ast.Assign) and _is_literal(stmt.value):
                candidates = [t.id for t in stmt.targets if isinstance(t, ast.Name)]
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
                if _is_final(stmt.annotation) or _is_literal(stmt.value):
                    candidates = [stmt.target.id]
            for name in candidates:
                if counts.get(name, 0) == 1 and name not in declared_global:
                    self._report_constant(name, stmt.lineno, file_path, violations)
    
    # ---------- JavaScript / TypeScript ----------
    
    def _check_js(self, code: str, file_path: str = "", project_map=None) -> List[Violation]:
        violations = []
        self._check_file_name(file_path, violations)
        style = self.config.get("functions", "camelCase")
        for name, line in js_function_names(code):
            if self._ignored(name) or self._style_ok(self.function_pattern, name, strip="_$"):
                continue
            hint = render_style(f"{style}|PascalCase" if style == "camelCase" else style)
            violations.append(style_keyed("functions", Violation(type="naming", severity="warning", message=f"function name '{name}' does not follow the naming convention", line=line, file=file_path, suggestion=f"use {hint} naming")))
        for name, line in js_declarations(code, JS_CLASS_DECL):
            if self._ignored(name) or self._style_ok(self.class_pattern, name, strip="_$"):
                continue
            violations.append(style_keyed("classes", Violation(type="naming", severity="warning", message=f"class name '{name}' does not follow the naming convention", line=line, file=file_path, suggestion="use PascalCase naming")))
        for name, line in js_declarations(code, JS_CONST_DECL):
            if name.isupper() and '_' in name and not self._ignored(name) and not self._style_ok(self.constant_pattern, name, strip="_$"):
                violations.append(style_keyed("constants", Violation(type="naming", severity="info", message=f"constant name '{name}' does not follow the naming convention", line=line, file=file_path, suggestion="use UPPER_SNAKE_CASE naming")))
        return sorted(violations, key=lambda v: v.line)
    
    # ---------- Go ----------

    # ---------- Rust ----------

    # ---------- PHP ----------

    # ---------- C# ----------

    # ---------- Swift ----------

    # ---------- C++ ----------

    # ---------- Java / Kotlin ----------
