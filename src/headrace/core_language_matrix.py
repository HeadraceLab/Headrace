"""
Core language matrix - the language-by-check matrix with the engine of every cell, as docs/LANGUAGES.md shows it (the
designer's reply 12, Q3 item 6)

The rows are every check of the product: the checks of a file of the table of languages (language_checks.CHECK_NAMES),
the checks of the r section (R_SECTION_CHECKS), and the kinds of finding no such check makes, but those of a check that
could not look at its file (core_findings.KINDS without runs_as, outside FULL_TYPES). The columns are the families of
the table of languages (language_table.FAMILY_ROWS). Each cell is read from the program's tables: the cell of
language_checks (its engine, the engines of its parts where they differ, its remark, the shapes of function not
measured), the cell of the r section, or the engine the kind's row states (core_findings.Kind.engine). No cell is
written by hand. Run as a program it prints the document; scripts/write_language_matrix.py writes it.
"""
import sys

from . import core_findings
from .checkers.naming_languages import CPP_FRAMEWORK_NAMES
from .language_checks import (BY_CONTENT, BY_PATH, CELLS, CHECK_NAMES, COMPILED_FOR_TESTS, CODE_READ_BY, EDGES_LEFT_OUT, FILE_NAME, LEFT_OUT_FORMS, LINE_COUNT, NOT_MADE, NOTE_WITHOUT_TREE_SITTER, R_ONLY,
                              R_SECTION_CELLS, R_SECTION_CHECKS, REMARKS, TEST_CODE, TEST_CODE_LEFT_OUT, TEST_EDGES, PYTHON_LEXER, TREE_SITTER,
                              UNMEASURED_BY_CHECK, UNMEASURED_SHAPES)
from .language_table import AST, FAMILY_ROWS, OWN, PROGRAM, READER, ROW, ROWS

# The words of each engine in the document (None: the check is not made for the language)
ENGINE_WORDS = {AST: "Python's `ast`", OWN: OWN, TREE_SITTER: "tree-sitter, with the `tree-sitter` extra",
                PYTHON_LEXER: "masked lines of Headrace's Python lexer", LINE_COUNT: LINE_COUNT, FILE_NAME: FILE_NAME,
                PROGRAM: PROGRAM, None: "not made for this language"}
