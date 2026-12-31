"""No module but the table of languages names a language in a comparison that decides behaviour, outside the list
below (queue rows PD-1 and PD-2, class A: one fact in one place; the designer's answer 9 of 2026-12-07).

The table of checks (language_checks: each cell's engine and the parts of a check with their engines) and the table of
languages (language_table: each row's reader, read_by_ast) say which engine reads each check for each family, and
docs/LANGUAGES.md is printed from them. A module that decided by comparing the language or the family to a literal
(`language == "go"`, `family in ("swift", "r")`, a family's own subset such as JVM_LANGUAGES) could do one thing while
the table says another. This guard reads every module of src/headrace with `ast` and finds each such comparison, by the
function that holds it. Every site is listed in the data file beside this test, _reader_by_language_literal_allowed.json,
one entry per site with its kind and its reason (the designer's answer 6 (iv) of 2026-12-08: the list and the finder
have different reasons to change, the schema test below holds each entry to a kind of KINDS and a reason, an entry is
added only with the independent look, removing one is free, and the gate's coverage statement prints the count of
entries by kind). A function with a site that is not listed fails, and so does a listed function that holds none any
more (a stale entry), or one whose number of comparisons differs from its number of entries. Of the designer's
closing test of the stream lang-guard-family (2026-12-16: "every one of the ... entries is a singleton with a reason
that names its fact, and no reason is shared, vague, or false"), three tests after test_the_count_of_entries_by_kind
hold what a test can hold without a list by hand: no two reasons are equal (case, blanks and the punctuation at their
end set aside); the reason of a real comparison names one of the languages or families its own site compares with;
and a name of the code a reason writes is one the code of the package holds. Whether a reason says what its site
decides, says it truly, and says it in words no other reason uses is the reader's to see (the independent look): no
test here holds that.

The designer's predicate: "a comparison that decides behaviour (an `if`, a `==`, a membership test, with a language
name on one side), and let data keyed by language be what it is". The forms it finds (each planted in
test_the_finder_finds_each_form and the tests after it): a comparison (==, !=, in, not in, is) of a value with a
language, family or tree-sitter grammar name, a tuple, list or set of them, a frozenset/set/tuple/list(...) of such a
literal, a + or | of such literals, a family's own subset, a constant of the package bound to any of these (in the
module, or imported from another module of the package by `from .x import NAME`, followed until nothing more is
found), or a dict keyed by names written in place (`language in {"go": ...}`, the independent look's H1); a dict
literal or dict(...) keyed by names that is read on the spot by .get or a subscript (`{"go": True}.get(x, False)`,
an `if` in another shape: the lead's ruling M2 of 2026-12-08); a `case` of a `match` naming one; a
.startswith/.endswith with one; "go".__eq__(x) and operator.eq(x, "go"). Data keyed by language is no comparison and is
not found (test_data_keyed_by_language_is_no_comparison): a dict bound to a name (a registry or table), and its reading
by a subscript, .get or `in`. Blind to it: a constant bound inside a function or a class, a default argument compared
later, a name built at run time, `any(language == n for n in (...))`, a `case` of a tuple pattern.

The designer's rule of 2026-12-08 (answer 6 (i)): "a comparison whose other side is the project's set of languages or a
rules key is not a dispatch by language" (such a comparison asks which languages the project holds, or what the rules
hold, and chooses no reader). The finder knows the two by their names in the code: the set is named `languages`
(self.languages, guard.languages, languages; also set(...) of it, `(it or ())`, a set built over it by a
comprehension, a | with it, and a member of it bound by a comprehension over it) or given by the call
`scanned_families(...)`, the set detected by files (the lead's ruling of 2026-12-08); a key is named `key` or `section`.
Such a comparison is left out (test_a_comparison_with_the_project_s_languages_or_a_rules_key_is_no_dispatch) and is
no entry. Blind to it: the project's languages under another name (`primary`, `self.language`, a detected family:
found, and listed with its reason), and a dispatch hidden behind a name of LANGUAGES_SET or RULES_KEY (not found:
the look reads).

The table of languages and its table of checks (the designer's answer 4 of 2026-12-14): the table may name a language
in a comparison where the name is data it serves (a cell, a mapping, a set), not a branch that picks behaviour for a
file; a module shows that property by where its comparisons stand, not by its docstring. The modules of the table
(table_modules) are read from the imports and from the property, never from a list: the core, language_table and the
modules of the package it imports (followed), which are the table whatever they hold; and, to a fixed point, every
module that imports at least one module of the package and only modules of the table AND shows the property, that is,
every comparison found in it is served (language_checks imports only language_table and shows it). A module that
imports only the table but does not show the property is an ordinary module: its sites are found and listed like any
other (test_the_modules_of_the_table_are_read_from_the_imports). A comparison in a module of the table is data it
serves, and is left out (served_sites), when it runs only while the module is imported: (a) in the value of an
assignment to module-level names, outside a lambda (a generator expression only as the direct argument of a call), or
(b) in a private top-level function of the module (no dunder, no decorator, no generator, bound once, never written as
a string in its module) that no other module of the package names as an attribute, a string or a name imported by
`from ... import` (whether that module imports it or not: `pkg.m._f`, `sys.modules[...]._f`, `getattr(m, "_f")`),
whose every reference in its module is a call standing in (a) or in another function of (b), and that a call in (a)
reaches. A module-level name that a module of the table binds at import (by an assignment, or by a walrus inside a
module-level value) to a value that holds a served comparison or a call of a function of (b), whatever its shape (a
comprehension, frozenset(...), sorted(...), a | of sets, a helper's result), but a dict, is a literal: a comparison
with it at run time is found. A comparison is not served either when the module-level statement or the function of (b)
that holds it also holds a lambda, a nested def or class, `partial`, a top-level function of the module named but not
called, or a string equal to the name of one (`globals()["_go_reader"]`): what it builds at import may be behaviour
chosen by the comparison (a function table, a closure, a partial), not data (refused_sites; the look's M3 and N2,
ruled by the lead); on this tree that refuses nothing. Every other comparison found in a module of the table is a
branch at run time (table_branches): test_the_table_serves_its_language_names_as_data fails while one stands there,
whatever the list holds; in the core it is the table's branch
(test_a_module_the_table_imports_holds_no_run_time_branch), and language_checks is named in that test as the claim
under test. Blind to it: behaviour chosen at import that the
refusal does not see: a built-in or a method of a built-in type chosen as the value (`str.lower if n == "go" else
str.upper`), a function of another module or a class of this one stored in the value (`{n: other.reader ...}`,
`{n: Kind ...}`), a registry bound apart and read in the value (`{n: _REGISTRY[...] ...}`), a closure or class built
by a helper that a helper of (b) calls with the chosen flag (the comparison and the def are then in two functions); a
dict bound to a name (or by dict(...)) whose keys were chosen at import and read with `in` (a dict bound to a name is
data everywhere); a set chosen at import and imported by another module (not followed there), or chosen in a module
outside the table (the finder there finds the comprehension, not the run-time test); a call that keeps a generator
passed to it; a function reached by importlib or by a name built at run time.

The kinds (KINDS; the entry's reason says which site):
- FAMILY: a family's own reader or meaning (an import resolution, a generated-file rule, a test location, a table of
  names), or a family's own convention (what init proposes or infers for it, its default, which of its languages
  names it: the designer's re-kinding (C) of 2026-12-10); the engine is the same in every branch, and the table
  names no reader per family. What would have to exist for it to read data is a family's reader registered in a
  table; where a site already chooses by `getattr(self, "_check_" + family)` over a table of families, the reason
  says that it reads data.
- LEXICON: a family's lexicon, grammar or node rules: code or content new by nature for a language, which
  language_table's docstring leaves to the module that holds it.
- PROJECT: holds no entry since the designer's re-kinding (C) of 2026-12-10. It was for a comparison that asks which
  languages a project holds or what its rules reach; those with the project's set of languages or a rules key on the
  other side left the guard by the rule of 2026-12-08, and every one left compared one language or family with a
  name, which is no question about the project: a family's own convention is FAMILY, the detection's fallback to
  Python and the reach of the shared rules are other. The kind stays in KINDS, with the figure 0 in COUNTS, so that
  an entry put under it again is a change of the count the look reads.
- R_SECTION: no reader is chosen: the r section of the rules, which is the family r's alone.
- NO LANGUAGE: the very short list the designer allows (answer 9): a string equal to a language's name that names no
  language: a key or section of the rules, the checker kind 'r', a prefix, a directory.
- other: the reason written out, for any other site that is no choice of reader at all (the detection's fallback to
  Python among them; the reach of the shared rules was one until cluster C9 gave it a column of its own).
FAMILY, LEXICON and R_SECTION are real comparisons; whether each kind becomes a column of the table of
languages is the designer's (the stream lang-guard-1's report, "For the designer: the comparisons that remain").
The choice of Python's ast against the other languages (PD-2's class) asks language_table.read_by_ast; no entry below
holds one (tests/test_read_by_ast.py finds the functions that ask it by a reading of the syntax trees and holds that
none of them also compares with "python"; each site's side is held by a behaviour test, the one-time proof of the merge
message).
"""
import ast
import collections
import json
import re
from pathlib import Path

