"""The skipped-check notes of the core checker: the function length notes by language label and by the reason
tree-sitter cannot measure a file, the notes of a file outside the project language, of a Swift package manifest, of a
gitignored, generated or minified file, the three functions that build the function length and duplicate body
notes, and the notes of a check that read code whose brackets or quoting do not close (unclosed_note, AZL-31)."""
from .checkers.duplication import LANGUAGE_LABELS
from . import tree_sitter_parser
from .language_checks import CELLS, TREE_SITTER
from .language_table import OWN
from .visible import count_noun
from .checkers.base import Unmeasured  # noqa: F401  (the "could not measure" notes; defined there, rework B3-9)


# Skipped-check notes for the function length of JS/TS, Go, Java, Kotlin, Rust, PHP, C# and Swift files, by language
# label and by the reason tree-sitter cannot measure a file. Each note is written out in full (the documents quote
# them); the Go, Java, Kotlin, Rust, PHP, C# and Swift notes read as the JS/TS notes with the language label changed
FUNCTION_LENGTH_SKIPS = {
    "JavaScript/TypeScript": {
        tree_sitter_parser.NOT_INSTALLED: ("function length for JavaScript/TypeScript (install the tree-sitter extra: "
                                           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force "
                                           "or uv tool install)"),
        tree_sitter_parser.TOO_LARGE: "function length for JavaScript/TypeScript (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
        tree_sitter_parser.TIMED_OUT: "function length for JavaScript/TypeScript (tree-sitter timed out on this file)",
        tree_sitter_parser.OVER_MEMORY: ("function length for JavaScript/TypeScript (tree-sitter exceeded its memory "
                                         "limit on this file)"),
        tree_sitter_parser.ANSWER_TOO_LARGE: ("function length for JavaScript/TypeScript (the tree-sitter worker's "
                                              "answer for this file came to more than its limit)"),
        tree_sitter_parser.WORKER_FAILED: ("function length for JavaScript/TypeScript (the tree-sitter worker process "
                                           "failed on this file)"),
        tree_sitter_parser.GRAMMAR_MISSING: ("function length for JavaScript/TypeScript (the tree-sitter worker process "
                                             "has no usable grammar for this file)"),
        tree_sitter_parser.WORKER_DISABLED: ("function length for JavaScript/TypeScript (tree-sitter worker disabled "
                                             "after repeated failures)"),
        # With the number of functions in place of {count} ("1 function", "3 functions")
        tree_sitter_parser.UNREADABLE: ("function length for JavaScript/TypeScript (tree-sitter could not read "
                                        "{count} functions of this file)"),
    },
    "Go": {
        tree_sitter_parser.NOT_INSTALLED: ("function length for Go (install the tree-sitter extra: "
                                           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force "
                                           "or uv tool install)"),
        tree_sitter_parser.TOO_LARGE: "function length for Go (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
        tree_sitter_parser.TIMED_OUT: "function length for Go (tree-sitter timed out on this file)",
        tree_sitter_parser.OVER_MEMORY: "function length for Go (tree-sitter exceeded its memory limit on this file)",
        tree_sitter_parser.ANSWER_TOO_LARGE: ("function length for Go (the tree-sitter worker's answer for this file "
                                              "came to more than its limit)"),
        tree_sitter_parser.WORKER_FAILED: "function length for Go (the tree-sitter worker process failed on this file)",
        tree_sitter_parser.GRAMMAR_MISSING: ("function length for Go (the tree-sitter worker process has no usable "
                                             "grammar for this file)"),
        tree_sitter_parser.WORKER_DISABLED: ("function length for Go (tree-sitter worker disabled after repeated "
                                             "failures)"),
        # With the number of functions in place of {count} ("1 function", "3 functions")
        tree_sitter_parser.UNREADABLE: ("function length for Go (tree-sitter could not read {count} functions of "
                                        "this file)"),
    },
    "Java": {
        tree_sitter_parser.NOT_INSTALLED: ("function length for Java (install the tree-sitter extra: "
                                           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force "
                                           "or uv tool install)"),
        tree_sitter_parser.TOO_LARGE: "function length for Java (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
        tree_sitter_parser.TIMED_OUT: "function length for Java (tree-sitter timed out on this file)",
        tree_sitter_parser.OVER_MEMORY: ("function length for Java (tree-sitter exceeded its memory limit on this "
                                         "file)"),
        tree_sitter_parser.ANSWER_TOO_LARGE: ("function length for Java (the tree-sitter worker's answer for this file "
                                              "came to more than its limit)"),
        tree_sitter_parser.WORKER_FAILED: ("function length for Java (the tree-sitter worker process failed on this "
                                           "file)"),
        tree_sitter_parser.GRAMMAR_MISSING: ("function length for Java (the tree-sitter worker process has no usable "
                                             "grammar for this file)"),
        tree_sitter_parser.WORKER_DISABLED: ("function length for Java (tree-sitter worker disabled after repeated "
                                             "failures)"),
        # With the number of functions in place of {count} ("1 function", "3 functions")
        tree_sitter_parser.UNREADABLE: ("function length for Java (tree-sitter could not read {count} functions of "
                                        "this file)"),
    },
    "Kotlin": {
        tree_sitter_parser.NOT_INSTALLED: ("function length for Kotlin (install the tree-sitter extra: "
                                           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force "
                                           "or uv tool install)"),
        tree_sitter_parser.TOO_LARGE: "function length for Kotlin (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
        tree_sitter_parser.TIMED_OUT: "function length for Kotlin (tree-sitter timed out on this file)",
        tree_sitter_parser.OVER_MEMORY: ("function length for Kotlin (tree-sitter exceeded its memory limit on this "
                                         "file)"),
        tree_sitter_parser.ANSWER_TOO_LARGE: ("function length for Kotlin (the tree-sitter worker's answer for this "
                                              "file came to more than its limit)"),
        tree_sitter_parser.WORKER_FAILED: ("function length for Kotlin (the tree-sitter worker process failed on this "
                                           "file)"),
        tree_sitter_parser.GRAMMAR_MISSING: ("function length for Kotlin (the tree-sitter worker process has no usable "
                                             "grammar for this file)"),
        tree_sitter_parser.WORKER_DISABLED: ("function length for Kotlin (tree-sitter worker disabled after repeated "
                                             "failures)"),
        # With the number of functions in place of {count} ("1 function", "3 functions")
        tree_sitter_parser.UNREADABLE: ("function length for Kotlin (tree-sitter could not read {count} functions of "
                                        "this file)"),
    },
    "Rust": {
        tree_sitter_parser.NOT_INSTALLED: ("function length for Rust (install the tree-sitter extra: "
                                           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force "
                                           "or uv tool install)"),
        tree_sitter_parser.TOO_LARGE: "function length for Rust (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
        tree_sitter_parser.TIMED_OUT: "function length for Rust (tree-sitter timed out on this file)",
        tree_sitter_parser.OVER_MEMORY: ("function length for Rust (tree-sitter exceeded its memory limit on this "
                                         "file)"),
        tree_sitter_parser.ANSWER_TOO_LARGE: ("function length for Rust (the tree-sitter worker's answer for this file "
                                              "came to more than its limit)"),
        tree_sitter_parser.WORKER_FAILED: ("function length for Rust (the tree-sitter worker process failed on this "
                                           "file)"),
        tree_sitter_parser.GRAMMAR_MISSING: ("function length for Rust (the tree-sitter worker process has no usable "
                                             "grammar for this file)"),
        tree_sitter_parser.WORKER_DISABLED: ("function length for Rust (tree-sitter worker disabled after repeated "
                                             "failures)"),
        # With the number of functions in place of {count} ("1 function", "3 functions")
        tree_sitter_parser.UNREADABLE: ("function length for Rust (tree-sitter could not read {count} functions of "
                                        "this file)"),
    },
    "PHP": {
        tree_sitter_parser.NOT_INSTALLED: ("function length for PHP (install the tree-sitter extra: "
                                           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force "
                                           "or uv tool install)"),
        tree_sitter_parser.TOO_LARGE: "function length for PHP (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
        tree_sitter_parser.TIMED_OUT: "function length for PHP (tree-sitter timed out on this file)",
        tree_sitter_parser.OVER_MEMORY: ("function length for PHP (tree-sitter exceeded its memory limit on this "
                                         "file)"),
        tree_sitter_parser.ANSWER_TOO_LARGE: ("function length for PHP (the tree-sitter worker's answer for this file "
                                              "came to more than its limit)"),
        tree_sitter_parser.WORKER_FAILED: ("function length for PHP (the tree-sitter worker process failed on this "
                                           "file)"),
        tree_sitter_parser.GRAMMAR_MISSING: ("function length for PHP (the tree-sitter worker process has no usable "
                                             "grammar for this file)"),
        tree_sitter_parser.WORKER_DISABLED: ("function length for PHP (tree-sitter worker disabled after repeated "
                                             "failures)"),
        # With the number of functions in place of {count} ("1 function", "3 functions")
        tree_sitter_parser.UNREADABLE: ("function length for PHP (tree-sitter could not read {count} functions of "
                                        "this file)"),
    },
    "C#": {
        tree_sitter_parser.NOT_INSTALLED: ("function length for C# (install the tree-sitter extra: "
                                           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force "
                                           "or uv tool install)"),
        tree_sitter_parser.TOO_LARGE: "function length for C# (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
        tree_sitter_parser.TIMED_OUT: "function length for C# (tree-sitter timed out on this file)",
        tree_sitter_parser.OVER_MEMORY: ("function length for C# (tree-sitter exceeded its memory limit on this "
                                         "file)"),
        tree_sitter_parser.ANSWER_TOO_LARGE: ("function length for C# (the tree-sitter worker's answer for this file "
                                              "came to more than its limit)"),
        tree_sitter_parser.WORKER_FAILED: ("function length for C# (the tree-sitter worker process failed on this "
                                           "file)"),
        tree_sitter_parser.GRAMMAR_MISSING: ("function length for C# (the tree-sitter worker process has no usable "
                                             "grammar for this file)"),
        tree_sitter_parser.WORKER_DISABLED: ("function length for C# (tree-sitter worker disabled after repeated "
                                             "failures)"),
        # With the number of functions in place of {count} ("1 function", "3 functions")
        tree_sitter_parser.UNREADABLE: ("function length for C# (tree-sitter could not read {count} functions of "
                                        "this file)"),
    },
    "Swift": {
        tree_sitter_parser.NOT_INSTALLED: ("function length for Swift (install the tree-sitter extra: "
                                           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force "
                                           "or uv tool install)"),
        tree_sitter_parser.TOO_LARGE: "function length for Swift (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
        tree_sitter_parser.TIMED_OUT: "function length for Swift (tree-sitter timed out on this file)",
        tree_sitter_parser.OVER_MEMORY: ("function length for Swift (tree-sitter exceeded its memory limit on this "
                                         "file)"),
        tree_sitter_parser.ANSWER_TOO_LARGE: ("function length for Swift (the tree-sitter worker's answer for this "
                                              "file came to more than its limit)"),
        tree_sitter_parser.WORKER_FAILED: ("function length for Swift (the tree-sitter worker process failed on this "
                                           "file)"),
        tree_sitter_parser.GRAMMAR_MISSING: ("function length for Swift (the tree-sitter worker process has no usable "
                                             "grammar for this file)"),
        tree_sitter_parser.WORKER_DISABLED: ("function length for Swift (tree-sitter worker disabled after repeated "
                                             "failures)"),
        # With the number of functions in place of {count} ("1 function", "3 functions")
        tree_sitter_parser.UNREADABLE: ("function length for Swift (tree-sitter could not read {count} functions of "
                                        "this file)"),
    },
    "C++": {
        tree_sitter_parser.NOT_INSTALLED: ("function length for C++ (install the tree-sitter extra: "
                                           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force "
                                           "or uv tool install)"),
        tree_sitter_parser.TOO_LARGE: "function length for C++ (file larger than HEADRACE_TREE_SITTER_MAX_KB)",
        tree_sitter_parser.TIMED_OUT: "function length for C++ (tree-sitter timed out on this file)",
        tree_sitter_parser.OVER_MEMORY: ("function length for C++ (tree-sitter exceeded its memory limit on this "
                                         "file)"),
        tree_sitter_parser.ANSWER_TOO_LARGE: ("function length for C++ (the tree-sitter worker's answer for this file "
                                              "came to more than its limit)"),
        tree_sitter_parser.WORKER_FAILED: ("function length for C++ (the tree-sitter worker process failed on this "
                                           "file)"),
        tree_sitter_parser.GRAMMAR_MISSING: ("function length for C++ (the tree-sitter worker process has no usable "
                                             "grammar for this file)"),
        tree_sitter_parser.WORKER_DISABLED: ("function length for C++ (tree-sitter worker disabled after repeated "
                                             "failures)"),
        # With the number of functions in place of {count} ("1 function", "3 functions")
        tree_sitter_parser.UNREADABLE: ("function length for C++ (tree-sitter could not read {count} functions of "
                                        "this file)"),
    },
}
JS_FUNCTION_LENGTH_SKIPS = FUNCTION_LENGTH_SKIPS["JavaScript/TypeScript"]
GO_FUNCTION_LENGTH_SKIPS = FUNCTION_LENGTH_SKIPS["Go"]
JAVA_FUNCTION_LENGTH_SKIPS = FUNCTION_LENGTH_SKIPS["Java"]
KOTLIN_FUNCTION_LENGTH_SKIPS = FUNCTION_LENGTH_SKIPS["Kotlin"]
RUST_FUNCTION_LENGTH_SKIPS = FUNCTION_LENGTH_SKIPS["Rust"]
PHP_FUNCTION_LENGTH_SKIPS = FUNCTION_LENGTH_SKIPS["PHP"]
CSHARP_FUNCTION_LENGTH_SKIPS = FUNCTION_LENGTH_SKIPS["C#"]
SWIFT_FUNCTION_LENGTH_SKIPS = FUNCTION_LENGTH_SKIPS["Swift"]
CPP_FUNCTION_LENGTH_SKIPS = FUNCTION_LENGTH_SKIPS["C++"]
# The language label of the function length notes, by language (the languages whose function length the table gives to
# tree-sitter or to Headrace's own reader, R's): JS and TS share one label, and Java and Kotlin, one family, have one
# label each, so each file names its own language
FUNCTION_LENGTH_LABELS = {language: label for language, label in LANGUAGE_LABELS.items()
                          if CELLS[(language, "function length")].engine in (TREE_SITTER, OWN)}


