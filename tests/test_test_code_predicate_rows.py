"""Three more rows of the table of test-code predicates (the designer's answer 12 (b) of 2026-12-08), each with the
predicate it uses and his reason:

- "Naming of functions": "Test functions are named by the framework's convention (`test_x`, `TestX`, `should_x`), not
  by the project's naming style, so judging them by it is noise"
- "R's `implicit_global` and entry-point rule": "Test code defines and reads shared state on purpose, and a test file
  is not an entry point of the project"
- "Rust's test-only cycle edges": "A module compiled only for tests that imports its parent closes a cycle that is not
  a cycle of the product"

The rows are language_checks.TEST_CODE's, docs/LANGUAGES.md is written from them (core_language_matrix), and each
cell is held here to what the check does with a file of test code and with its control: every half a cell states
(naming), and every place a rule names (Rust's cycles), each planted, with the cases the rule does not name as its
controls."""
import re
from pathlib import Path

import pytest

from headrace import Headrace, core_language_matrix
from headrace.checkers.naming_languages import CPP_FRAMEWORK_NAMES
from headrace.language_checks import BY_CONTENT, BY_PATH, NAMING_TEST_FUNCTIONS, TEST_CODE, TEST_EDGES
from headrace.language_table import ROWS

from predicate_samples import GTEST_METHODS, NAMING_HALVES, NAMING_MARKERS, NAMING_SAMPLES

WHY_NAMING = ("Test functions are named by the framework's convention (`test_x`, `TestX`, `should_x`), not by the "
              "project's naming style, so judging them by it is noise.")
# His sentences inside the legend's sentence "<check> uses it because ...": the first letter lowered (the lead's
# ruling of 2026-12-08, as for 11e)
WHY_R = ("R's `implicit_global` and entry-point rule use it because test code defines and reads shared state on "
         "purpose, and a test file is not an entry point of the project.")
WHY_RUST = ("Rust's dependency cycles use it because a module compiled only for tests that imports its parent closes a "
            "cycle that is not a cycle of the product.")
# The rule of Rust's cycles, a rule of its own (neither "by its path" nor "by its path and its content": the lead's
# ruling H1 of 2026-12-09), in the words of docs/CHANGELOG.md's entry "Rust test code in file cycles"
COMPILED_FOR_TESTS = "the uses that only test code compiles"
FOUR_PLACES = ("(under a `#[cfg(...)]` that requires `test`, on the `use` or around it, inside a test function, in a "
               "file of a test target, or in a file that a `#[cfg(test)] mod` declaration puts in the tests)")
LANGUAGES = tuple(row.name for row in ROWS)
ROOT = Path(__file__).resolve().parent.parent


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


# ---------- the rows of the table ----------

def test_the_naming_row_names_the_test_functions_of_eight_languages():
    assert set(TEST_CODE["naming"]) == {"python", "go", "java", "kotlin", "php", "csharp", "swift", "cpp"}
    assert TEST_CODE["naming"] is NAMING_TEST_FUNCTIONS


def test_the_r_rows_and_the_rust_row():
    assert TEST_CODE.get("implicit_global") == {"r": BY_PATH}
    assert TEST_CODE.get("script_structure") == {"r": BY_PATH}
    assert TEST_EDGES == {"rust": COMPILED_FOR_TESTS}
    assert COMPILED_FOR_TESTS not in (BY_PATH, BY_CONTENT)
    assert core_language_matrix.TEST_CODE_ROWS["dependency_cycle"] is TEST_EDGES


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_cell_of_the_three_rows_carries_its_words_or_none(language):
    naming = core_language_matrix.cell("naming", language)
    written = core_language_matrix.TEST_CODE_ROWS["naming"]
    assert naming.endswith(f" (test functions left out: {written[language]})") \
        if language in NAMING_TEST_FUNCTIONS else "left out" not in naming
    expected = {"implicit_global": "(test code left out by its path)",
                "script_structure": "(test code left out of the entry-point rule by its path)"}
    for check, words in expected.items():
        text = core_language_matrix.cell(check, language)
        assert text.endswith(words) if language == "r" else "left out" not in text
    cycles = core_language_matrix.cell("dependency_cycle", language)
    assert cycles.endswith(f"({COMPILED_FOR_TESTS} left out)") if language == "rust" else "left out" not in cycles


