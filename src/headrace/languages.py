"""
Languages - source file extensions per language

The registry of the languages shared by the scanner (which files are collected and how each is parsed) and the
checkers (which language a file is checked in): the language names, families, titles and extensions, derived from the
rows of the table of languages (language_table, with language_checks and the extension constants of
language_suffixes, which this module re-exports). It depends on nothing else in Headrace, so the scanner and the
checkers can both use it without depending on each other.
"""

import contextlib
import contextvars
import fnmatch
from typing import Iterable, Optional, Tuple, Union

from .language_suffixes import (  # noqa: F401  (re-exported: the extension constants moved to language_suffixes)
    PYTHON_SUFFIXES, JAVASCRIPT_SUFFIXES, TYPESCRIPT_SUFFIXES, JS_TS_SUFFIXES, MINIFIED_JS_SUFFIXES,
    GO_SUFFIXES, RUST_SUFFIXES, PHP_SUFFIXES, CSHARP_SUFFIXES, CSPROJ_SUFFIX, SWIFT_SUFFIXES, SWIFT_MANIFEST,
    SWIFT_MANIFEST_VARIANTS, XCODE_PROJECT_FILE, CPP_SOURCE_SUFFIXES, CPP_HEADER_SUFFIXES, CPP_PART_SUFFIXES,
    CPP_MODULE_SUFFIXES, CPP_SUFFIXES, CPP_MARKER_SUFFIXES, CPP_SHARED_SUFFIXES, JVM_SUFFIXES,
    JVM_LANGUAGE_OF_SUFFIX, R_SOURCE_SUFFIXES, R_DOCUMENT_SUFFIXES, R_SUFFIXES)
# The table of languages, one row per language: the registry's names below are derived from its rows
from .language_table import EXTENSION_ORDER, FAMILY_ROW as _FAMILY_ROW, ROW as _ROW, ROWS as _ROWS, family_row

# The languages of the two families of more than one language (the family rows js and jvm)
JS_TS_LANGUAGES = _FAMILY_ROW["js"].languages
JVM_LANGUAGES = _FAMILY_ROW["jvm"].languages

# The extensions of each project language's own source files (each row's extensions: JS and TS share theirs, and so do
# Java and Kotlin), in the table's EXTENSION_ORDER
EXTENSION_MAP = {name: set(_ROW[name].extensions) for name in EXTENSION_ORDER}


def is_swift_manifest(name: str) -> bool:
    """Whether a file (a name or a path) is a Swift package manifest: its base name equals Package.swift or matches
    Package@swift-*.swift, case-sensitively as SwiftPM reads them. A manifest is no source file: it is not scanned
    and gets no checks"""
    base = str(name).replace("\\", "/").rsplit("/", 1)[-1]
    return base == SWIFT_MANIFEST or fnmatch.fnmatchcase(base, SWIFT_MANIFEST_VARIANTS)


def is_family_manifest(family, name) -> bool:
    """Whether a file (a name or a path) is a build manifest of the family whose name ends in one of its source
    extensions (the family row's source_named_manifests, matched case-sensitively against the base name: Swift's
    Package.swift and Package@swift-*.swift, as is_swift_manifest reads them); False for every family without such
    manifests and for a value outside the table"""
    row = family_row(family)
    if row is None or not row.source_named_manifests:
        return False
    base = str(name).replace("\\", "/").rsplit("/", 1)[-1]
    return any(fnmatch.fnmatchcase(base, pattern) for pattern in row.source_named_manifests)


def _lower_suffix(path: str) -> str:
    base = str(path).replace("\\", "/").rsplit("/", 1)[-1]
    return "." + base.rsplit(".", 1)[-1].lower() if "." in base else ""


def is_cpp_header(path: str) -> bool:
    """Whether a file (a name or a path) is a C++ header by its extension (CPP_HEADER_SUFFIXES, in any case)"""
    return _lower_suffix(path) in CPP_HEADER_SUFFIXES


def is_cpp_part(path: str) -> bool:
    """Whether a file is a C++ part by its extension (CPP_PART_SUFFIXES: .ipp, .inl, .tpp, .tcc, in any case): a file
    a header includes, never compiled alone"""
    return _lower_suffix(path) in CPP_PART_SUFFIXES


def is_cpp_module_unit(path: str) -> bool:
    """Whether a file is a C++20 module unit by its extension (CPP_MODULE_SUFFIXES: .cppm, .ixx, in any case)"""
    return _lower_suffix(path) in CPP_MODULE_SUFFIXES


def is_r_document(path) -> bool:
    """Whether a file (a name or a path) is an R Markdown or Quarto document by its extension (R_DOCUMENT_SUFFIXES, in
    any case): only its R chunks are code. masking_r reads it from here and offers it as masking_r.is_r_document"""
    return _lower_suffix(path) in _R_DOCUMENT_SUFFIXES_LOWER


_R_DOCUMENT_SUFFIXES_LOWER = frozenset(suffix.lower() for suffix in R_DOCUMENT_SUFFIXES)