# The warning line of the MCP tool scan_project when the scan holds files of languages whose functions tree-sitter
# measures and the extra (or its grammar) is not installed: their lengths are null in its output (P-011)
UNMEASURED_FUNCTION_LENGTHS = ("function lengths for {labels} are not measured (install the tree-sitter extra: "
                               "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force or uv tool "
                               "install); scan_project gives them as null")


# The skipped-check note of a file whose grammar is installed but could not be loaded (GRAMMAR_LOAD_FAILED), one
# template for every language label, with the reason the parser recorded
GRAMMAR_LOAD_FAILED_SKIP = ("function length for {label} (the tree-sitter extra is installed, but its {label} grammar "
                            "could not be loaded: {reason})")


def grammar_load_failed_note(label: str, reason: str) -> str:
    """The function length note of a file of the language label whose grammar is installed but could not be loaded,
    for example "function length for C# (the tree-sitter extra is installed, but its C# grammar could not be loaded:
    tree-sitter 0.25 or newer is required)" """
    return GRAMMAR_LOAD_FAILED_SKIP.format(label=label, reason=reason)


class UnreadNote(Unmeasured):
    """The note of a file's functions tree-sitter could not read (reason UNREADABLE), with what a directory check
    counts (wish W11, ruling B4): check ("function length" or "duplicate bodies"), the language label, and count, the
    number of functions"""

    def __new__(cls, text: str, check: str, label: str, count: int):
        note = super().__new__(cls, text)
        note.check, note.label, note.count = check, label, count
        return note

    def __reduce__(self):
        return UnreadNote, (str(self), self.check, self.label, self.count)