# The remark of a check that reads no syntax where it reads the file's code as well (language_checks.CODE_READ_BY)
READS_TOO = "and reads {words}"
# The remark of a check that runs off by default (the designer's words in quotes, entry 4 of 2026-12-03: the cell says
# "available, off by default"; the lead's ruling NS7 A), with the key that switches it on (language_checks.DEFAULT_OFF)
OFF_BY_DEFAULT = "available, off by default: set {key}"
LEGEND = (
    ("Python's `ast`", "the standard library's parser of the interpreter that runs Headrace."),
    ("masked lines of Headrace's Python lexer", "the lines of the source with comments and the text of strings masked "
                                                "by Headrace's own lexer, which reads them by the grammar of Python 3.14 "
                                                "on every interpreter and keeps the code of the fields of f-strings and "
                                                "t-strings."),
    (OWN, "the recognizers, lexicons and R reader of Headrace, which read the source after its comments and literals "
          "are masked."),
    ("tree-sitter, with the `tree-sitter` extra",
     f"without the extra the check is not made, and the result carries {NOTE_WITHOUT_TREE_SITTER}."),
    (LINE_COUNT, "the count of the file's lines, whatever a reader makes of the file."),
    (FILE_NAME, "the file's name and the names of the files beside it, whatever a reader makes of the file."),
    (PROGRAM, "the program the rules file names in `second_opinion` (CONFIG.md, section 18), whatever the language."),
    ("not made for this language", f"the check does not run for a file of the family; for a check of a file the "
                                   f"result carries {NOT_MADE}, and a check of the r section is {R_ONLY}."),
    ("available, off by default", "the check runs once the rules set the key the cell names (CONFIG.md); until then "
                                  "the result of methods per class carries a skipped_checks note that names the check "
                                  "and the key."),
    (f"test code left out {BY_PATH}", "the check leaves out a file that is test code by the path rule of its language "
                                       "(CONFIG.md, section 6) or that lies in a test location the project declares (a "
                                       "PHP package's `autoload-dev` paths, a C# test project, a Swift test module). "
                                       "Methods per class uses it because a misjudged test file there is only noise, "
                                       "and the content rule misreads the test frameworks' own library headers "
                                       "(docs/GUIDE.md, Known limitations). R's `implicit_global` and entry-point rule use it "
                                       "because test code defines and reads shared state on purpose, and a test file "
                                       "is not an entry point of the project."),
    (f"test code left out {BY_CONTENT}", "the same, and a file that is test code by what it contains, where the "
                                         "language gives a rule of content: for C++ a test head or an include of a "
                                         "test framework, for Rust a module compiled only for tests and its test "
                                         "functions. Duplicate detection uses it because test code duplicates on "
                                         "purpose, so a test file in an odd place must be recognised by what it "
                                         "contains."),
    (EDGES_LEFT_OUT.format(COMPILED_FOR_TESTS),
     "the check leaves out a `use` that only test code compiles (under a `#[cfg(...)]` that requires `test`, on the "
     "`use` or around it, inside a test function, in a file of a test target, or in a file that a `#[cfg(test)] mod` "
     "declaration puts in the tests). Rust's dependency cycles use it because a module compiled only for tests that "
     "imports its parent closes a cycle that is not a cycle of the product."),
    ("test functions left out", "naming does not judge the names of the functions the cell names (the types and "
                                "constants of test code are checked); where a cell names none, every function of "
                                "test code is judged. Test functions are named by the framework's convention "
                                "(`test_x`, `TestX`, `should_x`), not by the project's naming style, so judging them "
                                "by it is noise."),
    ("(...)", "a remark after the engine: what the program states of the cell, read from its tables."),
)


# GoogleTest's methods the naming check leaves out, written from the code's one list (the lead's ruling M3 of
# 2026-12-09), in the place language_checks.NAMING_TEST_FUNCTIONS leaves for them
GTEST_METHODS = ", ".join(f"`{name}`" for name in CPP_FRAMEWORK_NAMES[:-1]) + f" and `{CPP_FRAMEWORK_NAMES[-1]}`"
# The rows of the table of test-code predicates with the row of dependency cycles, a kind of its own, joined by the
# kind's name (language_checks.TEST_EDGES), and the words of what each check leaves out
TEST_CODE_ROWS = {**{check: {language: words.format(gtest_methods=GTEST_METHODS) for language, words in row.items()}
                     for check, row in TEST_CODE.items()},
                  core_findings.KIND.dependency_cycle: TEST_EDGES}
FORMS = {**LEFT_OUT_FORMS, core_findings.KIND.dependency_cycle: EDGES_LEFT_OUT}


def _kinds_of_their_own() -> tuple:
    return tuple(kind for kind in core_findings.KINDS if not kind.runs_as and kind.name not in core_findings.FULL_TYPES)


def checks() -> tuple:
    """The rows: every check of the product, in the order of the tables"""
    names = list(CHECK_NAMES) + list(R_SECTION_CHECKS)
    names += [check for kind in core_findings.KINDS for check in kind.runs_as if check not in names]
    return tuple(names) + tuple(kind.name for kind in _kinds_of_their_own())


def _engine(check: str, language: str):
    if check in CHECK_NAMES:
        return CELLS[(language, check)].engine
    if check in R_SECTION_CHECKS:
        return OWN if R_SECTION_CELLS[(language, check)] == OWN else None
    if ROW[language].family not in core_findings.languages(check):
        return None
    engine = core_findings.BY_NAME[check].engine
    return ROW[language].reader if engine == READER else engine