def test_the_cpp_cell_names_googletest_s_methods_from_the_code_s_list():
    """The cell is written from checkers.naming_languages.CPP_FRAMEWORK_NAMES, the one list (the lead's ruling M3 of
    2026-12-09): exactly its names, in its order, no "such as"; a name added to the list appears in the cell"""
    cell = core_language_matrix.cell("naming", "cpp")
    assert "such as" not in cell.split("GoogleTest's methods ", 1)[-1].split(", wherever", 1)[0]
    named = re.findall(r"`([^`]+)`", cell.split("GoogleTest's methods ", 1)[-1].split(", wherever", 1)[0])
    assert named == list(CPP_FRAMEWORK_NAMES)
    assert named == list(GTEST_METHODS)  # the five CONFIG.md section 3 names, planted in NAMING_HALVES


def _config_section_3() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    return text.split("\n## 3. ", 1)[1].split("\n## 4. ", 1)[0]


def test_the_python_cell_points_to_config_md_section_3_and_names_only_names_it_gives():
    """Python has no single list (the lead's ruling L5 of 2026-12-09): the cell names CONFIG.md, section 3, in the
    form the legend names a section, and every name the cell gives is one that section gives"""
    cell = core_language_matrix.cell("naming", "python").split("(test functions left out: ", 1)[-1]
    section = _config_section_3()
    assert "CONFIG.md, section 3" in cell and section.startswith("Naming")
    named = re.findall(r"`([^`]+)`", cell)
    assert named
    for name in named:
        stem = name[:-3] if name.endswith("...") else name
        sentence = next((line for line in section.splitlines() if f"`{stem}`" in line), "")
        assert sentence, name
        assert not name.endswith("...") or "names starting with them" in sentence, name


def _legend() -> dict:
    """The legend's entries: the words of a cell -> what they mean"""
    document = core_language_matrix.document()
    entries = document.split("The engines:\n\n", 1)[1].splitlines()
    return dict(" ".join(entry[2:].split()).split(": ", 1) for entry in entries if entry.startswith("- "))


def test_the_legend_gives_his_three_reasons():
    document = " ".join(core_language_matrix.document().split())
    assert "- test functions left out: " in document
    assert WHY_NAMING in document
    assert WHY_R in document
    assert WHY_RUST in document


