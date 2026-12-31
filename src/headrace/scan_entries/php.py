"""The PHP part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a PHP file gives,
and the PHP parse of a single file."""
from ..php_symbols import (php_constant_entry, is_generated_php, php_symbols,
                           takes_part_in_duplicates as php_takes_part_in_duplicates)
from ..file_info import FileInfo, _masked_source


# --- PHP: the recognizer lives in php_symbols, which the checks use too ---
def parse_php_source(code: str) -> tuple:
    """PHP (functions, classes, imports), names only, each in source order (see php_symbols): named functions at
    every level, the class, interface, trait and enum declarations, the use imports (\\ kept, groups expanded, the
    kind as a function: or const: prefix) and the includes with a literal path, relative to the file"""
    symbols = php_symbols(code)
    return ([function.name for function in symbols.functions], [declared.name for declared in symbols.types],
            [imported.path for imported in symbols.imports])


class _PhpEntries:
    """The PHP extraction and parse methods of ProjectScanner"""

    def _extract_php(self, info: FileInfo, content: str) -> None:
        """PHP: the namespace, functions, types, constants and imports always come from the regex rules of
        php_symbols (the ones the single-file checks read too), with or without tree-sitter, so both give the same
        entry: namespace is the first namespace the file declares (empty for the global namespace), functions the
        named functions of every level in source order (free functions, methods of every class-like type and of
        anonymous classes, named functions inside functions; no closure or arrow function), top_level_functions the
        free functions, classes the class, interface, trait and enum declarations (no anonymous class), constants
        the namespace-level constants, defines and class constants (php_symbols.php_constant_entry; enum cases sit there
        too, as Enum::Case, recorded with kind case), imports the use
        imports (\\ kept, groups expanded, aliases dropped, function: and const: for those kinds) and the includes
        with a literal path (./x.php, ../x.php) in source order, exported_functions and exported_types (each as
        [name, namespace]) the free functions and types that take part in duplicate detection
        (php_symbols.takes_part_in_duplicates), generated whether the file is generated (is_generated_php), cuts the
        records of the use statements longer than the limit of a statement, which record nothing (budgets.TABLE,
        "php statements").
        Tree-sitter only supplies function line counts through declared_function_report (name and line must both
        match a declaration, as for the other languages); every other function has a line count of 0 (unknown), and
        so has every function of a generated file, which the function length check does not cover. An abstract or
        interface method has no body and no line count: it is in functions, not in function_lines, and not
        measured. Closures and arrow functions count towards the function that holds them, and so does a named
        function inside another one, which is measured on its own as well: every PHP function is a leaf, and
        nested_functions stays empty."""
        masked = _masked_source(content, "php")
        symbols = php_symbols(content, masked)
        # the records of the use statements past the limit of a statement, the file's own (said where the results are
        # built)
        info.cuts = [record._replace(file=info.path).as_entry() for record in symbols.cuts] or None
        info.namespace = symbols.namespace
        info.functions = [function.name for function in symbols.functions]
        info.top_level_functions = [function.name for function in symbols.functions if function.top_level]
        info.classes = [declared.name for declared in symbols.types]
        info.constants = [php_constant_entry(constant) for constant in symbols.constants]
        info.imports = [imported.path for imported in symbols.imports]
        info.import_lines = [imported.line for imported in symbols.imports]
        info.exported_functions = [[function.name, function.namespace] for function in symbols.functions
                                   if php_takes_part_in_duplicates(function, info.path)]
        info.exported_types = [[declared.name, declared.namespace] for declared in symbols.types
                               if php_takes_part_in_duplicates(declared, info.path)]
        info.generated = is_generated_php(content)
        bodies = [function for function in symbols.functions if function.has_body]
        info.function_lines = {function.name: 0 for function in bodies}
        if not self._use_tree_sitter or not bodies or info.generated:
            return
        self._measure(info, content, [(function.name, function.line) for function in bodies])

    def _parse_php(self, content: str) -> tuple:
        """PHP: named functions, class/interface/trait/enum, use (groups expanded, \\ kept) and the includes"""
        return parse_php_source(content)
