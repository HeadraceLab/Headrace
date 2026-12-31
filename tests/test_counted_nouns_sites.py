"""The sentences whose counted nouns moved to headrace.visible.count_noun (guard 8, class K): each prints the same bytes
as its hand-made form did at 0, 1, 2 and a large count (the words below were taken from main f8ba4bf4 before the move),
except where the hand-made form was wrong: an array argument's bound "at least 1 items" now reads "at least 1 item"."""
import pytest

from headrace import cli_baseline_neighbours, core_score, core_second_opinion_answer, hooks, layer_graph_infer, skip_notes
from headrace import source_extensions, sync, tree_sitter_parser
from headrace.checkers.base import Violation
from headrace.tools import base as tools_base
from headrace.tools import visualization_tools

LARGE = 1234567


@pytest.mark.parametrize("count, expected", [(0, "0 entries"), (1, "1 entry"), (2, "2 entries"),
                                             (LARGE, f"{LARGE} entries")])
def test_baseline_neighbours_entries(count, expected):
    assert cli_baseline_neighbours._entries(count) == expected


@pytest.mark.parametrize("count, expected", [(0, "directories"), (1, "directory"), (2, "directories"),
                                             (LARGE, "directories")])
def test_visualization_tools_directories(count, expected):
    assert visualization_tools._directories(count) == expected


@pytest.mark.parametrize("count, expected", [
    (0, "0 pairs import each other both ways and get no rule"),
    (1, "1 pair imports each other both ways and gets no rule"),
    (2, "2 pairs import each other both ways and get no rule"),
    (LARGE, f"{LARGE} pairs import each other both ways and get no rule")])
def test_layer_graph_pairs(count, expected):
    assert layer_graph_infer.pairs_text(count) == expected


def test_hooks_renew_and_still_works():
    assert [hooks._renew(["x"] * count) for count in (0, 1, 2)] == [
        "run headrace hooks install to renew them", "run headrace hooks install to renew it",
        "run headrace hooks install to renew them"]
    assert hooks._still_works({"pre-commit": 0}) == "it still works"
    assert hooks._still_works({"pre-commit": 0, "x": 0}) == "they still work"


def test_source_extensions_unread_line():
    assert source_extensions.unread_line(["a.go"]) == (
        "Not checked: 1 source file no language of this project reads (.go 1)")
    assert source_extensions.unread_line(["a.go", "b.go"]) == (
        "Not checked: 2 source files no language of this project reads (.go 2)")
    assert source_extensions.unread_line(["a.go", "a.rs", "a.java", "a.kt", "a.php", "a.cs"]) == (
        "Not checked: 6 source files no language of this project reads (.cs 1, .go 1, .java 1, .kt 1, .php 1 and 1 "
        "more extension)")
    assert source_extensions.unread_line(["a.go", "a.rs", "a.java", "a.kt", "a.php", "a.cs", "a.swift"]) == (
        "Not checked: 7 source files no language of this project reads (.cs 1, .go 1, .java 1, .kt 1, .php 1 and 2 "
        "more extensions)")


@pytest.mark.parametrize("nodes, edges, expected", [(0, 1, "0 nodes, 1 edge"), (1, 2, "1 node, 2 edges"),
                                                    (2, 0, "2 nodes, 0 edges"),
                                                    (LARGE, LARGE, f"{LARGE} nodes, {LARGE} edges")])
def test_sync_summary(nodes, edges, expected):
    summary = {"nodes": nodes, "edges": edges, "files": 1, "functions": 2, "classes": 3}
    assert sync._summary_text(summary) == expected + " (files 1, functions 2, classes 3)"


@pytest.mark.parametrize("count, words", [(1, "1 function of this file; it is"),
                                          (2, "2 functions of this file; they are"),
                                          (LARGE, f"{LARGE} functions of this file; they are")])
def test_tree_sitter_unreadable_warning(count, words):
    assert tree_sitter_parser.unreadable_warning(count) == (
        f"tree-sitter could not read {words} not measured (a name shared with a measured function keeps that "
        "function's length in function_lines)")


@pytest.mark.parametrize("count, words", [(1, "1 function"), (2, "2 functions"), (LARGE, f"{LARGE} functions")])
def test_skip_notes_unread_functions(count, words):
    assert skip_notes.function_length_skip("Go", tree_sitter_parser.UNREADABLE, count) == (
        f"function length for Go (tree-sitter could not read {words} of this file)")


@pytest.mark.parametrize("severities, expected", [
    ((), "0 errors, 0 warnings, 0 info"), (("error", "warning", "info"), "1 error, 1 warning, 1 info"),
    (("error", "error", "warning", "warning", "info", "info"), "2 errors, 2 warnings, 2 info")])
def test_severity_counts(severities, expected):
    found = [Violation(type="x", severity=severity, line=1, file="a.py", message="m") for severity in severities]
    assert core_score.severity_counts_text(found) == expected


@pytest.mark.parametrize("lines, words", [(0, "1 line"), (1, "1 line"), (2, "2 lines")])
def test_second_opinion_line_breach(lines, words):
    assert core_second_opinion_answer._line_breach([{"line": 99}], "x\n" * lines) == (
        f"findings[0].line is 99, beyond the end of the text sent ({words})")


_OBJECT = {"type": "object", "properties": {"a": {"type": "string"}}, "additionalProperties": False}


@pytest.mark.parametrize("more, tail", [(0, ""), (1, "; and 1 more unknown argument"),
                                        (2, "; and 2 more unknown arguments")])
def test_unknown_arguments(more, tail):
    named = tools_base._UNKNOWN_NAMED
    found = tools_base.validate_arguments(_OBJECT, {f"z{index}": 1 for index in range(named + more)})
    assert found == "; ".join(f"unknown argument: z{index}" for index in range(named)) + tail


def test_languages_log_line():
    class Guard:
        language, languages = "python", ("python",)
    assert tools_base.languages_log_line(Guard()) == "Language: python"
    Guard.language, Guard.languages = "typescript", ("typescript", "go")
    assert tools_base.languages_log_line(Guard()) == "Languages: typescript (primary), go"


@pytest.mark.parametrize("bounds, value, sentence", [
    ({"minItems": 1}, [], "argument r must have at least 1 item"),
    ({"minItems": 2}, ["a"], "argument r must have at least 2 items"),
    ({"maxItems": 1}, ["a", "b"], "argument r must have at most 1 item"),
    ({"maxItems": 2}, ["a", "b", "c"], "argument r must have at most 2 items")])
def test_an_array_bound_agrees_with_its_count(bounds, value, sentence):
    # class K, found by plural-helper: "must have at least 1 items" (graph_json_cycles' relations, an empty list)
    schema = {"type": "object", "properties": {"r": {"type": "array", "items": {"type": "string"}, **bounds}}}
    assert tools_base.validate_arguments(schema, {"r": value}) == sentence