from headrace.language_table import FAMILY_ROWS, GRAMMARS, ROWS

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "headrace"
# The languages, the families and the tree-sitter grammars of the table (c_sharp and tsx are names of grammars alone)
NAMES = {row.name for row in ROWS} | {family.name for family in FAMILY_ROWS} | set(GRAMMARS)
# A subset that holds one family's languages: a family literal by another name
FAMILY_SUBSETS = {"JVM_LANGUAGES", "JS_FAMILY", "JS_TS_LANGUAGES"}
# A call of these over a literal is the literal
BUILDERS = {"frozenset", "set", "tuple", "list"}
# The designer's rule of 2026-12-08 (the module's docstring): the project's set of languages and a rules key, by their
# names in the code; a comparison whose other side is one of them is no dispatch by language
LANGUAGES_SET = {"languages"}
LANGUAGES_SET_CALLS = {"scanned_families"}  # the call that gives the set detected by files (the lead, 2026-12-08)
RULES_KEY = {"key", "section"}

# The closed set of kinds an entry of the data file may have (the schema test holds each entry to one)
KINDS = {
    "FAMILY": "a family's own reader or meaning, the same engine in every branch; to read data it needs a family's "
              "reader registered in a table (or: a literal for JS/TS, then getattr(self, '_check_' + family) over "
              "OWN_PROJECT_FAMILIES, which reads data)",
    "LEXICON": "a family's lexicon, grammar or node rules, new by nature for a language (language_table's docstring); "
               "the same engine in every branch",
    "PROJECT": "none since the re-kinding (C) of 2026-12-10: each entry it held compared one language or family with a "
               "name, which is no question about the project (FAMILY, or other for the fallback and the reach)",
    "R_SECTION": "no reader is chosen: the r section of the rules, which is the family r's alone",
    # the very short list of the designer's answer 9 (the lead's ruling of 2026-12-08): a string equal to a language's
    # name that names no language (a key of the rules, a kind of checker, a prefix, a directory)
    "NO LANGUAGE": "the string is not a language name",
    "other": "the reason written out: a site that is no choice of reader at all (the test-file check's reading of "
             "the code, the detection's fallback to Python, ...)",
}
DATA = Path(__file__).with_name("_reader_by_language_literal_allowed.json")
# The module the modules of the table are read from (table_modules: the table of languages and its table of checks)
TABLE = "language_table.py"
# The number of entries of each kind: exact for every kind but FAMILY, a ceiling for FAMILY (test_the_count_of_entries_
# by_kind says why). Set by step 0 of the stream lang-guard-family, the designer's re-kinding (C) of 2026-12-10: a
# family's own convention under PROJECT or R_SECTION is FAMILY; the detection's fallback to Python and the reach of the
# shared rules are other. Lowered by cluster C9 of the stream (init's per-family proposals and defaults): its 14 FAMILY
# sites and the reach site (other) ask the family rows' columns. Lowered by cluster C10 (markers, manifests, scanner): its
# 5 FAMILY sites ask the family rows' marker_suffixes and source_named_manifests and the language rows' reader.
# Lowered by cluster C6 (sub-project owners): its 9 FAMILY sites find the family's reader of owners by name, the family
# rows' subprojects saying who has one.
# Lowered by cluster C4a (the recognizer of functions): its 18 FAMILY sites find the family's recognizer and the
# language's reader of owners by name, the language rows' reader saying who has one.
# Lowered by cluster C3 (duplicate names): its 15 FAMILY sites ask the cell's reader of duplicate names and the family
# rows' duplicate_names_exported.
# Lowered by cluster C8 (naming): its 5 FAMILY sites ask the language rows' reader and the family rows'
# exempt_file_stems.
# Lowered by cluster C2 (forbidden package names): its 17 FAMILY sites ask the family rows' package_separator,
# package_kind_prefix, package_name_rule and package_names_by_index.
# Lowered by cluster C1 (import resolution): its 22 FAMILY sites ask the family rows' imports_by_own_index,
# imports_as_paths and import_links_several, the cell of layer dependencies and MANIFEST_INDEX_FAMILIES.
# Lowered by cluster C7 (JSX and second parses): its 9 FAMILY sites ask the language rows' may_hold_jsx and
# jsx_in_any_extension and the grammar rows' tsx_second_parse, bodiless_by_text and directive_second_parse.
# Lowered by cluster C4b (C++ test code, vendored paths, declared test locations): its 7 FAMILY sites ask the family
# rows' test_code_by_content, vendored_paths and declared_test_locations, the last with the family's reader of them
# found by name.
# Lowered by cluster C5 (base and the .h rule): its 18 FAMILY sites ask EVERY_SCAN_FAMILIES and the family rows'
# generated_rule, root_only_suffixes and module_from_layout
# Lowered by the rule of the table of checks (the designer's answer 4 of 2026-12-14): the 2 sites of language_checks
# (other) build its cells while the module is imported, data the table serves (test_the_table_serves_its_language_
# names_as_data).
# Lowered by the LEXICON stream's subset sites, step G2: its 4 LEXICON sites ask the grammar rows' bodiless_by_text,
# directive_second_parse and errored_tree_names_no_kind.
# Lowered by the LEXICON stream's subset sites, step G1: its 8 LEXICON sites ask the grammar rows'
# unread_functions_counted, error_functions_unread, record_from_name_line, declared_functions_nest and
# unread_counted_by_error_lines.
# Lowered by the LEXICON stream's subset sites, step T: its 2 LEXICON sites ask the language rows'
# preprocessor_directive_lines and textual_conditional_compilation.
# Lowered by the stream's closing branch, step 1: its LEXICON site asks the grammar rows' kinds_by_js_reader.
# Re-kinded by the closing branch, step 5: content_hash.short_name's R names spelled whole (FAMILY) and
# source_masking._lexicon_pattern's Rust character rule (NO LANGUAGE) are LEXICON, a lexicon's content.
# Lowered by the closing branch's rework (the look's M1): content_hash._literal's first clause, a member-operator test
# its only caller had already decided, is gone with its LEXICON site.
# Re-kinded by the closing branch's rework (the look's L4): checkers/family_test_rules.jvm_main_source_set_end compares
# directory names of the build tools (src/<set>/java, src/<set>/kotlin), a directory as NO LANGUAGE lists it.
COUNTS = {"FAMILY": 30, "LEXICON": 47, "other": 6, "NO LANGUAGE": 8, "R_SECTION": 2, "PROJECT": 0}


def entries() -> list:
    """The entries of the data file, one per site: module, function, kind, reason"""
    return json.loads(DATA.read_text(encoding="utf-8"))["entries"]


def allowed() -> dict:
    """(module path under src/headrace, the qualified name of the function, or "<module>" for the module's own lines) ->
    the number of sites the data file lists for it: a new site inside a listed function changes its number and fails"""
    return dict(collections.Counter((entry["module"], entry["function"]) for entry in entries()))


ALLOWED = allowed()


def _modules():
    yield from sorted(PACKAGE.rglob("*.py"))


def _named(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _name(node) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in NAMES


def _literal(node, constants=frozenset()) -> bool:
    """A language or family name, a tuple, list or set of them (or a frozenset/set/tuple/list of one), a family's own
    subset, a constant of the package bound to one of these, or a + or | of such literals"""
    if isinstance(node, ast.Constant):
        return _name(node)
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return bool(node.elts) and all(_name(item) for item in node.elts)
    if isinstance(node, ast.Call) and _named(node.func) in BUILDERS and len(node.args) == 1 and not node.keywords:
        return _literal(node.args[0], constants)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.BitOr)):
        return _literal(node.left, constants) and _literal(node.right, constants)
    return _named(node) in FAMILY_SUBSETS or (isinstance(node, ast.Name) and node.id in constants)