# The words a note of a Swift or C# file whose tree holds an error ends with: no kind of it is named (the lead's
# ruling 2 of round 3 on KN-1); the note of its unread functions carries them where it is given (UnreadKindsNote)
KINDS_NOT_NAMED = "the kinds of function that are not measured are not named"


class UnreadKindsNote(UnreadNote):
    """The note of a file's functions tree-sitter could not read, of a file whose tree holds an error, with the words
    that its kinds are not named: "function length for C# (tree-sitter could not read 1 function of this file: the
    kinds of function that are not measured are not named)"; a directory counts its functions as UnreadNote's and its
    file in the note of the kinds (core_language_notes.counted_language_notes)"""

    def __reduce__(self):
        return UnreadKindsNote, (str(self), self.check, self.label, self.count)


def kinds_unread_joined(note: "UnreadNote") -> "UnreadKindsNote":
    """The note of the unread functions with the words that the kinds are not named (one note, its count kept)"""
    return UnreadKindsNote(str(note)[:-1] + ": " + KINDS_NOT_NAMED + ")", note.check, note.label, note.count)


def function_length_skip(label: str, reason: str, unread: int = 0, detail: str = "") -> str:
    """The skipped-check note for the function length of a file whose language label is label (a value of
    FUNCTION_LENGTH_LABELS), by the reason tree-sitter cannot measure it, for example "function length for Go (file
    larger than HEADRACE_TREE_SITTER_MAX_KB)"; the same wording for every language. For reason UNREADABLE (Go, Java,
    Kotlin, Rust, PHP, C#, Swift, C++, JS/TS), unread is the number of functions tree-sitter could not read:
    "function length for Kotlin (tree-sitter could not read 2 functions of this file)"; for reason
    GRAMMAR_LOAD_FAILED, detail is the reason the grammar could not be loaded (grammar_load_failed_note)"""
    if reason == tree_sitter_parser.GRAMMAR_LOAD_FAILED:
        return Unmeasured(grammar_load_failed_note(label, detail))
    note = FUNCTION_LENGTH_SKIPS[label][reason]
    if reason != tree_sitter_parser.UNREADABLE:
        return Unmeasured(note)
    return UnreadNote(note.replace("{count} functions", count_noun(unread, "function")), "function length", label,
                      unread)


