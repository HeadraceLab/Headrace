"""The shared header of the C++ recognizer tests: the helpers that read the functions, names and types
cpp_symbols records, and the outer function that must still be recorded after each shape (split out
of tests/test_cpp_symbols.py for it and its parts)."""
from headrace.cpp_symbols import cpp_symbols


def _functions(code):
    return [(f.name, f.kind) for f in cpp_symbols(code).functions]


def _names(code):
    return [f.name for f in cpp_symbols(code).functions]


def _types(code):
    return [(t.name, t.kind) for t in cpp_symbols(code).types]


def _function(code, name):
    return next(f for f in cpp_symbols(code).functions if f.name == name)


AFTER = "\nvoid after() {}\n"