def _names_dict(node) -> bool:
    """A dict literal or dict(...) written in place with a language name among its keys"""
    if isinstance(node, ast.Dict):
        return any(_name(key) for key in node.keys if key is not None)
    if isinstance(node, ast.Call) and _named(node.func) == "dict" and not node.args:
        return any(keyword.arg in NAMES for keyword in node.keywords)
    return False


def _side(node, constants) -> bool:
    """A side of a comparison that names languages: a literal, or a dict keyed by names written in place (the look's H1:
    `language in {"go": ..., "rust": ...}`)"""
    return _literal(node, constants) or _names_dict(node)


def _languages_set(node, bound=frozenset()) -> bool:
    """The project's set of languages: a name of LANGUAGES_SET or a call of LANGUAGES_SET_CALLS, set(...)/frozenset(...)
    of it, `(it or ())`, a comprehension over it, a | with it, or a name bound by an enclosing comprehension over it
    (bound)"""
    if isinstance(node, ast.Name) and node.id in bound:
        return True
    if _named(node) in LANGUAGES_SET or (isinstance(node, ast.Call) and _named(node.func) in LANGUAGES_SET_CALLS):
        return True
    if isinstance(node, ast.Call) and _named(node.func) in ("set", "frozenset") and len(node.args) == 1:
        return _languages_set(node.args[0], bound)
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
        return _languages_set(node.values[0], bound)
    if isinstance(node, (ast.SetComp, ast.ListComp, ast.GeneratorExp)):
        return any(_languages_set(generator.iter, bound) for generator in node.generators)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _languages_set(node.left, bound) or _languages_set(node.right, bound)
    return False


def _about_the_project(node, bound) -> bool:
    """The designer's rule of 2026-12-08: the other side is the project's set of languages or a rules key"""
    return _languages_set(node, bound) or _named(node) in RULES_KEY


def _case_names(pattern) -> bool:
    if isinstance(pattern, ast.MatchValue):
        return _name(pattern.value)
    if isinstance(pattern, ast.MatchOr):
        return any(_case_names(each) for each in pattern.patterns)
    return isinstance(pattern, ast.MatchAs) and pattern.pattern is not None and _case_names(pattern.pattern)


def _chooses(node, constants=frozenset(), bound=frozenset()) -> bool:
    """A comparison by a language literal in one of the forms the module's docstring names (data keyed by language,
    a dict bound to a name and its reading, is none; a dict written in place and read on the spot is one; one whose
    other sides are all the project's set of languages or a rules key is none: the designer's rule of 2026-12-08)"""
    if isinstance(node, ast.Compare):
        sides = [node.left, *node.comparators]
        others = [side for side in sides if not _side(side, constants)]
        if not others or len(others) == len(sides):
            return False
        return not all(_about_the_project(side, bound) for side in others)
    if isinstance(node, ast.match_case):
        return _case_names(node.pattern)
    if isinstance(node, ast.Subscript):
        return _names_dict(node.value)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        func, args = node.func, node.args
        if func.attr == "get":
            return _names_dict(func.value)
        if func.attr in ("startswith", "endswith"):
            return bool(args) and _literal(args[0], constants) and not _literal(func.value, constants)
        if func.attr in ("__eq__", "__ne__", "__contains__"):
            return _literal(func.value, constants) or any(_literal(arg, constants) for arg in args)
        if _named(func.value) == "operator" and func.attr in ("eq", "ne", "contains", "is_", "is_not"):
            return any(_literal(arg, constants) for arg in args)
    return False


def _imported(tree, module: str, known: dict) -> frozenset:
    """The names the module binds by `from .x import NAME [as OTHER]` (anywhere in it) to a constant that the module x
    of the package binds to names (known: module dotted under the package -> its constants)"""
    found = set()
    package = module.split(".")[:-1]
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or not node.level:
            continue
        base = package[:len(package) - (node.level - 1)] if node.level > 1 else package
        source = ".".join(base + ([node.module] if node.module else []))
        found.update(alias.asname or alias.name for alias in node.names if alias.name in known.get(source, ()))
    return frozenset(found)


def _constants(tree, imported=frozenset()) -> frozenset:
    """The names the module binds, at its top level, to a literal (_GO = "go", _RS = ("r", "swift"), _BOTH = _GO + _RS),
    with the imported names that are such constants of another module"""
    found = set(imported)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        if _literal(node.value, frozenset(found)):
            found.update(target.id for target in targets if isinstance(target, ast.Name))
    return frozenset(found)


