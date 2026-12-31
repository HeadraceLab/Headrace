"""The shared header of the C# recognizer tests: the helpers that read the functions, types and usings
csharp_symbols records (split out of tests/test_csharp_symbols.py for it and its parts)."""
from headrace.csharp_symbols import csharp_symbols


def _functions(code):
    return [(f.name, f.line, f.kind, f.container, f.owner) for f in csharp_symbols(code).functions]


def _types(code):
    return [(t.name, t.line, t.kind, t.arity, t.container, t.owner) for t in csharp_symbols(code).types]


def _usings(code):
    return [(u.path, u.name, u.kind, u.alias, u.global_) for u in csharp_symbols(code).usings]
