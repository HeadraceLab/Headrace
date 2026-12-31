"""The Java and Kotlin part of the project scanner (a mixin of ProjectScanner): the symbols, imports and entries a Java and Kotlin file gives,
and the Java and Kotlin parse of a single file."""
from ..jvm_symbols import (is_generated_jvm, jvm_symbols, kotlin_file_facade, kotlin_jvm_name, referenced_names,
                           takes_part_in_duplicates)
from ..c_family import _parse_c_family
from ..file_info import FileInfo, _masked_source


# --- Kotlin (and Java): the recognizer lives in jvm_symbols, which the checks use too ---
def parse_kotlin_source(code: str) -> tuple:
    """Kotlin (functions, classes, imports), names only, each in source order (see jvm_symbols)"""
    symbols = jvm_symbols(code, "kotlin")
    return ([f.name for f in symbols.functions], [t.name for t in symbols.types],
            [i.name for i in symbols.imports])


class _JvmEntries:
    """The Java and Kotlin extraction and parse methods of ProjectScanner"""

    def _extract_jvm(self, info: FileInfo, content: str) -> None:
        """Java and Kotlin: the package, functions, types and imports always come from the regex rules of
        jvm_symbols (the ones the naming check reads too), with or without tree-sitter, so both give the same entry:
        package is the declared package (empty when there is none), functions are the functions in source order
        (Java methods and constructors of every type, Kotlin fun declarations at every level), top_level_functions the
        Kotlin package-level functions (none for Java), top_level_properties the Kotlin package-level properties (val
        and var, const val included; none for Java), classes the types of every level (Kotlin type aliases included),
        top_level_types the types no other type encloses, file_facade the class Kotlin compiles the top-level
        functions and properties into (empty when there are none, and for Java), generated whether the file is
        generated (is_generated_jvm), imports the imports as written (static and aliases dropped, wildcards kept),
        referenced_names, for a file with a wildcard import, the names it uses (jvm_symbols.referenced_names).
        The source is masked once for the symbols and the file facade. Tree-sitter only supplies function line
        counts, from the line of the name to the end of the function (annotations excluded), through
        declared_function_details (name and line must both match a declaration, as for JS/TS and Go); every other
        function has a line count of 0 (unknown), and so has every function of a generated file, which the function
        length check does not cover. A Java method is a leaf (lambdas and anonymous classes count toward it); a
        Kotlin fun that holds named local functions is a container, with its nested_functions and own_function_lines.
        """
        masked = _masked_source(content, info.language)
        symbols = jvm_symbols(content, info.language, masked)
        info.package = symbols.package
        info.functions = [function.name for function in symbols.functions]
        info.classes = [declared.name for declared in symbols.types]
        info.imports = [imported.name for imported in symbols.imports]
        info.import_lines = [imported.line for imported in symbols.imports]
        info.top_level_functions = [function.name for function in symbols.functions if function.top_level]
        info.top_level_properties = [declared.name for declared in symbols.properties if declared.top_level]
        info.top_level_types = [declared.name for declared in symbols.types if declared.top_level]
        info.exported_types = [declared.name for declared in symbols.types
                               if takes_part_in_duplicates(declared, info.language)]
        info.exported_functions = [[function.name, function.receiver] for function in symbols.functions
                                   if takes_part_in_duplicates(function, info.language)]
        info.file_facade = ""
        if info.language == "kotlin" and (info.top_level_functions or info.top_level_properties):
            info.file_facade = kotlin_file_facade(info.path, kotlin_jvm_name(content, masked))
        info.generated = is_generated_jvm(content, info.language)
        info.referenced_names = (referenced_names(content, info.language, masked)
                                 if any(name.endswith(".*") for name in info.imports) else None)
        info.function_lines = {name: 0 for name in info.functions}
        if not self._use_tree_sitter or not symbols.functions or info.generated:
            return
        self._measure(info, content, [(function.name, function.line) for function in symbols.functions])

    def _parse_java(self, content: str) -> tuple:
        """Java: methods and constructors, class/interface/enum/record/@interface, import (including static and wildcards)"""
        return _parse_c_family(content, "java")

    def _parse_kotlin(self, content: str) -> tuple:
        """Kotlin: fun (including extension functions and generic functions), class/interface/object, import (including wildcards; aliases removed)"""
        return parse_kotlin_source(content)
