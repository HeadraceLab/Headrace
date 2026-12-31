"""
Rust symbols - the regex recognizer for Rust declarations, imports, modules and tests

One recognizer serves the scan (the files entries of scanner.ProjectScanner) and the single-file checks (naming, the
test-file check, generated files), with or without tree-sitter, so both always see the same names, as go_symbols and
jvm_symbols do. Everything is matched on the masked source (source_masking.mask_source: line, block and doc comments
blanked, nested block comments to their outer end, the contents of string, byte-string, raw-string and char literals
blanked, lifetimes and labels kept as code, attributes kept, a lone CR read as a line break), so look-alike text in
comments and strings is never a symbol.

The source is walked once, item position by item position (the start of the file, and after each ;, { and } at the
level of a block), with a stack of the blocks it is in, so each item knows what holds it:

- functions: fn at every level (module level, inline mod blocks, impl and trait blocks, extern blocks, other
  functions), with the pub / pub(crate) / pub(super) / pub(in path) visibility and the const, async, unsafe, extern
  "ABI" modifiers; the line recorded is the line of the name, which is the line of fn as rustfmt writes it (never
  an attribute line before it);
- types: struct, enum, union, trait and type aliases (associated types in traits and impls included, marked by their
  container); constants: const NAME and static NAME (static mut, and lazy_static's static ref, too);
- imports: use paths with groups expanded to one path each, self in a group naming its prefix, the original path
  kept with its as alias beside it, globs and :: kept, pub use included; extern crate x (as y); inside an inline
  module, self and super are rewritten so that each path is relative to the file's own module;
- macros: the macro_rules! definitions (with #[macro_export]), and whether a macro is invoked at item level;
- modules: mod name; declarations and inline mod name { ... } blocks, with their #[path = "..."];
- tests: #[test] functions (and the test attributes of async runtimes: tokio::test and the like) and #[cfg(test)]
  modules;
- the attributes written on each item, and the lints #[allow(...)] / #[expect(...)] name on the item, on an
  enclosing item, inside an enclosing block (#![allow(...)]), or for the whole file (#![allow(...)] at its top).

The bodies of structs, enums and unions, macro_rules! definitions and the initializers of const and static items
are skipped: they declare nothing these records hold. Module paths follow the file layout (module_path), the crate is
the package name of the nearest Cargo.toml (cargo_package_name, rust_locations).
"""
import re
from typing import Dict, Iterable, List, Optional, Tuple

# Only source_masking and the Rust modules split out of this one: checkers.base asks this module whether a file is
# generated, so it imports nothing from the checkers
from .source_masking import _head, line_at, mask_source, newline_offsets  # noqa: F401  (kept from before the split)
from .rust_syntax import (  # noqa: F401  (re-exported: moved to rust_syntax)
    RustConstant, RustFunction, RustImport, RustMacro, RustModule, RustSymbols, RustType, _ANGLES, _SELF_TYPE,
    _SIGNATURE_TOKEN, _WHERE, _impl_header, _matching_bracket, _modifiers, _normalize_visibility, _relative_to_file,
    _signature_end, _strip_generics)
from .rust_cfg import (  # noqa: F401  (re-exported: moved to rust_cfg)
    _CFG_COMBINATORS, _CFG_STRING, _CFG_TOKEN, _DOCTEST, _PLATFORM_KEY, _PLATFORM_WORDS, _SCOPE_DEPTH, _cfg_call,
    _cfg_names_test, _cfg_parts, _platform_value, cfg_mutually_exclusive, cfg_requires_test, is_doctest_cfg)
from .rust_attributes import (  # noqa: F401  (re-exported: moved to rust_attributes)
    _ATTRIBUTE_NAME, _CFG_SPACE, _LINT_LIST, _PATH_VALUE, _TEST_ATTRIBUTES, _attribute_info, cfg_predicate)
from .rust_walk import (  # noqa: F401  (re-exported: moved to rust_walk)
    _ALIAS, _ATTRIBUTE_START, _EXTERN_BLOCK, _Frame, _ITEM, _MACRO_CALL, _MODIFIERS, _NAME, _SPACE, _STATEMENT_LIMIT,
    _TOKEN, _VISIBILITY, _expand_use, _skip_to, rust_symbols)
from .rust_lints import (  # noqa: F401  (re-exported: moved to rust_lints)
    CARGO_MANIFEST, _FILE_LINTS, _FILE_LINTS_LIMIT, _LINT_WALK_LIMIT, _TARGET_DIRS, _TOML_NAME, _TOML_PATH,
    _TOML_SECTION, _TOML_TABLE, _candidate_roots, _chain_lints, _crate_of, _file_lints, _layout_lints,
    _manifest_targets, _module_of, _package_of, _read_manifest, _target_module, cargo_package_name, crate_root_of,
    module_allowed_lints, module_path, normalize_crate_name, rust_locations)


# ---------- lints ----------

# The lint groups that hold the naming lints: a group allowed allows each of its lints
_LINT_GROUPS = {"nonstandard_style": ("non_snake_case", "non_camel_case_types", "non_upper_case_globals"),
                "warnings": ("non_snake_case", "non_camel_case_types", "non_upper_case_globals")}


def allows(allowed: Iterable[str], lint: str) -> bool:
    """Whether the lints allowed (as recorded in allowed) cover lint, directly or through a group
    (nonstandard_style, warnings)"""
    for name in allowed:
        if name == lint or lint in _LINT_GROUPS.get(name, ()):
            return True
    return False


