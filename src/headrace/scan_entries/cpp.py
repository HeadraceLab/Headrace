"""The C++ part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a C++ file gives,
and the C++ parse of a single file."""
from ..cpp_symbols import (cpp_constant_entry, cpp_symbols, is_generated_cpp,
                           measured_functions as cpp_measured_functions,
                           takes_part_in_duplicates as cpp_takes_part_in_duplicates)
from ..languages import is_cpp_header, is_cpp_part
from ..source_walk import is_cpp_vendored_path
from ..c_family import _parse_c_family
from ..file_info import FileInfo


def _type_key(declared) -> str:
    """The key a C++ type takes part in duplicate detection under: its qualified name, with its template parameter
    count for a template (part of _extract_cpp)"""
    return declared.qualified if declared.template is None else f"{declared.qualified}<{declared.template}>"


def _function_key(function) -> str:
    """The key a C++ function takes part under: its name for C linkage, its qualified name otherwise (part of
    _extract_cpp)"""
    return function.name if function.linkage == "C" else function.qualified


class _CppEntries:
    """The C++ extraction and parse methods of ProjectScanner"""

    def _extract_cpp(self, info: FileInfo, content: str) -> None:
        """C++: the functions, types, constants and includes always come from the regex rules of cpp_symbols (the
        ones the single-file checks read too), with or without tree-sitter, so both give the same entry: functions the
        names of every function kind but section in source order (constructors, destructors with their ~, operators,
        conversions and tests by the name the recognizer gives them; repeated for overloads), top_level_functions the
        free functions (kind function, every linkage), classes every type name (aliases and concepts included),
        constants as cpp_symbols.cpp_constant_entry writes them, imports the include paths with their prefix (local:,
        system:), namespace the first namespace path the file opens, exported_types and exported_functions the
        records that take part in duplicate detection (cpp_symbols.takes_part_in_duplicates), gated_types and
        gated_functions those of them declared under #if, include_kinds the kind, line and #if stack of each include,
        generated, is_header, part_of, test_macros and vendored, cuts the records of where the walk reached a row of
        budgets.TABLE ("#if depth", "qualified segments"; cpp_symbols). function_lines lists every record
        with a body but a section: with tree-sitter each is measured from the line of its name to the end of its body (_measure: name
        and line must both match a tree-sitter record; a test is matched by its head's macro and line and recorded
        under its name, Suite.Name), every other one, and every function of a generated file, which the function
        length check does not cover, has a line count of 0 (unknown). Lambdas, local classes and sections count toward
        the function that holds them: every C++ function is a leaf."""
        symbols = cpp_symbols(content)
        functions = [function for function in symbols.functions if function.kind != "section"]
        info.functions = [function.name for function in functions]
        info.top_level_functions = [function.name for function in functions if function.kind == "function"]
        info.classes = [declared.name for declared in symbols.types]
        info.constants = [cpp_constant_entry(constant) for constant in symbols.constants]
        info.imports = [item.path for item in symbols.includes]
        info.import_lines = [item.line for item in symbols.includes]
        info.include_kinds = [[item.kind, item.line, [list(frame) for frame in item.gates]]
                              for item in symbols.includes]
        info.namespace = symbols.namespaces[0] if symbols.namespaces else ""
        # Generated, header, part, test macros and vendored
        self._cpp_file_kind(info, content, functions)
        types = [declared for declared in symbols.types
                 if cpp_takes_part_in_duplicates(declared, info.generated, info.path)]
        exported = [function for function in functions
                    if cpp_takes_part_in_duplicates(function, info.generated, info.path)]

        info.exported_types = [[_type_key(declared), declared.linkage] for declared in types]
        info.exported_functions = [[_function_key(function), function.parameters, function.linkage]
                                   for function in exported]
        info.gated_types = [[_type_key(declared), declared.line, [list(frame) for frame in declared.gates]]
                            for declared in types if declared.gates] or None
        info.gated_functions = [[_function_key(function), function.parameters, function.line,
                                 [list(frame) for frame in function.gates]]
                                for function in exported if function.gates] or None
        # the records of where the walk reached a row of the table (#if depth, qualified segments), the file's own
        # (said where the results are built)
        info.cuts = [record._replace(file=info.path).as_entry() for record in symbols.cuts] or None
        measured = cpp_measured_functions(functions)
        info.function_lines = {name: 0 for _, _, name in measured}
        if not self._use_tree_sitter or not measured or info.generated:
            return
        self._measure(info, content, [(key, line) for key, line, _ in measured],
                      {(key, line): name for key, line, name in measured if key != name},
                      tests=[(function.name, function.line) for function in functions if function.kind == "test"])

    @staticmethod
    def _cpp_file_kind(info: FileInfo, content: str, functions) -> None:
        """Set whether a C++ file is generated, a header, a part (and of which stem), its test macros and whether it is
        vendored (part of _extract_cpp)"""
        info.generated = is_generated_cpp(content, info.path)
        info.is_header = is_cpp_header(info.path)
        name = info.path.replace("\\", "/").rsplit("/", 1)[-1]
        stem = name.rsplit(".", 1)[0]
        info.part_of = stem[:-4] if stem.endswith("-inl") else stem if is_cpp_part(info.path) else ""
        info.test_macros = sum(1 for function in functions if function.kind == "test")
        info.vendored = is_cpp_vendored_path(info.path)

    def _parse_cpp(self, content: str) -> tuple:
        """C++: function definitions, prototypes, member functions and constructors/destructors, class/struct/union/enum with a class body, #include"""
        return _parse_c_family(content, "cpp")
