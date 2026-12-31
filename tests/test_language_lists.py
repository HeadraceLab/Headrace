"""Every per-language list of the code names a language once the cluster that wires it has done so (the mirror test
of the PHP wiring map, section 14.2, parametrized over the languages of the C#, Swift and C++ milestones): a forgotten
list fails here instead of in a real repository.

PLACES holds one probe per place, taking the Headrace language name. WIRED[language] lists the places that name the
language; PENDING[language] maps each place a cluster has still to wire to that cluster's letter, and each pending
place runs as a strict xfail, so the cluster that wires a place must move it from PENDING to WIRED. Every place is in
exactly one of WIRED, PENDING and NOT_APPLICABLE for each language. PENDING is empty when a milestone is merged, and
test_no_place_is_pending_at_the_merge says so.

The places: detection, the extension table, the scan scope, naming defaults, test names, the outside-project note and
the template (the foundation, cluster A); function length, duplicate detection and forbidden patterns (cluster C,
the grammar tables included); the family index, the layer check and the disk-index families (cluster B); the
--language help (the documents, cluster D). Swift's manifests (languages.is_swift_manifest) share the source
extension and have no C# counterpart. C++ adds places of its own lists (the shared suffixes without an outside-project
note, the vendored directories, the skip globs and markers, the pre-parse hook, the function_definition rule), which
are not applicable to the other languages. tree_sitter_parser.TS_LANGUAGE_PACKS and _TS_LANGUAGE_RULES held cpp
before the C++ milestone (the generic tree-sitter branch), so they are wired for it from the start.
"""
import pytest

from headrace import cli, core, languages, source_walk, tree_sitter_parser, utils
from headrace.checkers.dependency import DISK_INDEX_FAMILIES, DependencyChecker
from headrace.checkers.duplication import DuplicationChecker
from headrace.checkers.naming import NamingChecker
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
from headrace.checkers.coverage import TestCoverageChecker
from headrace.language_table import grammar_row
from headrace.languages import language_family
from headrace.rule_ui import RuleUI
from headrace.scanner import FUNCTION_LENGTH_FAMILIES
from headrace.sync import FAMILY_INDEXES

LANGUAGES = ("csharp", "swift", "cpp", "r")


def _suffixes(language):
    return getattr(languages, f"{language.upper()}_SUFFIXES", None)


def _output_dirs(language):
    table = getattr(source_walk, f"{language.upper()}_OUTPUT_DIRS", None)
    return bool(table) and all(build_files in source_walk.OUTPUT_DIRS.get(name, ())
                               for name, build_files in table.items())


def _help_names(language):
    """Whether the --language help of headrace check lists the language (cli.py; the values are accepted either way)"""
    import argparse
    for action in cli.create_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            for option in action.choices["check"]._actions:
                if "--language" in option.option_strings:
                    return language in option.help.split(":", 1)[1].replace(",", " ").split()
    return False


def _grammar_column(language, column):
    """Whether the grammar row of the language's tree-sitter name says the column"""
    return bool(getattr(grammar_row(tree_sitter_parser.tree_sitter_language(language)), column, False))


