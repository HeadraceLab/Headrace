"""What the C++ recognizer (cpp_symbols.py) decides from a file's path and text alone: test code (design 2.7), the
functions and types that take part in duplicates (design 2.9), generated files (design 2.8), and the header/source
pairs (CppPairs, design 2.7). Split out of cpp_symbols.py unchanged; cpp_symbols re-exports every name."""

import fnmatch
import re
from typing import Dict, Iterable, List, Optional, Tuple

from .language_table import CPP_TEST_DIRS  # (re-exported: moved to language_table)
from .source_masking import _LINE_BREAK, _head, mask_source
from .cpp_records import CppFunction, CppType


# The entry points: no naming finding, no duplicate, and a file whose bodies are all entry points needs no test
CPP_ENTRY_POINTS = frozenset({"main", "wmain", "WinMain", "wWinMain", "DllMain"})


# ---------- test code (design 2.7) ----------

# The test directories (CPP_TEST_DIRS): the table of languages holds them, as init proposes them for the family
# (FamilyRow.test_dir_names), and this module re-exports them
CPP_TEST_STEMS = ("{stem}_test", "{stem}Test", "{stem}_tests", "{stem}Tests", "test_{stem}", "{stem}_unittest",
                  "{stem}-test", "unit-{stem}")
_CPP_TEST_STEM = re.compile(r"(?:.+_test|.+Test|.+_tests|.+Tests|test_.+|.+_unittest|.+-test|unit-.+)")
# The directories whose files are no test code, need no test and take no part in duplicates (samples, examples and
# benchmarks are usually programs of their own)
CPP_UNTESTED_DIRS = frozenset({"benchmark", "benchmarks", "bench", "examples", "example", "fuzz", "samples"})
CPP_TEST_INCLUDE_PREFIXES = ("gtest/", "gmock/", "catch2/", "doctest/", "boost/test/")
CPP_TEST_INCLUDE_NAMES = frozenset({"catch.hpp", "catch_amalgamated.hpp", "doctest.h", "gtest.h"})


def _parts(path: str) -> List[str]:
    return [part for part in str(path).replace("\\", "/").split("/") if part not in ("", ".")]


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0] if "." in name else name


def is_cpp_test_path(path: str) -> bool:
    """Whether a C++ file is test code by its path: a directory component named test, tests, testing, unittest,
    unittests or gtest at any depth (without regard to case), or a stem matching CPP_TEST_STEMS (case-sensitively,
    the stem non-empty: foo_test, FooTest, foo_tests, FooTests, test_foo, foo_unittest, foo-test, unit-foo)"""
    parts = _parts(path)
    if not parts:
        return False
    if any(part.lower() in CPP_TEST_DIRS for part in parts[:-1]):
        return True
    return bool(_CPP_TEST_STEM.fullmatch(_stem(parts[-1])))


def is_cpp_untested_path(path: str) -> bool:
    """Whether a C++ file lies below a directory of CPP_UNTESTED_DIRS (benchmark, benchmarks, bench, examples,
    example, fuzz, samples)"""
    return any(part in CPP_UNTESTED_DIRS for part in _parts(path)[:-1])


def includes_test_framework(imports: Iterable[str]) -> bool:
    """Whether one of the include paths (as the scan entry records them, local:x or system:x) names a test
    framework: a path starting with gtest/, gmock/, catch2/, doctest/ or boost/test/, or a base name catch.hpp,
    catch_amalgamated.hpp, doctest.h or gtest.h"""
    for item in imports or ():
        path = str(item).split(":", 1)[-1]
        if path.startswith(CPP_TEST_INCLUDE_PREFIXES) or path.rsplit("/", 1)[-1] in CPP_TEST_INCLUDE_NAMES:
            return True
    return False


def is_cpp_test_file(path: str, entry: Optional[Dict] = None) -> bool:
    """Whether a C++ file is test code: by its path (is_cpp_test_path), or by its content (the scan entry, or any
    mapping with test_macros and imports): a test head (test_macros > 0), or an include of a test framework
    (includes_test_framework)"""
    if is_cpp_test_path(path):
        return True
    if not entry:
        return False
    return int(entry.get("test_macros") or 0) > 0 or includes_test_framework(entry.get("imports") or ())


# ---------- duplicates (design 2.9) ----------

_DUPLICATE_TYPE_KINDS = frozenset({"class", "struct", "union", "enum", "enum class", "typealias", "concept"})