def test_the_legend_s_entry_of_rust_s_cycles_names_the_rule_the_code_asks():
    """One entry for the rule, with the four places as the CHANGELOG's entry gives them, and his reason in it; the
    entry "by its path and its content" no longer speaks of the cycles (the lead's ruling H1 of 2026-12-09)"""
    legend = _legend()
    entry = legend.get(f"{COMPILED_FOR_TESTS} left out", "")
    assert f"a `use` that only test code compiles {FOUR_PLACES}" in entry
    assert entry.endswith(WHY_RUST)
    assert "cycle" not in legend.get(f"test code left out {BY_CONTENT}", "cycle")
    changelog = " ".join((ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8").split())
    assert f"- Rust test code in file cycles: a `use` that only test code compiles {FOUR_PLACES} counts for no file " \
           "cycle" in changelog


def test_the_document_is_what_the_writer_writes():
    assert (ROOT / "docs" / "LANGUAGES.md").read_text(encoding="utf-8") == core_language_matrix.document()


# ---------- each cell against the behaviour ----------

def _named(guard: Headrace, rel: str, name: str):
    return [v.message for v in guard.check_file(rel).violations if v.type == "naming" and f"'{name}'" in v.message]


def _naming_project(root: Path, language: str, files: dict) -> Headrace:
    return Headrace(str(_write(root, {".headrace/rules.yaml": f"language: {language}\n", **NAMING_MARKERS[language],
                                    **files})))


HALVES = [(language, number) for language, halves in NAMING_HALVES.items() for number in range(len(halves))]


@pytest.mark.parametrize("language, number", HALVES)
def test_each_half_of_a_naming_cell_is_what_naming_does(tmp_path, language, number):
    """Each half a cell states is in the cell, and planted: the functions it names, with names that break the style,
    take no naming finding; the same name where the half does not hold, or another function of the same file, takes
    one (the control, so a half is never judged on a silent check)"""
    words, files, left_out, judged = NAMING_HALVES[language][number]
    assert words in core_language_matrix.cell("naming", language), (language, words)
    guard = _naming_project(tmp_path, language, files)
    for rel, name in judged:
        assert _named(guard, rel, name), (language, words, rel, name)
    for rel, name in left_out:
        assert not _named(guard, rel, name), (language, words, rel, name)


@pytest.mark.parametrize("language", sorted(NAMING_SAMPLES))
def test_where_a_cell_names_none_every_function_of_test_code_is_judged(tmp_path, language):
    """The legend: "where a cell names none, every function of test code is judged": a test function and a helper of
    a test file alike take a naming finding"""
    files, judged = NAMING_SAMPLES[language]
    assert "left out" not in core_language_matrix.cell("naming", language)
    guard = _naming_project(tmp_path, language, files)
    for rel, name in judged:
        assert _named(guard, rel, name), (language, rel, name)


def test_every_language_s_naming_cell_is_planted():
    assert set(NAMING_HALVES) == set(NAMING_TEST_FUNCTIONS)
    assert set(NAMING_SAMPLES) == set(LANGUAGES) - set(NAMING_HALVES)


GLOBALS = "r:\n  implicit_globals: {enabled: true}\n  entry_points: [run.R]\ntest_presence:\n  enabled: false\n"


def _r_findings(root: Path, rel: str, kind: str):
    return [v.message for v in Headrace(str(root), language="r").check_file(rel).violations if v.type == kind]


def test_implicit_global_leaves_a_test_file_out_as_the_checked_file_and_as_a_definer(tmp_path):
    files = {".headrace/rules.yaml": GLOBALS, "run.R": "x <- 1\n", "a.R": "limit <- 1\n",
             "tests/testthat/test-a.R": "y <- limit\n", "use.R": "y <- limit\n",
             "tests/testthat/helper-b.R": "threshold <- 2\n", "use2.R": "z <- threshold\n"}
    root = _write(tmp_path, files)
    assert _r_findings(root, "use.R", "implicit_global")  # the control: a script reading another's global
    assert _r_findings(root, "tests/testthat/test-a.R", "implicit_global") == []
    assert _r_findings(root, "use2.R", "implicit_global") == []  # a name only a test file defines
    _write(root, {"b.R": "threshold <- 2\n"})
    assert _r_findings(root, "use2.R", "implicit_global")  # the control: the same name defined in a script


def test_the_entry_point_rule_leaves_a_test_file_out(tmp_path):
    source = "source('a.R')\n"
    root = _write(tmp_path, {".headrace/rules.yaml": GLOBALS, "run.R": source, "a.R": "f <- function() 1\n",
                             "scripts/b.R": source, "tests/testthat/test-b.R": source})
    assert any("source" in message for message in _r_findings(root, "scripts/b.R", "script_structure"))
    assert not any("source" in message for message in _r_findings(root, "tests/testthat/test-b.R", "script_structure"))


CARGO = '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n'
A_USES_B = "use crate::b::x;\npub fn y() { x() }\n"


def _cycles(root: Path, files: dict, language: str):
    guard = Headrace(str(_write(root, files)), language=language)
    return guard._checker.detect_file_cycles(guard.project_map)


COMMON = {"Cargo.toml": CARGO, "src/lib.rs": "mod a;\nmod b;\n", "src/a.rs": A_USES_B}
# The places of the rule (the words of the legend's entry, the project, the cycle reported: none)
LEFT_OUT = {
    "under a cfg on the use": ("under a `#[cfg(...)]` that requires `test`, on the `use`",
                               {**COMMON, "src/b.rs": "#[cfg(all(test, unix))]\nuse crate::a::y;\npub fn x() {}\n"}),
    "under a cfg around the use": ("or around it",
                                   {**COMMON, "src/b.rs": "pub fn x() {}\n#[cfg(test)]\nmod tests {\n"
                                                          "    use crate::a::y;\n}\n"}),
    "inside a test function": ("inside a test function",
                               {**COMMON, "src/b.rs": "pub fn x() {}\n\n#[test]\nfn uses_a() {\n"
                                                      "    use crate::a::y;\n    y();\n}\n"}),
    "a file of a test target": ("in a file of a test target",
                                {"Cargo.toml": CARGO, "src/lib.rs": "", "tests/it/main.rs": "mod a;\nmod b;\n",
                                 "tests/it/a.rs": A_USES_B, "tests/it/b.rs": "use crate::a::y;\npub fn x() {}\n"}),
    "a #[cfg(test)] mod": ("in a file that a `#[cfg(test)] mod` declaration puts in the tests",
                           {**COMMON, "src/lib.rs": "mod a;\n#[cfg(test)]\nmod b;\n",
                            "src/b.rs": "use crate::a::y;\npub fn x() {}\n"}),
}
# Test code by the path rule alone (CONFIG.md, section 6), and the control: the cycle is reported
_A_USES = "use crate::{}::x;\npub fn y() {{ x() }}\n"
REPORTED = {
    "the control": ({**COMMON, "src/b.rs": "use crate::a::y;\npub fn x() {}\n"}, ["src/a.rs", "src/b.rs"]),
    **{f"src/{name}.rs": ({"Cargo.toml": CARGO, "src/lib.rs": f"mod a;\nmod {name};\n",
                           "src/a.rs": _A_USES.format(name), f"src/{name}.rs": "use crate::a::y;\npub fn x() {}\n"},
                          ["src/a.rs", f"src/{name}.rs"]) for name in ("foo_test", "b_tests")},
    "benches/bn/": ({"Cargo.toml": CARGO, "src/lib.rs": "", "benches/bn/main.rs": "mod a;\nmod b;\n",
                     "benches/bn/a.rs": A_USES_B, "benches/bn/b.rs": "use crate::a::y;\npub fn x() {}\n"},
                    ["benches/bn/a.rs", "benches/bn/b.rs"]),
}


@pytest.mark.parametrize("place", sorted(LEFT_OUT))
def test_rust_leaves_the_uses_only_test_code_compiles_out_of_the_cycles(tmp_path, place):
    """Each place the legend's entry names, planted: the use that closes the cycle is left out"""
    words, files = LEFT_OUT[place]
    assert words in _legend().get(f"{COMPILED_FOR_TESTS} left out", "")
    assert _cycles(tmp_path, files, "rust") == [], place


@pytest.mark.parametrize("case", sorted(REPORTED))
def test_rust_s_cycles_do_not_ask_the_path_rule(tmp_path, case):
    """A file that is test code by its path alone (src/*_test.rs, src/*_tests.rs, a bench target's files) is not
    left out: its cycle is reported, as the plain use's is"""
    files, cycle = REPORTED[case]
    assert _cycles(tmp_path, files, "rust") == [cycle], case


def test_another_language_s_cycle_through_a_test_file_is_a_cycle(tmp_path):
    """The other languages' cells say nothing: Python's cycle through a file under tests/ is reported"""
    files = {"pyproject.toml": "[project]\nname='p'\n", "tests/__init__.py": "", "tests/helper.py": "import tests.other\n",
             "tests/other.py": "import tests.helper\n"}
    assert _cycles(tmp_path, files, "python") == [["tests/helper.py", "tests/other.py"]]