PLACES = {
    "utils.DETECTION_ORDER": lambda language: language in [name for name, _ in utils.DETECTION_ORDER],
    "languages.EXTENSION_MAP": lambda language: _suffixes(language) is not None
    and languages.EXTENSION_MAP[language] == set(_suffixes(language)),
    "source_walk.OUTPUT_DIRS": _output_dirs,
    "languages.is_swift_manifest": lambda language: callable(getattr(languages, "is_swift_manifest", None)),
    "NamingChecker.LANGUAGE_DEFAULTS": lambda language: NamingChecker.has_rules(language),
    "TestCoverageChecker.LANGUAGE_TEST_PATTERNS": lambda language: TestCoverageChecker.has_patterns(language),
    "core.FILE_OUTSIDE_PROJECT_NOTES": lambda language: language_family(language) in core.FILE_OUTSIDE_PROJECT_NOTES,
    "rule_ui.TEMPLATES": lambda language: any(template.naming_language == language for template in RuleUI.TEMPLATES),
    # Function length
    "scanner.FUNCTION_LENGTH_FAMILIES": lambda language: language_family(language) in FUNCTION_LENGTH_FAMILIES,
    "core.FUNCTION_LENGTH_LABELS": lambda language: language in core.FUNCTION_LENGTH_LABELS,
    "tree_sitter_parser.TS_LANGUAGE_PACKS": lambda language:
        tree_sitter_parser.tree_sitter_language(language) in tree_sitter_parser.TS_LANGUAGE_PACKS,
    "tree_sitter_parser._TS_LANGUAGE_RULES": lambda language:
        tree_sitter_parser.tree_sitter_language(language) in tree_sitter_parser._TS_LANGUAGE_RULES,
    "GrammarRow.record_from_name_line": lambda language: _grammar_column(language, "record_from_name_line"),
    "GrammarRow.error_functions_unread": lambda language: _grammar_column(language, "error_functions_unread")
    and tree_sitter_parser.counts_unread_functions(language),
    "tree_sitter_parser._FUNCTION_BODIES": lambda language:
        tree_sitter_parser.tree_sitter_language(language) in tree_sitter_parser._FUNCTION_BODIES,
    # Duplicate detection
    "DuplicationChecker.supports": lambda language: DuplicationChecker.supports(language),
    # Forbidden patterns
    "patterns.PATTERN_LANGUAGES": lambda language: language in PATTERN_LANGUAGES,
    "ForbiddenPatternChecker.supports": lambda language: ForbiddenPatternChecker.supports(language),
    # The project index
    "sync.FAMILY_INDEXES": lambda language: language_family(language) in FAMILY_INDEXES,
    "DependencyChecker.supports": lambda language: DependencyChecker.supports(language),
    "dependency.DISK_INDEX_FAMILIES": lambda language: language_family(language) in DISK_INDEX_FAMILIES,
    # The documents
    "cli --language help": _help_names,
    # C++ only: the suffixes that get no outside-project note, the vendored directories, the skip forms of the scan
    # scope, the pre-parse hook of the grammar and the C++ function rule
    "languages.CPP_SHARED_SUFFIXES": lambda language: language == "cpp" and _cpp_shared_suffixes(),
    "source_walk.CPP_VENDORED_DIRS": lambda language: language == "cpp" and _cpp_vendored_dirs(),
    "source_walk.SKIP_DIR_GLOBS_ANYWHERE": lambda language: language == "cpp"
    and "cmake-build-*" in getattr(source_walk, "SKIP_DIR_GLOBS_ANYWHERE", ()),
    "source_walk.SKIP_DIR_MARKERS_ANYWHERE": lambda language: language == "cpp"
    and "CMakeCache.txt" in getattr(source_walk, "SKIP_DIR_MARKERS_ANYWHERE", ()),
    "tree_sitter_parser._PRE_PARSE": lambda language: language in getattr(tree_sitter_parser, "_PRE_PARSE", {}),
    "tree_sitter_parser function_definition": lambda language: language == "cpp"
    and "function_definition" in tree_sitter_parser._TS_LANGUAGE_RULES.get("cpp", {}).get("functions", ()),
}


def _cpp_shared_suffixes():
    """The C++ suffixes without an outside-project note (.h and the parts) are left out of note_suffixes"""
    shared = getattr(languages, "CPP_SHARED_SUFFIXES", None)
    note_suffixes = getattr(languages, "note_suffixes", None)
    return bool(shared) and callable(note_suffixes) and not set(shared) & set(note_suffixes("cpp")) \
        and ".cpp" in note_suffixes("cpp")


def _cpp_vendored_dirs():
    """Each vendored directory name is read by is_cpp_vendored_path as the first component of a path"""
    dirs = getattr(source_walk, "CPP_VENDORED_DIRS", None)
    predicate = getattr(source_walk, "is_cpp_vendored_path", None) or getattr(languages, "is_cpp_vendored_path", None)
    return bool(dirs) and callable(predicate) and all(predicate(f"{name}/x/a.h") for name in dirs) \
        and not predicate("src/a.h")