def takes_part_in_duplicates(record, generated: bool = False, path: str = "") -> bool:
    """Whether a record takes part in duplicate detection (exported_types, exported_functions and the check): never
    for a generated file, test code by the path rule (the content rule applies when the scan builds its results), a
    vendored file, a file below a CPP_UNTESTED_DIRS directory, or a part; never a record with linkage internal, a
    nested type, a specialization, an entry point (main, wmain, WinMain, wWinMain, DllMain) or a function whose name
    a macro makes (macro_name: the macro text is no name the one-definition rule sees); a type of any kind
    otherwise; a function only when it is a free function or an out-of-line method with a body and linkage
    external or C (declarations, in-class definitions, inline, constexpr, consteval, template and static functions
    take no part: the one-definition rule allows or requires their repetition)"""
    if generated:
        return False
    if path:
        name = _parts(path)[-1] if _parts(path) else ""
        lowered = name.lower()
        if is_cpp_test_path(path) or is_cpp_untested_path(path) or _vendored(path) \
                or lowered.endswith((".ipp", ".inl", ".tpp", ".tcc")) or _stem(name).endswith("-inl"):
            return False
    if isinstance(record, CppType):
        return record.kind in _DUPLICATE_TYPE_KINDS and record.linkage != "internal" and not record.nested \
            and not record.specialization
    if isinstance(record, CppFunction):
        # record.specialization is defence in depth: an explicit specialization is a template, so its linkage is
        # inline and the linkage rule below already leaves it out (tdd 12, an equivalent mutant)
        if record.kind in ("test", "section") or record.name in CPP_ENTRY_POINTS or record.specialization \
                or record.macro_name:
            return False
        if not record.has_body or record.linkage not in ("external", "C"):
            return False
        return record.kind in ("function", "operator", "conversion") and not record.container \
            or record.out_of_line
    return False


def _vendored(path: str) -> bool:
    """source_walk.is_cpp_vendored_path (imported here, not at the top: this module imports only source_masking at
    load time); no copy of the list is kept (tdd round 2, A08)"""
    from .source_walk import is_cpp_vendored_path
    return is_cpp_vendored_path(path)


# ---------- generated files (design 2.8) ----------

GENERATED_HEADER_LINES = 20
GENERATED_ANY_CASE_LINES = 5
_GENERATED_ANY_CASE = re.compile(r"DO NOT EDIT|@generated|auto-generated|autogenerated|automatically generated",
                                 re.IGNORECASE)
_GENERATED_CAPITALS = re.compile(r"DO NOT EDIT|@generated|AUTO-GENERATED|AUTO GENERATED|AUTOGENERATED|"
                                 r"AUTOMATICALLY GENERATED")
_GENERATED_AT_START = re.compile(r"[Gg]enerated by")
_GENERATED_ANYWHERE = re.compile(r"This file was generated|All changes made in this file will be lost|"
                                 r"Meta Object Compiler")
_GENERATED_TOOL_LINE = re.compile(r"^(?=.*\b(?:protoc|flex|bison)\b)(?=.*[Gg]enerated).*$", re.MULTILINE)
_COMMENT_LEAD = re.compile(r"[ \t]*(?://+|/\*+|\*+(?!/))?[ \t]*")
GENERATED_NAME_SUFFIXES = (".pb.h", ".pb.cc", ".grpc.pb.h", ".grpc.pb.cc", ".generated.h", ".generated.cpp",
                           ".ragel.cc", ".ragel.cpp", ".ragel.h", ".tab.c", ".tab.cc", ".tab.h", ".tab.hh")
GENERATED_NAMES = frozenset({"lex.yy.c", "lex.yy.cc"})
_MOC_LINE = "Meta Object Compiler"
_UIC_LINE = "Form generated from reading UI file"


def _starts_with_generated_marker(text: str) -> bool:
    block = text.startswith("/*")
    for number, line in enumerate(_LINE_BREAK.split(text)):
        if number and not block:
            break
        lead = _COMMENT_LEAD.match(line).end()
        if _GENERATED_AT_START.match(line, lead):
            return True
    return False