def is_minified_js(path: str) -> bool:
    """Whether path names a minified JavaScript file (MINIFIED_JS_SUFFIXES, in any case): generated code, which the scan
    does not collect and the checks leave alone"""
    return path.rsplit("/", 1)[-1].lower().endswith(MINIFIED_JS_SUFFIXES)


def language_family(language: Optional[str]) -> Optional[str]:
    """The language family of a language: js for JavaScript and TypeScript, jvm for Java and Kotlin; every other
    language is a family of its own (None stays None): the row's family in the table of languages; a value outside the
    table is returned as it is"""
    row = _ROW.get(language) if isinstance(language, str) else None
    return language if row is None else row.family


def family_suffixes(family: str) -> set:
    """The extensions of the source files of every language in a family (EXTENSION_MAP of each language whose
    language_family is family): .java and .kt for jvm, .go for go"""
    return set().union(*(suffixes for language, suffixes in EXTENSION_MAP.items()
                         if language_family(language) == family))


def family_marker_suffixes(family: str) -> set:
    """The extensions whose files confirm a family's marker and count for detection (detection and
    detected_languages): the family row's marker_suffixes (the R scripts alone for r: a directory of documents marks
    no project, design M8), or the family_suffixes of a family whose row names none; an empty set for a value outside
    the table"""
    row = family_row(family)
    return family_suffixes(family) if row is None or row.marker_suffixes is None else set(row.marker_suffixes)


def note_suffixes(family: str) -> set:
    """The extensions whose files get the family's outside-project note in a project of another family:
    family_marker_suffixes without CPP_SHARED_SUFFIXES (.h and the C++ parts get no note; nor does an R document,
    which is written for other languages too)"""
    return family_marker_suffixes(family) - set(CPP_SHARED_SUFFIXES)


def family_language(suffix: str, project_language: Union[str, Iterable[str]]) -> Optional[str]:
    """The language a file with this (lower-case) extension is parsed and checked in, when the extension belongs to
    the own source files of the project language, or of one language of a set of them (a string, or an iterable of
    names): within the jvm family the language the extension names (.java is java, .kt is kotlin, whichever of the
    two the project is), otherwise that language; None for any other extension"""
    for language in language_names(project_language):
        if suffix in EXTENSION_MAP.get(language, ()):
            return JVM_LANGUAGE_OF_SUFFIX.get(suffix, language)
    return None


def language_names(languages: Union[str, Iterable[str]]) -> Tuple[str, ...]:
    """A language or a set of them as a tuple of names, the primary first (a string is a set of one)"""
    return (languages,) if isinstance(languages, str) else tuple(languages)


def languages_text(languages) -> str:
    """The project languages as the reports of the command line and the MCP server's log line write them: "typescript
    (primary), go" (one language: its name)"""
    names = tuple(languages)
    return names[0] if len(names) < 2 else f"{names[0]} (primary), {', '.join(names[1:])}"


def scan_extensions(languages: Union[str, Iterable[str]]) -> set:
    """The extensions a scan collects for a project language or a set of them (a string, or an iterable of names): the
    Python and JS/TS extensions always (a project may hold both side by side), plus the own extensions of each
    language named (their union: no suffix belongs to two families). These are exactly the files that single-file
    checks treat as code (checkers.base.language_for_path)."""
    names = language_names(languages)
    return set(PYTHON_SUFFIXES) | set(JS_TS_SUFFIXES) | set().union(*(EXTENSION_MAP.get(name, ()) for name in names))


# The language names a user can give (--language, HEADRACE_LANGUAGE, the rules key language), in the order the help
# lists them
LANGUAGE_NAMES = tuple(row.name for row in _ROWS)
# The language families, the program's own names (language_family), in the order of the languages: the keys of the
# section languages of a rules file and every name a user reads or writes for a family (designer's answer E1)
FAMILY_NAMES = tuple(dict.fromkeys(language_family(language) for language in LANGUAGE_NAMES))
# The language names that are not their family's name: reserved for rules below the family, not read (design 0.3,
# section 4; answer E1)
RESERVED_FAMILY_NAMES = tuple(name for name in LANGUAGE_NAMES if name not in FAMILY_NAMES)
# The name of each language as an output writes it
LANGUAGE_TITLES = {row.name: row.title for row in _ROWS}


def family_of_path(path: str) -> Optional[str]:
    """The family whose source files have the path's extension (each extension belongs to one family), None for
    any other path"""
    suffix = "." + path.rsplit("/", 1)[-1].rsplit(".", 1)[-1] if "." in path.rsplit("/", 1)[-1] else ""
    return next((family for family in FAMILY_NAMES if suffix in family_suffixes(family)
                 or suffix.lower() in family_suffixes(family)), None)


def family_label(family: str) -> str:
    """A family as every output meant for a person names it, the one rule (the designer's third reply, D3 point 11;
    R3-17; Part B 1): a family of one language by its plain name (python, go, rust, php, csharp, swift, cpp, r), a
    family of several as "<family> = <languages>", joined by " + " (js = JavaScript + TypeScript, jvm = Java + Kotlin)"""
    held = [LANGUAGE_TITLES[name] for name in LANGUAGE_NAMES if language_family(name) == family]
    if _MAIN_LABELS.get():  # main's rule: the plain name only where it says what the family holds
        return family if len(held) == 1 and held[0].casefold() == family.casefold() else f"{family} = {' + '.join(held)}"
    return family if len(held) <= 1 else f"{family} = {' + '.join(held)}"