_CPP_ONLY = {"languages.CPP_SHARED_SUFFIXES", "source_walk.CPP_VENDORED_DIRS", "source_walk.SKIP_DIR_GLOBS_ANYWHERE",
             "source_walk.SKIP_DIR_MARKERS_ANYWHERE", "tree_sitter_parser._PRE_PARSE",
             "tree_sitter_parser function_definition"}

NOT_APPLICABLE = {
    "csharp": {"languages.is_swift_manifest"} | _CPP_ONLY,
    "swift": set(_CPP_ONLY),
    "cpp": {"languages.is_swift_manifest"},
    # R: lengths from Headrace's own reader, so no tree-sitter table names it (decision 6)
    "r": {"languages.is_swift_manifest", "tree_sitter_parser.TS_LANGUAGE_PACKS", "tree_sitter_parser._TS_LANGUAGE_RULES",
          "GrammarRow.record_from_name_line", "GrammarRow.error_functions_unread",
          "tree_sitter_parser._FUNCTION_BODIES"} | _CPP_ONLY,
}

# The places each cluster of a milestone still has to wire, by the cluster's letter; the four clusters of the R
# milestone (item 25) wired every R place (cluster D the last, rule_ui.TEMPLATES)
# PENDING counts, per language, the places a cluster of its milestone has still to wire, each held as a strict expected
# failure; an entry is added only by the lead, with a reason, seen by an independent look (L2).
PENDING = {
    "csharp": {},
    "swift": {},
    "cpp": {},
    "r": {},
}

WIRED = {language: set(PLACES) - set(PENDING[language]) - NOT_APPLICABLE[language] for language in LANGUAGES}


def _cases():
    for language in LANGUAGES:
        for place in sorted(PLACES):
            if place in NOT_APPLICABLE[language]:
                continue
            if place in PENDING[language]:
                cluster = PENDING[language][place]
                yield pytest.param(language, place, id=f"{language}-{place}", marks=pytest.mark.xfail(
                    strict=True, reason=f"cluster {cluster} of the {language} milestone wires {place}"))
            else:
                yield pytest.param(language, place, id=f"{language}-{place}")


@pytest.mark.parametrize("language,place", list(_cases()))
def test_every_per_language_list_names_the_language(language, place):
    assert PLACES[place](language), f"{place} lacks {language}"


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_place_is_wired_pending_or_not_applicable(language):
    """Each place sits in exactly one of the three sets, so a new place cannot be forgotten for a language"""
    pending, absent = set(PENDING[language]), NOT_APPLICABLE[language]
    assert not (pending & absent) and set(PENDING[language]) <= set(PLACES) and absent <= set(PLACES)
    assert WIRED[language] | pending | absent == set(PLACES)


def test_csharp_is_fully_wired():
    """The C# milestone is merged: no C# place is pending"""
    assert PENDING["csharp"] == {}


def test_swift_is_fully_wired():
    """The Swift milestone is merged: no Swift place is pending"""
    assert PENDING["swift"] == {}


def test_cpp_is_fully_wired():
    """The C++ milestone is merged: no C++ place is pending"""
    assert PENDING["cpp"] == {}


def test_r_is_fully_wired():
    """The four clusters of the R milestone are in: no R place is pending"""
    assert PENDING["r"] == {}


def test_no_place_is_pending_at_the_merge():
    assert all(not pending for pending in PENDING.values())


@pytest.mark.parametrize("language", [language for language in LANGUAGES if language != "r"])
def test_a_grammar_row_nobody_has_decided_fails_the_grammar_places(language, monkeypatch):
    """The list fails a new language until its author decides (the look's M1 on the LEXICON stream's subset sites): a
    grammar row that writes nothing takes main's answer for a grammar outside the literals, so the two grammar places
    fail for it as they did on main for a grammar left out of _NAME_LINE_LANGUAGES and _UNREAD_ERROR_LANGUAGES"""
    from headrace import language_table
    grammar = tree_sitter_parser.tree_sitter_language(language)
    monkeypatch.setitem(language_table.GRAMMAR_ROW, grammar, language_table.GrammarRow(grammar))
    assert not PLACES["GrammarRow.record_from_name_line"](language)
    assert not PLACES["GrammarRow.error_functions_unread"](language)