class _Sites(ast.NodeVisitor):
    def __init__(self, constants=frozenset(), served=frozenset(), refused=frozenset()):
        # served: the nodes of a module of the table that run only while it is imported (_import_time); a comparison
        # among them is data the table serves and is recorded apart (self.served), not found; refused: import-time
        # nodes beside behaviour (_holds_behaviour), whose comparisons are found and also recorded in self.refused
        self.scope, self.found, self.constants, self.bound = [], {}, constants, [frozenset()]
        self.served_nodes, self.served, self.refused_nodes, self.refused = served, {}, refused, {}

    def _enter(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _enter

    def _comprehension(self, node):
        """Inside a comprehension over the project's languages, its target names a member of the set"""
        names = {generator.target.id for generator in node.generators
                 if isinstance(generator.target, ast.Name) and _languages_set(generator.iter, self.bound[-1])}
        self.bound.append(self.bound[-1] | names)
        self.generic_visit(node)
        self.bound.pop()

    visit_GeneratorExp = visit_SetComp = visit_ListComp = visit_DictComp = _comprehension

    def generic_visit(self, node):
        if _chooses(node, self.constants, self.bound[-1]):
            where = ".".join(self.scope) or "<module>"
            line = node.lineno if hasattr(node, "lineno") else node.pattern.lineno
            (self.served if id(node) in self.served_nodes else self.found).setdefault(where, []).append(line)
            if id(node) in self.refused_nodes:
                self.refused.setdefault(where, []).append(line)
        super().generic_visit(node)


def _visit(tree, constants) -> dict:
    visitor = _Sites(constants)
    visitor.visit(tree)
    return visitor.found


def _sites_of(code: str) -> dict:
    tree = ast.parse(code)
    return _visit(tree, _constants(tree))


def _trees(root: Path) -> dict:
    return {path.relative_to(root).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
            for path in sorted(root.rglob("*.py"))}


def _module_parts(rel: str) -> tuple:
    """(the module's dotted parts under the package, the parts of the package its relative imports start from)"""
    parts = rel[:-3].split("/")
    return (parts[:-1], parts[:-1]) if parts[-1] == "__init__" else (parts, parts[:-1])


def _imports_of(tree, rel: str, modules: dict, top: str) -> set:
    """The modules of the package, by their paths under its root, that the module imports anywhere in it: `from .x
    import y`, `from . import x`, `from <top>.x import y`, `import <top>.x`, a name that is a module of the package
    being that module"""
    package = _module_parts(rel)[1]
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                if node.level - 1 > len(package):
                    continue
                source = package[:len(package) - (node.level - 1)] + (node.module.split(".") if node.module else [])
            elif node.module and node.module.split(".")[0] == top:
                source = node.module.split(".")[1:]
            else:
                continue
            for alias in node.names:
                submodule = modules.get(".".join(source + [alias.name]))
                imported.add(submodule or modules.get(".".join(source)))
        elif isinstance(node, ast.Import):
            imported.update(modules.get(".".join(alias.name.split(".")[1:])) for alias in node.names
                            if alias.name.split(".")[0] == top)
    return imported - {None, rel}


def _table_core(imports: dict) -> frozenset:
    """The core of the table, read from the imports (imports: module -> the modules of the package it imports):
    language_table.py and the modules of the package it imports (and theirs, followed); each of them is the table
    whatever it holds, so a run-time branch in one is a branch of the table (table_branches)"""
    if TABLE not in imports:
        return frozenset()
    members, waiting = {TABLE}, [TABLE]
    while waiting:
        for module in imports[waiting.pop()] - members:
            members.add(module)
            waiting.append(module)
    return frozenset(members)


def _data_assignment(statement) -> bool:
    """An assignment (= or annotated) of a value to module-level names"""
    if isinstance(statement, ast.Assign):
        targets = statement.targets
    elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
        targets = [statement.target]
    else:
        return False
    names = [element for target in targets
             for element in (target.elts if isinstance(target, (ast.Tuple, ast.List)) else [target])]
    return all(isinstance(name, ast.Name) for name in names)


def _import_time(tree, called: frozenset) -> set:
    """The ids of the nodes of a module that run only while it is imported: (a) the value of an assignment to
    module-level names, and (b) the body of each top-level function of called; never inside a lambda, a nested def
    or class, or a generator expression other than the direct argument of a call (one bound unconsumed runs later)"""
    nodes = set()

    def later(node, parent) -> bool:
        if isinstance(node, (ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return True
        return isinstance(node, ast.GeneratorExp) and not (isinstance(parent, ast.Call) and node in parent.args)

    def collect(node):
        nodes.add(id(node))
        for child in ast.iter_child_nodes(node):
            if not later(child, node):
                collect(child)

    for statement in tree.body:
        if _data_assignment(statement) and not later(statement.value, statement):
            collect(statement.value)
        elif isinstance(statement, ast.FunctionDef) and statement.name in called:
            for each in statement.body:
                if not later(each, statement):
                    collect(each)
    return nodes


def _own_body(function):
    """The nodes of a function's body outside its nested functions, lambdas and classes"""
    waiting = list(function.body)
    while waiting:
        node = waiting.pop()
        yield node
        if not isinstance(node, (ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            waiting.extend(ast.iter_child_nodes(node))


def _called_at_import(tree, elsewhere) -> frozenset:
    """(b): the private top-level functions of the module (a name that begins with `_`, no dunder, no decorator, bound
    once, no generator) that no other module of the package names (elsewhere(name): as an attribute, a string or a
    name imported by `from ... import`, whether that module imports this one or not), whose every reference in the
    module is a call standing in (a) or in another function of (b) (the greatest such set: a name stored, passed or
    written as a string breaks it), and that a call in (a) reaches"""
    bound = collections.Counter(node.id for node in ast.walk(tree)
                                if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)))
    bound.update((alias.asname or alias.name).split(".")[0] for node in ast.walk(tree)
                 if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names)
    defined = collections.Counter(statement.name for statement in tree.body
                                  if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
    kept = {statement.name for statement in tree.body if isinstance(statement, ast.FunctionDef)
            and statement.name.startswith("_") and not (statement.name.startswith("__") and statement.name.endswith("__"))
            and defined[statement.name] == 1 and not bound[statement.name] and not elsewhere(statement.name)
            and not statement.decorator_list  # a decorator receives the function, and may keep it for later
            and not any(isinstance(node, (ast.Yield, ast.YieldFrom)) for node in _own_body(statement))}
    parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    references = [node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id in kept]
    kept -= {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and node.value in kept}
    while True:
        nodes = _import_time(tree, frozenset(kept))
        broken = {node.id for node in references if node.id in kept
                  and not (isinstance(parents.get(id(node)), ast.Call) and parents[id(node)].func is node
                           and id(parents[id(node)]) in nodes)}
        if not broken:
            break
        kept -= broken
    called: set = set()
    while True:
        nodes = _import_time(tree, frozenset(called))
        more = {node.id for node in references if node.id in kept and node.id not in called
                and isinstance(parents.get(id(node)), ast.Call) and id(parents[id(node)]) in nodes}
        if not more:
            return frozenset(called)
        called |= more


def _names_elsewhere(trees: dict) -> dict:
    """name -> the modules of the package that name it: as an attribute (`m._f`, `pkg.m._f`, `sys.modules[...]._f`), a
    string (`getattr(m, "_f")`, `globals()["_f"]`) or a name imported by `from ... import`"""
    named = collections.defaultdict(set)
    for rel, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                named[node.attr].add(rel)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                named[node.value].add(rel)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    named[alias.name].add(rel)
    return named


def _served_sets(tree, nodes, called, constants) -> frozenset:
    """The module-level names a module of the table binds, while it is imported, to a value that holds a served
    comparison or a call of a function of (b), whatever its shape (a comprehension, a BUILDERS call, sorted(...), a | or
    + of sets, a call of a helper), but a dict (a dict bound to a name is data everywhere: `(language, check) in CELLS`):
    such a name is a literal chosen at import, and a comparison with it at run time is a site like one with `_GO`. A
    name bound by a walrus inside a module-level value counts the same (the look's H3, its patches 3 and 3b)"""

    def dict_shaped(value) -> bool:
        return isinstance(value, (ast.Dict, ast.DictComp)) or (isinstance(value, ast.Call) and _named(value.func) == "dict")

    def chosen(value) -> bool:
        return not dict_shaped(value) and any(
            (id(node) in nodes and _chooses(node, constants))
            or (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in called)
            for node in ast.walk(value))

    names = set()
    for statement in tree.body:
        if not _data_assignment(statement):
            continue
        if chosen(statement.value):
            targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
            names.update(element.id for target in targets
                         for element in (target.elts if isinstance(target, (ast.Tuple, ast.List)) else [target]))
        names.update(node.target.id for node in ast.walk(statement.value)
                     if isinstance(node, ast.NamedExpr) and chosen(node.value))
    return frozenset(names)


def _holds_behaviour(statement, functions) -> bool:
    """A module-level statement or a function of (b) that holds, beside its comparisons, a lambda, a nested def or
    class, `partial` (a name or an attribute), a top-level function of the module (functions) named but not called, or
    a string equal to the name of one (`globals()["_go_reader"]`, the second reading's N2):
    what it builds at import may be behaviour chosen by the comparison, not data (the look's M3)"""
    parents = {id(child): node for node in ast.walk(statement) for child in ast.iter_child_nodes(node)}
    for node in ast.walk(statement):
        if node is statement:
            continue
        if isinstance(node, ast.Lambda):
            return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return True
        if isinstance(node, ast.ClassDef):
            return True
        if _named(node) == "partial":
            return True
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in functions:
            return True
        if isinstance(node, ast.Name) and node.id in functions and not (
                isinstance(parents.get(id(node)), ast.Call) and parents[id(node)].func is node):
            return True
    return False


def _as_member(tree, constants, elsewhere) -> tuple:
    """(the sites found, the sites served, the sites refused) of a module read as a module of the table, each function
    -> lines; a refused site ran at import beside behaviour (_holds_behaviour), so it is found, not served"""
    called = _called_at_import(tree, elsewhere)
    functions = {statement.name for statement in tree.body
                 if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))}
    beside = {id(node) for statement in tree.body
              if (_data_assignment(statement) or (isinstance(statement, ast.FunctionDef) and statement.name in called))
              and _holds_behaviour(statement, functions) for node in ast.walk(statement)}
    nodes = _import_time(tree, called)
    served = nodes - beside
    visitor = _Sites(constants | _served_sets(tree, served, called, constants), served, nodes & beside)
    visitor.visit(tree)
    return visitor.found, visitor.served, visitor.refused


def _package_findings(root: Path) -> tuple:
    """(the sites found, the sites served as data by a module of the table, the modules of the table, the sites found
    in them: run-time branches of the table, the sites refused beside behaviour), each site (module, function) ->
    lines. The modules of the table: the core
    (_table_core), and, to a fixed point, every module that imports at least one module of the package and only
    modules of the table and shows the property: every comparison found in it, read as a module of the table, is
    served. A module that does not show it is an ordinary module, its sites found and listed"""
    trees = _trees(root)
    dotted = {rel: rel[:-3].replace("/", ".").removesuffix(".__init__") for rel in trees}
    known: dict = {}
    while True:
        again = {dotted[rel]: _constants(tree, _imported(tree, dotted[rel] if not rel.endswith("__init__.py")
                                                          else dotted[rel] + ".__init__", known))
                 for rel, tree in trees.items()}
        if again == known:
            break
        known = again
    modules = {".".join(_module_parts(rel)[0]): rel for rel in trees}
    imports = {rel: _imports_of(tree, rel, modules, root.name) for rel, tree in trees.items()}
    core = _table_core(imports)
    named = _names_elsewhere(trees) if core else {}

    def read(rel):
        return _as_member(trees[rel], known[dotted[rel]], lambda name: bool(named.get(name, set()) - {rel}))

    results = {rel: read(rel) for rel in core}
    members = set(core)
    while True:
        candidates = [rel for rel in sorted(trees) if rel not in members and rel not in results
                      and imports[rel] and imports[rel] <= members]
        results.update({rel: read(rel) for rel in candidates})
        joined = {rel for rel in candidates if not results[rel][0]}
        if not joined:
            break
        members |= joined
    found, served, refused = {}, {}, {}
    for rel, tree in trees.items():
        if rel in members:
            in_module, served_in_module, refused_in_module = results[rel]
        else:
            in_module, served_in_module, refused_in_module = _visit(tree, known[dotted[rel]]), {}, {}
        found.update({(rel, where): lines for where, lines in in_module.items()})
        served.update({(rel, where): lines for where, lines in served_in_module.items()})
        refused.update({(rel, where): lines for where, lines in refused_in_module.items()})
    return (found, served, frozenset(members), {site: lines for site, lines in found.items() if site[0] in members},
            refused)


def table_modules(root: Path) -> frozenset:
    """The modules of the table of the package at root (paths under root), read from the imports and from the property
    (_package_findings), never from a list"""
    return _package_findings(root)[2]


def table_branches(root: Path) -> dict:
    """(module, function) -> the lines of the comparisons found in a module of the table: a branch at run time in the
    table; none may stand (test_the_table_serves_its_language_names_as_data), and no entry of the list mends one"""
    return _package_findings(root)[3]


def refused_sites(root: Path) -> dict:
    """(module, function) -> the lines of the comparisons of a module of the table that ran at import beside behaviour
    (a lambda, a nested def or class, a partial, an uncalled function of the module: _holds_behaviour), so they are
    found and not served (the look's M3)"""
    return _package_findings(root)[4]


def package_sites(root: Path) -> dict:
    """(module path under root, function) -> the lines of the comparisons it holds, over every module of the package at
    root; a constant imported from another module of the package is followed, until nothing more is found; a
    comparison that a module of the table serves as data (served_sites) is left out"""
    return _package_findings(root)[0]


def served_sites(root: Path) -> dict:
    """(module path under root, function) -> the lines of the comparisons that a module of the table serves as data,
    which package_sites leaves out: the sites the rule of the table of checks covers (no gate script prints them
    today: the gate's statement is the lead's)"""
    return _package_findings(root)[1]


def sites() -> dict:
    """(module, function) -> the lines of the comparisons it holds, over every module of src/headrace"""
    return package_sites(PACKAGE)


def test_no_checker_chooses_a_reader_by_a_language_literal_outside_the_list():
    """Mutant: the forbidden patterns' dispatch chooses its reader by `if language == "python"` again"""
    unlisted = {site: lines for site, lines in sites().items()
                if site not in ALLOWED or len(lines) != ALLOWED[site]}
    assert not unlisted, unlisted


def test_every_entry_is_a_site():
    found = sites()
    assert not [site for site in ALLOWED if site not in found], "stale entries"


def test_each_entry_of_the_data_file_has_a_kind_and_a_reason():
    """The designer's condition of 2026-12-08 (6 iv): "the data file has a schema test: each entry has a kind and a
    reason"; the kinds are the closed set KINDS, the module is a module of the package, and the file holds nothing
    but its sentence and its entries (mutants: an entry without a kind; a kind outside KINDS; an empty reason)"""
    data = json.loads(DATA.read_text(encoding="utf-8"))
    assert set(data) == {"list", "entries"} and data["list"].strip()
    assert data["entries"], "an empty list is no list"
    for entry in data["entries"]:
        assert set(entry) == {"module", "function", "kind", "reason"}, entry
        assert entry["kind"] in KINDS, entry
        assert isinstance(entry["reason"], str) and entry["reason"].strip(), entry
        assert isinstance(entry["function"], str) and entry["function"].strip(), entry
        assert (PACKAGE / entry["module"]).is_file(), entry


def test_the_count_of_entries_by_kind():
    """Every kind of KINDS has its figure in COUNTS; the count of entries of each kind but FAMILY equals its figure, and
    FAMILY holds at most its figure. A change of kind (an entry moved into, out of or between kinds) changes an exact
    figure and fails, so it shows here and goes through the independent look like an added entry; a branch that only
    removes FAMILY entries (the FAMILY stream) need not edit COUNTS, as removing an entry is free. The FAMILY ceiling is
    lowered to the true count at each merge that removes entries, so that no slack builds up (mutants: an entry of
    the re-kinding (C) given back its old kind; an entry of another kind moved to FAMILY; a FAMILY entry added above
    the ceiling)"""
    assert set(COUNTS) == set(KINDS)
    counted = collections.Counter(entry["kind"] for entry in entries())
    assert {kind: counted.get(kind, 0) for kind in KINDS if kind != "FAMILY"} == \
        {kind: figure for kind, figure in COUNTS.items() if kind != "FAMILY"}
    assert counted.get("FAMILY", 0) <= COUNTS["FAMILY"]


def _reason_key(reason: str) -> str:
    """A reason as two reasons are compared: lower-cased, its blanks collapsed, with no punctuation at its end"""
    return " ".join(reason.lower().split()).rstrip(" .,;:")


def test_no_two_entries_share_a_reason():
    """Part of the designer's closing test of the stream lang-guard-family (his answer of 2026-12-16): "no reason is
    shared". Held: no two entries' reasons are equal once case, blanks and the punctuation at their end are set aside
    (mutants: two entries given the same reason; one given another's with a period added). Not held: two reasons in
    different words that say the same thing; that is the reader's (the look's) to see"""
    counted = collections.Counter(_reason_key(entry["reason"]) for entry in entries())
    shared = {key: count for key, count in counted.items() if count > 1}
    assert not shared, shared


def _table_words(names) -> frozenset:
    """The words by which a reason names the languages or families of names (each a language, family or grammar name of
    the table): the name itself; for a language or a grammar, its row's name, title and family; for a family, its name
    and its languages' names and titles; lower-cased"""
    words = set()
    for name in names:
        words.add(name)
        for row in ROWS:
            if name == row.name or name in row.grammars:
                words.update((row.name, row.title, row.family))
        for family in FAMILY_ROWS:
            if name == family.name:
                words.add(family.name)
                for row in ROWS:
                    if row.family == family.name:
                        words.update((row.name, row.title))
    return frozenset(word.lower() for word in words)


def _names_one(reason: str, words) -> bool:
    lowered = reason.lower()
    return any(re.search(r"(?<![\w+#])" + re.escape(word) + r"(?![\w+#])", lowered) for word in words)


def _values_named(node, module) -> set:
    """The language, family and grammar names a comparison holds: its string constants, and the values of the names it
    reads, taken from the imported module (a constant of the module, one imported into it, a family's own subset)"""
    found = set()
    for inner in ast.walk(node):
        if isinstance(inner, ast.Constant) and isinstance(inner.value, str) and inner.value in NAMES:
            found.add(inner.value)
        elif isinstance(inner, (ast.Name, ast.Attribute)):
            value = getattr(module, _named(inner), None)
            if isinstance(value, str):
                value = (value,)
            if isinstance(value, (tuple, list, set, frozenset)):
                found.update(item for item in value if isinstance(item, str) and item in NAMES)
    return found


def _site_names() -> dict:
    """(module, function, the entry's number within its function) -> the language, family and grammar names the
    comparisons on its site's line hold (the entries of a function stand in the order of its lines)"""
    import importlib
    found = sites()
    names = {}
    for module, function in {(entry["module"], entry["function"]) for entry in entries()}:
        path = PACKAGE / module
        imported = importlib.import_module("headrace." + module[:-3].replace("/", "."))
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for number, line in enumerate(sorted(found.get((module, function), ()))):
            held = set()
            for node in ast.walk(tree):
                where = node.pattern.lineno if isinstance(node, ast.match_case) else getattr(node, "lineno", None)
                if where == line and isinstance(node, (ast.Compare, ast.Call, ast.Subscript, ast.match_case)):
                    held |= _values_named(node, imported)
            names[(module, function, number)] = held
    return names


def test_the_reason_of_a_real_comparison_names_the_languages_of_its_site():
    """Part of the closing test ("a reason that names its fact"): the reason of an entry of kind FAMILY, LEXICON or
    R_SECTION (the real comparisons) names one of the languages or families that its own site compares with (by a
    name, a title or the family of one; a grammar's name by its language), read from the site's comparison and the
    table, no list by hand. Held: whose fact the reason names. Not held: that it names what the comparison decides, or
    says it truly ("vague" and "false" of the closing test stay the reader's to see); and a reason may pass through a
    word that is also an English word or a letter (go, r) where the site names Go or R (mutants: a reason that names no
    language; a reason that names another language than its site's)"""
    names, seen, wrong = _site_names(), collections.Counter(), []
    for entry in entries():
        key = (entry["module"], entry["function"])
        number = seen[key]
        seen[key] += 1
        if entry["kind"] not in ("FAMILY", "LEXICON", "R_SECTION"):
            continue
        held = names[key + (number,)]
        assert held, ("the test reads no language at this site", entry)
        if not _names_one(entry["reason"], _table_words(held)):
            wrong.append((entry["module"], entry["function"], sorted(held), entry["reason"]))
    assert not wrong, wrong


def _code_words() -> frozenset:
    """The names the code of src/headrace holds (not its comments or docstrings): every name defined, read, imported,
    an attribute's or an argument's or a keyword's, and the words of every string constant that is no docstring"""
    words = set()
    for path in _modules():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                      if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                      and node.body and isinstance(node.body[0], ast.Expr)
                      and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str)}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                words.add(node.name)
            elif isinstance(node, ast.arg):
                words.add(node.arg)
            elif isinstance(node, ast.keyword) and node.arg:
                words.add(node.arg)
            elif isinstance(node, (ast.Name, ast.Attribute)):
                words.add(_named(node))
            elif isinstance(node, ast.alias):
                words.update(re.findall(r"\w+", node.name + " " + (node.asname or "")))
            elif isinstance(node, ast.ImportFrom) and node.module:
                words.update(node.module.split("."))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                words.update(re.findall(r"\w+", node.value))
    return frozenset(words)