def _remark(check: str, language: str) -> str:
    off = CELLS[(language, check)].default_off if check in CHECK_NAMES else ""
    remark = REMARKS.get((language, check), "")
    if check in CODE_READ_BY and language in CODE_READ_BY[check]:
        remark = READS_TOO.format(words=CODE_READ_BY[check][language])
    shapes = UNMEASURED_BY_CHECK.get(check, {}).get(language, ())
    if shapes:
        remark = "not measured: " + ", ".join(UNMEASURED_SHAPES[language][shape] for shape in shapes)
    remark = f" ({remark})" if remark else ""
    test = TEST_CODE_ROWS.get(check, {}).get(language)
    remark += f" ({FORMS.get(check, TEST_CODE_LEFT_OUT).format(test)})" if test else ""
    return f" ({OFF_BY_DEFAULT.format(key=off)}){remark}" if off else remark


def cell(check: str, language: str) -> str:
    """The words of a language's cell: its engine's, or each part's where their engines differ, and its remark"""
    parts = CELLS[(language, check)].parts if check in CHECK_NAMES else ()
    text = "; ".join(f"{name}: {ENGINE_WORDS[engine]}" for name, engine in parts) if parts else \
        ENGINE_WORDS[_engine(check, language)]
    return text + _remark(check, language)


def family_cell(by_language: dict) -> str:
    """A family's cell: the one text where its languages agree, else each language's title and text"""
    if len(set(by_language.values())) == 1:
        return next(iter(by_language.values()))
    return "; ".join(f"{ROW[language].title}: {text}" for language, text in by_language.items())


def _label(check: str) -> str:
    if check in R_SECTION_CHECKS:
        return f"R structure: `{check}`"
    kind = core_findings.BY_NAME.get(check)
    return kind.readme_feature if kind is not None and not kind.runs_as else check[0].upper() + check[1:]


def matrix() -> str:
    """The Markdown table: one row per check, one column per family"""
    head = ["Check"] + [", ".join(ROW[name].title for name in family.languages) for family in FAMILY_ROWS]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for check in checks():
        cells = [family_cell({language: cell(check, language) for language in family.languages})
                 for family in FAMILY_ROWS]
        lines.append("| " + " | ".join([_label(check)] + cells) + " |")
    return "\n".join(lines) + "\n"


# The section on the holes of strings, below the matrix and its legend (ledger row N-53): its heading, the sentence
# before the table, and the sentence for the languages the table does not list
HOLES_HEADING = "## Strings with holes"
HOLES_INTRO = ("The notations of the holes of a string whose code is read as code, the text of the string around them "
               "masked: every check that reads the masked source reads that code as it reads the same code on its own "
               "line. Written from the table of languages (its column "
               "`hole_notations`).")
NO_HOLES = "In the other languages the masked source keeps the code of no hole of a string."


def holes() -> str:
    """The section on the holes of strings: one line for each language whose row names hole notations, its title and
    its notations as the row writes them"""
    lines = ["| Language | Holes |", "|---|---|"]
    lines += [f"| {row.title} | " + ", ".join(f"`{notation}`" for notation in row.hole_notations) + " |"
              for row in ROWS if row.hole_notations]
    return f"{HOLES_HEADING}\n\n{HOLES_INTRO}\n\n" + "\n".join(lines) + f"\n\n{NO_HOLES}\n"


def document() -> str:
    """The whole of docs/LANGUAGES.md"""
    legend = "".join(f"- {words}: {meaning}\n" for words, meaning in LEGEND)
    return ("# Languages and checks\n\n"
            "Each check of Headrace, one row each, and each language family, one column each: a cell names the engine "
            "the check reads a file of the family with. The table is written from the program's own tables by "
            f"`python3 scripts/write_language_matrix.py`, and a test holds this file to what it writes.\n\n"
            f"{matrix()}\nThe engines:\n\n{legend}\n{holes()}")



if __name__ == "__main__":
    sys.stdout.write(document())
