"""The Swift part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a Swift file gives,
and the Swift parse of a single file."""
from ..swift_symbols import (swift_constant_entry, declared_members as swift_declared_members,
                             is_generated_swift, member_references as swift_member_references, parse_swift_source,
                             references as swift_references, swift_symbols,
                             takes_part_in_duplicates as swift_takes_part_in_duplicates)
from ..file_info import FileInfo, _masked_source


class _SwiftEntries:
    """The Swift extraction and parse methods of ProjectScanner"""

    def _extract_swift(self, info: FileInfo, content: str) -> None:
        """Swift: the functions, types, constants and imports always come from the regex rules of swift_symbols (the
        ones the single-file checks read too), with or without tree-sitter, so both give the same entry: functions the
        base names of every function kind in source order (init, deinit, subscript, the operator of an operator
        function, local functions; repeated for overloads), top_level_functions the free functions (file level),
        classes every type kind but extension (class, struct, enum, actor, protocol, typealias, nested ones
        included), constants the file-level and static lets and the enum cases as <Enum>.<case>
        (swift_symbols.swift_constant_entry), imports the directives as swift_symbols records them (testable:, exported:
        and the declaration prefixes such as struct:), exported_functions empty (free functions are not compared),
        exported_types the types that take part in duplicate detection (swift_symbols.takes_part_in_duplicates: no
        extension, no nested type, none of a generated file or of test code by the Swift path rule), each as [name,
        access], top_level_types every type kind but extension that no type or function holds, each as [name,
        access], gated_types those of exported_types declared under #if as [name, line, the #if stack], cuts the record
        of where the walk reached the row "#if depth" of budgets.TABLE (swift_symbols), generated
        (is_generated_swift, by content or name), referenced_names and qualified_references (swift_symbols.references:
        both None above the bound), member_calls, function_calls and implicit_members (swift_symbols.member_references:
        each None above the bound) and declared_members (swift_symbols.declared_members). There is no module field: the
        module model (swift_packages) holds every file's module. function_lines lists the functions with a body, operators left out, by base name: with tree-sitter
        each is measured from the line of its name (of the init, deinit or subscript keyword) to the end of its body
        (_measure: base name and line must both match a tree-sitter record), every other one, and every function of a
        generated file, which the function length check does not cover, has a line count of 0 (unknown). A local
        function is measured on its own and counts toward the function that holds it: every Swift function is a
        leaf."""
        masked = _masked_source(content, "swift")
        symbols = swift_symbols(content, masked)
        types = [declared for declared in symbols.types if declared.kind != "extension"]
        info.functions = [function.base for function in symbols.functions]
        info.top_level_functions = [function.base for function in symbols.functions
                                    if function.kind in ("func", "operator") and not function.container]
        info.classes = [declared.name for declared in types]
        info.constants = [swift_constant_entry(constant) for constant in symbols.constants]
        info.imports = [item.path for item in symbols.imports]
        info.import_lines = [item.line for item in symbols.imports]
        info.generated = is_generated_swift(content, info.path)
        exported = [declared for declared in types
                    if swift_takes_part_in_duplicates(declared, info.generated, info.path)]
        info.exported_functions = []
        info.exported_types = [[declared.name, declared.access] for declared in exported]
        info.top_level_types = [[declared.name, declared.access] for declared in types if not declared.nested]
        info.gated_types = [[declared.name, declared.line, [list(frame) for frame in declared.gates]]
                            for declared in exported if declared.gates] or None
        # the record of where the walk reached the row "#if depth", the file's own (line K16 Qt, C08-8)
        info.cuts = [record._replace(file=info.path).as_entry() for record in symbols.cuts] or None
        info.referenced_names, info.qualified_references = swift_references(
            content, masked, {declared.name for declared in types}, symbols)
        info.member_calls, info.function_calls, info.implicit_members = swift_member_references(masked)
        info.declared_members = swift_declared_members(symbols)
        bodies = [function for function in symbols.functions if function.has_body and function.kind != "operator"]
        info.function_lines = {function.base: 0 for function in bodies}
        if not self._use_tree_sitter or not bodies or info.generated:
            return
        self._measure(info, content, [(function.base, function.line) for function in bodies])

    def _parse_swift(self, content: str) -> tuple:
        """Swift: the base names of every function kind, every type kind but extension, and the imports as the
        entries record them; see swift_symbols"""
        return parse_swift_source(content)