# A name of the code as a reason writes it: a word with an underscore (_JAVA_IMPORT, mask_r_path), or one written in
# camelCase or with a capital inside it after a small letter (UseMethod, RStructureChecker, camelCase)
CODE_NAME = re.compile(r"\b\w*_\w*\b|\b[a-z][A-Za-z0-9]*[A-Z]\w*\b|\b[A-Z][A-Za-z0-9]*[a-z][A-Za-z0-9]*[A-Z]\w*\b")


def test_a_name_of_the_code_a_reason_writes_is_one_of_the_package():
    """Part of the closing test ("no reason is false"), the part a test can hold without a list by hand: a name of the
    code a reason writes (a word with an underscore, or in camelCase or with a capital after a small letter) is one
    the code of src/headrace holds: defined, read, imported, or a word of a string constant that is no docstring; a
    comment or a docstring does not count. Not held: that the name is the right one for the site, or a name written in
    plain words (mutants: a reason naming a constant no module has; a class name that has gone; a name found only in a
    comment)"""
    words = _code_words()
    missing = {(entry["module"], name) for entry in entries() for name in CODE_NAME.findall(entry["reason"])
               if name.strip("_") and name not in words}
    assert not missing, missing


def test_the_finder_finds_each_form():
    """The guard's own plants: each form it names is found, and a reading of the table is not"""
    code = ("_GO = 'go'\n_RS = ('r', 'swift')\n_FS = frozenset({'r', 'go'})\n_NOT = 'gopher'\n"
            "def a(language):\n    return language == 'go'\n"
            "def b(family):\n    return family in ('swift', 'r')\n"
            "def c(self):\n    return self.language in JVM_LANGUAGES\n"
            "def d():\n    return {'python': 1, 'rust': 2}\n"
            "def e(language):\n    return CELLS[(language, 'forbidden patterns')].reader\n"
            "def f(family):\n    return family in OWN_PROJECT_FAMILIES\n"
            "def g(language):\n    match language:\n        case 'go':\n            return 1\n"
            "        case 'r' | 'swift':\n            return 2\n        case _:\n            return 3\n"
            "def h(language):\n    return language == _GO\n"
            "def i(language):\n    return language in _RS\n"
            "def j(language):\n    return language in frozenset({'r', 'go'})\n"
            "def k(language):\n    return {'r': 1}.get(language, 2)\n"
            "def l(language):\n    return {'r': 1}[language]\n"
            "def m(language):\n    return dict(go=1, r=2)[language]\n"
            "def n(language):\n    return language.startswith(('go', 'rust'))\n"
            "def o(language):\n    return 'go'.__eq__(language)\n"
            "def p(language):\n    return operator.eq(language, 'go')\n"
            "def q(language):\n    return language in _FS\n"
            "def r(language):\n    return read_by_ast(language)\n"
            "def s(language):\n    return language == _NOT\n"
            "def t(language):\n    return {'gopher': 1}.get(language)\n"
            "def x(language):\n    return language in {'go': 1, 'rust': 2}\n")
    found = _sites_of(code)
    # x: a membership test against a dict keyed by names (the independent look's H1: main found it)
    assert set(found) == {"a", "b", "c", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "x"}
    assert len(found["g"]) == 2  # each case that names a language is a choice


