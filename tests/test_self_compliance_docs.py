"""The documents of the self-compliance work: what the CHANGELOG (every section), docs/API.md and docs/CONTRIBUTING.md
say about the restructuring is held to the code.

The module names the documents mention are derived from the documents, not listed (the designer's answer 2 of
2026-12-08): each `headrace.<name>` they mention is a module of the package or a name in one, by the pattern stated below.
Each statement is pinned with what it claims: the renamed helpers and the names a module no longer offers are
looked up in their modules, the hub class and its mixins in headrace.guard, the place of the detection order in
headrace.detection, and the token handler table in headrace.source_masking."""
import importlib
import inspect
import pydoc
import re
import sys
from pathlib import Path

import pytest

from _split import headrace_imports
from test_self_size import (COMPARED_TOO, EXCEPTION_WORDS, NUMBER_WORDS, SIZE_FINDING, held_to, interface_names_word,
                            recorded_exceptions, the_exceptions)

import _changelog

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "headrace"


def _text(*parts: str) -> str:
    return " ".join(ROOT.joinpath(*parts).read_text(encoding="utf-8").split())


def _changed() -> str:
    """The Changed subsections above [0.1.2] ([Unreleased] and [0.1.3]), read by name (tests/_changelog.py)"""
    return _changelog.since("internal 0.1.2", "Changed")


def _module(name: str):
    return importlib.import_module(f"headrace.{name}")


def _code(names) -> str:
    """`a`, `b`, and `c` as the CHANGELOG lists names"""
    quoted = [f"`{name}`" for name in names]
    if len(quoted) <= 2:
        return " and ".join(quoted)
    return ", ".join(quoted[:-1]) + f", and {quoted[-1]}"


CHANGELOG_EXCEPTION = ("the CHANGELOG's entry \"Headrace meets its own rules\" ([Unreleased], Changed: \"for every file "
                       "but ... the exceptions recorded in the `overrides` of the rules file\")")


def _changelog_exception() -> str:
    """The CHANGELOG's clauses of the recorded exceptions, from the rules file: each file, its limits, its review date,
    and no limit of the methods per class (which the sentence says holds for every file)"""
    entries = the_exceptions(CHANGELOG_EXCEPTION)
    assert not [entry for entry in entries if "max_class_methods" in entry], (CHANGELOG_EXCEPTION, "methods per class")
    count = NUMBER_WORDS[len(entries)]
    clauses = [f"`{entry['pattern']}` ({EXCEPTION_WORDS[entry['pattern']][1]}), held to {held_to(entry)}"
               for entry in entries]
    recorded = "exception" if len(entries) == 1 else "exceptions"
    return (f"for every file but {count}, and of {python_class()} methods per class for every file: the {count} "
            f"{recorded} recorded in the `overrides` of the rules file, " + ", and ".join(clauses) + ".")


def python_class() -> int:
    """Python's built-in limit of methods per class, asked of the product (design A)"""
    from _size_limits import CLASS, limit
    return limit("python", CLASS)


def test_the_changelog_says_how_the_repository_meets_its_rules():
    """Read in [Unreleased] / Changed alone, by its heading: the sentence gives today's rules file, and a released
    section keeps the words of its release; a guard never rewrites a released section"""
    from _self_check_pins import FINDINGS
    from _size_limits import CLASS, FILE, FUNCTION, limit
    assert FINDINGS == []
    python = {key: limit("python", key) for key in (FILE, FUNCTION, CLASS)}  # the repository's code is Python
    assert ("- Headrace meets its own rules: `headrace check .` on the repository has no error and passes, "
            f"with Python's built-in limits of {python[FILE]} lines per file and {python[FUNCTION]} lines per function "
            + _changelog_exception() + " "
            "`tests/test_self_check.py` runs the whole check on every tracked file of the scope as part of the test "
            "suite, holds that it has no error and passes as any project's check passes, and compares each file's "
            "findings, but those of the three size limits and of their early signals, with the table in "
            "`tests/_self_check_pins.py`, which can only shrink; "
            "`tests/test_self_rules.py` holds the repository's rules file, "
            "`.headrace/rules.yaml`, to the layers of `src/headrace`, two facts about packages, the "
            + interface_names_word() + " per-language interface names that duplicate detection is told about, the "
            "scope of the repository's own code, that exception, and one exemption, with the early signal at 900 "
            "lines in Python's rules (`languages.python.size.warn_file_lines`, an info note) and every other setting at "
            "the built-in defaults."
            ) in _changelog.subsection("0.1.0", "Changed")  # its exemption: tests/test_self_exemption_docs.py