def content_tree_sitter_skip(label: str, reason: str, unread: int = 0, detail: str = "") -> str:
    """The skipped-check note of the duplicate body check for a file whose functions tree-sitter cannot measure: the
    function length note (function_length_skip) with "function length for" read as "duplicate bodies for", for
    example "duplicate bodies for Go (file larger than HEADRACE_TREE_SITTER_MAX_KB)" """
    note = function_length_skip(label, reason, unread, detail)
    text = note.replace("function length for ", "duplicate bodies for ", 1)
    return UnreadNote(text, "duplicate bodies", label, unread) if isinstance(note, UnreadNote) else Unmeasured(text)


# The words a note of the nesting depth begins with in place of the function length's (size.max_nesting, the
# designer's answer 24, ruling N8): the depth is measured with the lengths, so it is not measured where they are not
NESTING_DEPTH = "nesting depth"


def nesting_depth_note(note: str) -> str:
    """The note of the nesting depth that stands beside a function length note (the generated-file, tree-sitter,
    unread and unclosed notes): its words with "function length" read as "nesting depth", of the same class, for
    example "nesting depth for Go (file larger than HEADRACE_TREE_SITTER_MAX_KB)" """
    text = str(note).replace("function length", NESTING_DEPTH, 1)
    if isinstance(note, UnreadKindsNote):
        return UnreadKindsNote(text, NESTING_DEPTH, note.label, note.count)
    if isinstance(note, UnreadNote):
        return UnreadNote(text, NESTING_DEPTH, note.label, note.count)
    if isinstance(note, UnclosedNote):
        return UnclosedNote(text, NESTING_DEPTH, note.label)
    return Unmeasured(text) if isinstance(note, Unmeasured) else text