# Main's labels (cpp = C++, csharp = C#), read only while the MCP instructions find the lines main sent, which they
# place first (the designer's invariant; the lead's ruling on the review of Part B 1)
_MAIN_LABELS = contextvars.ContextVar("headrace_main_family_labels", default=False)


@contextlib.contextmanager
def main_family_labels():
    """family_label by main's rule while the block runs (in this context only)"""
    token = _MAIN_LABELS.set(True)
    try:
        yield
    finally:
        _MAIN_LABELS.reset(token)


SHOWN_NAME_CHARS = 40


def _shown(name: str) -> str:
    """An unknown name as the messages show it: cut to its first SHOWN_NAME_CHARS characters followed by ... (a length
    rule), quoted as written (visible.shown_value) and escaped once by visible, so the message stays one line (class
    E: no repr, which doubled a backslash and swapped the quotes of a name with an apostrophe)"""
    from .visible import shown_value, visible
    return visible(shown_value(name if len(name) <= SHOWN_NAME_CHARS else name[:SHOWN_NAME_CHARS] + "..."))


# What a language value takes: the one place that says it (a name of LANGUAGE_NAMES, or a list of them); the messages
# of a wrong value say it once, then what was given (language_problem; queue row LW-1, the lead's ruling of 2026-12-02)
ONE_LANGUAGE = f"a language name ({', '.join(LANGUAGE_NAMES)})"  # what an argument of one language takes
LANGUAGE_TAKES = f"a language name ({', '.join(LANGUAGE_NAMES)}) or a list of them"


# What the sentence adds for a list element that holds a comma (["python, go"]): a list element is one name (LW-2)
EACH_ITS_OWN = " (each language is an entry of its own)"


def language_problem(given: str, takes: str = LANGUAGE_TAKES, joined: bool = False) -> str:
    """The one sentence of a wrong language value at every entry point (the rules file, rules check, the Python API,
    --language, HEADRACE_LANGUAGE; queue rows LW-1 and LW-2): what the key or argument takes, then what was given, and
    for a list element that holds several names (joined) that each language is an entry of its own. An empty value
    names no language and is not said here: --language refuses it in a sentence of its own (cli._language_option),
    and the other entry points but rules_for_language detect the languages"""
    return f"language should be {takes}, not {given}" + (EACH_ITS_OWN if joined else "")


class LanguageValueError(ValueError):
    """A language value refused; given says what was given ("a number", "'cobol'", "a list holding a number") and
    sentence is the one sentence of the wrong value (language_problem), which is also the message: the rules file's
    warning, the error of rules check, the Python API and --language say it alike"""

    def __init__(self, given: str, takes: str = LANGUAGE_TAKES, joined: bool = False):
        self.given, self.sentence = given, language_problem(given, takes, joined)
        super().__init__(self.sentence)


def unknown_language(name: str, takes: str = LANGUAGE_TAKES, listed: bool = False,
                     joined: bool = False) -> LanguageValueError:
    """The error of a name that is not a language name, the one builder for every entry point: the name as written
    (_shown), "a list holding" it when it is an element of a list (listed), and with joined the words that each
    language is an entry of its own (a list element that holds a comma)"""
    shown = _shown(name)
    return LanguageValueError(f"a list holding {shown}" if listed else shown, takes, joined)


def wrong_value(value, takes: str = LANGUAGE_TAKES, held: bool = False) -> LanguageValueError:
    """The error of a value of another type than a name: given is what the value is (visible.value_kind), or with held
    "a list holding" what it is ([5] gives "language should be <takes>, not a list holding a number")"""
    from .visible import value_kind
    return LanguageValueError(f"a list holding {value_kind(value)}" if held else value_kind(value), takes)


def normalize_languages(value) -> Tuple[str, ...]:
    """The languages a value names, in its order: None, a comma-separated string (each name stripped and lower-cased)
    or a list or tuple of names, each element ONE name (an element that holds a comma is refused: queue row LW-2); a
    name given twice counts once, at its first place. An empty result means "detect the languages". A name not in
    LANGUAGE_NAMES, an element that holds a comma, or a value of another type raises LanguageValueError (the one
    sentence, language_problem), a ValueError whose given says what was given"""
    if value is None:
        return ()
    listed = isinstance(value, (list, tuple))
    if isinstance(value, str):
        items = value.split(",")
    elif listed:
        items = list(value)
    else:
        raise wrong_value(value)
    names = []
    for item in items:
        if not isinstance(item, str):
            raise wrong_value(item, held=True)
        if listed and "," in item:
            raise unknown_language(item, listed=True, joined=True)
        name = item.strip().lower()
        if not name:
            continue
        if name not in LANGUAGE_NAMES:
            raise unknown_language(name, listed=listed)
        if name not in names:
            names.append(name)
    return tuple(names)