# The module names the documents mention are derived from the documents, not listed (the designer's answer 2 of
# 2026-12-08: a list of the modules the test expected to find grew by two lines for every module a stream added). The
# pattern: `headrace.<dotted name>` in backticks, the name followed by its closing backtick or by a parenthesis (a call;
# `headrace.config_lint_*`, a glob, is no name). A name is in the code when its longest module prefix imports and the
# rest are names in it (`headrace.__version__` is a name of the package itself). A name an entry says "is now
# `headrace.<other>`" is a former name: it must not be in the code, and the other must; a released section is never
# rewritten, so a rename is told under [Unreleased], and this rule reads it there. A module that exists and no
# document names is no failure. What the pattern does not read (a wider reading is the designer's to allow): a file
# path, `src/headrace/x.py` or a bare `x.py`, in the CHANGELOG; an import inside a code block of docs/API.md
# (`from headrace.x import Name`); a name followed by other words inside the same backticks, as a list of names in one
# pair (`headrace.x, the reader`) or `headrace.x.run (deprecated)`. The module names of the "## Adding ..." sections of
# docs/CONTRIBUTING.md, written `x.py`, are held to the files by tests/test_contributing_sections.py, not here.
MENTION = re.compile(r"`headrace\.((?:\w+\.)*\w+)(?=[`(])")
FORMER = re.compile(r"`headrace\.((?:\w+\.)*\w+)` is now `headrace\.((?:\w+\.)*\w+)`")
DOCUMENTS = ("docs/CHANGELOG.md", "docs/API.md", "docs/CONTRIBUTING.md")


def in_the_code(dotted: str) -> bool:
    """Whether `headrace.<dotted>` is a module of the package or a name in one"""
    parts = dotted.split(".")
    for n in range(len(parts), -1, -1):
        try:
            obj = importlib.import_module(".".join(["headrace", *parts[:n]]))
        except ImportError:
            continue
        for name in parts[n:]:
            if not hasattr(obj, name):
                return False
            obj = getattr(obj, name)
        return True
    return False


def not_in_the_code(text: str) -> list:
    """The names of `headrace.<name>` the text mentions that are not in the code, each with what is wrong: a name that
    is not there; a former name that still is; the name a former one is now that is not there"""
    former = dict(FORMER.findall(text))  # a former name and what it is now are judged by the next two lines
    return sorted({f"{name}: not in the code" for name in MENTION.findall(text)
                   if name not in former and name not in former.values() and not in_the_code(name)}
                  | {f"{old}: a former name still in the code" for old in former if in_the_code(old)}
                  | {f"{new}: the name a former one is now, not in the code" for new in former.values()
                     if not in_the_code(new)})


def document(name: str) -> str:
    """A document's text with its whitespace folded, the CHANGELOG through tests/_changelog.py"""
    return " ".join(_changelog.text().split()) if name == "docs/CHANGELOG.md" else _text(*name.split("/"))


def test_a_name_a_document_mentions_that_is_not_in_the_code_fails_and_a_module_it_does_not_name_does_not():
    """The derivation on a text: a module or a name that is not there is found (the pattern takes a call form and
    leaves a glob out); a text that names one module fails on none of the hundreds it does not name"""
    assert not_in_the_code("`headrace.no_such_module`, `headrace.guard.no_such_name`, `headrace.guard.Headrace(path)`, "
                           "`headrace.guard.no_such_call(path)`, `headrace.config_lint_*` and `headrace.__version__`") == [
        "guard.no_such_call: not in the code", "guard.no_such_name: not in the code", "no_such_module: not in the code"]
    assert not_in_the_code("`headrace.guard` alone") == []


def test_a_former_name_must_be_gone_and_the_name_it_is_now_must_be_there():
    assert not_in_the_code("`headrace.checkers.test_coverage` is now `headrace.checkers.coverage`") == []
    assert not_in_the_code("`headrace.checkers.coverage` is now `headrace.checkers.test_coverage`") == [
        "checkers.coverage: a former name still in the code",
        "checkers.test_coverage: the name a former one is now, not in the code"]


@pytest.mark.parametrize("name", DOCUMENTS)
def test_every_name_the_document_mentions_is_in_the_code(name):
    """Derived, not listed: each `headrace.<name>` the CHANGELOG (every section), docs/API.md and docs/CONTRIBUTING.md
    mention is a module of the package or a name in one, but a former name, which is not"""
    text = document(name)
    assert MENTION.search(text), name  # the pattern finds the document's form: a silence is no pass
    assert not_in_the_code(text) == [], name


