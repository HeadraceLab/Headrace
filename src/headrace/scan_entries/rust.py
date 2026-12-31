"""The Rust part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a Rust file gives,
and the Rust parse of a single file."""
from typing import List

from ..rust_symbols import (crate_visibility, is_generated_rust, module_verdicts, rust_symbols,
                            takes_part_in_duplicates as rust_takes_part_in_duplicates)
from ..file_info import FileInfo, _masked_source


def parse_rust_source(code: str) -> tuple:
    """Rust: functions at every level, the types other than associated types, and the imports (use paths with
    groups expanded and :: kept, extern crate), from rust_symbols"""
    symbols = rust_symbols(code)
    return ([function.name for function in symbols.functions], _rust_classes(symbols),
            [imported.path for imported in symbols.imports])


def gated_rust_modules(modules) -> List[list]:
    """The modules among a file's modules (rust_symbols.RustModule) that a #[cfg(...)] gates, each as [name, its
    non-test predicate, whether it or an inline module that holds it requires test (RustModule.requires_test:
    compiled in the tests only)], in source order: the mod name; declarations under a cfg or inside an inline module
    that requires test, and the inline modules under a non-test cfg; a module inside gated inline modules carries
    their predicates with its own, combined with all(...)"""
    inline = {module.name: module for module in modules if module.inline}
    gated = []
    for module in modules:
        parts = module.name.split("::")
        ancestors = [inline.get("::".join(parts[:depth])) for depth in range(1, len(parts))]
        test = module.requires_test or any(parent is not None and parent.requires_test for parent in ancestors)
        predicates = [parent.cfg for parent in ancestors if parent is not None and parent.cfg] + \
            ([module.cfg] if module.cfg else [])
        cfg = predicates[0] if len(predicates) == 1 else f"all({','.join(predicates)})" if predicates else ""
        if module.inline:
            if module.cfg:
                gated.append([module.name, cfg, test])
        elif cfg or test:
            gated.append([module.name, cfg, test])
    return gated


def top_level_names(symbols) -> List[list]:
    """The names a Rust file binds at its top level, each once as [name, visibility as written], in source order:
    its free functions, types, const and static items (container "" outside every inline module) and its modules
    (mod declarations and inline modules not inside another inline module)"""
    found = [(item.line, item.name, item.visibility) for item in list(symbols.functions) + list(symbols.types) +
             list(symbols.constants) if item.container == "" and not item.scope]
    found += [(module.line, module.name, module.visibility) for module in symbols.modules if "::" not in module.name]
    seen = set()
    names: List[list] = []
    for _, name, visibility in sorted(found, key=lambda item: item[0]):
        if (name, visibility) not in seen:
            seen.add((name, visibility))
            names.append([name, visibility])
    return names


def _rust_classes(symbols) -> List[str]:
    """The classes of a Rust file: struct, enum, union, trait and type alias declarations at every level, without
    the associated types of traits and impls"""
    return [declared.name for declared in symbols.types if declared.container not in ("trait", "trait_impl")]