def test_data_keyed_by_language_is_no_comparison():
    """The designer's answer 9 of 2026-12-07: "let data keyed by language be what it is": a table, a registry keyed by
    language (a dict literal or dict(...)), and its reading by a subscript or .get are no comparison that decides
    behaviour, and the finder finds none of them (mutant: a dict keyed by two names counts again)"""
    code = ("TABLE = {'python': 1, 'rust': 2}\n"
            "REGISTRY = dict(go=1, r=2)\n"
            "def d():\n    return {'python': 1, 'rust': 2}\n"
            "def k(language):\n    return TABLE.get(language, 2)\n"
            "def l(language):\n    return TABLE[language]\n"
            "def m(language):\n    return language in TABLE\n"
            "def u(language, reader=TABLE):\n    return reader.get(language)\n")
    assert _sites_of(code) == {}


def test_a_dict_read_on_the_spot_is_a_comparison():
    """The lead's ruling M2 of 2026-12-08: a dict literal (or dict(...)) keyed by names that is built and read in the
    same expression, by .get or a subscript, is an `if` in another shape ({'go': True}.get(x, False) is x in ('go',))
    and is found; a dict bound to a name stays data (mutant: the look's r02)"""
    code = ("def k(language):\n    return {'r': 1}.get(language, 2)\n"
            "def l(language):\n    return {'r': 1}[language]\n"
            "def m(language):\n    return dict(go=1, r=2)[language]\n"
            "def g(language):\n    return {'go': True, 'rust': True}.get(language, False)\n")
    assert set(_sites_of(code)) == {"k", "l", "m", "g"}


def test_a_constant_built_by_plus_or_bar_is_followed():
    """The look's M1 (b): a module constant built by + or | of constants bound to names is a literal too (mutant:
    the look's r03)"""
    code = ("_GO = ('go',)\n_RUST = ('rust',)\n_BOTH = _GO + _RUST\n"
            "_SET = frozenset({'go'}) | frozenset({'r', 'swift'})\n_MIXED = _SET | _UNKNOWN\n"
            "def a(language):\n    return language in _BOTH\n"
            "def b(language):\n    return language in _SET\n"
            "def c(language):\n    return language in _MIXED\n")
    assert set(_sites_of(code)) == {"a", "b"}


def test_a_constant_imported_from_another_module_is_followed(tmp_path):
    """The look's M1 (a): a constant bound to names in one module of the package and imported by another (also
    under another name, also inside a function, also built there from imported ones) is a literal in both"""
    package = tmp_path / "pkg"
    (package / "sub").mkdir(parents=True)
    (package / "names.py").write_text("_JS = frozenset({'javascript', 'typescript', 'tsx'})\n_GO = ('go',)\n")
    (package / "uses.py").write_text("from .names import _JS, _GO as _G\n_BOTH = _JS | frozenset(_G)\n"
                                     "def a(language):\n    return language in _JS\n"
                                     "def b(language):\n    return language not in _BOTH\n"
                                     "def c(language):\n    from .names import _GO\n    return language in _GO\n")
    (package / "sub" / "deep.py").write_text("from ..uses import _BOTH\n"
                                             "def d(language):\n    return language in _BOTH\n")
    found = package_sites(package)
    assert set(found) == {("uses.py", "a"), ("uses.py", "b"), ("uses.py", "c"), ("sub/deep.py", "d")}