def test_the_guard_reads_the_call_form_every_section_of_the_changelog_and_contributing(tmp_path, monkeypatch):
    """The guard's reach, probed with documents of its own read as the real ones are (DOCUMENTS, document()): a name
    in the call form is found, a name a released section of the CHANGELOG alone holds is found, and a name
    docs/CONTRIBUTING.md alone holds is found; a silence of one document or one form fails"""
    probes = {"docs/CHANGELOG.md": "## [Unreleased]\n\n### Changed\n\n- `headrace.guard` stays.\n\n## [0.0.1]\n\n"
                                   "### Added\n\n- `headrace.no_such_released_name` is held.\n",
              "docs/API.md": "`headrace.guard.no_such_call(path)` names a call.\n",
              "docs/CONTRIBUTING.md": "`headrace.no_such_contributing_name` is held.\n"}
    (tmp_path / "docs").mkdir()
    for name, body in probes.items():
        (tmp_path / name).write_text(body, encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    monkeypatch.setattr(_changelog, "PATH", tmp_path / "docs" / "CHANGELOG.md")
    assert {name: not_in_the_code(document(name)) for name in DOCUMENTS} == {
        "docs/CHANGELOG.md": ["no_such_released_name: not in the code"],
        "docs/API.md": ["guard.no_such_call: not in the code"],
        "docs/CONTRIBUTING.md": ["no_such_contributing_name: not in the code"]}


def test_the_new_modules_the_restructuring_entry_lists_are_in_the_readme_s_project_layout():
    """What the entry says of them: "New modules (see the project layout in the GUIDE): ...", to the semicolon"""
    entry = " ".join(_changelog.entry("Internal restructuring, continued").split())
    clause = entry.split("New modules (see the project layout in the README): ", 1)[1].split(";", 1)[0]
    layout = re.search(r"^## Project layout\n+```\n(.*?)```", (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8"),
                       re.S | re.M).group(1)
    names = MENTION.findall(clause)
    assert names and [name for name in names
                      if (f"{name.split('.')[0]}/" if "." in name else f"{name}.py") not in layout] == []


MIXINS = (("_HeadraceChecks", "guard_checks", "Checks"), ("_HeadraceAnalysis", "guard_analysis", "Scanning and analysis"),
          ("_HeadraceSync", "guard_sync", "graph.json sync"))


# Methods the mixins gained after the move (not moved out of the hub): AZL-27's naming_skips, AZ14-2's links_not_entered,
# K5 line L1's directories_not_entered
ADDED_AFTER_THE_MOVE = ("naming_skips", "links_not_entered", "directories_not_entered", "_skipped_checks_and_skips")


def _moved_methods():
    from headrace import Headrace
    return [(cls, name, member) for cls in Headrace.__mro__[1:-1] for name, member in vars(cls).items()
            if inspect.isfunction(member) and name not in ADDED_AFTER_THE_MOVE]


def test_the_facade_is_a_hub_class_with_three_mixins_as_the_documents_say():
    from headrace import Headrace
    import headrace.guard
    assert [(cls.__name__, cls.__module__) for cls in Headrace.__mro__[1:-1]] == [
        (name, f"headrace.{module}") for name, module, _ in MIXINS]
    moved = _moved_methods()
    assert len(moved) == 31
    for cls, name, member in moved:
        assert name not in vars(Headrace) and getattr(Headrace, name) is member
        assert (member.__module__, member.__qualname__) == (cls.__module__, f"{cls.__name__}.{name}")
        assert inspect.getsourcefile(member).endswith(f"{cls.__module__.split('.')[1]}.py")
    assert Headrace.check_file.__qualname__ == "_HeadraceChecks.check_file"
    page = pydoc.render_doc(Headrace, renderer=pydoc.plaintext)
    for name, module, _ in MIXINS:
        assert f"Methods inherited from headrace.{module}.{name}:" in page
    assert inspect.getsourcefile(Headrace) == headrace.guard.__file__
    assert ("- The `Headrace` class is a hub class with three mixins: its checks are defined in `_HeadraceChecks` "
            "(`headrace.guard_checks`), its scanning and analysis in `_HeadraceAnalysis` (`headrace.guard_analysis`), and "
            "its graph.json sync in `_HeadraceSync` (`headrace.guard_sync`). Every public method, signature, docstring, "
            "and import path stays the same (`from headrace import Headrace`). Introspection shows the move: the 31 moved "
            "methods have the `__module__` of their mixin and a `__qualname__` such as `_HeadraceChecks.check_file`, "
            "`help(Headrace)` lists them under the mixin that defines them, `Headrace.__dict__` no longer holds them, "
            "and `inspect.getsource(Headrace)` shows the hub alone, while `inspect.getsource` of a moved method, "
            "and a traceback through one, show the mixin's file.") in _changed()
    api = _text("docs", "API.md")
    headrace_section = api[api.index("## Headrace The main public entry point."):api.index("### Attributes")]
    assert ("`Headrace` is one class to import and call. It defines its constructor and its scan state "
            "(`scan_snapshot`, `operation`, and `invalidate_cache`) itself and inherits its other methods from three "
            "mixins: `_HeadraceChecks` (`headrace.guard_checks`, the methods under \"Checks\" below), `_HeadraceAnalysis` "
            "(`headrace.guard_analysis`, the other methods under \"Scanning and analysis\"), and `_HeadraceSync` "
            "(`headrace.guard_sync`, the methods under \"graph.json sync\"), so `help(Headrace)` lists each method under "
            "the class that defines it.") in headrace_section
    for _, _, heading in MIXINS:
        assert f"### {heading} " in api


# rules_for_language, rules_for, directory_thresholds: the effective rules of a language and of a path, and a
# directory's thresholds, added to the hub by step D1 of rules per language
HUB_METHODS = ("scan_snapshot", "operation", "invalidate_cache", "left_out_of_checks", "rules_for_language", "rules_for",
               "directory_thresholds")


def test_each_section_of_api_md_documents_the_methods_of_its_mixin():
    """Each Headrace method that a section of API.md documents first is defined in the mixin of that section, or, under
    "Scanning and analysis", in the hub class itself"""
    from headrace import Headrace
    assert sorted(name for name, member in vars(Headrace).items()
                  if inspect.isfunction(member) and not name.startswith("_")) == sorted(HUB_METHODS)
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    starts = [api.index(f"\n### {heading}\n") for _, _, heading in MIXINS] + [api.index("\n### CheckResult\n")]
    seen = set()
    for (cls_name, module, heading), start, end in zip(MIXINS, starts, starts[1:]):
        named = set(re.findall(r"`(?:guard\.)?([a-z_]+)\(", api[start:end])) - seen
        methods = {name for name in named if hasattr(Headrace, name)}
        allowed = set(vars(getattr(_module(module), cls_name))) | (set(HUB_METHODS) if module == "guard_analysis"
                                                                    else set())
        assert methods and methods <= allowed, (heading, sorted(methods - allowed))
        seen |= named


def test_the_detection_order_is_the_module_docstring_of_detection():
    detection = _module("detection")
    assert "The detection order of detect_language:" in detection.__doc__
    assert "The markers, their order and the fallbacks are the module docstring's detection order" in \
        detection.detect_language.__doc__
    assert ("- The detection order of `detect_language` (the markers of each language, their order, and the "
            "fallbacks) is documented in the module docstring of `headrace.detection` (`help(headrace.detection)`) "
            "instead of the docstring of `detect_language`, which points to it.") in _changed()
    assert ("the module docstring of `headrace.detection` documents the detection order (`help(headrace.detection)`)"
            in _text("docs", "API.md"))
    assert ("2. `detection.py`: add the language's project-root marker files to `DETECTION_ORDER`, the table of "
            "markers that `detect_language` tries in order, and to the detection order in the module docstring, in "
            "the order docs/GUIDE.md gives" in _text("docs", "CONTRIBUTING.md"))
    assert hasattr(detection, "DETECTION_ORDER")


def test_the_test_coverage_module_is_now_coverage():
    import headrace
    import headrace.checker
    import headrace.checkers
    coverage = _module("checkers.coverage")
    with pytest.raises(ImportError):
        _module("checkers.test_coverage")
    assert headrace.checkers.coverage is coverage and not hasattr(headrace.checkers, "test_presence")
    assert headrace.TestCoverageChecker is headrace.checkers.TestCoverageChecker is headrace.checker.TestCoverageChecker
    assert ("- `headrace.checkers.test_coverage` is now `headrace.checkers.coverage`: Headrace's own test-file check read "
            "the old file name as a test file. Every name of the old module is importable from the new one, "
            "`headrace.checkers` offers the submodule as `coverage`, and `TestCoverageChecker` is still importable from "
            "`headrace`, `headrace.checkers`, and `headrace.checker`.") in _changed()


# (old name, new name, the modules that had the old one and have the new one)
RENAMED = (
    ("empty_project_model", "empty_cpp_project_model", ("cpp_projects",)),
    ("empty_project_model", "empty_csharp_project_model", ("csharp_projects",)),
    ("empty_package_model", "empty_php_package_model", ("php_composer", "php_packages")),
    ("empty_package_model", "empty_r_package_model", ("r_manifests", "r_packages")),
    ("empty_package_model", "empty_swift_package_model", ("swift_packages",)),
    ("constant_entry", "cpp_constant_entry", ("cpp_symbols",)),
    ("constant_entry", "csharp_constant_entry", ("csharp_symbols",)),
    ("constant_entry", "php_constant_entry", ("php_symbols",)),
    ("constant_entry", "swift_constant_entry", ("swift_references", "swift_symbols")),
    ("memory_limit_bytes", "isolation_memory_limit_bytes", ("parse_isolation",)),
    ("timeout_seconds", "isolation_timeout_seconds", ("parse_isolation",)),
)
BRACKET_MODULES = ("rust_symbols", "rust_syntax", "rust_walk")


def test_the_renamed_helpers():
    for old, new, modules in RENAMED:
        for name in modules:
            assert not hasattr(_module(name), old) and hasattr(_module(name), new), (name, old, new)
    assert not any(hasattr(_module(name), "_matching_brace") for name in BRACKET_MODULES)
    assert hasattr(_module("masking_lexicon"), "_matching_bracket")

    def where(new, modules):
        return f"`{new}` in " + _code(f"headrace.{name}" for name in modules)
    parts = {old: [where(new, modules) for o, new, modules in RENAMED if o == old] for old, _, _ in RENAMED}
    entry = ("- Renamed helpers, each with the family in its name: "
             f"`empty_project_model` is {' and '.join(parts['empty_project_model'])}; "
             f"`empty_package_model` is {', '.join(parts['empty_package_model'][:-1])}, and "
             f"{parts['empty_package_model'][-1]}; "
             f"`constant_entry` is {', '.join(parts['constant_entry'][:-1])}, and {parts['constant_entry'][-1]}; "
             "`memory_limit_bytes` and `timeout_seconds` in `headrace.parse_isolation` are "
             "`isolation_memory_limit_bytes` and `isolation_timeout_seconds`; and `_matching_brace` of "
             + _code(f"headrace.{name}" for name in BRACKET_MODULES) + " is `_matching_bracket` in "
             "`headrace.masking_lexicon`.")
    assert entry in _changed()


# Per module: the names it no longer offers, and the module each is still importable from
DEPARTED = (
    ("cpp_walk", ("CppDirective", "CppInclude", "GATES_TRUNCATED", "Gates", "macro_name_text", "_ALL_CAPS",
                  "_MACRO_CALL", "_Token", "_angle_start", "_condition", "_declarator_is_constant", "_glued", "_join",
                  "_literal_text", "_split_top"), "cpp_symbols"),
    ("csharp_walk", ("_GENERATED_ATTRIBUTE", "_attribute_name"), "csharp_suppressions"),
    ("gitignore_patterns", ("_CharSet",), "gitignore_sets"),
    ("php_walk", ("_after_unbraced_else", "_closing_parentheses"), "php_guards"),
    ("rust_walk", ("_cfg_names_test",), "rust_attributes"),
    ("scan_entries.php", ("_blank",), "masking_lexicon"),
)
REMOVED = (("masking_r", "R_DOCUMENT_SUFFIXES_LOWER"), ("scanner", "_blank_spans"),
           ("scan_entries.php", "_blank_spans"), ("php_symbols", "_TOKEN"), ("php_syntax", "_TOKEN"),
           ("r_manifests", "_directories"))
NO_LONGER_IMPORTED = (("cpp_walk", "re"), ("content_hash", "keyword"), ("csharp_syntax", "NamedTuple"))


def test_the_names_a_module_no_longer_offers():
    for module, names, home in DEPARTED:
        for name in names:
            assert not hasattr(_module(module), name) and hasattr(_module(home), name), (module, name)
    for module, name in REMOVED + NO_LONGER_IMPORTED:
        assert not hasattr(_module(module), name), (module, name)
    assert hasattr(_module("masking_lexicon"), "_TOKEN") and hasattr(_module("project_paths"), "_ancestors")
    groups = [f"from `headrace.{module}`, {_code(names)} (`headrace.{home}`)" for module, names, home in DEPARTED]
    entry = ("- Names that a module no longer imports or re-exports, and that can no longer be imported from it, each "
             "still importable from the module named in parentheses: " + "; ".join(groups[:-1])
             + f"; and {groups[-1]}. Removed: `R_DOCUMENT_SUFFIXES_LOWER` of `headrace.masking_r`; `_blank_spans` of "
             "`headrace.scanner` and `headrace.scan_entries.php`; `_TOKEN` of `headrace.php_symbols` and "
             "`headrace.php_syntax`, whose one definition is in `headrace.masking_lexicon`; and `_directories` of "
             "`headrace.r_manifests`, whose work `_ancestors` of `headrace.project_paths` does. The standard-library and "
             "`typing` names that some modules no longer import (such as "
             + ", ".join(f"`{name}` in `headrace.{module}`" for module, name in NO_LONGER_IMPORTED[:-1])
             + ", and `{}` in `headrace.{}`) can no longer be reached through them."
             .format(*NO_LONGER_IMPORTED[-1][::-1]))
    assert entry in _changed()


# The figures come from the performance kit run at commit 0793eb5b, the head that holds the remedies of the recognizer
# walks (six paired rounds against 0.1.2). The measurement takes an hour and cannot run inside the suite, so the
# entry is pinned as text; whoever changes the speed of the code reruns the kit and restates both
def test_the_speed_entry_states_the_measured_figures():
    assert ("- Speed, measured against 0.1.2 in six rounds on one machine: a check of the 33 projects of the "
            "performance kit takes within 0.5 % of the time of 0.1.2 with a cold cache and within 1.5 % with a warm "
            "one; the masking of comments and literals (`mask_source`), now a driver over a per-language table of "
            "token handlers, is 1 % to 25 % faster on the kit's measures (5 % to 25 % on its dense inputs); no other "
            "measure of the kit is more than 4 % slower; and the second parse of C# files costs about 5 % on the "
            "kit's two C# projects (4.4 % with a cold cache, 4.8 % with a warm one).") in _changed()


# Where each token handler of the masking table is defined, as CONTRIBUTING says
HANDLER_HOMES = {"masking_lexicon", "masking_jvm_php", "masking_csharp", "masking_swift", "masking_cpp",
                 "source_masking"}
OWN_HANDLERS_IN_SOURCE_MASKING = {"rust", "go", "java"}


def test_contributing_says_where_the_token_handlers_sit():
    from headrace.source_masking import _LEXICONS, _TOKEN_HANDLERS
    assert set(_TOKEN_HANDLERS) == set(_LEXICONS)
    common = {handler for handlers in _TOKEN_HANDLERS.values() for handler in handlers.values()
              if handler.__module__ == "headrace.masking_lexicon"}
    assert common
    homes = {handler.__module__.split(".")[1] for handlers in _TOKEN_HANDLERS.values() for handler in handlers.values()}
    assert homes == HANDLER_HOMES
    in_driver = {language for language, handlers in _TOKEN_HANDLERS.items()
                 if any(handler.__module__ == "headrace.source_masking" for handler in handlers.values())}
    assert in_driver == OWN_HANDLERS_IN_SOURCE_MASKING
    assert ("mask comments and literals with `mask_source` first, adding the language's lexical settings to "
            "`_LEXICONS` and its token handlers to `_TOKEN_HANDLERS` in `source_masking.py` when needed: the table "
            "gives, per language, the handler that reads what a token opens, keyed by the token's last character; "
            "the common handlers are in `masking_lexicon.py`, each language's own in its masking module "
            "(`masking_jvm_php.py` for Kotlin and PHP, `masking_csharp.py`, `masking_swift.py`, and `masking_cpp.py`), "
            "and those of Rust, Go, and Java in `source_masking.py` itself" in _text("docs", "CONTRIBUTING.md"))


def test_contributing_counts_c_family_with_the_module_split_out_of_it():
    family = {"c_family", "c_family_syntax"}
    # and the table of languages (the LEXICON stream's step T: the language rows' preprocessor_directive_lines)
    assert set().union(*(headrace_imports(PACKAGE / f"{name}.py") for name in family)) - family == {"source_masking",
                                                                                                   "language_table"}
    assert ("while `c_family.py` (with `c_family_syntax.py`) imports only `source_masking.py` (and the table of "
            "languages, `language_table.py`, whose language rows say whose text holds preprocessor directive lines),") in \
        _text("docs", "CONTRIBUTING.md")


def test_contributing_says_how_the_repository_checks_itself():
    assert ("### The repository checks itself `headrace check .` at the repository root has no error and passes, and "
            "`tests/test_self_check.py` runs the same check on every tracked file of the scope of "
            "`.headrace/rules.yaml` as part of the test suite: it holds that the check has no error and passes as any "
            "project's check passes (no file at the pass threshold), so " + SIZE_FINDING + " costs its file points "
            "and fails nothing by itself, and it compares each file's findings, but those, with the table in "
            "`tests/_self_check_pins.py` (" + COMPARED_TOO + "). The table can only "
            "shrink: a change that removes findings deletes their lines from the table, and no change adds one. "
            "`.headrace/rules.yaml` states facts "
            "about the repository and is not loosened but for the recorded exceptions to the size limits in its "
            "`overrides` (" + _files_today() + ", kept whole as one coherent tool, with its reason and its review date "
            "there; a record is made only when a different limit is set: a deliberate change of limit is written down) "
            "and the one entry of its `exemptions`; "
            "`tests/test_self_rules.py` holds it to them." in _text("docs", "CONTRIBUTING.md"))  # the exemption's own sentence: tests/test_self_exemption_docs.py


def test_contributing_step_5_says_what_the_self_check_holds():
    """The workflow's step 5 says what tests/test_self_check.py holds: no error, the check passes, and no finding but one
    of the three size limits or of their early signals that the pin table does not hold (the look at defrag/e, M2; the
    lead's ruling of 2026-12-15)"""
    assert ("5. Run `headrace check .` at the repository root; it should have no error and pass, and give no finding, "
            "other than a finding of the three size limits or of their early signals, that the table of pinned "
            "findings, `tests/_self_check_pins.py`, does not hold (see below)." in _text("docs", "CONTRIBUTING.md"))


# The [Unreleased] entry of this change (the designer's word through the user, 2026-12-12: the three sizes are advisory
# values; with design A, a size finding within the range above a limit is an info, beyond it a warning)
ADVISORY_ENTRY = (
    "- The repository's own check of itself no longer fails on a finding of its three size limits: "
    "`tests/test_self_check.py` held that "
    "`headrace check .` on the repository has no error and no warning, and compared every size finding but the info "
    "notes of the early signal with the table of pinned findings, which holds none; it now holds that the check has no "
    "error and passes as any project's check passes (no file at the pass threshold). A file, function or class of the "
    "repository over its size limit, an info within the range above the limit or a warning beyond it, lowers that "
    "file's risk score and is shown, and fails nothing by itself; the findings of the three size limits and of their "
    "early signals (their info notes) are no longer compared with the table of pinned findings, while a nesting-depth "
    "finding and the note of a container function, which the size check also gives, are compared as before, and a "
    "file over its limit is not recorded in `overrides` unless a different limit is being set "
    "for it. No limit and no recorded exception changes.")


def test_the_changelog_says_the_repository_no_longer_fails_itself_on_a_size_finding():
    assert ADVISORY_ENTRY in _changelog.subsection("0.1.0", "Changed")


# The designer's rules for a split, in his words where he wrote them in English and his sentence can stand as it is
# (answers of 2026-12-06, section 3; 2026-12-05 (2), point 2; 2026-12-10 (2), section 2; 2026-12-12, the three sizes,
# point 3), reworded only where his sentence cannot stand in the repository's document (point 2 of 2026-12-05 (2)
# names a review level, L4, that no document of the repository defines; points 5 and 7 of 2026-12-12 name him and the
# three files of that round), and A4 section 5.2 of his package in the lead's translation: a rule of how the work is
# done, which no test of the repository can hold, so the document says it, with a review date and a phrase a search
# will find (his point 6 of 2026-12-12). Carried from repair/rg2-20261212 word for word: it names no number
SPLIT_RULES = (
    "**The rule of no split made only for a count** (looked at again by 2027-06-05). "
    "A size limit is a signal to look at a file, not an order to split it. A split triggered by the signal is made "
    "only when the file's own words name the second responsibility, and the merge message says which. A move made to "
    "get under a count, with no such sentence, is the move the review forbids. The independent review names each new "
    "module and its responsibility in one sentence that does not use the word \"size\", and also names a reason to "
    "change that the module it came from does not have. A merge that adds more than three modules, or whose stated "
    "purpose is to bring a file under a count, goes to an architecture review. No blank line, docstring, comment or "
    "statement is removed, joined or shortened for a count. A new file goes into a module by its responsibility; a file "
    "above its limit whose responsibility is cohesive is not split by reflex. A file that needs a *different* limit "
    "still needs the top-level entry with `reason` and review date. A file over a value is not recorded as an exception "
    "unless a different limit is being set for it. If the repository's own check stops passing at the threshold, no "
    "file is squeezed back under a number: the failure goes to an architecture review with the whole-score picture and "
    "its candidate causes, before the merge.")

# The phrase of his point 6 of 2026-12-12, in the case he wrote it: "Put the \"no split made only for a count\" rule in
# docs/CONTRIBUTING.md with a review date and a phrase a search will find"
SPLIT_PHRASE = "no split made only for a count"


def test_contributing_holds_the_phrase_of_the_split_rule_as_he_wrote_it_beside_its_review_date():
    """A search for his words finds the paragraph, with regard to case or without, and the review date stands beside
    the phrase in the form `by YYYY-MM-DD`"""
    text = _text("docs", "CONTRIBUTING.md")
    assert f"**The rule of {SPLIT_PHRASE}** (looked at again by 2027-06-05)." in text
    # the document names the rule once, in his case, and every mention of it in any case is that heading with its date
    assert text.count(SPLIT_PHRASE) == 1
    mentions = re.findall(re.escape(SPLIT_PHRASE) + r"(\*\* \(looked at again by (\d{4}-\d\d-\d\d)\))?", text, re.IGNORECASE)
    assert [date for _, date in mentions] == ["2027-06-05"]


def test_contributing_makes_no_count_the_trigger_of_a_split():
    """A size limit is a signal to look at a file, not an order to split it (the rule above): no sentence of
    CONTRIBUTING splits a file when it grows past, reaches or goes over a size limit or a count of lines (the look at
    defrag/e, M3; the coordinator's ruling of 2026-12-14, reading (b))"""
    sentences = re.split(r"(?<=[.;:])\s", _text("docs", "CONTRIBUTING.md"))
    triggered = [sentence for sentence in sentences if re.search(r"\bsplit", sentence) and re.search(
        r"\b(grows? past|reach(es)?|goes over|exceeds?|over|above|past) (the |its |a )?(size )?limit|\b\d+ lines\b",
        sentence)]
    assert [sentence for sentence in triggered if not sentence.startswith(("**The rule of", "A size limit is a signal"))
            and "not an order to split" not in sentence and "is not split by reflex" not in sentence] == []


# The [Unreleased] entries that withdrew the exceptions E-1 of two tests (2026-12-08) named the shared limit of then as
# a number and the count of the exceptions then; with the limits by language and three more exceptions withdrawn
# (design A) they say neither (the look at defrag/e, L4)
WITHDRAWN_E1 = "The file is within its size limit, and its exception E-1 is withdrawn from the `overrides` of the rules file."


def test_the_changelog_entries_that_withdraw_an_exception_name_no_limit_as_a_number_and_no_count_of_exceptions():
    changed = _changelog.subsection("0.1.0", "Changed")
    assert changed.count(WITHDRAWN_E1) == 2
    assert re.findall(r"within the limit of \d+ lines|\w+ exceptions are recorded, \w+ of them", changed) == []


def test_contributing_says_how_a_file_over_a_size_limit_is_treated():
    assert SPLIT_RULES in _text("docs", "CONTRIBUTING.md")


# The [Unreleased] entry of the rule for a split (the designer's answer of 2026-12-12, the three sizes, point 6)
SPLIT_RULE_ENTRY = (
    "- docs/CONTRIBUTING.md states the rule of no split made only for a count, to be looked at again by 2027-06-05 "
    "(the designer's answer of 2026-12-12 on the three sizes): a file that needs a different limit is recorded in "
    "`overrides` with its reason and review date, a file over a limit is not recorded as an exception unless a "
    "different limit is being set for it, and a check of the repository that stops passing at the threshold goes to "
    "an architecture review with the whole-score picture before the merge, never answered by squeezing a file under "
    "a number.")


def test_the_changelog_says_contributing_states_the_rule_for_a_split():
    assert SPLIT_RULE_ENTRY in _changelog.subsection("0.1.0", "Changed")


# Every place the repository says when a file over a size limit is recorded in `overrides`, with the sentence it states
# there (the designer's answer of 2026-12-12 on the three sizes: point 3, "A file that needs a *different* limit still
# needs the top-level entry with `reason` and review date ... what remains is the rule that a deliberate change of limit
# is written down", and point 7, "Do not record them as exceptions unless a different limit is being set for them").
# A comment's or a docstring's line breaks and comment marks are read as spaces.
RECORD_RULE = {
    "docs/CHANGELOG.md": (
        "and a file over its limit is not recorded in `overrides` unless a different limit is being set for it.",
        "a file that needs a different limit is recorded in `overrides` with its reason and review date, a file over a "
        "limit is not recorded as an exception unless a different limit is being set for it,"),
    "docs/CONTRIBUTING.md": (
        "a record is made only when a different limit is set: a deliberate change of limit is written down",
        "A file that needs a *different* limit still needs the top-level entry with `reason` and review date. A file "
        "over a value is not recorded as an exception unless a different limit is being set for it."),
    ".headrace/rules.yaml": (
        "A size limit (lines per file, lines per function, methods per class) is a signal to look at a file:",
        "a file over it costs its file points and fails nothing by itself, and is not recorded here unless a different "
        "limit is being set for it; a file that needs a different limit needs its entry, with its `reason` and review "
        "date (a deliberate change of limit is written down).",),
    "tests/test_self_rules.py": (
        "The limits bound the records, not the sizes: a file over a limit with no entry is a finding that costs its "
        "file points and fails nothing by itself (tests/test_self_check.py), and an entry is made only, and then "
        "always, when a different limit is set for a file.",
        "an entry's file exists (an entry may be made before its file exists)"),
}
# What the repository said of the record before 2026-12-12, which his points 3 and 7 replace: that a record is optional,
# or that it comes first (`answers-to-four-points-20261205-2.md`, lines 71-72, "The record comes first")
RETIRED_RECORD_WORDS = ("is optional", "record comes", "recorded first", "comes first")


def _stated(rel: str) -> str:
    """A file's text with its comment marks and line breaks read as spaces"""
    return " ".join(re.sub(r"(?m)^[ \t]*#+ ?", " ", (ROOT / rel).read_text(encoding="utf-8")).split())


def test_every_place_that_says_when_a_file_is_recorded_states_his_rule_and_none_says_it_is_optional_or_first():
    missing = {rel: [sentence for sentence in sentences if sentence not in _stated(rel)]
               for rel, sentences in RECORD_RULE.items()}
    assert {rel: found for rel, found in missing.items() if found} == {}
    retired = {}
    for rel in [*RECORD_RULE, "README.md", "docs/GUIDE.md", "CONFIG.md"]:
        text = _stated(rel)
        for sentence in re.split(r"(?<=[.;:])\s", text):
            if re.search(r"\brecord|\boverrides\b|\bexception", sentence, re.IGNORECASE) and any(
                    word in sentence for word in RETIRED_RECORD_WORDS):
                retired.setdefault(rel, []).append(sentence)
    assert retired == {}


def _files_today() -> str:
    """CONTRIBUTING's count and names of the recorded exceptions (`one file today, `x``), from the rules file"""
    patterns = [entry["pattern"] for entry in recorded_exceptions()]
    return f"{NUMBER_WORDS[len(patterns)]} file{'' if len(patterns) == 1 else 's'} today, {_code(patterns)}"