# The skipped_checks note of a .go file in a project whose language is not go, of a .java or .kt file in a
# project whose language is not java or kotlin, of a .rs file in a project whose language is not rust, of a .php
# file in a project whose language is not php, of a .cs file in a project whose language is not csharp, and of a
# .swift file in a project whose language is not swift, and of a C++ file in a project whose language is not cpp:
# no check runs for it. One note per language family, by family; the extensions each note covers are
# languages.note_suffixes of the family, so .h files and the C++ parts (.ipp, .inl, .tpp, .tcc) get no note (a .h is
# a C header in a Python C extension or a Go cgo package and an Objective-C header in a Swift application)
GO_FILE_OUTSIDE_GO_PROJECT = "all checks (the project language is {language}; set --language go to check Go files)"
JVM_FILE_OUTSIDE_JVM_PROJECT = ("all checks (the project language is {language}; set --language java to check Java "
                                "and Kotlin files)")
RUST_FILE_OUTSIDE_RUST_PROJECT = ("all checks (the project language is {language}; set --language rust to check Rust "
                                  "files)")
PHP_FILE_OUTSIDE_PHP_PROJECT = "all checks (the project language is {language}; set --language php to check PHP files)"
CSHARP_FILE_OUTSIDE_CSHARP_PROJECT = ("all checks (the project language is {language}; set --language csharp to check "
                                      "C# files)")