class _RustEntries:
    """The Rust extraction and parse methods of ProjectScanner"""

    def _extract_rust(self, info: FileInfo, content: str) -> None:
        """Rust: functions, types, constants, imports and modules always come from the regex rules of rust_symbols
        (the ones the single-file checks read too), with or without tree-sitter, so both give the same entry:
        functions are the functions of every level in source order (free functions, methods of impl and trait
        blocks, functions in inline modules, extern blocks and other functions), top_level_functions the free
        functions at module level (inline modules included), classes the struct, enum, union, trait and type alias
        declarations (no associated types), constants the const and static items, imports the use paths (groups
        expanded, the original path of an alias, globs and :: kept, relative to the file's module) and extern crate names, modules
        the mod declarations and inline modules, gated_modules the mod name; declarations under #[cfg(...)]
        (gated_rust_modules), use_aliases the imports with an alias, import_scopes the imports inside inline modules, macros the macro_rules! definitions,
        item_macros whether the file holds an item-level macro invocation, extern_crates the extern crate statements at
        file level, exported_functions and exported_types (each as [name, the inline modules that hold it joined by ::,
        its visibility class: pub when other crates can name it, crate otherwise; rust_symbols.crate_visibility]) the
        free
        functions and types that take part in duplicate detection (rust_symbols.takes_part_in_duplicates), has_tests
        whether the file holds a #[test] function or a
        #[cfg(test)] module, generated whether it is generated (is_generated_rust). The module path and crate are
        set by build_project_map. Tree-sitter only supplies function line counts, from the line of fn to the closing
        brace (attributes excluded), through declared_function_details (name and line must both match a declaration,
        as for the other languages); every other function has a line count of 0 (unknown), and so has every function
        of a generated file, which the function length check does not cover, and every function written inside a
        macro invocation (cfg_if! and the like, which the grammar keeps as a token tree). Every Rust function is a
        leaf: a closure, and a function inside another one, count towards the lines of the function that holds them,
        and nested_functions stays empty."""
        masked = _masked_source(content, "rust")
        symbols = rust_symbols(content, masked)
        # the records of the use trees past their budget, the file's own (said where the results are built)
        info.cuts = [record._replace(file=info.path).as_entry() for record in symbols.cuts] or None
        info.functions = [function.name for function in symbols.functions]
        info.top_level_functions = [function.name for function in symbols.functions if function.top_level]
        info.classes = _rust_classes(symbols)
        info.constants = [constant.name for constant in symbols.constants]
        info.imports = [imported.path for imported in symbols.imports]
        info.import_lines = [imported.line for imported in symbols.imports]
        info.modules = [[module.name, "inline" if module.inline else "file", module.path]
                        for module in symbols.modules]
        info.has_tests = symbols.has_tests
        # The gated modules, aliases, import scopes, macros and extern crates
        self._rust_module_fields(info, symbols)
        # The verdicts of the file's inline modules, decided once for the file (rust_symbols.module_verdicts)
        verdicts = module_verdicts(symbols.modules)
        info.exported_functions = [[item.name, "::".join(item.scope), crate_visibility(item, verdicts)]
                                   for item in symbols.functions
                                   if rust_takes_part_in_duplicates(item, verdicts)]
        info.exported_types = [[item.name, "::".join(item.scope), crate_visibility(item, verdicts)]
                               for item in symbols.types if rust_takes_part_in_duplicates(item, verdicts)]
        info.generated = is_generated_rust(content)
        info.function_lines = {name: 0 for name in info.functions}
        if not self._use_tree_sitter or not symbols.functions or info.generated:
            return
        self._measure(info, content, [(function.name, function.line) for function in symbols.functions],
                      tests=[(function.name, function.line) for function in symbols.functions
                             if function.test or function.in_test_module])

    @staticmethod
    def _rust_module_fields(info: FileInfo, symbols) -> None:
        """Set the gated modules, use aliases, import scopes, macros and extern crates of a Rust file (part of
        _extract_rust)"""
        info.gated_modules = gated_rust_modules(symbols.modules) or None
        info.use_aliases = [[imported.path, imported.alias] for imported in symbols.imports
                            if imported.alias is not None] or None
        info.import_scopes = [[number, "::".join(imported.scope)] for number, imported in enumerate(symbols.imports)
                              if imported.scope] or None
        info.macros = [[macro.name, macro.exported] for macro in symbols.macros] or None
        info.item_macros = symbols.has_item_macros or None
        info.extern_crates = [list(item) for item in symbols.extern_crates] or None
        info.top_names = top_level_names(symbols)
        info.public_imports = [number for number, imported in enumerate(symbols.imports) if imported.public] or None
        info.test_imports = [number for number, imported in enumerate(symbols.imports) if imported.test] or None

    # Each language below masks comments and strings before matching, and returns (functions, classes, imports), all in source order
    def _parse_rust(self, content: str) -> tuple:
        """Rust: fn at every level, struct/enum/union/trait/type, use (brace groups and globs expanded, :: kept) and extern crate"""
        return parse_rust_source(content)
