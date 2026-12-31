"""scripts/write_language_matrix.py: docs/LANGUAGES.md, the language-by-check matrix with the engine of every cell, is
written from the program's facts (python -m headrace.core_language_matrix, held by tests/test_core_language_matrix.py),
as the example rules files are by scripts/write_example_rules.py. The script imports nothing of Headrace (the
repository's layer rule: the scripts run it as a program). The committed document is what the script writes."""
import importlib.util
import re
from pathlib import Path

from headrace import core_language_matrix

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("write_language_matrix", ROOT / "scripts" / "write_language_matrix.py")
write_language_matrix = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(write_language_matrix)
DOCUMENT = ROOT / "docs" / "LANGUAGES.md"


def test_the_committed_document_is_what_the_script_writes():
    """Mutant: one cell of the committed table typed wrong"""
    assert DOCUMENT.read_text(encoding="utf-8") == write_language_matrix.program_output(), \
        f"write it with: {write_language_matrix.COMMAND}"


def test_the_script_writes_what_the_module_prints():
    assert write_language_matrix.program_output() == core_language_matrix.document()


def test_the_command_is_run_from_the_repository_root():
    assert write_language_matrix.COMMAND == "python3 scripts/write_language_matrix.py"
    assert write_language_matrix.DOCUMENT == DOCUMENT
    assert write_language_matrix.COMMAND in core_language_matrix.document()


# ---------- The documents that name the matrix or say the same ----------

def test_the_readme_language_section_links_the_matrix():
    """One sentence and a link in GUIDE's section of the supported languages (the section is long, so the table is
    a document of its own)"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    section = readme.split("\n## Supported languages\n", 1)[1].split("\n## ", 1)[0]
    assert "[docs/LANGUAGES.md](LANGUAGES.md)" in section


def _matrix_rows() -> dict:
    """label -> {language: the cell of its family} of the committed matrix"""
    from test_conformance_language_docs import _table
    from headrace.language_table import FAMILY_ROWS
    rows = _table(DOCUMENT.read_text(encoding="utf-8"), "| Check |")
    return {cells[0]: {name: part for family, cell in zip(FAMILY_ROWS, cells[1:])
                       for name, part in _per_language(family.languages, cell).items()}
            for cells in rows}


def _per_language(languages, cell: str) -> dict:
    """A family's cell for each of its languages: the cell itself where they agree, else each "<title>: <text>" part
    (core_language_matrix.family_cell; Java's and Kotlin's cells differ since the kinds of queue row KN-1)"""
    from headrace.language_table import ROW
    prefixes = [f"{ROW[name].title}: " for name in languages]
    if len(languages) < 2 or not cell.startswith(prefixes[0]):
        return {name: cell for name in languages}
    parts, rest = {}, cell
    for index, (name, prefix) in enumerate(zip(languages, prefixes)):
        rest = rest[len(prefix):]
        end = rest.find("; " + prefixes[index + 1]) if index + 1 < len(prefixes) else len(rest)
        parts[name], rest = rest[:end], rest[end + 2:]
    return parts


SIZE_ROWS = {"`max_file_lines`": "File length", "`max_function_lines`": "Function length",
             "`max_class_methods`": "Methods per class", "`max_nesting`": "Nesting depth"}


def test_the_config_size_table_agrees_with_the_matrix():
    """CONFIG.md's "Applies to" of each size limit names the languages whose cell of the matrix runs the check, and
    after the words of the extra those whose cell is tree-sitter, and the others with their engine's words as the
    matrix gives them (the two documents compared, each also held to the program on its own). Mutant: a cell of the
    matrix typed as not made"""
    from test_conformance_language_docs import TREE_SITTER_WORDS, _languages_named, _table
    words = core_language_matrix.ENGINE_WORDS
    config = {cells[0]: cells[-1] for cells in _table((ROOT / "CONFIG.md").read_text(encoding="utf-8"),
                                                      "| Field | Default | Applies to |")}
    matrix = _matrix_rows()
    for key, label in SIZE_ROWS.items():
        cells = matrix[label]
        running = {name for name, cell in cells.items() if cell != words[None]}
        tree_sitter = {name for name, cell in cells.items() if cell.startswith(words[core_language_matrix.TREE_SITTER])}
        before, qualifier, _ = config[key].partition(TREE_SITTER_WORDS)
        assert set(_languages_named(config[key])) == running, key
        assert set(_languages_named(before.rsplit(";", 1)[-1] if qualifier else "")) == tree_sitter, key
        for language, engine_words in _engine_words_named(config[key]):
            assert engine_words and cells[language].startswith(engine_words), (key, language, engine_words)


def _engine_words_named(cell: str) -> list:
    """(language, the words in the parentheses that follow it) for each language a cell names outside parentheses
    and that is not behind the words of the extra: a group of languages is followed by its engine's words, as the
    matrix words them (review L3)"""
    from test_conformance_language_docs import TREE_SITTER_WORDS, _NAMED, _languages_named
    found = []
    for match in _NAMED.finditer(cell):
        before = cell[:match.start()]
        if before.count("(") > before.count(")"):
            continue  # a name inside an engine's words (Python's `ast`)
        rest = cell[match.end():]
        opening, qualifier = rest.find("("), rest.find(TREE_SITTER_WORDS)
        if 0 <= qualifier and (opening < 0 or qualifier < opening):
            continue
        words = rest[opening + 1:].split(")")[0].split(";")[0] if opening >= 0 else ""
        found += [(language, words) for language in _languages_named(match.group())]
    return found


# The GUIDE sentence that says what the tree-sitter extra adds (review, note N1)
EXTRA_SENTENCE = "The optional `tree-sitter` extra adds "
# Every clause of the GUIDE that says what tree-sitter provides, found by a search (second look, N4)
PROVIDES = re.compile(r"tree-sitter provides ([^;.]*)")


def _made_by_the_extra(languages) -> set:
    from headrace.language_checks import CELLS, TREE_SITTER
    return {check for (language, check), cell in CELLS.items() if cell.engine == TREE_SITTER and language in languages}


def test_the_readme_names_every_check_the_extra_makes():
    """The sentence on the extra, and every clause "tree-sitter provides ..." of the GUIDE, name every check whose cell
    is tree-sitter for the languages the clause names (all where it names none), and say no "alone". Mutant: one
    language's clause names function length alone"""
    from test_conformance_language_docs import _languages_named
    from headrace.languages import LANGUAGE_NAMES
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    sentence = readme.split(EXTRA_SENTENCE, 1)[1].split(". ", 1)[0]
    assert all(check in sentence for check in _made_by_the_extra(LANGUAGE_NAMES)), sentence
    clauses = PROVIDES.findall(readme)
    assert len(clauses) >= 8, clauses
    for clause in clauses:
        named = set(_languages_named(clause)) or set(LANGUAGE_NAMES)
        assert all(check in clause for check in _made_by_the_extra(named)) and " alone" not in clause, clause
