"""The R part of the project scanner (a mixin of ProjectScanner): the symbols, imports, lengths and R fields an R
file gives, from Headrace's own reader (r_symbols) with or without tree-sitter."""
from ..file_info import FileInfo, _CONTENT_RANGES, _note_ranges, record_definitions
from ..masking_r import mask_r_path
from ..r_packages import package_import
from ..r_symbols import is_generated_r, r_dispatchers, r_generic_names, r_symbols, r_test_framework


def r_imports(symbols) -> list:
    """The imports of an R entry in line order, each once: source:<path> for a literal source, source:<dir>/ for a
    directory source (tar_source of a directory and the directory loaders), source:? for a source of a path that is
    not literal, package:<name> for library, require, requireNamespace and loadNamespace, package:<name>::<member>
    for pkg::member and package:<name>:::<member> for pkg:::member (the family index resolves the member; an
    unresolved reference stays the package)"""
    return list(_r_import_records(symbols))


def _r_import_records(symbols) -> dict:
    """{import text: the line of its first statement}, in line order (r_imports)"""
    found = []
    for source in symbols.sources:
        if source.path is None:
            text = "source:?"
        else:
            text = "source:" + (source.path.rstrip("/") + "/" if source.directory else source.path)
        found.append((source.line, text))
    for package in symbols.packages:
        found.append((package.line, package_import(package)))
    found.sort(key=lambda item: item[0])
    records: dict = {}
    for line, text in found:
        records.setdefault(text, line)
    return records


def r_import_lines(symbols) -> list:
    """The line of each import r_imports gives, parallel to it: that of its first statement"""
    return list(_r_import_records(symbols).values())


class _RScan:
    """The R extraction method of ProjectScanner"""

    def _extract_r(self, info: FileInfo, content: str) -> None:
        """R: functions every named function in source order (functions, R6 and Reference class methods, S4
        definitions by their literal names), top_level_functions the top-level ones of kind function or generic,
        classes the R6, Reference, S4 and S7 class names, imports as r_imports gives them, generated
        (is_generated_r), and the R fields of FileInfo. function_lines holds each name's longest range by brace
        matching on the masked text (0 for a generated file, which the length check does not cover); every function
        is a leaf (a nested function counts toward its holder and is measured on its own). A document (.Rmd, .rmd,
        .qmd in any case) is read in its R chunks only; its lines stay the file's own."""
        comments = []
        masked = mask_r_path(content, info.path, comments)
        found = getattr(_CONTENT_RANGES, "found", None)
        if found is not None:
            found.masked = masked
        symbols = r_symbols(content, info.path, masked=masked, comments=comments)
        functions = symbols.functions
        info.functions = [function.name for function in functions]
        info.top_level_functions = [function.name for function in functions
                                    if function.top_level and function.kind in ("function", "generic")]
        info.classes = [item.name for item in symbols.classes]
        info.imports, info.import_lines = r_imports(symbols), r_import_lines(symbols)
        info.generated = is_generated_r(content, info.path)
        info.function_lines = {function.name: 0 for function in functions}
        if not info.generated:
            definitions = {}
            for function in functions:
                definitions.setdefault(function.name, []).append((function.line, function.lines, function.lines))
                info.function_lines[function.name] = max(info.function_lines[function.name], function.lines)
            record_definitions(info, definitions)
            dispatchers = r_dispatchers(content, symbols, info.path, masked)  # no part in the body hashes
            _note_ranges([(function.name, function.line, function.lines) for function in functions
                          if (function.name, function.line) not in dispatchers])
        info.r_defines = [[item.name, item.line, item.value_kind] for item in symbols.assignments]
        info.r_free_names = None if symbols.free_names is None else [list(item) for item in symbols.free_names]
        info.r_saves = [[item.kind, item.path, list(item.names), item.line] for item in symbols.saves]
        info.r_loads = [[item.kind, item.path, item.line] for item in symbols.loads]
        info.r_opaque_from = symbols.opaque_from
        info.r_document = symbols.document
        info.r_test_framework = r_test_framework(info.path, symbols)
        info.r_s3_registrations = [list(item) for item in symbols.s3_registrations]
        info.r_generics = r_generic_names(content, symbols, info.path, masked)
