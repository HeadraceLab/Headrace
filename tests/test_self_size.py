"""Headrace on its own source: the GUIDE says how the repository meets its own rules, API.md and the CHANGELOG say
that the size-debt split kept every import path, and CONTRIBUTING counts the recognizers' imports per family.

The assertion that no file of src/headrace has a size finding under the default rules is withdrawn (the lead's ruling on
the second look at hygiene-1b, 2026-12-05): it read no rules file, so it refused an exception the designer records in
the top-level `overrides`. Since 2026-12-12 a size finding of the repository's own code (every finding of the size
check, SIZE_FINDING below) costs its file points and fails nothing by itself (the designer, through the user): the
self-check of tests/test_self_check.py holds that the real check has no error and passes, and leaves the findings of
the three size limits and of their early signals out of its comparison; a nesting-depth finding and a container
function's note are compared (the lead's ruling of 2026-12-15)."""
from pathlib import Path

import pytest
import yaml

from _self_check_pins import FINDINGS
from _size_limits import FILE, limit

import _changelog

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"

# The findings the self-check leaves out of its comparison: those of the three size limits and of their early signals
# (the lead's ruling of 2026-12-15 on the look at defrag/e, L1), in the documents' words; the size check's two other
# findings, the nesting depth and a container function's note, are compared (COMPARED_TOO)
SIZE_FINDING = ("a finding of the three size limits of the repository's own code (a count over the limit of a file, a "
                "function or a class, an info within the range above the limit or a warning beyond it) or of their "
                "early signals (their info notes)")
COMPARED_TOO = ("a nesting-depth finding and the note of a container function, which the size check also gives, are "
                "compared like any other finding")


# The docs of the split: the GUIDE says how the repository meets its own rules, API.md and the CHANGELOG say that
# the size-debt split kept every import path, and CONTRIBUTING counts the recognizers' imports per family
ROOT = PACKAGE.parent.parent
NUMBER_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def interface_names_word() -> str:
    """How many per-language interface names the rules file tells duplicate detection about, as a word"""
    rules = yaml.safe_load(ROOT.joinpath(".headrace", "rules.yaml").read_text(encoding="utf-8"))
    return NUMBER_WORDS[len(rules["duplication"]["ignore"])]


def recorded_exceptions() -> list:
    """The entries of the rules file's `overrides`, the recorded exceptions to the size limits (none: an empty list)"""
    return yaml.safe_load(ROOT.joinpath(".headrace", "rules.yaml").read_text(encoding="utf-8")).get("overrides") or []


# What each recorded exception is, in the words of the GUIDE and the CHANGELOG (the rules file gives its limits and
# its review date): a new entry of `overrides` comes with its words here and in both sentences
EXCEPTION_WORDS = {
    "scripts/baseline_rerun.py": ("the full-suite baseline runner, one command-line program kept whole",
                                  "the full-suite baseline runner"),
}  # (lookup_grid.py, rule_ui.py and guard.py: withdrawn under Python's limits, the lead's ruling 7 of design A)


def the_exceptions(sentence: str) -> list:
    """The recorded exceptions that `sentence` names, each with its words; an entry without words fails with the
    sentence to change"""
    entries = recorded_exceptions()
    assert [entry["pattern"] for entry in entries] == list(EXCEPTION_WORDS), (
        f"the rules file records {[entry['pattern'] for entry in entries]} in `overrides`, and {sentence} names "
        f"{list(EXCEPTION_WORDS)}: change the sentence, and this test, with the record")
    return entries


def held_to(entry: dict) -> str:
    """An exception's limits and review date, as the GUIDE and the CHANGELOG write them"""
    limits = ([f"{entry['max_file_lines']:,} lines"] if "max_file_lines" in entry else []) + (
        [f"{entry['max_function_lines']} lines per function"] if "max_function_lines" in entry else [])
    return f"{' and to '.join(limits)} until its review by {entry['reason'].rsplit(' ', 1)[1]}"