def is_generated_cpp(code: str, path: str = "") -> bool:
    """Whether a C++ file is generated: by its name, without regard to case (.pb.h, .pb.cc, .grpc.pb.h, .grpc.pb.cc,
    .generated.h, .generated.cpp, .ragel.cc, .ragel.cpp, .ragel.h, .tab.c, .tab.cc, .tab.h, .tab.hh, lex.yy.c,
    lex.yy.cc, qrc_*.cpp, and moc_*.cpp or ui_*.h only with moc's or uic's line within the first 20 lines); by its
    path (an amalgamation: below a root single_include/, or *_amalgamated.*, *-all.cc, *-all.cpp, *-all.h,
    *-all.hpp); or by a comment within its first 20 lines: DO NOT EDIT, @generated, auto-generated, autogenerated or
    automatically generated (in any case within the first 5 lines, in capitals within the 20), AUTO GENERATED (in
    capitals within the 20, as json's bundled doctest.h writes it), Generated by or
    generated by at the start of a comment's text, This file was generated, All changes made in this file will be
    lost or Meta Object Compiler anywhere in a comment, or protoc, flex or bison on a comment line that also holds
    generated or Generated. Text in strings is no marker."""
    code = code or ""
    head = _head(code, GENERATED_HEADER_LINES)
    if path:
        name = _parts(path)[-1] if _parts(path) else ""
        lowered = name.lower()
        if lowered.endswith(GENERATED_NAME_SUFFIXES) or lowered in GENERATED_NAMES:
            return True
        if lowered.startswith("qrc_") and lowered.endswith(".cpp"):
            return True
        if lowered.startswith("moc_") and lowered.endswith(".cpp") and _MOC_LINE in head:
            return True
        if lowered.startswith("ui_") and lowered.endswith(".h") and _UIC_LINE in head:
            return True
        if _vendored(path) and (len(_parts(path)) > 1 and _parts(path)[0] == "single_include"
                                or any(fnmatch.fnmatchcase(name, pattern) for pattern in
                                       ("*_amalgamated.*", "*-all.cc", "*-all.cpp", "*-all.h", "*-all.hpp"))):
            return True
    if "/" not in head:
        return False
    first_lines = len(_head(head, GENERATED_ANY_CASE_LINES))
    comments: List[Tuple[int, int]] = []
    mask_source(head, "cpp", comments)
    for start, end in comments:
        text = head[start:end]
        if start < first_lines and _GENERATED_ANY_CASE.search(head, start, min(end, first_lines)):
            return True
        if _GENERATED_CAPITALS.search(text) or _starts_with_generated_marker(text):
            return True
        if _GENERATED_ANYWHERE.search(text) or _GENERATED_TOOL_LINE.search(text):
            return True
    return False


# ---------- the header/source pair (design 2.7, R25, R34) ----------

_SOURCE_SUFFIXES = (".cpp", ".cc", ".cxx", ".c++", ".cp", ".cppm", ".ixx")
_HEADER_SUFFIXES = (".hpp", ".hh", ".hxx", ".h++", ".h")
_SOURCE_ROOTS = ("src", "source", "lib")


class CppPairs:
    """The header/source pairs of a set of project-relative paths (content-only: the paths alone decide). The source
    of a header with stem s is (1) the source with stem s in the header's directory, else (2) the source at the path
    with the nearest ancestor component named include replaced by src, source or lib in that order (the prefix before
    it kept), and when that fails with the component after include dropped too (include/fmt/format.h ->
    src/format.cc; googlemock/include/gmock/x.h -> googlemock/src/x.cc), else (3) the unique source with stem s below
    a root src, source or lib; several candidates at a step give none. A source's header is the header whose source
    it is. Built once from the paths with a stem index, so each lookup is constant time"""

    def __init__(self, paths: Iterable[str]):
        by_directory: Dict[Tuple[str, str], List[str]] = {}
        below_roots: Dict[str, List[str]] = {}
        headers: List[str] = []
        for path in paths:
            path = str(path).replace("\\", "/")
            directory, _, name = path.rpartition("/")
            stem, dot, suffix = name.rpartition(".")
            if not dot:
                continue
            suffix = "." + suffix.lower()
            if suffix in _SOURCE_SUFFIXES:
                by_directory.setdefault((directory, stem), []).append(path)
                if path.split("/", 1)[0] in _SOURCE_ROOTS and "/" in path:
                    below_roots.setdefault(stem, []).append(path)
            elif suffix in _HEADER_SUFFIXES:
                headers.append(path)
        self._pairs: Dict[str, str] = {}
        for header in headers:
            source = self._source_of(header, by_directory, below_roots)
            if source is not None:
                self._pairs[header] = source
                # A source claimed by two headers (foo.h and foo.hpp) pairs with the first only
                self._pairs.setdefault(source, header)

    @staticmethod
    def _source_of(header: str, by_directory, below_roots) -> Optional[str]:
        directory, _, name = header.rpartition("/")
        stem = name.rpartition(".")[0]

        def unique(found):
            return found[0] if found and len(found) == 1 else None

        found = by_directory.get((directory, stem))
        if found:
            return unique(found)
        parts = directory.split("/") if directory else []
        if "include" in parts:
            at = len(parts) - 1 - parts[::-1].index("include")
            prefix, rest = parts[:at], parts[at + 1:]
            for tail in (rest, rest[1:]) if rest else (rest,):
                for root in _SOURCE_ROOTS:
                    found = by_directory.get(("/".join(prefix + [root] + tail), stem))
                    if found:
                        return unique(found)
        return unique(below_roots.get(stem))

    def pair_of(self, path: str) -> Optional[str]:
        """The header of a source or the source of a header, or None"""
        return self._pairs.get(str(path).replace("\\", "/"))