def test_a_comparison_with_the_project_s_languages_or_a_rules_key_is_no_dispatch():
    """The designer's answer 6 (i) of 2026-12-08: "a comparison whose other side is the project's set of languages or
    a rules key is not a dispatch by language": the finder leaves out a comparison whose other side is the project's
    set of languages (`"cpp" in self.languages`, `"r" not in guard.languages`, set(languages) == {"r"}, a set built
    over it, `(guard.languages or ())`, a member of it bound by a comprehension over it, the set detected by files
    `scanned_families(...)`: the lead's ruling of 2026-12-08) or a rules key (`key == "r"`, `section == "r"`); a
    comparison of one language or family with a name is found as before, and of two sides only the key's leaves
    (mutants: the rule dropped; the rule too wide; the key half dropped; the bound member not followed; the set
    detected by files not known)"""
    code = ("def a(self):\n    return 'cpp' in self.languages\n"
            "def b(guard):\n    return 'r' not in guard.languages\n"
            "def c(languages):\n    return (False if set(languages) == {'r'} else None) if 'r' in languages else True\n"
            "def d(guard):\n    return 'r' in (guard.languages or ())\n"
            "def e(self):\n    return 'go' not in {family(n) for n in self.languages} | {family(self.language)}\n"
            "def f(self):\n    return any(name == 'r' for name in self.languages)\n"
            "def g(key, family):\n    return key == 'r'\n"
            "def h(section):\n    return section == 'r'\n"
            "def p(language):\n    return language == 'cpp'\n"
            "def q(family):\n    return family != 'r'\n"
            "def r(self):\n    return self.language in ('go', 'rust')\n"
            "def s(primary):\n    return primary == 'python'\n"
            "def t(key, family):\n    return key == 'r' and family != 'r'\n"
            "def u(self):\n    return any(name == 'r' for name in self.families)\n"
            "def v(files, scanning):\n    return any(f != 'python' for f in scanned_families(files, scanning))\n")
    found = _sites_of(code)
    assert set(found) == {"p", "q", "r", "s", "t", "u"}
    assert len(found["t"]) == 1  # the key's side leaves, the family's stays


def test_the_grammar_names_are_names():
    """The tree-sitter grammar names of the table (c_sharp, tsx) are names a comparison may choose by (the designer's
    queue row of answer 9; mutant: NAMES without the grammars)"""
    code = ("_WHOLE = frozenset({'swift', 'c_sharp'})\n"
            "def a(language):\n    return language == 'c_sharp'\n"
            "def b(language):\n    return language in _WHOLE\n"
            "def c(language):\n    return language in ('javascript', 'tsx')\n")
    assert set(_sites_of(code)) == {"a", "b", "c"}


def test_the_table_serves_its_language_names_as_data():
    """The designer's answer 4 of 2026-12-14: language_checks is part of the table, "the table of languages and its
    table of checks", held by its property and not by its docstring: in every module of the table (table_modules: read
    from the imports and from the property, never a list), every comparison the finder finds is data the module
    serves, built while it is imported (served_sites), and none is a branch that picks behaviour for a file at run time
    (table_branches). language_checks is named here as the claim under test: a run-time branch in it takes it out of the
    table, and this test fails whatever the list holds (mutants: `if language == "r"` in engine(); engine() calling
    _engine_cell; another module importing _engine_cell). The check of what a served value holds (refused_sites: no
    lambda, nested def or class, partial, or uncalled function of the module beside a served comparison) refuses
    nothing on this tree: a refused site would also stand in table_branches"""
    members = table_modules(PACKAGE)
    assert {"language_table.py", "language_checks.py"} <= members, (
        "the designer named language_table and language_checks as the table (his answer 4 of 2026-12-14): the rule "
        f"decides membership, and this is what must come out of it; the modules of the table are {sorted(members)}")
    assert not table_branches(PACKAGE), "a run-time branch in a module of the table"
    assert not refused_sites(PACKAGE), "a served comparison beside a function, a lambda or a partial"
    assert {module for module, _ in served_sites(PACKAGE)} <= members


def _plant(package: Path, rel: str, *lines: str) -> dict:
    """Writes a module of lines; -> the line number of each line that ends with a `# <tag>` comment"""
    path = package / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {line.rsplit("# ", 1)[1]: number for number, line in enumerate(lines, 1) if "# " in line}