README_EXCEPTION = ("README.md's sentence \"... exceptions are recorded in the `overrides` of the rules file: "
                    "`scripts/baseline_rerun.py` ...\" (in \"Headrace checks itself\", after \"Project layout\")")


def readme_exceptions() -> str:
    """The GUIDE's sentence of the recorded exceptions of the rules file (`overrides`): each file, what it is, its
    limits and its review date"""
    entries = the_exceptions(README_EXCEPTION)
    clauses = [f"`{entry['pattern']}`, {EXCEPTION_WORDS[entry['pattern']][0]} and held to {held_to(entry)}"
               for entry in entries]
    recorded = "exception is" if len(entries) == 1 else "exceptions are"
    return (f"{NUMBER_WORDS[len(entries)].capitalize()} {recorded} recorded in the `overrides` of the rules file: "
            + "; and ".join(clauses) + ".")


def those_exceptions() -> str:
    """How the GUIDE's next sentence names the recorded exceptions again"""
    count = len(recorded_exceptions())
    return "that exception" if count == 1 else f"those {NUMBER_WORDS[count]} exceptions"


def _text(*parts: str) -> str:
    return " ".join(ROOT.joinpath(*parts).read_text(encoding="utf-8").split())


def test_the_readme_states_how_the_repository_meets_its_rules():
    # What the sentences claim is what the tables hold: the pin table has no finding left, and the limits they name
    # are the built-in defaults
    assert FINDINGS == []
    python = limit("python", FILE)  # the repository's code is Python (design A: asked of the product)
    signal = yaml.safe_load(ROOT.joinpath(".headrace", "rules.yaml").read_text(encoding="utf-8"))["languages"][
        "python"]["size"]["warn_file_lines"]
    readme = _text("docs/GUIDE.md")
    # The sentences before it, what the self-check covers and what 500 lines is, are held by
    # tests/test_size_warning_docs.py (hygiene-1b, point 1)
    assert (f"60 at which a file fails: {python:,} lines a Python file is a signal to look at the file, not an order to "
            "split it. "
            + readme_exceptions() + " The repository's own rules file, "
            "`.headrace/rules.yaml`, states the layers of `src/headrace`, two facts about packages (no layer of the package "
            "imports `pickle`, `marshal`, or `shelve`, and only the scan imports `tree_sitter`), the "
            + interface_names_word() + " per-language interface names that duplicate detection is told about, and the "
            "scope of the repository's own code (`src/`, `tests/`, the Python scripts of `scripts/`, and "
            "`examples/example_usage.py`), which leaves the example projects to their own rules files, and "
            + those_exceptions() + "; the limits of every other file are the built-in defaults, and the "
            f"file adds the early signal of Python's rules at {signal} lines (`languages: python: size: warn_file_lines: "
            f"{signal}`: an info note on a Python file above {signal} lines and within the limit, a signal to look at the "
            "file) and the one exemption below; every other "
            "setting keeps the built-in defaults, and `tests/test_self_rules.py` holds the file to that. "
            "`tests/test_self_check.py` runs the whole check on every tracked file of that scope as part of the test "
            "suite and holds that it has no error and passes as any project's check passes: " + SIZE_FINDING + " "
            "costs its file points and fails nothing by itself, and the test leaves those findings out of its "
            "comparison with the table of pinned findings (how many files carry one is read from a run). "
            + COMPARED_TOO[0].upper() + COMPARED_TOO[1:] + ". One entry of "
            "the rules file's `exemptions` "
            "switches the test-file check off") in readme  # the exemption: tests/test_self_exemption_docs.py
    assert readme.index("Headrace checks itself") > readme.index("## Project layout")
    assert ("Headrace reported this on its own source: at commit 2f53126, `headrace check .` listed 20 files over 500 "
            "lines, the largest at 1,677 lines. A file over its language's file limit") in readme  # design A
    assert "today every file of the repository" not in readme
    assert "Headrace reports this on its own source" not in readme
    assert "kept whole on purpose" not in readme and "`tests/test_self_size.py` lists each" not in readme


