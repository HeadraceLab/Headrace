"""Queue row AZL-57: docs/API.md said that function length and duplicate bodies get a note that the code does not
close only where tree-sitter reads the file. Where the tree-sitter worker process could not parse the file (it timed
out, exceeded its memory limit, failed, had no usable grammar for it, or was disabled after repeated failures), the
count decides (core_unclosed.tree_reads_cleanly is False then): a file without functions to measure gets the notes,
and a file with them has the check's own sentence that says which in their place. The same holds for the
JavaScript/TypeScript rule of the count, in a .jsx or .tsx file too. Pinned here against the program, in a TSX file
and in a Go file (a language read without JSX), for two of the reasons. AZL-63: R's functions are not tree-sitter's
(Headrace measures them with its own reader), so in R the count decides alone; the sentence says so."""
from pathlib import Path

import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.ts_worker import TIMED_OUT, WORKER_DISABLED, TreeSitterFailure

ROOT = Path(__file__).resolve().parents[1]
UNCLOSED_WORDS = ("do not close", "does not close")
# The worker's reasons the tests stage, with the words of the check's own sentence for each
REASONS = {TIMED_OUT: "tree-sitter timed out on this file",
           WORKER_DISABLED: "tree-sitter worker disabled after repeated failures"}
# Per language: the file, its label in the notes, the rules file (None: the default rules), code without functions
# whose brackets do not close, and a function to measure after the open bracket
LANGUAGES = {
    "tsx": ("src/a.tsx", "JavaScript/TypeScript", None, "const a = [1,\nconst b = 2;\nconst c = 3;\n",
            "export function f(x: number) {\n  return x + 1;\n}\n"),
    "go": ("src/a.go", "Go", "language: go\n", "package a\n\nvar a = []int{1,\nvar b = 2\nvar c = 3\n",
           "func f(x int) int {\n\treturn x + 1\n}\n"),
}
TREE_CHECKS = ("function length for {label}", "duplicate bodies for {label}")
FAILURES = ("where the tree-sitter worker process could not parse the file (it timed out, exceeded its memory limit, "
            "failed, had no usable grammar for it, or was disabled after repeated failures)")
TREE_SENTENCE = ("Function length and duplicate bodies, which measure the functions in tree-sitter's tree outside R, "
                 "get one "
                 "only where tree-sitter reads the file and its tree holds an error node (or, outside "
                 "JavaScript/TypeScript, where a literal or comment is left open), or " + FAILURES + ", where the "
                 "count decides (a file with functions to measure has, in its place, the check's own sentence that "
                 "says which); in R, whose functions Headrace measures with its own reader, with or without the "
                 "`tree-sitter` extra, the count decides alone.")
JS_SENTENCE = ("a sentence is given only where tree-sitter reads the file and its tree holds an error node "
               "(JavaScript: also in the TSX grammar) or where the tree-sitter worker process could not parse the "
               "file (in any of the five cases named above; the count decides then, in a `.jsx` or `.tsx` file too), "
               "and,")


def _api_item() -> str:
    text = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    items = [line for line in text.split("\n") if "the code's brackets do not close after line <N>" in line]
    assert len(items) == 1
    return " ".join(items[0].split())


def test_the_api_states_the_tree_checks_rule_with_the_failures_of_tree_sitter():
    item = _api_item()
    assert TREE_SENTENCE in item
    assert "get one only where tree-sitter reads the file and its tree holds an error node (or, outside " \
           "JavaScript/TypeScript, where a literal or comment is left open)." not in item


def test_the_api_states_the_count_rule_of_js_ts_with_the_failures_of_tree_sitter():
    assert JS_SENTENCE in _api_item()


def _notes(tmp_path, monkeypatch, language: str, reason: str, with_function: bool) -> list:
    parser = tree_sitter_parser.get_tree_sitter_parser()

    def failed(file_path, content):
        raise TreeSitterFailure(reason, counted=False)

    monkeypatch.setattr(parser, "parse_file", failed)
    rel, _label, rules, code, function = LANGUAGES[language]
    if rules is not None:
        (tmp_path / ".headrace").mkdir(exist_ok=True)
        (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    text = code + function if with_function else code
    return [str(note) for note in Headrace(str(tmp_path)).check_new_code(rel, text).skipped_checks]


@pytest.mark.parametrize("reason", sorted(REASONS))
@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_where_the_worker_could_not_parse_a_file_without_functions_gets_the_notes(tmp_path, monkeypatch, language,
                                                                                    reason):
    label = LANGUAGES[language][1]
    notes = _notes(tmp_path, monkeypatch, language, reason, with_function=False)
    unclosed = [note for note in notes if any(words in note for words in UNCLOSED_WORDS)]
    checks = [check.format(label=label) for check in TREE_CHECKS]
    if not tree_sitter_parser.get_tree_sitter_parser().is_available():
        assert not any(note.startswith(tuple(checks)) for note in unclosed)
        return
    for check in checks:
        assert any(note.startswith(check + " (the code's brackets do not close") for note in unclosed), check


def test_where_the_worker_could_not_parse_a_file_with_functions_has_the_checks_own_sentence(tmp_path, monkeypatch):
    """One test over the languages and the reasons, so that it is one skip without the extra"""
    if not tree_sitter_parser.get_tree_sitter_parser().is_available():
        pytest.skip("the tree-sitter extra is not installed")
    for language in sorted(LANGUAGES):
        for reason, words in sorted(REASONS.items()):
            project = tmp_path / f"{language}-{reason}"
            project.mkdir()
            with monkeypatch.context() as patch:
                notes = _notes(project, patch, language, reason, with_function=True)
            for check in TREE_CHECKS:
                check = check.format(label=LANGUAGES[language][1])
                assert f"{check} ({words})" in notes, (language, reason, notes)
                assert not any(note.startswith(check + " (the code's brackets") for note in notes), (language, reason)


def test_in_r_the_count_decides_alone(tmp_path):
    """AZL-63: an R file's functions come from Headrace's own reader, so function length and duplicate bodies get the
    sentence wherever the count finds the brackets open, whether or not the tree-sitter extra is installed"""
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("language: r\n", encoding="utf-8")
    code = "fit <- function(x) {\n  x + 1\n}\nb <- c(1,\nd <- 2\ne <- 3\n"
    notes = Headrace(str(tmp_path)).check_new_code("R/model.R", code).skipped_checks
    for check in TREE_CHECKS:
        assert f"{check.format(label='R')} (the code's brackets do not close after line 4)" in notes, notes