def test_only_what_runs_while_the_module_is_imported_is_served_as_data(tmp_path):
    """The two places of a module of the table where a comparison is data it serves: (a) the value of an assignment
    to module-level names, outside a lambda (a generator expression only as the direct argument of a call), and (b) a
    private undecorated top-level function of the module that no other module of the package names (as an attribute,
    a string or an imported name), that its own module never names as a string, and that is only ever called from (a)
    or from another function of (b). A set the module binds at import by a served comparison, asked at run time, is a
    literal like `_GO`. Every other site is a branch at run time and is found (mutants: a helper stored in a table
    counts as called; a module-level lambda counts as (a); a module-level `if` counts as (a); a helper imported by
    another module stays (b); a decorated helper stays (b); a helper reached from a module that does not import its
    module stays (b); a set chosen at import is no literal; a helper defined twice, rebound by an import, named as a
    string in its own module or by getattr elsewhere stays (b))"""
    package = tmp_path / "pkg"
    # ROWS is no literal (list() of nothing), so that a comparison with it is one; the table imports checks, which is
    # therefore of the table whatever it holds (the strict part)
    _plant(package, "language_table.py", "from .checks import CELLS", "ROWS = list()")
    at = _plant(package, "checks.py",
                "from .language_table import ROWS",
                "CELLS = {name: _cell(name) for name in ROWS}",
                "R_CELLS = {name: 1 if name == 'r' else 0 for name in ROWS}  # comprehension",
                "def _cell(name):",
                "    return _inner(name) if name == 'go' else 0  # helper",
                "def _inner(name):",
                "    return name in ('java', 'kotlin')  # helper of a helper",
                "def engine(name):",
                "    return name == 'rust'  # public",
                "def _shared(name):",
                "    return name == 'swift'  # shared",
                "SHARED = [_shared(name) for name in ROWS]",
                "def chooses(name):",
                "    return _shared(name)",
                "def _stored(name):",
                "    return name == 'php'  # stored",
                "_HANDLERS = {'x': _stored}",
                "LATER = lambda name: name == 'cpp'  # lambda",
                "if ROWS:",
                "    FLAG = 'csharp' in ROWS  # if",
                "_FREE = (name for name in ROWS if name == 'r')  # free generator",
                "TAKEN = tuple(name for name in ROWS if name == 'r')  # consumed generator",
                "def _maker():",
                "    def inner(name):",
                "        return name == 'go'  # nested",
                "    return inner",
                "MADE = _maker()",
                "def _yields():",
                "    yield 'go' == ROWS[0]  # generator function",
                "YIELDED = tuple(_yields())",
                "def __getattr__(name):",
                "    return name == 'go'  # dunder",
                "GOT = __getattr__('go')",
                "def _unused(name):",
                "    return name == 'go'  # never called",
                "def _exported(name):",
                "    return name == 'go'  # imported elsewhere",
                "EXPORTED = _exported('go')",
                "def _reached(name):",
                "    return name == 'go'  # reached by attribute",
                "REACHED = _reached('go')",
                "class Holder:",
                "    KIND = 'go' == ROWS[0]  # class body",
                "def _register(function):",
                "    return function",
                "@_register",
                "def _decorated(name):",
                "    return name == 'go'  # decorated",
                "DECORATED = _decorated('x')",
                "def _far(name):",
                "    return name == 'go'  # reached from afar",
                "FAR = _far('x')",
                "_FAST = frozenset(name for name in ROWS if name in ('go', 'rust'))  # chosen set",
                "def fast(name):",
                "    return name in _FAST  # asked at run time",
                "_PICKED = _picked()",
                "def _picked():",
                "    return tuple(name for name in ROWS if name == 'go')  # picked by a helper",
                "def picked(name):",
                "    return name in _PICKED  # picked set asked",
                "def _twice(name):",
                "    return name == 'go'  # defined twice",
                "def _twice(name):",
                "    return 0",
                "TWICE = _twice('x')",
                "def _rebound(name):",
                "    return name == 'go'  # rebound",
                "REBOUND = _rebound('x')",
                "from os import sep as _rebound",
                "def _by_string(name):",
                "    return name == 'go'  # by string",
                "BY_STRING = _by_string('x')",
                "def run_by_string(name):",
                "    return globals()['_by_string'](name)",
                "def _by_getattr(name):",
                "    return name == 'go'  # by getattr",
                "BY_GETATTR = _by_getattr('x')",
                "import functools",
                "def _go_reader(path):",
                "    return path",
                "def _plain_reader(path):",
                "    return path",
                "READERS = {name: (_go_reader if name == 'go' else _plain_reader) for name in ROWS}  # function table",
                "def _make(name):",
                "    go = name == 'go'  # closure maker",
                "    def read(path):",
                "        return go",
                "    return read",
                "CLOSURES = {name: _make(name) for name in ROWS}",
                "def _kind(name):",
                "    flag = name == 'go'  # class maker",
                "    class Kind:",
                "        FLAG = flag",
                "    return Kind",
                "KINDS = {name: _kind(name) for name in ROWS}",
                "PARTIALS = {name: functools.partial(print, fast=name in ('go', 'rust')) for name in ROWS}  # partial",
                "LAMBDAS = {name: (lambda path: path) if name == 'go' else None for name in ROWS}  # lambda table",
                "_SORTED = sorted(name for name in ROWS if name in ('go', 'rust'))  # sorted set",
                "def sorted_fast(name):",
                "    return name in _SORTED  # sorted set asked",
                "_UNION = {name for name in ROWS if name in ('go', 'rust')} | set()  # union set",
                "def union_fast(name):",
                "    return name in _UNION  # union set asked",
                "_ALL = [(_WALRUS := frozenset(name for name in ROWS if name in ('go', 'rust'))), ROWS]  # walrus set",
                "def walrus_fast(name):",
                "    return name in _WALRUS  # walrus set asked",
                "def _build_fast():",
                "    return [name for name in ROWS if name in ('go', 'rust')]  # built by a helper",
                "_BUILT = frozenset(_build_fast())",
                "def built_fast(name):",
                "    return name in _BUILT  # built set asked",
                "GLOBALS = {name: globals()['_go_reader' if name == 'go' else '_plain_reader'] for name in ROWS}  # globals")
    _plant(package, "user.py", "from .checks import _exported", "from . import checks",
           "def run():", "    return _exported('x'), checks._reached('x'), getattr(checks, '_by_getattr')('x')")
    # far.py does not import checks: it reaches it through the package (or sys.modules)
    _plant(package, "far.py", "import pkg.language_table", "def run():", "    return pkg.checks._far('x')")
    assert {"language_table.py", "checks.py", "user.py", "far.py"} == table_modules(package)
    found = package_sites(package)
    assert found == {("checks.py", "engine"): [at["public"]], ("checks.py", "_shared"): [at["shared"]],
                     ("checks.py", "_stored"): [at["stored"]],
                     ("checks.py", "<module>"): [at["lambda"], at["if"], at["free generator"], at["function table"],
                                                 at["partial"], at["lambda table"], at["globals"]],
                     ("checks.py", "_make"): [at["closure maker"]], ("checks.py", "_kind"): [at["class maker"]],
                     ("checks.py", "_maker.inner"): [at["nested"]], ("checks.py", "_yields"): [at["generator function"]],
                     ("checks.py", "__getattr__"): [at["dunder"]], ("checks.py", "_unused"): [at["never called"]],
                     ("checks.py", "_exported"): [at["imported elsewhere"]],
                     ("checks.py", "_reached"): [at["reached by attribute"]],
                     ("checks.py", "Holder"): [at["class body"]], ("checks.py", "_decorated"): [at["decorated"]],
                     ("checks.py", "_far"): [at["reached from afar"]], ("checks.py", "fast"): [at["asked at run time"]],
                     ("checks.py", "picked"): [at["picked set asked"]], ("checks.py", "_twice"): [at["defined twice"]],
                     ("checks.py", "_rebound"): [at["rebound"]], ("checks.py", "_by_string"): [at["by string"]],
                     ("checks.py", "_by_getattr"): [at["by getattr"]],
                     ("checks.py", "sorted_fast"): [at["sorted set asked"]],
                     ("checks.py", "union_fast"): [at["union set asked"]],
                     ("checks.py", "walrus_fast"): [at["walrus set asked"]],
                     ("checks.py", "built_fast"): [at["built set asked"]]}
    assert table_branches(package) == found  # checks is the table's by the table's import: each is a branch there
    # the look's M3 (p02, p04, p05): a served comparison beside a function, a closure, a class, a partial or a lambda
    # chooses behaviour, not data: refused, and so found
    assert refused_sites(package) == {("checks.py", "<module>"): [at["function table"], at["partial"],
                                                                  at["lambda table"], at["globals"]],
                                      ("checks.py", "_make"): [at["closure maker"]],
                                      ("checks.py", "_kind"): [at["class maker"]]}
    assert served_sites(package) == {("checks.py", "<module>"): [at["comprehension"], at["consumed generator"],
                                                                 at["chosen set"], at["sorted set"], at["union set"],
                                                                 at["walrus set"]],
                                     ("checks.py", "_cell"): [at["helper"]],
                                     ("checks.py", "_build_fast"): [at["built by a helper"]],
                                     ("checks.py", "_inner"): [at["helper of a helper"]],
                                     ("checks.py", "_picked"): [at["picked by a helper"]]}


def test_the_modules_of_the_table_are_read_from_the_imports(tmp_path):
    """The modules of the table: language_table and the modules of the package it imports (followed), and, to a fixed
    point, every module that imports at least one module of the package and only modules of the table (by `from .x
    import`, `from . import x`, `from <package>.x import` or `import <package>.x`) AND shows the property: every
    comparison found in it is served. Outside them the same import-time comparison is found: the exemption is held to
    the table's modules (the source_masking._lexicon_pattern shape); a module that imports only the table but branches
    at run time is an ordinary module, its sites found and listable (the family_test_rules case of the look's M1), and
    so is one that chooses a set at import and asks it at run time (mutants: every module a member; a member is any
    module that imports the table; a module joins without the property; `import <package>.x` not read)"""
    package = tmp_path / "pkg"
    _plant(package, "language_table.py", "from .suffixes import GO", "ROWS = list()")
    shape = ["def _pattern(name):", "    return name == 'go'", "PATTERN = {name: _pattern(name) for name in ROWS}"]
    _plant(package, "suffixes.py", "ROWS = ()", *shape)
    _plant(package, "only.py", "from .language_table import ROWS", *shape)
    _plant(package, "absolute.py", "from pkg.language_table import ROWS", *shape)
    _plant(package, "second.py", "from . import only", "ROWS = only.ROWS", *shape)
    _plant(package, "other.py", "X = 1")
    _plant(package, "mixed.py", "from .language_table import ROWS", "from .other import X", *shape)
    _plant(package, "dotted.py", "from .language_table import ROWS", "import pkg.other", *shape)
    _plant(package, "alone.py", "ROWS = ()", *shape)
    _plant(package, "consumer.py", "from .suffixes import ROWS", "def chooses(name):", "    return name == 'go'")
    _plant(package, "chosen.py", "from .language_table import ROWS",
           "_FAST = frozenset(name for name in ROWS if name in ('go', 'rust'))",
           "def pick(name):", "    return 'fast' if name in _FAST else 'slow'")
    assert table_modules(package) == {"language_table.py", "suffixes.py", "only.py", "absolute.py", "second.py"}
    assert set(package_sites(package)) == {("mixed.py", "_pattern"), ("dotted.py", "_pattern"),
                                           ("alone.py", "_pattern"), ("consumer.py", "chooses"),
                                           ("chosen.py", "<module>")}
    assert not table_branches(package)


def test_a_module_the_table_imports_holds_no_run_time_branch(tmp_path):
    """language_table and what it imports (followed) are the table whatever they hold: a module with a run-time branch
    that the table starts to import makes the guard red (table_branches), and no entry of the list mends it (the
    r_records case of the look's M1: one import would make a reader and what it imports "the table"; mutant: such a
    module leaves the table instead)"""
    package = tmp_path / "pkg"
    _plant(package, "language_table.py", "from .records import RECORDS", "ROWS = list()")
    records = _plant(package, "records.py", "from .calls import CALLS", "RECORDS = 1",
                     "def read(name):", "    return name == 'r'  # records")
    calls = _plant(package, "calls.py", "CALLS = 1", "def call(name):", "    return name in ('r', 'go')  # calls")
    assert table_modules(package) == {"language_table.py", "records.py", "calls.py"}
    assert table_branches(package) == {("records.py", "read"): [records["records"]],
                                       ("calls.py", "call"): [calls["calls"]]}