def test_api_and_changelog_say_that_every_name_keeps_its_import_path():
    assert ("Modules split out of a larger one are internal; every name keeps the import path this document gives."
            in _text("docs", "API.md"))
    unreleased = _changelog.since("internal 0.1.1")
    changed = _changelog.since("internal 0.1.1", "Changed")
    assert ("- Internal restructuring: the modules over 500 lines are split into smaller modules (see the project "
            "layout in the README); every name keeps its import path, and outputs, messages, cache formats, and "
            "signatures stay the same.") in changed
    assert ("and imports nothing from the package apart from the masking modules split out of it;"
            in unreleased[unreleased.index("- New modules: `headrace.source_masking`"):])


# Each recognizer family: the hub and the modules split out of it (size-debt split)
FAMILIES = {
    "jvm_symbols": ("kotlin_symbols",),
    "rust_symbols": ("rust_syntax", "rust_cfg", "rust_attributes", "rust_walk", "rust_lints"),
    "php_symbols": ("php_syntax", "php_guards", "php_walk"),
    "csharp_symbols": ("csharp_records", "csharp_syntax", "csharp_suppressions", "csharp_walk", "csharp_references"),
    "swift_symbols": ("swift_records", "swift_tokens", "swift_heads", "swift_walk", "swift_references"),
}
# masking_translation is of source_masking's family (a module and the modules split out of it, masking_*.py, as
# CONTRIBUTING counts them): the Java readers slice the text it gives (repair line R-F, ruling 6 (A))
# rust_lints (the Rust family) reads the crate's files through the one reader of repository files (line R-C), a leaf
# of log and safe_io, and decodes them through the one place source bytes become text (line R-F), and judges a path
# written in Cargo.toml or a #[path] through project_paths, the one judge of a written path (K2 line 3); php, csharp and
# swift also read the table of languages: their test-directory names moved there (lang-guard-family cluster C9), which
# CONTRIBUTING says; rust, php, csharp and swift import budgets (the weight of the names they build, repair line R-E),
# the default below
# csharp also imports the leaf bracket_pairs: the one function that pairs one kind of bracket in a text, which
# the reader of R's NAMESPACE uses as well (tests/test_bracket_pairs.py), which CONTRIBUTING says too
OUTSIDE = {"jvm_symbols": {"c_family", "source_masking", "masking_translation"},
           "rust_symbols": {"source_masking", "budgets", "repository_files", "source_decoding", "project_paths"},
           "php_symbols": {"source_masking", "language_table", "budgets"},
           "csharp_symbols": {"source_masking", "language_table", "budgets", "bracket_pairs"},
           "swift_symbols": {"source_masking", "language_table", "budgets"}}