# ---------- the walk ----------


_FOR = re.compile(r"\bfor\b")


# ---------- duplicate detection ----------

# The visibilities of the items that take part in duplicate detection: what other modules can see
_DUPLICATE_VISIBILITIES = frozenset({"pub", "pub(crate)", "pub(super)"})


class ModuleVerdicts:
    """The two verdicts of the inline modules of one file, for the items they hold: whether an item inside them can
    take part in duplicate detection (every inline module that holds it pub, pub(crate) or pub(super), none under
    #[cfg(doctest)]), and whether it is "pub" all the way (every inline module that holds it declared pub). Made by
    module_verdicts once per file; its owner is the caller that walks the file's items (the scan entry, the
    duplicate check), and it lives for that walk only, never kept per process. Its size: one entry per inline
    module path and per prefix of one (a path holds at most _SCOPE_DEPTH + 1 names)."""
    __slots__ = ("_known",)

    def __init__(self, known: Dict[Tuple[str, ...], Tuple[bool, bool]]):
        self._known = known

    def of(self, scope: Iterable[str]) -> Tuple[bool, bool]:
        """(takes part, pub all the way) for an item whose inline modules are scope, outermost first. A scope that no
        module of the file names in full is decided by the longest prefix that one does: the names below it are no
        inline module of the file, and an inline module the file does not hold decides nothing"""
        path = tuple(scope)
        while path not in self._known:
            path = path[:-1]
        return self._known[path]


def module_verdicts(modules: Iterable[RustModule] = ()) -> ModuleVerdicts:
    """The verdicts of a file's modules (RustSymbols.modules) for duplicate detection, decided once per file: one pass
    over the modules builds the table of the inline ones by path, then one pass over the table's keys decides each
    prefix of each path once, from the outermost prefix in, so a parent is decided before its children; each from the
    prefix above it and the module of that path. The work is in step with the modules (K7, row N-70; it was items x
    modules). The module of a path is the last inline module written under it, the one a table by name kept before"""
    by_path = {tuple(module.name.split("::")): module for module in modules if module.inline}
    known: Dict[Tuple[str, ...], Tuple[bool, bool]] = {(): (True, True)}
    for path in by_path:
        for depth in range(1, len(path) + 1):
            prefix = path[:depth]
            if prefix in known:
                continue
            takes, public = known[prefix[:-1]]
            module = by_path.get(prefix)
            if module is not None:
                takes = takes and module.visibility in _DUPLICATE_VISIBILITIES and not is_doctest_cfg(module.cfg)
                public = public and module.visibility == "pub"
            known[prefix] = (takes, public)
    return ModuleVerdicts(known)


# A file with no inline module (the verdicts when none are given): what module_verdicts decides for no module
_NO_MODULES = module_verdicts(())


def takes_part_in_duplicates(item, verdicts: Optional[ModuleVerdicts] = None) -> bool:
    """Whether a RustFunction or RustType takes part in duplicate detection (the one rule of files[].exported_functions,
    files[].exported_types and the check): a free function or a type at module level (inline modules included; no
    method, no function inside a function, no associated type) declared pub, pub(crate) or pub(super), not inside a
    #[cfg(test)] module, not under #[cfg(doctest)], and for a function not a test (#[test] and the like). verdicts are
    the file's module verdicts (module_verdicts(RustSymbols.modules), made once per file): an item inside an inline
    module that is not pub, pub(crate) or pub(super), or that is under #[cfg(doctest)], takes no part (no other
    module can name it)"""
    if item.container != "" or item.visibility not in _DUPLICATE_VISIBILITIES or item.in_test_module:
        return False
    if getattr(item, "test", False) or is_doctest_cfg(cfg_predicate(item.attributes)):
        return False
    return not item.scope or (verdicts or _NO_MODULES).of(item.scope)[0]


def crate_visibility(item, verdicts: Optional[ModuleVerdicts] = None) -> str:
    """The visibility class of an item that takes part in duplicate detection: "pub" when other crates can name it
    (declared pub, and every inline module of the file that holds it pub as well), "crate" otherwise (pub(crate),
    pub(super), or inside an inline module that is not pub: it stays within its crate). verdicts are the file's
    module verdicts, as for takes_part_in_duplicates"""
    if item.visibility != "pub":
        return "crate"
    if item.scope and not (verdicts or _NO_MODULES).of(item.scope)[1]:
        return "crate"
    return "pub"


# ---------- generated files ----------

# The marker comments of generated files within the first GENERATED_HEADER_LINES lines: @generated (the marker
# rustfmt, cargo and prost-build write: "This file is @generated by prost-build.") and DO NOT EDIT in any case
GENERATED_HEADER_LINES = 20
_GENERATED_MARKER = re.compile(r"@generated\b|do\s+not\s+edit", re.IGNORECASE)


def is_generated_rust(code: str) -> bool:
    """Whether a Rust file is generated: a comment within its first 20 lines holds @generated or DO NOT EDIT (any
    case). Text in string literals is no marker. Such a file is not written by hand, so naming, file length,
    function length and the test-file check do not apply to it (core.GENERATED_FILE_SKIPS)."""
    head = _head(code or "", GENERATED_HEADER_LINES)
    comments: List[Tuple[int, int]] = []
    mask_source(head, "rust", comments)
    return any(_GENERATED_MARKER.search(head, start, end) for start, end in comments)


# ---------- module paths and crates ----------