SWIFT_FILE_OUTSIDE_SWIFT_PROJECT = ("all checks (the project language is {language}; set --language swift to check "
                                    "Swift files)")
CPP_FILE_OUTSIDE_CPP_PROJECT = "all checks (the project language is {language}; set --language cpp to check C++ files)"
R_FILE_OUTSIDE_R_PROJECT = "all checks (the project language is {language}; set --language r to check R files)"

# The skipped_checks note of a .h file the .h rule leaves out (C++ is a project language but not the primary, and the
# header lies outside every C++ sub-project root; checkers.base.language_for_path names no language for it)
DROPPED_HEADER_NOTE = ("all checks (a .h outside every C++ sub-project root is not checked as C++; see the .h rule in "
                       "CONFIG.md section 13)")


# The skipped_checks note of a Swift package manifest (Package.swift, Package@swift-*.swift), whatever the project
# language: it ends in .swift but is no source file (languages.is_swift_manifest)
def outside_project_note(note: str, languages) -> str:
    """The note of a file of a family outside the project's languages (one of the *_FILE_OUTSIDE_*_PROJECT notes): with
    one language, the note as it is; with several, "all checks (the project languages are typescript and go; set
    --language typescript,go,rust to check Rust files)", the languages in the set's order"""
    names = list(languages)
    if len(names) == 1:
        return note.format(language=names[0])
    advice = note.split("; set --language ", 1)[1]
    listed = f"{', '.join(names[:-1])} and {names[-1]}"
    return f"all checks (the project languages are {listed}; set --language {','.join(names)},{advice}"


SWIFT_MANIFEST_NOTE = "all checks (Package.swift is a Swift package manifest, not a source file)"

# The risk level of a result for which no check ran (ruling RV5 of 2026-11-13): its risk score stays 0 and its go-ahead
# true, and no field says "low risk" about a file nothing looked at
NOT_CHECKED_LEVEL = "not_checked"

# The skipped_checks note of a file the repository's .gitignore files ignore (scan.gitignore on): no check runs for
# it, as for a file outside the scope
GITIGNORED_FILE_NOTE = "file ignored by .gitignore"

# The skipped_checks note of a file that matches none of the layers in effect; the directory mode of check gives the
# files of this note in one note with their count and first names (cli_check_summary.no_layer_note)
NO_LAYER_NOTE = "layer dependencies (the file matches no layer)"
# The hint of a file that matches no layer when the layers are the built-in defaults and match no scanned file of the
# project (claims op-06, wo-17): the note of such a file, and the end of the directory mode's note
DEFAULT_LAYERS_HINT = ("the built-in default layers match no file of this project; run headrace init to write layers "
                       "for it")