@pytest.mark.parametrize("hub", sorted(FAMILIES))
def test_each_recognizer_family_imports_only_what_contributing_names(hub):
    from _split import headrace_imports
    family = (hub,) + FAMILIES[hub]
    outside = set().union(*(headrace_imports(PACKAGE / f"{module}.py") for module in family)) - set(family)
    assert outside == OUTSIDE.get(hub, {"source_masking", "budgets"})
    assert set(FAMILIES[hub]) <= headrace_imports(PACKAGE / f"{hub}.py", top_level_only=True)
    contributing = _text("docs", "CONTRIBUTING.md")
    assert ("`rust_symbols.py`, `php_symbols.py`, `csharp_symbols.py`, and `swift_symbols.py` only "
            "`source_masking.py` and `budgets.py` (the one table of what may be built from a text that was read: the "
            "expansion budgets and the weight of a name, which imports only `log.py` and `result_notes.py`, the leaf "
            "through which a budget reached is named in the result), each counted per family outside "
            "its own modules (a module and the modules split "
            "out of it, such as `source_masking.py` and `masking_*.py`, or `rust_symbols.py` and `rust_walk.py`), "
            "except that `rust_lints.py` of the Rust family reads the crate's files through `repository_files.py`, "
            "the one reader of a file the repository names (which imports only `log.py`, `safe_io.py`, and "
            "`result_notes.py`, the notes of the files a check did not use, which imports only `visible.py`), and "
            "decodes them through `source_decoding.py`" in contributing)
    assert ("`php_symbols.py`, `csharp_symbols.py`, `swift_symbols.py`, and `cpp_files.py` also import "
            "`language_table.py`: the test-directory names their test-path rules read, and init proposes, are held in "
            "the table, and these modules re-export them." in contributing)
    assert ("The C# family (`csharp_syntax.py`) also imports `bracket_pairs.py`, a leaf that imports nothing "
            "from the package: the one function that pairs one kind of bracket in a text (the round ones here), which "
            "the reader of R's "
            "`NAMESPACE` (`r_manifests.py`) uses as well." in contributing)


# CONTRIBUTING's list of the leaf modules: those that import nothing else from the package, source_masking's one, and
# source_walk's three
LEAVES = ("languages", "js_masking", "source_masking", "log")
# counted per family: log.py with visible.py, the character rule its handler writes every record with (CTRL); and
# languages.py with the modules of the table of languages its names are derived from (stage S5), and visible.py, which
# quotes an unknown language name (class E, small-2)
LEAF_FAMILIES = {"log": {"log", "visible"},
                 "languages": {"languages", "language_suffixes", "language_table", "language_checks", "visible"}}
# what a leaf family imports from the rest of the package: the masking family reads is_r_document from the leaf
# languages.py, the one definition of that rule (ruling F2 of the self-compliance work)
LEAF_OUTSIDE = {"source_masking": {"languages"}}
# visible: the one helper of a counted noun (guard 8, class K), a leaf of log's family that imports nothing
# source_links: the links the walk does not enter and their words (queue row AZ14-2), which imports only safe_io and
# visible
SOURCE_WALK_IMPORTS = {"gitignore", "languages", "log", "visible", "source_links", "result_notes"}


def test_the_leaf_modules_import_what_contributing_names():
    from _split import headrace_imports
    for module in LEAVES:
        # counted per family: source_masking.py with the masking_*.py modules split out of it
        family = {module} | ({path.stem for path in PACKAGE.glob("masking_*.py")} if module == "source_masking"
                             else LEAF_FAMILIES.get(module, set()))
        assert (set().union(*(headrace_imports(PACKAGE / f"{name}.py") for name in family)) - family
                == LEAF_OUTSIDE.get(module, set())), module
    # counted per family: source_walk.py with source_walk_r.py, the R tables split out of it (R milestone, rework R2), and
    # build_file_patterns.py, the build-file entries (stream size-headroom)
    walk = {"source_walk", "source_walk_r", "build_file_patterns"}
    assert set().union(*(headrace_imports(PACKAGE / f"{name}.py") for name in walk)) - walk == SOURCE_WALK_IMPORTS
    contributing = _text("docs", "CONTRIBUTING.md")
    assert ("`languages.py`, `js_masking.py`, and `log.py` (with `visible.py`, the one character rule for names from "
            "the project that it writes its lines with, and that `languages.py` quotes an unknown name with) import "
            "nothing else from the package, `source_masking.py` "
            "imports only `languages.py`, and `source_walk.py` imports only `gitignore.py`, `languages.py`, and "
            "`log.py` (with `visible.py` for its counted nouns) and `source_links.py` (the symbolic links the walk does "
            "not enter, which imports only `safe_io.py` and `visible.py`) and `result_notes.py` (the record of the "
            "reason a directory is not entered, which imports only `visible.py`), while `c_family.py`" in contributing)
