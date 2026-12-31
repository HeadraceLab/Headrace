"""The C# part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a C# file gives,
and the C# parse of a single file."""
from ..csharp_projects import (top_level_types as csharp_top_level_types, using_aliases as csharp_using_aliases,
                               using_scopes as csharp_using_scopes)
from ..csharp_symbols import (clr_name, csharp_constant_entry, csharp_symbols, is_generated_csharp,
                              parse_csharp_source, referenced_names as csharp_referenced_names,
                              takes_part_in_duplicates as csharp_takes_part_in_duplicates,
                              type_visibility as csharp_type_visibility)
from ..file_info import FileInfo, _masked_source


class _CsharpEntries:
    """The C# extraction and parse methods of ProjectScanner"""

    def _extract_csharp(self, info: FileInfo, content: str) -> None:
        """C#: the namespace, functions, types, constants and usings always come from the regex rules of csharp_symbols
        (the ones the single-file checks read too), with or without tree-sitter, so both give the same entry: namespace
        is the first namespace the file declares (empty for the global namespace), functions every function kind in
        source order (methods, constructors, destructors as ~Name, operators as operator+ and the like, local
        functions), top_level_functions empty (C# has no free functions), classes every type kind (class, struct,
        record, record struct, interface, enum, delegate, nested types included), constants the const fields as
        Type.Name (csharp_constant_entry), imports the using directives as csharp_symbols records them (static:
        and global: prefixes, an alias as its target name), exported_functions empty and exported_types the types that
        take part in duplicate detection (csharp_symbols.takes_part_in_duplicates: no nested, partial or file-local type,
        none of a generated file or of a test file by the C# path rule), each as [the CLR name with the arity suffix of
        a generic type, namespace, public or internal (csharp_symbols.type_visibility)], generated whether the file is
        generated (is_generated_csharp, by its content or its name), referenced_names the upper-case names the file uses
        (csharp_symbols.referenced_names; none above the bound), top_level_types the qualified names of the types no
        other type holds, partial ones included (csharp_projects.top_level_types), use_aliases the using aliases whose
        target is a name, each as [path, alias] (csharp_projects.using_aliases), import_scopes the usings written inside
        a namespace (a block, or after a file-scoped namespace), each as [its index in imports, the enclosing
        namespace] (csharp_projects.using_scopes: a using holding global:: is left out; None when there is none),
        which the project index tries as prefixes of the using; the project index resolves the usings through them.
        enum_members holds each enum as [qualified name (with its holding types), [member names]] (None for none).
        Tree-sitter only supplies function line counts through declared_function_report (name and line must both match a
        declaration, as for the other languages) for the functions with a body, operators left out; every other function
        has a line count of 0 (unknown), and so has every function of a generated file, which the function length check
        does not cover. A local function is measured on its own and counts toward the function that holds it: every C#
        function is a leaf, and nested_functions stays empty."""
        masked = _masked_source(content, "csharp")
        symbols = csharp_symbols(content, masked)
        info.namespace = symbols.namespace
        info.functions, info.top_level_functions = [function.name for function in symbols.functions], []
        info.classes = [declared.name for declared in symbols.types]
        info.constants = [csharp_constant_entry(constant) for constant in symbols.constants]
        recorded = [using for using in symbols.usings if using.path]
        info.imports = [using.path for using in recorded]
        info.import_lines = [using.line for using in recorded]
        info.import_scopes = csharp_using_scopes(symbols, content, masked) or None
        info.generated = is_generated_csharp(content, info.path)
        info.exported_functions = []
        info.exported_types = [[clr_name(declared), declared.namespace, csharp_type_visibility(declared)]
                               for declared in symbols.types
                               if csharp_takes_part_in_duplicates(declared, info.generated, info.path)]
        info.referenced_names = csharp_referenced_names(content, masked, symbols)
        info.top_level_types = csharp_top_level_types(symbols)
        info.use_aliases = csharp_using_aliases(symbols)
        info.enum_members = [[".".join(part for part in (declared.namespace, declared.holders, declared.name) if part),
                              list(declared.members)] for declared in symbols.types if declared.kind == "enum"] or None
        bodies = [function for function in symbols.functions if function.has_body and function.kind != "operator"]
        info.function_lines = {function.name: 0 for function in bodies}
        if not self._use_tree_sitter or not bodies or info.generated:
            return
        self._measure(info, content, [(function.name, function.line) for function in bodies])

    def _parse_csharp(self, content: str) -> tuple:
        """C#: every function kind (methods, constructors, destructors as ~Name, operators as operator+, local
        functions), every type kind, and the using directives as the entries record them (static: and global:
        prefixes, aliases by their target); see csharp_symbols"""
        return parse_csharp_source(content)