NO_DEFAULT_LAYER_NOTE = ("layer dependencies (the file matches no layer, and the built-in default layers match no file "
                         "of this project; run headrace init to write layers for it)")

# The skipped_checks notes of a generated file (Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R; see
# checkers.base.is_generated), in the order the checks run: it is not written by hand, so its names, its length (the
# designer's answer 4.3 of 2026-11-29: by default, and no key brings the check back), the length of its functions and
# its test file are not checked
GENERATED_FILE_SKIPS = ("naming (generated file)", "file length (generated file)",
                        "function length (generated file)", "test file check (generated file)")
# The skipped_checks note of a minified JavaScript file (languages.is_minified_js): generated code, which no check
# covers and the scan does not collect
MINIFIED_FILE_SKIP = "all checks (generated file: minified JavaScript)"


# The skipped_checks note of a check that reads the code of a file whose brackets or quoting do not close, in a language
# read without a parser (queue row AZL-31; source_closure): one per check and language label, with the line the
# structure is lost after, for example "naming for Rust (the code's brackets do not close after line 3)"; the check is
# named as its own notes name it (naming, layer dependencies, function length, duplicate detection, duplicate bodies,
# forbidden patterns, test file check; script structure, implicit globals, side effects for the r section)
# (keyed by the kinds of source_closure, BRACKETS and QUOTING, written out: this module imports no reader)
UNCLOSED_NOTES = {"brackets": "{check} for {label} (the code's brackets do not close after line {line})",
                  "quoting": "{check} for {label} (the code's quoting does not close after line {line})"}
# The directory's note of those files, per check and label, with the first names (cli_check_summary.directory_skips)
UNCLOSED_FILES_NOTE = "{check} for {label} (the code's brackets or quoting do not close in {files}: {shown})"


class UnclosedNote(Unmeasured):
    """The note of a check that read a file whose structure does not close (UNCLOSED_NOTES), with what a directory
    folds by: check and label. An Unmeasured note: the baseline keeps the entries of such a file"""

    def __new__(cls, text: str, check: str, label: str):
        note = super().__new__(cls, text)
        note.check, note.label = check, label
        return note

    def __reduce__(self):
        return UnclosedNote, (str(self), self.check, self.label)


def unclosed_note(check: str, label: str, kind: str, line: int) -> UnclosedNote:
    """The note of check for a file of the language label whose structure of kind (source_closure.BRACKETS or
    QUOTING) does not close after line"""
    return UnclosedNote(UNCLOSED_NOTES[kind].format(check=check, label=label, line=line), check, label)


# The skipped_checks note of a check that stops at the code's parse_error (a syntax error, code that cannot be decoded, a
# NUL left in it, a name too heavy to walk): of the checks that need the code's syntax none is made (the lead's ruling P2
# of 2026-12-25; the designer's sentence of 2026-12-12: what is not used is "named in the result"). It names the finding
# by its kind, which says why. It does not begin as the note of a file no check runs for ("all checks ("), since the
# file's length is still checked
PARSE_ERROR_NOTE = "all checks that need the code's syntax (not made: the code has a parse_error)"
# The directory's note of those files, with their count and names (core_directory_summary.counted_parse_error_notes)
PARSE_ERROR_FILES_NOTE = "all checks that need the code's syntax (not made for {files} with a parse_error: {shown})"


class ParseErrorNote(Unmeasured):
    """PARSE_ERROR_NOTE, which a directory folds by its class. An Unmeasured note: the checks did not read the whole file"""

    def __new__(cls, text: str = PARSE_ERROR_NOTE):
        return super().__new__(cls, text)

    def __reduce__(self):
        return ParseErrorNote, (str(self),)


# The notes of methods per class for the seven languages beyond Python (core_class_methods; the designer's answer 13 of
# 2026-12-03, entry 4, and his answers of 2026-12-05, entries 1 and 2): the check off by default (written nowhere for
# the file: the note names the key that switches it on, the lead's ruling NS14 A), test code left out, a generated
# file, and the note of function length where tree-sitter cannot read the file, read as methods per class
METHODS_PER_CLASS = "methods per class"
CLASS_METHODS_OFF_NOTE = "methods per class: off by default for this language (set size.max_class_methods)"
# One wording of the fact for a language: the note of a directory's result (with its count of files) and the line of
# headrace rules check (the designer's 11f of 2026-12-07: the fact is said by the matrix cell, rules check and the note)
CLASS_METHODS_OFF_LANGUAGE = "methods per class: off by default for {title} (set size.max_class_methods)"
CLASS_METHODS_OFF_FILES_NOTE = CLASS_METHODS_OFF_LANGUAGE + " ({files})"
CLASS_METHODS_TEST_NOTE = "methods per class (test code)"
CLASS_METHODS_GENERATED_NOTE = "methods per class (generated file)"


class ClassMethodsOffNote(str):
    """The note of a file whose methods-per-class check is off by default, with its language a directory folds by"""

    def __new__(cls, text: str, language: str):
        note = super().__new__(cls, text)
        note.language = language
        return note

    def __reduce__(self):
        return ClassMethodsOffNote, (str(self), self.language)


def class_methods_off_note(language: str) -> ClassMethodsOffNote:
    return ClassMethodsOffNote(CLASS_METHODS_OFF_NOTE, language)


def class_methods_skip(label: str, reason: str, detail: str = "") -> str:
    """The note of methods per class for a file tree-sitter cannot read (the extra not installed, the file too large,
    ...): the function length note with "function length for" read as "methods per class for", a note that something
    of the file could not be measured, as function length's (his answer A of 2026-12-05: "a named skip without it")"""
    note = function_length_skip(label, reason, 0, detail)
    return Unmeasured(str(note).replace("function length for ", METHODS_PER_CLASS + " for ", 1))


# The notes of what the reader could not read, while the check is on (his answers of 2026-12-05, entry 2): a class whose
# node holds an error, within the limit ("tree-sitter could not read 1 class completely", in the words of the note
# function length gives), and a file whose tree holds an error ("the check may have missed classes of this file", the
# note of his entry 6 carried to this check); one note per file, the two joined (the lead's ruling NS1 A); a note that
# something of the file could not be measured (NS2 A)
CLASSES_MISSED = "the check may have missed classes of this file"
UNREAD_CLASSES_NOTE = "methods per class for {label} (tree-sitter could not read {classes} completely)"
CLASSES_MISSED_NOTE = ("methods per class for {label} (tree-sitter could not read all of this file: the check may have "
                       "missed classes of this file)")
UNREAD_CLASSES_FILES_NOTE = "methods per class for {label} (tree-sitter could not read {classes} completely in {files})"
CLASSES_MISSED_FILES_NOTE = ("methods per class for {label} (tree-sitter could not read all of {files}: the check may "
                             "have missed classes of these files)")


class UnreadClassesNote(Unmeasured):
    """The note of methods per class of a file whose classes the reader could not read whole, with what a directory
    counts: the language label, the classes read incompletely within the limit (count) and whether the file's tree
    holds an error (missed)"""

    def __new__(cls, text: str, label: str, count: int, missed: bool):
        note = super().__new__(cls, text)
        note.label, note.count, note.missed = label, count, missed
        return note

    def __reduce__(self):
        return UnreadClassesNote, (str(self), self.label, self.count, self.missed)


def unread_classes_note(label: str, count: int, missed: bool):
    """The one note of a file: count classes read incompletely, missed (the tree holds an error); None for neither"""
    if count:
        text = UNREAD_CLASSES_NOTE.format(label=label, classes=count_noun(count, "class", plural="classes"))
        text = text[:-1] + ": " + CLASSES_MISSED + ")" if missed else text
    elif missed:
        text = CLASSES_MISSED_NOTE.format(label=label)
    else:
        return None
    return UnreadClassesNote(text, label, count, missed)
